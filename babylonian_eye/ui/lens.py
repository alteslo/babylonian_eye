"""Окно линзы: прозрачная рамка, отрисовка перевода, остановка курсора и статусы."""

import logging
import sys
import threading
import time

import numpy as np
from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QImage, QMouseEvent, QPainter
from PySide6.QtWidgets import QWidget

from babylonian_eye.core.config import Config
from babylonian_eye.core.models import CachedBlock
from babylonian_eye.core.render import make_overlay, render_blocks
from babylonian_eye.pipeline.pipeline import PipelineResult, TranslationPipeline
from babylonian_eye.pipeline.statuses import STATUS_READY, STATUS_RECOGNIZING
from babylonian_eye.platform.win32 import physical_rect_for_widget, set_window_click_through
from babylonian_eye.ui.constants import (
    ACCENT_COLOR,
    BORDER_WIDTH,
    CLICK_THROUGH_INTERVAL_MS,
    CORNER_SIZE,
    DWELL_MOVE_TOLERANCE,
    LENS_TITLE_BACKGROUND,
    LENS_TITLE_TEMPLATE,
    LENS_TITLE_TEXT_COLOR,
    MIN_HEIGHT,
    MIN_WIDTH,
    TITLE_HEIGHT,
)


logger = logging.getLogger(__name__)


def _rgba_to_qimage(rgba: np.ndarray) -> QImage:
    height, width = rgba.shape[:2]
    data = np.ascontiguousarray(rgba, dtype=np.uint8)
    image = QImage(data.data, width, height, width * 4, QImage.Format.Format_RGBA8888)
    return image.copy()


