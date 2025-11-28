import os
from typing import Dict, List

from llm_client import DEFAULT_OPENAI_MODEL, get_openai_client

summarizer_client = get_openai_client()
SUMMARIZER_MODEL = os.getenv("OPENAI_SUMMARIZER_MODEL", DEFAULT_OPENAI_MODEL)
SUMMARY_SYSTEM_PROMPT = (
    "You are GovAdvisor's governance analyst. Produce structured, factual outputs."
)


def _run_completion(prompt: str, temperature: float = 0.4) -> str:
    """
    Helper to call OpenAI chat completions with consistent settings.
    """
    completion = summarizer_client.chat.completions.create(
        model=SUMMARIZER_MODEL,
        messages=[
            {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        temperature=temperature,
    )
    return completion.choices[0].message.content.strip()


def format_web_results_for_extraction(web_results_raw: List[Dict]) -> str:
    """
    Format web search results into readable text for extraction.
    
    Args:
        web_results_raw: List of web search result dicts
    
    Returns:
        str: Formatted text
    """
    if not web_results_raw:
        return "No web search results available."
    
    formatted = "=== WEB SEARCH RESULTS ===\n\n"
    
    for i, result in enumerate(web_results_raw, 1):
        title = result.get("title", "No title")
        link = result.get("link", "")
        snippet = result.get("snippet", result.get("description", ""))
        source = result.get("source", "")
        date = result.get("date", "")
        
        formatted += f"[Result {i}]\n"
        formatted += f"Title: {title}\n"
        if snippet:
            formatted += f"Content: {snippet}\n"
        if source:
            formatted += f"Source: {source}\n"
        if date:
            formatted += f"Date: {date}\n"
        formatted += "\n"
    
    formatted += "=== END WEB SEARCH RESULTS ===\n"
    
    return formatted


def extract_key_points(web_results_raw: List[Dict], user_query: str) -> str:
    """
    STEP 1: Extract key points from web search results.
    
    Args:
        web_results_raw: List of web search result dicts
        user_query: Original user query
    
    Returns:
        str: Extracted key points in structured format
    """
    if not web_results_raw:
        return "No web search results available for extraction."
    
    # Format web results into readable text
    formatted_results = format_web_results_for_extraction(web_results_raw)
    
    # Build prompt for key point extraction
    extraction_prompt = f"""You are a governance analyst extracting key information from web search results.

USER QUERY: {user_query}

WEB SEARCH RESULTS:
{formatted_results}

TASK: Extract the most important and relevant key points from the web search results. Focus on:
- Facts and data points
- Public concerns or issues mentioned
- Positive developments or achievements
- Trends or patterns
- Specific numbers, dates, or statistics
- Stakeholder perspectives

OUTPUT FORMAT:
Provide a structured list of key points, each on a new line with a bullet point. Be concise but informative. Extract 10-15 key points if possible.

KEY POINTS:"""

    try:
        return _run_completion(extraction_prompt, temperature=0.3)
    except Exception as e:
        print(f"Error extracting key points: {e}")
        return "Error occurred while extracting key points."


def group_points_into_themes(key_points: str, user_query: str) -> str:
    """
    STEP 2: Group extracted key points into logical themes.
    
    Args:
        key_points: Extracted key points from Step 1
        user_query: Original user query
    
    Returns:
        str: Grouped themes with their associated points
    """
    if not key_points or key_points.startswith("Error") or key_points.startswith("No web"):
        return key_points  # Return as-is if extraction failed
    
    # Build prompt for theme grouping
    grouping_prompt = f"""You are a governance consultant organizing information into thematic categories.

USER QUERY: {user_query}

EXTRACTED KEY POINTS:
{key_points}

TASK: Group these key points into 3-5 logical themes. Each theme should:
- Have a clear, descriptive name
- Contain related key points that belong together
- Represent a distinct aspect of the topic (e.g., "Public Concerns", "Infrastructure Development", "Policy Implementation", "Stakeholder Engagement")

OUTPUT FORMAT:
For each theme, provide:
**Theme Name**
- Point 1
- Point 2
- Point 3
...

Be analytical and strategic in your grouping. Think like a consultant organizing information for a governance report.

THEMES:"""

    try:
        return _run_completion(grouping_prompt, temperature=0.35)
    except Exception as e:
        print(f"Error grouping points into themes: {e}")
        return key_points  # Fallback to key points if grouping fails


def generate_governance_suggestions(themes: str, user_query: str, user_profile: Dict = None) -> str:
    """
    STEP 3: Generate actionable governance suggestions based on themes.
    
    Args:
        themes: Grouped themes from Step 2
        user_query: Original user query
        user_profile: Optional user profile dict with role, scope, level
    
    Returns:
        str: Governance suggestions in structured format
    """
    if not themes or themes.startswith("Error") or themes.startswith("No web"):
        return "Unable to generate suggestions due to insufficient data."
    
    # Build profile context if available
    profile_context = ""
    if user_profile:
        role = user_profile.get('role', '')
        scope = user_profile.get('scope', '')
        level = user_profile.get('level', 'Local')
        if role and scope:
            profile_context = f"\n\nCONTEXT: You are providing suggestions for a {role} of {scope} ({level} level)."
    
    # Build prompt for governance suggestions
    suggestions_prompt = f"""You are a senior governance consultant providing strategic recommendations.

USER QUERY: {user_query}
{profile_context}

ANALYZED THEMES:
{themes}

TASK: Generate 3-5 actionable governance suggestions based on the themes above. Each suggestion should:
- Be specific and actionable (not vague)
- Focus on governance improvement (communication, transparency, process, public engagement)
- Be professional and service-oriented
- NEVER be political or campaign-oriented
- Address the concerns and opportunities identified in the themes

Consider these areas:
• Communication clarity and public information dissemination
• Transparency and accountability measures
• Process improvements and efficiency
• Stakeholder engagement strategies
• Data-driven decision making

OUTPUT FORMAT:
**Governance Suggestions**

1. [Suggestion Title]
   - Specific action or approach
   - Expected impact or benefit

2. [Suggestion Title]
   - Specific action or approach
   - Expected impact or benefit

3. [Suggestion Title]
   - Specific action or approach
   - Expected impact or benefit

Make these suggestions consultant-level quality - strategic, well-reasoned, and practical.

GOVERNANCE SUGGESTIONS:"""

    try:
        return _run_completion(suggestions_prompt, temperature=0.45)
    except Exception as e:
        print(f"Error generating governance suggestions: {e}")
        return "Error occurred while generating governance suggestions."


def advanced_summarize(web_results_raw: List[Dict], user_query: str, user_profile: Dict = None) -> str:
    """
    Complete three-step advanced summarization chain.
    
    This function orchestrates the multi-step process:
    1. Extract key points from web results
    2. Group points into themes
    3. Generate governance suggestions
    
    Args:
        web_results_raw: List of web search result dicts
        user_query: Original user query
        user_profile: Optional user profile dict with role, scope, level
    
    Returns:
        str: Complete consultant-level analysis with all three steps
    """
    # Step 1: Extract key points
    print("Step 1: Extracting key points...")
    key_points = extract_key_points(web_results_raw, user_query)
    
    # Step 2: Group into themes
    print("Step 2: Grouping points into themes...")
    themes = group_points_into_themes(key_points, user_query)
    
    # Step 3: Generate governance suggestions
    print("Step 3: Generating governance suggestions...")
    suggestions = generate_governance_suggestions(themes, user_query, user_profile)
    
    # Combine all three steps into final output
    final_output = f"""**ANALYSIS SUMMARY**

{themes}

---

{suggestions}"""
    
    return final_output


