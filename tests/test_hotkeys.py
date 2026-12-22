import os
import sys


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from babylonian_eye.hotkeys import (  # noqa: E402
    DEFAULT_HOTKEYS,
    HOTKEY_REFRESH,
    HOTKEY_REGION,
    HOTKEY_TOGGLE_LENS,
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    VK_F1,
    HotkeyManager,
    parse_hotkey,
)
from babylonian_eye.lens import parse_hotkey as lens_parse_hotkey  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_default_hotkeys() -> None:
    assert DEFAULT_HOTKEYS == {
        HOTKEY_TOGGLE_LENS: "Ctrl+Alt+L",
        HOTKEY_REFRESH: "Ctrl+Alt+R",
        HOTKEY_REGION: "Ctrl+Alt+T",
    }


def test_parse_hotkey_variants() -> None:
    assert parse_hotkey("Ctrl+Alt+L") == (MOD_CONTROL | MOD_ALT, ord("L"))
    assert parse_hotkey("Shift+F5") == (MOD_SHIFT, VK_F1 + 4)
    assert parse_hotkey("Ctrl+1") == (MOD_CONTROL, ord("1"))
    assert lens_parse_hotkey is parse_hotkey
    with pytest.raises(ValueError, match="модификатор"):
        parse_hotkey("Hyper+R")
    with pytest.raises(ValueError, match="клавиша"):
        parse_hotkey("Ctrl+Alt+NoSuchKey")
    with pytest.raises(ValueError, match="Пустая"):
        parse_hotkey("")


@pytest.mark.skipif(sys.platform == "win32", reason="Fallback QShortcut проверяется на не-Windows")
def test_manager_registers_shortcuts_and_emits_signal(qapp: QApplication) -> None:
    widget = QWidget()
    widget.show()
    widget.activateWindow()
    qapp.processEvents()
    manager = HotkeyManager(widget)
    triggered: list[str] = []
    manager.triggered.connect(triggered.append)

    result = manager.set_bindings(DEFAULT_HOTKEYS)

    assert result == {HOTKEY_TOGGLE_LENS: True, HOTKEY_REFRESH: True, HOTKEY_REGION: True}
    assert manager.active_bindings == DEFAULT_HOTKEYS

    QTest.keyClick(widget, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
    qapp.processEvents()

    assert triggered == [HOTKEY_REFRESH]
    manager.unregister_all()
    widget.close()


@pytest.mark.skipif(sys.platform == "win32", reason="Fallback QShortcut проверяется на не-Windows")
def test_manager_reports_invalid_and_duplicate_bindings(qapp: QApplication) -> None:
    widget = QWidget()
    manager = HotkeyManager(widget)

    result = manager.set_bindings(
        {
            HOTKEY_TOGGLE_LENS: "Ctrl+Alt+L",
            HOTKEY_REFRESH: "Ctrl+Alt+L",
            HOTKEY_REGION: "Ctrl+NoSuchKey",
        }
    )

    assert result == {HOTKEY_TOGGLE_LENS: True, HOTKEY_REFRESH: False, HOTKEY_REGION: False}
    assert manager.active_bindings == {HOTKEY_TOGGLE_LENS: "Ctrl+Alt+L"}
    manager.unregister_all()


@pytest.mark.skipif(sys.platform == "win32", reason="Fallback QShortcut проверяется на не-Windows")
def test_manager_reregisters_on_binding_change(qapp: QApplication) -> None:
    widget = QWidget()
    widget.show()
    widget.activateWindow()
    qapp.processEvents()
    manager = HotkeyManager(widget)
    triggered: list[str] = []
    manager.triggered.connect(triggered.append)

    manager.set_bindings({HOTKEY_REFRESH: "Ctrl+Alt+R"})
    manager.set_bindings({HOTKEY_REFRESH: "Ctrl+Shift+F5"})

    assert manager.active_bindings == {HOTKEY_REFRESH: "Ctrl+Shift+F5"}
    QTest.keyClick(widget, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
    qapp.processEvents()
    assert triggered == []

    QTest.keyClick(widget, Qt.Key.Key_F5, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
    qapp.processEvents()
    assert triggered == [HOTKEY_REFRESH]

    manager.unregister_all()
    assert manager.active_bindings == {}
    QTest.keyClick(widget, Qt.Key.Key_F5, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
    qapp.processEvents()
    assert triggered == [HOTKEY_REFRESH]
    widget.close()


def test_manager_without_widget_parent_does_not_register_on_non_windows(qapp: QApplication) -> None:
    if sys.platform == "win32":
        pytest.skip("Проверка поведения не-Windows")
    manager = HotkeyManager()

    result = manager.set_bindings({HOTKEY_REFRESH: "Ctrl+Alt+R"})

    assert result == {HOTKEY_REFRESH: False}
    assert manager.active_bindings == {}
