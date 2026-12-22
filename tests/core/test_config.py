import logging
import sys
from pathlib import Path

import pytest

from babylonian_eye.core.config import (
    Config,
    ConfigError,
    load_config,
    load_or_create_config,
    save_config,
)
from babylonian_eye.platform.dpapi import DPAPIError


def test_defaults() -> None:
    config = Config()
    assert config.provider == "google"
    assert config.hotkey_toggle_lens == "Ctrl+Alt+L"
    assert config.hotkey_refresh == "Ctrl+Alt+R"
    assert config.hotkey_region == "Ctrl+Alt+T"
    assert config.dwell_ms == 500
    assert config.llm_base_url == ""
    assert config.llm_model == ""
    assert config.llm_api_key == ""
    assert (config.lens_x, config.lens_y, config.lens_width, config.lens_height) == (100, 100, 400, 300)


def test_load_missing_file_returns_defaults(tmp_path: Path) -> None:
    assert load_config(tmp_path / "config.toml") == Config()


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config = Config(
        provider="openai_compat",
        dwell_ms=700,
        llm_base_url="https://example.invalid/v1",
        llm_model="test-model",
        lens_x=10,
        lens_y=20,
        lens_width=300,
        lens_height=200,
    )
    assert save_config(config, config_path) == config_path
    assert config_path.exists()
    assert load_config(config_path) == config


def test_save_creates_parent_directories(tmp_path: Path) -> None:
    config_path = tmp_path / "nested" / "config.toml"
    save_config(Config(), config_path)
    assert config_path.exists()


def test_load_or_create_creates_file(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config = load_or_create_config(config_path)
    assert config_path.exists()
    assert config == Config()
    assert load_config(config_path) == Config()


def test_load_or_create_uses_env_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BABYLONIAN_EYE_HOME", str(tmp_path))
    load_or_create_config()
    assert (tmp_path / "config.toml").exists()


def test_load_rejects_wrong_type(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text('dwell_ms = "fast"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="dwell_ms"):
        load_config(config_path)


def test_load_rejects_bool_for_int(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text("dwell_ms = true\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="dwell_ms"):
        load_config(config_path)


def test_load_rejects_invalid_toml(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text("provider = \n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(config_path)


def test_plaintext_api_key_is_ignored(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text('llm_api_key = "secret"\n', encoding="utf-8")
    assert load_config(config_path).llm_api_key == ""


def test_invalid_encrypted_key_logged_and_ignored(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text('llm_api_key_encrypted = "!!!"\n', encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="babylonian_eye.core.config"):
        config = load_config(config_path)
    assert config.llm_api_key == ""
    assert "ключ LLM" in caplog.text


@pytest.mark.skipif(sys.platform == "win32", reason="На Windows ключ шифруется")
def test_load_substitutes_default_for_invalid_provider(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text('provider = "yandex"\n', encoding="utf-8")
    with caplog.at_level(logging.ERROR, logger="babylonian_eye.core.config"):
        config = load_config(config_path)
    assert config.provider == "google"
    assert "provider" in caplog.text


@pytest.mark.parametrize(
    ("key", "value", "default"),
    [
        ("dwell_ms", "0", 500),
        ("dwell_ms", "-100", 500),
        ("lens_width", "0", 400),
        ("lens_height", "-5", 300),
    ],
)
def test_load_substitutes_default_for_non_positive_values(tmp_path: Path, caplog: pytest.LogCaptureFixture, key: str, value: str, default: int) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text(f"{key} = {value}\n", encoding="utf-8")
    with caplog.at_level(logging.ERROR, logger="babylonian_eye.core.config"):
        config = load_config(config_path)
    assert getattr(config, key) == default
    assert key in caplog.text


@pytest.mark.skipif(sys.platform == "win32", reason="На Windows ключ шифруется")
def test_save_with_key_fails_on_non_windows(tmp_path: Path) -> None:
    with pytest.raises(DPAPIError):
        save_config(Config(llm_api_key="secret"), tmp_path / "config.toml")
