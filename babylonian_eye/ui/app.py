"""Запуск приложения: QApplication, трей, скрытая линза, единственный экземпляр."""

import logging
import sys

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from babylonian_eye.core.cache import TranslationCache
from babylonian_eye.core.config import ConfigError, load_or_create_config
from babylonian_eye.core.constants import HOTKEY_REFRESH, HOTKEY_REGION, HOTKEY_TOGGLE_LENS
from babylonian_eye.core.logging_setup import setup_logging
from babylonian_eye.pipeline.pipeline import PipelineResult, TranslationPipeline, create_provider
from babylonian_eye.pipeline.statuses import STATUS_RECOGNIZING, STATUS_TRANSLATING
from babylonian_eye.platform.dpi import enable_per_monitor_dpi_awareness
from babylonian_eye.platform.single_instance import SingleInstance
from babylonian_eye.ui.hotkeys import HotkeyManager
from babylonian_eye.ui.lens import LensWindow
from babylonian_eye.ui.panel import PanelWindow
from babylonian_eye.ui.region_controller import RegionTranslationController
from babylonian_eye.ui.selection_overlay import SelectionOverlay
from babylonian_eye.ui.settings_apply import apply_settings, hotkey_bindings, save_lens_geometry
from babylonian_eye.ui.settings_window import SettingsWindow
from babylonian_eye.ui.tray import _create_tray


logger = logging.getLogger(__name__)


def show_region_status(panel: PanelWindow, status: str) -> None:
    """Показать панель и обновить подпись для промежуточных статусов перевода области.

    Args:
        panel: Панель отдельного перевода.
        status: Статус Q19.
    """
    if status not in (STATUS_RECOGNIZING, STATUS_TRANSLATING):
        return
    panel.set_status(status)
    panel.show()
    panel.raise_()


def refresh_lens_translation(lens: LensWindow) -> None:
    """Запустить обновление перевода линзы по хоткею.

    При скрытой линзе конвейер не запускается, в лог пишется отладочное сообщение.

    Args:
        lens: Окно линзы.
    """
    if not lens.isVisible():
        logger.debug("Хоткей обновления проигнорирован: линза скрыта")
        return
    lens.trigger_translation()


def hotkey_warning_text(failed_hotkeys: tuple[str, ...]) -> str:
    """Сформировать текст предупреждения о незарегистрированных хоткеях.

    Args:
        failed_hotkeys: Комбинации, которые не удалось зарегистрировать.

    Returns:
        Текст предупреждения для окна сообщения.
    """
    return "Не удалось зарегистрировать хоткеи: " + ", ".join(failed_hotkeys)


def main() -> int:
    """Точка входа приложения."""
    setup_logging()
    enable_per_monitor_dpi_awareness()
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
        show_region_status(panel, status)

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
        refresh_lens_translation(lens)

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
            result = apply_settings(config, new_config, lens=lens, hotkeys=hotkeys)
            if not result.saved:
                QMessageBox.warning(None, "Настройки", "Не удалось сохранить настройки; подробности в логе.")
            elif result.failed_hotkeys:
                QMessageBox.warning(None, "Хоткеи", hotkey_warning_text(result.failed_hotkeys))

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
