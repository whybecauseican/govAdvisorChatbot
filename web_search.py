import requests
import os
import asyncio
import httpx
from dotenv import load_dotenv
from typing import List, Dict, Optional

load_dotenv()
SERPAPI_API_KEY = os.getenv("SERPAPI_API_KEY")


class WebSearchError(Exception):
    """Custom exception for web search errors"""
    pass


def search_web(query: str, location: Optional[str] = None, search_type: str = "google", num_results: int = 5, tbs: Optional[str] = None, no_cache: bool = False) -> List[Dict]:
    """
    Search the web using SerpAPI.
    
    Args:
        query: Search query string
        location: Optional location for localized search (e.g., "Philippines")
        search_type: Type of search - "google", "google_news", "google_images", etc.
        num_results: Number of results to return (default: 5)
        tbs: Optional time-based search filter (e.g., "qdr:d" for past day, "qdr:w" for past week)
        no_cache: If True, forces SerpAPI to fetch fresh results (bypasses 1-hour cache)
    
    Returns:
        List of search result dicts with keys: 'title', 'link', 'snippet', 'date', 'source'
    """
    if not SERPAPI_API_KEY:
        print("Warning: SERPAPI_API_KEY not found in .env file")
        raise WebSearchError("API key not configured")
    
    # SerpAPI endpoint
    url = "https://serpapi.com/search"
    
    # Prepare parameters
    params = {
        "api_key": SERPAPI_API_KEY,
        "q": query,
        "num": num_results,
        "gl": "ph",  # Country code for Philippines
        "hl": "en"   # Language
    }
    
    # Set engine based on search type
    if search_type == "google_news":
        params["engine"] = "google_news"
        # For Google News, add time-based search filter for recent results
        # Default to past week if not specified
        if tbs:
            params["tbs"] = tbs
        else:
            params["tbs"] = "qdr:w"  # Past week for fresh news
        # Force fresh results for news searches (bypass SerpAPI's 1-hour cache)
        if no_cache:
            params["no_cache"] = "true"
    elif search_type == "google_images":
        params["engine"] = "google_images"
    else:
        params["engine"] = "google"
        # Allow no_cache for regular searches too if requested
        if no_cache:
            params["no_cache"] = "true"
    
    # Add location if provided
    if location:
        params["location"] = location
    
    try:
        response = requests.get(url, params=params, timeout=15)
        response.raise_for_status()
        
        data = response.json()
        
        # Check search_metadata.status for API-level errors
        search_metadata = data.get("search_metadata", {})
        status = search_metadata.get("status", "").lower()
        
        if status == "error":
            error_msg = search_metadata.get("error", "Unknown error from SerpAPI")
            print(f"SerpAPI error: {error_msg}")
            raise WebSearchError(f"SerpAPI error: {error_msg}")
        
        # Parse SerpAPI response format
        results = []
        
        # Check for news results first (when engine=google_news)
        if "news_results" in data and data["news_results"]:
            # Google News results
            for item in data["news_results"][:num_results]:
                result = {
                    "title": item.get("title", ""),
                    "link": item.get("link", ""),
                    "snippet": item.get("snippet", item.get("description", "")),
                    "source": item.get("source", ""),
                    "date": item.get("date", "")
                }
                results.append(result)
        
        # Check for regular organic results
        elif "organic_results" in data and data["organic_results"]:
            # Google search results
            for item in data["organic_results"][:num_results]:
                result = {
                    "title": item.get("title", ""),
                    "link": item.get("link", ""),
                    "snippet": item.get("snippet", item.get("description", ""))
                }
                results.append(result)
        
        # Check for images (when engine=google_images)
        elif "images_results" in data and data["images_results"]:
            # Image search results
            for item in data["images_results"][:num_results]:
                result = {
                    "title": item.get("title", ""),
                    "link": item.get("link", ""),
                    "snippet": item.get("source", ""),
                    "thumbnail": item.get("thumbnail", "")
                }
                results.append(result)
        
        return results
    
    except requests.exceptions.HTTPError as e:
        # Print more details for debugging
        print(f"Web search HTTP error: {e}")
        if hasattr(e.response, 'text'):
            print(f"Response: {e.response.text[:200]}")
        # Raise custom exception for actual errors (not just no results)
        raise WebSearchError(f"HTTP error: {e}") from e
    except requests.exceptions.RequestException as e:
        print(f"Web search error: {e}")
        # Raise custom exception for connection/request errors
        raise WebSearchError(f"Request error: {e}") from e
    except KeyError as e:
        print(f"Error parsing SerpAPI response: {e}")
        if 'data' in locals():
            print(f"Response keys: {list(data.keys()) if isinstance(data, dict) else 'Not a dict'}")
            print(f"Response data (first 500 chars): {str(data)[:500]}")
        # Raise custom exception for parsing errors
        raise WebSearchError(f"Response parsing error: {e}") from e
    except Exception as e:
        print(f"Unexpected error in web search: {e}")
        import traceback
        traceback.print_exc()
        # Raise custom exception for unexpected errors
        raise WebSearchError(f"Unexpected error: {e}") from e


