"""Per-monitor DPI awareness v2 для Windows.

Функция вызывается до создания `QApplication`, чтобы координаты окон и захват
экрана использовали физические пиксели монитора.
"""

import ctypes
import logging
import sys


logger = logging.getLogger(__name__)

DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
PROCESS_PER_MONITOR_DPI_AWARE = 2


def enable_per_monitor_dpi_awareness() -> bool:
    """Включить per-monitor DPI awareness v2.

    На Windows вызывает `SetProcessDpiAwarenessContext`; при отсутствии функции
    использует `SetProcessDpiAwareness`, затем `SetProcessDPIAware`.
    На других платформах ничего не делает.

    Returns:
        `True`, если DPI awareness включён; иначе `False`.
    """
    if sys.platform != "win32":
        return False
    user32 = ctypes.windll.user32
    try:
        set_context = user32.SetProcessDpiAwarenessContext
        set_context.argtypes = [ctypes.c_void_p]
        set_context.restype = ctypes.c_bool
        if set_context(ctypes.c_void_p(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)):
            logger.info("Включён per-monitor DPI awareness v2")
            return True
    except AttributeError, OSError:
        logger.debug("SetProcessDpiAwarenessContext недоступна")
    try:
        shcore = ctypes.windll.shcore
        set_awareness = shcore.SetProcessDpiAwareness
        set_awareness.argtypes = [ctypes.c_int]
        set_awareness.restype = ctypes.c_long
        if set_awareness(PROCESS_PER_MONITOR_DPI_AWARE) == 0:
            logger.info("Включён per-monitor DPI awareness")
            return True
    except AttributeError, OSError:
        logger.debug("SetProcessDpiAwareness недоступна")
    try:
        if user32.SetProcessDPIAware():
            logger.info("Включён системный DPI awareness")
            return True
    except AttributeError, OSError:
        logger.debug("SetProcessDPIAware недоступна")
    logger.warning("Не удалось включить DPI awareness")
    return False
