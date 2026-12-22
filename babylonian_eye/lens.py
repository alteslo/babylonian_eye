"""Окно линзы: прозрачная рамка поверх окон, отрисовка перевода и статус."""

import numpy as np
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from babylonian_eye.cache import CachedBlock
from babylonian_eye.config import Config
from babylonian_eye.render import render_blocks


BORDER_WIDTH = 6
TITLE_HEIGHT = 28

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
    отображается текущий статус.
    """

    def __init__(self, config: Config) -> None:
        """Создать окно линзы с геометрией из конфигурации.

        Args:
            config: Конфигурация приложения с геометрией рамки.
        """
        super().__init__()
        self._config = config
        self._status = STATUS_READY
        self._overlay: QImage | None = None
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle(self.title_text())
        self.resize(config.lens_width, config.lens_height)
        self.move(config.lens_x, config.lens_y)

    @property
    def status(self) -> str:
        """Текущий статус в заголовке рамки."""
        return self._status

    @property
    def translation_visible(self) -> bool:
        """Признак наличия отрисованного перевода."""
        return self._overlay is not None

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
