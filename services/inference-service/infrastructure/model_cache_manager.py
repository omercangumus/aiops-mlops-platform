"""
Model cache manager — keeps loaded models in memory.

Uses the Singleton pattern so all request handlers share the same
cache instance. Without this, each request would load its own copy
of the model, which wastes memory (models can be 50-500 MB).

I used the classic double-checked locking approach with a threading lock
so it's safe even with multiple threads. In practice, with uvicorn
each worker process gets its own singleton, which is what we want.
"""

import logging
import threading
from typing import Any, Optional

logger = logging.getLogger("infrastructure.model_cache_manager")


class ModelCacheManager:
    """
    Singleton cache for ML model objects.
    Use get_instance() instead of the constructor.
    """

    _instance: Optional["ModelCacheManager"] = None
    _lock = threading.Lock()

    def __init__(self):
        self._cache: dict[str, Any] = {}
        self._metadata: dict[str, dict] = {}

    @classmethod
    def get_instance(cls) -> "ModelCacheManager":
        """
        Get (or create) the single cache instance.

        First check without the lock (fast path for 99.9% of calls),
        then acquire the lock and check again to avoid race conditions.
        """
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
                    logger.info("ModelCacheManager singleton created")
        return cls._instance

    def get_model(self, key: str) -> Optional[dict]:
        """Return a cached model, or None if it's not cached."""
        return self._cache.get(key)

    def set_model(self, key: str, model_bundle: dict) -> None:
        """Cache a model bundle under the given key."""
        self._cache[key] = model_bundle
        self._metadata[key] = {
            "version": model_bundle.get("version", "unknown"),
            "cached": True,
        }
        logger.info(f"Model cached: {key} (version: {self._metadata[key]['version']})")

    def invalidate(self, key: str) -> bool:
        """Remove a specific model from cache. Returns True if it was there."""
        if key in self._cache:
            del self._cache[key]
            del self._metadata[key]
            logger.info(f"Cache invalidated: {key}")
            return True
        return False

    def invalidate_all(self) -> int:
        """Clear the entire cache. Returns how many models were evicted."""
        count = len(self._cache)
        self._cache.clear()
        self._metadata.clear()
        logger.info(f"Cache cleared ({count} models)")
        return count

    def is_cached(self, key: str) -> bool:
        return key in self._cache

    @classmethod
    def reset_instance(cls) -> None:
        """
        Reset the singleton — only for tests!
        Singletons are tricky to test because state leaks between tests.
        This method gives us a clean slate.
        """
        with cls._lock:
            cls._instance = None
