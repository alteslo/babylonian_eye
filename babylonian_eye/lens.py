"""Окно линзы: прозрачная рамка, отрисовка перевода, остановка курсора и статусы."""

import ctypes
import logging
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QImage, QKeySequence, QMouseEvent, QPainter, QShortcut
from PySide6.QtWidgets import QWidget

from babylonian_eye.cache import CachedBlock, TranslationCache
from babylonian_eye.capture import CaptureResult, capture
from babylonian_eye.config import Config
from babylonian_eye.ocr import OcrEngine
from babylonian_eye.render import render_blocks
from babylonian_eye.translate import OtherTranslationError, TranslationError, TranslationProvider
from babylonian_eye.translate.google import GoogleTranslateProvider
from babylonian_eye.translate.openai_compat import OpenAICompatProvider


logger = logging.getLogger(__name__)

BORDER_WIDTH = 6
TITLE_HEIGHT = 28
CORNER_SIZE = 16
MIN_WIDTH = 2 * BORDER_WIDTH + 40
MIN_HEIGHT = 2 * BORDER_WIDTH + TITLE_HEIGHT + 40
CLICK_THROUGH_INTERVAL_MS = 50
DWELL_MOVE_TOLERANCE = 2

GWLP_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
VK_F1 = 0x70
HOTKEY_ID = 0xBE01

STATUS_RECOGNIZING = "Распознавание…"
STATUS_TRANSLATING = "Перевод…"
STATUS_READY = "Готово"
STATUS_NO_TEXT = "Текст не найден"
STATUS_NETWORK = "Нет сети"
STATUS_AUTH = "Неверный ключ"
STATUS_ERROR = "Ошибка перевода"

Q19_STATUSES = (
    STATUS_RECOGNIZING,
    STATUS_TRANSLATING,
    STATUS_READY,
    STATUS_NO_TEXT,
    STATUS_NETWORK,
    STATUS_AUTH,
)


def status_for_error_kind(kind: str) -> str:
    """Преобразовать тип ошибки перевода в статус Q19.

    Args:
        kind: Тип ошибки `network`, `auth`, `rate_limit` или `other`.

    Returns:
        Текст статуса для заголовка рамки.
    """
    if kind == "network":
        return STATUS_NETWORK
    if kind == "auth":
        return STATUS_AUTH
    return STATUS_ERROR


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


def parse_hotkey(hotkey: str) -> tuple[int, int]:
    """Разобрать комбинацию клавиш в модификаторы и виртуальный код Win32.

    Args:
        hotkey: Комбинация вида `Ctrl+Alt+R`.

    Returns:
        Пара `(модификаторы, виртуальный код клавиши)`.

    Raises:
        ValueError: Комбинация не распознана.
    """
    parts = [part.strip() for part in hotkey.split("+") if part.strip()]
    if not parts:
        raise ValueError("Пустая комбинация клавиш")
    modifiers = 0
    for part in parts[:-1]:
        lowered = part.lower()
        if lowered in ("ctrl", "control"):
            modifiers |= MOD_CONTROL
        elif lowered == "alt":
            modifiers |= MOD_ALT
        elif lowered == "shift":
            modifiers |= MOD_SHIFT
        elif lowered in ("win", "meta", "super"):
            modifiers |= MOD_WIN
        else:
            raise ValueError(f"Неизвестный модификатор клавиш: {part}")
    key = parts[-1]
    if len(key) == 1 and key.isalpha():
        virtual_key = ord(key.upper())
    elif len(key) == 1 and key.isdigit():
        virtual_key = ord(key)
    elif key.upper().startswith("F") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        virtual_key = VK_F1 + int(key[1:]) - 1
    elif key.lower() == "space":
        virtual_key = 0x20
    elif key.lower() == "tab":
        virtual_key = 0x09
    else:
        raise ValueError(f"Неизвестная клавиша: {key}")
    return modifiers, virtual_key


@dataclass(frozen=True)
class PipelineResult:
    """Результат прохода конвейера перевода.

    Attributes:
        status: Итоговый статус Q19.
        overlay: RGBA-наложение перевода или `None`, если перевода нет.
        blocks: Блоки перевода.
        error_kind: Тип ошибки перевода или `None`.
    """

    status: str
    overlay: np.ndarray | None = None
    blocks: tuple[CachedBlock, ...] = ()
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
        self._provider_factory = provider_factory if provider_factory is not None else GoogleTranslateProvider
        self._capture = capture_func
        self._font_path = font_path

    def _get_ocr(self) -> OcrEngine:
        if self._ocr is None:
            self._ocr = self._ocr_factory()
        return self._ocr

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
            blocks = self._get_ocr().recognize(captured.image)
            if not blocks:
                return PipelineResult(status=STATUS_NO_TEXT)

            emit(STATUS_TRANSLATING)
            provider = self._provider_factory()
            translations = provider.translate([block.text for block in blocks])
            if len(translations) != len(blocks):
                raise OtherTranslationError(f"Ожидалось {len(blocks)} переводов, получено {len(translations)}")
            cached_blocks = [CachedBlock(rect=block.rect, original=block.text, translation=translation) for block, translation in zip(blocks, translations, strict=True)]
            self._cache.put(key, cached_blocks)
            overlay = self._render_overlay(captured.image, cached_blocks)
            return PipelineResult(status=STATUS_READY, overlay=overlay, blocks=tuple(cached_blocks))
        except TranslationError as exc:
            logger.warning("Ошибка перевода: %s", exc)
            return PipelineResult(status=status_for_error_kind(exc.kind), error_kind=exc.kind)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Ошибка конвейера перевода: %s", exc)
            return PipelineResult(status=STATUS_ERROR, error_kind="other")


