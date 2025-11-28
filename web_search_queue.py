"""
Web Search Queue Manager
- Rate limiting using p-limit
- Request caching to avoid duplicate searches
- Retry logic with exponential backoff
- Prevents API overload and DDOS
"""

import time
import hashlib
import json
import re
from typing import List, Dict, Optional, Callable
from functools import wraps
from datetime import datetime, timedelta
import threading
from cache_utils import TTLCache

# Simple rate limiter using threading (no external dependencies)
class RateLimiter:
    """Simple rate limiter using threading.Semaphore and time-based throttling"""
    def __init__(self, concurrency: int = 2, min_interval: float = 0.5):
        self.semaphore = threading.Semaphore(concurrency)
        self.lock = threading.Lock()
        self.last_request_time = 0
        self.min_interval = min_interval
        
    def __call__(self, func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Throttle: ensure minimum interval between requests
            with self.lock:
                current_time = time.time()
                time_since_last = current_time - self.last_request_time
                if time_since_last < self.min_interval:
                    sleep_time = self.min_interval - time_since_last
                    time.sleep(sleep_time)
                self.last_request_time = time.time()
            
            # Limit concurrency
            with self.semaphore:
                return func(*args, **kwargs)
        return wrapper


# Global rate limiter: max 2 concurrent requests, min 500ms between requests
# Adjust based on your SerpAPI limits
RATE_LIMITER = RateLimiter(concurrency=2, min_interval=0.5)

# Request cache: stores recent searches to avoid duplicates
# Format: {cache_key: {"results": [...], "timestamp": float, "ttl": int, "label": str}}
_search_cache: Dict[str, Dict] = {}
_cache_lock = threading.Lock()

# Optionally use TTLCache for simpler caching (can be enabled via config)
_use_ttl_cache = False
_ttl_cache_instance: Optional[TTLCache] = None

# Default TTLs (in seconds)
SECONDS_IN_HOUR = 3600
SECONDS_IN_DAY = SECONDS_IN_HOUR * 24
CACHE_TTL_DEFAULT = SECONDS_IN_DAY  # 24 hours minimum
CACHE_TTL_RULES = {
    "news": SECONDS_IN_HOUR * 2,          # 2 hours for fresh news
    "sentiment": SECONDS_IN_HOUR * 2,     # 2 hours for sentiment (uses news)
    "policy": SECONDS_IN_DAY * 7,         # 7 days
    "governance": SECONDS_IN_DAY * 30     # 30 days
}


def _normalize_for_cache(text: str) -> str:
    """Normalize text for cache keys (lowercase, alphanumeric + underscores)."""
    if not text:
        return "general"
    normalized = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return normalized or "general"


def _generate_cache_key(category: str, search_type: str, num_results: int, location: Optional[str]) -> str:
    """Generate cache key from category and search parameters."""
    key_string = f"{category}|{search_type}|{num_results}|{location or ''}"
    return hashlib.md5(key_string.encode()).hexdigest()


def _get_cached_result(cache_key: str) -> Optional[List[Dict]]:
    """Get cached search result if still valid."""
    # Use TTLCache if enabled
    if _use_ttl_cache and _ttl_cache_instance:
        result = _ttl_cache_instance.get(cache_key)
        if result:
            print(f"[CACHE HIT] Using TTLCache result for key: {cache_key[:20]}...")
            return result
        return None
    
    # Use legacy cache implementation
    with _cache_lock:
        if cache_key in _search_cache:
            entry = _search_cache[cache_key]
            results = entry["results"]
            timestamp = entry["timestamp"]
            ttl = entry["ttl"]
            label = entry["label"]
            # Check if cache is still valid
            if time.time() - timestamp < ttl:
                print(f"[CACHE HIT] Using cached result for {label}")
                return results
            else:
                # Remove expired cache
                del _search_cache[cache_key]
    return None


def _set_cached_result(cache_key: str, results: List[Dict], ttl: int, label: str):
    """Store search result in cache."""
    # Use TTLCache if enabled
    if _use_ttl_cache and _ttl_cache_instance:
        # Create a new TTLCache with the specific TTL for this entry
        # Note: TTLCache uses a single TTL for all entries, so we use the minimum TTL
        # For per-entry TTL, we still use the legacy cache
        if ttl <= _ttl_cache_instance.ttl:
            _ttl_cache_instance.set(cache_key, results)
            return
    
    # Use legacy cache implementation for per-entry TTL support
    with _cache_lock:
        _search_cache[cache_key] = {
            "results": results,
            "timestamp": time.time(),
            "ttl": ttl,
            "label": label
        }
        # Clean up old cache entries (keep last 100)
        if len(_search_cache) > 100:
            # Remove oldest entries
            sorted_cache = sorted(_search_cache.items(), key=lambda x: x[1]["timestamp"])
            for key, _ in sorted_cache[:-100]:
                del _search_cache[key]


def _resolve_cache_ttl(category: Optional[str], override_ttl: Optional[int]) -> int:
    """Determine TTL based on category prefix or override."""
    if override_ttl:
        return max(override_ttl, CACHE_TTL_DEFAULT)
    if category:
        prefix = category.split(":", 1)[0]
        if prefix in CACHE_TTL_RULES:
            return max(CACHE_TTL_RULES[prefix], CACHE_TTL_DEFAULT)
    return CACHE_TTL_DEFAULT


def build_cache_category(
    mode: Optional[str],
    query: str,
    topic: Optional[str] = None,
    prefix: Optional[str] = None
) -> str:
    """
    Build a cache category string (e.g., "news:traffic_quezon_city").
    
    Args:
        mode: Conversation mode (sentiment, policy, draft, governance_qa, etc.)
        query: Original search query
        topic: Optional custom topic string to improve cache hits
        prefix: Optional explicit prefix override ("news", "policy", "governance")
    
    Returns:
        str: Cache category string
    """
    mode_prefix_map = {
        "sentiment": "news",
        "draft": "news",
        "policy": "policy",
        "governance_qa": "governance"
    }
    resolved_prefix = prefix or mode_prefix_map.get((mode or "").lower(), "governance")
    normalized_body = _normalize_for_cache(topic or query)
    return f"{resolved_prefix}:{normalized_body}"


def _default_category_for_search(search_type: str, query: str) -> str:
    """Fallback category builder when caller does not provide one."""
    prefix = "news" if search_type == "google_news" else "governance"
    normalized_body = _normalize_for_cache(query)
    return f"{prefix}:{normalized_body}"


def _retry_with_backoff(func: Callable, max_retries: int = 3, base_delay: float = 1.0):
    """
    Retry function with exponential backoff.
    
    Args:
        func: Function to retry
        max_retries: Maximum number of retry attempts
        base_delay: Base delay in seconds (doubles each retry)
    
    Returns:
        Function result or None if all retries fail
    """
    for attempt in range(max_retries):
        try:
            return func()
        except Exception as e:
            if attempt == max_retries - 1:
                # Last attempt failed
                print(f"[RETRY] All {max_retries} attempts failed: {e}")
                raise
            else:
                # Calculate delay with exponential backoff
                delay = base_delay * (2 ** attempt)
                print(f"[RETRY] Attempt {attempt + 1}/{max_retries} failed: {e}. Retrying in {delay}s...")
                time.sleep(delay)
    return None


@RATE_LIMITER
def queued_search_web(
    query: str,
    location: Optional[str] = None,
    search_type: str = "google",
    num_results: int = 5,
    cache_category: Optional[str] = None,
    cache_ttl: Optional[int] = None,
    use_cache: bool = True,
    max_retries: int = 3,
    tbs: Optional[str] = None,
    no_cache: bool = False,
    use_async: bool = False
) -> List[Dict]:
    """
    Rate-limited and cached web search.
    
    This is a wrapper around the original search_web function that adds:
    - Rate limiting (prevents API overload)
    - Caching with long-lived TTLs (avoids duplicate searches)
    - Retry logic (handles transient failures)
    
    Args:
        query: Search query string
        location: Optional location for localized search
        search_type: Type of search - "google", "google_news", "google_images"
        num_results: Number of results to return
        cache_category: Optional cache category label (e.g., "news:traffic_quezon_city")
        cache_ttl: Optional TTL override in seconds
        use_cache: Whether to use cached results (default: True)
        max_retries: Maximum retry attempts on failure
        tbs: Optional time-based search filter (e.g., "qdr:d" for past day, "qdr:w" for past week)
        no_cache: If True, forces SerpAPI to fetch fresh results (bypasses SerpAPI's 1-hour cache)
    
    Returns:
        List of search result dicts
    """
    # Import here to avoid circular imports
    from web_search import search_web as _original_search_web, search_web_async as _original_search_web_async
    import asyncio
    
    # Determine cache category / TTL
    resolved_category = cache_category or _default_category_for_search(search_type, query)
    resolved_ttl = _resolve_cache_ttl(resolved_category, cache_ttl)
    
    # Generate cache key (include tbs and no_cache in cache key)
    cache_key = _generate_cache_key(resolved_category, search_type, num_results, location)
    if tbs:
        cache_key += f":tbs_{tbs}"
    if no_cache:
        cache_key += ":nocache"
    
    # Check cache first (but skip if no_cache is True)
    if use_cache and not no_cache:
        cached_result = _get_cached_result(cache_key)
        if cached_result is not None:
            return cached_result
    
    # Perform search with retry logic (async or sync)
    if use_async:
        # Use async version for faster parallel requests
        async def _do_search_async():
            return await _original_search_web_async(
                query=query,
                location=location,
                search_type=search_type,
                num_results=num_results,
                tbs=tbs,
                no_cache=no_cache
            )
        
        try:
            # Run async search
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    # If loop is running, we need to use a different approach
                    # For now, fall back to sync
                    results = _retry_with_backoff(
                        lambda: _original_search_web(
                            query=query,
                            location=location,
                            search_type=search_type,
                            num_results=num_results,
                            tbs=tbs,
                            no_cache=no_cache
                        ),
                        max_retries=max_retries
                    )
                else:
                    results = loop.run_until_complete(_do_search_async())
            except RuntimeError:
                # No event loop, create new one
                results = asyncio.run(_do_search_async())
            
            # Cache successful results
            if use_cache and results:
                _set_cached_result(cache_key, results, resolved_ttl, resolved_category)
            
            return results if results else []
        except Exception as e:
            print(f"[QUEUE] Async search failed after retries: {e}")
            raise
    else:
        # Use sync version
        def _do_search():
            return _original_search_web(
                query=query,
                location=location,
                search_type=search_type,
                num_results=num_results,
                tbs=tbs,
                no_cache=no_cache
            )
        
        try:
            results = _retry_with_backoff(_do_search, max_retries=max_retries)
            
            # Cache successful results
            if use_cache and results:
                _set_cached_result(cache_key, results, resolved_ttl, resolved_category)
            
            return results if results else []
        except Exception as e:
            # Log error for debugging
            print(f"[QUEUE] Search failed after retries: {e}")
            # Re-raise exception so caller can handle it with user-friendly message
            # This allows app.py to catch and show proper error message to users
            raise


@RATE_LIMITER
def queued_search_google_news(
    query: str,
    location: Optional[str] = None,
    num_results: int = 5,
    cache_category: Optional[str] = None,
    cache_ttl: Optional[int] = None,
    use_cache: bool = True,
    max_retries: int = 3,
    tbs: Optional[str] = "qdr:w",  # Default to past week for fresh news
    no_cache: bool = True,  # Default to True for news to get freshest results
    use_async: bool = False
) -> List[Dict]:
    """
    Rate-limited and cached Google News search.
    
    Args:
        query: Search query string
        location: Optional location filter
        num_results: Number of results
        cache_category: Optional cache category label
        cache_ttl: Optional TTL override
        use_cache: Whether to use cached results (local cache, not SerpAPI cache)
        max_retries: Maximum retry attempts
        tbs: Time-based search filter (default: "qdr:w" for past week)
             Options: "qdr:d" (past day), "qdr:w" (past week), "qdr:m" (past month)
        no_cache: If True, forces SerpAPI to fetch fresh results (bypasses SerpAPI's 1-hour cache)
                  Default is True for news searches to ensure freshness
        use_async: If True, use async version for faster parallel requests
    
    Returns:
        List of news result dicts
    """
    return queued_search_web(
        query=query,
        location=location,
        search_type="google_news",
        num_results=num_results,
        cache_category=cache_category,
        cache_ttl=cache_ttl,
        use_cache=use_cache,
        max_retries=max_retries,
        tbs=tbs,
        no_cache=no_cache,
        use_async=use_async
    )


def clear_cache():
    """Clear the search cache (useful for testing or forced refresh)."""
    global _search_cache
    with _cache_lock:
        _search_cache.clear()
    print("[CACHE] Cache cleared")


def get_cache_stats() -> Dict:
    """Get cache statistics for monitoring."""
    with _cache_lock:
        total_entries = len(_search_cache)
        valid_entries = 0
        expired_entries = 0
        category_counts: Dict[str, int] = {}
        now = time.time()
        expired_keys = []
        for key, entry in _search_cache.items():
            age = now - entry["timestamp"]
            ttl = entry["ttl"]
            label = entry["label"]
            if age < ttl:
                valid_entries += 1
                prefix = label.split(":", 1)[0]
                category_counts[prefix] = category_counts.get(prefix, 0) + 1
            else:
                expired_entries += 1
                expired_keys.append(key)
        # Cleanup expired entries opportunistically
        for key in expired_keys:
            del _search_cache[key]
    
    return {
        "total_entries": total_entries,
        "valid_entries": valid_entries,
        "expired_entries": expired_entries,
        "default_ttl_seconds": CACHE_TTL_DEFAULT,
        "category_counts": category_counts
    }


# Configuration functions
def set_rate_limit(concurrency: int = 2, min_interval: float = 0.5):
    """
    Configure rate limiter settings.
    
    Args:
        concurrency: Maximum concurrent requests (default: 2)
        min_interval: Minimum seconds between requests (default: 0.5)
    """
    global RATE_LIMITER
    RATE_LIMITER = RateLimiter(concurrency=concurrency, min_interval=min_interval)
    print(f"[QUEUE] Rate limit set: {concurrency} concurrent, {min_interval}s interval")


def set_cache_ttl(seconds: int):
    """
    Set default cache TTL (time-to-live) in seconds.
    
    Args:
        seconds: Default TTL in seconds (minimum enforced)
    """
    global CACHE_TTL_DEFAULT
    CACHE_TTL_DEFAULT = max(seconds, SECONDS_IN_DAY)  # enforce 24h minimum
    print(f"[CACHE] Default TTL set to {CACHE_TTL_DEFAULT} seconds")


def enable_ttl_cache(ttl_seconds: int = None):
    """
    Enable the new TTLCache utility for simpler caching.
    This provides a cleaner API but uses a single TTL for all entries.
    
    Args:
        ttl_seconds: TTL in seconds (defaults to CACHE_TTL_DEFAULT)
    """
    global _use_ttl_cache, _ttl_cache_instance, CACHE_TTL_DEFAULT
    ttl = ttl_seconds or CACHE_TTL_DEFAULT
    _ttl_cache_instance = TTLCache(ttl_seconds=ttl)
    _use_ttl_cache = True
    print(f"[CACHE] TTLCache enabled with {ttl} seconds TTL")


def disable_ttl_cache():
    """Disable TTLCache and use legacy cache implementation."""
    global _use_ttl_cache, _ttl_cache_instance
    _use_ttl_cache = False
    _ttl_cache_instance = None
    print("[CACHE] TTLCache disabled, using legacy cache")

