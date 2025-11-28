from typing import List, Dict, Optional
from datetime import datetime, timedelta
import re


def _parse_date(date_str: str) -> Optional[datetime]:
    """
    Parse date string from various formats.
    
    Args:
        date_str: Date string in various formats
    
    Returns:
        datetime object or None if parsing fails
    """
    if not date_str:
        return None
    
    date_str = str(date_str).strip()
    
    # Try common date formats
    formats = [
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%Y-%m-%d %H:%M:%S",
    ]
    
    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt)
        except ValueError:
            continue
    
    # Try relative dates like "2 hours ago", "3 days ago"
    relative_patterns = [
        (r'(\d+)\s*hour', timedelta(hours=1)),
        (r'(\d+)\s*hr', timedelta(hours=1)),
        (r'(\d+)\s*day', timedelta(days=1)),
        (r'(\d+)\s*d', timedelta(days=1)),
        (r'(\d+)\s*week', timedelta(weeks=1)),
        (r'(\d+)\s*w', timedelta(weeks=1)),
        (r'(\d+)\s*month', timedelta(days=30)),
        (r'(\d+)\s*mo', timedelta(days=30)),
    ]
    
    for pattern, delta_unit in relative_patterns:
        match = re.search(pattern, date_str, re.IGNORECASE)
        if match:
            num = int(match.group(1))
            return datetime.now() - (delta_unit * num)
    
    return None


def _calculate_recency_score(search_results: List[Dict]) -> float:
    """
    Calculate recency score based on dates in search results.
    
    Args:
        search_results: List of search result dicts with optional 'date' field
    
    Returns:
        float: Recency score from 0.0 to 1.0
    """
    if not search_results:
        return 0.5  # Default moderate if no dates
    
    dates_found = 0
    recent_count = 0
    now = datetime.now()
    
    for result in search_results:
        date_str = result.get('date', '')
        if not date_str:
            continue
        
        parsed_date = _parse_date(date_str)
        if parsed_date:
            dates_found += 1
            # Calculate age
            age = now - parsed_date
            
            # Score based on recency
            if age <= timedelta(days=1):
                recent_count += 1  # Very recent (past day)
            elif age <= timedelta(days=7):
                recent_count += 0.7  # Recent (past week)
            elif age <= timedelta(days=30):
                recent_count += 0.4  # Somewhat recent (past month)
            # Older than 30 days doesn't add to recent count
    
    if dates_found == 0:
        return 0.5  # No dates available - neutral score
    
    # Calculate recency ratio
    recency_ratio = recent_count / dates_found
    
    # Convert to score (0.0 to 1.0)
    if recency_ratio >= 0.8:
        return 1.0  # Most results are very recent
    elif recency_ratio >= 0.5:
        return 0.8  # Majority are recent
    elif recency_ratio >= 0.3:
        return 0.6  # Some are recent
    else:
        return 0.3  # Mostly old results


def evaluate_web_result_confidence(search_results: List[Dict]) -> float:
    """
    Evaluate confidence score of web search results.
    Now includes recency factor for news results.
    
    Args:
        search_results: List of search result dicts with keys:
            - 'title': str
            - 'link': str
            - 'snippet': str (optional)
            - 'date': str (optional) - date string for recency evaluation
            - 'source': str (optional)
    
    Returns:
        float: Confidence score from 0.0 to 1.0
    """
    if not search_results or len(search_results) == 0:
        return 0.0  # No results = 0 confidence
    
    # Factor 1: Number of results (more = better, up to a point)
    num_results = len(search_results)
    if num_results == 0:
        return 0.0
    elif num_results == 1:
        results_score = 0.3  # Single result is weak
    elif num_results == 2:
        results_score = 0.5  # 2 results is moderate
    elif num_results >= 3:
        results_score = 0.8  # 3+ results is good (saturation)
    else:
        results_score = 0.2
    
    # Factor 2: Quality of snippets (content richness)
    snippet_scores = []
    for result in search_results:
        # Safely get snippet, ensuring it's always a string
        snippet = result.get('snippet') or result.get('description') or ''
        if snippet is None:
            snippet = ''
        snippet = str(snippet)  # Ensure it's a string
        
        title = result.get('title', '')
        combined_text = f"{title} {snippet}"
        
        # Check if snippet has meaningful content
        snippet_len = len(snippet)
        if snippet_len == 0:
            snippet_scores.append(0.1)  # No snippet at all
        elif snippet_len < 20:
            snippet_scores.append(0.2)  # Too short
        elif snippet_len < 50:
            snippet_scores.append(0.5)  # Short but has content
        elif snippet_len < 150:
            snippet_scores.append(0.8)  # Good length
        else:
            snippet_scores.append(1.0)  # Very detailed
    
    avg_snippet_score = sum(snippet_scores) / len(snippet_scores) if snippet_scores else 0.0
    
    # Factor 3: Recency of results (for news/search results with dates)
    recency_score = _calculate_recency_score(search_results)
    
    # Factor 4: Relevance indicators (check for keywords/context)
    # This is a simple heuristic - can be enhanced with LLM evaluation
    relevance_score = 0.7  # Default moderate relevance
    
    # Combine scores (weighted average)
    # Adjusted weights: recency now included
    confidence = (
        results_score * 0.35 +      # 35% weight on number of results
        avg_snippet_score * 0.35 +   # 35% weight on snippet quality
        recency_score * 0.15 +       # 15% weight on recency (NEW)
        relevance_score * 0.15       # 15% weight on relevance
    )
    
    return round(min(confidence, 1.0), 2)  # Cap at 1.0


