import os
import time
import uuid
from flask import Flask,render_template,request,jsonify,Response
from flask_socketio import SocketIO
from chatbot_logic import get_bot_response
from database import (
    init_database,
    save_conversation,
    get_conversation,
    generate_session_id,
    get_all_sessions,
    delete_session,
    update_session_title,
    update_feedback,
    save_user_profile,
    get_user_profile
)

from mode_classifier import(
    llmClassifyMode,
    should_ask_for_clarification,
    generate_clarification_message
)
from web_search import search_web, search_google_news, should_perform_web_search
from web_search_queue import queued_search_web, queued_search_google_news, build_cache_category
from user_profile import extract_profile_from_message, format_location_for_search
from rating_extractor import search_approval_rating
from rating_analyzer import format_rating_analysis
from typing import Optional
from llm_client import DEFAULT_OPENAI_MODEL

# GovAdvisor Version
GOVADVISOR_VERSION = "1.0.0"


def fetch_rating_analysis(role: str, scope: str) -> Optional[str]:
    """
    Helper function to fetch and format rating analysis.
    Reduces code duplication and reuses web search results.
    
    Args:
        role: Official's role
        scope: Official's scope/location
    
    Returns:
        str: Formatted rating analysis or None if error
    """
    try:
        # Search for ratings and get web results in one call
        ratings, web_results = search_approval_rating(role, scope)
        
        # Format analysis using the same web results (no duplicate search)
        rating_analysis = format_rating_analysis(role, scope, ratings, web_results)
        return rating_analysis
    except Exception as e:
        print(f"Error fetching rating: {e}")
        return None


def is_asking_about_rating(message: str) -> bool:
    """
    Check if user is asking about their approval rating.
    
    Args:
        message: User's input message
    
    Returns:
        bool: True if user is asking about rating
    """
    message_lower = message.lower().strip()
    
    # Remove punctuation for matching
    message_clean = message_lower.replace('!', '').replace('?', '').replace('.', '').strip()
    
    # Keywords that indicate asking about rating
    rating_keywords = [
        'rating', 'approval', 'satisfaction', 'performance',
        'ano ang rating', 'ano ang approval', 'ano ang satisfaction',
        'ano masasabi sa rating', 'ano masasabi sa approval',
        'paano ang rating', 'paano ang approval',
        'kumusta ang rating', 'kumusta ang approval',
        'show rating', 'show approval', 'display rating',
        'my rating', 'my approval', 'aking rating', 'aking approval',
        'rating ko', 'approval ko', 'satisfaction ko'
    ]
    
    # Check if message contains rating-related keywords
    for keyword in rating_keywords:
        if keyword in message_clean:
            return True
    
    # Check for question patterns about rating
    question_patterns = [
        r'ano.*rating',
        r'ano.*approval',
        r'paano.*rating',
        r'kumusta.*rating',
        r'what.*rating',
        r'what.*approval',
        r'how.*rating',
        r'how.*approval'
    ]
    
    import re
    for pattern in question_patterns:
        if re.search(pattern, message_clean, re.IGNORECASE):
            return True
    
    return False


def is_simple_greeting(message: str) -> bool:
    """
    Check if message is a simple greeting or casual message.
    These should not trigger mode classification clarification.
    """
    message_lower = message.lower().strip()
    
    # Remove punctuation for matching
    message_clean = message_lower.replace('!', '').replace('?', '').replace('.', '').strip()
    
    # List of simple greetings and casual messages
    greetings = [
        'hello', 'hi', 'hey', 'good morning', 'good afternoon', 'good evening',
        'kamusta', 'kumusta', 'musta', 'magandang umaga', 'magandang hapon',
        'magandang gabi', 'good day', 'greetings', 'helo', 'hai'
    ]
    
    casual_responses = [
        'ok', 'okay', 'yes', 'no', 'thanks', 'thank you', 'salamat',
        'sige', 'ok lang', 'okay lang', 'tnx', 'thx'
    ]
    
    # Exact match check
    if message_clean in greetings or message_clean in casual_responses:
        return True
    
    # Check if message starts with a greeting
    for greeting in greetings:
        if message_clean.startswith(greeting) or message_clean == greeting:
            return True
    
    # Very short messages (1-2 words) - likely greetings
    words = message_clean.split()
    if len(words) <= 2:
        if any(word in greetings for word in words):
            return True
        # If message is very short and just greetings-like
        if len(message_clean) <= 10:
            return True
    
    return False


