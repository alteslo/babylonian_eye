import os
import threading
import time


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent, QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from babylonian_eye.region import MIN_SELECTION_SIZE, SelectionOverlay, virtual_screen_rect  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _mouse_event(kind: QEvent.Type, local: QPointF, global_pos: QPointF, button: Qt.MouseButton = Qt.MouseButton.LeftButton) -> QMouseEvent:
    return QMouseEvent(kind, local, global_pos, button, button, Qt.KeyboardModifier.NoModifier)


def _select(overlay: SelectionOverlay, start: QPoint, end: QPoint) -> None:
    overlay.mousePressEvent(_mouse_event(QEvent.Type.MouseButtonPress, QPointF(start), QPointF(start)))
    overlay.mouseMoveEvent(_mouse_event(QEvent.Type.MouseMove, QPointF(end), QPointF(end), Qt.MouseButton.NoButton))
    overlay.mouseReleaseEvent(_mouse_event(QEvent.Type.MouseButtonRelease, QPointF(end), QPointF(end)))


def test_virtual_screen_rect_is_not_empty(qapp: QApplication) -> None:
    rect = virtual_screen_rect()

    assert not rect.isEmpty()
    assert rect.width() > 0
    assert rect.height() > 0


def test_overlay_start_covers_all_screens(qapp: QApplication) -> None:
    overlay = SelectionOverlay()

    overlay.start()

    assert overlay.isVisible()
    assert overlay.geometry() == virtual_screen_rect()
    assert overlay.selection_rect.isEmpty()
    assert overlay.physical_selection_rect() is None
    overlay.cancel()


def test_overlay_emits_selected_rect_on_release(qapp: QApplication) -> None:
    overlay = SelectionOverlay()
    received: list[QRect] = []
    overlay.selected.connect(received.append)
    overlay.start()

    _select(overlay, QPoint(20, 30), QPoint(120, 90))

    assert len(received) == 1
    selection = received[0]
    assert selection.width() == 101
    assert selection.height() == 61
    assert not overlay.isVisible()


def test_overlay_normalizes_reverse_drag(qapp: QApplication) -> None:
    overlay = SelectionOverlay()
    received: list[QRect] = []
    overlay.selected.connect(received.append)
    overlay.start()

    _select(overlay, QPoint(120, 90), QPoint(20, 30))

    assert len(received) == 1
    assert received[0].width() == 101
    assert received[0].height() == 61


def test_overlay_physical_rect_matches_logical_with_unit_dpr(qapp: QApplication) -> None:
    overlay = SelectionOverlay()
    received: list[QRect] = []
    overlay.selected.connect(received.append)
    overlay.start()

    _select(overlay, QPoint(15, 25), QPoint(115, 85))

    physical = overlay.physical_selection_rect()
    assert physical is not None
    assert physical[2] == 101
    assert physical[3] == 61


def test_overlay_escape_cancels_selection(qapp: QApplication) -> None:
    overlay = SelectionOverlay()
    cancelled: list[bool] = []
    selected: list[QRect] = []
    overlay.cancelled.connect(lambda: cancelled.append(True))
    overlay.selected.connect(selected.append)
    overlay.start()
    overlay.mousePressEvent(_mouse_event(QEvent.Type.MouseButtonPress, QPointF(10, 10), QPointF(10, 10)))
    overlay.mouseMoveEvent(_mouse_event(QEvent.Type.MouseMove, QPointF(80, 80), QPointF(80, 80), Qt.MouseButton.NoButton))

    overlay.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))

    assert cancelled == [True]
    assert selected == []
    assert not overlay.isVisible()
    assert overlay.selection_rect.isEmpty()


def test_overlay_ignores_tiny_selection(qapp: QApplication) -> None:
    overlay = SelectionOverlay()
    cancelled: list[bool] = []
    selected: list[QRect] = []
    overlay.cancelled.connect(lambda: cancelled.append(True))
    overlay.selected.connect(selected.append)
    overlay.start()

    _select(overlay, QPoint(10, 10), QPoint(10 + MIN_SELECTION_SIZE - 2, 10 + MIN_SELECTION_SIZE - 2))

    assert cancelled == [True]
    assert selected == []
    assert not overlay.isVisible()


