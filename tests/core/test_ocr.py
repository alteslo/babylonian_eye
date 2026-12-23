import time
from dataclasses import dataclass

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from babylonian_eye.core.models import Rect, TextBlock
from babylonian_eye.core.ocr import (
    DEFAULT_MIN_CONFIDENCE,
    OcrEngine,
    blocks_from_output,
    polygon_to_rect,
)


def _rect_polygon(left: int, top: int, right: int, bottom: int) -> list[list[float]]:
    return [[left, top], [right, top], [right, bottom], [left, bottom]]


@dataclass
class _FakeResult:
    boxes: np.ndarray | None
    txts: tuple[str, ...] | None
    scores: tuple[float, ...] | None


class _FakeEngine:
    def __init__(self, result: _FakeResult) -> None:
        self._result = result
        self.calls: list[np.ndarray] = []

    def __call__(self, image: np.ndarray) -> _FakeResult:
        self.calls.append(image)
        return self._result


@pytest.fixture(scope="module")
def ocr_engine() -> OcrEngine:
    return OcrEngine()


def _render_card(lines: list[str], width: int = 600, height: int = 300) -> np.ndarray:
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=32)
    top = 20
    for line in lines:
        draw.text((20, top), line, fill="black", font=font)
        top += 80
    rgb = np.asarray(image)
    return np.ascontiguousarray(rgb[:, :, ::-1])


def test_polygon_to_rect_rounds_outward_and_clamps() -> None:
    polygon = np.array([[-5.2, 3.4], [20.1, 3.4], [20.1, 30.8], [-5.2, 30.8]])
    assert polygon_to_rect(polygon, 15, 25) == Rect(0, 3, 15, 25)


def test_blocks_from_output_filters_by_confidence_and_empty_text() -> None:
    boxes = np.array(
        [
            _rect_polygon(0, 0, 10, 10),
            _rect_polygon(0, 20, 10, 30),
            _rect_polygon(0, 40, 10, 50),
        ]
    )
    texts = ("one", "low", "   ")
    scores = (0.9, 0.4, 0.8)

    blocks = blocks_from_output(boxes, texts, scores, 100, 100)

    assert blocks == [TextBlock(rect=Rect(0, 0, 10, 10), text="one")]


def test_blocks_from_output_sorts_top_to_bottom_then_left_to_right() -> None:
    boxes = np.array(
        [
            _rect_polygon(300, 12, 400, 42),
            _rect_polygon(10, 100, 100, 130),
            _rect_polygon(10, 10, 100, 40),
        ]
    )
    texts = ("right", "bottom", "left")
    scores = (0.9, 0.9, 0.9)

    blocks = blocks_from_output(boxes, texts, scores, 500, 200)

    assert [block.text for block in blocks] == ["left", "right", "bottom"]


def test_blocks_from_output_handles_empty_output() -> None:
    assert blocks_from_output(None, None, None, 100, 100) == []


def test_ocr_engine_rejects_wrong_shape() -> None:
    engine = OcrEngine(engine=_FakeEngine(_FakeResult(None, None, None)))
    with pytest.raises(ValueError):
        engine.recognize(np.zeros((10, 10), dtype=np.uint8))


def test_ocr_engine_uses_injected_engine() -> None:
    result = _FakeResult(
        boxes=np.array([_rect_polygon(5, 6, 25, 16)]),
        txts=("hello",),
        scores=(0.95,),
    )
    fake = _FakeEngine(result)
    engine = OcrEngine(min_confidence=DEFAULT_MIN_CONFIDENCE, engine=fake)
    image = np.zeros((20, 30, 3), dtype=np.uint8)

    blocks = engine.recognize(image)

    assert blocks == [TextBlock(rect=Rect(5, 6, 25, 16), text="hello")]
    assert len(fake.calls) == 1


def test_ocr_recognizes_synthetic_card_and_meets_time_budget(ocr_engine: OcrEngine) -> None:
    image = _render_card(["Hello world", "Play a card from your hand"])
    ocr_engine.recognize(image)
    timings: list[float] = []
    blocks = []
    for _ in range(3):
        started = time.perf_counter()
        blocks = ocr_engine.recognize(image)
        timings.append(time.perf_counter() - started)
    elapsed = sorted(timings)[1]

    texts = [block.text.lower() for block in blocks]
    assert len(blocks) == 2
    assert "hello" in texts[0]
    assert "card" in texts[1]
    assert blocks[0].rect.top < blocks[1].rect.top
    for block in blocks:
        assert 0 <= block.rect.left < block.rect.right <= image.shape[1]
        assert 0 <= block.rect.top < block.rect.bottom <= image.shape[0]
    details = ", ".join(f"{timing:.3f}" for timing in timings)
    assert elapsed < 1.5, f"Медиана распознавания {elapsed:.3f} с, замеры: {details} с"
