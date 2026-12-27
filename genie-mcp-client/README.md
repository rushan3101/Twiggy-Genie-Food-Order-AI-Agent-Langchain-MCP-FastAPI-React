# Twiggy Genie – Agent Backend (`genie-mcp-client/`)

AI orchestration backend for **Twiggy Genie**, built with **FastAPI**, **LangChain `create_agent`**, **Gemini 3.5 Flash Lite**, **`langchain-mcp-adapters`**, **LangGraph PostgreSQL Checkpointer (`agent` schema)**, and **Server-Sent Events (SSE)**.

## Architecture

```text
Future React Frontend (port 5173)
        │  HTTP-only session cookie / SSE
        ▼
Genie Agent API (port 8002)
  ├── Auth ONLY ────────────────────────► Commerce API (port 8000)
  │     (/api/auth/register, /login, /profile)
  │
  ├── ALL Commerce Ops (MCP) ───────────► FastMCP Server (port 8001/mcp)
  │     (Authorization: Bearer <encrypted server-side Commerce token>)
  │     ├── search_restaurants
  │     ├── get_menu
  │     ├── add_to_cart
  │     ├── view_cart
  │     ├── preview_order
  │     ├── place_order (HITL approval paused!)
  │     ├── track_order
  │     ├── get_order_history (bonus: preference memory)
  │     └── cancel_order
  │
  └── Checkpoints & Sessions ───────────► Supabase PostgreSQL (`agent` schema)
```

## Setup

```powershell
cd genie-mcp-client
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env with GEMINI_API_KEY, DATABASE_URL, and a strong SESSION_SECRET
```

## Running Locally

1. Start Commerce API (`backend/`):
   ```powershell
   uvicorn app.main:app --reload --port 8000
   ```
2. Start MCP Server (`mcp-server/`):
   ```powershell
   uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8001
   ```
3. Start Genie Agent API (`genie-mcp-client/`):
   ```powershell
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8002
   ```

- Health check: `GET http://localhost:8002/health`
- Swagger UI: `http://localhost:8002/docs`

## Environment Variables

| Variable | Description | Default |
|---|---|---|
| `COMMERCE_API_BASE_URL` | Commerce API base URL (auth only) | `http://localhost:8000` |
| `MCP_SERVER_URL` | Remote FastMCP Streamable HTTP endpoint | `http://localhost:8001/mcp` |
| `GEMINI_API_KEY` | Google Gemini API key | *(required)* |
| `GEMINI_MODEL` | Gemini model identifier | `gemini-3.5-flash-lite` |
| `DATABASE_URL` | Supabase PostgreSQL or SQLite URL | `sqlite:///./genie_dev.db` |
| `DB_SCHEMA` | PostgreSQL schema for Genie tables & checkpoints | `agent` |
| `SESSION_SECRET` | Secret for signing session JWTs and Fernet-encrypting Commerce tokens | *(change in prod)* |
| `SESSION_EXPIRE_MINUTES` | Session expiry in minutes | `1440` |
| `COOKIE_SECURE` | Set `true` in HTTPS production | `false` |
| `COOKIE_SAMESITE` | Cookie SameSite policy | `lax` |
| `FRONTEND_ORIGIN` | Allowed CORS origin(s), comma-separated | `http://localhost:5173` |
| `ORDER_TRACK_POLL_INTERVAL_SECONDS` | SSE order tracking poll interval | `3.0` |

## API Endpoints

### Authentication
- `POST /api/auth/register` – Registers via Commerce API, stores encrypted token server-side, sets HTTP-only cookie `genie_session`.
- `POST /api/auth/login` – Logs in via Commerce API, sets HTTP-only cookie `genie_session`.
- `POST /api/auth/logout` – Revokes session and clears cookie.
- `GET /api/auth/me` – Returns authenticated user profile.

### Conversations
- `POST /api/conversations` – Create a new thread owned by the authenticated user.
- `GET /api/conversations` – List user's conversations.
- `GET /api/conversations/{thread_id}` – Retrieve persisted messages and any pending HITL approval.
- `DELETE /api/conversations/{thread_id}` – Delete conversation and its checkpoints.

### Streaming Chat & HITL
- `POST /api/chat` – Body `{ "thread_id", "message" }`. Streams SSE events: `message`, `tool_start`, `tool_result`, `approval_required`, `final`, `error`.
- `POST /api/chat/resume` – Body `{ "thread_id", "decision": "approve" | "reject", "reason"? }`. Resumes the exact interrupted `place_order` call and streams continuation events.

### Bonus: Live Order Tracking (SSE)
- `GET /api/orders/{order_id}/stream` – Polls the remote `track_order` MCP tool and emits `order_status` SSE events whenever the status changes; stops automatically on `DELIVERED`, `CANCELLED`, or client disconnect.

## PostgreSQL Checkpointer (`agent` schema)

On startup, `CheckpointerManager.start()`:
1. Creates schema `agent` (`CREATE SCHEMA IF NOT EXISTS "agent"`).
2. Creates metadata tables `agent.user_sessions` and `agent.conversations`.
3. Opens an `AsyncConnectionPool` with `options="-csearch_path=agent,public"` and `prepare_threshold=0` (Supabase Transaction Pooler friendly).
4. Runs `await AsyncPostgresSaver.setup()` once on startup, placing `checkpoint_migrations`, `checkpoints`, `checkpoint_blobs`, and `checkpoint_writes` in the `agent` schema.

## Running Tests

```powershell
cd genie-mcp-client
python -m pytest -v
```
