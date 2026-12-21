"""SQLite-кэш переводов: блоки по хешу области, лимит размера, LRU-вытеснение."""

import json
import logging
import sqlite3
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from babylonian_eye.paths import get_cache_dir


logger = logging.getLogger(__name__)

DEFAULT_MAX_BYTES = 200 * 1024 * 1024
CACHE_FILENAME = "translations.sqlite3"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS translations (
    hash TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    last_used REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_translations_last_used ON translations (last_used);
"""


@dataclass(frozen=True)
class CachedBlock:
    """Блок перевода, сохранённый в кэше.

    Attributes:
        rect: Прямоугольник `(left, top, right, bottom)` в пикселях; правая и
            нижняя границы не включаются.
        original: Исходный текст блока.
        translation: Переведённый текст блока.
    """

    rect: tuple[int, int, int, int]
    original: str
    translation: str


def default_cache_path() -> Path:
    """Вернуть путь к файлу кэша по умолчанию в каталоге данных."""
    return get_cache_dir() / CACHE_FILENAME


def _encode_blocks(blocks: Sequence[CachedBlock]) -> str:
    data = [{"rect": list(block.rect), "original": block.original, "translation": block.translation} for block in blocks]
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _decode_blocks(payload: str) -> list[CachedBlock]:
    data = json.loads(payload)
    if not isinstance(data, list):
        raise ValueError("Ожидается JSON-массив блоков")
    blocks: list[CachedBlock] = []
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("Элемент блока должен быть объектом")
        rect = item.get("rect")
        if not isinstance(rect, list) or len(rect) != 4 or any(isinstance(value, bool) or not isinstance(value, int) for value in rect):
            raise ValueError("Поле 'rect' должно быть списком из четырёх целых чисел")
        original = item.get("original")
        translation = item.get("translation")
        if not isinstance(original, str) or not isinstance(translation, str):
            raise ValueError("Поля 'original' и 'translation' должны быть строками")
        blocks.append(CachedBlock(rect=(rect[0], rect[1], rect[2], rect[3]), original=original, translation=translation))
    return blocks


class TranslationCache:
    """Кэш переводов в SQLite с ограничением размера файла и вытеснением LRU.

    Ключ записи — хеш области изображения. При превышении `max_bytes` удаляются
    записи с наименьшим временем последнего использования.
    """

    def __init__(
        self,
        path: Path | None = None,
        max_bytes: int = DEFAULT_MAX_BYTES,
        clock: Callable[[], float] | None = None,
    ) -> None:
        """Открыть кэш и создать схему при необходимости.

        Args:
            path: Путь к файлу SQLite; по умолчанию `cache/translations.sqlite3`
                в каталоге данных.
            max_bytes: Максимальный размер файла кэша в байтах.
            clock: Функция текущего времени в секундах; используется в тестах.

        Raises:
            ValueError: Значение `max_bytes` не положительно.
        """
        if max_bytes <= 0:
            raise ValueError("max_bytes должен быть положительным")
        self._path = path if path is not None else default_cache_path()
        self._max_bytes = max_bytes
        self._clock = clock if clock is not None else time.time
        self._lock = threading.RLock()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._path, check_same_thread=False)
        self._configure()

    def _configure(self) -> None:
        mode = self._conn.execute("PRAGMA auto_vacuum").fetchone()[0]
        if mode != 1:
            self._conn.execute("PRAGMA auto_vacuum = FULL")
            self._conn.execute("VACUUM")
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def _file_size(self) -> int:
        total = 0
        for suffix in ("", "-journal", "-wal", "-shm"):
            candidate = Path(f"{self._path}{suffix}")
            if candidate.exists():
                total += candidate.stat().st_size
        return total

    def get(self, key: str) -> list[CachedBlock] | None:
        """Вернуть блоки по ключу и обновить время последнего использования.

        Args:
            key: Хеш области изображения.

        Returns:
            Список `CachedBlock` или `None`, если записи нет или она повреждена.
        """
        with self._lock:
            row = self._conn.execute("SELECT payload FROM translations WHERE hash = ?", (key,)).fetchone()
            if row is None:
                return None
            try:
                blocks = _decode_blocks(row[0])
            except (ValueError, TypeError) as exc:
                logger.warning("Повреждённая запись кэша для ключа %s: %s", key, exc)
                self._conn.execute("DELETE FROM translations WHERE hash = ?", (key,))
                self._conn.commit()
                return None
            self._conn.execute("UPDATE translations SET last_used = ? WHERE hash = ?", (self._clock(), key))
            self._conn.commit()
            return blocks

    def put(self, key: str, blocks: Sequence[CachedBlock]) -> None:
        """Сохранить блоки по ключу и вытеснить старые записи при превышении лимита.

        Args:
            key: Хеш области изображения.
            blocks: Блоки перевода для сохранения.
        """
        payload = _encode_blocks(blocks)
        now = self._clock()
        with self._lock:
            self._conn.execute(
                "INSERT INTO translations (hash, payload, last_used) VALUES (?, ?, ?) ON CONFLICT(hash) DO UPDATE SET payload = excluded.payload, last_used = excluded.last_used",
                (key, payload, now),
            )
            self._conn.commit()
            self._evict()

    def _evict(self) -> None:
        while self._file_size() > self._max_bytes:
            excess = self._file_size() - self._max_bytes
            rows = self._conn.execute("SELECT hash, length(CAST(payload AS BLOB)) FROM translations ORDER BY last_used ASC, rowid ASC").fetchall()
            if not rows:
                break
            keys: list[str] = []
            freed = 0
            for row_key, payload_size in rows:
                keys.append(row_key)
                freed += payload_size
                if freed >= excess:
                    break
            self._conn.executemany("DELETE FROM translations WHERE hash = ?", [(row_key,) for row_key in keys])
            self._conn.commit()

    def clear(self) -> None:
        """Удалить все записи кэша."""
        with self._lock:
            self._conn.execute("DELETE FROM translations")
            self._conn.commit()

    def entry_count(self) -> int:
        """Вернуть количество записей в кэше."""
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM translations").fetchone()[0])

    def size_bytes(self) -> int:
        """Вернуть размер файлов кэша на диске в байтах."""
        with self._lock:
            return self._file_size()

    def close(self) -> None:
        """Закрыть соединение с базой данных."""
        with self._lock:
            self._conn.close()

    def __enter__(self) -> TranslationCache:
        """Войти в контекстный менеджер."""
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        """Закрыть кэш при выходе из контекстного менеджера."""
        self.close()


__all__ = [
    "CACHE_FILENAME",
    "DEFAULT_MAX_BYTES",
    "CachedBlock",
    "TranslationCache",
    "default_cache_path",
]
