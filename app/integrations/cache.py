import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


class JsonCache:
    def __init__(self, directory: str | Path, ttl_days: int = 30) -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.ttl = timedelta(days=ttl_days)

    def _path(self, key: str) -> Path:
        digest = hashlib.sha256(key.casefold().encode()).hexdigest()
        return self.directory / f"{digest}.json"

    def get(self, key: str) -> dict[str, Any] | None:
        try:
            payload = json.loads(self._path(key).read_text(encoding="utf-8"))
            saved_at = datetime.fromisoformat(payload["saved_at"])
            if datetime.now(timezone.utc) - saved_at > self.ttl:
                return None
            return payload["data"] if isinstance(payload["data"], dict) else None
        except (OSError, ValueError, KeyError, TypeError):
            # 缓存损坏时按未命中处理。
            return None

    def set(self, key: str, data: dict[str, Any]) -> None:
        payload = {"saved_at": datetime.now(timezone.utc).isoformat(), "data": data}
        self._path(key).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def clear(self) -> None:
        for path in self.directory.glob("*.json"):
            path.unlink()
