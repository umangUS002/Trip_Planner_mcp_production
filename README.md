# Multi-Agent Travel Planner (LangGraph + MCP)

A multi-agent travel planning application built with **LangGraph**, **Groq**, **Streamlit**, and the **Model Context Protocol (MCP)**. A supervisor agent validates each request and routes work across specialist agents for flights, hotels, weather, budgeting, and day-by-day itineraries, with a human-in-the-loop approval step before producing the final travel plan.

## Architecture

- **`frontend.py`** — Streamlit web UI with session/thread management and human-in-the-loop approval.
- **`graph.py`** — LangGraph `StateGraph` orchestrating the agent workflow, with optional PostgreSQL checkpointing (`PostgresSaver`).
- **`agents.py`** — Specialist agent nodes: `supervisor_agent` (with input guardrail), `flight_agent`, `hotel_agent`, `weather_agent`, `budget_agent`, `itinerary_agent`, `human_approval_agent`, and `final_response_agent`.
- **`mcp_client.py`** — `MultiServerMCPClient` connecting to three MCP servers:
  - **Tavily MCP** (`streamable_http`) for hotel and accommodation search.
  - **Aviationstack MCP** (`stdio`) for airport and airline data.
  - **Custom Weather MCP** (`stdio`) via `custom_weather_mcp_server.py` for current weather and forecasts.
- **`custom_weather_mcp_server.py`** — Local FastMCP server wrapping the OpenWeatherMap API (`get_current_weather`, `get_forecast`).
- **`config.py`** — Environment variable loading and `ChatGroq` LLM initialization.
- **`state.py`** — `TravelState` schema shared across graph nodes.

## Prerequisites

- **Python 3.13+** (required by `aviationstack-mcp`)
- **[uv](https://docs.astral.sh/uv/)** package manager (for setting up `aviationstack-mcp`)
- **PostgreSQL** *(optional)* — only needed if you want persistent LangGraph checkpointing via `DATABASE_URL`

## Setup Steps

### 1. Clone the repository

```bash
git clone <your-repo-url>
cd Trip_Planner_mcp_production
```

### 2. Create and activate a virtual environment

On Windows (PowerShell):

```powershell
python -m venv langgraph_env
.\langgraph_env\Scripts\Activate.ps1
```

On macOS/Linux:

```bash
python3 -m venv langgraph_env
source langgraph_env/bin/activate
```

### 3. Install Python dependencies

This repository does not currently include a `requirements.txt`. Install the required packages directly:

```bash
pip install streamlit python-dotenv langchain-core langchain-groq langchain-mcp-adapters langgraph langgraph-checkpoint-postgres "psycopg[binary]" mcp requests
```

### 4. Set up the local MCP servers

`aviationstack-mcp/` is listed in `.gitignore`, so clone and sync it inside the project root:

```bash
git clone https://github.com/pradumnasaraf/aviationstack-mcp.git
cd aviationstack-mcp
uv sync
cd ..
```

Because `mcp_client.py` also launches `custom_weather_mcp_server.py` using the `aviationstack-mcp/.venv` Python interpreter (and that script imports `python-dotenv`), install `python-dotenv` into that environment as well:

```bash
uv pip install --python aviationstack-mcp/.venv/Scripts/python.exe python-dotenv
```

> **Note (macOS/Linux):** `mcp_client.py` currently points to the Windows path `aviationstack-mcp/.venv/Scripts/python.exe`. On macOS/Linux, update `python_exe` in `mcp_client.py` to `aviationstack-mcp/.venv/bin/python` (and use the same path in the `uv pip install` command above).

### 5. Configure environment variables

Create a `.env` file in the project root with the required API keys:

```env
GROQ_API_KEY=your_groq_api_key
TAVILY_API_KEY=your_tavily_api_key
AVIATION_STACK_API_KEY=your_aviationstack_api_key
OPENWEATHER_API_KEY=your_openweather_api_key

# Optional
GROQ_MODEL=openai/gpt-oss-120b
DATABASE_URL=postgresql://user:password@localhost:5432/dbname
```

| Variable | Required | Purpose |
|----------|----------|---------|
| `GROQ_API_KEY` | Yes | Authenticates `ChatGroq` LLM calls across all agents. |
| `TAVILY_API_KEY` | Yes | Used to connect to the remote Tavily MCP server (`hotel_agent`). |
| `AVIATION_STACK_API_KEY` | Yes | Used by the local Aviationstack MCP server (`flight_agent`). `config.py` also checks `AVIATIONSTACK_API_KEY` and `AVIATION_API_KEY` as fallbacks. |
| `OPENWEATHER_API_KEY` | Yes | Used by `custom_weather_mcp_server.py` (`weather_agent`). |
| `GROQ_MODEL` | No | Overrides the default Groq model (`openai/gpt-oss-120b`). |
| `DATABASE_URL` | No | PostgreSQL connection string for LangGraph `PostgresSaver` checkpointing. Required for persisting state across restarts during human-in-the-loop approval; if omitted, the graph compiles without a checkpointer. |

## Running the Application

With your virtual environment activated and `.env` configured, start the Streamlit UI:

```bash
streamlit run frontend.py
```

1. Open the local URL shown in the terminal (usually `http://localhost:8501`).
2. Enter a travel request (e.g., *"Plan a 7-day Japan trip under Rs. 2 lakh. I prefer budget hotels and no overnight flights."*).
3. Click **Create Draft Plan** to run the supervisor and selected specialist agents.
4. Review the draft itinerary under **Human Approval**, then either approve it or submit revision feedback and click **Submit Approval** to generate the final travel plan.

> **Human-in-the-loop note:** Because `human_approval_agent` uses LangGraph's `interrupt()` and `frontend.py` resumes with `Command(resume=...)`, configure a valid PostgreSQL `DATABASE_URL` when using the full approval flow.

## Troubleshooting

- **Missing MCP tools or `aviationstack-mcp` fails to start:** Verify `aviationstack-mcp/.venv` exists (created by `uv sync`) and that `python_exe` in `mcp_client.py` matches your OS path.
- **`ModuleNotFoundError: No module named 'dotenv'` in the weather MCP server:** Ensure `python-dotenv` is installed inside `aviationstack-mcp/.venv`.
- **Tavily MCP connection errors:** Confirm `TAVILY_API_KEY` is valid and that outbound HTTPS access to `https://mcp.tavily.com/mcp/` is available.
- **Database connection errors on startup:** Verify `DATABASE_URL` points to a running PostgreSQL instance, or unset it in `.env` if you do not need checkpointing.
