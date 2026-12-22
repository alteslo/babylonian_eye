"""Win32-операции: физические координаты окна, click-through, глобальные хоткеи."""

import ctypes
import sys

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QWidget


WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
VK_F1 = 0x70
HOTKEY_ID_BASE = 0xBE00

GWLP_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020


def _get_window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    if sys.platform != "win32":
        return None
    import ctypes.wintypes

    rect = ctypes.wintypes.RECT()
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.wintypes.RECT)]
    user32.GetWindowRect.restype = ctypes.c_int
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return rect.left, rect.top, rect.right, rect.bottom


def physical_rect_for_widget(widget: QWidget, local_rect: QRect) -> tuple[int, int, int, int]:
    """Перевести локальный прямоугольник виджета в физические пиксели экрана.

    На Windows используются границы окна из `GetWindowRect` и масштаб между
    логическим и физическим размером окна; на остальных платформах — глобальные
    координаты и `devicePixelRatioF`.

    Args:
        widget: Виджет, в координатах которого задан прямоугольник.
        local_rect: Прямоугольник в локальных логических координатах виджета.

    Returns:
        Кортеж `(left, top, width, height)` в физических пикселях.
    """
    if sys.platform == "win32":
        window_rect = _get_window_rect(int(widget.winId()))
        if window_rect is not None:
            left, top, right, bottom = window_rect
            scale_x = (right - left) / max(1, widget.width())
            scale_y = (bottom - top) / max(1, widget.height())
            return (
                left + round(local_rect.x() * scale_x),
                top + round(local_rect.y() * scale_y),
                max(1, round(local_rect.width() * scale_x)),
                max(1, round(local_rect.height() * scale_y)),
            )
    dpr = widget.devicePixelRatioF()
    top_left = widget.mapToGlobal(local_rect.topLeft())
    return (
        round(top_left.x() * dpr),
        round(top_left.y() * dpr),
        max(1, round(local_rect.width() * dpr)),
        max(1, round(local_rect.height() * dpr)),
    )


def set_window_click_through(hwnd: int, enabled: bool) -> None:
    """Включить или выключить click-through окна через `WS_EX_TRANSPARENT`.

    Args:
        hwnd: Дескриптор окна Windows.
        enabled: Признак включения click-through.
    """
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    get_long = user32.GetWindowLongPtrW
    get_long.argtypes = [ctypes.c_void_p, ctypes.c_int]
    get_long.restype = ctypes.c_longlong
    set_long = user32.SetWindowLongPtrW
    set_long.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_longlong]
    set_long.restype = ctypes.c_longlong
    style = int(get_long(hwnd, GWLP_EXSTYLE))
    new_style = (style | WS_EX_TRANSPARENT) if enabled else (style & ~WS_EX_TRANSPARENT)
    if new_style == style:
        return
    set_long(hwnd, GWLP_EXSTYLE, new_style)
    user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)


def register_hotkey(hotkey_id: int, modifiers: int, virtual_key: int) -> tuple[bool, int]:
    """Зарегистрировать глобальный хоткей через `RegisterHotKey`.

    Args:
        hotkey_id: Идентификатор хоткея.
        modifiers: Модификаторы Win32.
        virtual_key: Виртуальный код клавиши.

    Returns:
        Пара `(успех, код ошибки Win32)`.
    """
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.RegisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
    user32.RegisterHotKey.restype = ctypes.c_int
    if user32.RegisterHotKey(None, hotkey_id, modifiers | MOD_NOREPEAT, virtual_key):
        return True, 0
    return False, ctypes.get_last_error()


def unregister_hotkey(hotkey_id: int) -> None:
    """Снять глобальный хоткей через `UnregisterHotKey`.

    Args:
        hotkey_id: Идентификатор хоткея.
    """
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.UnregisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user32.UnregisterHotKey.restype = ctypes.c_int
    user32.UnregisterHotKey(None, hotkey_id)


def hotkey_id_from_message(message: object) -> int | None:
    """Извлечь идентификатор хоткея из сообщения Windows `WM_HOTKEY`.

    Args:
        message: Адрес структуры `MSG`.

    Returns:
        Идентификатор хоткея или `None`, если сообщение не `WM_HOTKEY`.
    """
    if sys.platform != "win32":
        return None
    import ctypes.wintypes

    msg = ctypes.wintypes.MSG.from_address(int(message))
    if msg.message != WM_HOTKEY:
        return None
    return int(msg.wParam)


__all__ = [
    "GWLP_EXSTYLE",
    "HOTKEY_ID_BASE",
    "MOD_ALT",
    "MOD_CONTROL",
    "MOD_NOREPEAT",
    "MOD_SHIFT",
    "MOD_WIN",
    "SWP_FRAMECHANGED",
    "SWP_NOACTIVATE",
    "SWP_NOMOVE",
    "SWP_NOSIZE",
    "SWP_NOZORDER",
    "VK_F1",
    "WM_HOTKEY",
    "WS_EX_TRANSPARENT",
    "hotkey_id_from_message",
    "physical_rect_for_widget",
    "register_hotkey",
    "set_window_click_through",
    "unregister_hotkey",
]