def is_asking_bot_to_introduce(message: str) -> bool:
    """
    Check if user is asking the bot to introduce itself.
    """
    message_lower = message.lower().strip()
    
    # Remove punctuation for matching
    message_clean = message_lower.replace('!', '').replace('?', '').replace('.', '').strip()
    
    # Patterns asking bot to introduce itself
    introduction_patterns = [
        'pakilala po muna kayo', 'pakilala muna kayo', 'pakilala kayo',
        'pakilala po', 'pakilala', 'introduce yourself', 'introduce',
        'magpakilala ka', 'magpakilala po kayo', 'magpakilala kayo',
        'ano ang role ninyo', 'ano ang role mo', 'what is your role',
        'ano ang sakop ninyo', 'ano ang sakop mo', 'what is your scope',
        'sino ka', 'who are you', 'what are you', 'ano ka',
        'ano ang pangalan mo', 'what is your name', 'sino ang pangalan mo'
    ]
    
    # Check if message contains any of these patterns
    for pattern in introduction_patterns:
        if pattern in message_clean:
            return True
    
    # Check for questions specifically about bot's identity (not user's identity)
    bot_identity_keywords = ['kayo', 'mo', 'you', 'your']
    identity_keywords = ['role', 'scope', 'pangalan', 'name', 'identity', 'sino', 'who', 'what']
    
    # If message has both bot identity keywords AND identity keywords, likely asking about bot
    has_bot_keyword = any(kw in message_clean for kw in bot_identity_keywords)
    has_identity_keyword = any(kw in message_clean for kw in identity_keywords)
    
    if has_bot_keyword and has_identity_keyword:
        # Make sure it's not asking about user (check for "ako", "me", "my")
        user_keywords = [' ako ', ' me ', ' my ', 'aking', 'aking role', 'aking scope']
        if not any(kw in message_clean for kw in user_keywords):
            return True
    
    return False


def is_conversational_question(message: str) -> bool:
    """
    Check if message is a conversational question that doesn't need mode classification.
    These are questions about the bot's memory, identity, or general conversation.
    """
    message_lower = message.lower().strip()
    
    # Remove punctuation for matching
    message_clean = message_lower.replace('!', '').replace('?', '').replace('.', '').strip()
    
    # First check if asking bot to introduce itself
    if is_asking_bot_to_introduce(message):
        return True
    
    # Conversational questions about memory/identity
    memory_questions = [
        'kilala mo pa din ako', 'kilala mo pa ako', 'kilala mo ako', 'do you know me',
        'remember me', 'do you remember', 'naalala mo pa ako', 'naalala mo ako',
        'sino ako', 'who am i', 'who are you', 'sino ka', 'what are you',
        'paano mo ako kilala', 'how do you know me', 'bakit mo ako kilala',
        'kilala mo ba ako', 'do you remember me', 'remember me ba',
        'kilala mo pa rin ako', 'kilala mo pa rin ba ako'
    ]
    
    # Check if message contains any of these phrases
    for phrase in memory_questions:
        if phrase in message_clean:
            return True
    
    # Check for questions about bot's capabilities (general, not mode-specific)
    capability_questions = [
        'ano ang kaya mo', 'what can you do', 'ano ang pwede mo gawin',
        'what are you capable of', 'ano ang functions mo'
    ]
    
    for phrase in capability_questions:
        if phrase in message_clean:
            return True
    
    return False


def build_contextual_prompt(conversations, latest_input):
    """
    Build contextual prompt with conversation history.
    This ensures the chatbot remembers previous conversations.
    
    Args:
        conversations: List of previous conversations from database
        latest_input: Current user message
    
    Returns:
        Formatted prompt with conversation history
    """
    if not conversations:
        return latest_input
    
    # Get last 10 conversations (to avoid token limits while maintaining context)
    recent = conversations[-10:]
    formatted = []
    
    # Add conversation history context header
    formatted.append("=== CONVERSATION HISTORY ===")
    
    for convo in recent:
        user_msg = convo[1] if len(convo) > 1 else None
        bot_msg = convo[2] if len(convo) > 2 else None
        
        if user_msg:
            formatted.append(f"User: {user_msg}")
        if bot_msg:
            formatted.append(f"Assistant: {bot_msg}")
    
    formatted.append("=== END CONVERSATION HISTORY ===")
    formatted.append("")  # Empty line for separation
    formatted.append(f"User: {latest_input}")
    formatted.append("Assistant:")
    
    return "\n".join(formatted)


def stream_response_text(text: str, stream_callback=None, chunk_size: int = 120, delay: float = 0.02):
    """
    Send response text to client in chunks via provided callback.
    """
    if not stream_callback or not text:
        return
    
    clean_text = text or ""
    stream_callback('stream_start', {})
    
    for i in range(0, len(clean_text), chunk_size):
        chunk = clean_text[i:i + chunk_size]
        if chunk:
            stream_callback('stream_chunk', {'text': chunk})
            if delay and delay > 0:
                time.sleep(delay)
    
    stream_callback('stream_complete', {'full_text': clean_text})


# initialize the app
app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*")

