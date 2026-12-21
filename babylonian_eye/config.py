"""
Конфигурация приложения: чтение и запись `config.toml`, шифрование ключа LLM.

Ключ LLM хранится в `config.toml` только в зашифрованном Windows DPAPI виде
(`llm_api_key_encrypted`). В памяти ключ находится в открытом виде в поле
`Config.llm_api_key`.
"""

import base64
import binascii
import ctypes
import logging
import os
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

import tomli_w

from babylonian_eye.paths import get_config_path

logger = logging.getLogger(__name__)

CRYPTPROTECT_UI_FORBIDDEN = 0x01


class ConfigError(RuntimeError):
    """Ошибка чтения или записи конфигурации."""


class DPAPIError(RuntimeError):
    """Ошибка шифрования или расшифровки Windows DPAPI."""


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.c_uint32),
        ("pbData", ctypes.c_void_p),
    ]


@dataclass
class Config:
    """Настройки приложения со значениями по умолчанию."""

    provider: str = "google"
    hotkey_toggle_lens: str = "Ctrl+Alt+L"
    hotkey_refresh: str = "Ctrl+Alt+R"
    hotkey_region: str = "Ctrl+Alt+T"
    dwell_ms: int = 500
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: str = ""
    lens_x: int = 100
    lens_y: int = 100
    lens_width: int = 400
    lens_height: int = 300


def _crypt32() -> ctypes.WinDLL:
    if sys.platform != "win32":
        raise DPAPIError("Windows DPAPI доступен только на Windows")
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptProtectData.restype = ctypes.c_int
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptUnprotectData.restype = ctypes.c_int
    return crypt32


def _local_free(pointer: int) -> None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    kernel32.LocalFree(pointer)


def _dpapi_call(data: bytes, *, protect: bool) -> bytes:
    crypt32 = _crypt32()
    buffer = ctypes.create_string_buffer(data, len(data))
    in_blob = _DataBlob(len(data), ctypes.cast(buffer, ctypes.c_void_p))
    out_blob = _DataBlob()
    function = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    function_name = "CryptProtectData" if protect else "CryptUnprotectData"
    ok = function(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    )
    if not ok:
        error_code = ctypes.get_last_error()
        raise DPAPIError(f"{function_name} завершилась с ошибкой {error_code}")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        _local_free(out_blob.pbData)


def encrypt_api_key(api_key: str) -> str:
    """Зашифровать ключ LLM через DPAPI и вернуть base64-строку."""
    if not api_key:
        return ""
    protected = _dpapi_call(api_key.encode("utf-8"), protect=True)
    return base64.b64encode(protected).decode("ascii")


def decrypt_api_key(token: str) -> str:
    """Расшифровать base64-строку с ключом LLM, зашифрованную DPAPI."""
    if not token:
        return ""
    try:
        protected = base64.b64decode(token.encode("ascii"), validate=True)
    except (ValueError, binascii.Error) as exc:
        raise DPAPIError("Некорректная base64-строка ключа") from exc
    return _dpapi_call(protected, protect=False).decode("utf-8")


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

    return Config(
        provider=_read_str(data, "provider", Config.provider),
        hotkey_toggle_lens=_read_str(data, "hotkey_toggle_lens", Config.hotkey_toggle_lens),
        hotkey_refresh=_read_str(data, "hotkey_refresh", Config.hotkey_refresh),
        hotkey_region=_read_str(data, "hotkey_region", Config.hotkey_region),
        dwell_ms=_read_int(data, "dwell_ms", Config.dwell_ms),
        llm_base_url=_read_str(data, "llm_base_url", Config.llm_base_url),
        llm_model=_read_str(data, "llm_model", Config.llm_model),
        llm_api_key=api_key,
        lens_x=_read_int(data, "lens_x", Config.lens_x),
        lens_y=_read_int(data, "lens_y", Config.lens_y),
        lens_width=_read_int(data, "lens_width", Config.lens_width),
        lens_height=_read_int(data, "lens_height", Config.lens_height),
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
