"""Статусы Q19 и преобразование ошибок перевода в статусы."""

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


__all__ = [
    "Q19_STATUSES",
    "STATUS_AUTH",
    "STATUS_ERROR",
    "STATUS_NETWORK",
    "STATUS_NO_TEXT",
    "STATUS_READY",
    "STATUS_RECOGNIZING",
    "STATUS_TRANSLATING",
    "status_for_error_kind",
]
