import json
import os
import asyncio
from llm_client import DEFAULT_OPENAI_MODEL, get_openai_client, get_async_openai_client

classifier_client = get_openai_client()
async_classifier_client = get_async_openai_client()
CLASSIFIER_MODEL = os.getenv("OPENAI_CLASSIFIER_MODEL", DEFAULT_OPENAI_MODEL)
CLASSIFIER_SYSTEM_PROMPT = (
    "You classify GovAdvisor user intents into sentiment, policy, draft, or governance_qa. "
    "You are an expert at understanding user intent with high accuracy. "
    "Provide confidence scores that reflect your certainty level."
)

def llmClassifyMode(message, conversation_history=None):
    """
        Classify user message into one of 4 modes with confidence score.
        
        Args:
            message: User's input message
            conversation_history: Optional list of previous conversations for context
        
        Returns:
            dict: {
                "mode": "sentiment" | "policy" | "draft" | "governance_qa",
                "confidence": float (0.0 to 1.0),
                "reasoning": str (optional explanation)
            }
    """
    # Use async version if in async context, otherwise run sync
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # If loop is running, we can't use async - use sync version
            return _llmClassifyMode_sync(message, conversation_history)
        else:
            # No loop running, use async version
            return asyncio.run(_llmClassifyMode_async(message, conversation_history))
    except RuntimeError:
        # No event loop, use sync version
        return _llmClassifyMode_sync(message, conversation_history)


def _llmClassifyMode_sync(message, conversation_history=None):
    """
        Synchronous version of mode classification.
    """
    # Build context from conversation history if available
    context_section = ""
    if conversation_history and len(conversation_history) > 0:
        context_section = "\n\n=== CONVERSATION CONTEXT ===\n"
        # Include last 3-5 messages for context
        recent = conversation_history[-5:]
        for conv in recent:
            user_msg = conv[1] if len(conv) > 1 else None
            bot_msg = conv[2] if len(conv) > 2 else None
            if user_msg:
                context_section += f"User: {user_msg}\n"
            if bot_msg:
                context_section += f"Assistant: {bot_msg}\n"
        context_section += "=== END CONTEXT ===\n"
    
    classification_prompt = f"""You are an intent classifier for GovAdvisor, a governance assistant.
{context_section}
        Analyze the following user message and classify it into ONE of these 4 modes:

        1. **sentiment** - User wants to know about public sentiment, public opinion, trending issues, complaints, or public reactions. Examples:
        - "What's the sentiment about traffic in Quezon City?"
        - "What are people complaining about?"
        - "Ano ang reaksyon ng publiko sa bagong policy?"

        2. **policy** - User wants explanation of laws, ordinances, RAs, or government programs. Examples:
        - "Explain RA 9003"
        - "What is the Solid Waste Management Act?"
        - "How does this ordinance work?"

        3. **draft** - User wants to create/draft content (speeches, memos, announcements, statements). Examples:
        - "Draft a speech about..."
        - "Write an announcement for..."
        - "Help me create a memo about..."

        4. **governance_qa** - User wants to know about procedures, processes, or governance steps. Examples:
        - "How do I apply for a permit?"
        - "What's the process for procurement?"
        - "What are the steps for public consultation?"

        User message: "{message}"

        Respond in JSON format ONLY:
        {{
            "mode": "sentiment|policy|draft|governance_qa",
            "confidence": 0.95,
            "reasoning": "Brief explanation why this mode was chosen"
        }}

        Rules:
        - Choose the MOST appropriate mode (only one)
        - Confidence should be between 0.0 and 1.0
        - Higher confidence (0.8+) = very clear intent
        - Lower confidence (<0.6) = ambiguous or unclear intent
        - If message is unclear, set confidence below 0.6

        JSON response:"""
    try:
        response = classifier_client.chat.completions.create(
            model=CLASSIFIER_MODEL,
            messages=[
                {"role": "system", "content": CLASSIFIER_SYSTEM_PROMPT},
                {"role": "user", "content": classification_prompt},
            ],
            temperature=0.1,
        )

        # Parse JSON response
        result = json.loads(response.choices[0].message.content)

        # Validate mode
        valid_modes = ["sentiment", "policy", "draft", "governance_qa"]
        if result.get("mode") not in valid_modes:
                # Fallback to governance_qa if invalid
                result["mode"] = "governance_qa"
                result["confidence"] = 0.5
        
        # Ensure confidence is valid float
        confidence = float(result.get("confidence",0.5))
        result["confidence"]= max(0.0, min(1.0,confidence)) # Clamp between 0-1
        
        return result
    except json.JSONDecodeError:
        # If JSON parsing fails, return default
        return{
            "mode": "governance_qa",
            "confidence": 0.5,
            "reasoning": "Error parsing classification response"
        }
    except Exception as e:
        print(f"Mode classification error:{e}")
        return{
            "mode": "governance_qa",
            "confidence": 0.5,
            "reasoning": f"Error during classification: {str(e)}"
        }


