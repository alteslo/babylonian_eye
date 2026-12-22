"""Панель отдельного перевода: оригинал, перевод и копирование."""

import logging

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from babylonian_eye.pipeline.pipeline import PipelineResult
from babylonian_eye.pipeline.statuses import STATUS_READY
from babylonian_eye.ui.constants import PANEL_TITLE


logger = logging.getLogger(__name__)


class PanelWindow(QWidget):
    """Окно поверх остальных с оригиналом и переводом двумя блоками.

    Окно содержит два поля только для чтения («Оригинал» и «Перевод»), подпись
    состояния и кнопку «Копировать перевод». История не ведётся: каждое новое
    выделение заменяет содержимое панели.
    """

    def __init__(self) -> None:
        """Создать панель отдельного перевода."""
        super().__init__()
        self.setWindowTitle(PANEL_TITLE)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.resize(480, 420)
        self._status = ""

        layout = QVBoxLayout(self)

        self.status_label = QLabel(self)
        self.status_label.setObjectName("status_label")
        layout.addWidget(self.status_label)

        layout.addWidget(QLabel("Оригинал", self))
        self.original_edit = QPlainTextEdit(self)
        self.original_edit.setObjectName("original_edit")
        self.original_edit.setReadOnly(True)
        self.original_edit.setPlaceholderText("Текст не найден")
        layout.addWidget(self.original_edit)

        layout.addWidget(QLabel("Перевод", self))
        self.translation_edit = QPlainTextEdit(self)
        self.translation_edit.setObjectName("translation_edit")
        self.translation_edit.setReadOnly(True)
        self.translation_edit.setPlaceholderText("Перевода нет")
        layout.addWidget(self.translation_edit)

        self.copy_button = QPushButton("Копировать перевод", self)
        self.copy_button.setObjectName("copy_button")
        self.copy_button.clicked.connect(self.copy_translation)
        layout.addWidget(self.copy_button)

        self._update_copy_button()

    @property
    def status(self) -> str:
        """Текущий статус панели."""
        return self._status

    @property
    def original_text(self) -> str:
        """Текст блока «Оригинал»."""
        return self.original_edit.toPlainText()

    @property
    def translation_text(self) -> str:
        """Текст блока «Перевод»."""
        return self.translation_edit.toPlainText()

    def _update_copy_button(self) -> None:
        self.copy_button.setEnabled(bool(self.translation_edit.toPlainText()))

    def set_status(self, status: str) -> None:
        """Установить подпись состояния панели.

        Args:
            status: Текст статуса из решений Q19.
        """
        self._status = status
        self.status_label.setText(status)

    def set_content(self, original: str, translation: str, status: str = STATUS_READY) -> None:
        """Заполнить блоки оригинала и перевода и подпись состояния.

        Args:
            original: Исходный текст области.
            translation: Переведённый текст области.
            status: Текст статуса из решений Q19.
        """
        self.set_status(status)
        self.original_edit.setPlainText(original)
        self.translation_edit.setPlainText(translation)
        self._update_copy_button()

    def show_result(self, result: PipelineResult) -> None:
        """Показать результат конвейера перевода области.

        Args:
            result: Результат `TranslationPipeline.process`.
        """
        if result.status == STATUS_READY and result.blocks:
            original = "\n".join(block.original for block in result.blocks)
            translation = "\n".join(block.translation for block in result.blocks)
        else:
            original = "\n".join(block.text for block in result.original_blocks)
            translation = ""
        self.set_content(original, translation, result.status)
        logger.info("Панель обновлена: статус=%s, блоков=%s", result.status, len(result.blocks))

    def copy_translation(self) -> None:
        """Скопировать текст блока «Перевод» в буфер обмена."""
        text = self.translation_edit.toPlainText()
        if not text:
            return
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
            logger.info("Перевод скопирован в буфер обмена")


__all__ = [
    "PANEL_TITLE",
    "PanelWindow",
]
