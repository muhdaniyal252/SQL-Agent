"""Logging configuration.

A redaction filter ensures connection strings / credentials are never written
to logs even if a developer accidentally logs them.
"""
from __future__ import annotations

import logging
import re

_CREDENTIAL_PATTERNS = [
    # match scheme://user:password@host  -> redact the password
    re.compile(r"(://[^:/@\s]+:)([^@/\s]+)(@)"),
    # match password=... / pwd=...
    re.compile(r"(?i)(password|pwd)=([^;&\s]+)"),
]


class RedactCredentialsFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:
            return True
        redacted = msg
        for pat in _CREDENTIAL_PATTERNS:
            redacted = pat.sub(lambda m: m.group(1) + "****" + (m.group(3) if m.lastindex and m.lastindex >= 3 else ""), redacted)
        if redacted != msg:
            record.msg = redacted
            record.args = ()
        return True


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(RedactCredentialsFilter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
