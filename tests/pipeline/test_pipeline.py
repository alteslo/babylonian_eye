import os
from pathlib import Path

import numpy as np
import pytest


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from babylonian_eye.core.cache import TranslationCache  # noqa: E402
from babylonian_eye.core.capture import CaptureResult  # noqa: E402
from babylonian_eye.core.config import Config  # noqa: E402
from babylonian_eye.core.models import CachedBlock, TextBlock  # noqa: E402
from babylonian_eye.core.translate import (  # noqa: E402
    AuthTranslationError,
    NetworkTranslationError,
    OtherTranslationError,
    RateLimitTranslationError,
)
from babylonian_eye.core.translate.google import GoogleTranslateProvider  # noqa: E402
from babylonian_eye.core.translate.openai_compat import OpenAICompatProvider  # noqa: E402
from babylonian_eye.pipeline.pipeline import TranslationPipeline, create_provider  # noqa: E402
from babylonian_eye.pipeline.statuses import (  # noqa: E402
    STATUS_AUTH,
    STATUS_ERROR,
    STATUS_NETWORK,
    STATUS_NO_TEXT,
    STATUS_READY,
    STATUS_RECOGNIZING,
    STATUS_TRANSLATING,
    status_for_error_kind,
)


class _FakeCapture:
    def __init__(self, image: np.ndarray, sha256: str) -> None:
        self.image = image
        self.sha256 = sha256
        self.calls: list[tuple[int, int, int, int]] = []

    def __call__(self, left: int, top: int, width: int, height: int) -> CaptureResult:
        self.calls.append((left, top, width, height))
        return CaptureResult(image=self.image, sha256=self.sha256)


class _FakeOcr:
    def __init__(self, blocks: list[TextBlock]) -> None:
        self.blocks = blocks
        self.calls = 0

    def recognize(self, image: np.ndarray) -> list[TextBlock]:
        del image
        self.calls += 1
        return list(self.blocks)


class _FakeProvider:
    def __init__(self, translations: list[str] | None = None, error: Exception | None = None) -> None:
        self.translations = translations or []
        self.error = error
        self.calls: list[list[str]] = []

    def translate(self, texts: list[str]) -> list[str]:
        self.calls.append(list(texts))
        if self.error is not None:
            raise self.error
        return list(self.translations)


def _make_pipeline(
    tmp_path: Path,
    ocr: _FakeOcr,
    provider: _FakeProvider,
    *,
    sha256: str = "area-hash",
    image: np.ndarray | None = None,
) -> tuple[TranslationPipeline, TranslationCache, _FakeCapture]:
    cache = TranslationCache(tmp_path / "cache.sqlite3")
    source = image if image is not None else np.full((100, 200, 3), 220, dtype=np.uint8)
    capture_func = _FakeCapture(source, sha256)
    pipeline = TranslationPipeline(
        cache,
        ocr_engine=ocr,  # type: ignore[arg-type]
        provider_factory=lambda: provider,  # type: ignore[arg-type]
        capture_func=capture_func,
    )
    return pipeline, cache, capture_func


def test_pipeline_cache_miss_then_cache_hit(tmp_path: Path) -> None:
    ocr = _FakeOcr([TextBlock(rect=(10, 10, 90, 40), text="Hello")])
    provider = _FakeProvider(["Привет"])
    pipeline, cache, _ = _make_pipeline(tmp_path, ocr, provider)
    statuses: list[str] = []

    result = pipeline.process(0, 0, 200, 100, on_status=statuses.append)

    assert statuses == [STATUS_RECOGNIZING, STATUS_TRANSLATING]
    assert result.status == STATUS_READY
    assert result.overlay is not None
    assert result.overlay.shape == (100, 200, 4)
    assert result.blocks == (CachedBlock(rect=(10, 10, 90, 40), original="Hello", translation="Привет"),)
    assert ocr.calls == 1
    assert provider.calls == [["Hello"]]
    assert cache.get("area-hash") == [CachedBlock(rect=(10, 10, 90, 40), original="Hello", translation="Привет")]

    statuses_second: list[str] = []
    second = pipeline.process(0, 0, 200, 100, on_status=statuses_second.append)

    assert statuses_second == []
    assert second.status == STATUS_READY
    assert second.overlay is not None
    assert second.blocks == result.blocks
    assert ocr.calls == 1
    assert provider.calls == [["Hello"]]
    cache.close()


def test_pipeline_returns_no_text_without_translation(tmp_path: Path) -> None:
    ocr = _FakeOcr([])
    provider = _FakeProvider(["Привет"])
    pipeline, cache, _ = _make_pipeline(tmp_path, ocr, provider)
    statuses: list[str] = []

    result = pipeline.process(0, 0, 200, 100, on_status=statuses.append)

    assert statuses == [STATUS_RECOGNIZING]
    assert result.status == STATUS_NO_TEXT
    assert result.overlay is None
    assert provider.calls == []
    cache.close()


@pytest.mark.parametrize(
    ("error", "expected_status", "expected_kind"),
    [
        (NetworkTranslationError("нет сети"), STATUS_NETWORK, "network"),
        (AuthTranslationError("ключ"), STATUS_AUTH, "auth"),
        (RateLimitTranslationError("лимит"), STATUS_ERROR, "rate_limit"),
        (OtherTranslationError("ошибка"), STATUS_ERROR, "other"),
    ],
)
def test_pipeline_maps_translation_errors(tmp_path: Path, error: Exception, expected_status: str, expected_kind: str) -> None:
    ocr = _FakeOcr([TextBlock(rect=(10, 10, 90, 40), text="Hello")])
    provider = _FakeProvider(error=error)
    pipeline, cache, _ = _make_pipeline(tmp_path, ocr, provider)

    result = pipeline.process(0, 0, 200, 100)

    assert result.status == expected_status
    assert result.error_kind == expected_kind
    assert result.overlay is None
    assert cache.get("area-hash") is None
    cache.close()


def test_status_for_error_kind() -> None:
    assert status_for_error_kind("network") == STATUS_NETWORK
    assert status_for_error_kind("auth") == STATUS_AUTH
    assert status_for_error_kind("rate_limit") == STATUS_ERROR
    assert status_for_error_kind("other") == STATUS_ERROR


def test_create_provider_selects_provider_and_validates_openai() -> None:
    assert isinstance(create_provider(Config()), GoogleTranslateProvider)
    openai_config = Config(provider="openai_compat", llm_base_url="https://example.invalid/v1", llm_model="m")
    assert isinstance(create_provider(openai_config), OpenAICompatProvider)
    with pytest.raises(OtherTranslationError):
        create_provider(Config(provider="openai_compat"))
    with pytest.raises(OtherTranslationError):
        create_provider(Config(provider="unknown"))
