"""Конвейер перевода: захват → хеш → кэш → OCR → перевод → отрисовка."""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from babylonian_eye.core.cache import TranslationCache
from babylonian_eye.core.capture import CaptureResult, capture
from babylonian_eye.core.config import Config
from babylonian_eye.core.models import CachedBlock, TextBlock
from babylonian_eye.core.ocr import OcrEngine
from babylonian_eye.core.render import make_overlay, render_blocks
from babylonian_eye.core.translate import OtherTranslationError, TranslationError, TranslationProvider
from babylonian_eye.core.translate.google import GoogleTranslateProvider
from babylonian_eye.core.translate.openai_compat import OpenAICompatProvider
from babylonian_eye.pipeline.statuses import STATUS_ERROR, STATUS_NO_TEXT, STATUS_READY, STATUS_RECOGNIZING, STATUS_TRANSLATING, status_for_error_kind


logger = logging.getLogger(__name__)


def create_provider(config: Config) -> TranslationProvider:
    """Создать провайдера перевода по настройкам конфигурации.

    Args:
        config: Конфигурация приложения.

    Returns:
        Экземпляр провайдера перевода.

    Raises:
        OtherTranslationError: Провайдер не задан или его параметры неполны.
    """
    if config.provider == "google":
        return GoogleTranslateProvider()
    if config.provider == "openai_compat":
        try:
            return OpenAICompatProvider(base_url=config.llm_base_url, api_key=config.llm_api_key, model=config.llm_model)
        except ValueError as exc:
            raise OtherTranslationError(str(exc)) from exc
    raise OtherTranslationError(f"Неизвестный провайдер перевода: {config.provider}")


@dataclass(frozen=True)
class PipelineResult:
    """Результат прохода конвейера перевода.

    Attributes:
        status: Итоговый статус Q19.
        overlay: RGBA-наложение перевода или `None`, если перевода нет.
        blocks: Блоки перевода.
        original_blocks: Распознанные блоки оригинала, в том числе при ошибке перевода.
        error_kind: Тип ошибки перевода или `None`.
    """

    status: str
    overlay: np.ndarray | None = None
    blocks: tuple[CachedBlock, ...] = ()
    original_blocks: tuple[TextBlock, ...] = ()
    error_kind: str | None = None


class TranslationPipeline:
    """Конвейер: захват → хеш → кэш → OCR → перевод → отрисовка."""

    def __init__(
        self,
        cache: TranslationCache,
        ocr_engine: OcrEngine | None = None,
        provider_factory: Callable[[], TranslationProvider] | None = None,
        capture_func: Callable[[int, int, int, int], CaptureResult] = capture,
        ocr_factory: Callable[[], OcrEngine] = OcrEngine,
        font_path: Path | None = None,
    ) -> None:
        """Инициализировать конвейер.

        Args:
            cache: Кэш переводов.
            ocr_engine: Готовый движок OCR; используется в тестах.
            provider_factory: Фабрика провайдера перевода; по умолчанию Google.
            capture_func: Функция захвата области; используется в тестах.
            ocr_factory: Фабрика движка OCR при ленивой инициализации.
            font_path: Путь к шрифту для отрисовки перевода.
        """
        self._cache = cache
        self._ocr = ocr_engine
        self._ocr_factory = ocr_factory
        self._ocr_lock = threading.Lock()
        self._provider_factory = provider_factory if provider_factory is not None else GoogleTranslateProvider
        self._capture = capture_func
        self._font_path = font_path

    def _recognize(self, image: np.ndarray) -> list[TextBlock]:
        with self._ocr_lock:
            if self._ocr is None:
                self._ocr = self._ocr_factory()
            return self._ocr.recognize(image)

    def _render_overlay(self, image: np.ndarray, blocks: list[CachedBlock] | tuple[CachedBlock, ...]) -> np.ndarray | None:
        if not blocks:
            return None
        rendered = render_blocks(image, blocks, font_path=self._font_path)
        return make_overlay(rendered, list(blocks))

    def process(
        self,
        left: int,
        top: int,
        width: int,
        height: int,
        on_status: Callable[[str], None] | None = None,
    ) -> PipelineResult:
        """Выполнить проход конвейера для области экрана.

        Args:
            left: Левая граница области в физических пикселях.
            top: Верхняя граница области в физических пикселях.
            width: Ширина области в физических пикселях.
            height: Высота области в физических пикселях.
            on_status: Обработчик промежуточных статусов.

        Returns:
            `PipelineResult` с итоговым статусом, наложением и блоками.
        """

        def emit(status: str) -> None:
            if on_status is not None:
                on_status(status)

        recognized: list[TextBlock] = []
        try:
            captured = self._capture(left, top, width, height)
            key = captured.sha256
            cached = self._cache.get(key)
            if cached is not None:
                if not cached:
                    return PipelineResult(status=STATUS_NO_TEXT)
                overlay = self._render_overlay(captured.image, cached)
                return PipelineResult(status=STATUS_READY, overlay=overlay, blocks=tuple(cached))

            emit(STATUS_RECOGNIZING)
            recognized = self._recognize(captured.image)
            if not recognized:
                self._cache.put(key, [])
                return PipelineResult(status=STATUS_NO_TEXT)

            emit(STATUS_TRANSLATING)
            provider = self._provider_factory()
            translations = provider.translate([block.text for block in recognized])
            if len(translations) != len(recognized):
                raise OtherTranslationError(f"Ожидалось {len(recognized)} переводов, получено {len(translations)}")
            cached_blocks = [CachedBlock(rect=block.rect, original=block.text, translation=translation) for block, translation in zip(recognized, translations, strict=True)]
            self._cache.put(key, cached_blocks)
            overlay = self._render_overlay(captured.image, cached_blocks)
            return PipelineResult(status=STATUS_READY, overlay=overlay, blocks=tuple(cached_blocks), original_blocks=tuple(recognized))
        except TranslationError as exc:
            logger.warning("Ошибка перевода: %s", exc)
            return PipelineResult(status=status_for_error_kind(exc.kind), original_blocks=tuple(recognized), error_kind=exc.kind)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Ошибка конвейера перевода: %s", exc)
            return PipelineResult(status=STATUS_ERROR, original_blocks=tuple(recognized), error_kind="other")


__all__ = [
    "PipelineResult",
    "TranslationPipeline",
    "create_provider",
]
