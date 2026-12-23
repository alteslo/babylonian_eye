import numpy as np
import pytest
from PIL import ImageFont

from babylonian_eye.core.models import CachedBlock, Rect
from babylonian_eye.core.render import (
    DEFAULT_MIN_FONT_SIZE,
    TextLayout,
    choose_background_color,
    choose_text_color,
    default_font_path,
    fit_text,
    make_overlay,
    render_blocks,
    wrap_text,
)


def _font(size: int = 16) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(default_font_path()), size)


def _card(width: int = 400, height: int = 200, color: tuple[int, int, int] = (210, 225, 240)) -> np.ndarray:
    image = np.empty((height, width, 3), dtype=np.uint8)
    image[:] = color
    return image


def _changed_mask(source: np.ndarray, result: np.ndarray) -> np.ndarray:
    return np.any(source != result, axis=2)


def _rect_mask(shape: tuple[int, int], rect: Rect) -> np.ndarray:
    mask = np.zeros(shape, dtype=bool)
    mask[rect.top : rect.bottom, rect.left : rect.right] = True
    return mask


def test_default_font_path_exists() -> None:
    font_path = default_font_path()
    assert font_path.is_file()
    assert font_path.suffix == ".ttf"


def test_choose_background_color_uses_median_around_rect() -> None:
    image = _card(100, 100, color=(200, 220, 240))
    image[30:70, 30:70] = (0, 0, 0)
    image[27, 30] = (0, 0, 0)
    image[70, 50] = (0, 0, 0)

    assert choose_background_color(image, Rect(30, 30, 70, 70)) == (200, 220, 240)


def test_choose_background_color_falls_back_to_whole_image() -> None:
    image = _card(10, 10, color=(50, 60, 70))

    assert choose_background_color(image, Rect(0, 0, 10, 10)) == (50, 60, 70)


@pytest.mark.parametrize(
    ("background", "expected"),
    [
        ((255, 255, 255), (0, 0, 0)),
        ((0, 0, 0), (255, 255, 255)),
        ((0, 255, 255), (0, 0, 0)),
        ((255, 0, 0), (255, 255, 255)),
        ((128, 128, 128), (0, 0, 0)),
        ((127, 127, 127), (255, 255, 255)),
    ],
)
def test_choose_text_color_uses_luminance(background: tuple[int, int, int], expected: tuple[int, int, int]) -> None:
    assert choose_text_color(background) == expected


def test_wrap_text_breaks_by_words() -> None:
    font = _font(16)
    text = "Перевод карточки с длинным текстом"
    max_width = font.getlength("Перевод карточки")

    lines = wrap_text(text, font, max_width)

    assert len(lines) > 1
    assert " ".join(lines) == text
    for line in lines:
        assert font.getlength(line) <= max_width


def test_wrap_text_splits_long_word() -> None:
    font = _font(16)
    word = "A" * 40
    max_width = font.getlength("AAAAA")

    lines = wrap_text(word, font, max_width)

    assert len(lines) > 1
    assert "".join(lines) == word
    for line in lines:
        assert font.getlength(line) <= max_width


def test_wrap_text_preserves_explicit_newlines() -> None:
    font = _font(16)

    lines = wrap_text("Первая строка\nВторая строка", font, 1000)

    assert lines == ["Первая строка", "Вторая строка"]


def test_fit_text_reduces_font_for_smaller_rect() -> None:
    text = "Перевод карточки с достаточно длинным текстом"

    large = fit_text(text, Rect(0, 0, 400, 120))
    small = fit_text(text, Rect(0, 0, 200, 60))

    assert isinstance(large, TextLayout)
    assert small.font_size < large.font_size
    for layout, rect in ((large, Rect(0, 0, 400, 120)), (small, Rect(0, 0, 200, 60))):
        font = _font(layout.font_size)
        inner_width = rect.width - 4
        inner_height = rect.height - 4
        assert len(layout.lines) * layout.line_height <= inner_height
        for line in layout.lines:
            assert font.getlength(line) <= inner_width


