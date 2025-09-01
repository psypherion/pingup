import secrets
import hmac
import hashlib
import time
from typing import Any, Optional
import logging

logger = logging.getLogger(__name__)

class SecureRandom:
    """Cryptographically secure random number generation"""
    
    @staticmethod
    def generate_bytes(length: int) -> bytes:
        """Generate cryptographically secure random bytes"""
        return secrets.token_bytes(length)
    
    @staticmethod
    def generate_hex(length: int) -> str:
        """Generate cryptographically secure random hex string"""
        return secrets.token_hex(length)
    
    @staticmethod
    def generate_urlsafe(length: int) -> str:
        """Generate URL-safe random string"""
        return secrets.token_urlsafe(length)

def constant_time_compare(a: bytes, b: bytes) -> bool:
    """Constant-time comparison to prevent timing attacks"""
    return hmac.compare_digest(a, b)

def timing_safe_compare(a: str, b: str) -> bool:
    """Timing-safe string comparison"""
    return hmac.compare_digest(a.encode('utf-8'), b.encode('utf-8'))

def secure_hash(data: str, salt: Optional[bytes] = None) -> str:
    """Generate secure hash with optional salt"""
    if salt is None:
        salt = SecureRandom.generate_bytes(16)
    
    hash_obj = hashlib.pbkdf2_hmac('sha256', data.encode('utf-8'), salt, 100000)
    return hash_obj.hex()

def verify_hash(data: str, hash_value: str, salt: bytes) -> bool:
    """Verify data against hash"""
    computed_hash = hashlib.pbkdf2_hmac('sha256', data.encode('utf-8'), salt, 100000)
    return constant_time_compare(computed_hash, bytes.fromhex(hash_value))

class RateLimiter:
    """Simple rate limiter for cryptographic operations"""
    
    def __init__(self, max_attempts: int = 5, window_seconds: int = 60):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.attempts = {}
    
    def is_allowed(self, identifier: str) -> bool:
        """Check if operation is allowed for identifier"""
        current_time = time.time()
        
        if identifier not in self.attempts:
            self.attempts[identifier] = []
        
        # Remove old attempts outside the window
        self.attempts[identifier] = [
            attempt_time for attempt_time in self.attempts[identifier]
            if current_time - attempt_time < self.window_seconds
        ]
        
        # Check if under limit
        if len(self.attempts[identifier]) < self.max_attempts:
            self.attempts[identifier].append(current_time)
            return True
        
        logger.warning(f"Rate limit exceeded for identifier: {identifier}")
        return False

def sanitize_input(data: Any) -> str:
    """Sanitize input data for logging and storage"""
    if isinstance(data, str):
        # Remove potentially sensitive information
        sanitized = data.replace('\n', '\\n').replace('\r', '\\r')
        if len(sanitized) > 100:
            sanitized = sanitized[:97] + "..."
        return sanitized
    return str(data)[:100]

def validate_encryption_key(key: bytes) -> bool:
    """Validate encryption key format and strength"""
    if not isinstance(key, bytes):
        return False
    
    if len(key) != 32:  # 256-bit key
        return False
    
    # Check for obviously weak keys (all zeros, all ones, etc.)
    if key == b'\x00' * 32 or key == b'\xff' * 32:
        return False
    
    return True
