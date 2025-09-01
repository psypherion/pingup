from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
import uuid
import hashlib
import json
from datetime import datetime
from typing import Dict, List

app = FastAPI(
    title="Pingup API",
    description="Encrypted ephemeral chat with mutual code verification",
    version="2.0.1"
)

# In-memory connection manager (will be replaced with Redis later)
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}
        self.participant_codes: Dict[str, List[str]] = {}
    
    async def connect(self, websocket: WebSocket, room_id: str):
        await websocket.accept()
        if room_id not in self.active_connections:
            self.active_connections[room_id] = []
        self.active_connections[room_id].append(websocket)
    
    def disconnect(self, websocket: WebSocket, room_id: str):
        if room_id in self.active_connections:
            self.active_connections[room_id].remove(websocket)
    
    async def broadcast_to_room(self, room_id: str, message: dict):
        if room_id in self.active_connections:
            for connection in self.active_connections[room_id]:
                try:
                    await connection.send_text(json.dumps(message))
                except:
                    pass

manager = ConnectionManager()

# Health check endpoint
@app.get("/api/v1/health")
async def health_check():
    return JSONResponse({
        "status": "ok", 
        "service": "Pingup API",
        "version": "2.0.1",
        "timestamp": datetime.now().isoformat()
    })

# Channel creation
@app.post("/api/v1/channels/create")
async def create_channel():
    channel_id = str(uuid.uuid4())
    room_link = f"room_{channel_id[:8]}"
    
    return {
        "room_link": room_link,
        "channel_id": channel_id,
        "share_url": f"/r/{room_link}",
        "created_at": datetime.now().isoformat()
    }

# WebSocket endpoint for real-time communication
@app.websocket("/ws/{room_id}")
async def websocket_endpoint(websocket: WebSocket, room_id: str):
    await manager.connect(websocket, room_id)
    
    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            
            if message["type"] == "join_with_code":
                code = message["code"]
                code_hash = hashlib.sha256(code.encode()).hexdigest()
                
                # Simple duplicate code check (will be replaced with database)
                if room_id not in manager.participant_codes:
                    manager.participant_codes[room_id] = []
                
                if code_hash in manager.participant_codes[room_id]:
                    await websocket.send_text(json.dumps({
                        "type": "error",
                        "message": "Code already used by another participant"
                    }))
                else:
                    manager.participant_codes[room_id].append(code_hash)
                    participant_count = len(manager.participant_codes[room_id])
                    
                    # Broadcast participant joined
                    status_message = {
                        "type": "participant_joined",
                        "participant_count": participant_count,
                        "can_chat": participant_count >= 2,
                        "timestamp": datetime.now().isoformat()
                    }
                    
                    await manager.broadcast_to_room(room_id, status_message)
            
            elif message["type"] == "send_message":
                # Broadcast message to all participants in room
                chat_message = {
                    "type": "new_message",
                    "content": message["content"],
                    "timestamp": datetime.now().isoformat(),
                    "sender": "Anonymous"
                }
                await manager.broadcast_to_room(room_id, chat_message)
                
    except WebSocketDisconnect:
        manager.disconnect(websocket, room_id)

# Serve static files (for development)
@app.get("/r/{room_id}")
async def get_room(room_id: str):
    # This will serve the frontend for room access
    return HTMLResponse(f"""
    <!DOCTYPE html>
    <html>
    <head><title>Pingup Room {room_id}</title></head>
    <body>
        <h1>Room: {room_id}</h1>
        <p>Frontend will be served here</p>
        <script>
            console.log('Room ID:', '{room_id}');
        </script>
    </body>
    </html>
    """)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
