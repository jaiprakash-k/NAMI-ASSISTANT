
import os
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from typing import List, Dict, Any
import json
import logging
from pydantic import BaseModel

# Setup Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("NamiUIServer")

app = FastAPI()

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self.last_state: Dict[str, Any] = {"status": "IDLE", "transcript": []}

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        # Send current state on connect
        await websocket.send_json(self.last_state)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast(self, message: Dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.error(f"Error broadcasting to client: {e}")
                
    async def update_state(self, updates: Dict):
        self.last_state.update(updates)
        await self.broadcast(self.last_state)

manager = ConnectionManager()

# --- API Endpoints ---

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            # Keep alive, maybe receive commands from UI in future
            data = await websocket.receive_text()
            # For now, UI is read-only mostly
    except WebSocketDisconnect:
        manager.disconnect(websocket)

# --- Chat Buffer ---
message_queue: List[str] = []

class ChatRequest(BaseModel):
    text: str

@app.post("/api/chat/send")
async def send_chat(req: ChatRequest):
    """Received from Frontend"""
    message_queue.append(req.text)
    return {"ok": True}

@app.get("/api/chat/receive")
async def receive_chat():
    """Called by main.py to poll for messages"""
    if not message_queue:
        return {"ok": True, "messages": []}
    
    # atomic pop all
    msgs = list(message_queue)
    message_queue.clear()
    return {"ok": True, "messages": msgs}

@app.post("/api/state")
async def set_state(state_update: Dict[str, Any]):
    """
    Called by main.py to update UI state.
    """
    await manager.update_state(state_update)
    return {"ok": True}

# --- Static Files ---
# Serve the React App build
FRONTEND_DIST = os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")

if os.path.exists(FRONTEND_DIST):
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
else:
    logger.warning(f"Frontend dist not found at {FRONTEND_DIST}. Run 'npm run build' in frontend/.")

if __name__ == "__main__":
    host = os.getenv("UI_SERVER_HOST", "127.0.0.1")
    port = int(os.getenv("UI_SERVER_PORT", "8000"))
    uvicorn.run(app, host=host, port=port)
