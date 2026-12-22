"""Общие модели данных: текстовый блок OCR и блок перевода из кэша."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TextBlock:
    """Текстовый блок.

    Attributes:
        rect: Прямоугольник `(left, top, right, bottom)` в пикселях; правая и
            нижняя границы не включаются.
        text: Распознанный текст.
    """

    rect: tuple[int, int, int, int]
    text: str


@dataclass(frozen=True)
class CachedBlock:
    """Блок перевода, сохранённый в кэше.

    Attributes:
        rect: Прямоугольник `(left, top, right, bottom)` в пикселях; правая и
            нижняя границы не включаются.
        original: Исходный текст блока.
        translation: Переведённый текст блока.
    """

    rect: tuple[int, int, int, int]
    original: str
    translation: str


__all__ = [
    "CachedBlock",
    "TextBlock",
]
