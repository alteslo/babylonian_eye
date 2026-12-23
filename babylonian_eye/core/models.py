"""Общие модели данных: прямоугольник блока, текстовый блок OCR и блок перевода из кэша."""

from dataclasses import dataclass
from typing import NamedTuple


class Rect(NamedTuple):
    """Прямоугольник в пикселях; правая и нижняя границы не включаются.

    Attributes:
        left: Левая граница.
        top: Верхняя граница.
        right: Правая граница (не включается).
        bottom: Нижняя граница (не включается).
    """

    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        """Ширина прямоугольника в пикселях."""
        return self.right - self.left

    @property
    def height(self) -> int:
        """Высота прямоугольника в пикселях."""
        return self.bottom - self.top


@dataclass(frozen=True)
class TextBlock:
    """Текстовый блок.

    Attributes:
        rect: Прямоугольник блока в пикселях; правая и нижняя границы не
            включаются.
        text: Распознанный текст.
    """

    rect: Rect
    text: str


@dataclass(frozen=True)
class CachedBlock:
    """Блок перевода, сохранённый в кэше.

    Attributes:
        rect: Прямоугольник блока в пикселях; правая и нижняя границы не
            включаются.
        original: Исходный текст блока.
        translation: Переведённый текст блока.
    """

    rect: Rect
    original: str
    translation: str


__all__ = [
    "CachedBlock",
    "Rect",
    "TextBlock",
]