@app.route('/', methods=['GET'])
def index():
    session_id = request.args.get('session_id') or generate_session_id()
    conversations = get_conversation(session_id)
    # Get user profile for the session to include in conversation data
    existing_profile = get_user_profile(session_id)
    
    # Enhance conversations with profile info for frontend
    enhanced_conversations = []
    for conv in conversations:
        # Format: (id, user_input, bot_response, timestamp, session_id, feedback, mode, data_sources, web_results)
        enhanced_conv = list(conv)
        # Add profile info if available (for mode badges)
        if existing_profile:
            enhanced_conv.append(existing_profile)
        else:
            enhanced_conv.append(None)
        enhanced_conversations.append(enhanced_conv)
    
    # Get current model being used
    current_model = os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL)
    
    return render_template('index.html', 
                          conversations=enhanced_conversations, 
                          session_id=session_id,
                          version=GOVADVISOR_VERSION,
                          model=current_model)


def process_chat_flow(data, stream_callback=None):
    if not data:
        return {'error': 'Invalid request payload.'}, 400
    
    user_input = data.get('text')
    session_id = data.get('session_id')
    include_context = data.get('include_context', False)
    force_mode = data.get('mode')  # Optional: force specific mode

    if not session_id:
        return {'error': 'Session ID is required'}, 400
    
    if not user_input:
        return {'error': 'Message text is required.'}, 400
    
    conversations_before = get_conversation(session_id)
    
    # STEP 0.5: Extract and save user profile if mentioned
    user_profile = extract_profile_from_message(user_input)
    existing_profile = get_user_profile(session_id)
    profile_saved = False
    rating_analysis = None  # Initialize to avoid UnboundLocalError
    
    def stream_output(text):
        stream_response_text(text, stream_callback)
    
    # Check if this is a new introduction (user just introduced themselves)
    is_new_introduction = False
    if user_profile:
        # Check if this is updating an existing profile or a new one
        was_existing = existing_profile is not None
        # Save profile (update or insert)
        save_user_profile(
            session_id,
            user_profile['role'],
            user_profile['scope'],
            user_profile['level']
        )
        existing_profile = user_profile  # Use new profile
        profile_saved = True
        # If there was no existing profile, this is a new introduction
        if not was_existing:
            is_new_introduction = True
    elif not existing_profile:
        # Check if profile is provided from localStorage (from frontend)
        profile_from_storage = data.get('profile_from_storage')
        if profile_from_storage and isinstance(profile_from_storage, dict):
            # Use profile from localStorage
            save_user_profile(
                session_id,
                profile_from_storage.get('role'),
                profile_from_storage.get('scope'),
                profile_from_storage.get('level')
            )
            existing_profile = {
                'role': profile_from_storage.get('role'),
                'scope': profile_from_storage.get('scope'),
                'level': profile_from_storage.get('level')
            }
            profile_saved = True
        else:
            # Try to extract from conversation history if not in current message
            if conversations_before:
                for conv in conversations_before[-5:]:  # Check last 5 messages
                    profile = extract_profile_from_message(conv[1])  # user_input is index 1
                    if profile:
                        save_user_profile(
                            session_id,
                            profile['role'],
                            profile['scope'],
                            profile['level']
                        )
                        existing_profile = profile
                        profile_saved = True
                        break
    
    # STEP 0.3: Check if user just introduced themselves (new introduction)
    if is_new_introduction and user_profile:
        # Provide warm acknowledgment and welcome message
        role_display = user_profile.get('role', '')
        scope_display = user_profile.get('scope', '')
        level_display = user_profile.get('level', '')
        
        # Format the acknowledgment message
        if scope_display and scope_display != 'National':
            location_text = f"ng {scope_display}"
        else:
            location_text = ""
        
        # Personalized greeting based on role
        role_greeting = {
            'Governor': 'Gobernador',
            'Mayor': 'Alkalde',
            'Senator': 'Senador',
            'Congressman': 'Kongresista',
            'Congresswoman': 'Kongresista',
            'President': 'Pangulo',
            'Vice President': 'Bise Pangulo'
        }.get(role_display, role_display)
        
        bot_response = (
            f"Magandang araw po, {role_greeting}{' ' + location_text if location_text else ''}!\n\n"
            f"Salamat po sa pagpapakilala. Nakilala ko na po kayo bilang **{role_display}**"
            f"{' ng ' + scope_display if scope_display and scope_display != 'National' else ''}.\n\n"
            "Ako si **GovAdvisor**, inyong Strategic Governance & Public Sentiment Assistant. "
            "Nandito ako upang tumulong sa inyo sa:\n\n"
            "**Mga Serbisyo na Maari Kong Ibigay:**\n"
            "• Public sentiment analysis at pag-unawa sa concerns ng inyong constituents\n"
            "• Policy explanation at guidance sa mga batas at ordinansa\n"
            "• Drafting ng neutral na memos, announcements, at speeches\n"
            "• Governance Q&A at procedural guidance\n"
            "• Strategic suggestions para sa service improvements\n\n"
            "Paano ko po kayo matutulungan ngayon? Mayroon po ba kayong partikular na katanungan o paksa na nais talakayin?"
        )
        
        save_conversation(user_input, bot_response, session_id)
        
        conversations = get_conversation(session_id)
        last_conversation = conversations[-1] if conversations else None
        timestamp = last_conversation[3] if last_conversation else None
        message_id = last_conversation[0] if last_conversation else None
        
        response_data = {
            'response': bot_response,
            'timestamp': timestamp,
            'message_id': message_id,
            'mode': None,
            'confidence': 1.0,
            'needs_clarification': False,
            'data_sources': []
        }
        
        # Mark that profile was saved
        response_data['profile_saved'] = True
        response_data['profile'] = existing_profile
        
        stream_output(bot_response)
        return response_data, 200
    
    # STEP 0: Check if user is asking about their rating
    if is_asking_about_rating(user_input) and existing_profile:
        # User is asking about rating - generate and show rating analysis
        rating_analysis = fetch_rating_analysis(
            existing_profile['role'],
            existing_profile['scope']
        )
        
        if rating_analysis:
            bot_response = rating_analysis
        else:
            # Use standard error message template for web search errors
            bot_response = "May issue sa pagkuha ng web data ngayon. Subukan natin ulit mamaya."
        
        save_conversation(user_input, bot_response, session_id)
        
        conversations = get_conversation(session_id)
        last_conversation = conversations[-1] if conversations else None
        timestamp = last_conversation[3] if last_conversation else None
        message_id = last_conversation[0] if last_conversation else None
        
        response_data = {
            'response': bot_response,
            'timestamp': timestamp,
            'message_id': message_id,
            'mode': None,
            'confidence': 1.0,
            'needs_clarification': False,
            'rating_shown': True,
            'data_sources': []
        }
        
        if existing_profile:
            response_data['profile'] = existing_profile
        
        stream_output(bot_response)
        return response_data, 200
    elif is_asking_about_rating(user_input) and not existing_profile:
        # User asking about rating but no profile yet
        bot_response = (
            "Para makita ko ang inyong approval rating, kailangan ko muna malaman ang inyong role at sakop. "
            "Pakilala po muna kayo nang maikli—ano ang role ninyo at ano ang sakop ninyo?"
        )
        
        save_conversation(user_input, bot_response, session_id)
        
        conversations = get_conversation(session_id)
        last_conversation = conversations[-1] if conversations else None
        timestamp = last_conversation[3] if last_conversation else None
        message_id = last_conversation[0] if last_conversation else None
        
        response_data = {
            'response': bot_response,
            'timestamp': timestamp,
            'message_id': message_id,
            'mode': None,
            'confidence': 1.0,
            'needs_clarification': False,
            'data_sources': []
        }
        stream_output(bot_response)
        return response_data, 200
    
    # STEP 0.4: Check if user is asking bot to introduce itself
    if is_asking_bot_to_introduce(user_input):
        # Provide proper bot introduction
        bot_response = (
            "Ako si **GovAdvisor**, isang advanced Strategic Governance & Public Sentiment Assistant. "
            "Ako ay dinisenyo upang suportahan ang mga elected officials tulad ng Senators, Congressmen, "
            "Governors, Mayors, at kanilang senior staff.\n\n"
            "**Aking Role:**\n"
            "- Tumulong sa inyo na mag-govern nang responsableng paraan\n"
            "- Unawain ang public concerns at sentiment\n"
            "- Magbigay ng malinaw na komunikasyon at informed decisions\n"
            "- Mag-explain ng laws, ordinances, at government programs\n"
            "- Mag-draft ng neutral na memos, announcements, at speeches\n"
            "- Magbigay ng governance-focused suggestions para sa service improvements\n\n"
            "**Aking Scope:**\n"
            "- Public sentiment analysis gamit ang web data\n"
            "- Policy explanation at guidance\n"
            "- Drafting ng service-oriented content\n"
            "- Governance Q&A at procedural guidance\n\n"
            "Hindi ako political campaign strategist—ako ay governance assistant na nakatutok sa "
            "transparency, public service, at good governance.\n\n"
            "Para mas makapag-serve ako nang maayos, pakilala po muna kayo nang maikli—ano ang role ninyo at ano ang sakop ninyo?"
        )
        
        save_conversation(user_input, bot_response, session_id)
        
        conversations = get_conversation(session_id)
        last_conversation = conversations[-1] if conversations else None
        timestamp = last_conversation[3] if last_conversation else None
        message_id = last_conversation[0] if last_conversation else None
        
        response_data = {
            'response': bot_response,
            'timestamp': timestamp,
            'message_id': message_id,
            'mode': None,
            'confidence': 1.0,
            'needs_clarification': False,
            'data_sources': []
        }
        
        # Include profile if exists
        if existing_profile:
            response_data['profile'] = existing_profile
        
        stream_output(bot_response)
        return response_data, 200
    
    # STEP 0.5: Check if it's a simple greeting or conversational question - skip mode classification
    if is_simple_greeting(user_input) or is_conversational_question(user_input):
        # For greetings, provide personalized response if profile exists
        if is_simple_greeting(user_input) and existing_profile:
            # Personalized greeting with user's name/role
            role_display = existing_profile.get('role', '')
            scope_display = existing_profile.get('scope', '')
            
            # Extract name from user input if available (for more personal touch)
            # Look for patterns like "ako si [Name]" in the original user input
            user_name = None
            if user_input:
                import re
                # Pattern: "ako si [Name]" or "I'm [Name]" or "ang pangalan ko ay [Name]"
                name_patterns = [
                    r'ako\s+si\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*(?:\s+[A-Z]\.?)*)',  # "ako si Juanito Victor C. Remulla"
                    r"i'?m\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*(?:\s+[A-Z]\.?)*)",  # "I'm John Doe"
                    r'pangalan\s+ko\s+ay\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*(?:\s+[A-Z]\.?)*)',  # "pangalan ko ay..."
                ]
                
                for pattern in name_patterns:
                    match = re.search(pattern, user_input, re.IGNORECASE)
                    if match:
                        potential_name = match.group(1).strip()
                        # Make sure it's not a role word
                        if potential_name and len(potential_name) > 2:
                            role_words = ['governor', 'mayor', 'senator', 'congressman', 'president', 'gobernador', 'alkalde']
                            if not any(role in potential_name.lower() for role in role_words):
                                user_name = potential_name
                                break
            
            # Format greeting
            if scope_display and scope_display != 'National':
                location_text = f" ng {scope_display}"
            else:
                location_text = ""
            
            role_greeting = {
                'Governor': 'Gobernador',
                'Mayor': 'Alkalde',
                'Senator': 'Senador',
                'Congressman': 'Kongresista',
                'Congresswoman': 'Kongresista',
                'President': 'Pangulo',
                'Vice President': 'Bise Pangulo'
            }.get(role_display, role_display)
            
            # Use name if available, otherwise use role
            if user_name:
                greeting_name = user_name
            else:
                greeting_name = f"{role_greeting}{location_text}"
            
            bot_response = (
                f"Magandang araw po, {greeting_name}!\n\n"
                f"Paano ko po kayo matutulungan ngayon? Mayroon po ba kayong partikular na katanungan o paksa na nais talakayin?"
            )
        else:
            # For conversational questions or greetings without profile, use LLM
            base_prompt = build_contextual_prompt(conversations_before, user_input) if conversations_before else user_input
            # Pass profile to get_bot_response - it will add profile context to prevent asking for introduction
            bot_response = get_bot_response(base_prompt, mode=None, user_profile=existing_profile)
        
        save_conversation(user_input, bot_response, session_id)
        
        conversations = get_conversation(session_id)
        last_conversation = conversations[-1] if conversations else None
        timestamp = last_conversation[3] if last_conversation else None
        message_id = last_conversation[0] if last_conversation else None
        
        response_data = {
            'response': bot_response,
            'timestamp': timestamp,
            'message_id': message_id,
            'mode': None,
            'confidence': 1.0,
            'needs_clarification': False,
            'data_sources': []
        }
        
        # Include profile if exists
        if existing_profile:
            response_data['profile'] = existing_profile
        
        stream_output(bot_response)
        return response_data, 200
    
    # STEP 1: Classify user intent
    if force_mode:
        # User manually selected mode, skip classification
        classification = {
            "mode": force_mode,
            "confidence": 1.0,
            "reasoning": "User selected mode"
        }
    else:
        # Pass conversation history for better context awareness
        classification = llmClassifyMode(user_input, conversation_history=conversations_before)
    
    # STEP 2: Check confidence
    if should_ask_for_clarification(classification):
        # Return clarification message instead of processing
        # Pass user profile so clarification can be personalized
        clarification_msg = generate_clarification_message(classification, user_profile=existing_profile)
        
        # Save the clarification message
        save_conversation(user_input, clarification_msg, session_id)
        
        conversations = get_conversation(session_id)
        last_conversation = conversations[-1] if conversations else None
        timestamp = last_conversation[3] if last_conversation else None
        message_id = last_conversation[0] if last_conversation else None
        
        response_data = {
            'response': clarification_msg,
            'timestamp': timestamp,
            'message_id': message_id,
            'mode': classification['mode'],
            'confidence': classification['confidence'],
            'needs_clarification': True,
            'data_sources': []
        }
        
        # Include profile info if exists
        if existing_profile:
            response_data['profile'] = existing_profile
        
        stream_output(clarification_msg)
        return response_data, 200
    
    # STEP 3: Proceed with classification
    detected_mode = classification['mode']
    confidence = classification['confidence']
    
    # STEP 4: Build context - always include if conversations exist
    # This ensures the chatbot remembers previous conversations in the session
    if conversations_before:
        # Always include context when there's conversation history
        base_prompt = build_contextual_prompt(conversations_before, user_input)
    else:
        # No previous conversations, use user input directly
        base_prompt = user_input
    
    # STEP 4.5: Perform web search if needed
    web_results_raw = None
    enable_web_search = data.get('enable_web_search', True)  # Can be disabled by frontend
    
    # Check if this is a personal information query (birthday, age, background, etc.)
    user_lower = user_input.lower()
    personal_info_keywords = [
        'kaarawan', 'birthday', 'kapanganakan', 'edad', 'age', 'old',
        'background', 'educational', 'education', 'nag-aral', 'study',
        'achievements', 'accomplishments', 'degree', 'sino ako', 'who am i'
    ]
    is_personal_info_query = any(keyword in user_lower for keyword in personal_info_keywords)
    
    # Enhance search query with user profile info if available
    # Location is added to query string and as parameter for SerpAPI
    search_query = user_input
    if existing_profile:
        # For personal info queries, include role and location for better search results
        if is_personal_info_query:
            role = existing_profile.get('role', '')
            scope = existing_profile.get('scope', '')
            if role and scope:
                # Translate Filipino keywords to English for better search results
                query_translation = {
                    'kaarawan': 'birthday',
                    'kapanganakan': 'birthday',
                    'kelan ang kaarawan': 'birthday',
                    'edad': 'age',
                    'ilan taon': 'age',
                    'background': 'background',
                    'educational background': 'education',
                    'nag-aral': 'education',
                    'achievements': 'achievements',
                    'accomplishments': 'accomplishments'
                }
                
                # Try to translate the query to English for better search results
                translated_query = user_input
                for fil, eng in query_translation.items():
                    if fil in user_lower:
                        translated_query = eng
                        break
                
                # Format: "Governor of Cavite birthday" for better English search results
                if scope != 'National':
                    formatted_location = format_location_for_search(scope)
                    search_query = f"{role} of {scope} {translated_query} {formatted_location}"
                else:
                    search_query = f"{role} {translated_query} Philippines"
        elif existing_profile.get('scope') and existing_profile['scope'] != 'National':
            # For other queries, just add location
            formatted_location = format_location_for_search(existing_profile['scope'])
            search_query = f"{user_input} {formatted_location}"
    
    # Track if web search was attempted and if it failed
    web_search_attempted = False
    web_search_failed = False
    
    if enable_web_search and should_perform_web_search(user_input, mode=detected_mode):
        web_search_attempted = True
        # Determine search type based on mode
        # Note: Location is already included in search_query, so we don't pass location parameter
        # Use queued search functions for rate limiting and caching
        cache_category = build_cache_category(
            mode=detected_mode,
            query=search_query
        )
        try:
            if detected_mode == "sentiment":
                # Use Google News for sentiment analysis (with rate limiting)
                # Use past day (qdr:d) for the freshest news
                # Enable async for faster response (will fallback to sync if needed)
                web_results_raw = queued_search_google_news(
                    search_query,
                    location=None,
                    num_results=5,
                    cache_category=cache_category,
                    tbs="qdr:d",  # Past day for most recent news
                    use_async=True  # Use async for faster response
                )
            else:
                # Regular Google search for other modes (with rate limiting)
                # Enable async for faster response (will fallback to sync if needed)
                web_results_raw = queued_search_web(
                    search_query,
                    location=None,
                    num_results=5,
                    cache_category=cache_category,
                    use_async=True  # Use async for faster response
                )
        except Exception as e:
            # Web search error occurred - log for debugging but don't show raw error to user
            print(f"[ERROR] Web search failed: {e}")
            web_search_failed = True
            web_results_raw = None
            # Note: Exception details are logged but not shown to users
    
    # STEP 4.6: Handle web search errors with user-friendly message
    if web_search_failed:
        # Show user-friendly error message instead of raw backend errors
        bot_response = (
            "May issue sa pagkuha ng web data ngayon. Subukan natin ulit mamaya."
        )
        
        # Prepare data sources info (empty since web search failed)
        data_sources = []
        
        save_conversation(user_input, bot_response, session_id, mode=detected_mode, data_sources=data_sources, web_results=None)
        
        conversations = get_conversation(session_id)
        last_conversation = conversations[-1] if conversations else None
        timestamp = last_conversation[3] if last_conversation else None
        message_id = last_conversation[0] if last_conversation else None
        
        response_data = {
            'response': bot_response,
            'timestamp': timestamp,
            'message_id': message_id,
            'mode': detected_mode,
            'confidence': confidence,
            'needs_clarification': False,
            'data_sources': data_sources,
            'web_results': None  # No web results since search failed
        }
        
        if existing_profile:
            response_data['profile'] = existing_profile
        
        stream_output(bot_response)
        return response_data, 200
    
    # STEP 5: Get bot response with mode context and web results
    bot_response = get_bot_response(
        base_prompt, 
        mode=detected_mode,
        web_results_raw=web_results_raw,
        search_query=search_query if web_results_raw else None,
        user_profile=existing_profile  # Pass profile so LLM knows who user is
    )
    
    # Prepare data sources info for mode badges (before saving conversation)
    data_sources = []
    if web_results_raw and not web_search_failed:
        if detected_mode == "sentiment":
            data_sources = ["Web Search", "News"]
        else:
            data_sources = ["Web Search"]
    
    # Rating is now accessed via the Rating button, not automatically shown
    # STEP 6: Save conversation with mode, data_sources, and web_results
    save_conversation(user_input, bot_response, session_id, mode=detected_mode, data_sources=data_sources, web_results=web_results_raw if web_results_raw and not web_search_failed else None)
    
    # STEP 7: Return response with mode info
    conversations = get_conversation(session_id)
    last_conversation = conversations[-1] if conversations else None
    timestamp = last_conversation[3] if last_conversation else None
    message_id = last_conversation[0] if last_conversation else None
    
    # Prepare response with profile info if saved
    response_data = {
        'response': bot_response,
        'timestamp': timestamp,
        'message_id': message_id,
        'mode': detected_mode,
        'confidence': confidence,
        'needs_clarification': False,
        'data_sources': data_sources,
        'web_results': web_results_raw if web_results_raw and not web_search_failed else None
    }
    
    # Include profile info if it was saved or exists
    if profile_saved and existing_profile:
        response_data['profile_saved'] = True
        response_data['profile'] = existing_profile
    elif existing_profile:
        response_data['profile'] = existing_profile
    
    stream_output(bot_response)
    return response_data, 200


