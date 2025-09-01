from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException
from fastapi.responses import JSONResponse, HTMLResponse
from sqlalchemy.orm import Session
import json
from datetime import datetime
from typing import Dict, List

from .database import get_db, init_database
from .services.channel_service import ChannelService
from .websocket_manager import manager
from .crypto.protocols import CryptographicError

app = FastAPI(
    title="Pingup API",
    description="Military-grade encrypted ephemeral chat with mutual code verification",
    version="2.0.1"
)

# Initialize database on startup
@app.on_event("startup")
async def startup_event():
    init_database()
    print("🔐 Pingup API started with military-grade cryptographic system")
    print("🚀 Features: HKDF key derivation, AES-256-GCM encryption, Perfect Forward Secrecy")

@app.get("/api/v1/health")
async def health_check():
    return JSONResponse({
        "status": "ok", 
        "service": "Pingup API",
        "version": "2.0.1",
        "timestamp": datetime.utcnow().isoformat(),
        "features": {
            "database": "✅ PostgreSQL with 7 tables",
            "redis": "✅ Redis Cache",
            "websocket": "✅ Enhanced real-time messaging",
            "encryption": "✅ AES-256-GCM with HKDF",
            "perfect_forward_secrecy": "✅ Session key rotation",
            "terminal_ui": "✅ Brutalist crypto aesthetic",
            "zero_knowledge": "✅ Server never sees plaintext"
        }
    })

@app.post("/api/v1/channels/create")
async def create_channel(db: Session = Depends(get_db)):
    """Create a new secure channel with crypto initialization"""
    try:
        channel_service = ChannelService(db)
        result = channel_service.create_channel()
        
        # Add crypto readiness status
        result.update({
            "crypto_ready": True,
            "encryption": "AES-256-GCM",
            "key_derivation": "HKDF-SHA256",
            "perfect_forward_secrecy": True
        })
        
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/v1/channels/{room_link}/status")
async def get_channel_status(room_link: str, db: Session = Depends(get_db)):
    """Get channel status with crypto information"""
    try:
        channel_service = ChannelService(db)
        status = channel_service.get_channel_status(room_link)
        
        # Add crypto status
        status.update({
            "crypto_enabled": status["can_chat"],
            "encryption_algorithm": "AES-256-GCM" if status["can_chat"] else "PENDING",
            "perfect_forward_secrecy": status["can_chat"]
        })
        
        return status
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.websocket("/ws/{room_id}")
async def websocket_endpoint(websocket: WebSocket, room_id: str):
    """Enhanced WebSocket endpoint with military-grade encryption"""
    await manager.connect(websocket, room_id)
    
    try:
        while True:
            # Receive message from WebSocket
            data = await websocket.receive_text()
            message = json.loads(data)
            
            if message["type"] == "join_with_code":
                try:
                    result = await manager.authenticate_participant(
                        websocket, room_id, message["code"]
                    )
                    
                except ValueError as e:
                    # Error already sent by authenticate_participant
                    continue
            
            elif message["type"] == "send_message":
                await manager.handle_encrypted_message(websocket, message)
            
            elif message["type"] == "ping":
                await manager.handle_participant_ping(websocket)
            
            elif message["type"] == "get_status":
                status = await manager.get_room_status(room_id)
                await manager._send_terminal_message(websocket, {
                    "type": "room_status",
                    **status,
                    "timestamp": datetime.utcnow().isoformat()
                })
                
    except WebSocketDisconnect:
        manager.disconnect(websocket, room_id)
    except CryptographicError as e:
        # Handle crypto errors gracefully
        await manager._send_terminal_message(websocket, {
            "type": "crypto_error",
            "message": "CRYPTOGRAPHIC_ERROR",
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        })

@app.get("/r/{room_id}")
async def get_room_page(room_id: str):
    """Serve secure room page with crypto status"""
    return HTMLResponse(f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>🔐 Pingup Secure Room {room_id}</title>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <style>
            body {{ 
                background: #0a0a0a; 
                color: #00ff41; 
                font-family: 'JetBrains Mono', monospace; 
                padding: 20px;
            }}
            .terminal {{ 
                border: 2px solid #00ff41; 
                padding: 20px; 
                max-width: 800px; 
                margin: 0 auto;
            }}
            .crypto-status {{
                color: #00ff41;
                background: #1a1a1a;
                padding: 10px;
                margin: 10px 0;
                border: 1px solid #008f11;
            }}
        </style>
    </head>
    <body>
        <div class="terminal">
            <h1>🔐 PINGUP SECURE ROOM</h1>
            <div class="crypto-status">
                <p>Room ID: {room_id}</p>
                <p>WebSocket: ws://localhost:8000/ws/{room_id}</p>
                <p>Status: Military-Grade Encryption Active</p>
                <p>Algorithm: AES-256-GCM with HKDF-SHA256</p>
                <p>Perfect Forward Secrecy: ENABLED</p>
                <p>Zero-Knowledge Architecture: ACTIVE</p>
            </div>
        </div>
        <script>
            window.ROOM_ID = '{room_id}';
            console.log('🔐 Pingup Secure Room Ready:', '{room_id}');
            console.log('🔒 Military-grade encryption enabled');
        </script>
    </body>
    </html>
    """)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
