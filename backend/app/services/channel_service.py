from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from ..models.database import Channel, Participant, SessionKey, AuditLog
from ..database import get_db
import uuid
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

class ChannelService:
    def __init__(self, db: Session):
        self.db = db
    
    def create_channel(self, creator_ip: str = None, max_participants: int = 10) -> Dict[str, Any]:
        """Create a new secure channel"""
        channel_id = str(uuid.uuid4())
        room_link = f"room_{channel_id[:8]}"
        
        # Create channel with expiration (24 hours default)
        expires_at = datetime.utcnow() + timedelta(hours=24)
        
        channel = Channel(
            room_link=room_link,
            expires_at=expires_at,
            max_participants=max_participants,
            creator_ip=creator_ip
        )
        
        self.db.add(channel)
        self.db.commit()
        self.db.refresh(channel)
        
        # Log channel creation
        self._log_event("channel_created", channel.id, event_data={
            "room_link": room_link,
            "max_participants": max_participants,
            "expires_at": expires_at.isoformat()
        })
        
        return {
            "channel_id": str(channel.id),
            "room_link": room_link,
            "share_url": f"/r/{room_link}",
            "expires_at": expires_at.isoformat(),
            "max_participants": max_participants,
            "status": "created"
        }
    
    def join_channel(self, room_link: str, secret_code: str, connection_info: Dict = None) -> Dict[str, Any]:
        """Join a channel with secret code verification"""
        
        # Find channel
        channel = self.db.query(Channel).filter(Channel.room_link == room_link).first()
        if not channel:
            raise ValueError("Channel not found")
        
        if channel.status == "terminated":
            raise ValueError("Channel has been terminated")
        
        if channel.expires_at and channel.expires_at < datetime.utcnow():
            raise ValueError("Channel has expired")
        
        if channel.is_sealed:
            raise ValueError("Channel is sealed - no new participants allowed")
        
        # Hash the secret code for verification
        code_hash = hashlib.sha256(secret_code.encode()).hexdigest()
        
        # Check if code already used in this channel
        existing_participant = self.db.query(Participant).filter(
            and_(
                Participant.channel_id == channel.id,
                Participant.code_hash == code_hash
            )
        ).first()
        
        if existing_participant:
            raise ValueError("Code already used by another participant")
        
        # Check participant limit
        active_participants = self.db.query(Participant).filter(
            and_(
                Participant.channel_id == channel.id,
                Participant.is_active == True
            )
        ).count()
        
        if active_participants >= channel.max_participants:
            raise ValueError("Channel is full")
        
        # Create anonymous participant hash
        participant_hash = hashlib.sha256(
            f"{channel.id}{secret_code}{datetime.utcnow()}".encode()
        ).hexdigest()[:16]
        
        # Add participant
        participant = Participant(
            channel_id=channel.id,
            code_hash=code_hash,
            participant_hash=participant_hash,
            connection_info=connection_info or {}
        )
        
        self.db.add(participant)
        self.db.commit()
        self.db.refresh(participant)
        
        # Update participant count
        new_participant_count = active_participants + 1
        
        # Activate channel if minimum participants reached
        can_chat = new_participant_count >= 2
        if can_chat and channel.status == "waiting":
            channel.status = "active"
            self.db.commit()
            
            # Generate session keys when channel activates
            self._generate_session_keys(channel.id)
        
        # Log participant join
        self._log_event("participant_joined", channel.id, participant.participant_hash, {
            "participant_count": new_participant_count,
            "can_chat": can_chat,
            "channel_status": channel.status
        })
        
        return {
            "participant_hash": participant_hash,
            "participant_count": new_participant_count,
            "can_chat": can_chat,
            "channel_status": channel.status,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    def get_channel_status(self, room_link: str) -> Dict[str, Any]:
        """Get current channel status and participant count"""
        channel = self.db.query(Channel).filter(Channel.room_link == room_link).first()
        if not channel:
            raise ValueError("Channel not found")
        
        participant_count = self.db.query(Participant).filter(
            and_(
                Participant.channel_id == channel.id,
                Participant.is_active == True
            )
        ).count()
        
        return {
            "room_link": room_link,
            "status": channel.status,
            "participant_count": participant_count,
            "max_participants": channel.max_participants,
            "can_chat": participant_count >= 2,
            "is_sealed": channel.is_sealed,
            "expires_at": channel.expires_at.isoformat() if channel.expires_at else None
        }
    
    def terminate_channel(self, room_link: str, terminator_hash: str = None) -> Dict[str, Any]:
        """Terminate a channel and cleanup all data"""
        channel = self.db.query(Channel).filter(Channel.room_link == room_link).first()
        if not channel:
            raise ValueError("Channel not found")
        
        # Update channel status
        channel.status = "terminated"
        
        # Deactivate all participants
        self.db.query(Participant).filter(Participant.channel_id == channel.id).update({
            "is_active": False
        })
        
        # Expire all session keys
        self.db.query(SessionKey).filter(SessionKey.channel_id == channel.id).update({
            "is_active": False,
            "expires_at": datetime.utcnow()
        })
        
        self.db.commit()
        
        # Log termination
        self._log_event("channel_terminated", channel.id, terminator_hash, {
            "termination_reason": "manual",
            "terminated_at": datetime.utcnow().isoformat()
        })
        
        return {
            "status": "terminated",
            "message": "Channel has been securely terminated"
        }
    
    def _generate_session_keys(self, channel_id: uuid.UUID):
        """Generate session keys for the channel"""
        key_types = ["message", "file", "metadata"]
        
        for key_type in key_types:
            # Generate cryptographically secure key
            key_data = secrets.token_bytes(32)  # 256-bit key
            salt = secrets.token_bytes(16)      # 128-bit salt
            
            # In production, encrypt with master key
            encrypted_key = key_data  # TODO: Implement master key encryption
            
            session_key = SessionKey(
                channel_id=channel_id,
                key_type=key_type,
                encrypted_key_data=encrypted_key,
                key_derivation_salt=salt,
                expires_at=datetime.utcnow() + timedelta(hours=24)
            )
            
            self.db.add(session_key)
        
        self.db.commit()
    
    def _log_event(self, event_type: str, channel_id: uuid.UUID = None, 
                   participant_hash: str = None, event_data: Dict = None):
        """Log security events for audit trail"""
        audit_log = AuditLog(
            event_type=event_type,
            channel_id=channel_id,
            participant_hash=participant_hash,
            event_data=event_data or {}
        )
        
        self.db.add(audit_log)
        self.db.commit()