def test_fit_text_truncates_with_ellipsis_when_no_space() -> None:
    rect = Rect(10, 10, 100, 40)
    text = "Очень длинный текст перевода, который не помещается в маленький блок"

    layout = fit_text(text, rect)

    assert layout.font_size == DEFAULT_MIN_FONT_SIZE
    assert layout.lines[-1].endswith("…")
    assert len(layout.lines) * layout.line_height <= rect.height - 4
    font = _font(layout.font_size)
    for line in layout.lines:
        assert font.getlength(line) <= rect.width - 4


def test_fit_text_handles_empty_text() -> None:
    layout = fit_text("   ", Rect(0, 0, 100, 50))

    assert layout.lines == ()
    assert layout.line_height == 0


def test_fit_text_rejects_invalid_rect() -> None:
    with pytest.raises(ValueError):
        fit_text("Текст", Rect(10, 10, 10, 50))


def test_render_blocks_fills_background_and_draws_text_inside_block() -> None:
    background = (210, 225, 240)
    image = _card(400, 200, color=background)
    original = image.copy()
    rect = Rect(20, 20, 320, 100)
    block = CachedBlock(rect=rect, original="Play a card", translation="Сыграйте карточку из руки")

    result = render_blocks(image, [block])

    assert result.shape == image.shape
    assert result.dtype == np.uint8
    assert np.array_equal(image, original)
    changed = _changed_mask(image, result)
    assert changed.any()
    assert not (changed & ~_rect_mask(changed.shape, rect)).any()

    region = result[rect.top : rect.bottom, rect.left : rect.right]
    assert np.any(np.all(region == background, axis=2))
    assert np.count_nonzero(np.all(region == (0, 0, 0), axis=2)) > 50


def test_render_blocks_uses_white_text_on_dark_background() -> None:
    image = _card(300, 150, color=(20, 20, 20))
    rect = Rect(10, 10, 280, 80)
    block = CachedBlock(rect=rect, original="Dark card", translation="Тёмная карточка")

    result = render_blocks(image, [block])

    region = result[rect.top : rect.bottom, rect.left : rect.right]
    assert np.any(np.all(region == (255, 255, 255), axis=2))
    assert not np.any(np.all(region == (0, 0, 0), axis=2))


def test_render_blocks_clips_rects_outside_image() -> None:
    image = _card(100, 100, color=(220, 220, 220))
    original = image.copy()
    blocks = [
        CachedBlock(rect=Rect(-20, -10, 50, 40), original="Edge", translation="Край"),
        CachedBlock(rect=Rect(500, 500, 600, 600), original="Outside", translation="Снаружи"),
    ]

    result = render_blocks(image, blocks)

    changed = _changed_mask(image, result)
    assert changed.any()
    assert not (changed & ~_rect_mask(changed.shape, Rect(0, 0, 50, 40))).any()
    assert np.array_equal(image, original)


def test_render_blocks_rejects_wrong_shape() -> None:
    with pytest.raises(ValueError):
        render_blocks(np.zeros((10, 10), dtype=np.uint8), [])


def test_make_overlay_copies_only_block_rectangles() -> None:
    rendered = np.zeros((40, 60, 3), dtype=np.uint8)
    rendered[:] = (10, 20, 30)
    rendered[10:20, 15:35] = (200, 100, 50)
    blocks = [CachedBlock(rect=Rect(15, 10, 35, 20), original="a", translation="б")]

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
        CachedBlock(rect=Rect(-5, -5, 5, 5), original="a", translation="б"),
        CachedBlock(rect=Rect(8, 8, 20, 20), original="b", translation="в"),
        CachedBlock(rect=Rect(20, 20, 30, 30), original="c", translation="г"),
    ]

    overlay = make_overlay(rendered, blocks)

    assert np.all(overlay[0:5, 0:5, 3] == 255)
    assert np.all(overlay[8:10, 8:10, 3] == 255)
    assert int(overlay[:, :, 3].astype(bool).sum()) == 25 + 4


def test_make_overlay_rejects_wrong_shape() -> None:
    with pytest.raises(ValueError, match="формы"):
        make_overlay(np.zeros((10, 10), dtype=np.uint8), [])
