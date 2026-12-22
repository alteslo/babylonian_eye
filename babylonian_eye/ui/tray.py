"""Иконка и меню системного трея."""

import logging

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from babylonian_eye.ui.constants import ACCENT_COLOR, TRAY_ICON_TEXT_COLOR, TRAY_TOOLTIP


logger = logging.getLogger(__name__)


def _create_tray_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(ACCENT_COLOR))
    painter.drawRoundedRect(4, 4, 56, 56, 12, 12)
    painter.setPen(QColor(TRAY_ICON_TEXT_COLOR))
    font = painter.font()
    font.setPixelSize(36)
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "B")
    painter.end()
    return QIcon(pixmap)


def _create_tray(
    app: QApplication,
    on_toggle_lens: object | None = None,
    on_settings: object | None = None,
) -> QSystemTrayIcon:
    """Создать иконку в трее с меню: линза, настройки, выход.

    Args:
        app: Экземпляр `QApplication`.
        on_toggle_lens: Обработчик пункта «Показать/скрыть линзу».
        on_settings: Обработчик пункта «Настройки».

    Returns:
        Показанная иконка системного трея.
    """
    tray = QSystemTrayIcon(_create_tray_icon(), app)
    tray.setToolTip(TRAY_TOOLTIP)
    menu = QMenu()
    toggle_action = menu.addAction("Показать/скрыть линзу")
    if callable(on_toggle_lens):
        toggle_action.triggered.connect(lambda _checked=False: on_toggle_lens())
    settings_action = menu.addAction("Настройки")
    if callable(on_settings):
        settings_action.triggered.connect(lambda _checked=False: on_settings())
    menu.addSeparator()
    quit_action = menu.addAction("Выход")
    quit_action.triggered.connect(lambda _checked=False: app.quit())
    tray.setContextMenu(menu)
    if not QSystemTrayIcon.isSystemTrayAvailable():
        logger.warning("Системный трей недоступен")
    tray.show()
    return tray


__all__ = [
    "_create_tray",
    "_create_tray_icon",
]
