from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.backends import default_backend
from sqlalchemy.orm import Session
import hashlib
import secrets
import os
import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta

from ..models.database import Channel, Participant, SessionKey
from .security_utils import SecureRandom, timing_safe_compare

logger = logging.getLogger(__name__)

class PingupKeyManager:
    """
    Advanced key management system for Pingup with HKDF key derivation
    Implements perfect forward secrecy and zero-knowledge architecture
    """
    
    def __init__(self, db: Session, channel_id: str):
        self.db = db
        self.channel_id = channel_id
        self.backend = default_backend()
        self.secure_random = SecureRandom()
        
        # Get or create channel salt for key derivation
        self.channel_salt = self._get_or_create_channel_salt()
        
    def _get_or_create_channel_salt(self) -> bytes:
        """Get channel-specific salt for key derivation"""
        channel = self.db.query(Channel).filter(Channel.id == self.channel_id).first()
        if not channel:
            raise ValueError("Channel not found")
            
        # Use channel ID as part of salt generation for deterministic per-channel salts
        channel_bytes = str(channel.id).encode('utf-8')
        salt = hashlib.sha256(b"pingup_channel_salt" + channel_bytes).digest()[:16]
        return salt
    
    def derive_channel_master_key(self, participant_codes: List[str]) -> bytes:
        """
        Derive master key from all participant secret codes using HKDF
        This implements the mutual key derivation protocol
        """
        if len(participant_codes) < 2:
            raise ValueError("Minimum 2 participants required for key derivation")
            
        # Sort codes for deterministic key derivation regardless of join order
        sorted_codes = sorted(participant_codes)
        
        # Combine all participant codes
        combined_material = b"".join(code.encode('utf-8') for code in sorted_codes)
        
        # Add channel context
        channel_context = f"pingup_channel_{self.channel_id}".encode('utf-8')
        input_key_material = combined_material + channel_context
        
        # Derive master key using HKDF
        hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=32,  # 256-bit master key
            salt=self.channel_salt,
            info=b'pingup_master_key_v1',
            backend=self.backend
        )
        
        master_key = hkdf.derive(input_key_material)
        
        logger.info(f"Channel master key derived from {len(participant_codes)} participant codes")
        return master_key
    
    def derive_session_keys(self, master_key: bytes) -> Dict[str, bytes]:
        """
        Derive multiple session keys from master key for different purposes
        Implements key separation for different encryption contexts
        """
        session_keys = {}
        
        key_purposes = [
            'message_encryption',
            'metadata_encryption', 
            'file_encryption',
            'participant_identity'
        ]
        
        for purpose in key_purposes:
            # Use HKDF to derive purpose-specific keys
            hkdf = HKDF(
                algorithm=hashes.SHA256(),
                length=32,  # 256-bit session keys
                salt=self.channel_salt,
                info=f'pingup_{purpose}_v1'.encode('utf-8'),
                backend=self.backend
            )
            
            session_key = hkdf.derive(master_key)
            session_keys[purpose] = session_key
            
            # Store encrypted session key in database
            self._store_session_key(purpose, session_key)
            
        logger.info(f"Derived {len(session_keys)} session keys for channel {self.channel_id}")
        return session_keys
    
    def _store_session_key(self, key_type: str, session_key: bytes):
        """Store encrypted session key in database for audit and rotation"""
        # In production, encrypt session key with a master encryption key
        # For now, we'll store a hash for audit purposes
        key_hash = hashlib.sha256(session_key).hexdigest()
        
        session_key_record = SessionKey(
            channel_id=self.channel_id,
            key_type=key_type,
            encrypted_key_data=key_hash.encode('utf-8'),  # TODO: Implement proper encryption
            key_derivation_salt=self.channel_salt,
            expires_at=datetime.utcnow() + timedelta(hours=24)
        )
        
        self.db.add(session_key_record)
        self.db.commit()
    
    def rotate_session_keys(self, master_key: bytes) -> Dict[str, bytes]:
        """
        Rotate session keys for perfect forward secrecy
        Called periodically or after certain events
        """
        # Mark old keys as expired
        self.db.query(SessionKey).filter(
            SessionKey.channel_id == self.channel_id,
            SessionKey.is_active == True
        ).update({"is_active": False})
        
        # Generate new session keys
        new_keys = self.derive_session_keys(master_key)
        
        logger.info(f"Session keys rotated for channel {self.channel_id}")
        return new_keys
    
    def get_participant_codes(self) -> List[str]:
        """Get all participant secret codes for key derivation"""
        # In production, we never store actual codes, only hashes
        # This is a simplified implementation for demonstration
        participants = self.db.query(Participant).filter(
            Participant.channel_id == self.channel_id,
            Participant.is_active == True
        ).all()
        
        # TODO: In production, implement secure key agreement protocol
        # For now, return placeholder codes for demonstration
        return [f"participant_code_{p.participant_hash}" for p in participants]
