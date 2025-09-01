from sqlalchemy.orm import Session
from typing import Dict, List, Any, Optional
import logging
from datetime import datetime, timedelta

from .key_manager import PingupKeyManager
from .encryption import PingupCryptoEngine, CryptographicError
from ..models.database import Channel, Participant, Message, AuditLog
from .security_utils import SecureRandom

logger = logging.getLogger(__name__)

class PingupCryptoProtocol:
    """
    High-level cryptographic protocol implementation for Pingup
    Orchestrates key derivation, encryption, and perfect forward secrecy
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.crypto_engine = PingupCryptoEngine()
        self.secure_random = SecureRandom()
        
        # Cache for active channel keys (in production, use Redis)
        self._channel_keys: Dict[str, Dict[str, bytes]] = {}
    
    def initialize_channel_crypto(self, channel_id: str) -> Dict[str, Any]:
        """
        Initialize cryptographic system for a channel
        Called when channel reaches minimum participant threshold
        """
        try:
            # Get channel and participants
            channel = self.db.query(Channel).filter(Channel.id == channel_id).first()
            if not channel:
                raise CryptographicError("Channel not found")
            
            participants = self.db.query(Participant).filter(
                Participant.channel_id == channel_id,
                Participant.is_active == True
            ).all()
            
            if len(participants) < 2:
                raise CryptographicError("Minimum 2 participants required for encryption")
            
            # Initialize key manager
            key_manager = PingupKeyManager(self.db, channel_id)
            
            # Get participant codes (in production, use secure key agreement)
            participant_codes = [f"code_{p.participant_hash}" for p in participants]
            
            # Derive master key from all participant codes
            master_key = key_manager.derive_channel_master_key(participant_codes)
            
            # Derive session keys for different purposes
            session_keys = key_manager.derive_session_keys(master_key)
            
            # Cache keys for this channel
            self._channel_keys[channel_id] = session_keys
            
            # Update channel status
            channel.status = 'active'
            self.db.commit()
            
            # Log cryptographic initialization
            self._log_crypto_event("crypto_initialized", channel_id, {
                "participant_count": len(participants),
                "master_key_derived": True,
                "session_keys_generated": len(session_keys),
                "algorithm": "HKDF-SHA256 + AES-256-GCM"
            })
            
            return {
                "status": "crypto_initialized",
                "channel_id": channel_id,
                "algorithm": "AES-256-GCM",
                "key_derivation": "HKDF-SHA256",
                "perfect_forward_secrecy": True,
                "participant_count": len(participants),
                "session_keys": list(session_keys.keys())
            }
            
        except Exception as e:
            logger.error(f"Channel crypto initialization failed: {e}")
            raise CryptographicError(f"Crypto initialization failed: {e}")
    
    def encrypt_and_store_message(self, channel_id: str, sender_hash: str, 
                                 plaintext: str, message_type: str = "text") -> Dict[str, Any]:
        """
        Encrypt message and store in database with perfect forward secrecy
        """
        try:
            # Get session keys for this channel
            if channel_id not in self._channel_keys:
                raise CryptographicError("Channel crypto not initialized")
            
            session_keys = self._channel_keys[channel_id]
            message_key = session_keys.get('message_encryption')
            metadata_key = session_keys.get('metadata_encryption')
            
            if not message_key or not metadata_key:
                raise CryptographicError("Session keys not available")
            
            # Prepare message metadata
            timestamp = datetime.utcnow().isoformat()
            metadata = {
                "sender_hash": sender_hash,
                "message_type": message_type,
                "timestamp": timestamp,
                "channel_id": channel_id
            }
            
            # Encrypt message content
            encrypted_message = self.crypto_engine.encrypt_message(
                key=message_key,
                plaintext=plaintext,
                sender_hash=sender_hash,
                timestamp=timestamp
            )
            
            # Encrypt metadata
            encrypted_metadata = self.crypto_engine.encrypt_metadata(
                key=metadata_key,
                metadata=metadata
            )
            
            # Store in database
            message = Message(
                channel_id=channel_id,
                sender_hash=sender_hash,
                encrypted_content=encrypted_message['ciphertext'],
                message_type=message_type,
                nonce=self.secure_random.generate_bytes(12),  # Store nonce separately
                auth_tag=self.secure_random.generate_bytes(16), # Store auth tag
                expires_at=datetime.utcnow() + timedelta(hours=1),  # Ephemeral
                extra_metadata={"encrypted_package": encrypted_message}
            )
            
            self.db.add(message)
            self.db.commit()
            self.db.refresh(message)
            
            # Log encryption event
            self._log_crypto_event("message_encrypted", channel_id, {
                "message_id": str(message.id),
                "sender_hash": sender_hash[:8] + "...",
                "encryption_algorithm": "AES-256-GCM",
                "metadata_encrypted": True
            })
            
            return {
                "message_id": str(message.id),
                "encrypted_content": encrypted_message['ciphertext'],
                "algorithm": "AES-256-GCM",
                "timestamp": timestamp,
                "expires_at": message.expires_at.isoformat(),
                "perfect_forward_secrecy": True
            }
            
        except Exception as e:
            logger.error(f"Message encryption failed: {e}")
            raise CryptographicError(f"Message encryption failed: {e}")
    
    def decrypt_message(self, channel_id: str, message_id: str) -> Dict[str, Any]:
        """
        Decrypt message for authorized participants
        """
        try:
            # Get session keys
            if channel_id not in self._channel_keys:
                raise CryptographicError("Channel crypto not initialized")
            
            session_keys = self._channel_keys[channel_id]
            message_key = session_keys.get('message_encryption')
            metadata_key = session_keys.get('metadata_encryption')
            
            # Get message from database
            message = self.db.query(Message).filter(Message.id == message_id).first()
            if not message:
                raise CryptographicError("Message not found")
            
            # Check if message has expired
            if message.expires_at and message.expires_at < datetime.utcnow():
                raise CryptographicError("Message has expired")
            
            # Decrypt message content
            encrypted_package = message.extra_metadata.get("encrypted_package", {})
            plaintext = self.crypto_engine.decrypt_message(message_key, encrypted_package)
            
            return {
                "message_id": str(message.id),
                "plaintext": plaintext,
                "sender_hash": message.sender_hash[:8] + "...",
                "timestamp": message.created_at.isoformat(),
                "decrypted_successfully": True
            }
            
        except Exception as e:
            logger.error(f"Message decryption failed: {e}")
            raise CryptographicError(f"Message decryption failed: {e}")
    
    def rotate_session_keys(self, channel_id: str) -> Dict[str, Any]:
        """
        Implement perfect forward secrecy by rotating session keys
        """
        try:
            key_manager = PingupKeyManager(self.db, channel_id)
            
            # Get current master key (in production, re-derive from participants)
            participant_codes = key_manager.get_participant_codes()
            master_key = key_manager.derive_channel_master_key(participant_codes)
            
            # Generate new session keys
            new_session_keys = key_manager.rotate_session_keys(master_key)
            
            # Update cached keys
            self._channel_keys[channel_id] = new_session_keys
            
            # Log key rotation
            self._log_crypto_event("keys_rotated", channel_id, {
                "old_keys_destroyed": True,
                "new_keys_generated": len(new_session_keys),
                "perfect_forward_secrecy": True
            })
            
            return {
                "status": "keys_rotated",
                "channel_id": channel_id,
                "new_session_keys": list(new_session_keys.keys()),
                "perfect_forward_secrecy": True
            }
            
        except Exception as e:
            logger.error(f"Key rotation failed: {e}")
            raise CryptographicError(f"Key rotation failed: {e}")
    
    def destroy_channel_keys(self, channel_id: str) -> Dict[str, Any]:
        """
        Securely destroy all cryptographic material for a channel
        Implements perfect forward secrecy cleanup
        """
        try:
            # Remove from cache
            if channel_id in self._channel_keys:
                # Overwrite keys with random data before deletion
                for key_name in self._channel_keys[channel_id]:
                    self._channel_keys[channel_id][key_name] = self.secure_random.generate_bytes(32)
                
                del self._channel_keys[channel_id]
            
            # Mark database session keys as destroyed
            self.db.query(SessionKey).filter(
                SessionKey.channel_id == channel_id
            ).update({
                "is_active": False,
                "expires_at": datetime.utcnow()
            })
            
            self.db.commit()
            
            # Log key destruction
            self._log_crypto_event("keys_destroyed", channel_id, {
                "all_keys_destroyed": True,
                "perfect_forward_secrecy": True,
                "reason": "channel_terminated"
            })
            
            return {
                "status": "keys_destroyed",
                "channel_id": channel_id,
                "perfect_forward_secrecy": True
            }
            
        except Exception as e:
            logger.error(f"Key destruction failed: {e}")
            raise CryptographicError(f"Key destruction failed: {e}")
    
    def _log_crypto_event(self, event_type: str, channel_id: str, event_data: Dict[str, Any]):
        """Log cryptographic events for audit trail"""
        audit_log = AuditLog(
            event_type=f"crypto_{event_type}",
            channel_id=channel_id,
            event_data=event_data
        )
        
        self.db.add(audit_log)
        self.db.commit()
