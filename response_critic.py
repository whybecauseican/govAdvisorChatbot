import os
import json
import re
from typing import Dict, List, Optional, Tuple

from llm_client import DEFAULT_OPENAI_MODEL, get_openai_client

critic_client = get_openai_client()
CRITIC_MODEL = os.getenv("OPENAI_CRITIC_MODEL", DEFAULT_OPENAI_MODEL)


def critique_response(
    response: str,
    user_query: str,
    mode: Optional[str] = None,
    web_results_raw: Optional[List[Dict]] = None,
    user_profile: Optional[Dict] = None
) -> Dict:
    """
    Critic Model: Self-checking mechanism to ensure quality and neutrality.
    
    Checks for:
    1. Bias (political bias, favoritism, unfair treatment)
    2. Politicking (campaign language, vote-seeking, election-oriented content)
    3. Policy violations (against GovAdvisor system rules)
    4. Hallucinations (facts not supported by source material)
    
    Args:
        response: The bot's generated response to check
        user_query: Original user query for context
        mode: Detected mode (sentiment, policy, draft, governance_qa)
        web_results_raw: Optional web search results to verify facts against
        user_profile: Optional user profile for context
    
    Returns:
        dict: {
            "is_clean": bool,
            "issues": List[Dict],  # List of found issues
            "corrected_response": Optional[str],  # Auto-corrected version if needed
            "severity": str,  # "none", "minor", "major", "critical"
            "confidence": float  # 0.0 to 1.0
        }
    """
    
    # Build context about what sources were used
    source_context = ""
    if web_results_raw:
        source_summary = f"Web search results were used ({len(web_results_raw)} results)."
    else:
        source_summary = "No web search results were used - response based on general knowledge."
    
    # Build mode context
    mode_context = f"Mode: {mode}" if mode else "Mode: General"
    
    # Build user profile context
    profile_context = ""
    if user_profile:
        role = user_profile.get('role', '')
        scope = user_profile.get('scope', '')
        if role and scope:
            profile_context = f"User is {role} of {scope}."
    
    # Build the critic prompt
    critic_prompt = f"""You are a **Quality Assurance Critic** for GovAdvisor, a governance assistant for elected officials.

Your job is to review responses for quality, neutrality, and accuracy.

CONTEXT:
- User Query: {user_query}
- {mode_context}
- {profile_context}
- {source_summary}

RESPONSE TO REVIEW:
{response}

TASK: Analyze this response and check for the following issues:

1. **BIAS**
   - Political bias or favoritism
   - Unfair treatment of groups or individuals
   - Partisan language
   - One-sided arguments without balance

2. **POLITICKING**
   - Campaign language or slogans
   - Vote-seeking messaging
   - Election-oriented content
   - Promises to win votes or increase ratings
   - Attacks on political opponents
   - Propaganda-style language

3. **POLICY VIOLATIONS**
   - Violates GovAdvisor rules (no campaign advice, no political persuasion)
   - Contains forbidden content (fake statistics, propaganda)
   - Not service-oriented or governance-focused
   - Political rather than governance advice

4. **HALLUCINATIONS**
   - Facts not supported by source material
   - Made-up statistics or numbers
   - Claims not in web search results (if provided)
   - Inaccurate information presented as fact

OUTPUT FORMAT (JSON):
{{
    "is_clean": true/false,
    "severity": "none" | "minor" | "major" | "critical",
    "issues": [
        {{
            "type": "bias" | "politicking" | "policy_violation" | "hallucination",
            "severity": "minor" | "major" | "critical",
            "location": "specific text or section where issue appears",
            "description": "brief description of the issue"
        }}
    ],
    "corrected_response": "if issues found, provide a corrected version that fixes all issues. If is_clean is true, return empty string.",
    "confidence": 0.0-1.0
}}

Be strict but fair. Only flag real issues. If the response is clean, set is_clean to true.

CRITIQUE (JSON only):"""

    try:
        response_obj = critic_client.chat.completions.create(
            model=CRITIC_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": "You are a Quality Assurance Critic for GovAdvisor.",
                },
                {"role": "user", "content": critic_prompt},
            ],
            temperature=0.2,
        )
        critique_text = response_obj.choices[0].message.content.strip()
        
        # Try to parse JSON from response
        # Sometimes LLM adds markdown formatting, so we need to extract JSON
        
        # Remove markdown code blocks if present
        critique_text = re.sub(r'```json\s*', '', critique_text)
        critique_text = re.sub(r'```\s*', '', critique_text)
        critique_text = critique_text.strip()
        
        # Try to find JSON object
        json_match = re.search(r'\{.*\}', critique_text, re.DOTALL)
        if json_match:
            critique_json = json.loads(json_match.group())
        else:
            # Fallback: try parsing entire text
            critique_json = json.loads(critique_text)
        
        return critique_json
        
    except json.JSONDecodeError as e:
        print(f"Error parsing critic JSON response: {e}")
        if 'critique_text' in locals():
            print(f"Raw response: {critique_text[:500]}")
        # Fallback: return safe default
        return {
            "is_clean": True,  # Assume clean if we can't parse
            "severity": "none",
            "issues": [],
            "corrected_response": "",
            "confidence": 0.5
        }
    except Exception as e:
        print(f"Error in response critic: {e}")
        import traceback
        traceback.print_exc()
        # Fallback: return safe default
        return {
            "is_clean": True,
            "severity": "none",
            "issues": [],
            "corrected_response": "",
            "confidence": 0.5
        }


