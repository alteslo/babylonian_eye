import os

import numpy as np
import pytest


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from babylonian_eye.cache import CachedBlock  # noqa: E402
from babylonian_eye.config import Config  # noqa: E402
from babylonian_eye.lens import (  # noqa: E402
    BORDER_WIDTH,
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
