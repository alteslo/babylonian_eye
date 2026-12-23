import sqlite3
from pathlib import Path

import pytest

from babylonian_eye.core import paths
from babylonian_eye.core.cache import CACHE_FILENAME, TranslationCache
from babylonian_eye.core.models import CachedBlock, Rect


class _FakeClock:
    def __init__(self) -> None:
        self.value = 100.0

    def __call__(self) -> float:
        current = self.value
        self.value += 1.0
        return current


def _large_blocks() -> list[CachedBlock]:
    return [CachedBlock(rect=Rect(0, 0, 100, 50), original="Hello", translation="x" * 8000)]


def test_put_and_get_hit(tmp_path: Path) -> None:
    blocks = [
        CachedBlock(rect=Rect(10, 20, 110, 60), original="Hello", translation="Привет"),
        CachedBlock(rect=Rect(10, 70, 200, 110), original="World", translation="Мир"),
    ]
    with TranslationCache(tmp_path / "cache.sqlite3", max_bytes=1024 * 1024) as cache:
        cache.put("hash-1", blocks)

        assert cache.get("hash-1") == blocks
        assert cache.entry_count() == 1


def test_get_miss_returns_none(tmp_path: Path) -> None:
    with TranslationCache(tmp_path / "cache.sqlite3", max_bytes=1024 * 1024) as cache:
        assert cache.get("missing") is None


def test_put_overwrites_existing_key(tmp_path: Path) -> None:
    first = [CachedBlock(rect=Rect(0, 0, 50, 20), original="Hello", translation="Привет")]
    second = [CachedBlock(rect=Rect(0, 0, 50, 20), original="Hello", translation="Здравствуйте")]
    with TranslationCache(tmp_path / "cache.sqlite3", max_bytes=1024 * 1024) as cache:
        cache.put("hash", first)
        cache.put("hash", second)

        assert cache.get("hash") == second
        assert cache.entry_count() == 1


def test_empty_block_list_is_cached(tmp_path: Path) -> None:
    with TranslationCache(tmp_path / "cache.sqlite3", max_bytes=1024 * 1024) as cache:
        cache.put("empty", [])

        assert cache.get("empty") == []


def test_persists_between_instances(tmp_path: Path) -> None:
    db_path = tmp_path / "cache.sqlite3"
    blocks = [CachedBlock(rect=Rect(5, 6, 105, 46), original="Card", translation="Карта")]
    first = TranslationCache(db_path, max_bytes=1024 * 1024)
    first.put("hash", blocks)
    first.close()

    with TranslationCache(db_path, max_bytes=1024 * 1024) as second:
        assert second.get("hash") == blocks


def test_get_refreshes_last_used_lru(tmp_path: Path) -> None:
    clock = _FakeClock()
    with TranslationCache(tmp_path / "cache.sqlite3", max_bytes=40960, clock=clock) as cache:
        cache.put("a", _large_blocks())
        cache.put("b", _large_blocks())
        cache.get("a")
        cache.put("c", _large_blocks())

        assert cache.entry_count() == 2
        assert cache.get("b") is None
        assert cache.get("a") is not None
        assert cache.get("c") is not None


def test_eviction_removes_oldest_and_keeps_file_under_limit(tmp_path: Path) -> None:
    clock = _FakeClock()
    with TranslationCache(tmp_path / "cache.sqlite3", max_bytes=40960, clock=clock) as cache:
        for index in range(10):
            cache.put(f"key-{index}", _large_blocks())
            assert cache.size_bytes() <= 40960

        assert cache.entry_count() <= 2
        assert cache.get("key-0") is None
        assert cache.get("key-9") is not None


def test_clear_removes_entries_and_shrinks_file(tmp_path: Path) -> None:
    with TranslationCache(tmp_path / "cache.sqlite3", max_bytes=40960) as cache:
        cache.put("a", _large_blocks())
        cache.put("b", _large_blocks())
        size_before = cache.size_bytes()

        cache.clear()

        assert cache.entry_count() == 0
        assert cache.get("a") is None
        assert cache.get("b") is None
        assert cache.size_bytes() < size_before


def test_default_path_uses_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "data"
    monkeypatch.setenv(paths.ENV_HOME, str(data_dir))

    with TranslationCache(max_bytes=1024 * 1024) as cache:
        assert (data_dir / "cache" / CACHE_FILENAME).is_file()
        cache.put("hash", _large_blocks())
        assert cache.get("hash") is not None


def test_corrupt_record_is_removed(tmp_path: Path) -> None:
    db_path = tmp_path / "cache.sqlite3"
    cache = TranslationCache(db_path, max_bytes=1024 * 1024)
    cache.close()
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO translations (hash, payload, last_used) VALUES (?, ?, ?)", ("bad", "not json", 1.0))
    conn.commit()
    conn.close()

    with TranslationCache(db_path, max_bytes=1024 * 1024) as reopened:
        assert reopened.get("bad") is None
        assert reopened.entry_count() == 0


def test_invalid_max_bytes_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        TranslationCache(tmp_path / "cache.sqlite3", max_bytes=0)
