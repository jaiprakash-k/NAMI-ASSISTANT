# pip install pyautogui pillow pytesseract fastapi uvicorn python-dotenv
import os
import subprocess
import threading
import time
import platform
import base64
import io
import pyautogui
import pytesseract
import webbrowser
from PIL import Image
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

# Load Environment
load_dotenv()
TESSERACT_CMD = os.getenv("TESSERACT_CMD")
if TESSERACT_CMD:
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global State
PAUSED = False

# Watchdog
def watchdog_loop():
    global PAUSED
    width, height = pyautogui.size()
    last_corner_time = time.time()

    while True:
        try:
            x, y = pyautogui.position()
            # Corner check (0,0, max,max, etc)
            # Use small margin of error for corners
            is_corner = (x < 3 and y < 3) or \
                        (x > width - 3 and y < 3) or \
                        (x < 3 and y > height - 3) or \
                        (x > width - 3 and y > height - 3)
            
            if is_corner:
                last_corner_time = time.time()
                if not PAUSED:
                    print(f"[Watchdog] Mouse in corner ({x}, {y}). PAUSING.")
                    PAUSED = True
            elif PAUSED:
                # If paused but moved away, wait for 3 seconds before resuming
                if time.time() - last_corner_time > 3.0:
                    print(f"[Watchdog] Mouse safe ({x}, {y}) for 3s. Auto-RESUMING.")
                    PAUSED = False
                    
        except Exception:
            pass
        time.sleep(0.2)

# Start watchdog in daemon thread
t = threading.Thread(target=watchdog_loop, daemon=True)
t.start()

# --- Helpers ---
def check_paused():
    if PAUSED:
        raise HTTPException(status_code=403, detail="Server is PAUSED. Move mouse away from corner or call /resume.")

# --- Models ---
class OpenAppRequest(BaseModel):
    app_name: str

class OpenUrlRequest(BaseModel):
    url: str

class OpenPathRequest(BaseModel):
    path: str
    app_name: str = None

class CloseAppRequest(BaseModel):
    app_name: str

class ClickTextRequest(BaseModel):
    text: str

class TypeRequest(BaseModel):
    text: str
    interval: float = 0.01

class MoveMouseRequest(BaseModel):
    x: int
    y: int

class PressKeyRequest(BaseModel):
    key: str

class WaitRequest(BaseModel):
    seconds: float

# --- Endpoints ---

@app.post("/open_url")
def open_url(req: OpenUrlRequest):
    check_paused()
    try:
        webbrowser.open(req.url)
        return {"ok": True, "result": f"Opened URL: {req.url}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/open_path")
def open_path(req: OpenPathRequest):
    path = req.path
    app = req.app_name
    print(f"Opening Path: {path} with {app}")
    
    try:
        if platform.system() == "Darwin":
            if app:
                subprocess.run(["open", "-a", app, path], check=True)
            else:
                subprocess.run(["open", path], check=True)
        elif platform.system() == "Windows":
             if app:
                 subprocess.run(f"start \"\" \"{path}\"", shell=True, check=True)
             else:
                 os.startfile(path)
        return {"ok": True, "result": f"Opened {path} with {app or 'default'}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/open_app")
def open_app(req: OpenAppRequest):
    check_paused()
    try:
        # Platform detection
        sys_plat = platform.system()
        
        if sys_plat == "Darwin": # macOS
            # Use native 'open' command
            # Note: subprocess must be imported at top level, added in previous step
            try:
                subprocess.run(["open", "-a", req.app_name], check=True, capture_output=True)
            except subprocess.CalledProcessError as e:
                # This catches exit code 1 (app not found)
                return {"ok": False, "error": f"App '{req.app_name}' not found (Exit 1)"}

        elif sys_plat == "Windows":
            pyautogui.press('win')
            time.sleep(0.5)
            pyautogui.typewrite(req.app_name)
            time.sleep(0.5)
            pyautogui.press('enter')
        else: # Linux
            pyautogui.hotkey('ctrl', 'alt', 't') # Fallback/Example
            
        return {"ok": True, "result": f"Attempted to open {req.app_name}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/close_app")
