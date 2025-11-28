# GovAdvisor Chatbot

A Strategic Governance & Public Sentiment Assistant designed to support elected officials such as Senators, Congressmen, Governors, Mayors, and their senior staff.

## 🎯 Overview

GovAdvisor is an AI-powered chatbot that helps elected officials:
- Understand public concerns and sentiment through web analysis
- Get policy explanations and guidance on laws and ordinances
- Draft neutral memos, announcements, and speeches
- Receive governance Q&A and procedural guidance
- Access strategic suggestions for service improvements

## ✨ Features

- **Multi-mode Classification**: Automatically classifies user queries into sentiment analysis, policy explanation, drafting, or governance Q&A
- **Web Search Integration**: Real-time web search and news analysis for up-to-date information
- **User Profile Management**: Remembers user's role, scope, and location for personalized responses
- **Approval Rating Analysis**: Fetches and analyzes approval ratings for elected officials
- **Conversation History**: Maintains session-based conversation history
- **Real-time Streaming**: WebSocket support for real-time response streaming
- **Async Web Search**: Fast parallel web searches with rate limiting and caching

## 🚀 Getting Started

### Prerequisites

- Python 3.7+
- OpenAI API key
- SerpAPI key (for web search functionality)

### Installation

1. Clone the repository:
```bash
git clone <your-repo-url>
cd govAdvisorChatbot
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Set up environment variables:
Create a `.env` file in the root directory:
```env
OPENAI_API_KEY=your_openai_api_key_here
SERPAPI_KEY=your_serpapi_key_here
OPENAI_MODEL=gpt-4o-mini  # Optional: defaults to gpt-4o-mini
```

4. Initialize the database:
The database will be automatically initialized on first run.

5. Run the application:
```bash
python app.py
```

The application will be available at `http://localhost:5001`

## 📁 Project Structure

```
govAdvisorChatbot/
├── app.py                 # Main Flask application
├── chatbot_logic.py       # Core chatbot logic and LLM integration
├── database.py            # Database operations
├── mode_classifier.py     # Intent classification
├── web_search.py          # Web search functionality
├── web_search_queue.py    # Rate-limited web search queue
├── cache_utils.py         # TTL cache utility
├── user_profile.py        # User profile extraction and management
├── rating_extractor.py    # Approval rating extraction
├── rating_analyzer.py     # Rating analysis formatting
├── response_critic.py     # Response quality checking
├── advanced_summarizer.py # Advanced text summarization
├── web_confidence.py      # Web search confidence scoring
├── system_instruction.txt # System instructions for the LLM
├── requirements.txt       # Python dependencies
├── templates/             # HTML templates
└── static/                # Static files (CSS, JS)
```

## 🔧 Configuration

### Environment Variables

- `OPENAI_API_KEY`: Your OpenAI API key (required)
- `SERPAPI_KEY`: Your SerpAPI key for web search (required)
- `OPENAI_MODEL`: OpenAI model to use (default: `gpt-4o-mini`)

### Rate Limiting

The web search queue includes rate limiting to prevent API quota exhaustion:
- Default: 3 concurrent requests, 0.3s minimum interval
- Configurable via `web_search_queue.py`

### Caching

Web search results are cached with TTL (Time-To-Live) to reduce API calls:
- Default TTL: 1 hour
- Configurable via `cache_utils.py`

## 📚 API Endpoints

- `GET /` - Main chat interface
- `POST /chat` - Send chat message (JSON)
- `POST /chat/regenerate` - Regenerate last response
- `POST /chat/rating` - Get approval rating analysis
- `POST /chat/clarify` - Clarify user intent mode
- `GET /history` - Get conversation history
- `GET /sessions` - Get all sessions
- `DELETE /sessions/<session_id>` - Delete a session
- `PUT /sessions/<session_id>` - Update session title
- `POST /feedback` - Submit feedback on a response
- `GET /export/<session_id>` - Export conversation as text

## 🎨 Modes

The chatbot operates in four main modes:

1. **Sentiment Analysis** (`sentiment`): Analyzes public sentiment and concerns
2. **Policy Explanation** (`policy`): Explains laws, ordinances, and policies
3. **Drafting** (`draft`): Helps draft memos, announcements, and speeches
4. **Governance Q&A** (`governance_qa`): Answers governance and procedural questions

## 🔒 Security Notes

- Never commit `.env` files containing API keys
- The database file (`chatbot.db`) is excluded from version control
- Use environment variables for all sensitive configuration

## 📝 License

This project is developed by John Rey Luis A. Dasmariñas. All rights reserved.

## 🤝 Contributing

This is a personal project. If you're interested in contributing, feel free to open an issue or submit a pull request. Suggestions and feedback are always welcome!

## 📧 Contact

**John Rey Luis A. Dasmariñas**  
Email: jrldasmarinas@gmail.com

## 🙏 Acknowledgments

Built with Flask, OpenAI GPT models, and SerpAPI.

