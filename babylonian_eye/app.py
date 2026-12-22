"""Запуск приложения: QApplication, трей, скрытая линза, единственный экземпляр."""

import logging
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from babylonian_eye.cache import TranslationCache
from babylonian_eye.config import ConfigError, load_or_create_config
from babylonian_eye.dpi import enable_per_monitor_dpi_awareness
from babylonian_eye.lens import LensWindow, TranslationPipeline, create_provider
from babylonian_eye.logging_setup import setup_logging
from babylonian_eye.single_instance import SingleInstance


logger = logging.getLogger(__name__)


def _create_tray_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#2b5797"))
    painter.drawRoundedRect(4, 4, 56, 56, 12, 12)
    painter.setPen(QColor("white"))
    font = painter.font()
    font.setPixelSize(36)
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "B")
    painter.end()
    return QIcon(pixmap)


def _create_tray(app: QApplication) -> QSystemTrayIcon:
    tray = QSystemTrayIcon(_create_tray_icon(), app)
    tray.setToolTip("babylonian_eye")
    menu = QMenu()
    quit_action = menu.addAction("Выход")
    quit_action.triggered.connect(app.quit)
    tray.setContextMenu(menu)
    if not QSystemTrayIcon.isSystemTrayAvailable():
        logger.warning("Системный трей недоступен")
    tray.show()
    return tray


def main() -> int:
    """Точка входа приложения."""
    enable_per_monitor_dpi_awareness()
    setup_logging()
    logger.info("Запуск приложения")
    app = QApplication(sys.argv)
    app.setApplicationName("babylonian_eye")
    app.setQuitOnLastWindowClosed(False)

    single = SingleInstance()
    if not single.acquire():
        logger.info("Экземпляр уже запущен, запрос активации существующего окна")
        single.notify_existing()
        return 0

    try:
        config = load_or_create_config()
    except ConfigError as exc:
        logger.error("Ошибка конфигурации: %s", exc)
        single.release()
        return 1

    cache = TranslationCache()
    pipeline = TranslationPipeline(cache, provider_factory=lambda: create_provider(config))
    lens = LensWindow(config, pipeline=pipeline)
    lens.hide()

    def activate_lens() -> None:
        logger.info("Активация окна по запросу второго экземпляра")
        lens.show()
        lens.raise_()
        lens.activateWindow()

    single.activation_requested.connect(activate_lens)
    app.aboutToQuit.connect(single.release)
    app.aboutToQuit.connect(cache.close)
    tray = _create_tray(app)
    logger.info("Приложение запущено в трее")
    result = app.exec()
    tray.hide()
    return result


if __name__ == "__main__":
    sys.exit(main())
