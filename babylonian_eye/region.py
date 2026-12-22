"""Полноэкранный оверлей выделения области для отдельного режима перевода."""

import logging
import sys
import threading

from PySide6.QtCore import QObject, QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QKeyEvent, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QWidget

from babylonian_eye.lens import STATUS_ERROR, STATUS_READY, STATUS_RECOGNIZING, PipelineResult


logger = logging.getLogger(__name__)

MIN_SELECTION_SIZE = 3
DIM_COLOR = QColor(0, 0, 0, 120)
BORDER_COLOR = QColor("#2b5797")
BORDER_WIDTH = 2


def _rect_between(first: QPoint, second: QPoint) -> QRect:
    left = min(first.x(), second.x())
    top = min(first.y(), second.y())
    right = max(first.x(), second.x())
    bottom = max(first.y(), second.y())
    return QRect(left, top, right - left + 1, bottom - top + 1)


def virtual_screen_rect() -> QRect:
    """Вернуть объединяющий прямоугольник всех экранов в логических пикселях.

    Returns:
        Прямоугольник, покрывающий все подключённые экраны.
    """
    screens = QGuiApplication.screens()
    if not screens:
        return QRect(0, 0, 1, 1)
    geometry = QRect(screens[0].geometry())
    for screen in screens[1:]:
        geometry = geometry.united(screen.geometry())
    return geometry


class SelectionOverlay(QWidget):
    """Оверлей выделения прямоугольной области экрана.

    Окно покрывает все экраны, затемняет фон и рисует рамку выделения.
    Отпускание кнопки мыши с областью не меньше `MIN_SELECTION_SIZE` испускает
    сигнал `selected` с прямоугольником в глобальных логических координатах.
    Клавиша `Esc` отменяет выделение и испускает сигнал `cancelled`.
    """

    selected = Signal(QRect)
    cancelled = Signal()

    def __init__(self) -> None:
        """Создать скрытый оверлей выделения."""
        super().__init__()
        self._origin = QPoint()
        self._selection = QRect()
        self._dragging = False
        self._finished = False
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setWindowTitle("babylonian_eye — выделение области")

    @property
    def selection_rect(self) -> QRect:
        """Текущая выделенная область в координатах оверлея."""
        return QRect(self._selection)

    def start(self) -> None:
        """Показать оверлей на всех экранах и захватить фокус ввода."""
        self._origin = QPoint()
        self._selection = QRect()
        self._dragging = False
        self._finished = False
        self.setGeometry(virtual_screen_rect())
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)

    def selection_global_rect(self) -> QRect:
        """Вернуть выделение в глобальных логических координатах."""
        if self._selection.isEmpty():
            return QRect()
        return QRect(self.mapToGlobal(self._selection.topLeft()), self._selection.size())

    def physical_selection_rect(self) -> tuple[int, int, int, int] | None:
        """Вернуть выделение в физических пикселях экрана для захвата через `mss`.

        Returns:
            Кортеж `(left, top, width, height)` или `None`, если выделение пусто.
        """
        if self._selection.isEmpty():
            return None
        selection = self.selection_global_rect()
        if sys.platform == "win32":
            import ctypes.wintypes

            rect = ctypes.wintypes.RECT()
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.wintypes.RECT)]
            user32.GetWindowRect.restype = ctypes.c_int
            if user32.GetWindowRect(int(self.winId()), ctypes.byref(rect)):
                win_width = rect.right - rect.left
                win_height = rect.bottom - rect.top
                scale_x = win_width / max(1, self.width())
                scale_y = win_height / max(1, self.height())
                local = self._selection
                left = rect.left + round(local.x() * scale_x)
                top = rect.top + round(local.y() * scale_y)
                width = max(1, round(local.width() * scale_x))
                height = max(1, round(local.height() * scale_y))
                return left, top, width, height
        dpr = self.devicePixelRatioF()
        return (
            round(selection.x() * dpr),
            round(selection.y() * dpr),
            max(1, round(selection.width() * dpr)),
            max(1, round(selection.height() * dpr)),
        )

    def _finish_selection(self) -> None:
        if self._finished:
            return
        self._finished = True
        selection = self.selection_global_rect()
        self.hide()
        logger.info("Выделена область: x=%s, y=%s, ширина=%s, высота=%s", selection.x(), selection.y(), selection.width(), selection.height())
        self.selected.emit(selection)

    def cancel(self) -> None:
        """Отменить выделение и закрыть оверлей."""
        if self._finished:
            return
        self._finished = True
        self._dragging = False
        self._selection = QRect()
        self.hide()
        logger.info("Выделение области отменено")
        self.cancelled.emit()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Начать выделение по нажатию левой кнопки мыши.

        Args:
            event: Событие нажатия кнопки мыши.
        """
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        self._origin = event.position().toPoint()
        self._selection = QRect(self._origin, self._origin)
        self._dragging = True
        self._finished = False
        self.update()
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Обновить рамку выделения при движении мыши.

        Args:
            event: Событие движения мыши.
        """
        if not self._dragging:
            super().mouseMoveEvent(event)
            return
        self._selection = _rect_between(self._origin, event.position().toPoint())
        self.update()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Завершить выделение при отпускании левой кнопки мыши.

        Args:
            event: Событие отпускания кнопки мыши.
        """
        if not self._dragging or event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return
        self._dragging = False
        self._selection = _rect_between(self._origin, event.position().toPoint())
        if self._selection.width() < MIN_SELECTION_SIZE or self._selection.height() < MIN_SELECTION_SIZE:
            self.cancel()
            event.accept()
            return
        self._finish_selection()
        event.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Отменить выделение по клавише `Esc`.

        Args:
            event: Событие нажатия клавиши.
        """
        if event.key() == Qt.Key.Key_Escape:
            self.cancel()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event: object) -> None:
        """Нарисовать затемнение и рамку выделения.

        Args:
            event: Событие отрисовки Qt.
        """
        del event
        painter = QPainter(self)
        painter.fillRect(self.rect(), DIM_COLOR)
        if not self._selection.isEmpty():
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.fillRect(self._selection, Qt.GlobalColor.transparent)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            pen = QPen(BORDER_COLOR, BORDER_WIDTH)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(self._selection.adjusted(0, 0, -1, -1))
        painter.end()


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
    "BORDER_COLOR",
    "BORDER_WIDTH",
    "DIM_COLOR",
    "MIN_SELECTION_SIZE",
    "RegionTranslationController",
    "SelectionOverlay",
    "virtual_screen_rect",
]
