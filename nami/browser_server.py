# pip install playwright fastapi uvicorn python-dotenv requests
import os
import asyncio
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from dotenv import load_dotenv
from playwright.async_api import async_playwright

# Load Environment
load_dotenv()

# Optional install check
if os.getenv("PLAYWRIGHT_INSTALL") == "true":
    # User comment: run `playwright install chromium` manually if needed
    pass

app = FastAPI()

# Global Browser State
PLAYWRIGHT_INSTANCE = None
BROWSER_INSTANCE = None
PAGE_INSTANCE = None

# --- Models ---
class LaunchRequest(BaseModel):
    headless: bool = True

class UrlRequest(BaseModel):
    url: str

class ClickRequest(BaseModel):
    selector: str

# --- Endpoints ---

# --- Helpers ---
async def ensure_browser(headless: bool = False):
    global PLAYWRIGHT_INSTANCE, BROWSER_INSTANCE, PAGE_INSTANCE
    if BROWSER_INSTANCE and PAGE_INSTANCE:
        return True
        
    try:
        if not PLAYWRIGHT_INSTANCE:
            PLAYWRIGHT_INSTANCE = await async_playwright().start()
            
        if not BROWSER_INSTANCE:
            BROWSER_INSTANCE = await PLAYWRIGHT_INSTANCE.chromium.launch(headless=headless)
            
        if not PAGE_INSTANCE:
            PAGE_INSTANCE = await BROWSER_INSTANCE.new_page()
            
        return True
    except Exception as e:
        print(f"Auto-launch failed: {e}")
        return False

# --- Endpoints ---

@app.post("/launch_browser")
async def launch_browser(req: LaunchRequest):
    global BROWSER_INSTANCE
    try:
        if BROWSER_INSTANCE:
            await BROWSER_INSTANCE.close() # Reboot
            BROWSER_INSTANCE = None
            
        await ensure_browser(headless=req.headless)
        return {"ok": True, "result": "Browser launched"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/go_to_url")
async def go_to_url(req: UrlRequest):
    global PAGE_INSTANCE
    await ensure_browser(headless=False) # Auto-launch visible for user
    
    if not PAGE_INSTANCE:
        return {"ok": False, "error": "Browser failed to launch"}
        
    try:
        await PAGE_INSTANCE.goto(req.url)
        title = await PAGE_INSTANCE.title()
        return {"ok": True, "result": {"title": title, "url": req.url}}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/click_element")
async def click_element(req: ClickRequest):
    global PAGE_INSTANCE
    await ensure_browser(headless=False)
    
    if not PAGE_INSTANCE:
        return {"ok": False, "error": "Browser not launched"}
    try:
        await PAGE_INSTANCE.click(req.selector)
        return {"ok": True, "result": f"Clicked {req.selector}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/read_page")
async def read_page():
    global PAGE_INSTANCE
    await ensure_browser(headless=False)

    if not PAGE_INSTANCE:
        return {"ok": False, "error": "Browser not launched"}
    try:
        content = await PAGE_INSTANCE.content()
        title = await PAGE_INSTANCE.title()
        return {"ok": True, "result": {"title": title, "content": content}}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/screenshot_page")
async def screenshot_page():
    global PAGE_INSTANCE
    await ensure_browser(headless=False)

    if not PAGE_INSTANCE:
        return {"ok": False, "error": "Browser not launched"}
    try:
        import base64
        screenshot_bytes = await PAGE_INSTANCE.screenshot()
        b64_str = base64.b64encode(screenshot_bytes).decode()
        return {"ok": True, "result": {"image": b64_str}}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/close")
async def close():
    global BROWSER_INSTANCE, PAGE_INSTANCE
    try:
        if BROWSER_INSTANCE:
            await BROWSER_INSTANCE.close()
        BROWSER_INSTANCE = None
        PAGE_INSTANCE = None
        return {"ok": True, "result": "Closed"}
    except Exception as e:
        return {"ok": False, "error": str(e)}

if __name__ == "__main__":
    import uvicorn
    host = os.getenv("BROWSER_SERVER_HOST", "127.0.0.1")
    port = int(os.getenv("BROWSER_SERVER_PORT", "9200"))
    uvicorn.run(app, host=host, port=port)
