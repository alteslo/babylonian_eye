from collections.abc import Iterable

import numpy as np
import pytest
from mss.screenshot import ScreenShot

from babylonian_eye.core.capture import CaptureResult, capture, capture_region, hash_image


def _bgra_bytes(pixels: Iterable[tuple[int, int, int]], width: int, height: int) -> bytearray:
    data = bytearray()
    for blue, green, red in pixels:
        data.extend((blue, green, red, 255))
    assert len(data) == width * height * 4
    return data


class _FakeMss:
    def __init__(self, shot: ScreenShot) -> None:
        self._shot = shot
        self.monitor: dict[str, int] | None = None

    def __enter__(self) -> _FakeMss:
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def grab(self, monitor: dict[str, int]) -> ScreenShot:
        self.monitor = monitor
        return self._shot


def test_capture_region_returns_bgr_array() -> None:
    pixels = [(10, 20, 30), (40, 50, 60)]
    shot = ScreenShot.from_size(_bgra_bytes(pixels, 2, 1), 2, 1)
    fake = _FakeMss(shot)

    image = capture_region(100, 200, 2, 1, sct_factory=lambda: fake)

    assert image.shape == (1, 2, 3)
    assert image.dtype == np.uint8
    assert image.tolist() == [[[10, 20, 30], [40, 50, 60]]]
    assert fake.monitor == {"left": 100, "top": 200, "width": 2, "height": 1}


@pytest.mark.parametrize(("width", "height"), [(0, 10), (10, 0), (-1, 10), (10, -1)])
def test_capture_region_rejects_non_positive_size(width: int, height: int) -> None:
    with pytest.raises(ValueError):
        capture_region(0, 0, width, height)


def test_hash_image_is_deterministic() -> None:
    image = np.arange(2 * 3 * 3, dtype=np.uint8).reshape(2, 3, 3)
    first = hash_image(image)
    second = hash_image(image.copy())
    assert first == second
    assert len(first) == 64
    assert int(first, 16) >= 0


def test_hash_image_depends_on_pixels() -> None:
    image = np.zeros((2, 2, 3), dtype=np.uint8)
    changed = image.copy()
    changed[0, 0, 0] = 1
    assert hash_image(image) != hash_image(changed)


def test_hash_image_ignores_memory_layout() -> None:
    image = np.arange(2 * 4 * 3, dtype=np.uint8).reshape(2, 4, 3)
    contiguous = np.ascontiguousarray(image)
    view = image[::-1, ::-1]
    assert hash_image(view) == hash_image(np.ascontiguousarray(view))
    assert hash_image(image) == hash_image(contiguous)


def test_hash_image_rejects_wrong_shape() -> None:
    with pytest.raises(ValueError):
        hash_image(np.zeros((4, 4), dtype=np.uint8))


def test_capture_returns_image_and_hash() -> None:
    pixels = [(1, 2, 3), (4, 5, 6), (7, 8, 9), (10, 11, 12)]
    shot = ScreenShot.from_size(_bgra_bytes(pixels, 2, 2), 2, 2)
    fake = _FakeMss(shot)

    result = capture(0, 0, 2, 2, sct_factory=lambda: fake)

    assert isinstance(result, CaptureResult)
    assert result.image.shape == (2, 2, 3)
    assert result.sha256 == hash_image(result.image)
