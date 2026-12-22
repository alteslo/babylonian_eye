"""Шифрование и расшифровка API-ключа через Windows DPAPI."""

import base64
import binascii
import ctypes
import sys


CRYPTPROTECT_UI_FORBIDDEN = 0x01


class DPAPIError(RuntimeError):
    """Ошибка шифрования или расшифровки Windows DPAPI."""


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.c_uint32),
        ("pbData", ctypes.c_void_p),
    ]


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


__all__ = [
    "CRYPTPROTECT_UI_FORBIDDEN",
    "DPAPIError",
    "decrypt_api_key",
    "encrypt_api_key",
]
