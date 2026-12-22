"""Глобальные хоткеи: Win32 `RegisterHotKey`, native event filter Qt, fallback `QShortcut`."""

import ctypes
import logging
import sys
from collections.abc import Mapping

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QWidget


logger = logging.getLogger(__name__)

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
VK_F1 = 0x70
HOTKEY_ID_BASE = 0xBE00

HOTKEY_TOGGLE_LENS = "toggle_lens"
HOTKEY_REFRESH = "refresh"
HOTKEY_REGION = "region"

DEFAULT_HOTKEYS = {
    HOTKEY_TOGGLE_LENS: "Ctrl+Alt+L",
    HOTKEY_REFRESH: "Ctrl+Alt+R",
    HOTKEY_REGION: "Ctrl+Alt+T",
}


def parse_hotkey(hotkey: str) -> tuple[int, int]:
    """Разобрать комбинацию клавиш в модификаторы и виртуальный код Win32.

    Args:
        hotkey: Комбинация вида `Ctrl+Alt+R`.

    Returns:
        Пара `(модификаторы, виртуальный код клавиши)`.

    Raises:
        ValueError: Комбинация не распознана.
    """
    parts = [part.strip() for part in hotkey.split("+") if part.strip()]
    if not parts:
        raise ValueError("Пустая комбинация клавиш")
    modifiers = 0
    for part in parts[:-1]:
        lowered = part.lower()
        if lowered in ("ctrl", "control"):
            modifiers |= MOD_CONTROL
        elif lowered == "alt":
            modifiers |= MOD_ALT
        elif lowered == "shift":
            modifiers |= MOD_SHIFT
        elif lowered in ("win", "meta", "super"):
            modifiers |= MOD_WIN
        else:
            raise ValueError(f"Неизвестный модификатор клавиш: {part}")
    key = parts[-1]
    if len(key) == 1 and key.isalpha():
        virtual_key = ord(key.upper())
    elif len(key) == 1 and key.isdigit():
        virtual_key = ord(key)
    elif key.upper().startswith("F") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        virtual_key = VK_F1 + int(key[1:]) - 1
    elif key.lower() == "space":
        virtual_key = 0x20
    elif key.lower() == "tab":
        virtual_key = 0x09
    else:
        raise ValueError(f"Неизвестная клавиша: {key}")
    return modifiers, virtual_key


class _NativeHotkeyFilter(QAbstractNativeEventFilter):
    """Фильтр сообщений Windows `WM_HOTKEY` для зарегистрированных хоткеев."""

    def __init__(self, manager: HotkeyManager) -> None:
        super().__init__()
        self._manager = manager

    def nativeEventFilter(self, event_type: object, message: object) -> tuple[bool, int]:
        """Проверить сообщение Windows на совпадение с зарегистрированным хоткеем.

        Args:
            event_type: Тип события Qt.
            message: Адрес структуры `MSG`.

        Returns:
            Пара `(обработано, результат)`.
        """
        if sys.platform != "win32":
            return False, 0
        import ctypes.wintypes

        if bytes(event_type) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = ctypes.wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY:
                name = self._manager._name_for_id(int(msg.wParam))
                if name is not None:
                    self._manager.triggered.emit(name)
                    return True, 0
        return False, 0