async def _llmClassifyMode_async(message, conversation_history=None):
    """
        Async version of mode classification for faster parallel processing.
        
        Args:
            message: User's input message
            conversation_history: Optional list of previous conversations for context
        
        Returns:
            dict: {
                "mode": "sentiment" | "policy" | "draft" | "governance_qa",
                "confidence": float (0.0 to 1.0),
                "reasoning": str (optional explanation)
            }
    """
    # Build context from conversation history if available
    context_section = ""
    if conversation_history and len(conversation_history) > 0:
        context_section = "\n\n=== CONVERSATION CONTEXT ===\n"
        # Include last 3-5 messages for context
        recent = conversation_history[-5:]
        for conv in recent:
            user_msg = conv[1] if len(conv) > 1 else None
            bot_msg = conv[2] if len(conv) > 2 else None
            if user_msg:
                context_section += f"User: {user_msg}\n"
            if bot_msg:
                context_section += f"Assistant: {bot_msg}\n"
        context_section += "=== END CONTEXT ===\n"
    
    classification_prompt = f"""You are an intent classifier for GovAdvisor, a governance assistant.
{context_section}
        Analyze the following user message and classify it into ONE of these 4 modes:

        1. **sentiment** - User wants to know about public sentiment, public opinion, trending issues, complaints, or public reactions. Examples:
        - "What's the sentiment about traffic in Quezon City?"
        - "What are people complaining about?"
        - "Ano ang reaksyon ng publiko sa bagong policy?"

        2. **policy** - User wants explanation of laws, ordinances, RAs, or government programs. Examples:
        - "Explain RA 9003"
        - "What is the Solid Waste Management Act?"
        - "How does this ordinance work?"

        3. **draft** - User wants to create/draft content (speeches, memos, announcements, statements). Examples:
        - "Draft a speech about..."
        - "Write an announcement for..."
        - "Help me create a memo about..."

        4. **governance_qa** - User wants to know about procedures, processes, or governance steps. Examples:
        - "How do I apply for a permit?"
        - "What's the process for procurement?"
        - "What are the steps for public consultation?"

        User message: "{message}"

        Respond in JSON format ONLY:
        {{
            "mode": "sentiment|policy|draft|governance_qa",
            "confidence": 0.95,
            "reasoning": "Brief explanation why this mode was chosen"
        }}

        Rules:
        - Choose the MOST appropriate mode (only one)
        - Confidence should be between 0.0 and 1.0
        - Higher confidence (0.8+) = very clear intent
        - Lower confidence (<0.6) = ambiguous or unclear intent
        - If message is unclear, set confidence below 0.6
        - Be strict with confidence scores - only give high scores (0.8+) when you're very certain

        JSON response:"""
    try:
        response = await async_classifier_client.chat.completions.create(
            model=CLASSIFIER_MODEL,
            messages=[
                {"role": "system", "content": CLASSIFIER_SYSTEM_PROMPT},
                {"role": "user", "content": classification_prompt},
            ],
            temperature=0.1,
        )

        # Parse JSON response
        result = json.loads(response.choices[0].message.content)

        # Validate mode
        valid_modes = ["sentiment", "policy", "draft", "governance_qa"]
        if result.get("mode") not in valid_modes:
                # Fallback to governance_qa if invalid
                result["mode"] = "governance_qa"
                result["confidence"] = 0.5
        
        # Ensure confidence is valid float
        confidence = float(result.get("confidence",0.5))
        result["confidence"]= max(0.0, min(1.0,confidence)) # Clamp between 0-1
        
        return result
    except json.JSONDecodeError:
        # If JSON parsing fails, return default
        return{
            "mode": "governance_qa",
            "confidence": 0.5,
            "reasoning": "Error parsing classification response"
        }
    except Exception as e:
        print(f"Mode classification error:{e}")
        return{
            "mode": "governance_qa",
            "confidence": 0.5,
            "reasoning": f"Error during classification: {str(e)}"
        }


async def llmClassifyMode_async(message, conversation_history=None):
    """
        Async version of mode classification - can be called directly from async contexts.
        
        Args:
            message: User's input message
            conversation_history: Optional list of previous conversations for context
        
        Returns:
            dict: {
                "mode": "sentiment" | "policy" | "draft" | "governance_qa",
                "confidence": float (0.0 to 1.0),
                "reasoning": str (optional explanation)
            }
    """
    return await _llmClassifyMode_async(message, conversation_history)

# Function to handle low confidence cases:
def should_ask_for_clarification(classification_result, confidence_threshold=0.6):
    """
    Determine if we should ask for clarification based on classification confidence.
    
    Args:
        classification_result: dict containing classification results
        confidence_threshold: float (default 0.6)
        
    Returns:
        bool: True if should ask for clarification, False otherwise
    """
    return classification_result.get("confidence",0.0) < confidence_threshold


def generate_clarification_message(classification_result, user_profile=None):
    """
    Generate a message asking user to clarify their intent.
    
    Args:
        classification_result: Result from llmClassifyMode()
        user_profile: Optional dict with role, scope, level for personalization
    
    Returns:
        str: Clarification message in Filipino/English
    """
    suggested_mode = classification_result.get("mode","unknown")
    confidence = classification_result.get("confidence",0.0)

    mode_descriptions = {
            "sentiment": "Sentiment Analysis - para sa public opinion at trending issues",
            "policy": "Policy Explanation - para sa explanation ng laws at ordinances",
            "draft": "Draft Mode - para sa paggawa ng speeches, memos, o announcements",
            "governance_qa": "Governance Q&A - para sa procedures at processes"
    }

    mode_description = mode_descriptions.get(suggested_mode, "Unknown mode")
    
    # Personalize greeting if profile exists
    greeting = ""
    if user_profile and user_profile.get('role') and user_profile.get('scope'):
        role = user_profile['role']
        scope = user_profile['scope']
        greeting = f"Hello, {role} of {scope}! "
    
    message = f"""{greeting}Hindi ako 100% sigurado kung ano ang gusto ninyo.
    
I suggest: **{suggested_mode.replace('_',' ').title()}** ({mode_description})

    Gusto niyo ba itong i-classify as:
    1. **Sentiment Analysis** - para sa public opinion
    2. **Policy Explanation** - para sa laws/ordinances
    3. **Draft Mode** - para sa paggawa ng content
    4. **Governance Q&A** - para sa procedures

    Or pwede ninyong ulitin ang tanong nang mas specific."""

    return message

