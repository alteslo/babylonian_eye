"""Отрисовка перевода на месте текстовых блоков: фон, контраст, перенос строк, кегль."""

import sys
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from babylonian_eye.core.models import CachedBlock


DEFAULT_MIN_FONT_SIZE = 8
DEFAULT_MAX_FONT_SIZE = 64
DEFAULT_PADDING = 2
DEFAULT_BACKGROUND_MARGIN = 3
LUMINANCE_THRESHOLD = 128_000
ELLIPSIS = "…"


@dataclass(frozen=True)
class TextLayout:
    """Результат раскладки перевода в прямоугольнике.

    Attributes:
        font_size: Выбранный кегль в пикселях.
        lines: Строки текста после переноса и обрезки.
        line_height: Высота строки в пикселях (ascent + descent).
    """

    font_size: int
    lines: tuple[str, ...]
    line_height: int


def default_font_path() -> Path:
    """Вернуть путь к встроенному шрифту Noto Sans.

    В frozen-сборке PyInstaller ресурсы находятся в `sys._MEIPASS`, в режиме
    разработки — в каталоге `assets/` в корне репозитория.

    Returns:
        Путь к `assets/NotoSans-Regular.ttf`.
    """
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent.parent))
    return base / "assets" / "NotoSans-Regular.ttf"


def choose_background_color(
    image: np.ndarray,
    rect: tuple[int, int, int, int],
    margin: int = DEFAULT_BACKGROUND_MARGIN,
) -> tuple[int, int, int]:
    """Выбрать цвет фона блока по пикселям вокруг прямоугольника.

    Берётся кольцо толщиной `margin` вокруг `rect` без пикселей самого
    прямоугольника; цвет — поэлементная медиана кольца в порядке BGR. Если
    кольцо пустое (прямоугольник занимает всё изображение), используется
    медиана всего изображения.

    Args:
        image: Изображение BGR формы `(высота, ширина, 3)`.
        rect: Прямоугольник `(left, top, right, bottom)` в пикселях; правая и
            нижняя границы не включаются.
        margin: Толщина кольца в пикселях.

    Returns:
        Кортеж `(blue, green, red)`.
    """
    height, width = image.shape[:2]
    left, top, right, bottom = rect
    margin = max(0, margin)
    x0 = max(0, left - margin)
    y0 = max(0, top - margin)
    x1 = min(width, right + margin)
    y1 = min(height, bottom + margin)
    region = image[y0:y1, x0:x1]
    mask = np.ones(region.shape[:2], dtype=bool)
    inner_left = max(0, left - x0)
    inner_top = max(0, top - y0)
    inner_right = min(region.shape[1], right - x0)
    inner_bottom = min(region.shape[0], bottom - y0)
    mask[inner_top:inner_bottom, inner_left:inner_right] = False
    ring = region[mask]
    if ring.size == 0:
        ring = image.reshape(-1, 3)
    median = np.median(ring, axis=0)
    return int(round(float(median[0]))), int(round(float(median[1]))), int(round(float(median[2])))


def choose_text_color(background: tuple[int, int, int]) -> tuple[int, int, int]:
    """Выбрать цвет текста (чёрный или белый) по яркости фона.

    Яркость считается по формуле BT.601 в тысячных долях:
    `299 * R + 587 * G + 114 * B`. Для фона с яркостью не ниже 128000
    возвращается чёрный текст, иначе белый.

    Args:
        background: Цвет фона `(blue, green, red)`.

    Returns:
        `(0, 0, 0)` или `(255, 255, 255)`.
    """
    blue, green, red = background
    luminance = 299 * red + 587 * green + 114 * blue
    return (0, 0, 0) if luminance >= LUMINANCE_THRESHOLD else (255, 255, 255)


