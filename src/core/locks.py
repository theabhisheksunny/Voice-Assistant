"""
Resource Lock Manager - provides thread-safe access constraints for critical system resources.
"""
import time
import logging
import threading

logger = logging.getLogger(__name__)


class ResourceLock:
    def __init__(self, name: str):
        self.name = name
        self.lock = threading.Lock()
        self.owner = None
        self.acquired_at = 0

    def acquire(self, owner: str, timeout: float = 5.0) -> bool:
        """Attempts to acquire the lock with a given timeout."""
        start_time = time.time()
        while time.time() - start_time < timeout:
            if self.lock.acquire(blocking=False):
                self.owner = owner
                self.acquired_at = time.time()
                logger.info(f"Lock acquired for resource '{self.name}' by '{owner}'")
                return True
            time.sleep(0.05)
        logger.warning(f"Lock acquisition timeout for resource '{self.name}' requested by '{owner}'")
        return False

    def release(self, owner: str) -> bool:
        """Releases the lock if owned by the caller."""
        if self.owner == owner:
            self.owner = None
            self.acquired_at = 0
            try:
                self.lock.release()
                logger.info(f"Lock released for resource '{self.name}' by '{owner}'")
                return True
            except RuntimeError:
                logger.error(f"Lock release failed for resource '{self.name}' (RuntimeError)")
                return False
        logger.warning(f"Unlock attempt on '{self.name}' failed: caller '{owner}' is not the lock owner ('{self.owner}')")
        return False


class ResourceLockManager:
    def __init__(self):
        self._locks = {}
        self._meta_lock = threading.RLock()

    def acquire_lock(self, resource_name: str, owner: str, timeout: float = 5.0) -> bool:
        """Acquires a resource lock thread-safely."""
        with self._meta_lock:
            if resource_name not in self._locks:
                self._locks[resource_name] = ResourceLock(resource_name)
            lock = self._locks[resource_name]
        return lock.acquire(owner, timeout)

    def release_lock(self, resource_name: str, owner: str) -> bool:
        """Releases a resource lock thread-safely."""
        with self._meta_lock:
            lock = self._locks.get(resource_name)
            if not lock:
                logger.warning(f"Attempted to release non-existent lock on resource '{resource_name}'")
                return False
        return lock.release(owner)

    def is_locked(self, resource_name: str) -> bool:
        """Checks if a resource is currently locked."""
        with self._meta_lock:
            lock = self._locks.get(resource_name)
            if not lock:
                return False
            return lock.lock.locked()
