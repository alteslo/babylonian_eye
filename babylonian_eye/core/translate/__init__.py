"""Провайдеры перевода и классы ошибок."""

from abc import ABC, abstractmethod
from typing import Literal


TranslationErrorKind = Literal["network", "auth", "rate_limit", "other"]


class TranslationError(Exception):
    """Базовая ошибка провайдера перевода.

    Attributes:
        kind: Тип ошибки для отображения статуса: `network`, `auth`,
            `rate_limit` или `other`.
    """

    kind: TranslationErrorKind = "other"

    def __init__(self, message: str = "") -> None:
        """Инициализировать ошибку.

        Args:
            message: Текст ошибки.
        """
        super().__init__(message)
        self.message = message


class NetworkTranslationError(TranslationError):
    """Сетевая ошибка или таймаут запроса к сервису перевода."""

    kind: TranslationErrorKind = "network"


class AuthTranslationError(TranslationError):
    """Ошибка авторизации: неверный или отсутствующий ключ API."""

    kind: TranslationErrorKind = "auth"


class RateLimitTranslationError(TranslationError):
    """Превышен лимит запросов к сервису перевода."""

    kind: TranslationErrorKind = "rate_limit"


class OtherTranslationError(TranslationError):
    """Прочие ошибки перевода."""

    kind: TranslationErrorKind = "other"


class TranslationProvider(ABC):
    """Интерфейс провайдера перевода списка фрагментов."""

    @abstractmethod
    def translate(self, texts: list[str]) -> list[str]:
        """Перевести текстовые фрагменты с сохранением порядка.

        Args:
            texts: Список исходных фрагментов.

        Returns:
            Список переводов той же длины и в том же порядке.

        Raises:
            TranslationError: Ошибка перевода одного из типов `network`, `auth`,
                `rate_limit` или `other`.
        """


__all__ = [
    "AuthTranslationError",
    "NetworkTranslationError",
    "OtherTranslationError",
    "RateLimitTranslationError",
    "TranslationError",
    "TranslationErrorKind",
    "TranslationProvider",
]
