# ---- filename: main.py ----

import os
import sys
import json
import time
import struct
import logging
import threading
import subprocess
import requests
import queue
import re
try:
    import tkinter as tk
    TK_AVAILABLE = True
except ImportError:
    TK_AVAILABLE = False
    print("Warning: Tkinter not found. UI Overlay will be disabled.")
from typing import Optional, Dict, Any

# Third-party imports
import sounddevice as sd
import speech_recognition as sr
import pyttsx3
import pvporcupine
from dotenv import load_dotenv

# --- A) LOAD CONFIG & ENV ---
load_dotenv()

MCP_SERVER_HOST = os.getenv("MCP_SERVER_HOST", "127.0.0.1")
MCP_SERVER_PORT = os.getenv("MCP_SERVER_PORT", "9000")
MCP_SHARED_SECRET = os.getenv("MCP_SHARED_SECRET", "")
MCP_URL = f"http://{MCP_SERVER_HOST}:{MCP_SERVER_PORT}/mcp/run"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_API_URL = os.getenv("GEMINI_API_URL", "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent")

OLLAMA_USE_HTTP = os.getenv("OLLAMA_USE_HTTP", "false").lower() == "true"
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "127.0.0.1")
OLLAMA_PORT = os.getenv("OLLAMA_PORT", "11434")

PORCUPINE_ACCESS_KEY = os.getenv("PORCUPINE_ACCESS_KEY")
PORCUPINE_KEYWORD_PATH = os.getenv("PORCUPINE_KEYWORD_PATH")  # Optional: Path to custom .ppn

# Logging Setup
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("NamiMain")

# Global State for UI
class NamiState:
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    TRANSCRIBING = "TRANSCRIBING"
    THINKING = "THINKING"
    ACTING = "ACTING"
    ERROR = "ERROR"

current_state = NamiState.IDLE

# --- I) WEB UI INTEGRATION ---
# --- I) WEB UI INTEGRATION ---
import webview

class WebUI:
    def __init__(self):
        self.api_url = "http://localhost:8000/api/state"
        self.last_status = "IDLE"

    def update_state(self, state):
        try:
            # Fire and forget status update
            payload = {"status": state}
            requests.post(self.api_url, json=payload, timeout=0.2)
        except:
            pass 

    def send_transcript(self, text, role):
        try:
            payload = {"newMessage": {"role": role, "text": text, "timestamp": ""}}
            requests.post(self.api_url, json=payload, timeout=0.2)
        except:
            pass

    def start(self):
        logger.info("Opening Nami Desktop UI...")
        try:
            # Create a native window pointing to our local server
            webview.create_window("Nami Assistant", "http://localhost:8000", width=400, height=600, resizable=True)
            # Start the GUI loop (BLOCKING)
            webview.start()
        except Exception as e:
            logger.error(f"Could not open pywebview: {e}")
            # Fallback block if GUI fails
            while True:
                time.sleep(1)


# Globals need to bridge UI and Main Logic
ui_overlay: Optional['WebUI'] = None

def check_for_ui_messages() -> Optional[str]:
    try:
        resp = requests.get("http://localhost:8000/api/chat/receive", timeout=0.1)
        if resp.status_code == 200:
            data = resp.json()
            msgs = data.get("messages", [])
            if msgs:
                return msgs[-1] # Return latest
    except:
        pass
    return None