def get_transparency_message(confidence: float, query: Optional[str] = None) -> Optional[str]:
    """
    Generate transparency message based on confidence score.
    
    Args:
        confidence: Confidence score (0.0 to 1.0)
        query: Original search query (optional, for context)
    
    Returns:
        Optional[str]: Transparency message or None if confidence is high
    """
    if confidence >= 0.7:
        return None  # High confidence - no warning needed
    
    elif confidence >= 0.5:
        # Moderate confidence
        return (
            "⚠️ **Paalala**: Limitado ang nakitang web results para sa query na ito. "
            "Ang sagot ko ay general guidance lang at maaaring hindi kumpleto."
        )
    
    elif confidence >= 0.3:
        # Low confidence
        return (
            "⚠️ **Mahalagang Paalala**: Limitado ang nakuhang datos mula sa web para sa tanong na ito. "
            "Ang sagot ko ay general guidance lang at maaaring hindi kumpleto o hindi napapanahon. "
            "Inirerekomenda kong mag-verify pa ng karagdagang information."
        )
    
    else:
        # Very low confidence (0.0 - 0.29)
        return (
            "⚠️ **Babala**: Walang sapat na web results na nakuha para sa tanong na ito. "
            "Hindi ko maibibigay ang tiyak na sagot na may matibay na basehan. "
            "Inirerekomenda kong maghanap ng iba pang sources o mag-verify ng information."
        )


def format_web_results_with_confidence(
    search_results: List[Dict],
    query: Optional[str] = None
) -> tuple:
    """
    Format web results and return with transparency message.
    
    Args:
        search_results: List of search result dicts
        query: Original search query
    
    Returns:
        tuple: (formatted_results_string, transparency_message)
    """
    # Evaluate confidence
    confidence = evaluate_web_result_confidence(search_results)
    
    # Format results
    if not search_results:
        formatted_results = "=== WEB SEARCH RESULTS ===\nNo results found.\n=== END WEB SEARCH RESULTS ===\n"
        transparency_msg = get_transparency_message(0.0, query)
        return formatted_results, transparency_msg
    
    formatted = "=== WEB SEARCH RESULTS ===\n\n"
    for i, result in enumerate(search_results, 1):
        title = result.get('title') or 'No title'
        link = result.get('link') or result.get('url') or 'No link'
        snippet = result.get('snippet') or result.get('description') or 'No description'
        source = result.get('source') or ''
        date = result.get('date') or ''
        
        # Ensure all values are strings
        title = str(title)
        link = str(link)
        snippet = str(snippet)
        source = str(source) if source else ''
        date = str(date) if date else ''
        
        formatted += f"[{i}] {title}\n"
        formatted += f"    Link: {link}\n"
        if snippet and snippet != 'No description':
            formatted += f"    Summary: {snippet}\n"
        if source:
            formatted += f"    Source: {source}\n"
        if date:
            formatted += f"    Date: {date}\n"
        formatted += "\n"
    
    formatted += "=== END WEB SEARCH RESULTS ===\n"
    formatted += f"\n[Confidence Score: {confidence:.2f}]\n"
    
    # Get transparency message
    transparency_msg = get_transparency_message(confidence, query)
    
    return formatted, transparency_msg

