from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr


class TokenVault:
    """Encrypts broker access tokens before they are persisted."""

    def __init__(self, key: SecretStr | str) -> None:
        raw_key = key.get_secret_value() if isinstance(key, SecretStr) else key
        if not raw_key:
            raise ValueError("BROKER_TOKEN_ENCRYPTION_KEY is required to persist sessions")
        try:
            self._fernet = Fernet(raw_key.encode("ascii"))
        except (ValueError, TypeError) as exc:
            raise ValueError("BROKER_TOKEN_ENCRYPTION_KEY must be a valid Fernet key") from exc

    def encrypt(self, token: SecretStr | str) -> str:
        raw_token = token.get_secret_value() if isinstance(token, SecretStr) else token
        if not raw_token:
            raise ValueError("Cannot encrypt an empty broker token")
        return self._fernet.encrypt(raw_token.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> SecretStr:
        try:
            token = self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeError, ValueError) as exc:
            raise ValueError("Broker token could not be decrypted") from exc
        return SecretStr(token)
