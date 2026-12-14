
import json
import logging
from types import SimpleNamespace

import pytest

from app.core.logging import (
    configure_logging,
    get_logger,
    set_log_context,
    reset_log_context,
)


@pytest.fixture
def restore_root_logger():
    root = logging.getLogger()

    original_level = root.level
    original_handlers = list(root.handlers)

    yield

    for handler in root.handlers[:]:
        if getattr(handler, "_ipo_handler", False):
            root.removeHandler(handler)
            handler.close()

    root.setLevel(original_level)

    for handler in original_handlers:
        if handler not in root.handlers:
            root.addHandler(handler)


def test_1_4_T1_json_logging(restore_root_logger, capsys):
    settings = SimpleNamespace(
        log_level="INFO",
        log_json=True,
    )

    configure_logging(settings)

    logger = get_logger("test.application")
    logger.info("Application started")

    output = capsys.readouterr().err.strip()
    data = json.loads(output)

    assert data["level"] == "INFO"
    assert data["message"] == "Application started"
    assert "request_id" in data


def test_1_4_T2_case_context(restore_root_logger, capsys):
    settings = SimpleNamespace(
        log_level="INFO",
        log_json=True,
    )

    configure_logging(settings)

    tokens = set_log_context(
        request_id="request-123",
        case_id="case-456",
    )

    try:
        logger = get_logger("test.application")
        logger.info("Processing IPO case")
    finally:
        reset_log_context(tokens)

    output = capsys.readouterr().err.strip()
    data = json.loads(output)

    assert data["request_id"] == "request-123"
    assert data["case_id"] == "case-456"


def test_1_4_T3_api_key_masked(restore_root_logger, capsys):
    settings = SimpleNamespace(
        log_level="INFO",
        log_json=True,
    )

    configure_logging(settings)

    logger = get_logger("test.security")

    logger.info(
        "Processing request",
        extra={"api_key": "super-secret-value"},
    )

    logger.warning(
        "api_key=super-secret-value was supplied"
    )

    output = capsys.readouterr().err

    assert "super-secret-value" not in output
    assert "***REDACTED***" in output
