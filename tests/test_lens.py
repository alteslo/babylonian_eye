import os

import numpy as np
import pytest


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from babylonian_eye.cache import CachedBlock  # noqa: E402
from babylonian_eye.config import Config  # noqa: E402
from babylonian_eye.lens import (  # noqa: E402
    BORDER_WIDTH,
    MIN_HEIGHT,
    MIN_WIDTH,
    STATUS_READY,
    STATUS_RECOGNIZING,
    TITLE_HEIGHT,
    LensWindow,
    make_overlay,
)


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