@app.route('/chat', methods=['POST'])
def chat():
    data = request.get_json()
    response_data, status_code = process_chat_flow(data)
    return jsonify(response_data), status_code


@socketio.on('send_message')
def handle_socket_message(data):
    temp_id = data.get('temp_id') or str(uuid.uuid4())
    sid = request.sid
    
    def stream_callback(event, payload=None):
        payload = payload or {}
        payload.setdefault('temp_id', temp_id)
        socketio.emit(event, payload, room=sid)
    
    try:
        response_data, status_code = process_chat_flow(data, stream_callback=stream_callback)
        if status_code != 200:
            error_msg = response_data.get('error', 'Something went wrong.')
            socketio.emit('stream_error', {'temp_id': temp_id, 'error': error_msg}, room=sid)
        else:
            response_data['temp_id'] = temp_id
            socketio.emit('stream_final', response_data, room=sid)
    except Exception as exc:
        print(f"WebSocket processing error: {exc}")
        socketio.emit('stream_error', {
            'temp_id': temp_id,
            'error': 'An internal error occurred. Please try again.'
        }, room=sid)
    
   

@app.route('/chat/regenerate', methods=['POST'])
def regenerate_chat():
    data = request.get_json()
    session_id = data.get('session_id')
    prompt = data.get('text')
    include_context = data.get('include_context', False)

    if not session_id or not prompt:
        return jsonify({'error': 'Session ID and prompt are required'}), 400

    # Always include context when conversation history exists
    conversations_before = get_conversation(session_id)
    if conversations_before:
        prompt_to_send = build_contextual_prompt(conversations_before, prompt)
    else:
        prompt_to_send = prompt

    # Get user profile if exists
    existing_profile = get_user_profile(session_id)
    
    bot_response = get_bot_response(prompt_to_send, user_profile=existing_profile)
    save_conversation(prompt, bot_response, session_id)

    conversations = get_conversation(session_id)
    last_conversation = conversations[-1] if conversations else None
    timestamp = last_conversation[3] if last_conversation else None
    message_id = last_conversation[0] if last_conversation else None

    return jsonify({
        'response': bot_response,
        'timestamp': timestamp,
        'message_id': message_id
    })


