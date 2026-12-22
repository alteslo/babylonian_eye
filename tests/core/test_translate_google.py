import time

import deep_translator.google as google_module
import pytest
import requests

from babylonian_eye.core.translate import (
    NetworkTranslationError,
    OtherTranslationError,
    RateLimitTranslationError,
)
from babylonian_eye.core.translate.google import GoogleTranslateProvider


class _FakeResponse:
    def __init__(self, status_code: int, text: str = "") -> None:
        self.status_code = status_code
        self.text = text

    def close(self) -> None:
        pass


def _install_fake_get(monkeypatch: pytest.MonkeyPatch, handler) -> list[dict]:
    calls: list[dict] = []

    def fake_get(url, params=None, proxies=None):
        calls.append({"url": url, "params": dict(params or {}), "proxies": proxies})
        return handler(params or {})

    monkeypatch.setattr(google_module.requests, "get", fake_get)
    return calls


def test_google_provider_returns_translations_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(params: dict) -> _FakeResponse:
        translations = {"Hello": "Привет", "World": "Мир"}
        return _FakeResponse(200, f'<html><div class="t0">{translations[params["q"]]}</div></html>')

    calls = _install_fake_get(monkeypatch, handler)
    provider = GoogleTranslateProvider()

    result = provider.translate(["Hello", "World"])

    assert result == ["Привет", "Мир"]
    assert [call["params"]["q"] for call in calls] == ["Hello", "World"]
    assert all(call["params"]["sl"] == "en" for call in calls)
    assert all(call["params"]["tl"] == "ru" for call in calls)


def test_google_provider_empty_list_does_not_call_http(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(params: dict) -> _FakeResponse:
        raise AssertionError("HTTP-запрос не должен выполняться")

    _install_fake_get(monkeypatch, handler)
    provider = GoogleTranslateProvider()

    assert provider.translate([]) == []


def test_google_provider_maps_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(params: dict) -> _FakeResponse:
        return _FakeResponse(429)

    _install_fake_get(monkeypatch, handler)
    provider = GoogleTranslateProvider()

    with pytest.raises(RateLimitTranslationError) as exc_info:
        provider.translate(["Hello"])

    assert exc_info.value.kind == "rate_limit"


def test_google_provider_maps_network_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(params: dict) -> _FakeResponse:
        raise requests.ConnectionError("connection failed")

    _install_fake_get(monkeypatch, handler)
    provider = GoogleTranslateProvider()

    with pytest.raises(NetworkTranslationError) as exc_info:
        provider.translate(["Hello"])

    assert exc_info.value.kind == "network"


def test_google_provider_maps_missing_translation_to_other(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(params: dict) -> _FakeResponse:
        return _FakeResponse(200, "<html><body>no translation</body></html>")

    _install_fake_get(monkeypatch, handler)
    provider = GoogleTranslateProvider()

    with pytest.raises(OtherTranslationError) as exc_info:
        provider.translate(["Hello"])

    assert exc_info.value.kind == "other"


def test_google_provider_times_out_request(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(params: dict) -> _FakeResponse:
        time.sleep(0.3)
        return _FakeResponse(200, '<div class="t0">Привет</div>')

    _install_fake_get(monkeypatch, handler)
    provider = GoogleTranslateProvider(timeout=0.05)

    started = time.monotonic()
    with pytest.raises(NetworkTranslationError) as exc_info:
        provider.translate(["Hello"])
    elapsed = time.monotonic() - started

    assert exc_info.value.kind == "network"
    assert elapsed < 0.25
