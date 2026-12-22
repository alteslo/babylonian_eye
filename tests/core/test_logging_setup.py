import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pytest

from babylonian_eye.core.constants import LOG_BACKUP_COUNT, LOG_MAX_BYTES
from babylonian_eye.core.logging_setup import setup_logging


@pytest.fixture
def _clean_root_logger():
    root = logging.getLogger()
    handlers_before = list(root.handlers)
    level_before = root.level
    yield
    for handler in list(root.handlers):
        if handler not in handlers_before:
            root.removeHandler(handler)
            handler.close()
    root.setLevel(level_before)


def test_setup_logging_uses_rotating_handler(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _clean_root_logger) -> None:
    monkeypatch.setenv("BABYLONIAN_EYE_HOME", str(tmp_path))
    log_path = setup_logging()
    handlers = [h for h in logging.getLogger().handlers if isinstance(h, RotatingFileHandler)]
    assert len(handlers) == 1
    assert handlers[0].maxBytes == LOG_MAX_BYTES
    assert handlers[0].backupCount == LOG_BACKUP_COUNT
    assert Path(handlers[0].baseFilename) == log_path


def test_setup_logging_is_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _clean_root_logger) -> None:
    monkeypatch.setenv("BABYLONIAN_EYE_HOME", str(tmp_path))
    first = setup_logging()
    second = setup_logging()
    assert first == second
    marked = [h for h in logging.getLogger().handlers if getattr(h, "_babylonian_eye_file_handler", False)]
    assert len(marked) == 1


def test_setup_logging_rotates_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _clean_root_logger) -> None:
    monkeypatch.setenv("BABYLONIAN_EYE_HOME", str(tmp_path))
    log_path = setup_logging()
    logger = logging.getLogger("test.rotation")
    payload = "x" * 1024
    lines = LOG_MAX_BYTES // len(payload) + 10
    for _ in range(lines):
        logger.info(payload)
    backup = log_path.with_name(log_path.name + ".1")
    assert backup.exists()
    assert log_path.stat().st_size <= LOG_MAX_BYTES
    assert not log_path.with_name(log_path.name + ".2").exists()
