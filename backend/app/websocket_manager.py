from fastapi import WebSocket
from datetime import datetime
from typing import Dict, List, Set
import json, logging

from .database import SessionLocal
from .services.channel_service import ChannelService
from .models.database import Channel
from .crypto.protocols import PingupCryptoProtocol, CryptographicError

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class CryptoConnectionManager:
    """WebSocket connection manager with end-to-end encryption support"""

    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}
        self.connection_metadata: Dict[WebSocket, Dict] = {}
        self.room_participants: Dict[str, Set[str]] = {}
        self.participant_connections: Dict[str, WebSocket] = {}
        self.crypto_protocol: PingupCryptoProtocol | None = None

    # ---------- Internal Utilities --------------------------------------------
    async def _broadcast(self, room: str, msg: dict):
        """Send message to all active connections in a room"""
        if room not in self.active_connections:
            return
        dead: list[WebSocket] = []
        data = json.dumps(msg)
        for ws in self.active_connections[room]:
            try:
                await ws.send_text(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws, room)

    async def broadcast_to_room(self, room: str, msg: dict):
        """Legacy compatibility method"""
        await self._broadcast(room, msg)

    async def _send_terminal(self, ws: WebSocket, msg: dict):
        """Send terminal-styled message to specific WebSocket"""
        msg.update({
            "terminal_style": True,
            "ascii_border": msg.get("type") in {"crypto_initialized", "crypto_operation"},
        })
        try:
            await ws.send_text(json.dumps(msg))
        except Exception as e:
            logger.warning(f"Failed to send terminal message: {e}")

    # ---------- Connection Lifecycle ------------------------------------------
    async def connect(self, ws: WebSocket, room: str):
        """Accept new WebSocket connection and send welcome message"""
        await ws.accept()
        
        # Initialize room tracking
        if room not in self.active_connections:
            self.active_connections[room] = []
            self.room_participants[room] = set()
            
        self.active_connections[room].append(ws)
        
        # Track connection metadata
        self.connection_metadata[ws] = {
            "room_id": room,
            "connected_at": datetime.utcnow(),
            "participant_hash": None,
            "authenticated": False,
            "crypto_enabled": False
        }
        
        logger.info(f"New WebSocket in room {room}")
        
        # Send welcome message
        await self._send_terminal(ws, {
            "type": "system_status",
            "message": "CONNECTION_ESTABLISHED",
            "room_id": room,
            "timestamp": datetime.utcnow().isoformat(),
            "status": "awaiting_authentication",
            "crypto_ready": True,
            "encryption": "AES-256-GCM",
            "key_derivation": "HKDF-SHA256",
        })

    def disconnect(self, ws: WebSocket, room: str):
        """Handle WebSocket disconnection and cleanup"""
        # Remove from active connections
        if room in self.active_connections and ws in self.active_connections[room]:
            self.active_connections[room].remove(ws)
            
        # Clean up metadata and participant tracking
        meta = self.connection_metadata.pop(ws, {})
        p_hash = meta.get("participant_hash")
        if p_hash:
            self.participant_connections.pop(p_hash, None)
            if room in self.room_participants:
                self.room_participants[room].discard(p_hash)
                
        logger.info(f"WebSocket disconnected from room {room}")
        
        # Clean up empty rooms
        if room in self.active_connections and not self.active_connections[room]:
            del self.active_connections[room]
            self.room_participants.pop(room, None)

    # ---------- Authentication & Crypto Bootstrap ----------------------------
    async def authenticate_participant(self, ws: WebSocket, room: str, code: str):
        """Authenticate participant and initialize crypto when threshold reached"""
        db = SessionLocal()
        try:
            service = ChannelService(db)
            self.crypto_protocol = PingupCryptoProtocol(db)
            
            # Attempt to join channel
            connection_info = {
                "connected_at": self.connection_metadata[ws]["connected_at"].isoformat(),
                "websocket_active": True,
                "crypto_enabled": True
            }
            
            result = service.join_channel(
                room_link=room,
                secret_code=code,
                connection_info=connection_info
            )
            
            p_hash = result["participant_hash"]
            
            # Update connection tracking
            self.connection_metadata[ws].update({
                "participant_hash": p_hash,
                "authenticated": True,
                "authenticated_at": datetime.utcnow(),
            })
            self.participant_connections[p_hash] = ws
            self.room_participants[room].add(p_hash)
            
            # Send authentication success
            await self._send_terminal(ws, {
                "type": "authentication_success",
                "message": "CODE_VERIFIED_PARTICIPANT_AUTHENTICATED",
                "participant_hash": p_hash,
                "timestamp": datetime.utcnow().isoformat(),
                "crypto_status": "AWAITING_CHANNEL_ACTIVATION",
            })
            
            # Initialize crypto when threshold reached (2+ participants)
            if result["can_chat"] and result["channel_status"] == "active":
                try:
                    channel = db.query(Channel).filter(Channel.room_link == room).first()
                    crypto_res = self.crypto_protocol.initialize_channel_crypto(str(channel.id))
                    
                    # Mark all connections in room as crypto-enabled
                    for conn in self.active_connections[room]:
                        if conn in self.connection_metadata:
                            self.connection_metadata[conn]["crypto_enabled"] = True
                    
                    # Broadcast crypto initialization
                    await self.broadcast_crypto_status(room, {
                        "type": "crypto_initialized",
                        "message": "🔒 CHANNEL_SECURED_ENCRYPTION_ACTIVE",
                        "participant_count": result["participant_count"],
                        "security_level": "MAXIMUM",
                        "encryption": "AES-256-GCM",
                        "key_derivation": "HKDF-SHA256",
                        "perfect_forward_secrecy": True,
                        "session_keys_generated": len(crypto_res["session_keys"]),
                        "timestamp": datetime.utcnow().isoformat(),
                    })
                    
                except CryptographicError as e:
                    logger.error(f"Crypto initialization failed: {e}")
                    await self._send_terminal(ws, {
                        "type": "crypto_error",
                        "message": "CRYPTOGRAPHIC_INITIALIZATION_FAILED",
                        "error": str(e),
                        "timestamp": datetime.utcnow().isoformat(),
                    })
            
            # Broadcast participant joined
            await self._broadcast(room, {
                "type": "participant_joined",
                "participant_count": result["participant_count"],
                "can_chat": result["can_chat"],
                "channel_status": result["channel_status"],
                "timestamp": result["timestamp"],
                "system_message": f"PARTICIPANT_{len(self.room_participants[room])}_AUTHENTICATED",
            })
            
            return result
            
        except ValueError as e:
            await self._send_terminal(ws, {
                "type": "authentication_error",
                "message": str(e).upper().replace(" ", "_"),
                "timestamp": datetime.utcnow().isoformat(),
                "error_code": "AUTH_FAILED",
            })
            raise e
        finally:
            db.close()

    async def broadcast_crypto_status(self, room: str, msg: dict):
        """Broadcast cryptographic status updates with terminal styling"""
        msg.update({
            "terminal_style": True,
            "ascii_border": True,
            "crypto_operation": True,
        })
        await self._broadcast(room, msg)

    # ---------- Encrypted Messaging -------------------------------------------
    async def handle_encrypted_message(self, ws: WebSocket, data: dict):
        """Handle incoming message using the same crypto protocol instance"""
        meta = self.connection_metadata.get(ws)
        if not (meta and meta["authenticated"] and meta["crypto_enabled"]):
            await self._send_terminal(ws, {
                "type": "error",
                "message": "ENCRYPTION_NOT_INITIALIZED",
                "timestamp": datetime.utcnow().isoformat(),
            })
            return

        room, p_hash = meta["room_id"], meta["participant_hash"]
        logger.info(f"Processing encrypted message: room={room}, participant={p_hash[:8]}...")
        
        db = SessionLocal()
        try:
            channel = db.query(Channel).filter(Channel.room_link == room).first()
            if not channel:
                logger.error(f"Channel not found for room {room}")
                await self._send_terminal(ws, {
                    "type": "error",
                    "message": "CHANNEL_NOT_FOUND",
                    "timestamp": datetime.utcnow().isoformat(),
                })
                return
                
            logger.info(f"Channel found: id={channel.id}, status={channel.status}")
            
            if channel.status != "active":
                logger.warning(f"Channel {channel.id} is not active: {channel.status}")
                await self._send_terminal(ws, {
                    "type": "error",
                    "message": "CHANNEL_NOT_ACTIVE",
                    "timestamp": datetime.utcnow().isoformat(),
                })
                return

            # Use the existing crypto protocol instance (don't create new one!)
            if self.crypto_protocol is None:
                self.crypto_protocol = PingupCryptoProtocol(db)
                
            engine = self.crypto_protocol  # Reuse the same instance that has the keys
            message_content = data.get("content", "")
            logger.info(f"Attempting to encrypt message: '{message_content}' for channel {channel.id}")
            
            # Try encryption with the same instance that has the keys
            try:
                enc = engine.encrypt_and_store_message(
                    channel_id=str(channel.id),
                    sender_hash=p_hash,
                    plaintext=message_content,
                    message_type=data.get("type", "text"),
                )
                logger.info(f"Encryption successful: message_id={enc['message_id']}")
                
            except CryptographicError as e:
                error_msg = str(e)
                logger.error(f"CryptographicError: {error_msg}")
                
                if "Channel crypto not initialized" in error_msg:
                    logger.warning(f"Re-initializing crypto for channel {channel.id}")
                    # Re-initialize using the SAME protocol instance
                    engine.initialize_channel_crypto(str(channel.id))
                    enc = engine.encrypt_and_store_message(
                        channel_id=str(channel.id),
                        sender_hash=p_hash,
                        plaintext=message_content,
                        message_type=data.get("type", "text"),
                    )
                    logger.info(f"Retry encryption successful: message_id={enc['message_id']}")
                else:
                    logger.error(f"Non-recoverable crypto error: {error_msg}")
                    raise

            # Broadcast successful encryption
            await self._broadcast(room, {
                "type": "encrypted_message",
                "message_id": enc["message_id"],
                "content": message_content,
                "sender_hash": p_hash[:8] + "...",
                "algorithm": enc["algorithm"],
                "timestamp": enc["timestamp"],
                "expires_at": enc["expires_at"],
                "perfect_forward_secrecy": enc["perfect_forward_secrecy"],
                "encryption_status": "🔒 ENCRYPTED_AES256GCM",
            })
            
            await self._send_terminal(ws, {
                "type": "crypto_operation",
                "operation": "MESSAGE_ENCRYPTED",
                "algorithm": "AES-256-GCM",
                "key_derivation": "HKDF-SHA256",
                "message_id": enc["message_id"],
                "timestamp": datetime.utcnow().isoformat(),
            })
            
            logger.info(f"Message broadcast successful for channel {channel.id}")
            
        except CryptographicError as e:
            logger.error(f"Final crypto error: {e}")
            await self._send_terminal(ws, {
                "type": "crypto_error",
                "message": "MESSAGE_ENCRYPTION_FAILED",
                "error": str(e),
                "timestamp": datetime.utcnow().isoformat(),
            })
        except Exception as e:
            logger.error(f"Unexpected error in message handling: {e}")
            logger.error("Full traceback:", exc_info=True)
            await self._send_terminal(ws, {
                "type": "error",
                "message": "MESSAGE_PROCESSING_FAILED",
                "error": str(e),
                "timestamp": datetime.utcnow().isoformat(),
            })
        finally:
            db.close()


# Global connection manager instance
manager = CryptoConnectionManager()