# --- B) WAKE WORD ENGINE ---
def wait_for_wakeword_blocking() -> Optional[str]:
    """
    Blocks until wake word detected or text message received.
    Returns: None if wake word, str if text message.
    """
    global ui_overlay
    if ui_overlay: ui_overlay.update_state(NamiState.IDLE)
    
    if not PORCUPINE_ACCESS_KEY:
        logger.warning("Porcupine Access Key missing. Using MANUAL fallback (Press Enter).")
        input("Press Enter to Wake Nami...")
        return None

    try:
        if PORCUPINE_KEYWORD_PATH and os.path.exists(PORCUPINE_KEYWORD_PATH):
            porcupine = pvporcupine.create(
                access_key=PORCUPINE_ACCESS_KEY, 
                keyword_paths=[PORCUPINE_KEYWORD_PATH]
            )
        else:
            porcupine = pvporcupine.create(
                access_key=PORCUPINE_ACCESS_KEY, 
                keywords=["computer"] # Default fallback keyword
            )

        pa = sd.InputStream(
            samplerate=porcupine.sample_rate,
            blocksize=porcupine.frame_length,
            channels=1,
            dtype='int16',
        )
        pa.start()

        logger.info("Listening for Wake Word...")
        
        loop_count = 0
        while True:
            # Poll UI for text messages every ~0.5s (approx 15 frames)
            loop_count += 1
            if loop_count % 15 == 0:
                ui_text = check_for_ui_messages()
                if ui_text:
                    logger.info(f"UI Message Received: {ui_text}")
                    if ui_overlay: ui_overlay.send_transcript(ui_text, "user")
                    # Clean up and return text
                    pa.stop()
                    pa.close()
                    porcupine.delete()
                    return ui_text

            # Read blocking
            pcm, overflow = pa.read(porcupine.frame_length)
            pcm = pcm.flatten().tolist()
            
            result = porcupine.process(pcm)
            if result >= 0:
                logger.info("Wake Word Detected!")
                break
        
        pa.stop()
        pa.close()
        porcupine.delete()
        return None

    except Exception as e:
        logger.error(f"Porcupine Error: {e}. Switching to Manual Fallback.")
        input("Press Enter to Wake Nami (Fallback)...")
        return None


# --- C) SPEECH-TO-TEXT (STT) ---
def stt_capture() -> Optional[str]:
    """
    Captures audio and converts to text.
    """
    global ui_overlay
    if ui_overlay: ui_overlay.update_state(NamiState.LISTENING)
    
    r = sr.Recognizer()
    mic_list = sr.Microphone.list_microphone_names()
    
    if not mic_list:
        logger.warning("No microphone found. Using text input.")
        if ui_overlay: ui_overlay.update_state(NamiState.IDLE)
        return input("Manual Input: ")

    try:
        with sr.Microphone() as source:
            logger.info("Listening for command...")
            # FAST RESPONSE TUNING
            r.pause_threshold = 0.5         # Stop listening after 0.5s of silence
            r.non_speaking_duration = 0.4   # Min silence length
            # r.adjust_for_ambient_noise(source, duration=0.5)
            # Timeout to prevent hanging forever
            audio = r.listen(source, timeout=5, phrase_time_limit=10)
        
        if ui_overlay: ui_overlay.update_state(NamiState.TRANSCRIBING)
        logger.info("Transcribing...")
        
        # Use Google for now (free, decent fallback)
        text = r.recognize_google(audio)
        logger.info(f"Heard: {text}")
        if ui_overlay: ui_overlay.send_transcript(text, "user")
        return text

    except sr.WaitTimeoutError:
        logger.warning("Listening timed out.")
        return None
    except sr.UnknownValueError:
        logger.warning("Could not understand audio.")
        return None
    except Exception as e:
        logger.error(f"STT Error: {e}")
        # Fallback to manual
        return input("STT Failed. Manual Input: ")

