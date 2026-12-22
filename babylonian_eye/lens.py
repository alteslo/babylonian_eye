"""Окно линзы: прозрачная рамка поверх окон, отрисовка перевода и статус."""

import ctypes
import sys

import numpy as np
from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QImage, QMouseEvent, QPainter
from PySide6.QtWidgets import QWidget

from babylonian_eye.cache import CachedBlock
from babylonian_eye.config import Config
from babylonian_eye.render import render_blocks


BORDER_WIDTH = 6
TITLE_HEIGHT = 28
CORNER_SIZE = 16
MIN_WIDTH = 2 * BORDER_WIDTH + 40
MIN_HEIGHT = 2 * BORDER_WIDTH + TITLE_HEIGHT + 40
CLICK_THROUGH_INTERVAL_MS = 50

GWLP_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020

STATUS_RECOGNIZING = "Распознавание…"
STATUS_TRANSLATING = "Перевод…"
STATUS_READY = "Готово"
STATUS_NO_TEXT = "Текст не найден"
STATUS_NETWORK = "Нет сети"
STATUS_AUTH = "Неверный ключ"
STATUS_ERROR = "Ошибка перевода"


def make_overlay(rendered_bgr: np.ndarray, blocks: list[CachedBlock] | tuple[CachedBlock, ...]) -> np.ndarray:
    """Собрать RGBA-наложение только из прямоугольников переведённых блоков.

    Остальные пиксели остаются прозрачными, поэтому сквозь них видно окно под
    линзой.

    Args:
        rendered_bgr: Изображение BGR после `render_blocks`.
        blocks: Блоки перевода с прямоугольниками в пикселях изображения.

    Returns:
        Массив `numpy.ndarray` формы `(высота, ширина, 4)` типа `uint8` в порядке
        каналов RGBA.

    Raises:
        ValueError: Изображение не имеет форму `(высота, ширина, 3)`.
    """
    if rendered_bgr.ndim != 3 or rendered_bgr.shape[2] != 3:
        raise ValueError("Ожидается изображение формы (высота, ширина, 3)")
    height, width = rendered_bgr.shape[:2]
    overlay = np.zeros((height, width, 4), dtype=np.uint8)
    for block in blocks:
        left = max(0, min(width, block.rect[0]))
        top = max(0, min(height, block.rect[1]))
        right = max(0, min(width, block.rect[2]))
        bottom = max(0, min(height, block.rect[3]))
        if right <= left or bottom <= top:
            continue
        overlay[top:bottom, left:right, :3] = rendered_bgr[top:bottom, left:right, ::-1]
        overlay[top:bottom, left:right, 3] = 255
    return np.ascontiguousarray(overlay)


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

    def __init__(self, config: Config) -> None:
        """Создать окно линзы с геометрией из конфигурации.

        Args:
            config: Конфигурация приложения с геометрией рамки.
        """
        super().__init__()
        self._config = config
        self._status = STATUS_READY
        self._overlay: QImage | None = None
        self._drag_zone = "none"
        self._drag_origin = QPoint()
        self._drag_start = QRect()
        self._click_through = False
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setWindowTitle(self.title_text())
        self.resize(config.lens_width, config.lens_height)
        self.move(config.lens_x, config.lens_y)
        self._click_timer = QTimer(self)
        self._click_timer.setInterval(CLICK_THROUGH_INTERVAL_MS)
        self._click_timer.timeout.connect(self._update_click_through)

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

    def _set_win_click_through(self, enabled: bool) -> None:
        hwnd = int(self.winId())
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        get_long = user32.GetWindowLongPtrW
        get_long.argtypes = [ctypes.c_void_p, ctypes.c_int]
        get_long.restype = ctypes.c_longlong
        set_long = user32.SetWindowLongPtrW
        set_long.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_longlong]
        set_long.restype = ctypes.c_longlong
        style = int(get_long(hwnd, GWLP_EXSTYLE))
        new_style = (style | WS_EX_TRANSPARENT) if enabled else (style & ~WS_EX_TRANSPARENT)
        if new_style == style:
            return
        set_long(hwnd, GWLP_EXSTYLE, new_style)
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)

    def _set_click_through(self, enabled: bool) -> None:
        if self._click_through == enabled:
            return
        self._click_through = enabled
        if sys.platform == "win32":
            self._set_win_click_through(enabled)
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

    def showEvent(self, event: object) -> None:
        """Запустить опрос курсора при показе окна.

        Args:
            event: Событие показа Qt.
        """
        super().showEvent(event)
        self._click_timer.start()
        self._update_click_through()

    def hideEvent(self, event: object) -> None:
        """Остановить опрос курсора при скрытии окна.

        Args:
            event: Событие скрытия Qt.
        """
        self._click_timer.stop()
        self._set_click_through(False)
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
        return f"babylonian_eye — {self._status}"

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

        border_color = QColor("#2b5797")
        painter.fillRect(QRect(0, 0, width, BORDER_WIDTH), border_color)
        painter.fillRect(QRect(0, max(0, height - BORDER_WIDTH), width, BORDER_WIDTH), border_color)
        painter.fillRect(QRect(0, 0, BORDER_WIDTH, height), border_color)
        painter.fillRect(QRect(max(0, width - BORDER_WIDTH), 0, BORDER_WIDTH, height), border_color)

        title_rect = QRect(BORDER_WIDTH, BORDER_WIDTH, max(0, width - 2 * BORDER_WIDTH), TITLE_HEIGHT)
        painter.fillRect(title_rect, QColor(30, 30, 30, 230))
        painter.setPen(QColor("#f0f0f0"))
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
    "BORDER_WIDTH",
    "CLICK_THROUGH_INTERVAL_MS",
    "CORNER_SIZE",
    "MIN_HEIGHT",
    "MIN_WIDTH",
    "STATUS_AUTH",
    "STATUS_ERROR",
    "STATUS_NETWORK",
    "STATUS_NO_TEXT",
    "STATUS_READY",
    "STATUS_RECOGNIZING",
    "STATUS_TRANSLATING",
    "TITLE_HEIGHT",
    "LensWindow",
    "make_overlay",
]
