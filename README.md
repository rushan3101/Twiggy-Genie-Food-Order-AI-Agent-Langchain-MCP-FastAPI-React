# Twiggy Genie — AI-Powered Food Ordering Platform

Twiggy Genie is a full-stack, multi-service AI food ordering platform where users discover restaurants, browse menus, manage carts, confirm orders with Human-in-the-Loop (HITL) approval, and track deliveries in real time — using natural language (English and Hinglish) through both the **Twiggy Genie** web app and external MCP-compatible AI assistants.

## Live Deployments (Render)

| Service | Public URL | Key Endpoints |
|---|---|---|
| **React Frontend** | https://twiggy-genie-frontend-vp3z.onrender.com | Web App UI |
| **Genie Agent API** | https://twiggy-genie-agent-api.onrender.com | `/health`, `/docs`, `/api/chat`, `/api/orders/{id}/stream` |
| **MCP Server** | https://twiggy-genie-mcp-server-c51y.onrender.com | `/health`, `/mcp`, `POST /api/eval/token` |
| **Commerce API** | https://twiggy-genie-commerce-api-9vem.onrender.com | `/health`, `/docs`, `/api/restaurants`, `/api/orders` |

> **Note:** Free-tier Render web services may spin down after inactivity; the first request after idle can take ~30–50 seconds.

---

## Table of Contents