# --- D) ROUTER (ARCHITECT) LOGIC ---
def analyze_intent(text: str) -> Dict:
    """
    Refactored: Gemini acting as Prompt Engineer.
    Analyzes intent and outputs a specific instruction for the Worker LLM.
    Returns: {"worker_instruction": "..."}
    """
    global ui_overlay
    if ui_overlay: ui_overlay.update_state(NamiState.THINKING)

    if not text:
        return {"worker_instruction": "Reply nicely to the empty input."}

    # If no API key, return local fallback instruction
    if not GEMINI_API_KEY:
        return {"worker_instruction": f"The user said '{text}'. Analyze this yourself and decide the best tool to use."}
    
    HOME_DIR = os.path.expanduser("~")

    try:
        headers = {"Content-Type": "application/json"}
        prompt = (
            "You are Nami, the Architect and Prompt Engineer.\n"
            "Your goal is to analyze the user's request and write a PRECISE, TECHNICAL INSTRUCTION for a 'Worker AI' to execute.\n\n"
            f"CONTEXT: The user's home directory is '{HOME_DIR}'. Use this base path for all file operations.\n"
            "Available Tools for the Worker:\n"
            "- desktop: open_app, close_app, open_url, type, press_key, wait, click_text, screenshot\n"
            "- browser: go_to_url, click_element, read_page, screenshot_page\n"
            "- filesystem: create_folder, write_file\n"
            "- system: get_time, tts\n"
            "- write_to_vscode: write_code\n"
            "- general: reply\n\n"
            "CRITICAL RULES FOR CODING PROJECTS:\n"
            "If the user asks to create a project (e.g., 'portfolio', 'game', 'app'):\n"
            "1. DESIGN the project structure. Decide on valid file names (index.html, style.css, script.js, etc.).\n"
            "2. SPECIAL RULE FOR 'PORTFOLIO': If the user asks for a 'portfolio', you MUST follow this MANDATORY STRUCTURE:\n"
            "   - Tech Stack: HTML, CSS, JavaScript, React\n"
            "   - Components: Create separate files for 'Hero.js', 'About.js', 'Skills.js', 'Projects.js', 'Education.js', 'Contact.js'.\n"
            "   - CONTENT SPECIFICS:\n"
            "       * HERO: Title 'CSSE Student | Software Developer'. Focus: 'Building scalable web applications using Java and MERN stack'.\n"
            "       * ABOUT: SRM University, CSSE Student. Interests: Web dev, backend, problem solving.\n"
            "       * SKILLS: Java, JS, SQL, React, Node.js, Express, MySQL, Git, OOP, DBMS.\n"
            "       * PROJECTS (Must include these 3):\n"
            "           1. 'Offline-First Emergency Communication App' (React Native, Bluetooth mesh, SOS messaging).\n"
            "           2. 'AI-powered Chatbot for Lead Automation'.\n"
            "           3. 'Public Holiday Web App'.\n"
            "       * EDUCATION: SRM University, Key coursework (DSA, OOP, DBMS).\n"
            "       * CERTIFICATIONS: NPTEL Programming in Java – Elite + Gold.\n"
            "3. INSTRUCT the Worker to:\n"
            f"   a) Create a specific FOLDER for the project inside '{HOME_DIR}/Documents/' (e.g. '{HOME_DIR}/Documents/portfolio_site').\n"
            f"   b) Write the files INSIDE that folder. YOU must describe the code content IN DETAIL so the Worker generates FULL WORKING CODE.\n"
            "   c) Open the FOLDER in VS Code using 'desktop.open_path' (app_name='Visual Studio Code').\n\n"
            "INSTRUCTIONS:\n"
            "1. Identify the user's intent.\n"
            "2. Formulate a step-by-step natural language instruction for the Worker.\n"
            "3. RETURN JSON ONLY: {\"worker_instruction\": \"...\"}\n"
            f"   - Example: \"Create a folder named '{HOME_DIR}/Documents/my_portfolio'. Inside it, create 'index.html' with a responsive personal portfolio structure. Finally, open the folder in VS Code.\"\n"
        )
        payload = {
            "contents": [{"parts": [{"text": f"{prompt}\nUser Input: {text}"}]}]
        }
        url = f"{GEMINI_API_URL}?key={GEMINI_API_KEY}"
        resp = requests.post(url, json=payload, headers=headers, timeout=10)
        
        if resp.status_code == 200:
            data = resp.json()
            raw = data["candidates"][0]["content"]["parts"][0]["text"]
            # Sanitize
            raw = raw.replace("```json", "").replace("```", "").strip()
            parsed = json.loads(raw)
            return parsed
    except Exception as e:
        import traceback
        logger.error(f"Gemini Architect Error: {e}")
        logger.error(traceback.format_exc())
            
    return {"worker_instruction": f"The user said '{text}'. Do your best to help them."}