@lru_cache(maxsize=64)
def _load_font(font_path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(font_path, size)


def _text_width(font: ImageFont.FreeTypeFont, text: str) -> float:
    return float(font.getlength(text))


def _line_height(font: ImageFont.FreeTypeFont) -> int:
    ascent, descent = font.getmetrics()
    return ascent + descent


def _split_word(font: ImageFont.FreeTypeFont, word: str, max_width: float) -> str:
    low, high = 1, len(word)
    best = 1
    while low <= high:
        middle = (low + high) // 2
        if _text_width(font, word[:middle]) <= max_width:
            best = middle
            low = middle + 1
        else:
            high = middle - 1
    return word[:best]


def wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: float) -> list[str]:
    """Перенести текст по словам с учётом ширины `max_width`.

    Слова разделяются пробелами; слова, не помещающиеся в строку, разбиваются
    по символам. Явные переводы строк сохраняются как границы абзацев.

    Args:
        text: Исходный текст.
        font: Шрифт Pillow.
        max_width: Максимальная ширина строки в пикселях.

    Returns:
        Список строк текста.
    """
    lines: list[str] = []
    paragraphs = text.splitlines() or [""]
    for paragraph in paragraphs:
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = ""
        for word in words:
            candidate = f"{current} {word}" if current else word
            if _text_width(font, candidate) <= max_width:
                current = candidate
                continue
            if current:
                lines.append(current)
                current = ""
            while _text_width(font, word) > max_width:
                piece = _split_word(font, word, max_width)
                lines.append(piece)
                word = word[len(piece) :]
            if word:
                current = word
        if current:
            lines.append(current)
    return lines


def _truncate_with_ellipsis(font: ImageFont.FreeTypeFont, text: str, max_width: float) -> str:
    if _text_width(font, text) <= max_width:
        return text
    if _text_width(font, ELLIPSIS) > max_width:
        return ""
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if _text_width(font, text[:middle] + ELLIPSIS) <= max_width:
            low = middle
        else:
            high = middle - 1
    return text[:low] + ELLIPSIS