class HotkeyManager(QObject):
    """Регистрация глобальных хоткеев и сигнал об их срабатывании.

    На Windows хоткеи регистрируются через `RegisterHotKey` с владельцем —
    очередью сообщений потока (`hwnd = 0`) — и перехватываются native event
    filter Qt. На остальных платформах используется `QShortcut` с контекстом
    `ApplicationShortcut`, привязанный к родительскому виджету; это позволяет
    проверять логику без Windows и работать в тестах с `offscreen`.
    """

    triggered = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        """Создать менеджер хоткеев.

        Args:
            parent: Родительский объект Qt; если это `QWidget`, на не-Windows
                он используется как владелец `QShortcut`.
        """
        super().__init__(parent)
        self._bindings: dict[str, str] = {}
        self._name_to_id: dict[str, int] = {}
        self._id_to_name: dict[int, str] = {}
        self._shortcuts: dict[str, QShortcut] = {}
        self._filter: _NativeHotkeyFilter | None = None
        self._next_id = HOTKEY_ID_BASE

    @property
    def active_bindings(self) -> dict[str, str]:
        """Зарегистрированные привязки `имя → комбинация`."""
        return dict(self._bindings)

    def _name_for_id(self, hotkey_id: int) -> str | None:
        return self._id_to_name.get(hotkey_id)

    def _register_windows(self, name: str, sequence: str, modifiers: int, virtual_key: int) -> bool:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.RegisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
        user32.RegisterHotKey.restype = ctypes.c_int
        hotkey_id = self._next_id
        while hotkey_id in self._id_to_name:
            hotkey_id += 1
        if not user32.RegisterHotKey(None, hotkey_id, modifiers | MOD_NOREPEAT, virtual_key):
            logger.warning("Не удалось зарегистрировать глобальный хоткей %s (%s): ошибка %s", name, sequence, ctypes.get_last_error())
            return False
        self._next_id = hotkey_id + 1
        self._name_to_id[name] = hotkey_id
        self._id_to_name[hotkey_id] = name
        return True

    def _register_shortcut(self, name: str, sequence: str) -> bool:
        parent = self.parent()
        if not isinstance(parent, QWidget):
            logger.warning("Хоткей %s (%s) не зарегистрирован: на не-Windows требуется родительский QWidget", name, sequence)
            return False
        shortcut = QShortcut(QKeySequence(sequence), parent)
        shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        shortcut.activated.connect(lambda key=name: self.triggered.emit(key))
        self._shortcuts[name] = shortcut
        return True

    def set_bindings(self, bindings: Mapping[str, str]) -> dict[str, bool]:
        """Перерегистрировать все хоткеи по новому набору привязок.

        Args:
            bindings: Отображение `имя → комбинация`, например
                `{"toggle_lens": "Ctrl+Alt+L"}`.

        Returns:
            Словарь `имя → признак успешной регистрации`.
        """
        self.unregister_all()
        result: dict[str, bool] = {}
        used: set[tuple[int, int]] = set()
        for name, sequence in bindings.items():
            try:
                modifiers, virtual_key = parse_hotkey(sequence)
            except ValueError as exc:
                logger.warning("Некорректный хоткей %s (%s): %s", name, sequence, exc)
                result[name] = False
                continue
            combination = (modifiers, virtual_key)
            if combination in used:
                logger.warning("Хоткей %s (%s) совпадает с другим хоткеем и не зарегистрирован", name, sequence)
                result[name] = False
                continue
            used.add(combination)
            if sys.platform == "win32":
                registered = self._register_windows(name, sequence, modifiers, virtual_key)
            else:
                registered = self._register_shortcut(name, sequence)
            result[name] = registered
            if registered:
                self._bindings[name] = sequence
        if sys.platform == "win32" and self._id_to_name:
            self._install_filter()
        return result

    def _install_filter(self) -> None:
        if self._filter is not None:
            return
        app = QCoreApplication.instance()
        if app is None:
            return
        self._filter = _NativeHotkeyFilter(self)
        app.installNativeEventFilter(self._filter)

    def unregister_all(self) -> None:
        """Снять все зарегистрированные хоткеи."""
        if sys.platform == "win32":
            if self._id_to_name:
                user32 = ctypes.WinDLL("user32", use_last_error=True)
                user32.UnregisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int]
                user32.UnregisterHotKey.restype = ctypes.c_int
                for hotkey_id in self._id_to_name:
                    user32.UnregisterHotKey(None, hotkey_id)
            if self._filter is not None:
                app = QCoreApplication.instance()
                if app is not None:
                    app.removeNativeEventFilter(self._filter)
                self._filter = None
        for shortcut in self._shortcuts.values():
            shortcut.setEnabled(False)
            shortcut.deleteLater()
        self._shortcuts.clear()
        self._bindings.clear()
        self._name_to_id.clear()
        self._id_to_name.clear()


__all__ = [
    "DEFAULT_HOTKEYS",
    "HOTKEY_ID_BASE",
    "HOTKEY_REFRESH",
    "HOTKEY_REGION",
    "HOTKEY_TOGGLE_LENS",
    "MOD_ALT",
    "MOD_CONTROL",
    "MOD_NOREPEAT",
    "MOD_SHIFT",
    "MOD_WIN",
    "VK_F1",
    "WM_HOTKEY",
    "HotkeyManager",
    "parse_hotkey",
]
