import json

from app.integrations.cache import JsonCache


def test_cache_round_trip_uses_tmp_path(tmp_path):
    cache = JsonCache(tmp_path)
    cache.set("Sol Ring", {"name": "Sol Ring"})
    assert cache.get("sol ring") == {"name": "Sol Ring"}


def test_corrupt_cache_is_ignored(tmp_path):
    cache = JsonCache(tmp_path)
    cache._path("Sol Ring").write_text("not json", encoding="utf-8")
    assert cache.get("Sol Ring") is None


def test_clear_removes_cache_files(tmp_path):
    cache = JsonCache(tmp_path)
    cache.set("Sol Ring", {"name": "Sol Ring"})
    cache.clear()
    assert list(tmp_path.iterdir()) == []