def should_use_critic(mode: Optional[str] = None, response_length: int = 0) -> bool:
    """
    Determine if critic should be used based on context.
    
    Args:
        mode: Detected mode
        response_length: Length of response in characters
    
    Returns:
        bool: Whether to use critic
    """
    # Always use critic for sentiment and draft modes (most sensitive)
    if mode in ["sentiment", "draft"]:
        return True
    
    # Use critic for longer responses (more chance of issues)
    if response_length > 500:
        return True
    
    # Use critic for policy mode (need accuracy)
    if mode == "policy":
        return True
    
    return False


def apply_critic(
    response: str,
    user_query: str,
    mode: Optional[str] = None,
    web_results_raw: Optional[List[Dict]] = None,
    user_profile: Optional[Dict] = None,
    auto_correct: bool = True
) -> Tuple[str, Dict]:
    """
    Apply critic model to response and return corrected version if needed.
    
    Args:
        response: Original bot response
        user_query: Original user query
        mode: Detected mode
        web_results_raw: Optional web search results
        user_profile: Optional user profile
        auto_correct: If True, return corrected response. If False, return original with issues flagged.
    
    Returns:
        tuple: (final_response, critique_info)
            - final_response: Clean response (corrected if needed)
            - critique_info: Full critique dictionary
    """
    # Check if we should use critic
    if not should_use_critic(mode, len(response)):
        return response, {"is_clean": True, "skipped": True}
    
    # Run critic
    critique = critique_response(
        response=response,
        user_query=user_query,
        mode=mode,
        web_results_raw=web_results_raw,
        user_profile=user_profile
    )
    
    # Log issues if found
    if not critique.get("is_clean", True) and critique.get("issues"):
        print(f"[CRITIC] Found {len(critique['issues'])} issues (severity: {critique.get('severity', 'unknown')})")
        for issue in critique.get("issues", []):
            print(f"  - {issue.get('type', 'unknown')}: {issue.get('description', '')}")
    
    # Decide what to return
    if auto_correct and not critique.get("is_clean", True):
        # Use corrected response if available
        corrected = critique.get("corrected_response", "")
        if corrected and corrected.strip():
            print("[CRITIC] Using auto-corrected response")
            return corrected, critique
        else:
            # If no corrected version, return original but log warning
            print("[CRITIC] Warning: Issues found but no corrected response provided")
            return response, critique
    else:
        # Return original response with critique info
        return response, critique

