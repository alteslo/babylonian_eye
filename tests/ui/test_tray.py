import os


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication, QSystemTrayIcon  # noqa: E402

from babylonian_eye.ui.tray import _create_tray  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_tray_menu_contains_required_actions(qapp: QApplication) -> None:
    tray = _create_tray(qapp)

    menu = tray.contextMenu()
    assert menu is not None
    labels = [action.text() for action in menu.actions() if not action.isSeparator()]
    assert labels == ["Показать/скрыть линзу", "Настройки", "Выход"]
    assert any(action.isSeparator() for action in menu.actions())
    tray.hide()


def test_tray_actions_call_callbacks(qapp: QApplication) -> None:
    calls: list[str] = []
    tray = _create_tray(
        qapp,
        on_toggle_lens=lambda: calls.append("toggle"),
        on_settings=lambda: calls.append("settings"),
    )
    menu = tray.contextMenu()
    assert menu is not None
    actions = {action.text(): action for action in menu.actions() if not action.isSeparator()}

    actions["Показать/скрыть линзу"].trigger()
    actions["Настройки"].trigger()

    assert calls == ["toggle", "settings"]
    assert isinstance(tray, QSystemTrayIcon)
    tray.hide()
