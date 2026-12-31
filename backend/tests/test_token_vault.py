import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from app.core.token_vault import TokenVault


def test_token_vault_encrypts_and_decrypts_secret():
    vault = TokenVault(Fernet.generate_key().decode())
    ciphertext = vault.encrypt(SecretStr("broker-access-token"))
    assert ciphertext != "broker-access-token"
    assert vault.decrypt(ciphertext).get_secret_value() == "broker-access-token"


def test_token_vault_rejects_invalid_key():
    with pytest.raises(ValueError, match="valid Fernet key"):
        TokenVault("not-a-valid-fernet-key")


def test_token_vault_rejects_empty_token():
    vault = TokenVault(Fernet.generate_key().decode())
    with pytest.raises(ValueError, match="empty broker token"):
        vault.encrypt("")
