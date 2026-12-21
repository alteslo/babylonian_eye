"""Запуск приложения: QApplication, трей, линза."""

import logging

from babylonian_eye.logging_setup import setup_logging


def main() -> None:
    """Точка входа приложения. Реализация GUI — в подэтапе 0.6."""
    setup_logging()
    logging.getLogger(__name__).info("Запуск приложения")
    print("babylonian_eye: заглушка до подэтапа 0.6")


if __name__ == "__main__":
    main()
