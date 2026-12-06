import base64
import logging
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from app.config import settings

logger = logging.getLogger("stokvigil.vault")

_TEST_FALLBACK_KEY = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="

class CryptoVault:
    def __init__(self, raw_secret_key: str = None):
        # Production Environment Key Audit - Strict Fatal Enforcement
        is_prod = getattr(settings, "is_production", settings.ENVIRONMENT == "production")
        if is_prod:
            if (
                not settings.ENCRYPTION_KEY
                or settings.ENCRYPTION_KEY.startswith("d3d3d3")
                or settings.ENCRYPTION_KEY.strip() == _TEST_FALLBACK_KEY
            ):
                logger.critical("FATAL: Missing, placeholder, or test ENCRYPTION_KEY in production environment.")
                raise RuntimeError(
                    "FATAL SECURITY CONFIGURATION: Dedicated ENCRYPTION_KEY environment variable is required in production mode."
                )
            key_source = str(settings.ENCRYPTION_KEY or "").strip().strip('"').strip("'")
        else:
            key_source = str(raw_secret_key or settings.ENCRYPTION_KEY or "").strip().strip('"').strip("'")
            if not key_source:
                if settings.ENVIRONMENT == "test":
                    key_source = _TEST_FALLBACK_KEY
                else:
                    logger.warning("No ENCRYPTION_KEY configured in development. Generating ephemeral vault key.")
                    key_source = Fernet.generate_key().decode()

        # Ensure valid 32-byte urlsafe base64 key for Fernet
        if len(key_source) != 44 or not key_source.endswith('='):
            if settings.is_production:
                raise RuntimeError(
                    f"FATAL SECURITY CONFIGURATION: Production ENCRYPTION_KEY must be a 44-char URL-safe base64 Fernet key "
                    f"(no static PBKDF2 salt fallback; got len={len(key_source)}, ends_with_eq={key_source.endswith('=')})."
                )
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=b'stokvigil_vault_salt_2026',
                iterations=100000,
            )
            derived_key = kdf.derive(key_source.encode())
            self.key = base64.urlsafe_b64encode(derived_key)
        else:
            self.key = key_source.encode()
            
        self.fernet = Fernet(self.key)

    def encrypt(self, plain_text: str) -> str:
        """Encrypts plaintext string to Fernet AES-256 ciphertext."""
        if not plain_text:
            return ""
        encrypted_bytes = self.fernet.encrypt(plain_text.encode('utf-8'))
        return encrypted_bytes.decode('utf-8')

    def decrypt(self, cipher_text: str) -> str:
        """Decrypts Fernet AES-256 ciphertext, or Base64/plaintext in non-production."""
        if not cipher_text:
            return ""
        trimmed = str(cipher_text).strip()

        if settings.is_production:
            if not trimmed.startswith("gAAAAA"):
                logger.error("Vault rejection: Non-Fernet token encountered in production mode.")
                raise ValueError("Decryption failed: Token is corrupt or untrusted.")
            try:
                decrypted_bytes = self.fernet.decrypt(trimmed.encode('utf-8'))
                return decrypted_bytes.decode('utf-8')
            except Exception as e:
                logger.error(f"Vault Fernet decryption failure: {e}")
                raise ValueError("Decryption failed: Token is corrupt or untrusted.")

        # 1. Try Fernet AES-256 Decryption (non-production)
        if trimmed.startswith("gAAAAA"):
            try:
                decrypted_bytes = self.fernet.decrypt(trimmed.encode('utf-8'))
                return decrypted_bytes.decode('utf-8')
            except Exception as e:
                logger.error(f"Vault Fernet decryption failure: {e}")
                logger.warning("Returning unencrypted fallback in non-production mode.")

        # 2. Try Base64 URL-safe / Standard Decoding (non-production only)
        try:
            padded = trimmed + '=' * ((4 - len(trimmed) % 4) % 4)
            decoded_bytes = base64.urlsafe_b64decode(padded.encode('utf-8'))
            decoded_str = decoded_bytes.decode('utf-8')
            if decoded_str and all(32 <= ord(c) <= 126 for c in decoded_str):
                return decoded_str
        except Exception:
            pass

        return trimmed

# Singleton vault instance
vault = CryptoVault()
