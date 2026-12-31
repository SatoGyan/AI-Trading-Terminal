import secrets
from hmac import compare_digest


def generate_oauth_state() -> str:
    """Generate an unguessable state value for a single OAuth login attempt."""
    return secrets.token_urlsafe(32)


def verify_oauth_state(expected: str, received: str | None) -> bool:
    """Constant-time compare; caller must load and consume expected state server-side."""
    if not expected or not received:
        return False
    return compare_digest(expected, received)
