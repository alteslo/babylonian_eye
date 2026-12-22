"""Захват области экрана в физических пикселях через `mss`."""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import mss
import numpy as np


@dataclass(frozen=True)
class CaptureResult:
    """Результат захвата: изображение BGR и SHA-256 хеш пикселей."""

    image: np.ndarray
    sha256: str


def _bgra_to_bgr(shot: Any) -> np.ndarray:
    raw = np.frombuffer(shot.bgra, dtype=np.uint8)
    bgra = raw.reshape(shot.height, shot.width, 4)
    return np.ascontiguousarray(bgra[:, :, :3])


def capture_region(
    left: int,
    top: int,
    width: int,
    height: int,
    sct_factory: Callable[[], Any] = mss.MSS,
) -> np.ndarray:
    """Захватить прямоугольник экрана и вернуть массив BGR.

    Args:
        left: Левая граница области в физических пикселях.
        top: Верхняя граница области в физических пикселях.
        width: Ширина области в физических пикселях.
        height: Высота области в физических пикселях.
        sct_factory: Фабрика экземпляра `mss`; используется в тестах.

    Returns:
        Массив `numpy.ndarray` формы `(height, width, 3)` типа `uint8` в порядке
        каналов BGR.

    Raises:
        ValueError: Ширина или высота не положительны.
    """
    if width <= 0 or height <= 0:
        raise ValueError("Ширина и высота области должны быть положительными")
    monitor = {"left": left, "top": top, "width": width, "height": height}
    with sct_factory() as sct:
        shot = sct.grab(monitor)
    return _bgra_to_bgr(shot)


def hash_image(image: np.ndarray) -> str:
    """Вернуть SHA-256 хеш пикселей изображения.

    В хеш входят размеры изображения и байты пикселей в порядке строк, поэтому
    одинаковые пиксели дают одинаковый хеш.

    Args:
        image: Массив формы `(высота, ширина, 3)`.

    Returns:
        Шестнадцатеричная строка SHA-256.

    Raises:
        ValueError: Массив не имеет форму `(высота, ширина, 3)`.
    """
    if image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("Ожидается изображение формы (высота, ширина, 3)")
    data = np.ascontiguousarray(image, dtype=np.uint8).tobytes()
    hasher = hashlib.sha256()
    hasher.update(f"{image.shape[0]}x{image.shape[1]}x{image.shape[2]}:".encode("ascii"))
    hasher.update(data)
    return hasher.hexdigest()


def capture(
    left: int,
    top: int,
    width: int,
    height: int,
    sct_factory: Callable[[], Any] = mss.MSS,
) -> CaptureResult:
    """Захватить прямоугольник экрана и вычислить SHA-256 хеш пикселей.

    Args:
        left: Левая граница области в физических пикселях.
        top: Верхняя граница области в физических пикселях.
        width: Ширина области в физических пикселях.
        height: Высота области в физических пикселях.
        sct_factory: Фабрика экземпляра `mss`; используется в тестах.

    Returns:
        `CaptureResult` с массивом BGR и хешем пикселей.
    """
    image = capture_region(left, top, width, height, sct_factory=sct_factory)
    return CaptureResult(image=image, sha256=hash_image(image))