def format_web_results_for_llm(results: List[Dict]) -> str:
    """
    Format web search results for LLM context.
    
    Args:
        results: List of search result dicts
    
    Returns:
        Formatted string for LLM
    """
    if not results:
        return "=== WEB SEARCH RESULTS ===\nNo results found.\n=== END WEB SEARCH RESULTS ===\n"
    
    formatted = "=== WEB SEARCH RESULTS ===\n\n"
    
    for i, result in enumerate(results, 1):
        title = result.get("title", "No title")
        link = result.get("link", "No link")
        snippet = result.get("snippet", result.get("description", "No description"))
        source = result.get("source", "")
        date = result.get("date", "")
        
        formatted += f"[{i}] {title}\n"
        formatted += f"    Link: {link}\n"
        if snippet:
            formatted += f"    Summary: {snippet}\n"
        if source:
            formatted += f"    Source: {source}\n"
        if date:
            formatted += f"    Date: {date}\n"
        formatted += "\n"
    
    formatted += "=== END WEB SEARCH RESULTS ===\n"
    
    return formatted


def should_perform_web_search(user_input: str, mode: Optional[str] = None) -> bool:
    """
    Determine if web search is needed based on user input and mode.
    
    Args:
        user_input: User's message
        mode: Detected mode (sentiment, policy, draft, governance_qa)
    
    Returns:
        Boolean indicating if search should be performed
    """
    user_lower = user_input.lower().strip()
    
    # Skip web search for very short or simple messages (greetings, acknowledgments)
    simple_messages = [
        'ok', 'okay', 'thanks', 'thank you', 'salamat', 'sige', 'ok lang',
        'yes', 'no', 'yep', 'nope', 'sure', 'alright', 'got it',
        'hi', 'hello', 'hey', 'kamusta', 'kumusta', 'good morning',
        'good afternoon', 'good evening', 'good night', 'bye', 'goodbye'
    ]
    
    # Check if it's a simple message (exact match or very short)
    if user_lower in simple_messages or (len(user_lower.split()) <= 2 and user_lower in simple_messages):
        return False
    
    # Keywords that suggest need for current information
    search_keywords = [
        'latest', 'recent', 'current', 'trending', 'news', 'update',
        'now', 'today', 'this week', 'this month', 'happening',
        'what is', 'what are', 'how many', 'how much', 'when did',
        'traffic', 'weather', 'event', 'announcement', 'viral',
        'masasabi', 'ano ang', 'ano masasabi', 'kumusta ang', 'paano ang'
    ]
    
    # Personal information queries about public officials (publicly available info)
    personal_info_keywords = [
        'kaarawan', 'birthday', 'kapanganakan', 'when is my birthday',
        'kelan ang kaarawan', 'ano ang edad ko', 'how old am i', 'ilan taon ako',
        'ano ang background ko', 'what is my background', 'sino ako', 'who am i',
        'ano ang educational background ko', 'what is my education',
        'saan ako nag-aral', 'where did i study', 'ano ang degree ko',
        'ano ang achievements ko', 'what are my achievements',
        'ano ang accomplishments ko', 'what are my accomplishments'
    ]
    
    # Check for personal information queries (public info about officials)
    is_personal_info_query = any(keyword in user_lower for keyword in personal_info_keywords)
    if is_personal_info_query:
        return True
    
    # For sentiment mode, only search if query has actual content/questions
    if mode == "sentiment":
        # Check if it's a real question or has search keywords
        has_search_keywords = any(keyword in user_lower for keyword in search_keywords)
        # Check if it's a question (contains question words or ends with ?)
        is_question = any(qword in user_lower for qword in ['ano', 'what', 'how', 'when', 'where', 'why', 'who', 'kumusta', 'paano']) or user_input.strip().endswith('?')
        # Check if it mentions specific topics/issues
        has_topic = len(user_lower.split()) > 3  # More than just "okay thanks"
        
        # Only search if it's a real query with content
        return has_search_keywords or (is_question and has_topic)
    
    # Check for search keywords
    needs_search = any(keyword in user_lower for keyword in search_keywords)
    
    return needs_search


