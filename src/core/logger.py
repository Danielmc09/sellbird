"""Logging con enmascaramiento de datos personales (Ley 1581 / Habeas Data)."""

from __future__ import annotations

import logging
import re
import traceback

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?<![\w.])\+?\d[\d\s().-]{7,}\d(?![\w])")
_BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]+")
_KV_SECRET = re.compile(
    r"(?i)\b(token|api[_-]?key|apikey|password|passwd|secret|authorization)(\s*[=:]\s*)[^\s,;&'\"]+"
)
_APIFY = re.compile(r"\bapify_api_[A-Za-z0-9]+")


def mask_phone(value: str) -> str:
    """`+573001234567` -> `+57300***4567`."""
    compact = re.sub(r"[^\d+]", "", value)
    digits = compact.lstrip("+")
    if len(digits) < 8:
        return "***"
    head = compact[:6] if compact.startswith("+") else compact[:3]
    return f"{head}***{digits[-4:]}"


def mask_email(value: str) -> str:
    local, _, _domain = value.partition("@")
    return f"{local[:1]}***@***"


def mask_text(text: str) -> str:
    text = _BEARER.sub(lambda m: f"{m.group(1)} ***", text)
    text = _KV_SECRET.sub(lambda m: f"{m.group(1)}{m.group(2)}***", text)
    text = _APIFY.sub("apify_api_***", text)
    text = _EMAIL.sub(lambda m: mask_email(m.group(0)), text)
    return _PHONE.sub(lambda m: mask_phone(m.group(0)), text)


class PIIMaskingFilter(logging.Filter):
    """Enmascara teléfonos, correos y tokens en mensaje, argumentos y trazas."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = mask_text(record.getMessage())
        record.args = None
        if record.exc_info:
            record.exc_text = mask_text("".join(traceback.format_exception(*record.exc_info)))
            record.exc_info = None
        elif record.exc_text:
            record.exc_text = mask_text(record.exc_text)
        return True


def setup_logging(level: int = logging.INFO) -> None:
    handler = logging.StreamHandler()
    handler.addFilter(PIIMaskingFilter())
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    # httpx registra URLs completas a nivel INFO.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
