"""Конфигурация приложения: чтение и запись `config.toml`, шифрование ключа LLM.

Ключ LLM хранится в `config.toml` только в зашифрованном Windows DPAPI виде
(`llm_api_key_encrypted`). В памяти ключ находится в открытом виде в поле
`Config.llm_api_key`.
"""

import logging
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

import tomli_w

from babylonian_eye.core.constants import (
    DEFAULT_DWELL_MS,
    DEFAULT_HOTKEY_REFRESH,
    DEFAULT_HOTKEY_REGION,
    DEFAULT_HOTKEY_TOGGLE_LENS,
    DEFAULT_LENS_HEIGHT,
    DEFAULT_LENS_WIDTH,
    DEFAULT_LENS_X,
    DEFAULT_LENS_Y,
    DEFAULT_LLM_API_KEY,
    DEFAULT_LLM_BASE_URL,
    DEFAULT_LLM_MODEL,
    DEFAULT_PROVIDER,
    PROVIDER_GOOGLE,
    PROVIDER_OPENAI_COMPAT,
)
from babylonian_eye.core.paths import get_config_path
from babylonian_eye.platform.dpapi import DPAPIError, decrypt_api_key, encrypt_api_key


logger = logging.getLogger(__name__)


class ConfigError(RuntimeError):
    """Ошибка чтения или записи конфигурации."""


@dataclass
class Config:
    """Настройки приложения со значениями по умолчанию."""

    provider: str = DEFAULT_PROVIDER
    hotkey_toggle_lens: str = DEFAULT_HOTKEY_TOGGLE_LENS
    hotkey_refresh: str = DEFAULT_HOTKEY_REFRESH
    hotkey_region: str = DEFAULT_HOTKEY_REGION
    dwell_ms: int = DEFAULT_DWELL_MS
    llm_base_url: str = DEFAULT_LLM_BASE_URL
    llm_model: str = DEFAULT_LLM_MODEL
    llm_api_key: str = DEFAULT_LLM_API_KEY
    lens_x: int = DEFAULT_LENS_X
    lens_y: int = DEFAULT_LENS_Y
    lens_width: int = DEFAULT_LENS_WIDTH
    lens_height: int = DEFAULT_LENS_HEIGHT


def _read_str(data: dict[str, object], key: str, default: str) -> str:
    value = data.get(key, default)
    if not isinstance(value, str):
        raise ConfigError(f"Поле {key!r} должно быть строкой")
    return value


def _read_int(data: dict[str, object], key: str, default: int) -> int:
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"Поле {key!r} должно быть целым числом")
    return value


def _validate_positive_int(data: dict[str, object], key: str, default: int) -> int:
    value = _read_int(data, key, default)
    if value <= 0:
        logger.error("Некорректное значение %s=%r: требуется положительное целое число; используется значение по умолчанию %r", key, value, default)
        return default
    return value


def load_config(path: Path | None = None) -> Config:
    """Прочитать `config.toml`. При отсутствии файла вернуть значения по умолчанию."""
    config_path = path or get_config_path()
    if not config_path.exists():
        return Config()
    try:
        with config_path.open("rb") as file:
            data = tomllib.load(file)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"Не удалось прочитать {config_path}: {exc}") from exc

    encrypted = _read_str(data, "llm_api_key_encrypted", "")
    try:
        api_key = decrypt_api_key(encrypted)
    except DPAPIError as exc:
        logger.warning("Не удалось расшифровать ключ LLM: %s", exc)
        api_key = ""

    provider = _read_str(data, "provider", Config.provider)
    if provider not in (PROVIDER_GOOGLE, PROVIDER_OPENAI_COMPAT):
        logger.error(
            "Некорректное значение provider=%r в %s: допустимо %s или %s; используется значение по умолчанию %r",
            provider,
            config_path,
            PROVIDER_GOOGLE,
            PROVIDER_OPENAI_COMPAT,
            Config.provider,
        )
        provider = Config.provider
    dwell_ms = _validate_positive_int(data, "dwell_ms", Config.dwell_ms)
    lens_width = _validate_positive_int(data, "lens_width", Config.lens_width)
    lens_height = _validate_positive_int(data, "lens_height", Config.lens_height)

    return Config(
        provider=provider,
        hotkey_toggle_lens=_read_str(data, "hotkey_toggle_lens", Config.hotkey_toggle_lens),
        hotkey_refresh=_read_str(data, "hotkey_refresh", Config.hotkey_refresh),
        hotkey_region=_read_str(data, "hotkey_region", Config.hotkey_region),
        dwell_ms=dwell_ms,
        llm_base_url=_read_str(data, "llm_base_url", Config.llm_base_url),
        llm_model=_read_str(data, "llm_model", Config.llm_model),
        llm_api_key=api_key,
        lens_x=_read_int(data, "lens_x", Config.lens_x),
        lens_y=_read_int(data, "lens_y", Config.lens_y),
        lens_width=lens_width,
        lens_height=lens_height,
    )


def save_config(config: Config, path: Path | None = None) -> Path:
    """Записать `config.toml`. Ключ LLM шифруется через DPAPI."""
    config_path = path or get_config_path()
    config_path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "provider": config.provider,
        "hotkey_toggle_lens": config.hotkey_toggle_lens,
        "hotkey_refresh": config.hotkey_refresh,
        "hotkey_region": config.hotkey_region,
        "dwell_ms": config.dwell_ms,
        "llm_base_url": config.llm_base_url,
        "llm_model": config.llm_model,
        "llm_api_key_encrypted": encrypt_api_key(config.llm_api_key),
        "lens_x": config.lens_x,
        "lens_y": config.lens_y,
        "lens_width": config.lens_width,
        "lens_height": config.lens_height,
    }
    try:
        content = tomli_w.dumps(data)
        temp_path = config_path.with_name(f"{config_path.name}.tmp")
        temp_path.write_text(content, encoding="utf-8")
        os.replace(temp_path, config_path)
    except OSError as exc:
        raise ConfigError(f"Не удалось записать {config_path}: {exc}") from exc
    return config_path


def load_or_create_config(path: Path | None = None) -> Config:
    """Прочитать `config.toml`, создав файл со значениями по умолчанию при отсутствии."""
    config_path = path or get_config_path()
    if config_path.exists():
        return load_config(config_path)
    config = Config()
    save_config(config, config_path)
    return config
