import os
import threading
import time
from pathlib import Path

import numpy as np
import pytest


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from babylonian_eye.app import save_lens_geometry  # noqa: E402
from babylonian_eye.cache import CachedBlock, TranslationCache  # noqa: E402
from babylonian_eye.capture import CaptureResult  # noqa: E402
from babylonian_eye.config import Config, load_config  # noqa: E402
from babylonian_eye.lens import (  # noqa: E402
    BORDER_WIDTH,
    MIN_HEIGHT,
    MIN_WIDTH,
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    Q19_STATUSES,
    STATUS_AUTH,
    STATUS_ERROR,
    STATUS_NETWORK,
    STATUS_NO_TEXT,
    STATUS_READY,
    STATUS_RECOGNIZING,
    STATUS_TRANSLATING,
    TITLE_HEIGHT,
    VK_F1,
    LensWindow,
    PipelineResult,
    TranslationPipeline,
    create_provider,
    make_overlay,
    parse_hotkey,
    status_for_error_kind,
)
from babylonian_eye.ocr import TextBlock  # noqa: E402
from babylonian_eye.translate import (  # noqa: E402
    AuthTranslationError,
    NetworkTranslationError,
    OtherTranslationError,
    RateLimitTranslationError,
)
from babylonian_eye.translate.google import GoogleTranslateProvider  # noqa: E402
from babylonian_eye.translate.openai_compat import OpenAICompatProvider  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_make_overlay_copies_only_block_rectangles() -> None:
    rendered = np.zeros((40, 60, 3), dtype=np.uint8)
    rendered[:] = (10, 20, 30)
    rendered[10:20, 15:35] = (200, 100, 50)
    blocks = [CachedBlock(rect=(15, 10, 35, 20), original="a", translation="б")]

    overlay = make_overlay(rendered, blocks)

    assert overlay.shape == (40, 60, 4)
    mask = np.zeros((40, 60), dtype=bool)
    mask[10:20, 15:35] = True
    assert np.all(overlay[~mask, 3] == 0)
    assert np.all(overlay[10:20, 15:35, 3] == 255)
    assert tuple(overlay[12, 16, :3]) == (50, 100, 200)


def test_make_overlay_clips_blocks_to_image_bounds() -> None:
    rendered = np.full((10, 10, 3), 7, dtype=np.uint8)
    blocks = [
        CachedBlock(rect=(-5, -5, 5, 5), original="a", translation="б"),
        CachedBlock(rect=(8, 8, 20, 20), original="b", translation="в"),
        CachedBlock(rect=(20, 20, 30, 30), original="c", translation="г"),
    ]

    overlay = make_overlay(rendered, blocks)

    assert np.all(overlay[0:5, 0:5, 3] == 255)
    assert np.all(overlay[8:10, 8:10, 3] == 255)
    assert int(overlay[:, :, 3].astype(bool).sum()) == 25 + 4


def test_make_overlay_rejects_wrong_shape() -> None:
    with pytest.raises(ValueError, match="формы"):
        make_overlay(np.zeros((10, 10), dtype=np.uint8), [])


def test_lens_window_restores_geometry_and_title(qapp: QApplication) -> None:
    config = Config(lens_x=25, lens_y=40, lens_width=420, lens_height=310)
    lens = LensWindow(config)

    assert lens.x() == 25
    assert lens.y() == 40
    assert lens.width() == 420
    assert lens.height() == 310
    assert lens.status == STATUS_READY
    assert lens.title_text() == "babylonian_eye — Готово"
    assert lens.content_rect().width() == 420 - 2 * BORDER_WIDTH
    assert lens.content_rect().height() == 310 - 2 * BORDER_WIDTH - TITLE_HEIGHT
    assert not lens.translation_visible


def test_lens_window_updates_status_and_clears_translation(qapp: QApplication) -> None:
    lens = LensWindow(Config(lens_width=300, lens_height=200))
    image = np.full((100, 200, 3), 220, dtype=np.uint8)
    blocks = [CachedBlock(rect=(10, 10, 90, 40), original="Hello", translation="Привет")]

    lens.set_status(STATUS_RECOGNIZING)
    lens.set_translation(image, blocks)
    assert lens.status == STATUS_RECOGNIZING
    assert lens.title_text() == "babylonian_eye — Распознавание…"
    assert lens.translation_visible

    pixmap = lens.grab()
    assert not pixmap.isNull()

    lens.clear_translation()
    assert not lens.translation_visible