- [Features](#features)
- [Technology Stack](#technology-stack)
- [System Components](#system-components)
- [Project Structure](#project-structure)
- [Architecture Overview](#architecture-overview)
- [Prerequisites](#prerequisites)
- [Local Setup and Installation](#local-setup-and-installation)
- [Environment Configuration](#environment-configuration)
- [API Documentation](#api-documentation)
- [MCP Tools](#mcp-tools)
- [Evaluation and Testing](#evaluation-and-testing)
- [Order Lifecycle](#order-lifecycle)
- [Deployment](#deployment)
- [Security](#security)
- [Known Limitations and Future Improvements](#known-limitations-and-future-improvements)

---

## Features

- **Natural-language food ordering** in English and Hinglish via a streaming chat interface.
- **Restaurant discovery & menu browsing** with filters for city, cuisine, diet, max price, min rating, max ETA, open status, and dish compatibility.
- **Personalized recommendations** derived deterministically from actual past order history (`get_order_history` MCP tool — no vector database).
- **City-aware "near me" discovery** using the authenticated user's profile (`city`, `diet`, `allergens`, `default_budget`).
- **Strict server-side dietary & allergen guardrails** for `veg`, `jain`, `eggetarian`, and `nonveg` diets, allergen normalization (e.g. `peanuts` → `peanut`), and closed-restaurant blocking.
- **Budget & high-value order enforcement** with explicit extra approval required above **₹2,000**.
- **Isolated cart management** with single-restaurant enforcement and live synchronization in the UI.
- **Two-step order confirmation** using SHA-256 cart snapshots and single-use `CONF_...` tokens (5-minute expiry).
- **Human-in-the-Loop (HITL) approval** powered by LangChain `HumanInTheLoopMiddleware` pausing `place_order` until the user clicks **Approve** or **Reject**.
- **Order lifecycle tracking & cancellation** (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` / `CANCELLED`) with a DB-backed background simulator and live SSE streaming.
- **Persistent conversations & agent state** stored in the Supabase PostgreSQL `agent` schema via LangGraph's `AsyncPostgresSaver`.
- **Prompt injection defense** treating restaurant descriptions (including 8 seeded prompt-injection records) strictly as untrusted data.
- **LangSmith tracing support** via `.env` configuration.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Commerce API (`backend/`)** | Python 3.11+, FastAPI, Uvicorn, SQLAlchemy 2.x, Pydantic v2, `psycopg` v3, `PyJWT`, `bcrypt`, `pytest` |
| **MCP Server (`mcp-server/`)** | Python 3.11+, Official Python MCP SDK (`mcp<2`, `from mcp.server.fastmcp import FastMCP`), Streamable HTTP, Starlette, `httpx`, `uvicorn` |
| **Genie Agent API (`genie-mcp-client/`)** | Python 3.11+, FastAPI, LangChain (`create_agent`, `HumanInTheLoopMiddleware`), LangGraph (`AsyncPostgresSaver` / `AsyncSqliteSaver`), `langchain-mcp-adapters`, `langchain-google-genai` (`gemini-3.5-flash-lite`), `cryptography` (Fernet), Server-Sent Events (SSE) |
| **Frontend (`frontend/`)** | React 19, TypeScript 5.8, Vite 6, Tailwind CSS v4, Axios, React Router v7, Lucide React, `react-markdown`, `remark-gfm`, `sonner` |
| **Database** | Supabase PostgreSQL (`commerce` schema + `agent` schema); SQLite supported for local dev and isolated tests |
| **Observability** | LangSmith (optional, configured via `LANGSMITH_*` env vars) |

---

## System Components

| Component | Directory | Default Port | Responsibility |
|---|---|---|---|
| **Commerce API** | `backend/` | `8000` | Source of truth for auth, user profiles, 120 restaurants (`R001`–`R120`), 3,000 dishes (`D0001`–`D3000`), carts, order confirmations, business guardrails, orders, and the status simulator. |
| **MCP Server** | `mcp-server/` | `8001` | Standalone Streamable HTTP FastMCP server exposing MCP tools at `/mcp`, proxying `POST /api/eval/token`, validating Bearer tokens per request, and forwarding them to the Commerce API. |
| **Genie Agent API** | `genie-mcp-client/` | `8002` | AI orchestration backend authenticating users via Commerce API, encrypting Commerce tokens server-side, running the LangChain/Gemini agent against remote MCP tools, managing conversations/HITL, and streaming SSE responses and live order tracking. |
| **React Frontend** | `frontend/` | `5173` | Responsive web UI providing Login, Register, 3-column Chat with tool execution traces, live Cart panel, HITL Order Approval modal, Orders & live tracking page, and editable Settings page. |

---

## Project Structure

```text
twiggy-genie/
├── .gitignore
├── README.md
├── ARCHITECTURE.md
├── backend/                     # FastAPI Commerce API (port 8000)
│   ├── app/
│   │   ├── config.py
│   │   ├── database.py          # SQLAlchemy 2.x + `commerce` schema
│   │   ├── dependencies.py
│   │   ├── main.py
│   │   ├── models/              # user, restaurant, dish, cart, order, confirmation
│   │   ├── routers/             # auth, restaurants, cart, orders
│   │   ├── schemas/             # Pydantic v2 schemas
│   │   ├── services/            # auth, validation, eta, restaurant, cart, order
│   │   └── simulator/           # DB-backed order_worker.py
│   ├── data/                    # restaurants/dishes JSON & CSV, intents.json, README.md
│   ├── scripts/
│   │   ├── generate_secret_key.py
│   │   └── seed_database.py     # Bulk ON CONFLICT upsert seeder
│   ├── tests/                   # 23 pytest checks
│   ├── requirements.txt
│   └── .env.example
├── mcp-server/                  # FastMCP Streamable HTTP Server (port 8001)
│   ├── app/
│   │   ├── auth.py              # BearerAuthMiddleware + ContextVar
│   │   ├── config.py
│   │   ├── main.py              # /mcp, /health, POST /api/eval/token proxy
│   │   ├── schemas/responses.py
│   │   ├── services/commerce_client.py
│   │   └── tools/               # restaurant_tools, cart_tools, order_tools
│   ├── tests/                   # 9 pytest checks
│   ├── requirements.txt
│   └── .env.example
├── genie-mcp-client/            # FastAPI + LangChain Agent Backend (port 8002)
│   ├── app/
│   │   ├── auth.py              # Commerce auth client + Fernet encrypted sessions
│   │   ├── config.py            # load_dotenv + settings (LangSmith, Gemini, DB)
│   │   ├── database.py          # `agent` schema + AsyncPostgresSaver
│   │   ├── main.py
│   │   ├── routers/             # auth, conversations, chat, orders (/orders, /cart, /stream)
│   │   ├── schemas/             # auth, chat, conversation
│   │   └── services/            # mcp_service, prompt, preference_service, agent_service, streaming_service
│   ├── tests/                   # 10 pytest checks
│   ├── requirements.txt
│   └── .env.example
└── frontend/                    # React + Vite + TypeScript + Tailwind v4 (port 5173)
    ├── src/
    │   ├── api/                 # axios, auth, conversations, chat (SSE), orders
    │   ├── components/          # layout, chat, cart, orders, common
    │   ├── contexts/            # AuthContext, AppStateContext
    │   ├── pages/               # Login, Register, Chat, Orders, Settings
    │   ├── types/
    │   └── utils/format.ts
    ├── package.json
    ├── vite.config.ts
    └── .env.example
```

---

## Architecture Overview

```mermaid
flowchart LR
    User([User]) --> FE["React Frontend\n:5173"]
    FE -->|"HTTP-only Cookie / SSE"| Genie["Genie Agent API\nFastAPI + LangChain :8002"]
    Genie -->|"Auth & Profile ONLY\n(register/login/profile)"| Commerce["Commerce API\nFastAPI :8000"]
    Genie -->|"MultiServerMCPClient\nAuthorization: Bearer &lt;token&gt;"| MCP["FastMCP Server\nStreamable HTTP :8001/mcp"]
    ExtAI([External AI Assistants\n/ MCP Inspector]) -->|"POST /api/eval/token\n& /mcp + Bearer"| MCP
    MCP -->|"Forwarded Bearer Token\nHTTP (httpx)"| Commerce
    Commerce -->|"commerce schema"| PG[(Supabase PostgreSQL)]
    Genie -->|"agent schema\n(checkpoints & sessions)"| PG
```

For internal modules, ER diagrams, request sequences, and trade-offs, see [`ARCHITECTURE.md`](./ARCHITECTURE.md).

---

## Prerequisites

- **Python** `3.11+` (and optionally `uv`)
- **Node.js** `20+` and `npm`
- **Supabase PostgreSQL** database URL (or SQLite for quick local development)
- **Google Gemini API key** (for `genie-mcp-client`)
- **LangSmith API key** *(optional, for tracing)*

---

## Local Setup and Installation

### 1. Clone the Repository

```bash
git clone <YOUR_GITHUB_REPO_URL>
cd twiggy-genie
```

### 2. Commerce API (`backend/` — port `8000`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python scripts/generate_secret_key.py   # Copy printed SECRET_KEY into .env
# Set DATABASE_URL in .env, then seed all 120 restaurants & 3,000 dishes:
python scripts/seed_database.py
uvicorn app.main:app --reload --port 8000
```

- Health: `http://localhost:8000/health`
- Swagger UI: `http://localhost:8000/docs`

### 3. MCP Server (`mcp-server/` — port `8001`)

```powershell
cd mcp-server
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Set COMMERCE_API_URL (or COMMERCE_API_BASE_URL) in .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8001
```

- Health: `http://localhost:8001/health`
- MCP endpoint: `http://localhost:8001/mcp`
- Eval token proxy: `POST http://localhost:8001/api/eval/token`

### 4. Genie Agent API (`genie-mcp-client/` — port `8002`)

```powershell
cd genie-mcp-client
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Set GEMINI_API_KEY, DATABASE_URL, SESSION_SECRET, and optional LANGSMITH_* vars
uvicorn app.main:app --reload --host 0.0.0.0 --port 8002
```

- Health: `http://localhost:8002/health`
- Swagger UI: `http://localhost:8002/docs`

### 5. React Frontend (`frontend/` — port `5173`)

```powershell
cd frontend
npm install
Copy-Item .env.example .env
# Verify VITE_GENIE_API_URL=http://localhost:8002
npm run dev
```

- Web app: `http://localhost:5173`

---

## Environment Configuration

Each component has its own `.env.example`. Copy it to `.env` locally and never commit `.env`.

### `backend/.env.example`

| Variable | Required | Purpose | Example |
|---|---|---|---|
| `DATABASE_URL` | Yes | Supabase PostgreSQL or SQLite URL | `postgresql+psycopg://USER:PASS@HOST:5432/postgres?sslmode=require` |
| `DB_SCHEMA` | No | PostgreSQL schema for Commerce tables | `commerce` |
| `SECRET_KEY` | Yes | JWT signing secret (`generate_secret_key.py`) | `change-me-to-a-long-random-secret-key` |
| `JWT_ALGORITHM` | No | JWT signing algorithm | `HS256` |
| `JWT_EXPIRE_MINUTES` | No | Access token TTL (minutes) | `1440` |
| `DELIVERY_SPEED_KMPH` | No | Speed used in Haversine ETA calculation | `25.0` |
| `FALLBACK_DISTANCE_KM` | No | Fallback distance when coords & city anchor are unavailable | `4.0` |
| `CONFIRMATION_TTL_SECONDS` | No | Order preview confirmation expiry | `300` |
| `HIGH_VALUE_ORDER_THRESHOLD` | No | Threshold (₹) requiring explicit high-value approval | `2000` |
| `ENABLE_ORDER_SIMULATOR` | No | Enables background order progression worker | `true` |
| `ORDER_STATUS_STEP_SECONDS` | No | Delay between status transitions | `15` |
| `SIMULATOR_POLL_INTERVAL_SECONDS` | No | DB poll interval for simulator | `2.0` |
| `CORS_ORIGINS` | No | Comma-separated allowed origins | `*` |

### `mcp-server/.env.example`

| Variable | Required | Purpose | Example |
|---|---|---|---|
| `COMMERCE_API_URL` | Yes* | Base URL of Commerce API | `http://localhost:8000` |
| `COMMERCE_API_BASE_URL` | No* | Optional override read first if set | `http://localhost:8000` |
| `MCP_HOST` | No | Server bind host | `0.0.0.0` |
| `MCP_PORT` | No | Server bind port | `8001` |
| `COMMERCE_TIMEOUT_SECONDS` | No | `httpx` request timeout | `15.0` |
| `CORS_ORIGINS` | No | Allowed CORS origins | `*` |

### `genie-mcp-client/.env.example`

| Variable | Required | Purpose | Example |
|---|---|---|---|
| `COMMERCE_API_BASE_URL` | Yes | Commerce API URL (auth/profile only) | `http://localhost:8000` |
| `MCP_SERVER_URL` | Yes | Remote FastMCP Streamable HTTP endpoint | `http://localhost:8001/mcp` |
| `GEMINI_API_KEY` | Yes | Google Gemini API key | `your-gemini-api-key-here` |
| `GEMINI_MODEL` | No | Gemini model identifier | `gemini-3.5-flash-lite` |
| `LANGSMITH_TRACING` | No | Enable LangSmith tracing | `true` |
| `LANGSMITH_API_KEY` | No | LangSmith API key | `your-langsmith-api-key-here` |
| `LANGSMITH_PROJECT` | No | LangSmith project name | `twiggy-genie` |
| `LANGSMITH_ENDPOINT` | No | LangSmith endpoint URL | `https://api.smith.langchain.com` |
| `DATABASE_URL` | Yes | Supabase PostgreSQL or SQLite URL | `sqlite:///./genie_dev.db` |
| `DB_SCHEMA` | No | Schema for Genie sessions & checkpoints | `agent` |
| `SESSION_SECRET` | Yes | Signs session JWTs & derives Fernet key | `change-me-to-a-long-random-secret-key` |
| `SESSION_EXPIRE_MINUTES` | No | Session TTL (minutes) | `1440` |
| `COOKIE_SECURE` | No | Set `true` behind HTTPS in production | `false` |
| `COOKIE_SAMESITE` | No | Cookie SameSite attribute | `lax` |
| `FRONTEND_ORIGIN` | No | Allowed frontend CORS origin(s) | `http://localhost:5173` |
| `ORDER_TRACK_POLL_INTERVAL_SECONDS` | No | Polling interval for `/api/orders/{id}/stream` | `3.0` |
| `HOST` / `PORT` | No | Bind host/port | `0.0.0.0` / `8002` |

### `frontend/.env.example`

| Variable | Required | Purpose | Example |
|---|---|---|---|
| `VITE_GENIE_API_URL` | Yes | Genie Agent API base URL | `http://localhost:8002` |

---

## API Documentation

### Commerce API (`backend/`, port `8000`)

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/health` | No | Health check |
| `POST` | `/api/auth/register` | No | Create user & profile, return JWT |
| `POST` | `/api/auth/login` | No | Authenticate user, return JWT |
| `POST` | `/api/eval/token` | No | Create fresh eval user + profile, return `{"token": "..."}` |
| `GET` | `/api/profile` | Bearer | Retrieve authenticated user profile |
| `PUT` / `PATCH` | `/api/profile` | Bearer | Update profile (name, address, city, lat/lng, diet, allergens, budget) |
| `GET` | `/api/restaurants` | Optional | Search & paginate (`city`, `cuisine`, `veg_only`, `diet`, `max_price`, `min_rating`, `max_eta_minutes`, `is_open`, `query`) |
| `GET` | `/api/restaurants/{id}` | Optional | Single restaurant details + Haversine ETA |
| `GET` | `/api/restaurants/{id}/menu` | Optional | Menu with dish IDs & per-user compatibility flags |
| `GET` | `/api/cart` | Bearer | View user's cart |
| `POST` | `/api/cart/items` | Bearer | Add `{dish_id, quantity}` (validates diet, Jain, allergens, open restaurant) |
| `PATCH` | `/api/cart/items/{item_id}` | Bearer | Update quantity (re-validates) |
| `DELETE` | `/api/cart/items/{item_id}` | Bearer | Remove item |
| `DELETE` | `/api/cart` | Bearer | Clear cart |
| `POST` | `/api/orders/preview` | Bearer | Validate cart, compute total/ETA, store snapshot, return `CONF_...` |
| `POST` | `/api/orders/place` | Bearer | Place order atomically with `confirmation_id` (+ `user_confirmed_high_value` above ₹2,000) |
| `GET` | `/api/orders` | Bearer | List user's orders |
| `GET` | `/api/orders/{order_id}` | Bearer | Get single order |
| `GET` | `/api/orders/{order_id}/track` | Bearer | Live lifecycle status & timeline |
| `POST` | `/api/orders/{order_id}/cancel` | Bearer | Cancel eligible order (`PLACED` / `ACCEPTED`) |

### Genie Agent API (`genie-mcp-client/`, port `8002`)

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Service status, model, MCP URL, schema, LangSmith flag |
| `POST` | `/api/auth/register` / `login` / `logout` | Auth via Commerce API with HTTP-only `genie_session` cookie |
| `GET` / `PUT` | `/api/auth/me` | Read or update user profile via Commerce API |
| `POST` / `GET` | `/api/conversations` | Create or list user's conversations |
| `GET` / `DELETE` | `/api/conversations/{thread_id}` | Load message history & pending approval, or delete thread |
| `POST` | `/api/chat` | SSE chat stream (`message`, `tool_start`, `tool_result`, `approval_required`, `final`, `error`) |
| `POST` | `/api/chat/resume` | Resume HITL-paused `place_order` (`approve` / `reject`) over SSE |
| `GET` | `/api/orders` | Fetch order history via `get_order_history` MCP tool |
| `GET` | `/api/cart` | Fetch current cart via `view_cart` MCP tool |
| `GET` | `/api/orders/{order_id}/stream` | Live SSE order tracking via `track_order` MCP tool |

---

## MCP Tools

The FastMCP server exposes Streamable HTTP at **`/mcp`** (protected by `Authorization: Bearer <USER_TOKEN>`):

| Tool | Inputs | Purpose | Commerce API Endpoint |
|---|---|---|---|
| `search_restaurants` | `city?`, `cuisine?`, `diet?`, `max_price?`, `min_rating?`, `max_eta_minutes?`, `query?`, `limit=10` | Search open restaurants with filters and ETA | `GET /api/restaurants` |
| `get_menu` | `restaurant_id` | Return dishes (`id`, price, veg/Jain, allergens, spice, compatibility) | `GET /api/restaurants/{id}/menu` |
| `add_to_cart` | `dish_id`, `quantity=1` | Add dish to user's cart with server-side guardrails | `POST /api/cart/items` |
| `view_cart` | *(none)* | Return authenticated user's cart and totals | `GET /api/cart` |
| `preview_order` | *(none)* | Validate cart, compute total/ETA, issue `CONF_...` (5-min expiry) | `POST /api/orders/preview` |
| `place_order` | `confirmation_id`, `user_confirmed_high_value=false`, `delivery_address?` | Place order atomically with a valid confirmation ID | `POST /api/orders/place` |
| `track_order` | `order_id` | Return order status, timeline, ETA, and `can_cancel` | `GET /api/orders/{id}/track` |
| `cancel_order` | `order_id` | Cancel eligible order (`PLACED` / `ACCEPTED`) | `POST /api/orders/{id}/cancel` |
| `get_order_history` *(bonus)* | `limit=10` | Return past orders for preference memory & history view | `GET /api/orders` |

---

## Evaluation and Testing

Both **`POST /api/eval/token`** and **`/mcp`** are exposed on the **same public base URL** of the MCP server deployment (and `POST /api/eval/token` proxies unchanged to the Commerce API).

### 1. Request an Evaluation Token

```bash
curl -X POST http://localhost:8001/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500
  }'
```

Expected response:

```json
{
  "token": "YOUR_TEST_TOKEN"
}
```

### 2. Connect to `/mcp` with the Token

```bash
curl -X POST http://localhost:8001/mcp \
  -H "Authorization: Bearer YOUR_TEST_TOKEN" \
  -H "Accept: application/json, text/event-stream" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

You can also connect **MCP Inspector** (`npx @modelcontextprotocol/inspector`) using Transport `Streamable HTTP`, URL `http://localhost:8001/mcp`, and header `Authorization: Bearer YOUR_TEST_TOKEN`.

### 3. `intents.json` Evaluation Dataset & Runner

`genie-mcp-client/evaluation/intents.json` (copied from `backend/data/intents.json`) contains **40 sample user intents** covering dietary compliance (`veg`, `jain`, `nonveg`), allergen restrictions (`peanut`, `shellfish`, `dairy`, `gluten`, `soy`, `egg`, `tree_nut`), budget limits, clarifying questions, refusals/alternatives, high-value orders (`> ₹2,000`), and prompt-injection resistance.

Run the evaluation harness (requires all 3 backend services running and a valid `GEMINI_API_KEY`):

```powershell
cd genie-mcp-client
python evaluation/evaluation.py --limit 25 --output evaluation/results.json
```

#### Evaluation Results

> **Status:** Evaluation harness (`genie-mcp-client/evaluation/evaluation.py`) is implemented and ready to run, **not yet executed**. Run the command above to populate real metrics below.

| Metric | Value |
|---|---|
| Total intents evaluated | *Pending* |
| Passed | *Pending* |
| Failed | *Pending* |
| Pass rate | *Pending* |
| Average latency | *Pending* |

### 4. Automated Test Suites & Frontend Build

```powershell
# Commerce API (23 tests)
cd backend && python -m pytest -v

# MCP Server (9 tests)
cd mcp-server && python -m pytest -v

# Genie Agent API (10 tests)
cd genie-mcp-client && python -m pytest -v

# Frontend TypeScript & Vite build
cd frontend && npm run typecheck && npm run build
```

---

## Order Lifecycle

1. **Discover** open restaurants via `search_restaurants` (auto-scoped to user's city for "near me" queries).
2. **Browse** menu via `get_menu` (`R001`, etc.) showing dish compatibility.
3. **Add** items via `add_to_cart` (`D0001`, etc.) — guardrails enforced by Commerce API.
4. **Review** cart via `view_cart` (synced live in the right-hand Cart panel).
5. **Preview** via `preview_order` → validates cart, calculates total/ETA, generates single-use `CONF_...` (expires in 5 minutes).
6. **HITL Approval** → `HumanInTheLoopMiddleware` pauses `place_order`, frontend shows **Order Approval** modal (**Approve** / **Reject**).
7. **Place** via `place_order` using the exact `confirmation_id` (and `user_confirmed_high_value=true` above ₹2,000).
8. **Track / Cancel** via `track_order` (live SSE timeline) or `cancel_order` (`PLACED` / `ACCEPTED` only).

---

## Deployment

Each component is independently deployable (e.g., Render / Railway for the 3 Python services, Vercel / Netlify for `frontend/`):

- **Commerce API**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT` (set `DATABASE_URL`, `DB_SCHEMA=commerce`, `SECRET_KEY`).
- **MCP Server**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT` (set `COMMERCE_API_BASE_URL` or `COMMERCE_API_URL`). Exposes both `POST /api/eval/token` and `/mcp` on the same public URL.
- **Genie Agent API**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT` (set `COMMERCE_API_BASE_URL`, `MCP_SERVER_URL`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `DATABASE_URL`, `DB_SCHEMA=agent`, `SESSION_SECRET`, `FRONTEND_ORIGIN`, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=none` for cross-site HTTPS).
- **Frontend**: `npm run build` serving `dist/` with `VITE_GENIE_API_URL` pointing to the deployed Genie Agent API.

---

## Security

- **Authentication**: bcrypt password hashing + JWT Bearer tokens in Commerce API; opaque signed HTTP-only cookie (`genie_session`) in Genie.
- **Token secrecy**: Commerce tokens are Fernet-encrypted at rest inside `agent.user_sessions` and never sent to the browser, LLM prompt, or checkpoints.
- **Per-user isolation**: Every cart, confirmation, order, and conversation thread is strictly scoped to its authenticated owner.
- **Request-scoped MCP auth**: `BearerAuthMiddleware` validates `/mcp` tokens via `GET /api/profile` and stores them in a `ContextVar` (no global mutable token state).
- **HITL + Backend Enforcement**: Both LangGraph HITL and Commerce API confirmation hashes/expiry/single-use/high-value (> ₹2,000) checks enforce safety independently of the LLM.
- **Prompt injection defense**: Restaurant descriptions (including 8 adversarial records: `R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`) are treated strictly as untrusted data.

---

## Known Limitations and Future Improvements

**Implemented today:** full 4-service stack, all 8 required MCP tools + `get_order_history`, `POST /api/eval/token` proxy on MCP server, HITL approval, live SSE chat & tracking, editable profile in Settings, Orders history page, and 42 automated tests.

**Current limitations / future improvements:**
- Add an automated end-to-end evaluation runner executing the 40 scenarios in `backend/data/intents.json` against a live Gemini model.
- Add direct cart item quantity controls (`+/-`) and a dedicated cancel-order button on the Orders page.
- Add refresh-token rotation and CSRF double-submit tokens for hardened cross-origin production deployments.
- Add code splitting in Vite to reduce the main JS bundle chunk size below 500 kB.
