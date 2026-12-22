"""Настройка логирования приложения в файл `babylonian_eye.log`."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from babylonian_eye.core.constants import LOG_BACKUP_COUNT, LOG_MAX_BYTES
from babylonian_eye.core.paths import ensure_data_dir, get_log_path


LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_HANDLER_MARKER = "_babylonian_eye_file_handler"


def setup_logging(level: int = logging.INFO) -> Path:
    """Настроить запись лога в файл в каталоге данных и вернуть путь к файлу."""
    log_path = get_log_path()
    ensure_data_dir()
    root = logging.getLogger()
    root.setLevel(level)
    if any(getattr(handler, _HANDLER_MARKER, False) for handler in root.handlers):
        return log_path
    handler = RotatingFileHandler(log_path, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUP_COUNT, encoding="utf-8")
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    setattr(handler, _HANDLER_MARKER, True)
    root.addHandler(handler)
    return log_path