def _effective_padding(rect: tuple[int, int, int, int], padding: int) -> int:
    width = rect[2] - rect[0]
    height = rect[3] - rect[1]
    return max(0, min(padding, (width - 1) // 2, (height - 1) // 2))


def fit_text(
    text: str,
    rect: tuple[int, int, int, int],
    font_path: Path | None = None,
    min_font_size: int = DEFAULT_MIN_FONT_SIZE,
    max_font_size: int = DEFAULT_MAX_FONT_SIZE,
    padding: int = DEFAULT_PADDING,
) -> TextLayout:
    """Подобрать кегль, перенести текст и обрезать его по границам прямоугольника.

    Перебираются кегли от `max_font_size` вниз до `min_font_size`; выбирается
    наибольший, при котором все строки помещаются по ширине, а их общая высота —
    по высоте прямоугольника с учётом отступа `padding`. Если текст не помещается
    даже при `min_font_size`, берётся `min_font_size`, лишние строки отбрасываются,
    последняя строка обрезается с многоточием.

    Args:
        text: Переведённый текст.
        rect: Прямоугольник `(left, top, right, bottom)` в пикселях.
        font_path: Путь к TTF-шрифту; по умолчанию встроенный Noto Sans.
        min_font_size: Минимальный кегль в пикселях.
        max_font_size: Максимальный кегль в пикселях.
        padding: Внутренний отступ от границ прямоугольника в пикселях.

    Returns:
        `TextLayout` с кеглем, строками и высотой строки.

    Raises:
        ValueError: Ширина или высота прямоугольника не положительны.
    """
    left, top, right, bottom = rect
    width = right - left
    height = bottom - top
    if width <= 0 or height <= 0:
        raise ValueError("Ширина и высота блока должны быть положительными")
    resolved_font = str(font_path if font_path is not None else default_font_path())
    inner_padding = _effective_padding(rect, padding)
    inner_width = max(1, width - 2 * inner_padding)
    inner_height = max(1, height - 2 * inner_padding)
    if not text.strip():
        return TextLayout(font_size=min_font_size, lines=(), line_height=0)

    upper = min(max_font_size, max(min_font_size, inner_height))
    for size in range(upper, min_font_size - 1, -1):
        font = _load_font(resolved_font, size)
        lines = wrap_text(text, font, inner_width)
        line_height = _line_height(font)
        if len(lines) * line_height <= inner_height and all(_text_width(font, line) <= inner_width for line in lines):
            return TextLayout(font_size=size, lines=tuple(lines), line_height=line_height)

    font = _load_font(resolved_font, min_font_size)
    lines = wrap_text(text, font, inner_width)
    line_height = _line_height(font)
    max_lines = max(1, inner_height // line_height)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = _truncate_with_ellipsis(font, lines[-1] + ELLIPSIS, inner_width)
    return TextLayout(font_size=min_font_size, lines=tuple(lines), line_height=line_height)


def _clip_rect(rect: tuple[int, int, int, int], width: int, height: int) -> tuple[int, int, int, int] | None:
    left = max(0, min(width, rect[0]))
    top = max(0, min(height, rect[1]))
    right = max(0, min(width, rect[2]))
    bottom = max(0, min(height, rect[3]))
    if right <= left or bottom <= top:
        return None
    return left, top, right, bottom


def _bgr_to_rgb(color: tuple[int, int, int]) -> tuple[int, int, int]:
    return color[2], color[1], color[0]


def render_blocks(
    image: np.ndarray,
    blocks: Sequence[CachedBlock],
    font_path: Path | None = None,
) -> np.ndarray:
    """Залить блоки цветом фона и нарисовать перевод.

    Изображение не изменяется: возвращается копия. Цвет фона каждого блока
    определяется по исходному изображению.

    Args:
        image: Изображение BGR формы `(высота, ширина, 3)`.
        blocks: Блоки с прямоугольниками и переводами.
        font_path: Путь к TTF-шрифту; по умолчанию встроенный Noto Sans.

    Returns:
        Новое изображение BGR формы `(высота, ширина, 3)`.

    Raises:
        ValueError: Массив не имеет форму `(высота, ширина, 3)`.
    """
    if image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("Ожидается изображение формы (высота, ширина, 3)")
    height, width = image.shape[:2]
    resolved_font = str(font_path if font_path is not None else default_font_path())
    rgb = Image.fromarray(np.ascontiguousarray(image[:, :, ::-1]))
    draw = ImageDraw.Draw(rgb)
    for block in blocks:
        clipped = _clip_rect(block.rect, width, height)
        if clipped is None:
            continue
        background = choose_background_color(image, clipped)
        foreground = choose_text_color(background)
        draw.rectangle((clipped[0], clipped[1], clipped[2] - 1, clipped[3] - 1), fill=_bgr_to_rgb(background))
        layout = fit_text(block.translation, clipped, font_path=Path(resolved_font))
        if not layout.lines:
            continue
        padding = _effective_padding(clipped, DEFAULT_PADDING)
        inner_height = max(1, clipped[3] - clipped[1] - 2 * padding)
        total_height = len(layout.lines) * layout.line_height
        offset_y = max(0, (inner_height - total_height) // 2)
        font = _load_font(resolved_font, layout.font_size)
        x = clipped[0] + padding
        y = clipped[1] + padding + offset_y
        for index, line in enumerate(layout.lines):
            draw.text((x, y + index * layout.line_height), line, font=font, fill=_bgr_to_rgb(foreground), anchor="la")
    return np.ascontiguousarray(np.asarray(rgb)[:, :, ::-1])


def make_overlay(rendered_bgr: np.ndarray, blocks: list[CachedBlock] | tuple[CachedBlock, ...]) -> np.ndarray:
    """Собрать RGBA-наложение только из прямоугольников переведённых блоков.

    Остальные пиксели остаются прозрачными, поэтому сквозь них видно окно под
    линзой.

    Args:
        rendered_bgr: Изображение BGR после `render_blocks`.
        blocks: Блоки перевода с прямоугольниками в пикселях изображения.

    Returns:
        Массив `numpy.ndarray` формы `(высота, ширина, 4)` типа `uint8` в порядке
        каналов RGBA.

    Raises:
        ValueError: Изображение не имеет форму `(высота, ширина, 3)`.
    """
    if rendered_bgr.ndim != 3 or rendered_bgr.shape[2] != 3:
        raise ValueError("Ожидается изображение формы (высота, ширина, 3)")
    height, width = rendered_bgr.shape[:2]
    overlay = np.zeros((height, width, 4), dtype=np.uint8)
    for block in blocks:
        left = max(0, min(width, block.rect[0]))
        top = max(0, min(height, block.rect[1]))
        right = max(0, min(width, block.rect[2]))
        bottom = max(0, min(height, block.rect[3]))
        if right <= left or bottom <= top:
            continue
        overlay[top:bottom, left:right, :3] = rendered_bgr[top:bottom, left:right, ::-1]
        overlay[top:bottom, left:right, 3] = 255
    return np.ascontiguousarray(overlay)


__all__ = [
    "DEFAULT_BACKGROUND_MARGIN",
    "DEFAULT_MAX_FONT_SIZE",
    "DEFAULT_MIN_FONT_SIZE",
    "DEFAULT_PADDING",
    "ELLIPSIS",
    "LUMINANCE_THRESHOLD",
    "TextLayout",
    "choose_background_color",
    "choose_text_color",
    "default_font_path",
    "fit_text",
    "make_overlay",
    "render_blocks",
    "wrap_text",
]
