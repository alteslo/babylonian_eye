"""Запуск приложения: QApplication, трей, скрытая линза, единственный экземпляр."""

import logging
import sys
from dataclasses import fields
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QDialog, QMenu, QMessageBox, QSystemTrayIcon

from babylonian_eye.cache import TranslationCache
from babylonian_eye.config import Config, ConfigError, DPAPIError, load_or_create_config, save_config
from babylonian_eye.dpi import enable_per_monitor_dpi_awareness
from babylonian_eye.hotkeys import DEFAULT_HOTKEYS, HOTKEY_REFRESH, HOTKEY_REGION, HOTKEY_TOGGLE_LENS, HotkeyManager
from babylonian_eye.lens import MIN_HEIGHT, MIN_WIDTH, LensWindow, PipelineResult, TranslationPipeline, create_provider
from babylonian_eye.logging_setup import setup_logging
from babylonian_eye.panel import PanelWindow
from babylonian_eye.region import RegionTranslationController, SelectionOverlay
from babylonian_eye.settings_window import SettingsWindow
from babylonian_eye.single_instance import SingleInstance


logger = logging.getLogger(__name__)


def save_lens_geometry(
    config: Config,
    x: int,
    y: int,
    width: int,
    height: int,
    path: Path | None = None,
) -> None:
    """Обновить геометрию линзы в конфигурации и записать `config.toml`.

    Args:
        config: Конфигурация приложения; изменяется на месте.
        x: Левая граница рамки в логических пикселях.
        y: Верхняя граница рамки в логических пикселях.
        width: Ширина рамки.
        height: Высота рамки.
        path: Путь к `config.toml`; по умолчанию каталог данных.
    """
    config.lens_x = x
    config.lens_y = y
    config.lens_width = width
    config.lens_height = height
    try:
        save_config(config, path)
    except (ConfigError, DPAPIError) as exc:
        logger.warning("Не удалось сохранить геометрию линзы: %s", exc)
    else:
        logger.info("Сохранена геометрия линзы: x=%s, y=%s, ширина=%s, высота=%s", x, y, width, height)


def hotkey_bindings(config: Config) -> dict[str, str]:
    """Собрать привязки хоткеев из конфигурации с подстановкой значений по умолчанию.

    Args:
        config: Конфигурация приложения.

    Returns:
        Словарь `имя → комбинация`.
    """
    return {
        HOTKEY_TOGGLE_LENS: config.hotkey_toggle_lens or DEFAULT_HOTKEYS[HOTKEY_TOGGLE_LENS],
        HOTKEY_REFRESH: config.hotkey_refresh or DEFAULT_HOTKEYS[HOTKEY_REFRESH],
        HOTKEY_REGION: config.hotkey_region or DEFAULT_HOTKEYS[HOTKEY_REGION],
    }


def apply_settings(
    config: Config,
    new_config: Config,
    lens: LensWindow | None = None,
    hotkeys: HotkeyManager | None = None,
    path: Path | None = None,
) -> bool:
    """Сохранить настройки в `config.toml` и применить их к работающему приложению.

    При ошибке записи конфигурация в памяти не изменяется.

    Args:
        config: Текущая конфигурация приложения; обновляется на месте.
        new_config: Новые значения настроек.
        lens: Окно линзы для применения геометрии.
        hotkeys: Менеджер хоткеев для перерегистрации.
        path: Путь к `config.toml`; по умолчанию каталог данных.

    Returns:
        `True`, если настройки сохранены и применены; иначе `False`.
    """
    try:
        save_config(new_config, path)
    except (ConfigError, DPAPIError) as exc:
        logger.warning("Не удалось сохранить настройки: %s", exc)
        return False
    for config_field in fields(Config):
        setattr(config, config_field.name, getattr(new_config, config_field.name))
    if lens is not None:
        lens.setGeometry(
            config.lens_x,
            config.lens_y,
            max(MIN_WIDTH, config.lens_width),
            max(MIN_HEIGHT, config.lens_height),
        )
    if hotkeys is not None:
        hotkeys.set_bindings(hotkey_bindings(config))
    logger.info("Настройки сохранены и применены")
    return True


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
    tray.setToolTip("babylonian_eye")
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
    selection_overlay = SelectionOverlay()
    region_controller = RegionTranslationController(pipeline, selection_overlay)
    panel = PanelWindow()

    def handle_region_status(status: str) -> None:
        logger.info("Статус перевода области: %s", status)

    def handle_region_result(result: PipelineResult) -> None:
        logger.info("Перевод области завершён: статус=%s, блоков=%s", result.status, len(result.blocks))
        panel.show_result(result)
        panel.show()
        panel.raise_()
        panel.activateWindow()

    region_controller.status_changed.connect(handle_region_status)
    region_controller.result_ready.connect(handle_region_result)

    def activate_lens() -> None:
        logger.info("Активация окна по запросу второго экземпляра")
        lens.show()
        lens.raise_()
        lens.activateWindow()

    def toggle_lens() -> None:
        if lens.isVisible():
            lens.hide()
        else:
            lens.show()
            lens.raise_()
            lens.activateWindow()

    def refresh_translation() -> None:
        lens.trigger_translation()

    def start_region_translation() -> None:
        logger.info("Хоткей выделения области нажат")
        region_controller.start_selection()

    hotkey_actions = {
        HOTKEY_TOGGLE_LENS: toggle_lens,
        HOTKEY_REFRESH: refresh_translation,
        HOTKEY_REGION: start_region_translation,
    }

    def handle_hotkey(name: str) -> None:
        action = hotkey_actions.get(name)
        if action is not None:
            action()

    hotkeys = HotkeyManager(app)
    hotkeys.triggered.connect(handle_hotkey)
    hotkeys.set_bindings(hotkey_bindings(config))

    def save_geometry(x: int, y: int, width: int, height: int) -> None:
        save_lens_geometry(config, x, y, width, height)

    def open_settings() -> None:
        dialog = SettingsWindow(config, cache)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_config = dialog.collect_config()
            if not apply_settings(config, new_config, lens=lens, hotkeys=hotkeys):
                QMessageBox.warning(None, "Настройки", "Не удалось сохранить настройки; подробности в логе.")

    lens.geometry_changed.connect(save_geometry)
    single.activation_requested.connect(activate_lens)
    app.aboutToQuit.connect(single.release)
    app.aboutToQuit.connect(lambda: save_geometry(lens.x(), lens.y(), lens.width(), lens.height()))
    app.aboutToQuit.connect(cache.close)
    tray = _create_tray(app, on_toggle_lens=toggle_lens, on_settings=open_settings)
    logger.info("Приложение запущено в трее")
    result = app.exec()
    tray.hide()
    return result


if __name__ == "__main__":
    sys.exit(main())
