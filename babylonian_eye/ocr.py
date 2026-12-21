"""Распознавание текста через RapidOCR: блоки с прямоугольниками и сортировкой."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from rapidocr import RapidOCR


logger = logging.getLogger(__name__)

DEFAULT_MIN_CONFIDENCE = 0.5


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


def polygon_to_rect(polygon: np.ndarray, width: int, height: int) -> tuple[int, int, int, int]:
    """Преобразовать полигон из четырёх точек в ограничивающий прямоугольник.

    Args:
        polygon: Массив точек формы `(4, 2)` или `(N, 2)`.
        width: Ширина изображения в пикселях.
        height: Высота изображения в пикселях.

    Returns:
        Прямоугольник `(left, top, right, bottom)`, обрезанный по границам
        изображения.
    """
    points = np.asarray(polygon, dtype=np.float64).reshape(-1, 2)
    left = max(0, int(np.floor(points[:, 0].min())))
    top = max(0, int(np.floor(points[:, 1].min())))
    right = min(width, int(np.ceil(points[:, 0].max())))
    bottom = min(height, int(np.ceil(points[:, 1].max())))
    return left, top, right, bottom


def _sort_blocks(blocks: list[TextBlock]) -> list[TextBlock]:
    ordered = sorted(blocks, key=lambda block: (block.rect[1], block.rect[0]))
    rows: list[list[TextBlock]] = []
    for block in ordered:
        if rows:
            row = rows[-1]
            row_top = min(item.rect[1] for item in row)
            row_bottom = max(item.rect[3] for item in row)
            overlap = min(row_bottom, block.rect[3]) - max(row_top, block.rect[1])
            min_height = min(row_bottom - row_top, block.rect[3] - block.rect[1])
            if min_height > 0 and overlap >= 0.5 * min_height:
                row.append(block)
                continue
        rows.append([block])
    return [block for row in rows for block in sorted(row, key=lambda item: item.rect[0])]


def blocks_from_output(
    boxes: np.ndarray | None,
    texts: Sequence[str] | None,
    scores: Sequence[float] | None,
    width: int,
    height: int,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
) -> list[TextBlock]:
    """Собрать отфильтрованные и упорядоченные блоки из вывода RapidOCR.

    Блоки с уверенностью ниже `min_confidence` и с пустым текстом отбрасываются.
    Блоки сортируются сверху вниз по строкам, внутри строки — слева направо.

    Args:
        boxes: Полигоны блоков формы `(N, 4, 2)`.
        texts: Распознанные тексты.
        scores: Уверенность распознавания.
        width: Ширина изображения в пикселях.
        height: Высота изображения в пикселях.
        min_confidence: Минимальная уверенность блока.

    Returns:
        Отсортированный список `TextBlock`.
    """
    if boxes is None or texts is None or scores is None:
        return []
    blocks: list[TextBlock] = []
    for polygon, text, score in zip(boxes, texts, scores, strict=False):
        if float(score) < min_confidence:
            continue
        cleaned = str(text).strip()
        if not cleaned:
            continue
        blocks.append(TextBlock(rect=polygon_to_rect(polygon, width, height), text=cleaned))
    return _sort_blocks(blocks)


class OcrEngine:
    """Обёртка RapidOCR: фильтр по уверенности, прямоугольники, сортировка."""

    def __init__(self, min_confidence: float = DEFAULT_MIN_CONFIDENCE, engine: RapidOCR | None = None) -> None:
        """Инициализировать движок.

        Args:
            min_confidence: Минимальная уверенность блока.
            engine: Готовый экземпляр `RapidOCR`; используется в тестах.
        """
        self._min_confidence = min_confidence
        self._engine = engine if engine is not None else RapidOCR(params={"Global.log_level": "warning"})

    def recognize(self, image: np.ndarray) -> list[TextBlock]:
        """Распознать текст на изображении BGR.

        Args:
            image: Массив формы `(высота, ширина, 3)` в порядке каналов BGR.

        Returns:
            Отсортированный список `TextBlock`.

        Raises:
            ValueError: Массив не имеет форму `(высота, ширина, 3)`.
        """
        if image.ndim != 3 or image.shape[2] != 3:
            raise ValueError("Ожидается изображение формы (высота, ширина, 3)")
        height, width = image.shape[:2]
        result = self._engine(image)
        return blocks_from_output(result.boxes, result.txts, result.scores, width, height, self._min_confidence)
