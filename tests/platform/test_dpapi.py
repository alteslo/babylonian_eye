import sys
from pathlib import Path

import pytest

from babylonian_eye.core.config import Config, load_config, save_config
from babylonian_eye.platform.dpapi import DPAPIError, decrypt_api_key, encrypt_api_key


def test_empty_key_roundtrip_without_dpapi() -> None:
    assert encrypt_api_key("") == ""
    assert decrypt_api_key("") == ""


def test_decrypt_invalid_base64() -> None:
    with pytest.raises(DPAPIError):
        decrypt_api_key("not base64!!")


@pytest.mark.skipif(sys.platform == "win32", reason="DPAPI доступен только на Windows")
def test_dpapi_unavailable_on_non_windows() -> None:
    with pytest.raises(DPAPIError, match="Windows"):
        encrypt_api_key("secret")


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI доступен только на Windows")
def test_dpapi_roundtrip(tmp_path: Path) -> None:
    token = encrypt_api_key("secret-key")
    assert token != ""
    assert "secret-key" not in token
    assert decrypt_api_key(token) == "secret-key"

    config_path = tmp_path / "config.toml"
    save_config(Config(llm_api_key="secret-key"), config_path)
    assert "secret-key" not in config_path.read_text(encoding="utf-8")
    assert load_config(config_path).llm_api_key == "secret-key"
