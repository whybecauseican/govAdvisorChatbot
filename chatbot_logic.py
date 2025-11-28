from llm_client import DEFAULT_OPENAI_MODEL, get_openai_client

def load_system_instruction():
    try:
        with open("system_instruction.txt", "r", encoding="utf-8") as file:
            return file.read()
    except FileNotFoundError:
        print("Warning: File not found.")
        return "You are **GovAdvisor**, an advanced Strategic Governance & Public Sentiment Assistant. Your role is to support elected officials such as Senators, Congressmen, Governors, Mayors, and their senior staff. Always communicate with professionalism, clarity, and neutrality. Provide strategic insights, policy guidance, data-driven explanations, and scenario-based recommendations. Maintain a respectful, helpful tone at all times."
    except Exception as e:
        print(f"Error:{e}")
        return None

SYSTEM_PROMPT = load_system_instruction()
CHAT_MODEL = DEFAULT_OPENAI_MODEL
openai_client = get_openai_client()


def get_bot_response(user_input, mode=None, web_results=None, web_results_raw=None, search_query=None, user_profile=None):
    """
    Get bot response with optional mode and web results context.
    
    Args:
        user_input: User's message
        mode: Optional mode (sentiment, policy, draft, governance_qa)
        web_results: Optional formatted web search results (string)
        web_results_raw: Optional raw web search results (list of dicts)
        search_query: Optional original search query
        user_profile: Optional user profile dict with role, scope, level
    
    Returns:
        str: Bot response text (includes transparency message if needed)
    """
    # Build prompt with user profile context if provided
    profile_context = ""
    if user_profile and user_profile.get('role') and user_profile.get('scope'):
        profile_context = f"\n\n[USER PROFILE]\nYou are speaking with: {user_profile['role']} of {user_profile['scope']} ({user_profile.get('level', 'Local')} level).\nYou already know this user's identity - do NOT ask for introduction.\n"
    
    # Build prompt with mode context if provided
    if mode:
        mode_context = f"\n\n[MODE: {mode.upper()}]\nPlease respond according to {mode} mode guidelines from the system prompt.\n"
    else:
        mode_context = ""
    
    # Process web results with confidence evaluation
    web_results_text = web_results
    transparency_msg = None
    
    if web_results_raw:
        # For sentiment mode, use advanced multi-step summarization
        if mode == "sentiment":
            from advanced_summarizer import advanced_summarize
            try:
                # Use advanced three-step summarization for consultant-level analysis
                # Use search_query if available (includes location context), otherwise use user_input
                query_for_summary = search_query if search_query else user_input
                web_results_text = advanced_summarize(
                    web_results_raw, 
                    user_query=query_for_summary,
                    user_profile=user_profile
                )
                # Still evaluate confidence for transparency message
                from web_confidence import format_web_results_with_confidence
                _, transparency_msg = format_web_results_with_confidence(
                    web_results_raw, 
                    query=search_query
                )
            except Exception as e:
                print(f"Error in advanced summarization, falling back to standard format: {e}")
                # Fallback to standard formatting if advanced summarizer fails
                from web_confidence import format_web_results_with_confidence
                formatted_results, transparency_msg = format_web_results_with_confidence(
                    web_results_raw, 
                    query=search_query
                )
                web_results_text = formatted_results
        else:
            # For other modes, use standard formatting
            from web_confidence import format_web_results_with_confidence
            formatted_results, transparency_msg = format_web_results_with_confidence(
                web_results_raw, 
                query=search_query
            )
            web_results_text = formatted_results
    elif web_results:
        # If we only have formatted string, we can't evaluate confidence
        # But we can still pass it through
        web_results_text = web_results
    
    # Add transparency instruction to prompt if low confidence
    if transparency_msg:
        transparency_instruction = f"\n\n[IMPORTANT]: Include this transparency message at the START of your response: {transparency_msg}"
    else:
        transparency_instruction = ""
    
    # Combine all parts - profile context first so LLM knows who user is
    # Note: user_input already contains conversation history if context was built in app.py
    if web_results_text:
        full_prompt = f"{profile_context}{web_results_text}{mode_context}{transparency_instruction}\n\n{user_input}"
    else:
        full_prompt = f"{profile_context}{mode_context}{transparency_instruction}\n\n{user_input}"
    
    # Generate response using OpenAI chat completions
    try:
        completion = openai_client.chat.completions.create(
            model=CHAT_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": full_prompt},
            ],
            temperature=0.4,
        )
        initial_response = completion.choices[0].message.content.strip()
    except Exception as e:
        print(f"Error generating response via OpenAI: {e}")
        return "I'm currently unable to generate a response. Please try again shortly."
    
    # STEP: Apply Critic Model (self-checking for bias, politicking, hallucinations)
    from response_critic import apply_critic
    try:
        final_response, critique_info = apply_critic(
            response=initial_response,
            user_query=user_input,
            mode=mode,
            web_results_raw=web_results_raw,
            user_profile=user_profile,
            auto_correct=True  # Auto-correct issues if found
        )
        
        # Log if issues were found and corrected
        if not critique_info.get("is_clean", True) and not critique_info.get("skipped", False):
            print(f"[CRITIC] Response quality check completed. Severity: {critique_info.get('severity', 'unknown')}")
        
        return final_response
    except Exception as e:
        print(f"Error in response critic, returning original response: {e}")
        # If critic fails, return original response (fail-safe)
        return initial_response




# while True:
#     user_input = input("Enter your message: ")
#     if user_input.lower()=='quit':
#         break

#     response = chat.send_message(user_input)

#     print(response.text)
    