@app.route('/chat/rating', methods=['POST'])
def get_rating_endpoint():
    """
    Fetch latest approval rating from internet and return formatted analysis.
    Always fetches fresh data from web search (not cached).
    """
    data = request.get_json()
    session_id = data.get('session_id')
    
    if not session_id:
        return jsonify({'error': 'Session ID is required'}), 400
    
    # Get user profile
    existing_profile = get_user_profile(session_id)
    
    if not existing_profile:
        return jsonify({
            'success': False,
            'error': 'Profile not found. Please introduce yourself first.'
        }), 400
    
    # Fetch latest rating from internet (always fresh)
    try:
        rating_analysis = fetch_rating_analysis(
            existing_profile['role'],
            existing_profile['scope']
        )
        
        if rating_analysis:
            # Save as conversation
            user_input = f"Show my approval rating"
            save_conversation(user_input, rating_analysis, session_id)
            
            conversations = get_conversation(session_id)
            last_conversation = conversations[-1] if conversations else None
            timestamp = last_conversation[3] if last_conversation else None
            message_id = last_conversation[0] if last_conversation else None
            
            return jsonify({
                'success': True,
                'response': rating_analysis,
                'timestamp': timestamp,
                'message_id': message_id
            })
        else:
            # Use standard error message template for web search errors
            error_message = "May issue sa pagkuha ng web data ngayon. Subukan natin ulit mamaya."
            save_conversation(user_input, error_message, session_id)
            
            conversations = get_conversation(session_id)
            last_conversation = conversations[-1] if conversations else None
            timestamp = last_conversation[3] if last_conversation else None
            message_id = last_conversation[0] if last_conversation else None
            
            return jsonify({
                'success': False,
                'response': error_message,
                'timestamp': timestamp,
                'message_id': message_id
            })
    except Exception as e:
        print(f"Error fetching rating: {e}")
        return jsonify({
            'success': False,
            'error': 'Failed to fetch rating. Please try again later.'
        }), 500