def close_app(req: CloseAppRequest):
    check_paused()
    try:
        sys_plat = platform.system()
        
        if sys_plat == "Darwin": # macOS
            # Use AppleScript to quit the app gracefully
            cmd = f'osascript -e \'quit app "{req.app_name}"\''
            os.system(cmd)
        elif sys_plat == "Windows":
            # Force kill might be too aggressive, but standard unique app close is hard without pids.
            # Try taskkill /IM
            # NOTE: req.app_name on windows usually needs .exe, e.g. "notepad.exe"
            # But user might say "Notepad".
            # heuristic: try closing by window title or process name?
            # For now, simplistic:
            cmd = f'taskkill /IM "{req.app_name}.exe" /F'
            os.system(cmd)
        else:
            return {"ok": False, "error": "close_app not implemented for Linux yet"}
            
        return {"ok": True, "result": f"Attempted to close {req.app_name}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/click_text")
def click_text(req: ClickTextRequest):
    check_paused()
    
    def run_click():
        try:
            screenshot = pyautogui.screenshot()
            data = pytesseract.image_to_data(screenshot, output_type=pytesseract.Output.DICT)
            
            target = req.text.lower()
            n_boxes = len(data['text'])
            
            found = False
            for i in range(n_boxes):
                text = data['text'][i].lower()
                if target in text:
                    (x, y, w, h) = (data['left'][i], data['top'][i], data['width'][i], data['height'][i])
                    center_x = x + w // 2
                    center_y = y + h // 2
                    pyautogui.moveTo(center_x, center_y)
                    pyautogui.click()
                    found = True
                    break
            return found
        except Exception:
            return False

    # Run in a synchronous way here for simplicity per requirements (FastAPI runs def in threadpool)
    # But ideally OCR is heavy.
    success = run_click()
    if success:
        return {"ok": True, "result": f"Clicked text '{req.text}'"}
    else:
        return {"ok": False, "error": f"Text '{req.text}' not found"}

@app.post("/type")
def type_text(req: TypeRequest):
    check_paused()
    try:
        pyautogui.typewrite(req.text, interval=req.interval)
        return {"ok": True, "result": "Typed text"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/move_mouse")
def move_mouse(req: MoveMouseRequest):
    check_paused()
    try:
        pyautogui.moveTo(req.x, req.y)
        return {"ok": True, "result": f"Moved to {req.x}, {req.y}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/press_key")
def press_key(req: PressKeyRequest):
    check_paused()
    try:
        pyautogui.press(req.key)
        return {"ok": True, "result": f"Pressed {req.key}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/wait")
def wait_action(req: WaitRequest):
    time.sleep(req.seconds)
    return {"ok": True, "result": f"Waited {req.seconds}s"}

@app.post("/screenshot")
def screenshot():
    try:
        img = pyautogui.screenshot()
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        b64_str = base64.b64encode(buffer.getvalue()).decode()
        w, h = img.size
        return {"ok": True, "result": {"image": b64_str, "width": w, "height": h}}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/pause")
def pause():
    global PAUSED
    PAUSED = True
    return {"ok": True, "result": "Paused"}

@app.post("/resume")
def resume():
    global PAUSED
    PAUSED = False
    return {"ok": True, "result": "Resumed"}

@app.post("/status")
def status():
    w, h = pyautogui.size()
    return {"ok": True, "result": {"paused": PAUSED, "screen_size": [w, h]}}

if __name__ == "__main__":
    import uvicorn
    # Read host/port from env or default
    host = os.getenv("DESKTOP_SERVER_HOST", "127.0.0.1")
    port = int(os.getenv("DESKTOP_SERVER_PORT", "9100"))
    uvicorn.run(app, host=host, port=port)