def search_google_news(query: str, location: Optional[str] = None, num_results: int = 5, tbs: Optional[str] = None, no_cache: bool = False) -> List[Dict]:
    """
    Search Google News using SerpAPI (convenience function).
    
    Args:
        query: Search query
        location: Optional location filter
        num_results: Number of results
        tbs: Optional time-based search filter (e.g., "qdr:d" for past day, "qdr:w" for past week)
              Defaults to "qdr:w" (past week) for fresh news
        no_cache: If True, forces fresh results (bypasses SerpAPI's 1-hour cache)
    
    Returns:
        List of news result dicts
    """
    return search_web(query, location=location, search_type="google_news", num_results=num_results, tbs=tbs, no_cache=no_cache)


# ===== ASYNC VERSIONS FOR FASTER PARALLEL REQUESTS =====

async def search_web_async(query: str, location: Optional[str] = None, search_type: str = "google", num_results: int = 5, tbs: Optional[str] = None, no_cache: bool = False) -> List[Dict]:
    """
    Async version of search_web using httpx for faster parallel requests.
    
    Args:
        query: Search query string
        location: Optional location for localized search (e.g., "Philippines")
        search_type: Type of search - "google", "google_news", "google_images", etc.
        num_results: Number of results to return (default: 5)
        tbs: Optional time-based search filter (e.g., "qdr:d" for past day, "qdr:w" for past week)
        no_cache: If True, forces SerpAPI to fetch fresh results (bypasses 1-hour cache)
    
    Returns:
        List of search result dicts with keys: 'title', 'link', 'snippet', 'date', 'source'
    """
    if not SERPAPI_API_KEY:
        print("Warning: SERPAPI_API_KEY not found in .env file")
        raise WebSearchError("API key not configured")
    
    # SerpAPI endpoint
    url = "https://serpapi.com/search"
    
    # Prepare parameters
    params = {
        "api_key": SERPAPI_API_KEY,
        "q": query,
        "num": num_results,
        "gl": "ph",  # Country code for Philippines
        "hl": "en"   # Language
    }
    
    # Set engine based on search type
    if search_type == "google_news":
        params["engine"] = "google_news"
        if tbs:
            params["tbs"] = tbs
        else:
            params["tbs"] = "qdr:w"  # Past week for fresh news
        if no_cache:
            params["no_cache"] = "true"
    elif search_type == "google_images":
        params["engine"] = "google_images"
    else:
        params["engine"] = "google"
        if no_cache:
            params["no_cache"] = "true"
    
    # Add location if provided
    if location:
        params["location"] = location
    
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            data = response.json()
        
        # Check search_metadata.status for API-level errors
        search_metadata = data.get("search_metadata", {})
        status = search_metadata.get("status", "").lower()
        
        if status == "error":
            error_msg = search_metadata.get("error", "Unknown error from SerpAPI")
            print(f"SerpAPI error: {error_msg}")
            raise WebSearchError(f"SerpAPI error: {error_msg}")
        
        # Parse SerpAPI response format
        results = []
        
        # Check for news results first (when engine=google_news)
        if "news_results" in data and data["news_results"]:
            # Google News results
            for item in data["news_results"][:num_results]:
                result = {
                    "title": item.get("title", ""),
                    "link": item.get("link", ""),
                    "snippet": item.get("snippet", item.get("description", "")),
                    "source": item.get("source", ""),
                    "date": item.get("date", "")
                }
                results.append(result)
        
        # Check for regular organic results
        elif "organic_results" in data and data["organic_results"]:
            # Google search results
            for item in data["organic_results"][:num_results]:
                result = {
                    "title": item.get("title", ""),
                    "link": item.get("link", ""),
                    "snippet": item.get("snippet", item.get("description", ""))
                }
                results.append(result)
        
        # Check for images (when engine=google_images)
        elif "images_results" in data and data["images_results"]:
            # Image search results
            for item in data["images_results"][:num_results]:
                result = {
                    "title": item.get("title", ""),
                    "link": item.get("link", ""),
                    "snippet": item.get("source", ""),
                    "thumbnail": item.get("thumbnail", "")
                }
                results.append(result)
        
        return results
    
    except httpx.HTTPError as e:
        print(f"Web search HTTP error: {e}")
        raise WebSearchError(f"HTTP error: {e}") from e
    except httpx.RequestError as e:
        print(f"Web search request error: {e}")
        raise WebSearchError(f"Request error: {e}") from e
    except KeyError as e:
        print(f"Error parsing SerpAPI response: {e}")
        if 'data' in locals():
            print(f"Response keys: {list(data.keys()) if isinstance(data, dict) else 'Not a dict'}")
        raise WebSearchError(f"Response parsing error: {e}") from e
    except Exception as e:
        print(f"Unexpected error in async web search: {e}")
        import traceback
        traceback.print_exc()
        raise WebSearchError(f"Unexpected error: {e}") from e


