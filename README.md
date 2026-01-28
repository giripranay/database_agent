# Database Agent

A natural language to SQL database agent using Model Context Protocol (MCP) and OpenAI/Gemini APIs.

Note: Readme File created using Guthub Copilot
## Features

- Convert natural language queries to SQL using AI models (OpenAI GPT-4 and Google Gemini)
- Execute SQL queries on PostgreSQL databases
- Interactive chat interface for database querying
- MCP server integration for database schema introspection
- Support for multiple AI providers

## Prerequisites

- Python 3.13+
- PostgreSQL database
- OpenAI API key
- Google Gemini API key
- Node.js (for MCP PostgreSQL server)

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd database_agent
```

2. Install dependencies using uv:
```bash
uv sync
```

3. Set up environment variables:
```bash
cp .env.example .env
```
Edit `.env` and add your API keys:
```
OPENAI_API_KEY=your_openai_api_key_here
GOOGLE_API_KEY=your_google_api_key_here
```

## Usage

### Running the Agent

```bash
uv run agent.py
```

The agent will connect to your PostgreSQL database and start an interactive chat session where you can ask natural language questions about your data.

### Example Queries

- "Show all customers who joined this year"
- "What's the total revenue by product category?"
- "List employees in the engineering department"
- "Find orders placed in the last 30 days"

### Configuration

Update the database connection string in `agent.py`:
```python
database_url = "postgresql://username:password@localhost:5432/database_name"
```

## Project Structure

- `agent.py` - Main agent with MCP multi-server client
- `db_tools.py` - MCP server for database operations
- `pyproject.toml` - Project dependencies and configuration
- `.env` - Environment variables (API keys)

## API Keys Setup

### OpenAI API Key
1. Visit [OpenAI API](https://platform.openai.com/api-keys)
2. Create a new API key
3. Add to `.env` file

### Google Gemini API Key
1. Visit [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Create a new API key
3. Add to `.env` file

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

## License

MIT License - see LICENSE file for details.