class LensWindow(QWidget):
    """Прозрачное always-on-top окно линзы с заголовком и статусом.

    Внутренняя область окна прозрачна и показывает содержимое окна под линзой;
    в ней рисуются только прямоугольники переведённых блоков. В заголовке
    отображается текущий статус. Бордюр, углы и заголовок интерактивны: их можно
    перемещать и изменять размер мышью; внутренняя область click-through.
    """

    geometry_changed = Signal(int, int, int, int)
    _pipeline_status = Signal(int, str)
    _pipeline_finished = Signal(int, object)

    def __init__(self, config: Config, pipeline: TranslationPipeline | None = None) -> None:
        """Создать окно линзы с геометрией из конфигурации.

        Args:
            config: Конфигурация приложения с геометрией рамки.
            pipeline: Конвейер перевода; при `None` перевод не запускается.
        """
        super().__init__()
        self._config = config
        self._pipeline = pipeline
        self._status = STATUS_READY
        self._overlay: QImage | None = None
        self._drag_zone = "none"
        self._drag_origin = QPoint()
        self._drag_start = QRect()
        self._click_through = False
        self._request_id = 0
        self._worker_busy = False
        self._pending_trigger = False
        self._worker_thread: threading.Thread | None = None
        self._dwell_last_pos: QPoint | None = None
        self._dwell_started_at = 0.0
        self._dwell_triggered = False
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setWindowTitle(self.title_text())
        self.resize(max(MIN_WIDTH, config.lens_width), max(MIN_HEIGHT, config.lens_height))
        self.move(config.lens_x, config.lens_y)
        self._click_timer = QTimer(self)
        self._click_timer.setInterval(CLICK_THROUGH_INTERVAL_MS)
        self._click_timer.timeout.connect(self._on_cursor_tick)
        self._pipeline_status.connect(self._handle_pipeline_status)
        self._pipeline_finished.connect(self._handle_pipeline_finished)

    @property
    def status(self) -> str:
        """Текущий статус в заголовке рамки."""
        return self._status

    @property
    def translation_visible(self) -> bool:
        """Признак наличия отрисованного перевода."""
        return self._overlay is not None

    @property
    def click_through(self) -> bool:
        """Признак режима click-through для текущей позиции курсора."""
        return self._click_through

    @property
    def worker_busy(self) -> bool:
        """Признак выполнения конвейера перевода в фоновом потоке."""
        return self._worker_busy

    def hit_test(self, point: QPoint) -> str:
        """Определить зону окна по локальной точке.

        Args:
            point: Точка в координатах окна.

        Returns:
            Одна из зон: `none`, `move`, `resize_left`, `resize_right`,
            `resize_top`, `resize_bottom`, `resize_top_left`,
            `resize_top_right`, `resize_bottom_left`, `resize_bottom_right`.
        """
        width = self.width()
        height = self.height()
        x = point.x()
        y = point.y()
        if x < 0 or y < 0 or x >= width or y >= height:
            return "none"
        near_left = x < CORNER_SIZE
        near_right = x >= width - CORNER_SIZE
        near_top = y < CORNER_SIZE
        near_bottom = y >= height - CORNER_SIZE
        if near_top and near_left:
            return "resize_top_left"
        if near_top and near_right:
            return "resize_top_right"
        if near_bottom and near_left:
            return "resize_bottom_left"
        if near_bottom and near_right:
            return "resize_bottom_right"
        if y < BORDER_WIDTH:
            return "resize_top"
        if y >= height - BORDER_WIDTH:
            return "resize_bottom"
        if x < BORDER_WIDTH:
            return "resize_left"
        if x >= width - BORDER_WIDTH:
            return "resize_right"
        if y < BORDER_WIDTH + TITLE_HEIGHT:
            return "move"
        return "none"

    @staticmethod
    def _cursor_for_zone(zone: str) -> Qt.CursorShape:
        if zone in ("resize_top_left", "resize_bottom_right"):
            return Qt.CursorShape.SizeFDiagCursor
        if zone in ("resize_top_right", "resize_bottom_left"):
            return Qt.CursorShape.SizeBDiagCursor
        if zone in ("resize_left", "resize_right"):
            return Qt.CursorShape.SizeHorCursor
        if zone in ("resize_top", "resize_bottom"):
            return Qt.CursorShape.SizeVerCursor
        if zone == "move":
            return Qt.CursorShape.SizeAllCursor
        return Qt.CursorShape.ArrowCursor

    def _set_click_through(self, enabled: bool) -> None:
        if self._click_through == enabled:
            return
        self._click_through = enabled
        if sys.platform == "win32":
            set_window_click_through(int(self.winId()), enabled)
        else:
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, enabled)

    def _update_click_through_at(self, global_pos: QPoint) -> None:
        if self._drag_zone != "none":
            self._set_click_through(False)
            return
        local = self.mapFromGlobal(global_pos)
        inside = self.rect().contains(local)
        self._set_click_through(inside and self.hit_test(local) == "none")

    def _update_click_through(self) -> None:
        if not self.isVisible():
            return
        self._update_click_through_at(QCursor.pos())

    def _on_cursor_tick(self) -> None:
        if not self.isVisible():
            return
        pos = QCursor.pos()
        self._update_click_through_at(pos)
        self._update_dwell_at(pos, time.monotonic())

    def _inside_content(self, global_pos: QPoint) -> bool:
        return self.content_rect().contains(self.mapFromGlobal(global_pos))

    def _reset_dwell(self) -> None:
        self._dwell_last_pos = None
        self._dwell_started_at = 0.0
        self._dwell_triggered = False

    def _update_dwell_at(self, global_pos: QPoint, now: float) -> None:
        if self._pipeline is None:
            return
        if not self._inside_content(global_pos):
            self._reset_dwell()
            return
        if self._dwell_last_pos is None or (global_pos - self._dwell_last_pos).manhattanLength() > DWELL_MOVE_TOLERANCE:
            self._dwell_last_pos = QPoint(global_pos)
            self._dwell_started_at = now
            self._dwell_triggered = False
            return
        if self._dwell_triggered:
            return
        dwell_seconds = max(0, self._config.dwell_ms) / 1000.0
        if now - self._dwell_started_at >= dwell_seconds:
            self._dwell_triggered = True
            self.trigger_translation()

    def physical_content_rect(self) -> tuple[int, int, int, int]:
        """Вернуть внутреннюю область линзы в физических пикселях экрана.

        Returns:
            Кортеж `(left, top, width, height)` в физических пикселях для
            захвата через `mss`.
        """
        return physical_rect_for_widget(self, self.content_rect())

    def trigger_translation(self) -> None:
        """Запустить конвейер перевода для текущей внутренней области."""
        if self._pipeline is None:
            return
        if self._worker_busy:
            self._pending_trigger = True
            return
        self._request_id += 1
        request_id = self._request_id
        self._worker_busy = True
        self.clear_translation()
        self.set_status(STATUS_RECOGNIZING)
        rect = self.physical_content_rect()
        thread = threading.Thread(
            target=self._run_pipeline,
            args=(request_id, rect),
            daemon=True,
            name="lens-translation",
        )
        self._worker_thread = thread
        thread.start()

    def _run_pipeline(self, request_id: int, rect: tuple[int, int, int, int]) -> None:
        pipeline = self._pipeline
        if pipeline is None:
            return

        def on_status(status: str) -> None:
            self._pipeline_status.emit(request_id, status)

        result = pipeline.process(*rect, on_status=on_status)
        self._pipeline_finished.emit(request_id, result)

    def _handle_pipeline_status(self, request_id: int, status: str) -> None:
        if request_id != self._request_id:
            return
        self.set_status(status)

    def _handle_pipeline_finished(self, request_id: int, result: PipelineResult) -> None:
        self._worker_busy = False
        if request_id == self._request_id:
            self.set_status(result.status)
            if result.status == STATUS_READY and result.overlay is not None:
                self._overlay = _rgba_to_qimage(result.overlay)
                self.update()
            else:
                self.clear_translation()
        if self._pending_trigger:
            self._pending_trigger = False
            self.trigger_translation()

    def showEvent(self, event: object) -> None:
        """Запустить опрос курсора и зарегистрировать хоткей при показе окна.

        Args:
            event: Событие показа Qt.
        """
        super().showEvent(event)
        self._click_timer.start()
        self._update_click_through()

    def hideEvent(self, event: object) -> None:
        """Остановить опрос курсора и снять хоткей при скрытии окна.

        Args:
            event: Событие скрытия Qt.
        """
        self._click_timer.stop()
        self._set_click_through(False)
        self._reset_dwell()
        self._request_id += 1
        self._pending_trigger = False
        self.clear_translation()
        self.set_status(STATUS_READY)
        super().hideEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Начать перемещение или изменение размера по зоне рамки.

        Args:
            event: Событие нажатия кнопки мыши.
        """
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        zone = self.hit_test(event.position().toPoint())
        if zone == "none":
            super().mousePressEvent(event)
            return
        self._drag_zone = zone
        self._drag_origin = event.globalPosition().toPoint()
        self._drag_start = QRect(self.x(), self.y(), self.width(), self.height())
        self._set_click_through(False)
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Переместить окно или изменить размер при перетаскивании.

        Args:
            event: Событие движения мыши.
        """
        if self._drag_zone == "none":
            self.setCursor(self._cursor_for_zone(self.hit_test(event.position().toPoint())))
            super().mouseMoveEvent(event)
            return
        delta = event.globalPosition().toPoint() - self._drag_origin
        dx = delta.x()
        dy = delta.y()
        start = self._drag_start
        x = start.x()
        y = start.y()
        width = start.width()
        height = start.height()
        if self._drag_zone == "move":
            x = start.x() + dx
            y = start.y() + dy
        else:
            if "left" in self._drag_zone:
                width = max(MIN_WIDTH, start.width() - dx)
                x = start.x() + start.width() - width
            if "right" in self._drag_zone:
                width = max(MIN_WIDTH, start.width() + dx)
            if "top" in self._drag_zone:
                height = max(MIN_HEIGHT, start.height() - dy)
                y = start.y() + start.height() - height
            if "bottom" in self._drag_zone:
                height = max(MIN_HEIGHT, start.height() + dy)
        self.setGeometry(x, y, width, height)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Завершить перемещение или изменение размера и сообщить геометрию.

        Args:
            event: Событие отпускания кнопки мыши.
        """
        if self._drag_zone == "none":
            super().mouseReleaseEvent(event)
            return
        self._drag_zone = "none"
        self.geometry_changed.emit(self.x(), self.y(), self.width(), self.height())
        self._update_click_through()
        event.accept()

    def title_text(self) -> str:
        """Вернуть текст заголовка рамки со статусом."""
        return LENS_TITLE_TEMPLATE.format(status=self._status)

    def set_status(self, status: str) -> None:
        """Установить статус и перерисовать заголовок.

        Args:
            status: Текст статуса из решений Q19.
        """
        if status == self._status:
            return
        self._status = status
        self.setWindowTitle(self.title_text())
        self.update()

    def content_rect(self) -> QRect:
        """Вернуть прямоугольник внутренней области линзы в координатах окна."""
        width = max(0, self.width() - 2 * BORDER_WIDTH)
        height = max(0, self.height() - 2 * BORDER_WIDTH - TITLE_HEIGHT)
        return QRect(BORDER_WIDTH, BORDER_WIDTH + TITLE_HEIGHT, width, height)

    def set_translation(self, image: np.ndarray, blocks: list[CachedBlock] | tuple[CachedBlock, ...]) -> None:
        """Отрисовать перевод блоков в прозрачной внутренней области.

        Args:
            image: Исходное изображение BGR формы `(высота, ширина, 3)`.
            blocks: Блоки перевода с прямоугольниками в пикселях изображения.
        """
        if not blocks:
            self.clear_translation()
            return
        rendered = render_blocks(image, blocks)
        overlay = make_overlay(rendered, list(blocks))
        self._overlay = _rgba_to_qimage(overlay)
        self.update()

    def clear_translation(self) -> None:
        """Убрать отрисованный перевод, оставив оригинал видимым."""
        if self._overlay is None:
            return
        self._overlay = None
        self.update()

    def paintEvent(self, event: object) -> None:
        """Нарисовать перевод, рамку и заголовок со статусом.

        Args:
            event: Событие отрисовки Qt.
        """
        del event
        painter = QPainter(self)
        width = self.width()
        height = self.height()
        content = self.content_rect()
        if self._overlay is not None and content.width() > 0 and content.height() > 0:
            painter.drawImage(QPoint(content.x(), content.y()), self._overlay)

        border_color = QColor(ACCENT_COLOR)
        painter.fillRect(QRect(0, 0, width, BORDER_WIDTH), border_color)
        painter.fillRect(QRect(0, max(0, height - BORDER_WIDTH), width, BORDER_WIDTH), border_color)
        painter.fillRect(QRect(0, 0, BORDER_WIDTH, height), border_color)
        painter.fillRect(QRect(max(0, width - BORDER_WIDTH), 0, BORDER_WIDTH, height), border_color)

        title_rect = QRect(BORDER_WIDTH, BORDER_WIDTH, max(0, width - 2 * BORDER_WIDTH), TITLE_HEIGHT)
        painter.fillRect(title_rect, QColor(*LENS_TITLE_BACKGROUND))
        painter.setPen(QColor(LENS_TITLE_TEXT_COLOR))
        font = painter.font()
        font.setPixelSize(12)
        painter.setFont(font)
        painter.drawText(
            title_rect.adjusted(6, 0, -6, 0),
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            self.title_text(),
        )
        painter.end()


__all__ = [
    "LensWindow",
]
