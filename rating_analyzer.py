"""
Rating Analyzer Module
Analyzes approval ratings, identifies trends, and generates advisory recommendations.
"""

import os
from typing import Dict, List, Optional

from llm_client import DEFAULT_OPENAI_MODEL, get_openai_client

rating_client = get_openai_client()
RATING_MODEL = os.getenv("OPENAI_RATING_MODEL", DEFAULT_OPENAI_MODEL)
RATING_SYSTEM_PROMPT = (
    "You are GovAdvisor's approval-rating analyst. Be concise, neutral, and governance-focused."
)


def _complete(prompt: str, temperature: float = 0.4) -> str:
    completion = rating_client.chat.completions.create(
        model=RATING_MODEL,
        messages=[
            {"role": "system", "content": RATING_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        temperature=temperature,
    )
    return completion.choices[0].message.content.strip()

# Configurable thresholds
TREND_THRESHOLD = 2.0  # Points change to consider significant trend
WEAK_AREA_THRESHOLD = 60.0  # Rating below this is considered weak area


def analyze_rating_trend(current_rating: Optional[float], previous_rating: Optional[float]) -> Dict:
    """
    Analyze rating trend (increasing, decreasing, or stable).
    
    Args:
        current_rating: Current approval rating
        previous_rating: Previous approval rating (if available)
    
    Returns:
        dict: {
            'trend': 'increasing' | 'decreasing' | 'stable' | 'unknown',
            'change': float (change in points),
            'emoji': str (trend emoji)
        }
    """
    if not current_rating:
        return {
            'trend': 'unknown',
            'change': 0.0,
            'emoji': '➡️'
        }
    
    if not previous_rating:
        return {
            'trend': 'unknown',
            'change': 0.0,
            'emoji': '➡️'
        }
    
    change = current_rating - previous_rating
    
    if change > TREND_THRESHOLD:  # Significant increase
        return {
            'trend': 'increasing',
            'change': change,
            'emoji': '📈'
        }
    elif change < -TREND_THRESHOLD:  # Significant decrease
        return {
            'trend': 'decreasing',
            'change': change,
            'emoji': '📉'
        }
    else:  # Stable (within threshold)
        return {
            'trend': 'stable',
            'change': change,
            'emoji': '➡️'
        }


def generate_rating_explanation(
    role: str,
    scope: str,
    current_rating: Optional[float],
    previous_rating: Optional[float],
    trend: Dict,
    breakdown: Dict,
    web_results: List[Dict]
) -> str:
    """
    Generate explanation for why rating is increasing/decreasing/stable.
    Uses LLM to analyze web results and generate insights.
    
    Args:
        role: Official's role
        scope: Official's scope/location
        current_rating: Current approval rating
        previous_rating: Previous approval rating
        trend: Trend analysis dict
        breakdown: Breakdown by category
        web_results: Web search results for context
    
    Returns:
        str: Explanation text
    """
    # Build context from web results
    context_text = ""
    for result in web_results[:5]:  # Use top 5 results
        title = result.get('title', '')
        snippet = result.get('snippet', result.get('description', ''))
        context_text += f"{title}\n{snippet}\n\n"
    
    # Build prompt
    rating_info = f"Current Rating: {current_rating}%" if current_rating else "Current Rating: Not available"
    if previous_rating:
        rating_info += f"\nPrevious Rating: {previous_rating}%"
    if trend['trend'] != 'unknown':
        rating_info += f"\nTrend: {trend['trend'].upper()} ({trend['change']:+.1f} points)"
    
    breakdown_text = ""
    if breakdown:
        breakdown_text = "\nBreakdown by Category:\n"
        for category, rating in breakdown.items():
            breakdown_text += f"- {category}: {rating}%\n"
    
    prompt = f"""You are analyzing approval ratings for {role} of {scope}.

{rating_info}
{breakdown_text}

Web Search Results Context:
{context_text}

Based on the web search results above, explain why the approval rating is {trend['trend']} (if trend is unknown, explain the current rating situation).

Focus on:
- Specific factors mentioned in the web results
- Public sentiment and concerns
- Performance areas
- Recent events or policies

Keep it concise (3-5 bullet points), professional, and governance-focused (NOT political campaign advice).

Format as:
**Why Rating is {trend['trend'].title() if trend['trend'] != 'unknown' else 'Current'}**:
- [Factor 1]
- [Factor 2]
- [Factor 3]
"""
    
    try:
        return _complete(prompt, temperature=0.35)
    except Exception as e:
        print(f"Error generating rating explanation: {e}")
        return f"**Analysis**: Rating trend is {trend['trend']}. " + \
               ("Current rating shows improvement." if trend['trend'] == 'increasing' else \
                "Current rating shows decline." if trend['trend'] == 'decreasing' else \
                "Rating information is available.")


def generate_rating_recommendations(
    role: str,
    scope: str,
    current_rating: Optional[float],
    trend: Dict,
    breakdown: Dict,
    web_results: List[Dict]
) -> str:
    """
    Generate actionable governance recommendations based on rating analysis.
    
    Args:
        role: Official's role
        scope: Official's scope/location
        current_rating: Current approval rating
        trend: Trend analysis dict
        breakdown: Breakdown by category
        web_results: Web search results for context
    
    Returns:
        str: Recommendations text
    """
    # Build context from web results
    context_text = ""
    for result in web_results[:5]:  # Use top 5 results
        title = result.get('title', '')
        snippet = result.get('snippet', result.get('description', ''))
        context_text += f"{title}\n{snippet}\n\n"
    
    # Identify weak areas (below 60%)
    weak_areas = []
    strong_areas = []
    
    if breakdown:
        for category, rating in breakdown.items():
            if rating < WEAK_AREA_THRESHOLD:
                weak_areas.append((category, rating))
            else:
                strong_areas.append((category, rating))
    
    # Build prompt
    rating_info = f"Current Rating: {current_rating}%" if current_rating else "Current Rating: Not available"
    if trend['trend'] != 'unknown':
        rating_info += f"\nTrend: {trend['trend'].upper()} ({trend['change']:+.1f} points)"
    
    weak_areas_text = ""
    if weak_areas:
        weak_areas_text = "\nAreas Needing Improvement:\n"
        for category, rating in weak_areas:
            weak_areas_text += f"- {category}: {rating}%\n"
    
    strong_areas_text = ""
    if strong_areas:
        strong_areas_text = "\nAreas of Strength:\n"
        for category, rating in strong_areas:
            strong_areas_text += f"- {category}: {rating}%\n"
    
    if trend['trend'] == 'increasing':
        recommendation_type = "maintain and further improve"
        focus = "maintaining current strengths and continuing positive initiatives"
    elif trend['trend'] == 'decreasing':
        recommendation_type = "recover and improve"
        focus = "addressing concerns and improving weak areas"
    else:
        recommendation_type = "maintain and improve"
        focus = "maintaining current performance and addressing weak areas"
    
    prompt = f"""You are a governance advisor providing recommendations to {role} of {scope}.

{rating_info}
{strong_areas_text}
{weak_areas_text}

Web Search Results Context:
{context_text}

Generate actionable governance recommendations to {recommendation_type} the approval rating.

Focus on:
- Specific actions based on weak areas identified
- How to maintain strong areas
- Governance improvements (NOT political campaign advice)
- Service-oriented, transparency-focused suggestions
- Concrete, actionable steps

Format as:
**Recommendations to {recommendation_type.title()} Rating**:
1. [Specific action for weak area 1]
2. [Specific action for weak area 2]
3. [Action to maintain strong areas]
4. [General governance improvement]

Keep it professional, governance-focused, and actionable (3-5 recommendations).
"""
    
    try:
        return _complete(prompt, temperature=0.4)
    except Exception as e:
        print(f"Error generating recommendations: {e}")
        # Fallback recommendations
        recommendations = f"**Recommendations to {recommendation_type.title()} Rating**:\n"
        if weak_areas:
            for category, rating in weak_areas[:3]:
                recommendations += f"1. Address {category} concerns (currently at {rating}%)\n"
        if strong_areas:
            recommendations += f"2. Maintain {strong_areas[0][0]} performance (currently at {strong_areas[0][1]}%)\n"
        recommendations += "3. Increase public communication and transparency\n"
        recommendations += "4. Engage with public feedback and concerns\n"
        return recommendations


def format_rating_analysis(
    role: str,
    scope: str,
    ratings: Dict,
    web_results: List[Dict]
) -> str:
    """
    Format complete rating analysis for display.
    
    Args:
        role: Official's role
        scope: Official's scope/location
        ratings: Rating data from extractor
        web_results: Web search results
    
    Returns:
        str: Formatted rating analysis text
    """
    current_rating = ratings.get('current_rating')
    previous_rating = ratings.get('previous_rating')
    breakdown = ratings.get('breakdown', {})
    
    # Analyze trend
    trend = analyze_rating_trend(current_rating, previous_rating)
    
    # Build formatted output
    output = "📊 **Approval Rating Analysis**\n\n"
    
    # Current rating
    if current_rating:
        rating_emoji = "✅" if current_rating >= 50 else "⚠️"
        output += f"**Current Rating**: {current_rating:.1f}% {rating_emoji}\n"
        
        if current_rating < 50:
            output += "⚠️ **Note**: Current rating ay below 50%. Inirerekomenda ang immediate action.\n"
    else:
        output += "**Current Rating**: Not available\n"
    
    # Previous rating and trend
    if previous_rating:
        output += f"**Previous Rating**: {previous_rating:.1f}% (earlier period)\n"
        if trend['trend'] != 'unknown':
            output += f"**Trend**: {trend['trend'].upper()} {trend['emoji']} ({trend['change']:+.1f} points)\n"
    else:
        output += "**Previous Rating**: Not available for comparison\n"
    
    output += "\n"
    
    # Breakdown by category
    if breakdown:
        # Separate strong and weak areas
        strong_areas = [(cat, rating) for cat, rating in breakdown.items() if rating >= WEAK_AREA_THRESHOLD]
        weak_areas = [(cat, rating) for cat, rating in breakdown.items() if rating < WEAK_AREA_THRESHOLD]
        
        if strong_areas:
            output += "**Areas of Strength** (High Approval):\n"
            for category, rating in sorted(strong_areas, key=lambda x: x[1], reverse=True):
                output += f"✅ {category}: {rating:.1f}%\n"
            output += "\n"
        
        if weak_areas:
            output += "**Areas Needing Improvement** (Lower Approval):\n"
            for category, rating in sorted(weak_areas, key=lambda x: x[1]):
                output += f"⚠️ {category}: {rating:.1f}%\n"
            output += "\n"
    
    # Generate explanation
    explanation = generate_rating_explanation(
        role, scope, current_rating, previous_rating, trend, breakdown, web_results
    )
    output += f"{explanation}\n\n"
    
    # Generate recommendations
    recommendations = generate_rating_recommendations(
        role, scope, current_rating, trend, breakdown, web_results
    )
    output += f"{recommendations}\n"
    
    return output

