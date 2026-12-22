import sys

import pytest

from babylonian_eye.platform.dpi import enable_per_monitor_dpi_awareness


@pytest.mark.skipif(sys.platform == "win32", reason="На Windows DPI awareness включается")
def test_noop_on_non_windows() -> None:
    assert enable_per_monitor_dpi_awareness() is False
