
import json
import logging
import re
import sys

from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any


# Context variables isolate request information between concurrent requests.
request_id_var: ContextVar[str | None] = ContextVar(
    "request_id", default=None
)

case_id_var: ContextVar[str | None] = ContextVar(
    "case_id", default=None
)


# Patterns for accidental credential disclosure.
SECRET_PATTERNS = [
    re.compile(
        r"(?i)(api[_-]?key|password|secret|access[_-]?token)"
        r"(\s*[:=]\s*)([^\s,;]+)"
    ),
    re.compile(
        r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]+"
    ),
]


def sanitize_message(message: str) -> str:
    """Redact common credential patterns from log messages."""

    for pattern in SECRET_PATTERNS:
        if pattern.groups == 3:
            message = pattern.sub(
                lambda match: (
                    match.group(1)
                    + match.group(2)
                    + "***REDACTED***"
                ),
                message,
            )
        else:
            message = pattern.sub(
                r"\1***REDACTED***",
                message,
            )

    return message


class SafeFormatter(logging.Formatter):
    """
    Formatter that only emits approved operational fields.

    Arbitrary LogRecord attributes and exception tracebacks
    are deliberately excluded.
    """

    def __init__(self, json_format: bool = True):
        super().__init__()
        self.json_format = json_format

    def format(self, record: logging.LogRecord) -> str:

        message = sanitize_message(record.getMessage())

        timestamp = datetime.fromtimestamp(
            record.created,
            tz=timezone.utc,
        ).isoformat()

        data = {
            "timestamp": timestamp,
            "level": record.levelname,
            "logger": record.name,
            "message": message,
            "request_id": request_id_var.get(),
            "case_id": case_id_var.get(),
        }

        if self.json_format:
            return json.dumps(data, ensure_ascii=False)

        return (
            f"{timestamp} "
            f"{record.levelname} "
            f"[{record.name}] "
            f"request_id={data['request_id']} "
            f"case_id={data['case_id']} "
            f"{message}"
        )


def configure_logging(settings: Any) -> None:
    """
    Configure application-wide structured logging.

    Reads log_level and log_json from Settings.
    """

    level = getattr(
        logging,
        settings.log_level.upper(),
        None,
    )

    if not isinstance(level, int):
        raise ValueError("Invalid logging level")

    root_logger = logging.getLogger()

    # Remove existing handlers to prevent duplicate log lines.
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
        handler.close()

    handler = logging.StreamHandler(sys.stderr)

    handler.setFormatter(
        SafeFormatter(json_format=settings.log_json)
    )

    root_logger.addHandler(handler)
    root_logger.setLevel(level)


def get_logger(name: str) -> logging.Logger:
    """Return a named application logger."""

    return logging.getLogger(name)


def set_log_context(
    request_id: str | None = None,
    case_id: str | None = None,
):
    """
    Set request and case context.

    Returns tokens so the original context can be restored.
    """

    request_token = request_id_var.set(request_id)
    case_token = case_id_var.set(case_id)

    return request_token, case_token


def reset_log_context(tokens) -> None:
    """Restore the previous logging context."""

    request_token, case_token = tokens

    request_id_var.reset(request_token)
    case_id_var.reset(case_token)
