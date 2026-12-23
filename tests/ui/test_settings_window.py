import os
from pathlib import Path


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from babylonian_eye.core.cache import TranslationCache  # noqa: E402
from babylonian_eye.core.config import Config
from babylonian_eye.core.models import CachedBlock, Rect  # noqa: E402
from babylonian_eye.ui.constants import MIN_HEIGHT, MIN_WIDTH  # noqa: E402
from babylonian_eye.ui.settings_window import SettingsWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _make_config() -> Config:
    return Config(
        provider="openai_compat",
        hotkey_toggle_lens="Ctrl+Alt+L",
        hotkey_refresh="Ctrl+Alt+R",
        hotkey_region="Ctrl+Alt+T",
        dwell_ms=500,
        llm_base_url="https://example.invalid/v1",
        llm_model="test-model",
        llm_api_key="secret-key",
        lens_x=10,
        lens_y=20,
        lens_width=400,
        lens_height=300,
    )


def test_settings_window_loads_config_values(qapp: QApplication) -> None:
    config = _make_config()
    window = SettingsWindow(config)

    assert window.hotkey_toggle_edit.text() == "Ctrl+Alt+L"
    assert window.hotkey_refresh_edit.text() == "Ctrl+Alt+R"
    assert window.hotkey_region_edit.text() == "Ctrl+Alt+T"
    assert window.provider_combo.currentData() == "openai_compat"
    assert window.llm_base_url_edit.text() == "https://example.invalid/v1"
    assert window.llm_model_edit.text() == "test-model"
    assert window.llm_api_key_edit.text() == ""
    assert window.llm_api_key_edit.echoMode() == window.llm_api_key_edit.EchoMode.Password
    assert window.dwell_spin.value() == 500
    assert (window.lens_x_spin.value(), window.lens_y_spin.value(), window.lens_width_spin.value(), window.lens_height_spin.value()) == (10, 20, 400, 300)
    assert not window.clear_cache_button.isEnabled()


def test_provider_combo_toggles_openai_fields(qapp: QApplication) -> None:
    window = SettingsWindow(Config(provider="google"))

    assert not window.llm_base_url_edit.isEnabled()
    assert not window.llm_model_edit.isEnabled()
    assert not window.llm_api_key_edit.isEnabled()

    window.provider_combo.setCurrentIndex(window.provider_combo.findData("openai_compat"))

    assert window.llm_base_url_edit.isEnabled()
    assert window.llm_model_edit.isEnabled()
    assert window.llm_api_key_edit.isEnabled()


def test_collect_config_returns_updated_values_and_keeps_key_when_empty(qapp: QApplication) -> None:
    config = _make_config()
    window = SettingsWindow(config)
    window.hotkey_toggle_edit.setText("Ctrl+Shift+L")
    window.hotkey_refresh_edit.setText("Ctrl+Shift+R")
    window.hotkey_region_edit.setText("Ctrl+Shift+T")
    window.provider_combo.setCurrentIndex(window.provider_combo.findData("google"))
    window.llm_base_url_edit.setText("https://other.invalid/v1")
    window.llm_model_edit.setText("other-model")
    window.dwell_spin.setValue(750)
    window.lens_x_spin.setValue(30)
    window.lens_y_spin.setValue(40)
    window.lens_width_spin.setValue(500)
    window.lens_height_spin.setValue(350)

    result = window.collect_config()

    assert result.hotkey_toggle_lens == "Ctrl+Shift+L"
    assert result.hotkey_refresh == "Ctrl+Shift+R"
    assert result.hotkey_region == "Ctrl+Shift+T"
    assert result.provider == "google"
    assert result.llm_base_url == "https://other.invalid/v1"
    assert result.llm_model == "other-model"
    assert result.llm_api_key == "secret-key"
    assert result.dwell_ms == 750
    assert (result.lens_x, result.lens_y, result.lens_width, result.lens_height) == (30, 40, 500, 350)
    assert config.hotkey_toggle_lens == "Ctrl+Alt+L"

    window.llm_api_key_edit.setText("new-key")
    assert window.collect_config().llm_api_key == "new-key"


def test_validation_errors_detects_invalid_and_duplicate_hotkeys(qapp: QApplication) -> None:
    window = SettingsWindow(Config())

    assert window.validation_errors() == []

    window.hotkey_toggle_edit.setText("Hyper+L")
    window.hotkey_refresh_edit.setText("Ctrl+Alt+T")
    window.hotkey_region_edit.setText("Ctrl+Alt+T")

    errors = window.validation_errors()

    assert any("Показать/скрыть линзу" in error for error in errors)
    assert any("совпадает" in error and "Выделить область" in error for error in errors)


def test_validation_requires_openai_url_and_model(qapp: QApplication) -> None:
    window = SettingsWindow(Config(provider="openai_compat"))

    errors = window.validation_errors()

    assert any("Базовый URL" in error for error in errors)
    assert any("Модель" in error for error in errors)

    window.llm_base_url_edit.setText("https://example.invalid/v1")
    window.llm_model_edit.setText("model-x")

    assert window.validation_errors() == []

    window.provider_combo.setCurrentIndex(window.provider_combo.findData("google"))
    window.llm_base_url_edit.clear()
    window.llm_model_edit.clear()

    assert window.validation_errors() == []


def test_validation_accepts_empty_hotkey_as_default(qapp: QApplication) -> None:
    window = SettingsWindow(Config())
    window.hotkey_toggle_edit.clear()

    assert window.validation_errors() == []
    assert window.collect_config().hotkey_toggle_lens == ""
    assert window.hotkey_toggle_edit.placeholderText() == "По умолчанию: Ctrl+Alt+L"

    window.hotkey_refresh_edit.setText("Ctrl+Alt+L")

    errors = window.validation_errors()
    assert any("совпадает" in error for error in errors)


def test_lens_size_spinboxes_use_minimum_constants(qapp: QApplication) -> None:
    window = SettingsWindow(Config(lens_width=10, lens_height=10))

    assert window.lens_width_spin.minimum() == MIN_WIDTH
    assert window.lens_height_spin.minimum() == MIN_HEIGHT
    assert window.lens_width_spin.value() == MIN_WIDTH
    assert window.lens_height_spin.value() == MIN_HEIGHT


def test_delete_key_button_clears_saved_key_until_new_key_entered(qapp: QApplication) -> None:
    window = SettingsWindow(_make_config())

    assert window.delete_key_button.isEnabled()
    window.delete_key_button.click()

    assert window.llm_api_key_edit.text() == ""
    assert window.collect_config().llm_api_key == ""
    assert not window.delete_key_button.isEnabled()

    window.llm_api_key_edit.setText("new-key")

    assert window.collect_config().llm_api_key == "new-key"
    assert window.delete_key_button.isEnabled()

    window.delete_key_button.click()
    assert window.collect_config().llm_api_key == ""


def test_clear_cache_empties_cache_and_updates_label(qapp: QApplication, tmp_path: Path) -> None:
    cache = TranslationCache(tmp_path / "cache.sqlite3")
    cache.put("key", [CachedBlock(rect=Rect(0, 0, 10, 10), original="a", translation="б")])
    window = SettingsWindow(Config(), cache=cache)
    assert window.clear_cache_button.isEnabled()
    assert "Записей: 1" in window.cache_status_label.text()

    window.clear_cache_button.click()

    assert cache.entry_count() == 0
    assert "Записей: 0" in window.cache_status_label.text()
    assert "Кэш очищен" in window.cache_status_label.text()
    cache.close()
