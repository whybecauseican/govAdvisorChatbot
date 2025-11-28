# Performance Improvements Summary

This document describes the performance improvements implemented based on ChatGPT's suggestions to make the chatbot faster and more efficient, especially when using web search.

## 🚀 Improvements Implemented

### 1. **TTL Cache Utility** (`cache_utils.py`)
- Created a general-purpose TTL (Time-To-Live) cache utility
- Thread-safe implementation using locks
- Simple API: `get()`, `set()`, `delete()`, `clear()`, `cleanup_expired()`
- Can be used for caching API results, web searches, and other data

**Usage Example:**
```python
from cache_utils import TTLCache

# Create cache with 60-second TTL
cache = TTLCache(ttl_seconds=60)

# Store data
cache.set("key1", {"data": "value"})

# Retrieve data (returns None if expired)
result = cache.get("key1")
```

### 2. **Async Web Search Support** (`web_search.py`)
- Added async versions of web search functions using `httpx`
- New functions: `search_web_async()`, `search_google_news_async()`
- Added `search_multiple_queries_async()` for parallel searches
- Maintains backward compatibility with synchronous functions

**Usage Example:**
```python
from web_search import search_web_async, search_multiple_queries_async
import asyncio

# Single async search
results = await search_web_async("query here")

# Multiple parallel searches
queries = ["query1", "query2", "query3"]
results_dict = await search_multiple_queries_async(queries)
```

### 3. **Enhanced Mode Classifier** (`mode_classifier.py`)
- Added async support for faster parallel processing
- Improved confidence scoring with stricter thresholds
- Better system prompt for more accurate classifications
- Automatic fallback to sync version when needed

**Usage:**
- Existing `llmClassifyMode()` automatically uses async when possible
- New `llmClassifyMode_async()` for direct async calls

### 4. **Async Support in Web Search Queue** (`web_search_queue.py`)
- Updated `queued_search_web()` and `queued_search_google_news()` to support async
- Added `use_async` parameter (default: False for backward compatibility)
- Automatic fallback to sync if async is not available
- Integrated with existing rate limiting and caching

**Usage:**
```python
from web_search_queue import queued_search_web

# Use async for faster response
results = queued_search_web(
    query="search query",
    use_async=True  # Enable async
)
```

### 5. **Updated App.py**
- Modified web search calls to use async by default
- Faster response times when web search is needed
- Maintains all existing functionality

## 📦 New Dependencies

Added to `requirements.txt`:
- `httpx` - For async HTTP requests

Install with:
```bash
pip install -r requirements.txt
```

## 🎯 Performance Benefits

1. **Faster Web Searches**: Async requests allow parallel processing, reducing wait time
2. **Better Caching**: TTL cache utility provides reusable caching across the application
3. **Improved Classification**: Enhanced mode classifier with better confidence scoring
4. **Backward Compatible**: All changes maintain backward compatibility with existing code

## 🔧 Configuration Options

### Enable TTLCache in Web Search Queue

```python
from web_search_queue import enable_ttl_cache, disable_ttl_cache

# Enable TTLCache (uses single TTL for all entries)
enable_ttl_cache(ttl_seconds=3600)  # 1 hour

# Disable and use legacy cache (supports per-entry TTL)
disable_ttl_cache()
```

### Adjust Rate Limiting

```python
from web_search_queue import set_rate_limit

# Set max 3 concurrent requests, 0.3s minimum interval
set_rate_limit(concurrency=3, min_interval=0.3)
```

## 📝 Notes

- Async functions automatically fall back to sync if no event loop is available
- All existing code continues to work without changes
- The improvements are opt-in via `use_async=True` parameter
- Caching is enabled by default to reduce API calls

## 🐛 Troubleshooting

If you encounter issues with async:
1. Ensure `httpx` is installed: `pip install httpx`
2. Check that you're using Python 3.7+ (required for asyncio)
3. Async will automatically fall back to sync if there are issues

## 🔮 Future Enhancements

Potential future improvements:
- Full async Flask support (requires Flask 2.0+ or FastAPI migration)
- More granular caching strategies
- Parallel mode classification and web search
- Connection pooling for HTTP requests

