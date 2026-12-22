"""Каталог данных приложения и пути к файлам.

Каталог данных:
- при frozen-сборке (PyInstaller) — папка, где находится `.exe`;
- в режиме разработки — корень репозитория;
- переменная окружения `BABYLONIAN_EYE_HOME` переопределяет оба варианта.
"""

import os
import sys
from pathlib import Path


ENV_HOME = "BABYLONIAN_EYE_HOME"
CONFIG_FILENAME = "config.toml"
CACHE_DIRNAME = "cache"
LOG_FILENAME = "babylonian_eye.log"


def get_data_dir() -> Path:
    """Вернуть каталог данных приложения."""
    override = os.environ.get(ENV_HOME)
    if override:
        return Path(override).expanduser()
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


def ensure_data_dir() -> Path:
    """Создать каталог данных при отсутствии и вернуть его путь."""
    data_dir = get_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_config_path() -> Path:
    """Вернуть путь к `config.toml`."""
    return get_data_dir() / CONFIG_FILENAME


def get_cache_dir() -> Path:
    """Вернуть путь к каталогу кэша `cache/`."""
    return get_data_dir() / CACHE_DIRNAME


def get_log_path() -> Path:
    """Вернуть путь к файлу лога `babylonian_eye.log`."""
    return get_data_dir() / LOG_FILENAME
