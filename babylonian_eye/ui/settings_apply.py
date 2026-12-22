"""Сохранение и применение настроек к работающему приложению."""

import logging
from dataclasses import dataclass, fields, replace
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
    updated = replace(config, lens_x=x, lens_y=y, lens_width=width, lens_height=height)
    try:
        save_config(updated, path)
    except (ConfigError, DPAPIError) as exc:
        logger.warning("Не удалось сохранить геометрию линзы: %s", exc)
        return
    config.lens_x = x
    config.lens_y = y
    config.lens_width = width
    config.lens_height = height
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


@dataclass(frozen=True)
class ApplySettingsResult:
    """Результат сохранения и применения настроек.

    Attributes:
        saved: Признак успешной записи `config.toml` и применения настроек.
        failed_hotkeys: Комбинации хоткеев, которые не удалось зарегистрировать.
    """

    saved: bool
    failed_hotkeys: tuple[str, ...] = ()


def apply_settings(
    config: Config,
    new_config: Config,
    lens: LensWindow | None = None,
    hotkeys: HotkeyManager | None = None,
    path: Path | None = None,
) -> ApplySettingsResult:
    """Сохранить настройки в `config.toml` и применить их к работающему приложению.

    При ошибке записи конфигурация в памяти не изменяется. Успешно
    зарегистрированные хоткеи остаются активными, даже если часть комбинаций
    зарегистрировать не удалось.

    Args:
        config: Текущая конфигурация приложения; обновляется на месте.
        new_config: Новые значения настроек.
        lens: Окно линзы для применения геометрии.
        hotkeys: Менеджер хоткеев для перерегистрации.
        path: Путь к `config.toml`; по умолчанию каталог данных.

    Returns:
        `ApplySettingsResult` с признаком сохранения и списком незарегистрированных комбинаций.
    """
    try:
        save_config(new_config, path)
    except (ConfigError, DPAPIError) as exc:
        logger.warning("Не удалось сохранить настройки: %s", exc)
        return ApplySettingsResult(saved=False)
    for config_field in fields(Config):
        setattr(config, config_field.name, getattr(new_config, config_field.name))
    if lens is not None:
        lens.setGeometry(
            config.lens_x,
            config.lens_y,
            max(MIN_WIDTH, config.lens_width),
            max(MIN_HEIGHT, config.lens_height),
        )
    failed_hotkeys: tuple[str, ...] = ()
    if hotkeys is not None:
        bindings = hotkey_bindings(config)
        results = hotkeys.set_bindings(bindings)
        failed_hotkeys = tuple(sequence for name, sequence in bindings.items() if not results.get(name, False))
        if failed_hotkeys:
            logger.warning("Не удалось зарегистрировать хоткеи: %s", ", ".join(failed_hotkeys))
    logger.info("Настройки сохранены и применены")
    return ApplySettingsResult(saved=True, failed_hotkeys=failed_hotkeys)


__all__ = [
    "ApplySettingsResult",
    "apply_settings",
    "hotkey_bindings",
    "save_lens_geometry",
]
