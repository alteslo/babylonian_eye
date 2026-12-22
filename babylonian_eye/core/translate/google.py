"""Провайдер перевода Google через `deep-translator`."""

import queue
import threading
from collections.abc import Callable

import requests
from deep_translator import GoogleTranslator
from deep_translator.exceptions import (
    AuthorizationException,
    BaseError,
    RequestError,
    TooManyRequests,
)

from babylonian_eye.core.constants import TRANSLATION_TIMEOUT
from babylonian_eye.core.translate import (
    AuthTranslationError,
    NetworkTranslationError,
    OtherTranslationError,
    RateLimitTranslationError,
    TranslationError,
    TranslationProvider,
)


def _run_with_timeout(function: Callable[[], str], timeout: float) -> str:
    """Выполнить запрос в отдельном потоке с ограничением времени ожидания.

    `deep-translator` не передаёт таймаут в `requests.get`, поэтому таймаут
    контролируется на уровне вызова. Поток создаётся как daemon, чтобы
    зависший запрос не блокировал завершение процесса.

    Args:
        function: Функция, выполняющая HTTP-запрос и возвращающая результат.
        timeout: Максимальное время ожидания в секундах.

    Returns:
        Результат функции.

    Raises:
        NetworkTranslationError: Превышено время ожидания.
    """
    result: queue.Queue[tuple[bool, object]] = queue.Queue(maxsize=1)

    def worker() -> None:
        try:
            result.put((True, function()))
        except Exception as exc:  # noqa: BLE001
            result.put((False, exc))

    thread = threading.Thread(target=worker, daemon=True, name="google-translate-request")
    thread.start()
    try:
        succeeded, value = result.get(timeout=timeout)
    except queue.Empty as exc:
        raise NetworkTranslationError("Превышен таймаут запроса к Google Translate") from exc
    if not succeeded:
        raise value
    return str(value)


class GoogleTranslateProvider(TranslationProvider):
    """Перевод через Google Translate (`deep-translator`), по умолчанию en → ru."""

    def __init__(self, source: str = "en", target: str = "ru", timeout: float = TRANSLATION_TIMEOUT) -> None:
        """Инициализировать провайдер.

        Args:
            source: Код исходного языка.
            target: Код целевого языка.
            timeout: Таймаут одного запроса в секундах.

        Raises:
            ValueError: Таймаут не положителен.
        """
        if timeout <= 0:
            raise ValueError("Таймаут должен быть положительным")
        self._source = source
        self._target = target
        self._timeout = timeout

    def _translate_one(self, text: str) -> str:
        def request() -> str:
            translator = GoogleTranslator(source=self._source, target=self._target)
            return translator.translate(text)

        return _run_with_timeout(request, self._timeout)

    def translate(self, texts: list[str]) -> list[str]:
        """Перевести фрагменты через Google Translate.

        Args:
            texts: Список исходных фрагментов.

        Returns:
            Список переводов в порядке исходных фрагментов.

        Raises:
            TranslationError: Ошибка перевода с типом `network`, `auth`,
                `rate_limit` или `other`.
        """
        if not texts:
            return []
        translated: list[str] = []
        for text in texts:
            try:
                translated.append(self._translate_one(text))
            except TranslationError:
                raise
            except TooManyRequests as exc:
                raise RateLimitTranslationError("Превышен лимит запросов к Google Translate") from exc
            except AuthorizationException as exc:
                raise AuthTranslationError("Ошибка авторизации Google Translate") from exc
            except requests.exceptions.RequestException as exc:
                raise NetworkTranslationError("Сетевая ошибка при обращении к Google Translate") from exc
            except RequestError as exc:
                raise NetworkTranslationError("Ошибка запроса к Google Translate") from exc
            except BaseError as exc:
                raise OtherTranslationError(f"Ошибка Google Translate: {exc}") from exc
            except Exception as exc:
                raise OtherTranslationError(f"Неожиданная ошибка Google Translate: {exc}") from exc
        return translated


__all__ = ["GoogleTranslateProvider"]
