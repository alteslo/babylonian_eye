import json

import httpx
import pytest

from babylonian_eye.core.translate import (
    AuthTranslationError,
    NetworkTranslationError,
    OtherTranslationError,
    RateLimitTranslationError,
)
from babylonian_eye.core.translate.openai_compat import OpenAICompatProvider


def _success_response(translations: list[str]) -> httpx.Response:
    content = json.dumps(translations, ensure_ascii=False)
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def _make_provider(handler, **kwargs) -> OpenAICompatProvider:
    transport = httpx.MockTransport(handler)
    return OpenAICompatProvider(
        base_url="https://api.example.com/v1",
        api_key="secret",
        model="test-model",
        transport=transport,
        **kwargs,
    )


def test_openai_compat_provider_sends_one_message_and_returns_order() -> None:
    requests_seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_seen.append(request)
        return _success_response(["Привет", "Мир"])

    provider = _make_provider(handler)

    result = provider.translate(["Hello", "World"])

    assert result == ["Привет", "Мир"]
    assert len(requests_seen) == 1
    request = requests_seen[0]
    assert str(request.url) == "https://api.example.com/v1/chat/completions"
    assert request.headers["Authorization"] == "Bearer secret"
    body = json.loads(request.content)
    assert body["model"] == "test-model"
    assert len(body["messages"]) == 1
    assert body["messages"][0]["role"] == "user"
    prompt = body["messages"][0]["content"]
    assert "1. Hello" in prompt
    assert "2. World" in prompt
    assert "JSON array" in prompt


def test_openai_compat_provider_accepts_fenced_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        content = '```json\n["Привет", "Мир"]\n```'
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    provider = _make_provider(handler)

    assert provider.translate(["Hello", "World"]) == ["Привет", "Мир"]


def test_openai_compat_provider_empty_list_does_not_call_http() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("HTTP-запрос не должен выполняться")

    provider = _make_provider(handler)

    assert provider.translate([]) == []


def test_openai_compat_provider_requires_api_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("HTTP-запрос не должен выполняться")

    provider = OpenAICompatProvider(
        base_url="https://api.example.com/v1",
        api_key="",
        model="test-model",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(AuthTranslationError) as exc_info:
        provider.translate(["Hello"])

    assert exc_info.value.kind == "auth"


def test_openai_compat_provider_retries_network_error_once() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.ConnectError("connection failed", request=request)
        return _success_response(["Привет"])

    provider = _make_provider(handler)

    assert provider.translate(["Hello"]) == ["Привет"]
    assert attempts == 2


def test_openai_compat_provider_raises_network_after_two_attempts() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("timeout", request=request)

    provider = _make_provider(handler)

    with pytest.raises(NetworkTranslationError) as exc_info:
        provider.translate(["Hello"])

    assert exc_info.value.kind == "network"
    assert attempts == 2


@pytest.mark.parametrize("status_code", [401, 403])
def test_openai_compat_provider_maps_auth_error(status_code: int) -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(status_code, json={"error": "unauthorized"})

    provider = _make_provider(handler)

    with pytest.raises(AuthTranslationError) as exc_info:
        provider.translate(["Hello"])

    assert exc_info.value.kind == "auth"
    assert attempts == 1


def test_openai_compat_provider_maps_rate_limit() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(429, json={"error": "rate limit"})

    provider = _make_provider(handler)

    with pytest.raises(RateLimitTranslationError) as exc_info:
        provider.translate(["Hello"])

    assert exc_info.value.kind == "rate_limit"
    assert attempts == 1


def test_openai_compat_provider_maps_server_error_to_other() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="internal error")

    provider = _make_provider(handler)

    with pytest.raises(OtherTranslationError) as exc_info:
        provider.translate(["Hello"])

    assert exc_info.value.kind == "other"


@pytest.mark.parametrize(
    "content",
    [
        "not a json array",
        '["one"]',
        '{"translations": ["one"]}',
    ],
)
def test_openai_compat_provider_rejects_invalid_content(content: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    provider = _make_provider(handler)

    with pytest.raises(OtherTranslationError) as exc_info:
        provider.translate(["Hello", "World"])

    assert exc_info.value.kind == "other"


def test_openai_compat_provider_rejects_malformed_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not json")

    provider = _make_provider(handler)

    with pytest.raises(OtherTranslationError) as exc_info:
        provider.translate(["Hello"])

    assert exc_info.value.kind == "other"