# --- E) WORKER LLM ---
def clean_and_parse_json(raw_text: str) -> Dict:
    """Safely extracts JSON from LLM output."""
    # 1. Try standard JSON
    try:
        # Pre-clean markdown
        cleaned = raw_text.replace("```json", "").replace("```", "").strip()
        # Fix invalid JSON escape for single quote (Llama mistakingly escapes ' as \')
        cleaned = cleaned.replace(r"\'", "'")
        return json.loads(cleaned)
    except:
        pass
    
    # 2. Try Python literal eval (handles single quotes)
    try:
        import ast
        # minimal cleanup for ast (it can handle some mess but prefers python dict syntax)
        cleaned = raw_text.replace("null", "None").replace("true", "True").replace("false", "False")
        # regex to find dict block
        match = re.search(r'(\{.*\})', cleaned.replace('\n', ' '), re.DOTALL)
        if match:
             return ast.literal_eval(match.group(1))
    except:
        pass

    # 3. Regex search for JSON block (standard) if above failed
    match = re.search(r'(\{.*\})', raw_text.replace('\n', ' '), re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except:
            pass
            
    return {
        "mcp": None,
        "reply": f"Basic JSON parse failed. Raw: {raw_text[:100]}..."
    }

def call_worker_llama3(user_text: str, intent_data: Dict) -> Dict:
    """
    Generates MCP tool call via Llama 3 (Worker), guided by Architect's Prompt.
    """
    global ui_overlay
    if ui_overlay: ui_overlay.update_state(NamiState.THINKING)
    
    worker_instruction = intent_data.get("worker_instruction", "")
    HOME_DIR = os.path.expanduser("~")
    
    # Inject current system time so LLM has accurate time info
    import datetime
    import pytz
    tz = pytz.timezone('Asia/Kolkata')
    current_time = datetime.datetime.now(tz).strftime("%A, %B %d %Y, %I:%M %p")
    
    system_prompt = (
        "You are Nami Worker. You will receive an 'Instruction' from the Architect and the 'User Input'.\n"
        "Your job is to EXECUTE the Architect's instruction by generating valid MCP tool calls.\n"
        "CRITICAL: Return ONLY VALID JSON (RFC 8259-compliant). NO MARKDOWN. NO CODE BLOCKS. NO EXPLANATIONS. JUST THE RAW JSON.\n"
        "IMPORTANT: You MUST escape double quotes inside strings with a backslash (e.g. \\\"content\\\"). Do NOT use single quotes for JSON keys or string values.\n"
        "CODING RULES: Write COMPLETE, FUNCTIONAL code. Do NOT use placeholders like 'TODO', 'Pass', or 'Rest of code here'. If creating a React app, write the FULL components.\n\n"
        f"CONTEXT: The user's home directory is '{HOME_DIR}'. Use this base path for all file operations unless otherwise specified.\n"
        f"CURRENT TIME: The current date and time is {current_time}. Use this for any time-related queries.\n"
        "Structure Rules:\n"
        "1. For a single action, use 'mcp' key.\n"
        "2. For multiple actions, use 'mcp_list' key (list of objects).\n"
        "3. Always include a 'reply' key.\n\n"
        "Valid Tool Schemas (STRICT): \n"
        "- {\"tool\": \"filesystem\", \"action\": \"create_folder\", \"args\": {\"path\": \"/abs/path\"}}\n"
        "- {\"tool\": \"filesystem\", \"action\": \"write_file\", \"args\": {\"path\": \"/abs/path/file.ext\", \"content\": \"...\"}}\n"
        "- {\"tool\": \"desktop\", \"action\": \"open_path\", \"args\": {\"path\": \"/abs/path\", \"app_name\": \"Visual Studio Code\"}}\n"
        "- {\"tool\": \"desktop\", \"action\": \"open_app\", \"args\": {\"app_name\": \"App Name\"}}\n"
        "- {\"tool\": \"desktop\", \"action\": \"wait\", \"args\": {\"seconds\": 4.0}}\n\n"
        "EXAMPLE JSON OUTPUT:\n"
        "{\"mcp_list\": ["
        f"  {{\"tool\": \"filesystem\", \"action\": \"create_folder\", \"args\": {{\"path\": \"{HOME_DIR}/Documents/my_project\"}}}},"
        f"  {{\"tool\": \"filesystem\", \"action\": \"write_file\", \"args\": {{\"path\": \"{HOME_DIR}/Documents/my_project/main.py\", \"content\": \"print('hello')\"}}}},"
        f"  {{\"tool\": \"desktop\", \"action\": \"open_path\", \"args\": {{\"path\": \"{HOME_DIR}/Documents/my_project\", \"app_name\": \"Visual Studio Code\"}}}}"
        "], \"reply\": \"Created project and opened in VS Code.\"}"
    )
    
    user_prompt = f"Architect's Instruction: {worker_instruction}\nUser Input: {user_text}\n\nExecute the instruction."
    
    try:
        if OLLAMA_USE_HTTP:
            # HTTP API
            url = f"http://{OLLAMA_HOST}:{OLLAMA_PORT}/v1/chat/completions"
            payload = {
                "model": "llama3",
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "stream": False,
                "format": "json" # Force JSON mode if available
            }
            resp = requests.post(url, json=payload, timeout=30)
            if resp.status_code == 200:
                raw_content = resp.json()["choices"][0]["message"]["content"]
            else:
                raise Exception(f"Ollama HTTP Error {resp.status_code}")
        else:
            # Local Python Client
            import ollama
            resp = ollama.chat(model='llama3', messages=[
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': user_prompt},
            ])
            raw_content = resp['message']['content']
            
        logger.info(f"Worker Raw: {raw_content}")
        parsed = clean_and_parse_json(raw_content)
        
        # Normalize: If only mcp_list is present, use it. If mcp present, put in list?
        # The main loop will handle both.
        return parsed

    except Exception as e:
        logger.error(f"Worker LLM Error: {e}")
        return {
            "mcp": {"tool": "general", "action": "reply", "args": {"text": "My brain is fuzzy right now."}},
            "reply": "I encountered an error thinking."
        }

# --- E2) WORKER GEMINI (FAST) ---
def call_worker_gemini(user_text: str, intent_data: Dict) -> Dict:
    """
    Faster Worker using Gemini Flash (~1s vs 30s).
    """
    global ui_overlay
    if ui_overlay: ui_overlay.update_state(NamiState.THINKING)
    
    if not GEMINI_API_KEY:
        logger.warning("Gemini Key missing for Worker. Falling back to Llama 3.")
        return call_worker_llama3(user_text, intent_data)

    worker_instruction = intent_data.get("worker_instruction", "")
    HOME_DIR = os.path.expanduser("~")
    
    # Inject current system time so LLM has accurate time info
    import datetime
    import pytz
    tz = pytz.timezone('Asia/Kolkata')
    current_time = datetime.datetime.now(tz).strftime("%A, %B %d %Y, %I:%M %p")

    try:
        system_prompt = (
            "You are Nami Worker. You will receive an 'Instruction' from the Architect and the 'User Input'.\n"
            "Your job is to EXECUTE the Architect's instruction by generating valid MCP tool calls.\n"
            "CRITICAL: Return ONLY VALID JSON (RFC 8259-compliant). NO MARKDOWN. NO CODE BLOCKS. NO EXPLANATIONS. JUST THE RAW JSON.\n"
            "IMPORTANT: You MUST escape double quotes inside strings with a backslash (e.g. \\\"content\\\"). Do NOT use single quotes for JSON keys or string values.\n"
            "CODING RULES: Write COMPLETE, FUNCTIONAL code. Do NOT use placeholders like 'TODO', 'Pass', or 'Rest of code here'. If creating a React app, write the FULL components.\n\n"
            f"CONTEXT: The user's home directory is '{HOME_DIR}'. Use this base path for all file operations unless otherwise specified.\n"
            f"CURRENT TIME: The current date and time is {current_time}. Use this for any time-related queries.\n"
            "Structure Rules:\n"
            "1. For a single action, use 'mcp' key.\n"
            "2. For multiple actions, use 'mcp_list' key (list of objects).\n"
            "3. Always include a 'reply' key.\n\n"
            "Valid Tool Schemas (STRICT): \n"
            "- {\"tool\": \"filesystem\", \"action\": \"create_folder\", \"args\": {\"path\": \"/abs/path\"}}\n"
            "- {\"tool\": \"filesystem\", \"action\": \"write_file\", \"args\": {\"path\": \"/abs/path/file.ext\", \"content\": \"...\"}}\n"
            "- {\"tool\": \"desktop\", \"action\": \"open_path\", \"args\": {\"path\": \"/abs/path\", \"app_name\": \"Visual Studio Code\"}}\n"
            "- {\"tool\": \"desktop\", \"action\": \"open_app\", \"args\": {\"app_name\": \"App Name\"}}\n"
            "- {\"tool\": \"desktop\", \"action\": \"wait\", \"args\": {\"seconds\": 4.0}}\n\n"
            "EXAMPLE JSON OUTPUT:\n"
            "{\"mcp_list\": ["
            f"  {{\"tool\": \"filesystem\", \"action\": \"create_folder\", \"args\": {{\"path\": \"{HOME_DIR}/Documents/my_project\"}}}},"
            f"  {{\"tool\": \"filesystem\", \"action\": \"write_file\", \"args\": {{\"path\": \"{HOME_DIR}/Documents/my_project/main.py\", \"content\": \"print('hello')\"}}}},"
            f"  {{\"tool\": \"desktop\", \"action\": \"open_path\", \"args\": {{\"path\": \"{HOME_DIR}/Documents/my_project\", \"app_name\": \"Visual Studio Code\"}}}}"
            "], \"reply\": \"Created project and opened in VS Code.\"}"
        )

        headers = {"Content-Type": "application/json"}
        payload = {
            "contents": [{"parts": [{"text": f"{system_prompt}\n\nArchitect's Instruction: {worker_instruction}\nUser Input: {user_text}"}]}]
        }
        url = f"{GEMINI_API_URL}?key={GEMINI_API_KEY}"
        
        # 1.5s timeout usually enough for fast models, but give 5s for safety
        resp = requests.post(url, json=payload, headers=headers, timeout=10)
        
        if resp.status_code == 200:
            data = resp.json()
            raw = data["candidates"][0]["content"]["parts"][0]["text"]
            logger.info(f"Worker (Gemini) Raw: {raw}")
            return clean_and_parse_json(raw)
        else:
             logger.warning(f"Gemini Worker Rate Limit/Error {resp.status_code}. Switching to Local Fallback.")
             if resp.status_code == 429:
                 speak("My online brain is tired. Switching to local processing. This may take longer.")
             
             return call_worker_llama3(user_text, intent_data) # Fallback

    except Exception as e:
        logger.error(f"Gemini Worker Error: {e}")
        speak("I had trouble connecting. Trying local backup.")
        return call_worker_llama3(user_text, intent_data) # Fallback in case of network error


def execute_mcp_call(mcp: Dict) -> Dict:
    """
    Sends payload to MCP Server.
    """
    global ui_overlay
    if ui_overlay: ui_overlay.update_state(NamiState.ACTING)

    if not mcp:
        return {"ok": False, "error": "No MCP instruction"}

    tool = mcp.get("tool")
    action = mcp.get("action")
    
    # Validation
    if not tool or not action:
        return {"ok": False, "error": f"Invalid MCP: missing tool or action. Got: {mcp}"}
    
    # K) Safety Check for running code (general safeguard, though VS Bridge has its own)
    if tool == "run_code": # Hypothetical unsafe tool
        logger.warning("SAFETY: run_code requested.")
        # In a real CLI, we might input(). In this loop, we might just block.
        # For this implementation, we'll assume VS Bridge handles its own safety prompts.
        pass

    headers = {
        "Content-Type": "application/json",
        "X-MCP-SECRET": MCP_SHARED_SECRET
    }

    try:
        logger.info(f"Executing MCP: {mcp}")
        resp = requests.post(MCP_URL, json=mcp, headers=headers, timeout=30)
        
        if resp.status_code == 200:
            return resp.json()
        elif resp.status_code == 404:
            return {"ok": False, "error": "MCP Endpoint Not Found (404)"}
        else:
            return {"ok": False, "error": f"MCP HTTP {resp.status_code}", "detail": resp.text}

    except Exception as e:
        return {"ok": False, "error": str(e)}

# --- G) WEB FALLBACK LOGIC ---
def handle_web_fallback(mcp: Dict, result: Dict) -> Dict:
    """
    If desktop app fails, switch to browser search.
    """
    if mcp.get("tool") == "desktop" and mcp.get("action") == "open_app":
        err_msg = str(result.get("error", "")).lower() + str(result.get("result", "")).lower()
        
        # Extended error checking for fallback
        if any(x in err_msg for x in ["not found", "could not find", "missing", "exit", "status 1"]):
            app_name = mcp.get("args", {}).get("app_name", "Unknown")
            logger.info(f"App '{app_name}' not found. Falling back to Web Search.")
            
            speak(f"I couldn't find {app_name} installed. Opening in default browser instead.")
            if ui_overlay: 
                ui_overlay.update_state(NamiState.THINKING)
            
            # Common Website Mapping to avoid generic search
            COMMON_WEBSITES = {
                "github": "https://github.com",
                "youtube": "https://youtube.com",
                "google": "https://google.com",
                "reddit": "https://reddit.com",
                "twitter": "https://twitter.com",
                "x": "https://twitter.com",
                "facebook": "https://facebook.com",
                "instagram": "https://instagram.com",
                "linkedin": "https://linkedin.com",
                "netflix": "https://netflix.com",
                "whatsapp": "https://web.whatsapp.com",
                "chatgpt": "https://chatgpt.com",
                "claude": "https://claude.ai"
            }
            
            target_url = COMMON_WEBSITES.get(app_name.lower())
            
            # If not in map, default to search
            if not target_url:
                target_url = f"https://www.google.com/search?q={app_name}"

            fallback_mcp = {
                "tool": "desktop",
                "action": "open_url",
                "args": {"url": target_url} 
            }
            return execute_mcp_call(fallback_mcp)
            
    return result

# --- H) TTS RESPONSE ---
def speak(text: str):
    """
    Text-to-Speech output.
    """
    if not text: 
        return

    logger.info(f"Speaking: {text}")
    
    def run_speak():
        # macOS native 'say' is usually best quality offline
        if sys.platform == "darwin":
            try:
                # Use subprocess to call 'say'
                result = subprocess.run(["say", text], check=False, capture_output=True)
                if result.returncode == 0:
                    return
            except Exception as e:
                logger.error(f"Native 'say' failed: {e}")

        # Cross-platform fallback (pyttsx3)
        try:
            # Re-init engine in thread to avoid COM/Loop issues on Windows/Linux
            # On macOS it uses NSSpeechSynthesizer which is thread-safe mostly
            engine = pyttsx3.init()
            engine.say(text)
            engine.runAndWait()
        except Exception as e:
            logger.error(f"TTS Fallback Error: {e}")

    # Run in separate thread to not block main logic/UI polling?
    # Actually, main_loop expects blocking speach so it doesn't listen to itself.
    # UNLESS we use VAD to ignore self.
    # For now, sticking to blocking but wrapping in try-catch block securely.
    run_speak()


# --- I) UI SERVER ---
def start_ui_server():
    try:
        # Check if already running? 
        # For simplicity, just try to start. Uvicorn might complain if port busy, but that's fine.
        subprocess.Popen([sys.executable, "ui_server.py"], cwd=os.path.dirname(os.path.abspath(__file__)))
        time.sleep(1) 
    except Exception as e:
        logger.error(f"Error starting UI Server: {e}")

# --- J) MASTER LOOP ---
def main_loop():
    # start_ui_server()
    logger.info("NAMI PHASE 5: MASTER ORCHESTRATOR STARTED")
    
    # Start UI on main thread? Tkinter needs main thread usually.
    # So we run the logic loop in a separate thread.
    
    def logic_thread():
        while True:
            try:
                # 1. Wait for Wake Word
                wake_or_text = wait_for_wakeword_blocking()
                
                if wake_or_text:
                    # Message came from UI, no need to ask "How can I assist"
                    text = wake_or_text
                else:
                    # Wake word detected
                    speak("How can I assist you?")
                    # 2. Capture Audio
                    text = stt_capture()

                if not text:
                    if ui_overlay: ui_overlay.update_state(NamiState.IDLE)
                    continue
                
                # 3. Architect Analysis (Classify + Plan)
                intent_data = analyze_intent(text)
                classification = intent_data.get("category", "GENERAL_CHAT")
                logger.info(f"Classified as: {classification}")
                if intent_data.get("plan"):
                    logger.info(f"Architect's Plan: {intent_data.get('plan')[:100]}...")
                
                # 4. Builder Execution (Worker)
                # Use Gemini for speed (2s) vs Llama3 (30s)
                worker_out = call_worker_gemini(text, intent_data)
                mcp_call = worker_out.get("mcp")
                reply = worker_out.get("reply")
                
                # Speak initial reply if exists (e.g. "Opening Chrome")
                # But wait, if we act immediately, maybe speak concurrent?
                # For now, sequential is safer.
                if reply:
                    speak(reply)
                    if ui_overlay: ui_overlay.send_transcript(reply, "nami")

                # 5. Execute MCP
                mcp_list = worker_out.get("mcp_list")
                if mcp_list and isinstance(mcp_list, list):
                    logger.info(f"Executing Sequence of {len(mcp_list)} actions.")
                    for action in mcp_list:
                        res = execute_mcp_call(action)
                        
                        # Apply fallback logic here too!
                        res = handle_web_fallback(action, res)
                        
                        logger.info(f"Action Result: {res}")
                        if not res.get("ok"):
                            speak(f"Sorry, I encountered an error: {res.get('error')}")
                            # Stop sequence on error?
                            break
                
                # Single MCP Fallback
                elif mcp_call:
                    result = execute_mcp_call(mcp_call)
                    
                    # 6. Web Fallback Check
                    result = handle_web_fallback(mcp_call, result)
                    
                    logger.info(f"Action Result: {result}")
                    
                    if not result.get("ok"):
                        speak(f"Sorry, I encountered an error: {result.get('error')}")

                if ui_overlay: ui_overlay.update_state(NamiState.IDLE)

            except KeyboardInterrupt:
                logger.info("Stopping Nami...")
                break
            except Exception as e:
                logger.error(f"Main Loop Exception: {e}")
                if ui_overlay: ui_overlay.update_state(NamiState.ERROR)
                time.sleep(1)
                if ui_overlay: ui_overlay.update_state(NamiState.IDLE)

        # Cleanup if logic loop ends
        if ui_overlay and TK_AVAILABLE:
            try: ui_overlay.root.quit()
            except: pass
        sys.exit(0)

    # Init UI
    global ui_overlay
    ui_overlay = WebUI()
    
    # Start Logic Thread
    t = threading.Thread(target=logic_thread, daemon=True)
    t.start()
    
    # Start watchdog in daemon thread
# DISABLED for stability
# t = threading.Thread(target=watchdog_loop, daemon=True)
# t.start()
    
    # Block Main Thread with UI
    try:
        ui_overlay.start()
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main_loop()
