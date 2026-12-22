"""Провайдер перевода через OpenAI-совместимый API (`httpx`)."""

import json
from typing import Any

import httpx

from babylonian_eye.core.constants import TRANSLATION_TIMEOUT
from babylonian_eye.core.translate import (
    AuthTranslationError,
    NetworkTranslationError,
    OtherTranslationError,
    RateLimitTranslationError,
    TranslationProvider,
)


MAX_ATTEMPTS = 2


class OpenAICompatProvider(TranslationProvider):
    """Перевод через OpenAI-совместимый Chat Completions API."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = TRANSLATION_TIMEOUT,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        """Инициализировать провайдер.

        Args:
            base_url: Базовый URL API, например `https://api.openai.com/v1`.
            api_key: Ключ API; передаётся в заголовке `Authorization`.
            model: Имя модели.
            timeout: Таймаут запроса в секундах.
            transport: Транспорт `httpx`; используется в тестах для мокирования
                HTTP без реальных сетевых запросов.

        Raises:
            ValueError: Базовый URL или модель пусты, либо таймаут не положителен.
        """
        cleaned_base_url = base_url.strip().rstrip("/")
        cleaned_model = model.strip()
        if not cleaned_base_url:
            raise ValueError("Базовый URL провайдера не задан")
        if not cleaned_model:
            raise ValueError("Модель провайдера не задана")
        if timeout <= 0:
            raise ValueError("Таймаут должен быть положительным")
        self._base_url = cleaned_base_url
        self._endpoint = cleaned_base_url if cleaned_base_url.endswith("/chat/completions") else f"{cleaned_base_url}/chat/completions"
        self._api_key = api_key
        self._model = cleaned_model
        self._timeout = timeout
        self._transport = transport

    @staticmethod
    def _build_prompt(texts: list[str]) -> str:
        numbered = "\n".join(f"{index}. {text}" for index, text in enumerate(texts, start=1))
        return (
            "Translate each numbered English fragment below into Russian. "
            "Return only a JSON array of strings with one translation per fragment in the same order. "
            "Do not add explanations or markdown.\n\n"
            f"Fragments:\n{numbered}"
        )

    @staticmethod
    def _extract_content(payload: Any) -> str:
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise OtherTranslationError("Неожиданная структура ответа LLM API") from exc
        if not isinstance(content, str):
            raise OtherTranslationError("Ответ LLM API не содержит текста")
        return content

    @staticmethod
    def _parse_content(content: str, expected_count: int) -> list[str]:
        cleaned = content.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            start = cleaned.find("[")
            end = cleaned.rfind("]")
            if start == -1 or end <= start:
                raise OtherTranslationError("Ответ LLM API не содержит JSON-массива") from None
            try:
                parsed = json.loads(cleaned[start : end + 1])
            except json.JSONDecodeError as exc:
                raise OtherTranslationError("Не удалось разобрать JSON-массив ответа LLM API") from exc
        if not isinstance(parsed, list) or not all(isinstance(item, str) for item in parsed):
            raise OtherTranslationError("Ответ LLM API должен быть JSON-массивом строк")
        if len(parsed) != expected_count:
            raise OtherTranslationError(f"Ожидалось {expected_count} переводов, получено {len(parsed)}")
        return parsed

    def translate(self, texts: list[str]) -> list[str]:
        """Перевести фрагменты одним запросом к Chat Completions API.

        При сетевой ошибке запрос повторяется один раз.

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
        if not self._api_key:
            raise AuthTranslationError("Не задан API-ключ провайдера LLM")
        request_payload = {
            "model": self._model,
            "messages": [{"role": "user", "content": self._build_prompt(texts)}],
            "temperature": 0,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        response: httpx.Response | None = None
        with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
            for attempt in range(MAX_ATTEMPTS):
                try:
                    response = client.post(self._endpoint, headers=headers, json=request_payload)
                    break
                except httpx.UnsupportedProtocol as exc:
                    raise OtherTranslationError("Некорректный базовый URL провайдера LLM") from exc
                except httpx.TransportError as exc:
                    if attempt + 1 < MAX_ATTEMPTS:
                        continue
                    raise NetworkTranslationError("Сетевая ошибка при обращении к LLM API") from exc
        if response is None:
            raise NetworkTranslationError("Не удалось получить ответ от LLM API")
        if response.status_code in (401, 403):
            raise AuthTranslationError(f"Ошибка авторизации LLM API: HTTP {response.status_code}")
        if response.status_code == 429:
            raise RateLimitTranslationError("Превышен лимит запросов к LLM API")
        if response.status_code >= 400:
            raise OtherTranslationError(f"LLM API вернул HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise OtherTranslationError("LLM API вернул некорректный JSON") from exc
        content = self._extract_content(payload)
        return self._parse_content(content, len(texts))


__all__ = ["OpenAICompatProvider"]