def test_lens_window_empty_blocks_clear_translation(qapp: QApplication) -> None:
    lens = LensWindow(Config())
    image = np.zeros((20, 20, 3), dtype=np.uint8)
    lens.set_translation(image, [CachedBlock(rect=(0, 0, 5, 5), original="a", translation="б")])
    assert lens.translation_visible

    lens.set_translation(image, [])
    assert not lens.translation_visible


def _mouse_event(kind: QEvent.Type, local: QPointF, global_pos: QPointF, button: Qt.MouseButton = Qt.MouseButton.LeftButton) -> QMouseEvent:
    return QMouseEvent(kind, local, global_pos, button, button, Qt.KeyboardModifier.NoModifier)


def test_hit_test_recognizes_frame_zones(qapp: QApplication) -> None:
    lens = LensWindow(Config(lens_width=400, lens_height=300))

    assert lens.hit_test(QPoint(2, 2)) == "resize_top_left"
    assert lens.hit_test(QPoint(397, 2)) == "resize_top_right"
    assert lens.hit_test(QPoint(2, 297)) == "resize_bottom_left"
    assert lens.hit_test(QPoint(397, 297)) == "resize_bottom_right"
    assert lens.hit_test(QPoint(200, 2)) == "resize_top"
    assert lens.hit_test(QPoint(200, 297)) == "resize_bottom"
    assert lens.hit_test(QPoint(2, 150)) == "resize_left"
    assert lens.hit_test(QPoint(397, 150)) == "resize_right"
    assert lens.hit_test(QPoint(200, BORDER_WIDTH + 5)) == "move"
    assert lens.hit_test(QPoint(200, 150)) == "none"
    assert lens.hit_test(QPoint(-1, 150)) == "none"
    assert lens.hit_test(QPoint(200, 300)) == "none"


def test_drag_title_bar_moves_window_and_emits_geometry(qapp: QApplication) -> None:
    lens = LensWindow(Config(lens_x=25, lens_y=40, lens_width=400, lens_height=300))
    emitted: list[tuple[int, int, int, int]] = []
    lens.geometry_changed.connect(lambda x, y, w, h: emitted.append((x, y, w, h)))
    local = QPointF(100, BORDER_WIDTH + 5)
    global_start = lens.mapToGlobal(QPoint(100, BORDER_WIDTH + 5))

    lens.mousePressEvent(_mouse_event(QEvent.Type.MouseButtonPress, local, QPointF(global_start)))
    lens.mouseMoveEvent(_mouse_event(QEvent.Type.MouseMove, local, QPointF(global_start.x() + 30, global_start.y() + 20)))
    lens.mouseReleaseEvent(_mouse_event(QEvent.Type.MouseButtonRelease, local, QPointF(global_start.x() + 30, global_start.y() + 20)))

    assert (lens.x(), lens.y(), lens.width(), lens.height()) == (55, 60, 400, 300)
    assert emitted == [(55, 60, 400, 300)]


def test_drag_bottom_right_resizes_window(qapp: QApplication) -> None:
    lens = LensWindow(Config(lens_x=10, lens_y=20, lens_width=400, lens_height=300))
    local = QPointF(398, 298)
    global_start = lens.mapToGlobal(QPoint(398, 298))

    lens.mousePressEvent(_mouse_event(QEvent.Type.MouseButtonPress, local, QPointF(global_start)))
    lens.mouseMoveEvent(_mouse_event(QEvent.Type.MouseMove, local, QPointF(global_start.x() + 50, global_start.y() + 30)))
    lens.mouseReleaseEvent(_mouse_event(QEvent.Type.MouseButtonRelease, local, QPointF(global_start.x() + 50, global_start.y() + 30)))

    assert (lens.x(), lens.y(), lens.width(), lens.height()) == (10, 20, 450, 330)


