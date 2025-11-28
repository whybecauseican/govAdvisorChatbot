"""
General TTL Cache Utility
A simple, reusable time-to-live cache for storing API results, web searches, and other data.
"""

import time
from typing import Any, Dict, Optional
import threading


class TTLCache:
    """
    Simple TTL (Time-To-Live) cache for storing key-value pairs with expiration.
    
    Thread-safe implementation using locks for concurrent access.
    
    Example:
        cache = TTLCache(ttl_seconds=60)
        cache.set("key1", {"data": "value"})
        result = cache.get("key1")  # Returns data if not expired
    """
    
    def __init__(self, ttl_seconds: int = 60):
        """
        Initialize TTL cache.
        
        Args:
            ttl_seconds: Time-to-live in seconds (default: 60)
        """
        self.ttl = ttl_seconds
        self._store: Dict[str, Any] = {}
        self._expiry: Dict[str, float] = {}
        self._lock = threading.Lock()
    
    def get(self, key: str) -> Optional[Any]:
        """
        Get value from cache if it exists and hasn't expired.
        
        Args:
            key: Cache key
        
        Returns:
            Cached value if exists and not expired, None otherwise
        """
        now = time.time()
        with self._lock:
            if key in self._store and self._expiry.get(key, 0) > now:
                return self._store[key]
            # Expired or doesn't exist - clean up
            if key in self._store:
                self._store.pop(key, None)
                self._expiry.pop(key, None)
        return None
    
    def set(self, key: str, value: Any):
        """
        Store value in cache with TTL expiration.
        
        Args:
            key: Cache key
            value: Value to cache
        """
        now = time.time()
        with self._lock:
            self._store[key] = value
            self._expiry[key] = now + self.ttl
    
    def delete(self, key: str):
        """
        Delete a key from cache.
        
        Args:
            key: Cache key to delete
        """
        with self._lock:
            self._store.pop(key, None)
            self._expiry.pop(key, None)
    
    def clear(self):
        """Clear all cached entries."""
        with self._lock:
            self._store.clear()
            self._expiry.clear()
    
    def cleanup_expired(self):
        """
        Remove all expired entries from cache.
        Useful for periodic maintenance to free memory.
        """
        now = time.time()
        with self._lock:
            expired_keys = [
                key for key, expiry_time in self._expiry.items()
                if expiry_time <= now
            ]
            for key in expired_keys:
                self._store.pop(key, None)
                self._expiry.pop(key, None)
        return len(expired_keys)
    
    def size(self) -> int:
        """Get number of cached entries (including expired ones)."""
        with self._lock:
            return len(self._store)
    
    def stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.
        
        Returns:
            Dict with cache statistics
        """
        now = time.time()
        with self._lock:
            total = len(self._store)
            valid = sum(1 for expiry in self._expiry.values() if expiry > now)
            expired = total - valid
        
        return {
            "total_entries": total,
            "valid_entries": valid,
            "expired_entries": expired,
            "ttl_seconds": self.ttl
        }

