from sqlalchemy import Column, String, Integer, DateTime, Boolean, Text, LargeBinary, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID, JSONB
import uuid
from datetime import datetime, timedelta

Base = declarative_base()

class Channel(Base):
    __tablename__ = "channels"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    room_link = Column(String(255), unique=True, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)
    max_participants = Column(Integer, default=10)
    is_sealed = Column(Boolean, default=False)
    status = Column(String(20), default='waiting')  # waiting, active, terminated
    creator_ip = Column(String(45), nullable=True)  # For audit purposes
    
    # Relationships
    participants = relationship("Participant", back_populates="channel", cascade="all, delete-orphan")
    messages = relationship("Message", back_populates="channel", cascade="all, delete-orphan")
    session_keys = relationship("SessionKey", back_populates="channel", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Channel(room_link='{self.room_link}', status='{self.status}')>"

class Participant(Base):
    __tablename__ = "participants"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    channel_id = Column(UUID(as_uuid=True), ForeignKey('channels.id'), nullable=False)
    code_hash = Column(String(255), nullable=False)  # SHA-256 hash of secret code
    participant_hash = Column(String(255), nullable=False, unique=True)  # Anonymous identifier
    joined_at = Column(DateTime, default=datetime.utcnow)
    last_seen = Column(DateTime, default=datetime.utcnow)
    is_active = Column(Boolean, default=True)
    connection_info = Column(JSONB, nullable=True)  # WebSocket connection metadata
    
    # Relationships
    channel = relationship("Channel", back_populates="participants")
    
    def __repr__(self):
        return f"<Participant(participant_hash='{self.participant_hash}', active={self.is_active})>"

class Message(Base):
    __tablename__ = "messages"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    channel_id = Column(UUID(as_uuid=True), ForeignKey('channels.id'), nullable=False)
    sender_hash = Column(String(255), nullable=False)  # Anonymous sender identifier
    encrypted_content = Column(Text, nullable=False)  # AES-256-GCM encrypted message
    message_type = Column(String(20), default='text')  # text, image, file, system
    nonce = Column(LargeBinary, nullable=False)  # Encryption nonce
    auth_tag = Column(LargeBinary, nullable=False)  # Authentication tag
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)  # For ephemeral messages
    is_deleted = Column(Boolean, default=False)
    extra_metadata = Column(JSONB, nullable=True)  # File info, reactions, etc.
    
    # Relationships
    channel = relationship("Channel", back_populates="messages")
    
    def __repr__(self):
        return f"<Message(id='{self.id}', type='{self.message_type}')>"

class SessionKey(Base):
    __tablename__ = "session_keys"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    channel_id = Column(UUID(as_uuid=True), ForeignKey('channels.id'), nullable=False)
    key_type = Column(String(50), nullable=False)  # message, file, metadata
    encrypted_key_data = Column(LargeBinary, nullable=False)  # Encrypted with master key
    key_derivation_salt = Column(LargeBinary, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    is_active = Column(Boolean, default=True)
    
    # Relationships
    channel = relationship("Channel", back_populates="session_keys")
    
    def __repr__(self):
        return f"<SessionKey(type='{self.key_type}', active={self.is_active})>"

class AuditLog(Base):
    __tablename__ = "audit_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_type = Column(String(100), nullable=False, index=True)
    channel_id = Column(UUID(as_uuid=True), nullable=True)
    participant_hash = Column(String(255), nullable=True)
    event_data = Column(JSONB, nullable=True)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    
    def __repr__(self):
        return f"<AuditLog(event='{self.event_type}', time='{self.created_at}')>"

class FileUpload(Base):
    __tablename__ = "file_uploads"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    channel_id = Column(UUID(as_uuid=True), ForeignKey('channels.id'), nullable=False)
    uploader_hash = Column(String(255), nullable=False)
    original_filename = Column(String(500), nullable=False)
    encrypted_filename = Column(String(500), nullable=False)  # Obfuscated filename
    file_size = Column(Integer, nullable=False)
    mime_type = Column(String(100), nullable=False)
    encryption_key_id = Column(UUID(as_uuid=True), ForeignKey('session_keys.id'))
    upload_complete = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)
    
    def __repr__(self):
        return f"<FileUpload(filename='{self.original_filename}', size={self.file_size})>"
