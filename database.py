import sqlite3
import datetime
import uuid


def init_database():
    connection = sqlite3.connect('chatbot.db')
    cursor = connection.cursor()
    cursor.execute(
    "CREATE TABLE IF NOT EXISTS chat_history(id INTEGER PRIMARY KEY AUTOINCREMENT, user_input TEXT, bot_response TEXT, timestamp TEXT, session_id TEXT, feedback TEXT) "
    )

    # Add session_id column if it doesnt exist
    try:
        cursor.execute("ALTER TABLE chat_history ADD COLUMN session_id TEXT")
    except sqlite3.OperationalError:
        pass

    # Add feedback column if it doesn't exist
    try:
        cursor.execute("ALTER TABLE chat_history ADD COLUMN feedback TEXT")
    except sqlite3.OperationalError:
        pass
    
    # Add mode column if it doesn't exist
    try:
        cursor.execute("ALTER TABLE chat_history ADD COLUMN mode TEXT")
    except sqlite3.OperationalError:
        pass
    
    # Add data_sources column if it doesn't exist (store as JSON string)
    try:
        cursor.execute("ALTER TABLE chat_history ADD COLUMN data_sources TEXT")
    except sqlite3.OperationalError:
        pass
    
    # Add web_results column if it doesn't exist (store as JSON string)
    try:
        cursor.execute("ALTER TABLE chat_history ADD COLUMN web_results TEXT")
    except sqlite3.OperationalError:
        pass
    
    cursor.execute("CREATE TABLE IF NOT EXISTS sessions(session_id TEXT PRIMARY KEY, title TEXT, created_at TEXT)")
    
    # Add title column if it doesn't exist (for existing databases)
    try:
        cursor.execute("ALTER TABLE sessions ADD COLUMN title TEXT")
    except sqlite3.OperationalError:
        pass
    
    # Create user_profiles table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_profiles(
            session_id TEXT PRIMARY KEY,
            role TEXT,
            scope TEXT,
            level TEXT,
            updated_at TEXT,
            FOREIGN KEY(session_id) REFERENCES sessions(session_id)
        )
    """)

    connection.commit()
    connection.close()


def save_conversation(user_input, bot_response, session_id, mode=None, data_sources=None, web_results=None):
    """
    Save conversation to database.
    
    Args:
        user_input: User's message
        bot_response: Bot's response
        session_id: Session ID
        mode: Optional mode (sentiment, policy, draft, governance_qa)
        data_sources: Optional list of data sources (e.g., ["Web Search", "News"])
        web_results: Optional list of web search result dicts
    """
    import json
    connection = sqlite3.connect('chatbot.db')
    cursor = connection.cursor()
    get_timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute("SELECT COUNT(*) FROM chat_history WHERE session_id = ?",(session_id,))
    message_count = cursor.fetchone()[0]

    if message_count == 0:
        title = user_input[:50] if len(user_input) > 50 else user_input
        if len(user_input) > 50:
            title += '...'
        create_or_update_session_title(session_id,title)

    # Convert data_sources list to JSON string for storage
    data_sources_json = json.dumps(data_sources) if data_sources else None
    
    # Convert web_results list to JSON string for storage
    web_results_json = json.dumps(web_results) if web_results else None

    cursor.execute(
    "INSERT INTO chat_history(user_input, bot_response, timestamp, session_id, feedback, mode, data_sources, web_results) values(?, ?, ?, ?, ?, ?, ?, ?)",
    (user_input, bot_response, get_timestamp, session_id, None, mode, data_sources_json, web_results_json)
    )
    connection.commit()
    connection.close()


def generate_session_id():
    return str(uuid.uuid4()) 




def get_conversation(session_id):
    """
    Get conversation history for a session.
    
    Returns:
        List of tuples: (id, user_input, bot_response, timestamp, session_id, feedback, mode, data_sources, web_results)
        For old records without mode/data_sources/web_results, those fields will be None/[]
    """
    import json
    connection = sqlite3.connect('chatbot.db')
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM chat_history WHERE session_id = ? ORDER BY timestamp", (session_id,))
    conversations = cursor.fetchall()
    connection.close()
    
    # Parse data_sources and web_results JSON if present
    parsed_conversations = []
    for conv in conversations:
        # If conversation has mode/data_sources columns (new format)
        if len(conv) >= 8:
            mode = conv[6] if len(conv) > 6 else None
            data_sources_json = conv[7] if len(conv) > 7 else None
            web_results_json = conv[8] if len(conv) > 8 else None
            
            # Parse JSON strings back to lists/dicts
            data_sources = json.loads(data_sources_json) if data_sources_json else []
            web_results = json.loads(web_results_json) if web_results_json else []
            
            # Return in format: (id, user_input, bot_response, timestamp, session_id, feedback, mode, data_sources, web_results)
            parsed_conversations.append((conv[0], conv[1], conv[2], conv[3], conv[4], conv[5], mode, data_sources, web_results))
        else:
            # Old format - add None for mode and empty lists for data_sources and web_results
            parsed_conversations.append((conv[0], conv[1], conv[2], conv[3], conv[4], conv[5] if len(conv) > 5 else None, None, [], []))
    
    return parsed_conversations
    

def get_all_sessions():
    connection  = sqlite3.connect('chatbot.db')
    cursor = connection.cursor()

    cursor.execute("""
        SELECT DISTINCT h.session_id, COALESCE(s.title, 'New Chat') as title
        FROM chat_history h
        LEFT JOIN sessions s ON h.session_id = s.session_id
        WHERE h.session_id IS NOT NULL
        ORDER BY s.created_at DESC
    """)
    sessions = cursor.fetchall()
    connection.close()
    return [{'session_id': session[0], 'title': session[1]} for session in sessions]
    

def create_or_update_session_title(session_id,title):
    connection = sqlite3.connect('chatbot.db')
    cursor = connection.cursor()
    created_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute("SELECT session_id FROM sessions WHERE session_id = ?",(session_id,))
    exists = cursor.fetchone()

    if exists:
        cursor.execute("UPDATE sessions SET title = ? WHERE session_id = ?",(title, session_id))
    else:
        cursor.execute("INSERT INTO sessions(session_id, title, created_at) values(?, ?, ?)",(session_id,title,created_at))
    
    connection.commit()
    connection.close()


def delete_session(session_id):
    connection = sqlite3.connect('chatbot.db')
    cursor = connection.cursor()

    cursor.execute("DELETE FROM chat_history WHERE session_id = ?",(session_id,))

    cursor.execute("DELETE FROM sessions WHERE session_id = ?",(session_id,))
    connection.commit()
    connection.close()


def update_feedback(message_id, feedback):
    connection = sqlite3.connect('chatbot.db')
    cursor = connection.cursor()

    cursor.execute("UPDATE chat_history SET feedback = ? WHERE id = ?", (feedback, message_id))
    connection.commit()
    connection.close()


def update_session_title(session_id,new_title):
    connection = sqlite3.connect('chatbot.db')
    cursor =connection.cursor()

    cursor.execute("UPDATE sessions SET title = ? WHERE session_id = ?",(new_title,session_id))
    connection.commit()
    connection.close()


def save_user_profile(session_id, role, scope, level):
    """Save or update user profile for a session."""
    connection = sqlite3.connect('chatbot.db')
    cursor = connection.cursor()
    updated_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    cursor.execute("SELECT session_id FROM user_profiles WHERE session_id = ?", (session_id,))
    exists = cursor.fetchone()
    
    if exists:
        cursor.execute(
            "UPDATE user_profiles SET role = ?, scope = ?, level = ?, updated_at = ? WHERE session_id = ?",
            (role, scope, level, updated_at, session_id)
        )
    else:
        cursor.execute(
            "INSERT INTO user_profiles(session_id, role, scope, level, updated_at) VALUES (?, ?, ?, ?, ?)",
            (session_id, role, scope, level, updated_at)
        )
    
    connection.commit()
    connection.close()


def get_user_profile(session_id):
    """Get user profile for a session."""
    connection = sqlite3.connect('chatbot.db')
    cursor = connection.cursor()
    
    cursor.execute("SELECT role, scope, level FROM user_profiles WHERE session_id = ?", (session_id,))
    result = cursor.fetchone()
    connection.close()
    
    if result:
        return {
            'role': result[0],
            'scope': result[1],
            'level': result[2]
        }
    return None



    