# pip install fastapi uvicorn python-dotenv requests
import os
import requests
import datetime
import subprocess
import pytz
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional, Dict, Any
from dotenv import load_dotenv

# Load Environment
load_dotenv()

MCP_SHARED_SECRET = os.getenv("MCP_SHARED_SECRET", "")
DESKTOP_URL = f"http://{os.getenv('DESKTOP_SERVER_HOST')}:{os.getenv('DESKTOP_SERVER_PORT')}"
BROWSER_URL = f"http://{os.getenv('BROWSER_SERVER_HOST')}:{os.getenv('BROWSER_SERVER_PORT')}"

app = FastAPI()

# Middleware for Logger and Auth
@app.middleware("http")
async def mcp_middleware(request: Request, call_next):
    # Log Request
    ts = datetime.datetime.now().isoformat()
    body = await request.body()
    print(f"[{ts}] {request.method} {request.url} Body: {body.decode()}")
    
    # Authu
    if MCP_SHARED_SECRET:
        secret = request.headers.get("X-MCP-SECRET")
        if secret != MCP_SHARED_SECRET:
            return JSONResponse(status_code=403, content={"ok": False, "error": "Unauthorized"})
            
    response = await call_next(request)
    return response

# --- Models ---
class McpRunRequest(BaseModel):
    tool: str
    action: str
    args: Dict[str, Any] = {}

# --- Local Handlers ---
def local_get_time():
    tz = pytz.timezone('Asia/Kolkata')
    now = datetime.datetime.now(tz)
    return {"ok": True, "result": now.strftime("%A, %b %d %Y, %I:%M %p")}

def local_tts(text: str):
    try:
        # Try macOS 'say' first
        subprocess.run(["say", text], check=True)
        return {"ok": True, "result": "Spoken via say"}
    except Exception:
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.say(text)
            engine.runAndWait()
            return {"ok": True, "result": "Spoken via pyttsx3"}
        except Exception as e:
            return {"ok": False, "error": f"TTS failed: {e}"}

def local_create_folder(path: str):
    try:
        os.makedirs(path, exist_ok=True)
        return {"ok": True, "result": f"Created folder {path}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

def local_write_file(path: str, content: str):
    try:
        with open(path, "w") as f:
            f.write(content)
        return {"ok": True, "result": f"Written file {path}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

# --- Router ---
@app.post("/mcp/run")
def run_tool(req: McpRunRequest):
    tool = req.tool
    action = req.action
    args = req.args

    try:
        # Route: Desktop
        if tool == "desktop":
            endpoint = f"{DESKTOP_URL}/{action}"
            try:
                # Map specific desktop actions if needed, or direct pass-through
                if action in ["open_url", "open_path", "open_app", "close_app", "click_text", "type", "move_mouse", "screenshot", "pause", "resume", "status", "press_key", "wait"]:
                    resp = requests.post(endpoint, json=args, timeout=10)
                    return resp.json()
                else:
                    return {"ok": False, "error": f"Unknown desktop action: {action}"}
            except requests.RequestException as e:
                return {"ok": False, "error": f"Desktop Server Error: {e}"}

        # Route: Browser
        elif tool == "browser":
           endpoint = f"{BROWSER_URL}/{action}"
           # Map 'launch' to 'launch_browser', others match 1:1 mostly or need mapping
           if action == "launch": endpoint = f"{BROWSER_URL}/launch_browser"
           if action == "click": endpoint = f"{BROWSER_URL}/click_element"
           if action == "read": endpoint = f"{BROWSER_URL}/read_page"
           if action == "screenshot": endpoint = f"{BROWSER_URL}/screenshot_page"
           
           try:
               resp = requests.post(endpoint, json=args, timeout=30)
               return resp.json()
           except requests.RequestException as e:
               return {"ok": False, "error": f"Browser Server Error: {e}"}

        # Route: System
        elif tool == "system":
            if action == "get_time":
                return local_get_time()
            elif action == "tts":
                return local_tts(args.get("text", ""))
            else:
                return {"ok": False, "error": f"Unknown system action: {action}"}

        # Route: Write to VS Code (Bridge)
        elif tool == "write_to_vscode":
            # Bridge Server runs on port 3000 usually
            BRIDGE_URL = f"http://{os.getenv('BRIDGE_SERVER_HOST', '127.0.0.1')}:{os.getenv('BRIDGE_SERVER_PORT', '3000')}"
            endpoint = f"{BRIDGE_URL}/command"
            
            # Map action 'write_code' to structure expected by bridge
            if action == "write_code":
                payload = {
                    "action": "write",
                    "code": args.get("code", ""),
                    "filename": args.get("filename"),
                    "overwrite": args.get("overwrite", False),
                    "cursor_insert": args.get("cursor_insert", False)
                }
                
                # Add secret header
                headers = {}
                secret = os.getenv("BRIDGE_SHARED_SECRET")
                if secret:
                    headers["X-BRIDGE-SECRET"] = secret

                try:
                    resp = requests.post(endpoint, json=payload, headers=headers, timeout=10)
                    return resp.json()
                except requests.RequestException as e:
                     return {"ok": False, "error": f"Bridge Server Error: {e}"}
            else:
                return {"ok": False, "error": f"Unknown vscode action: {action}"}

        # Route: Filesystem
        elif tool == "filesystem":
            if action == "create_folder":
                return local_create_folder(args.get("path"))
            elif action == "write_file":
                return local_write_file(args.get("path"), args.get("content"))
            else:
                 return {"ok": False, "error": f"Unknown filesystem action: {action}"}

        # Route: General
        elif tool == "general":
            return {"ok": True, "result": {"reply": args.get("reply", "")}}

        else:
            return {"ok": False, "error": f"Unknown tool category: {tool}"}

    except Exception as e:
        return {"ok": False, "error": f"MCP Router Error: {e}"}

if __name__ == "__main__":
    import uvicorn
    host = os.getenv("MCP_SERVER_HOST", "127.0.0.1")
    port = int(os.getenv("MCP_SERVER_PORT", "9000"))
    uvicorn.run(app, host=host, port=port)
