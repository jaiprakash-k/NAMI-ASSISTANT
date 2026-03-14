# Run: pip install fastapi uvicorn python-dotenv websockets
# Start: python -m uvicorn bridge_server:app --host 127.0.0.1 --port 3000

import os
import json
import asyncio
import logging
from typing import Optional, Dict, List
from uuid import uuid4
from fastapi import FastAPI, HTTPException, Header, WebSocket, WebSocketDisconnect, status, Request
from fastapi.responses import JSONResponse
from dotenv import load_dotenv
from pydantic import BaseModel

# Configure logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger("BridgeServer")

# Load environment variables
load_dotenv()
BRIDGE_SHARED_SECRET = os.getenv("BRIDGE_SHARED_SECRET")

if not BRIDGE_SHARED_SECRET:
    logger.warning("BRIDGE_SHARED_SECRET not set in .env. Security is disabled (NOT RECOMMENDED).")

app = FastAPI(title="Nami VS Code Bridge")

# Global state
# We support one active WS client (the VS Code extension)
active_ws_client: Optional[WebSocket] = None
command_queue: asyncio.Queue = asyncio.Queue()
pending_acks: Dict[str, asyncio.Future] = {} 

class CommandRequest(BaseModel):
    action: str
    code: str
    filename: Optional[str] = None
    overwrite: bool = False
    cursor_insert: bool = False
    id: Optional[str] = None

@app.get("/health")
async def health_check():
    return {"ok": True, "result": "bridge alive"}

def verify_secret(secret_header: str):
    if not BRIDGE_SHARED_SECRET:
        return True
    if secret_header != BRIDGE_SHARED_SECRET:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid X-BRIDGE-SECRET"
        )

@app.post("/command")
async def post_command(
    cmd: CommandRequest, 
    x_bridge_secret: str = Header(None, alias="X-BRIDGE-SECRET")
):
    verify_secret(x_bridge_secret)
    
    # Ensure ID
    cmd_id = cmd.id if cmd.id else str(uuid4())
    payload = cmd.dict()
    payload["id"] = cmd_id
    
    logger.info(f"Received command {cmd.action} from {x_bridge_secret[:4] if x_bridge_secret else 'None'}...")
    preview = cmd.code[:200].replace("\n", " ") + "..." if len(cmd.code) > 200 else cmd.code
    logger.info(f"Code Preview: {preview}")

    global active_ws_client
    if active_ws_client:
        try:
            # Create a future to wait for ack
            ack_future = asyncio.get_event_loop().create_future()
            pending_acks[cmd_id] = ack_future
            
            await active_ws_client.send_json(payload)
            
            # Wait for ack with timeout
            try:
                ack_data = await asyncio.wait_for(ack_future, timeout=10.0)
                return {"ok": True, "result": "forwarded", "client_response": ack_data}
            except asyncio.TimeoutError:
                logger.error(f"Timeout waiting for ack for command {cmd_id}")
                return {"ok": False, "error": "client_timeout"}
            finally:
                pending_acks.pop(cmd_id, None)
                
        except Exception as e:
            logger.error(f"Error sending to WS client: {e}")
            active_ws_client = None # Assume broken
            # Fallback to queue...
    
    # If no client or send failed
    await command_queue.put(payload)
    return {"ok": True, "result": "queued"}

@app.post("/poll")
async def poll_commands(x_bridge_secret: str = Header(None, alias="X-BRIDGE-SECRET")):
    verify_secret(x_bridge_secret)
    
    try:
        if command_queue.empty():
            return {"ok": False, "error": "no_commands"}
        
        cmd = command_queue.get_nowait()
        return {"ok": True, "command": cmd}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    global active_ws_client
    
    # Basic auth via query param or header (FastAPI WS headers are tricky, using query param is easier for simple client)
    secret = websocket.query_params.get("secret")
    if BRIDGE_SHARED_SECRET and secret != BRIDGE_SHARED_SECRET:
        logger.warning(f"WS Connection rejected: Invalid secret {secret}")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    active_ws_client = websocket
    logger.info("WS Client Connected")
    
    try:
        while True:
            data = await websocket.receive_json()
            # Handle Acks
            if data.get("type") in ["ack", "confirm"]:
                cmd_id = data.get("id")
                if cmd_id and cmd_id in pending_acks:
                    future = pending_acks[cmd_id]
                    if not future.done():
                        future.set_result(data)
                elif cmd_id:
                     logger.warning(f"Received ack for unknown or timed-out command: {cmd_id}")
                    
    except WebSocketDisconnect:
        logger.info("WS Client Disconnected")
        active_ws_client = None
    except Exception as e:
        logger.error(f"WS Error: {e}")
        active_ws_client = None

if __name__ == "__main__":
    # For debugging
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=3000)
