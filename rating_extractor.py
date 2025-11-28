"""
Rating Extractor Module
Extracts approval ratings from web search results for government officials.
"""

import re
from typing import Dict, Optional, List
from web_search_queue import (
    queued_search_google_news,
    queued_search_web,
    build_cache_category
)


def extract_rating_from_text(text: str) -> Optional[float]:
    """
    Extract percentage rating from text.
    
    Examples:
        "65% approval" -> 65.0
        "72 percent" -> 72.0
        "rating of 58%" -> 58.0
    
    Args:
        text: Text to search for rating
    
    Returns:
        float: Rating percentage or None if not found
    """
    if not text:
        return None
    
    # Pattern 1: "65%" or "65 percent"
    pattern1 = r'(\d+(?:\.\d+)?)\s*%'
    matches = re.findall(pattern1, text)
    if matches:
        # Get the first percentage that looks like a rating (between 0-100)
        for match in matches:
            rating = float(match)
            if 0 <= rating <= 100:
                return rating
    
    # Pattern 2: "65 percent" or "65 per cent"
    pattern2 = r'(\d+(?:\.\d+)?)\s+percent'
    matches = re.findall(pattern2, text, re.IGNORECASE)
    if matches:
        for match in matches:
            rating = float(match)
            if 0 <= rating <= 100:
                return rating
    
    # Pattern 3: "rating of 65" or "approval 65"
    pattern3 = r'(?:rating|approval|satisfaction).*?(\d+(?:\.\d+)?)'
    matches = re.findall(pattern3, text, re.IGNORECASE)
    if matches:
        for match in matches:
            rating = float(match)
            if 0 <= rating <= 100:
                return rating
    
    return None


def extract_ratings_from_results(web_results: List[Dict]) -> Dict:
    """
    Extract ratings from web search results.
    
    Args:
        web_results: List of web search result dicts
    
    Returns:
        dict: {
            'current_rating': float or None,
            'previous_rating': float or None,
            'breakdown': dict of category ratings,
            'sources': list of source info
        }
    """
    ratings = {
        'current_rating': None,
        'previous_rating': None,
        'breakdown': {},
        'sources': []
    }
    
    # Combine all text from results
    all_text = ""
    for result in web_results:
        title = result.get('title', '')
        snippet = result.get('snippet', result.get('description', ''))
        source = result.get('source', '')
        date = result.get('date', '')
        
        all_text += f"{title} {snippet} "
        
        # Store source info
        if source or date:
            ratings['sources'].append({
                'source': source,
                'date': date,
                'link': result.get('link', '')
            })
    
    # Extract current rating (look for most recent/largest percentage)
    current_ratings = []
    for result in web_results:
        text = f"{result.get('title', '')} {result.get('snippet', '')}"
        rating = extract_rating_from_text(text)
        if rating:
            current_ratings.append(rating)
    
    if current_ratings:
        # Use the highest rating found (most likely the main approval rating)
        ratings['current_rating'] = max(current_ratings)
    
    # Try to extract breakdown by category
    # Look for patterns like "Infrastructure: 78%" or "Traffic: 45%"
    breakdown_pattern = r'([A-Za-z\s]+?):\s*(\d+(?:\.\d+)?)\s*%'
    breakdown_matches = re.findall(breakdown_pattern, all_text, re.IGNORECASE)
    
    for category, rating_str in breakdown_matches:
        category = category.strip()
        try:
            rating = float(rating_str)
            if 0 <= rating <= 100 and len(category) > 2:
                # Filter out common false positives
                if category.lower() not in ['approval', 'rating', 'percent', 'satisfaction']:
                    ratings['breakdown'][category] = rating
        except ValueError:
            continue
    
    return ratings


def search_approval_rating(role: str, scope: str) -> tuple:
    """
    Search for approval rating of a government official.
    
    Args:
        role: Official's role (e.g., "Mayor", "Senator")
        scope: Official's scope/location (e.g., "Quezon City", "National")
    
    Returns:
        tuple: (ratings_dict, web_results_list)
            ratings_dict: Rating information with current_rating, previous_rating, breakdown, sources
            web_results_list: Combined web search results for analysis
    """
    # Build search queries
    if scope and scope.lower() != 'national':
        query_current = f"{role} {scope} approval rating 2024 current Philippines"
        query_previous = f"{role} {scope} approval rating 2023 previous Philippines"
        query_breakdown = f"{role} {scope} approval rating breakdown by category Philippines"
    else:
        query_current = f"{role} approval rating 2024 current Philippines"
        query_previous = f"{role} approval rating 2023 previous Philippines"
        query_breakdown = f"{role} approval rating breakdown by category Philippines"
    
    # Normalize topic base for caching
    topic_base = f"{role}_{scope}" if scope else role
    
    # Search for current rating (use Google News for more recent results)
    current_category = build_cache_category(
        mode="sentiment",
        query=query_current,
        topic=f"{topic_base}_current_rating"
    )
    current_results = queued_search_google_news(
        query_current,
        num_results=5,
        cache_category=current_category
    )
    
    # Search for previous rating (for comparison)
    previous_category = build_cache_category(
        mode="sentiment",
        query=query_previous,
        topic=f"{topic_base}_previous_rating"
    )
    previous_results = queued_search_google_news(
        query_previous,
        num_results=3,
        cache_category=previous_category
    )
    
    # Search for breakdown (general governance info)
    breakdown_category = build_cache_category(
        mode="governance_qa",
        query=query_breakdown,
        topic=f"{topic_base}_rating_breakdown"
    )
    breakdown_results = queued_search_web(
        query_breakdown,
        num_results=5,
        cache_category=breakdown_category
    )
    
    # Combine all results
    all_results = current_results + previous_results + breakdown_results
    
    # Extract ratings
    ratings = extract_ratings_from_results(all_results)
    
    # Try to extract previous rating separately
    previous_ratings = []
    for result in previous_results:
        text = f"{result.get('title', '')} {result.get('snippet', '')}"
        rating = extract_rating_from_text(text)
        if rating:
            previous_ratings.append(rating)
    
    if previous_ratings:
        ratings['previous_rating'] = max(previous_ratings)
    
    # Return both ratings and web results for reuse
    return ratings, all_results

