import logging
import os


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from babylonian_eye.core.config import Config  # noqa: E402
from babylonian_eye.pipeline.statuses import STATUS_READY, STATUS_RECOGNIZING, STATUS_TRANSLATING  # noqa: E402
from babylonian_eye.ui.app import hotkey_warning_text, refresh_lens_translation, show_region_status  # noqa: E402
from babylonian_eye.ui.lens import LensWindow  # noqa: E402
from babylonian_eye.ui.panel import PanelWindow  # noqa: E402
from babylonian_eye.ui.region_controller import RegionTranslationController  # noqa: E402
from babylonian_eye.ui.selection_overlay import SelectionOverlay  # noqa: E402


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_hotkey_warning_text_lists_failed_combinations() -> None:
    assert hotkey_warning_text(("Ctrl+Alt+R", "Ctrl+Alt+T")) == "Не удалось зарегистрировать хоткеи: Ctrl+Alt+R, Ctrl+Alt+T"


def test_show_region_status_shows_panel_only_for_progress(qapp: QApplication) -> None:
    panel = PanelWindow()

    show_region_status(panel, STATUS_RECOGNIZING)
    assert panel.isVisible()
    assert panel.status == STATUS_RECOGNIZING

    show_region_status(panel, STATUS_TRANSLATING)
    assert panel.isVisible()
    assert panel.status == STATUS_TRANSLATING

    panel.hide()
    show_region_status(panel, STATUS_READY)
    assert not panel.isVisible()


def test_cancelled_selection_does_not_show_panel(qapp: QApplication) -> None:
    class _NoopPipeline:
        def process(self, left: int, top: int, width: int, height: int, on_status: object = None) -> object:
            raise AssertionError("Конвейер не должен запускаться при отмене выделения")

    panel = PanelWindow()
    overlay = SelectionOverlay()
    controller = RegionTranslationController(_NoopPipeline(), overlay)
    controller.status_changed.connect(lambda status: show_region_status(panel, status))

    controller.start_selection()
    overlay.cancel()
    qapp.processEvents()

    assert not panel.isVisible()


def test_refresh_lens_translation_skips_hidden_lens(qapp: QApplication, caplog: pytest.LogCaptureFixture) -> None:
    lens = LensWindow(Config())
    triggered: list[int] = []
    lens.trigger_translation = lambda: triggered.append(1)  # type: ignore[method-assign]
    lens.hide()

    with caplog.at_level(logging.DEBUG, logger="babylonian_eye.ui.app"):
        refresh_lens_translation(lens)

    assert triggered == []
    assert "скрыта" in caplog.text

    lens.show()
    refresh_lens_translation(lens)
    assert triggered == [1]
    lens.hide()
