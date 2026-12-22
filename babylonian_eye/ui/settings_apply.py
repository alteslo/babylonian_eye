"""Сохранение и применение настроек к работающему приложению."""

import logging
from dataclasses import fields
from pathlib import Path

from babylonian_eye.core.config import Config, ConfigError, save_config
from babylonian_eye.core.constants import DEFAULT_HOTKEYS, HOTKEY_REFRESH, HOTKEY_REGION, HOTKEY_TOGGLE_LENS
from babylonian_eye.platform.dpapi import DPAPIError
from babylonian_eye.ui.constants import MIN_HEIGHT, MIN_WIDTH
from babylonian_eye.ui.hotkeys import HotkeyManager
from babylonian_eye.ui.lens import LensWindow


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


__all__ = [
    "apply_settings",
    "hotkey_bindings",
    "save_lens_geometry",
]