def test_overlay_ignores_non_left_button(qapp: QApplication) -> None:
    overlay = SelectionOverlay()
    overlay.start()
    event = _mouse_event(QEvent.Type.MouseButtonPress, QPointF(10, 10), QPointF(10, 10), Qt.MouseButton.RightButton)

    overlay.mousePressEvent(event)

    assert overlay.selection_rect.isEmpty()
    overlay.cancel()


from babylonian_eye.cache import CachedBlock  # noqa: E402
from babylonian_eye.lens import STATUS_READY, STATUS_TRANSLATING, PipelineResult  # noqa: E402
from babylonian_eye.region import RegionTranslationController  # noqa: E402


class _FakePipeline:
    def __init__(self) -> None:
        self.calls: list[tuple[int, int, int, int]] = []
        self.gate: threading.Event | None = None

    def process(self, left: int, top: int, width: int, height: int, on_status: object = None) -> PipelineResult:
        self.calls.append((left, top, width, height))
        if callable(on_status):
            on_status(STATUS_TRANSLATING)
        if self.gate is not None:
            self.gate.wait(2.0)
        blocks = (CachedBlock(rect=(0, 0, min(10, width), min(10, height)), original="Hello", translation="Привет"),)
        return PipelineResult(status=STATUS_READY, blocks=blocks)


def _wait_for(qapp: QApplication, predicate: object, timeout: float = 2.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qapp.processEvents()
        if callable(predicate) and predicate():
            return
        time.sleep(0.01)
    qapp.processEvents()


def test_controller_starts_pipeline_for_selected_area(qapp: QApplication) -> None:
    pipeline = _FakePipeline()
    overlay = SelectionOverlay()
    controller = RegionTranslationController(pipeline, overlay)
    results: list[PipelineResult] = []
    statuses: list[str] = []
    controller.result_ready.connect(results.append)
    controller.status_changed.connect(statuses.append)
    controller.start_selection()
    assert overlay.isVisible()

    _select(overlay, QPoint(20, 30), QPoint(119, 89))
    _wait_for(qapp, lambda: len(results) == 1)

    assert pipeline.calls == [(20, 30, 100, 60)]
    assert results[0].status == STATUS_READY
    assert results[0].blocks[0].original == "Hello"
    assert statuses[0] == "Распознавание…"
    assert STATUS_TRANSLATING in statuses
    assert not controller.busy


def test_controller_queues_selection_while_busy(qapp: QApplication) -> None:
    pipeline = _FakePipeline()
    pipeline.gate = threading.Event()
    overlay = SelectionOverlay()
    controller = RegionTranslationController(pipeline, overlay)
    results: list[PipelineResult] = []
    controller.result_ready.connect(results.append)

    controller.translate_rect(1, 2, 30, 40)
    controller.translate_rect(5, 6, 50, 60)
    assert controller.busy
    assert pipeline.calls == [(1, 2, 30, 40)]

    pipeline.gate.set()
    _wait_for(qapp, lambda: len(results) == 2)

    assert pipeline.calls == [(1, 2, 30, 40), (5, 6, 50, 60)]
    assert not controller.busy


def test_controller_cancel_drops_pending_selection(qapp: QApplication) -> None:
    pipeline = _FakePipeline()
    pipeline.gate = threading.Event()
    overlay = SelectionOverlay()
    controller = RegionTranslationController(pipeline, overlay)
    statuses: list[str] = []
    results: list[PipelineResult] = []
    controller.status_changed.connect(statuses.append)
    controller.result_ready.connect(results.append)
    controller.translate_rect(1, 2, 30, 40)
    controller.translate_rect(5, 6, 50, 60)

    overlay.cancel()
    pipeline.gate.set()
    _wait_for(qapp, lambda: len(results) == 1)
    qapp.processEvents()

    assert pipeline.calls == [(1, 2, 30, 40)]
    assert STATUS_READY in statuses
    assert not controller.busy


def test_controller_handles_pipeline_exception(qapp: QApplication) -> None:
    class _BrokenPipeline:
        def process(self, left: int, top: int, width: int, height: int, on_status: object = None) -> PipelineResult:
            del left, top, width, height, on_status
            raise RuntimeError("сбой")

    overlay = SelectionOverlay()
    controller = RegionTranslationController(_BrokenPipeline(), overlay)
    results: list[PipelineResult] = []
    controller.result_ready.connect(results.append)

    controller.translate_rect(0, 0, 10, 10)
    _wait_for(qapp, lambda: len(results) == 1)

    assert results[0].status == "Ошибка перевода"
    assert results[0].error_kind == "other"
