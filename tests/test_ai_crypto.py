"""Tests for Fernet credential encryption and masking helpers."""

import pytest

from app.ai.crypto import SecretCipher, generate_encryption_key, mask_last4
from app.config import ConfigError


def test_encrypt_decrypt_round_trip() -> None:
    key = generate_encryption_key()
    cipher = SecretCipher(key)
    secret = "gsk_test_round_trip_key_9876"

    ciphertext = cipher.encrypt(secret)
    assert ciphertext != secret
    assert secret not in ciphertext
    assert cipher.decrypt(ciphertext) == secret


def test_wrong_key_cannot_decrypt() -> None:
    cipher1 = SecretCipher(generate_encryption_key())
    cipher2 = SecretCipher(generate_encryption_key())
    ciphertext = cipher1.encrypt("gsk_secret_value_1234")

    with pytest.raises(ConfigError, match="could not be decrypted"):
        cipher2.decrypt(ciphertext)


def test_missing_or_invalid_encryption_key_raises_config_error() -> None:
    with pytest.raises(ConfigError, match="AI_ENCRYPTION_KEY is missing"):
        SecretCipher(None)
    with pytest.raises(ConfigError, match="not a valid Fernet key"):
        SecretCipher("not-a-valid-key")


def test_mask_last4_hides_secret() -> None:
    assert mask_last4("gsk_abcdef1234") == "1234"
    assert mask_last4("abc") == ""
    assert mask_last4(None) is None