class _HotkeyNativeFilter(QAbstractNativeEventFilter):
    """Временный фильтр WM_HOTKEY для хоткея «обновить» до этапа 6."""

    def __init__(self, hotkey_id: int, callback: Callable[[], None]) -> None:
        super().__init__()
        self._hotkey_id = hotkey_id
        self._callback = callback

    def nativeEventFilter(self, event_type: object, message: object) -> tuple[bool, int]:
        """Проверить сообщение Windows на совпадение с зарегистрированным хоткеем.

        Args:
            event_type: Тип события Qt.
            message: Адрес структуры `MSG`.

        Returns:
            Пара `(обработано, результат)`.
        """
        if sys.platform != "win32":
            return False, 0
        import ctypes.wintypes

        if bytes(event_type) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = ctypes.wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and int(msg.wParam) == self._hotkey_id:
                self._callback()
                return True, 0
        return False, 0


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
        self._hotkey_filter: _HotkeyNativeFilter | None = None
        self._shortcut: QShortcut | None = None
        self._hotkey_active = False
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
        content = self.content_rect()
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
                left = rect.left + round(content.x() * scale_x)
                top = rect.top + round(content.y() * scale_y)
                width = max(1, round(content.width() * scale_x))
                height = max(1, round(content.height() * scale_y))
                return left, top, width, height
        dpr = self.devicePixelRatioF()
        top_left = self.mapToGlobal(content.topLeft())
        return (
            round(top_left.x() * dpr),
            round(top_left.y() * dpr),
            max(1, round(content.width() * dpr)),
            max(1, round(content.height() * dpr)),
        )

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

    def _register_hotkey(self) -> None:
        if self._hotkey_active:
            return
        if sys.platform == "win32":
            try:
                modifiers, virtual_key = parse_hotkey(self._config.hotkey_refresh)
            except ValueError as exc:
                logger.warning("Некорректный хоткей обновления: %s", exc)
            else:
                user32 = ctypes.WinDLL("user32", use_last_error=True)
                user32.RegisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
                user32.RegisterHotKey.restype = ctypes.c_int
                if user32.RegisterHotKey(int(self.winId()), HOTKEY_ID, modifiers | MOD_NOREPEAT, virtual_key):
                    hotkey_filter = _HotkeyNativeFilter(HOTKEY_ID, self.trigger_translation)
                    app = QCoreApplication.instance()
                    if app is not None:
                        app.installNativeEventFilter(hotkey_filter)
                    self._hotkey_filter = hotkey_filter
                    self._hotkey_active = True
                    return
                logger.warning("Не удалось зарегистрировать глобальный хоткей %s: ошибка %s", self._config.hotkey_refresh, ctypes.get_last_error())
        shortcut = QShortcut(QKeySequence(self._config.hotkey_refresh), self)
        shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        shortcut.activated.connect(self.trigger_translation)
        self._shortcut = shortcut
        self._hotkey_active = True

    def _unregister_hotkey(self) -> None:
        if not self._hotkey_active:
            return
        if sys.platform == "win32" and self._hotkey_filter is not None:
            app = QCoreApplication.instance()
            if app is not None:
                app.removeNativeEventFilter(self._hotkey_filter)
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.UnregisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int]
            user32.UnregisterHotKey.restype = ctypes.c_int
            user32.UnregisterHotKey(int(self.winId()), HOTKEY_ID)
            self._hotkey_filter = None
        if self._shortcut is not None:
            self._shortcut.setEnabled(False)
            self._shortcut.deleteLater()
            self._shortcut = None
        self._hotkey_active = False

    def showEvent(self, event: object) -> None:
        """Запустить опрос курсора и зарегистрировать хоткей при показе окна.

        Args:
            event: Событие показа Qt.
        """
        super().showEvent(event)
        self._click_timer.start()
        self._update_click_through()
        self._register_hotkey()

    def hideEvent(self, event: object) -> None:
        """Остановить опрос курсора и снять хоткей при скрытии окна.

        Args:
            event: Событие скрытия Qt.
        """
        self._click_timer.stop()
        self._set_click_through(False)
        self._unregister_hotkey()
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
    "DWELL_MOVE_TOLERANCE",
    "HOTKEY_ID",
    "MIN_HEIGHT",
    "MIN_WIDTH",
    "MOD_ALT",
    "MOD_CONTROL",
    "MOD_NOREPEAT",
    "MOD_SHIFT",
    "MOD_WIN",
    "Q19_STATUSES",
    "STATUS_AUTH",
    "STATUS_ERROR",
    "STATUS_NETWORK",
    "STATUS_NO_TEXT",
    "STATUS_READY",
    "STATUS_RECOGNIZING",
    "STATUS_TRANSLATING",
    "TITLE_HEIGHT",
    "LensWindow",
    "PipelineResult",
    "TranslationPipeline",
    "create_provider",
    "make_overlay",
    "parse_hotkey",
    "status_for_error_kind",
]