def test_drag_top_left_respects_minimum_size(qapp: QApplication) -> None:
    lens = LensWindow(Config(lens_x=10, lens_y=20, lens_width=400, lens_height=300))
    local = QPointF(2, 2)
    global_start = lens.mapToGlobal(QPoint(2, 2))

    lens.mousePressEvent(_mouse_event(QEvent.Type.MouseButtonPress, local, QPointF(global_start)))
    lens.mouseMoveEvent(_mouse_event(QEvent.Type.MouseMove, local, QPointF(global_start.x() + 1000, global_start.y() + 1000)))
    lens.mouseReleaseEvent(_mouse_event(QEvent.Type.MouseButtonRelease, local, QPointF(global_start.x() + 1000, global_start.y() + 1000)))

    assert (lens.width(), lens.height()) == (MIN_WIDTH, MIN_HEIGHT)
    assert lens.x() == 10 + 400 - MIN_WIDTH
    assert lens.y() == 20 + 300 - MIN_HEIGHT


def test_click_through_only_inside_content_area(qapp: QApplication) -> None:
    lens = LensWindow(Config(lens_x=50, lens_y=60, lens_width=400, lens_height=300))
    content_global = lens.mapToGlobal(QPoint(200, 150))
    border_global = lens.mapToGlobal(QPoint(2, 150))

    lens._update_click_through_at(content_global)
    assert lens.click_through

    lens._update_click_through_at(border_global)
    assert not lens.click_through

    title_global = lens.mapToGlobal(QPoint(200, BORDER_WIDTH + 5))
    lens._update_click_through_at(title_global)
    assert not lens.click_through

    outside_global = lens.mapToGlobal(QPoint(500, 150))
    lens._update_click_through_at(outside_global)
    assert not lens.click_through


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


class _FakePipeline:
    def __init__(self) -> None:
        self.calls: list[tuple[int, int, int, int]] = []

    def process(
        self,
        left: int,
        top: int,
        width: int,
        height: int,
        on_status: object = None,
    ) -> PipelineResult:
        self.calls.append((left, top, width, height))
        if callable(on_status):
            on_status(STATUS_TRANSLATING)
        overlay = np.zeros((max(1, height), max(1, width), 4), dtype=np.uint8)
        blocks = (CachedBlock(rect=(0, 0, min(10, width), min(10, height)), original="a", translation="б"),)
        return PipelineResult(status=STATUS_READY, overlay=overlay, blocks=blocks)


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


def test_parse_hotkey() -> None:
    assert parse_hotkey("Ctrl+Alt+R") == (MOD_CONTROL | MOD_ALT, ord("R"))
    assert parse_hotkey("Shift+F5") == (MOD_SHIFT, VK_F1 + 4)
    with pytest.raises(ValueError, match="модификатор"):
        parse_hotkey("Hyper+R")
    with pytest.raises(ValueError, match="клавиша"):
        parse_hotkey("Ctrl+Alt+NoSuchKey")


def test_create_provider_selects_provider_and_validates_openai() -> None:
    assert isinstance(create_provider(Config()), GoogleTranslateProvider)
    openai_config = Config(provider="openai_compat", llm_base_url="https://example.invalid/v1", llm_model="m")
    assert isinstance(create_provider(openai_config), OpenAICompatProvider)
    with pytest.raises(OtherTranslationError):
        create_provider(Config(provider="openai_compat"))
    with pytest.raises(OtherTranslationError):
        create_provider(Config(provider="unknown"))


def test_dwell_triggers_once_after_configured_delay(qapp: QApplication) -> None:
    lens = LensWindow(Config(lens_x=100, lens_y=100, lens_width=400, lens_height=300, dwell_ms=500), pipeline=_FakePipeline())  # type: ignore[arg-type]
    triggered: list[int] = []
    lens.trigger_translation = lambda: triggered.append(1)  # type: ignore[method-assign]
    position = QPoint(200, 200)

    lens._update_dwell_at(position, 10.0)
    lens._update_dwell_at(position, 10.4)
    assert triggered == []
    lens._update_dwell_at(position, 10.5)
    assert len(triggered) == 1
    lens._update_dwell_at(position, 11.0)
    assert len(triggered) == 1

    moved = QPoint(205, 200)
    lens._update_dwell_at(moved, 12.0)
    lens._update_dwell_at(moved, 12.4)
    assert len(triggered) == 1
    lens._update_dwell_at(moved, 12.5)
    assert len(triggered) == 2

    lens._update_dwell_at(QPoint(50, 50), 13.0)
    lens._update_dwell_at(moved, 13.1)
    lens._update_dwell_at(moved, 13.6)
    assert len(triggered) == 3


