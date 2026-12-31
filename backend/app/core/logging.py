import logging
import re

from app.core.config import get_settings

_SECRET_PATTERN = re.compile(
    r"(?i)(api[_-]?key|api[_-]?secret|token|password|secret[_-]?code)\s*[:=]\s*([^\s,;]+)"
)


def redact_secrets(message: str) -> str:
    return _SECRET_PATTERN.sub(r"\1=[REDACTED]", message)


def configure_logging() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