@app.route('/chat/clarify', methods=['POST'])
def clarify_mode():
    """
    Handle user's mode selection after clarification.
    Used when user manually selects a mode after being asked to clarify.
    """
    data = request.get_json()
    user_input = data.get('text')  # Original user message
    selected_mode = data.get('mode')  # User's selected mode
    session_id = data.get('session_id')
    
    if not session_id or not selected_mode:
        return jsonify({'error': 'Session ID and mode are required'}), 400
    
    valid_modes = ["sentiment", "policy", "draft", "governance_qa"]
    if selected_mode not in valid_modes:
        return jsonify({'error': 'Invalid mode. Must be one of: sentiment, policy, draft, governance_qa'}), 400
    
    # Get conversation history
    conversations_before = get_conversation(session_id)
    
    # Get user profile if exists
    existing_profile = get_user_profile(session_id)
    
    # Build prompt with context
    if conversations_before:
        base_prompt = build_contextual_prompt(conversations_before, user_input)
    else:
        base_prompt = user_input
    
    # Process with forced mode (user selected) - pass profile so LLM knows user
    bot_response = get_bot_response(base_prompt, mode=selected_mode, user_profile=existing_profile)
    save_conversation(user_input, bot_response, session_id)
    
    conversations = get_conversation(session_id)
    last_conversation = conversations[-1] if conversations else None
    timestamp = last_conversation[3] if last_conversation else None
    message_id = last_conversation[0] if last_conversation else None
    
    return jsonify({
        'response': bot_response,
        'timestamp': timestamp,
        'message_id': message_id,
        'mode': selected_mode,
        'confidence': 1.0,
        'needs_clarification': False
    })


