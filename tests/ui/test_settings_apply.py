import os
import sys
from pathlib import Path


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from babylonian_eye.core.config import Config, load_config  # noqa: E402
from babylonian_eye.core.constants import DEFAULT_HOTKEYS, HOTKEY_REFRESH, HOTKEY_TOGGLE_LENS  # noqa: E402
from babylonian_eye.ui.constants import MIN_HEIGHT, MIN_WIDTH  # noqa: E402
from babylonian_eye.ui.hotkeys import HotkeyManager  # noqa: E402
from babylonian_eye.ui.lens import LensWindow  # noqa: E402
from babylonian_eye.ui.settings_apply import apply_settings, hotkey_bindings, save_lens_geometry  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_hotkey_bindings_uses_defaults_for_empty_values() -> None:
    assert hotkey_bindings(Config()) == DEFAULT_HOTKEYS
    config = Config(hotkey_toggle_lens="Ctrl+Shift+L", hotkey_refresh="")
    bindings = hotkey_bindings(config)
    assert bindings[HOTKEY_TOGGLE_LENS] == "Ctrl+Shift+L"
    assert bindings[HOTKEY_REFRESH] == DEFAULT_HOTKEYS[HOTKEY_REFRESH]


def test_apply_settings_saves_and_applies_config(qapp: QApplication, tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config = Config()
    lens = LensWindow(config)
    parent = QWidget()
    hotkeys = HotkeyManager(parent)
    new_config = Config(
        provider="openai_compat",
        hotkey_toggle_lens="Ctrl+Shift+L",
        hotkey_refresh="Ctrl+Shift+R",
        hotkey_region="Ctrl+Shift+T",
        dwell_ms=800,
        llm_base_url="https://example.invalid/v1",
        llm_model="model-x",
        llm_api_key="",
        lens_x=11,
        lens_y=22,
        lens_width=333,
        lens_height=222,
    )

    result = apply_settings(config, new_config, lens=lens, hotkeys=hotkeys, path=config_path)

    assert result.saved
    assert result.failed_hotkeys == ()
    assert config_path.exists()
    assert load_config(config_path) == new_config
    assert config == new_config
    assert (lens.x(), lens.y(), lens.width(), lens.height()) == (11, 22, 333, 222)
    assert hotkeys.active_bindings == {
        HOTKEY_TOGGLE_LENS: "Ctrl+Shift+L",
        HOTKEY_REFRESH: "Ctrl+Shift+R",
        "region": "Ctrl+Shift+T",
    }
    hotkeys.unregister_all()
    parent.close()


def test_apply_settings_clamps_lens_to_minimum_size(qapp: QApplication, tmp_path: Path) -> None:
    config = Config()
    lens = LensWindow(config)
    new_config = Config(lens_width=10, lens_height=10)

    assert apply_settings(config, new_config, lens=lens, path=tmp_path / "config.toml").saved

    assert (lens.width(), lens.height()) == (MIN_WIDTH, MIN_HEIGHT)


@pytest.mark.skipif(sys.platform == "win32", reason="На Windows ключ шифруется через DPAPI")
def test_apply_settings_does_not_mutate_on_save_failure(qapp: QApplication, tmp_path: Path) -> None:
    config = Config()
    lens = LensWindow(config)
    new_config = Config(llm_api_key="secret", lens_width=500)
    config_path = tmp_path / "config.toml"

    result = apply_settings(config, new_config, lens=lens, path=config_path)

    assert not result.saved
    assert result.failed_hotkeys == ()
    assert not config_path.exists()
    assert config.lens_width == 400
    assert config.llm_api_key == ""
    assert lens.width() == 400


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI доступен только на Windows")
def test_apply_settings_encrypts_key_with_dpapi(qapp: QApplication, tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config = Config()

    result = apply_settings(config, Config(llm_api_key="secret-key"), path=config_path)

    assert result.saved
    content = config_path.read_text(encoding="utf-8")
    assert "secret-key" not in content
    assert load_config(config_path).llm_api_key == "secret-key"


def test_apply_settings_reports_failed_hotkeys_and_keeps_saved_config(qapp: QApplication, tmp_path: Path) -> None:
    class _FakeHotkeys:
        def __init__(self) -> None:
            self.calls: list[dict[str, str]] = []

        def set_bindings(self, bindings: dict[str, str]) -> dict[str, bool]:
            self.calls.append(dict(bindings))
            return {HOTKEY_TOGGLE_LENS: True, HOTKEY_REFRESH: False, "region": False}

    config_path = tmp_path / "config.toml"
    config = Config()
    new_config = Config(hotkey_toggle_lens="Ctrl+Shift+L", hotkey_refresh="Ctrl+Shift+R")
    hotkeys = _FakeHotkeys()

    result = apply_settings(config, new_config, hotkeys=hotkeys, path=config_path)  # type: ignore[arg-type]

    assert result.saved
    assert result.failed_hotkeys == ("Ctrl+Shift+R", "Ctrl+Alt+T")
    assert hotkeys.calls == [
        {
            HOTKEY_TOGGLE_LENS: "Ctrl+Shift+L",
            HOTKEY_REFRESH: "Ctrl+Shift+R",
            "region": "Ctrl+Alt+T",
        }
    ]
    assert load_config(config_path) == new_config


def test_save_lens_geometry_does_not_mutate_on_save_failure(tmp_path: Path) -> None:
    config = Config(lens_x=1, lens_y=2, lens_width=400, lens_height=300)
    bad_path = tmp_path / "as_dir"
    bad_path.mkdir()

    save_lens_geometry(config, 50, 60, 500, 400, bad_path)

    assert (config.lens_x, config.lens_y, config.lens_width, config.lens_height) == (1, 2, 400, 300)


def test_save_lens_geometry_persists_and_restores(tmp_path: Path, qapp: QApplication) -> None:
    config_path = tmp_path / "config.toml"
    config = Config()

    save_lens_geometry(config, 15, 25, 510, 330, config_path)

    assert (config.lens_x, config.lens_y, config.lens_width, config.lens_height) == (15, 25, 510, 330)
    loaded = load_config(config_path)
    assert (loaded.lens_x, loaded.lens_y, loaded.lens_width, loaded.lens_height) == (15, 25, 510, 330)
    lens = LensWindow(loaded)
    assert (lens.x(), lens.y(), lens.width(), lens.height()) == (15, 25, 510, 330)