async def search_google_news_async(query: str, location: Optional[str] = None, num_results: int = 5, tbs: Optional[str] = None, no_cache: bool = False) -> List[Dict]:
    """
    Async version of search_google_news using httpx.
    
    Args:
        query: Search query
        location: Optional location filter
        num_results: Number of results
        tbs: Optional time-based search filter (e.g., "qdr:d" for past day, "qdr:w" for past week)
              Defaults to "qdr:w" (past week) for fresh news
        no_cache: If True, forces fresh results (bypasses SerpAPI's 1-hour cache)
    
    Returns:
        List of news result dicts
    """
    return await search_web_async(query, location=location, search_type="google_news", num_results=num_results, tbs=tbs, no_cache=no_cache)


async def search_multiple_queries_async(queries: List[str], location: Optional[str] = None, search_type: str = "google", num_results: int = 5) -> Dict[str, List[Dict]]:
    """
    Perform multiple web searches in parallel for faster response times.
    
    Args:
        queries: List of search query strings
        location: Optional location for localized search
        search_type: Type of search - "google", "google_news", "google_images", etc.
        num_results: Number of results per query
    
    Returns:
        Dict mapping query to list of results: {query: [results]}
    """
    tasks = [
        search_web_async(query, location=location, search_type=search_type, num_results=num_results)
        for query in queries
    ]
    
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    # Map results back to queries, handling errors
    query_results = {}
    for query, result in zip(queries, results):
        if isinstance(result, Exception):
            print(f"Error searching for '{query}': {result}")
            query_results[query] = []
        else:
            query_results[query] = result
    
    return query_results

