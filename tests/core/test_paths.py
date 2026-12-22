import sys
from pathlib import Path

import pytest

from babylonian_eye.core import paths


REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def test_dev_data_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert paths.get_data_dir() == REPO_ROOT


def test_env_overrides_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "data"
    monkeypatch.setenv(paths.ENV_HOME, str(data_dir))
    assert paths.get_data_dir() == data_dir
    assert paths.get_config_path() == data_dir / "config.toml"
    assert paths.get_cache_dir() == data_dir / "cache"
    assert paths.get_log_path() == data_dir / "babylonian_eye.log"


def test_frozen_uses_executable_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    exe_dir = tmp_path / "app"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "babylonian_eye.exe"))
    assert paths.get_data_dir() == exe_dir


def test_env_has_priority_over_frozen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "data"
    monkeypatch.setenv(paths.ENV_HOME, str(data_dir))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "app" / "babylonian_eye.exe"))
    assert paths.get_data_dir() == data_dir


def test_ensure_data_dir_creates_missing_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "nested" / "data"
    monkeypatch.setenv(paths.ENV_HOME, str(data_dir))
    assert paths.ensure_data_dir() == data_dir
    assert data_dir.is_dir()
