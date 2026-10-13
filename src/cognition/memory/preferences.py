"""Persistent user preferences for lightweight assistant memory."""
import json
import logging
import os
import threading

from src.config.settings import PERSIST_DIR

logger = logging.getLogger(__name__)


class UserMemory:
    def __init__(self, path: str = None):
        self.path = path or os.path.join(PERSIST_DIR, "memory", "preferences.json")
        self._lock = threading.RLock()
        self._data = {}
        self._load()

    def _load(self):
        if not os.path.exists(self.path):
            self._data = {}
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self._data = data if isinstance(data, dict) else {}
        except Exception:
            logger.exception("Failed to load user memory from %s.", self.path)
            self._data = {}

    def _save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2)

    def set(self, key: str, value):
        key = (key or "").strip()
        if not key:
            return False
        with self._lock:
            self._data[key] = value
            self._save()
        return True

    def get(self, key: str, default=None):
        with self._lock:
            return self._data.get(key, default)

    def all(self) -> dict:
        with self._lock:
            return dict(self._data)

    def forget(self, key: str) -> bool:
        with self._lock:
            if key not in self._data:
                return False
            del self._data[key]
            self._save()
        return True