@app.route('/history',methods=['GET'])
def history():
    session_id = request.args.get('session_id')
    conversations = get_conversation(session_id)
    # return the conversation to the client
    return jsonify({'conversations': conversations})


@app.route('/sessions',methods=['GET'])
def sessions():
    sessions = get_all_sessions()
    return jsonify({'sessions': sessions})


@app.route('/sessions/<session_id>',methods=['DELETE'])
def delete_session_route(session_id):
    delete_session(session_id)
    return jsonify({'success': True, 'message': 'Session deleted successfully'})

@app.route('/sessions/<session_id>',methods=['PUT'])
def update_session_little_route(session_id):
    data = request.get_json()
    new_title = data.get('title')
    update_session_title(session_id,new_title)
    return jsonify({'success': True, 'message': 'Session title updated successfully'})


@app.route('/feedback', methods=['POST'])
def feedback():
    data = request.get_json()
    message_id = data.get('message_id')
    feedback_value = data.get('feedback')

    if message_id is None or feedback_value not in ('up', 'down', None):
        return jsonify({'error': 'Invalid feedback data'}), 400

    update_feedback(message_id, feedback_value)
    return jsonify({'success': True})


@app.route('/export/<session_id>', methods=['GET'])
def export_session(session_id):
    conversations = get_conversation(session_id)
    if not conversations:
        return jsonify({'error': 'No conversation found'}), 404

    lines = []
    for convo in conversations:
        timestamp = convo[3]
        user_msg = convo[1]
        bot_msg = convo[2]
        lines.append(f"[{timestamp}] You: {user_msg}\n[{timestamp}] Bot: {bot_msg}\n")

    export_content = "\n".join(lines)
    return Response(
        export_content,
        mimetype='text/plain',
        headers={'Content-Disposition': f'attachment; filename=session-{session_id}.txt'}
    )



if __name__ == '__main__':
    init_database()
    socketio.run(app, debug=True, port=5001)



    