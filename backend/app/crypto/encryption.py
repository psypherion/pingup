from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag
import os
import logging
import base64
import json
from typing import Dict, Any, Optional, Tuple
from datetime import datetime

from .security_utils import SecureRandom, constant_time_compare

logger = logging.getLogger(__name__)

class PingupCryptoEngine:
    """
    Military-grade AES-256-GCM encryption engine for Pingup
    Implements authenticated encryption with additional data (AEAD)
    """
    
    def __init__(self):
        self.secure_random = SecureRandom()
    
    def encrypt_message(self, key: bytes, plaintext: str, 
                       sender_hash: str = None, timestamp: str = None) -> Dict[str, Any]:
        """
        Encrypt message content with AES-256-GCM
        Includes authenticated metadata for integrity verification
        """
        try:
            # Convert plaintext to bytes
            plaintext_bytes = plaintext.encode('utf-8')
            
            # Generate cryptographically secure nonce
            nonce = self.secure_random.generate_bytes(12)  # 96-bit nonce for GCM
            
            # Prepare associated data for authentication
            associated_data = self._prepare_associated_data(sender_hash, timestamp)
            
            # Encrypt with AES-256-GCM
            aesgcm = AESGCM(key)
            ciphertext = aesgcm.encrypt(nonce, plaintext_bytes, associated_data)
            
            # Prepare encrypted message package
            encrypted_package = {
                'version': 'pingup_v1',
                'algorithm': 'AES-256-GCM',
                'ciphertext': base64.b64encode(ciphertext).decode('utf-8'),
                'nonce': base64.b64encode(nonce).decode('utf-8'),
                'associated_data': base64.b64encode(associated_data).decode('utf-8') if associated_data else None,
                'encrypted_at': datetime.utcnow().isoformat(),
                'integrity_verified': True
            }
            
            logger.info("Message encrypted successfully with AES-256-GCM")
            return encrypted_package
            
        except Exception as e:
            logger.error(f"Encryption failed: {e}")
            raise CryptographicError(f"Message encryption failed: {e}")
    
    def decrypt_message(self, key: bytes, encrypted_package: Dict[str, Any]) -> str:
        """
        Decrypt message content and verify integrity
        Returns plaintext if authentication succeeds
        """
        try:
            # Validate encryption package
            self._validate_encrypted_package(encrypted_package)
            
            # Extract components
            ciphertext = base64.b64decode(encrypted_package['ciphertext'])
            nonce = base64.b64decode(encrypted_package['nonce'])
            associated_data = None
            
            if encrypted_package.get('associated_data'):
                associated_data = base64.b64decode(encrypted_package['associated_data'])
            
            # Decrypt with AES-256-GCM
            aesgcm = AESGCM(key)
            plaintext_bytes = aesgcm.decrypt(nonce, ciphertext, associated_data)
            
            # Convert back to string
            plaintext = plaintext_bytes.decode('utf-8')
            
            logger.info("Message decrypted successfully with integrity verification")
            return plaintext
            
        except InvalidTag:
            logger.error("Message integrity verification failed - possible tampering")
            raise CryptographicError("Message integrity verification failed")
        except Exception as e:
            logger.error(f"Decryption failed: {e}")
            raise CryptographicError(f"Message decryption failed: {e}")
    
    def encrypt_metadata(self, key: bytes, metadata: Dict[str, Any]) -> str:
        """
        Encrypt message metadata (sender info, timing, etc.)
        Used for maximum privacy protection
        """
        try:
            # Serialize metadata
            metadata_json = json.dumps(metadata, sort_keys=True)
            metadata_bytes = metadata_json.encode('utf-8')
            
            # Generate nonce
            nonce = self.secure_random.generate_bytes(12)
            
            # Encrypt metadata
            aesgcm = AESGCM(key)
            ciphertext = aesgcm.encrypt(nonce, metadata_bytes, b'pingup_metadata')
            
            # Combine nonce and ciphertext
            encrypted_metadata = base64.b64encode(nonce + ciphertext).decode('utf-8')
            
            logger.info("Metadata encrypted successfully")
            return encrypted_metadata
            
        except Exception as e:
            logger.error(f"Metadata encryption failed: {e}")
            raise CryptographicError(f"Metadata encryption failed: {e}")
    
    def decrypt_metadata(self, key: bytes, encrypted_metadata: str) -> Dict[str, Any]:
        """Decrypt message metadata"""
        try:
            # Decode and split nonce/ciphertext
            encrypted_bytes = base64.b64decode(encrypted_metadata)
            nonce = encrypted_bytes[:12]
            ciphertext = encrypted_bytes[12:]
            
            # Decrypt metadata
            aesgcm = AESGCM(key)
            metadata_bytes = aesgcm.decrypt(nonce, ciphertext, b'pingup_metadata')
            
            # Parse JSON
            metadata = json.loads(metadata_bytes.decode('utf-8'))
            
            logger.info("Metadata decrypted successfully")
            return metadata
            
        except Exception as e:
            logger.error(f"Metadata decryption failed: {e}")
            raise CryptographicError(f"Metadata decryption failed: {e}")
    
    def _prepare_associated_data(self, sender_hash: str = None, timestamp: str = None) -> Optional[bytes]:
        """Prepare associated data for authenticated encryption"""
        if not sender_hash and not timestamp:
            return None
            
        ad_dict = {}
        if sender_hash:
            ad_dict['sender'] = sender_hash
        if timestamp:
            ad_dict['timestamp'] = timestamp
            
        ad_json = json.dumps(ad_dict, sort_keys=True)
        return ad_json.encode('utf-8')
    
    def _validate_encrypted_package(self, package: Dict[str, Any]):
        """Validate encrypted message package structure"""
        required_fields = ['version', 'algorithm', 'ciphertext', 'nonce']
        
        for field in required_fields:
            if field not in package:
                raise CryptographicError(f"Missing required field: {field}")
        
        if package['algorithm'] != 'AES-256-GCM':
            raise CryptographicError(f"Unsupported algorithm: {package['algorithm']}")
        
        if package['version'] != 'pingup_v1':
            raise CryptographicError(f"Unsupported version: {package['version']}")

class CryptographicError(Exception):
    """Custom exception for cryptographic operations"""
    pass
