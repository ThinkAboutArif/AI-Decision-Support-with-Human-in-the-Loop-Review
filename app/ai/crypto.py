"""Symmetric encryption helper for AI provider credentials stored in SQLite."""

from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from app.config import ConfigError


def generate_encryption_key() -> str:
    """Generate a new URL-safe base64-encoded Fernet key for AI_ENCRYPTION_KEY."""
    return Fernet.generate_key().decode("ascii")


def mask_last4(secret: Optional[str]) -> Optional[str]:
    """Return only the last 4 characters of a secret for masked display."""
    if not secret:
        return None
    cleaned = secret.strip()
    if not cleaned:
        return None
    return cleaned[-4:] if len(cleaned) >= 4 else ""


class SecretCipher:
    """Encrypts and decrypts API keys using a dedicated AI_ENCRYPTION_KEY."""

    def __init__(self, key: Optional[str]) -> None:
        cleaned = (key or "").strip()
        if not cleaned:
            raise ConfigError(
                "AI_ENCRYPTION_KEY is missing. Generate one and set AI_ENCRYPTION_KEY in .env "
                "before saving or reading encrypted API credentials."
            )
        try:
            self._fernet = Fernet(cleaned.encode("utf-8"))
        except (ValueError, TypeError) as exc:
            raise ConfigError(
                "AI_ENCRYPTION_KEY is not a valid Fernet key. Generate a valid key and update .env."
            ) from exc

    def encrypt(self, plaintext: str) -> str:
        """Encrypt a non-empty secret string and return UTF-8 ciphertext."""
        cleaned = plaintext.strip()
        if not cleaned:
            raise ValueError("Cannot encrypt an empty API key.")
        return self._fernet.encrypt(cleaned.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        """Decrypt stored ciphertext back to the API key string."""
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except (InvalidToken, ValueError, TypeError) as exc:
            raise ConfigError(
                "Stored API credential could not be decrypted. Verify AI_ENCRYPTION_KEY matches "
                "the key used when the credential was saved."
            ) from exc