def test_trigger_translation_runs_pipeline_and_shows_overlay(qapp: QApplication) -> None:
    pipeline = _FakePipeline()
    lens = LensWindow(Config(lens_x=100, lens_y=100, lens_width=400, lens_height=300), pipeline=pipeline)  # type: ignore[arg-type]

    lens.trigger_translation()
    deadline = time.monotonic() + 2.0
    while lens.worker_busy and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    qapp.processEvents()

    assert not lens.worker_busy
    assert len(pipeline.calls) == 1
    assert lens.status == STATUS_READY
    assert lens.translation_visible


def test_title_contains_all_q19_statuses(qapp: QApplication) -> None:
    lens = LensWindow(Config())
    for status in Q19_STATUSES:
        lens.set_status(status)
        assert lens.status == status
        assert lens.title_text() == f"babylonian_eye — {status}"


class _GatedPipeline:
    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()

    def process(
        self,
        left: int,
        top: int,
        width: int,
        height: int,
        on_status: object = None,
    ) -> PipelineResult:
        del left, top
        self.started.set()
        if callable(on_status):
            on_status(STATUS_TRANSLATING)
        self.release.wait(2.0)
        overlay = np.zeros((max(1, height), max(1, width), 4), dtype=np.uint8)
        blocks = (CachedBlock(rect=(0, 0, min(10, width), min(10, height)), original="a", translation="б"),)
        return PipelineResult(status=STATUS_READY, overlay=overlay, blocks=blocks)


def test_original_remains_visible_until_translation_ready(qapp: QApplication) -> None:
    pipeline = _GatedPipeline()
    lens = LensWindow(Config(lens_x=100, lens_y=100, lens_width=400, lens_height=300), pipeline=pipeline)  # type: ignore[arg-type]
    image = np.full((100, 200, 3), 220, dtype=np.uint8)
    old_blocks = [CachedBlock(rect=(10, 10, 90, 40), original="Old", translation="Старый")]
    lens.set_translation(image, old_blocks)
    assert lens.translation_visible

    lens.trigger_translation()
    assert pipeline.started.wait(2.0)
    assert lens.status == STATUS_RECOGNIZING
    assert "Распознавание…" in lens.title_text()
    assert not lens.translation_visible

    qapp.processEvents()
    assert lens.status == STATUS_TRANSLATING
    assert "Перевод…" in lens.title_text()
    assert not lens.translation_visible

    pipeline.release.set()
    deadline = time.monotonic() + 2.0
    while lens.worker_busy and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    qapp.processEvents()

    assert lens.status == STATUS_READY
    assert "Готово" in lens.title_text()
    assert lens.translation_visible


def test_non_ready_results_keep_original_visible(qapp: QApplication) -> None:
    lens = LensWindow(Config(lens_x=100, lens_y=100, lens_width=400, lens_height=300))
    image = np.full((100, 200, 3), 220, dtype=np.uint8)
    blocks = [CachedBlock(rect=(10, 10, 90, 40), original="Hello", translation="Привет")]
    for status in (STATUS_NO_TEXT, STATUS_NETWORK, STATUS_AUTH, STATUS_ERROR):
        lens.set_translation(image, blocks)
        assert lens.translation_visible

        lens._handle_pipeline_finished(lens._request_id, PipelineResult(status=status))

        assert lens.status == status
        assert status in lens.title_text()
        assert not lens.translation_visible


def test_save_lens_geometry_persists_and_restores(tmp_path: Path, qapp: QApplication) -> None:
    config_path = tmp_path / "config.toml"
    config = Config()

    save_lens_geometry(config, 15, 25, 510, 330, config_path)

    assert (config.lens_x, config.lens_y, config.lens_width, config.lens_height) == (15, 25, 510, 330)
    loaded = load_config(config_path)
    assert (loaded.lens_x, loaded.lens_y, loaded.lens_width, loaded.lens_height) == (15, 25, 510, 330)
    lens = LensWindow(loaded)
    assert (lens.x(), lens.y(), lens.width(), lens.height()) == (15, 25, 510, 330)


def test_lens_geometry_clamps_to_minimum_size(qapp: QApplication) -> None:
    lens = LensWindow(Config(lens_width=10, lens_height=10))

    assert (lens.width(), lens.height()) == (MIN_WIDTH, MIN_HEIGHT)
