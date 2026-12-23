import os


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from babylonian_eye.core.models import CachedBlock, Rect, TextBlock  # noqa: E402
from babylonian_eye.pipeline.pipeline import PipelineResult  # noqa: E402
from babylonian_eye.pipeline.statuses import STATUS_AUTH, STATUS_NO_TEXT, STATUS_READY  # noqa: E402
from babylonian_eye.ui.constants import PANEL_TITLE  # noqa: E402
from babylonian_eye.ui.panel import PanelWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_panel_is_always_on_top_and_read_only(qapp: QApplication) -> None:
    panel = PanelWindow()

    assert panel.windowTitle() == PANEL_TITLE
    assert panel.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert panel.original_edit.isReadOnly()
    assert panel.translation_edit.isReadOnly()
    assert panel.copy_button.text() == "Копировать перевод"
    assert not panel.copy_button.isEnabled()
    assert panel.original_text == ""
    assert panel.translation_text == ""


def test_show_result_fills_both_blocks_in_order(qapp: QApplication) -> None:
    panel = PanelWindow()
    blocks = (
        CachedBlock(rect=Rect(0, 0, 10, 10), original="Hello", translation="Привет"),
        CachedBlock(rect=Rect(0, 10, 10, 20), original="World", translation="Мир"),
    )
    result = PipelineResult(status=STATUS_READY, blocks=blocks)

    panel.show_result(result)

    assert panel.status == STATUS_READY
    assert panel.status_label.text() == STATUS_READY
    assert panel.original_text == "Hello\nWorld"
    assert panel.translation_text == "Привет\nМир"
    assert panel.copy_button.isEnabled()


def test_show_result_without_text_clears_blocks(qapp: QApplication) -> None:
    panel = PanelWindow()
    panel.set_content("Hello", "Привет")

    panel.show_result(PipelineResult(status=STATUS_NO_TEXT))

    assert panel.status == STATUS_NO_TEXT
    assert panel.original_text == ""
    assert panel.translation_text == ""
    assert not panel.copy_button.isEnabled()


def test_show_result_error_keeps_status_and_disables_copy(qapp: QApplication) -> None:
    panel = PanelWindow()
    panel.set_content("Hello", "Привет")

    panel.show_result(PipelineResult(status=STATUS_AUTH, error_kind="auth"))

    assert panel.status == STATUS_AUTH
    assert panel.original_text == ""
    assert panel.translation_text == ""
    assert not panel.copy_button.isEnabled()


def test_show_result_error_keeps_recognized_original(qapp: QApplication) -> None:
    panel = PanelWindow()
    original = (
        TextBlock(rect=Rect(0, 0, 10, 10), text="Hello"),
        TextBlock(rect=Rect(0, 10, 10, 20), text="World"),
    )

    panel.show_result(PipelineResult(status=STATUS_AUTH, original_blocks=original, error_kind="auth"))

    assert panel.status == STATUS_AUTH
    assert panel.original_text == "Hello\nWorld"
    assert panel.translation_text == ""
    assert not panel.copy_button.isEnabled()


def test_copy_translation_puts_text_into_clipboard(qapp: QApplication) -> None:
    panel = PanelWindow()
    panel.set_content("Hello", "Привет")
    clipboard = QGuiApplication.clipboard()
    assert clipboard is not None
    clipboard.clear()

    panel.copy_button.click()

    assert clipboard.text() == "Привет"


def test_copy_translation_does_nothing_when_empty(qapp: QApplication) -> None:
    panel = PanelWindow()
    clipboard = QGuiApplication.clipboard()
    assert clipboard is not None
    clipboard.setText("sentinel")

    panel.copy_translation()

    assert clipboard.text() == "sentinel"


def test_panel_replaces_content_without_history(qapp: QApplication) -> None:
    panel = PanelWindow()
    first = PipelineResult(
        status=STATUS_READY,
        blocks=(CachedBlock(rect=Rect(0, 0, 10, 10), original="One", translation="Один"),),
    )
    second = PipelineResult(
        status=STATUS_READY,
        blocks=(CachedBlock(rect=Rect(0, 0, 10, 10), original="Two", translation="Два"),),
    )

    panel.show_result(first)
    panel.show_result(second)

    assert panel.original_text == "Two"
    assert panel.translation_text == "Два"
