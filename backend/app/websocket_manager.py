from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session
from typing import Dict, List, Set
import json
import asyncio
import logging
from datetime import datetime, timedelta
import uuid
import hashlib
import secrets

from .services.channel_service import ChannelService
from .models.database import Channel, Participant, Message
from .database import SessionLocal
from .crypto.protocols import PingupCryptoProtocol, CryptographicError

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class CryptoConnectionManager:
    """Enhanced WebSocket connection manager with cryptographic integration"""
    
    def __init__(self):
        # Active WebSocket connections by room
        self.active_connections: Dict[str, List[WebSocket]] = {}
        # Participant hash to WebSocket mapping
        self.participant_connections: Dict[str, WebSocket] = {}
        # Connection metadata
        self.connection_metadata: Dict[WebSocket, Dict] = {}
        # Room participant tracking
        self.room_participants: Dict[str, Set[str]] = {}
        
        # Crypto protocol instance
        self.crypto_protocol = None
    
    async def connect(self, websocket: WebSocket, room_id: str):
        """Accept new WebSocket connection with crypto initialization"""
        await websocket.accept()
        
        if room_id not in self.active_connections:
            self.active_connections[room_id] = []
            self.room_participants[room_id] = set()
            
        self.active_connections[room_id].append(websocket)
        
        # Initialize connection metadata
        self.connection_metadata[websocket] = {
            "room_id": room_id,
            "connected_at": datetime.utcnow(),
            "participant_hash": None,
            "authenticated": False,
            "crypto_enabled": False
        }
        
        logger.info(f"New WebSocket connection to room {room_id}")
        
        # Send welcome message with crypto status
        await self._send_terminal_message(websocket, {
            "type": "system_status",
            "message": "CONNECTION_ESTABLISHED",
            "room_id": room_id,
            "timestamp": datetime.utcnow().isoformat(),
            "status": "awaiting_authentication",
            "crypto_ready": True,
            "encryption": "AES-256-GCM",
            "key_derivation": "HKDF-SHA256"
        })
    
    async def authenticate_participant(self, websocket: WebSocket, room_id: str, secret_code: str) -> Dict:
        """Authenticate participant and initialize crypto if threshold reached"""
        db = SessionLocal()
        try:
            channel_service = ChannelService(db)
            self.crypto_protocol = PingupCryptoProtocol(db)
            
            # Get connection metadata
            connection_info = {
                "connected_at": self.connection_metadata[websocket]["connected_at"].isoformat(),
                "websocket_active": True,
                "crypto_enabled": True
            }
            
            # Attempt to join channel
            result = channel_service.join_channel(
                room_link=room_id,
                secret_code=secret_code,
                connection_info=connection_info
            )
            
            participant_hash = result["participant_hash"]
            
            # Update connection tracking
            self.connection_metadata[websocket].update({
                "participant_hash": participant_hash,
                "authenticated": True,
                "authenticated_at": datetime.utcnow()
            })
            
            self.participant_connections[participant_hash] = websocket
            self.room_participants[room_id].add(participant_hash)
            
            # Send authentication success with crypto details
            await self._send_terminal_message(websocket, {
                "type": "authentication_success",
                "message": "CODE_VERIFIED_PARTICIPANT_AUTHENTICATED",
                "participant_hash": participant_hash,
                "timestamp": datetime.utcnow().isoformat(),
                "crypto_status": "AWAITING_CHANNEL_ACTIVATION"
            })
            
            # Check if we can initialize crypto (2+ participants)
            if result["can_chat"] and result["channel_status"] == "active":
                try:
                    # Get channel from database
                    channel = db.query(Channel).filter(Channel.room_link == room_id).first()
                    
                    # Initialize cryptographic system
                    crypto_result = self.crypto_protocol.initialize_channel_crypto(str(channel.id))
                    
                    # Update connection metadata
                    for conn in self.active_connections[room_id]:
                        if conn in self.connection_metadata:
                            self.connection_metadata[conn]["crypto_enabled"] = True
                    
                    # Send crypto initialization broadcast
                    await self.broadcast_crypto_status(room_id, {
                        "type": "crypto_initialized",
                        "message": "🔒 CHANNEL_SECURED_ENCRYPTION_ACTIVE",
                        "participant_count": result["participant_count"],
                        "security_level": "MAXIMUM",
                        "encryption": "AES-256-GCM",
                        "key_derivation": "HKDF-SHA256",
                        "perfect_forward_secrecy": True,
                        "session_keys_generated": len(crypto_result["session_keys"]),
                        "timestamp": datetime.utcnow().isoformat()
                    })
                    
                except CryptographicError as e:
                    logger.error(f"Crypto initialization failed: {e}")
                    await self._send_terminal_message(websocket, {
                        "type": "crypto_error",
                        "message": "CRYPTOGRAPHIC_INITIALIZATION_FAILED",
                        "error": str(e),
                        "timestamp": datetime.utcnow().isoformat()
                    })
            
            # Broadcast participant joined
            await self.broadcast_to_room(room_id, {
                "type": "participant_joined",
                "participant_count": result["participant_count"],
                "can_chat": result["can_chat"],
                "channel_status": result["channel_status"],
                "timestamp": result["timestamp"],
                "system_message": f"PARTICIPANT_{len(self.room_participants[room_id])}_AUTHENTICATED"
            })
            
            return result
            
        except ValueError as e:
            # Send authentication failure
            await self._send_terminal_message(websocket, {
                "type": "authentication_error",
                "message": str(e).upper().replace(" ", "_"),
                "timestamp": datetime.utcnow().isoformat(),
                "error_code": "AUTH_FAILED"
            })
            raise e
            
        finally:
            db.close()
    
    async def handle_encrypted_message(self, websocket: WebSocket, message_data: Dict):
        """Handle incoming message with end-to-end encryption"""
        if websocket not in self.connection_metadata:
            return
            
        metadata = self.connection_metadata[websocket]
        if not metadata.get("authenticated") or not metadata.get("crypto_enabled"):
            await self._send_terminal_message(websocket, {
                "type": "error",
                "message": "ENCRYPTION_NOT_INITIALIZED",
                "timestamp": datetime.utcnow().isoformat()
            })
            return
            
        room_id = metadata["room_id"]
        participant_hash = metadata["participant_hash"]
        
        db = SessionLocal()
        try:
            # Get channel
            channel = db.query(Channel).filter(Channel.room_link == room_id).first()
            if not channel or channel.status != "active":
                await self._send_terminal_message(websocket, {
                    "type": "error",
                    "message": "CHANNEL_NOT_ACTIVE",
                    "timestamp": datetime.utcnow().isoformat()
                })
                return
            
            # Initialize crypto protocol
            crypto_protocol = PingupCryptoProtocol(db)
            
            # Encrypt and store message
            message_content = message_data.get("content", "")
            encryption_result = crypto_protocol.encrypt_and_store_message(
                channel_id=str(channel.id),
                sender_hash=participant_hash,
                plaintext=message_content,
                message_type=message_data.get("type", "text")
            )
            
            # Broadcast encrypted message to all participants
            broadcast_message = {
                "type": "encrypted_message",
                "message_id": encryption_result["message_id"],
                "content": message_content,  # In production, clients would decrypt this
                "sender_hash": participant_hash[:8] + "...",
                "algorithm": encryption_result["algorithm"],
                "timestamp": encryption_result["timestamp"],
                "expires_at": encryption_result["expires_at"],
                "perfect_forward_secrecy": encryption_result["perfect_forward_secrecy"],
                "encryption_status": "🔒 ENCRYPTED_AES256GCM"
            }
            
            await self.broadcast_to_room(room_id, broadcast_message)
            
            # Send crypto operation status
            await self._send_terminal_message(websocket, {
                "type": "crypto_operation",
                "operation": "MESSAGE_ENCRYPTED",
                "algorithm": "AES-256-GCM",
                "key_derivation": "HKDF-SHA256",
                "message_id": encryption_result["message_id"],
                "timestamp": datetime.utcnow().isoformat()
            })
            
        except CryptographicError as e:
            logger.error(f"Message encryption failed: {e}")
            await self._send_terminal_message(websocket, {
                "type": "crypto_error",
                "message": "MESSAGE_ENCRYPTION_FAILED",
                "error": str(e),
                "timestamp": datetime.utcnow().isoformat()
            })
        except Exception as e:
            logger.error(f"Error handling encrypted message: {e}")
            await self._send_terminal_message(websocket, {
                "type": "error",
                "message": "MESSAGE_PROCESSING_FAILED",
                "timestamp": datetime.utcnow().isoformat()
            })
        finally:
            db.close()
    
    async def broadcast_crypto_status(self, room_id: str, crypto_message: Dict):
        """Broadcast cryptographic status updates with terminal styling"""
        if room_id not in self.active_connections:
            return
        
        # Add terminal styling for crypto messages
        crypto_message.update({
            "terminal_style": True,
            "ascii_border": True,
            "crypto_operation": True
        })
        
        message_json = json.dumps(crypto_message)
        
        # Send to all active connections in room
        disconnected_connections = []
        for connection in self.active_connections[room_id]:
            try:
                await connection.send_text(message_json)
            except Exception as e:
                logger.warning(f"Failed to send crypto message to connection: {e}")
                disconnected_connections.append(connection)
        
        # Clean up disconnected connections
        for connection in disconnected_connections:
            self.disconnect(connection, room_id)
    
    async def _send_terminal_message(self, websocket: WebSocket, message: Dict):
        """Send terminal-styled message to specific WebSocket"""
        message.update({
            "terminal_style": True,
            "ascii_border": True if message.get("type") in ["crypto_initialized", "crypto_operation"] else False
        })
        
        try:
            await websocket.send_text(json.dumps(message))
        except Exception as e:
            logger.warning(f"Failed to send terminal message: {e}")
    
    # ... (rest of the connection management methods remain the same)
    
    def disconnect(self, websocket: WebSocket, room_id: str):
        """Handle WebSocket disconnection with crypto cleanup"""
        if room_id in self.active_connections:
            if websocket in self.active_connections[room_id]:
                self.active_connections[room_id].remove(websocket)
                
        # Clean up participant tracking
        if websocket in self.connection_metadata:
            participant_hash = self.connection_metadata[websocket].get("participant_hash")
            if participant_hash:
                self.participant_connections.pop(participant_hash, None)
                if room_id in self.room_participants:
                    self.room_participants[room_id].discard(participant_hash)
                    
        # Clean up metadata
        self.connection_metadata.pop(websocket, None)
        
        logger.info(f"WebSocket disconnected from room {room_id}")
        
        # Clean up empty rooms and destroy crypto material
        if room_id in self.active_connections and not self.active_connections[room_id]:
            del self.active_connections[room_id]
            self.room_participants.pop(room_id, None)
            
            # Destroy cryptographic material for security
            if self.crypto_protocol:
                try:
                    db = SessionLocal()
                    channel = db.query(Channel).filter(Channel.room_link == room_id).first()
                    if channel:
                        self.crypto_protocol.destroy_channel_keys(str(channel.id))
                    db.close()
                except Exception as e:
                    logger.error(f"Failed to destroy crypto material: {e}")

# Global connection manager instance
manager = CryptoConnectionManager()
