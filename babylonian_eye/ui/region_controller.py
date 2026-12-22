"""Контроллер запуска конвейера перевода для выделенной области."""

import logging
import threading

from PySide6.QtCore import QObject, QRect, Signal

from babylonian_eye.pipeline.pipeline import PipelineResult
from babylonian_eye.pipeline.statuses import STATUS_ERROR, STATUS_READY, STATUS_RECOGNIZING
from babylonian_eye.ui.selection_overlay import SelectionOverlay


logger = logging.getLogger(__name__)


class RegionTranslationController(QObject):
    """Запуск конвейера перевода для области, выделенной оверлеем.

    Контроллер связывает `SelectionOverlay` с конвейером перевода: по сигналу
    `selected` берёт физические координаты выделения и запускает
    `TranslationPipeline.process` в фоновом потоке. Пока конвейер занят, новое
    выделение запоминается и запускается после завершения текущего.
    """

    status_changed = Signal(str)
    result_ready = Signal(object)
    _worker_done = Signal(object)

    def __init__(self, pipeline: object, overlay: SelectionOverlay, parent: QObject | None = None) -> None:
        """Инициализировать контроллер.

        Args:
            pipeline: Конвейер перевода с методом `process`.
            overlay: Оверлей выделения области.
            parent: Родительский объект Qt.
        """
        super().__init__(parent)
        self._pipeline = pipeline
        self._overlay = overlay
        self._busy = False
        self._pending: tuple[int, int, int, int] | None = None
        self._thread: threading.Thread | None = None
        self._overlay.selected.connect(self._handle_selected)
        self._overlay.cancelled.connect(self._handle_cancelled)
        self._worker_done.connect(self._handle_worker_done)

    @property
    def busy(self) -> bool:
        """Признак выполнения конвейера в фоновом потоке."""
        return self._busy

    def start_selection(self) -> None:
        """Показать оверлей выделения, если он ещё не открыт."""
        if self._overlay.isVisible():
            return
        self._overlay.start()

    def _handle_selected(self, rect: QRect) -> None:
        del rect
        physical = self._overlay.physical_selection_rect()
        if physical is None:
            return
        self.translate_rect(*physical)

    def _handle_cancelled(self) -> None:
        self._pending = None
        self.status_changed.emit(STATUS_READY)

    def translate_rect(self, left: int, top: int, width: int, height: int) -> None:
        """Запустить конвейер для прямоугольника в физических пикселях.

        Args:
            left: Левая граница области.
            top: Верхняя граница области.
            width: Ширина области.
            height: Высота области.
        """
        if self._busy:
            self._pending = (left, top, width, height)
            return
        self._busy = True
        self.status_changed.emit(STATUS_RECOGNIZING)
        thread = threading.Thread(
            target=self._run_pipeline,
            args=(left, top, width, height),
            daemon=True,
            name="region-translation",
        )
        self._thread = thread
        thread.start()

    def _run_pipeline(self, left: int, top: int, width: int, height: int) -> None:
        def on_status(status: str) -> None:
            self.status_changed.emit(status)

        try:
            result = self._pipeline.process(left, top, width, height, on_status=on_status)  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            logger.exception("Ошибка конвейера перевода области: %s", exc)
            result = PipelineResult(status=STATUS_ERROR, error_kind="other")
        self._worker_done.emit(result)

    def _handle_worker_done(self, result: PipelineResult) -> None:
        self._busy = False
        self.result_ready.emit(result)
        if self._pending is not None:
            rect = self._pending
            self._pending = None
            self.translate_rect(*rect)


__all__ = [
    "RegionTranslationController",
]
