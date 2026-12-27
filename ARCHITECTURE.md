# Twiggy Genie — Technical Architecture

This document explains the internal design, data models, request flows, security boundaries, and engineering trade-offs behind **Twiggy Genie**.

---

## 1. System Overview

Twiggy Genie separates **commerce state and business invariants**, **AI tool protocol exposure**, **agent orchestration and conversation memory**, and **user interface** into four independently deployable services backed by two isolated PostgreSQL schemas (`commerce` and `agent`).

- **Commerce API (`backend/`)** is the sole owner of business rules and transactional data.
- **MCP Server (`mcp-server/`)** is a stateless protocol boundary exposing tools over Streamable HTTP (`/mcp`) and proxying `POST /api/eval/token`.
- **Genie Agent API (`genie-mcp-client/`)** orchestrates the LangChain agent, persists conversation checkpoints in PostgreSQL, enforces HITL approval, and streams SSE events.
- **React Frontend (`frontend/`)** communicates exclusively with the Genie Agent API.

---

## 2. High-Level Architecture

```mermaid
flowchart TB
    subgraph ClientTier["Client Tier"]
        FE["React + Vite + TypeScript\n(frontend/ :5173)"]
        Ext["External MCP Clients /\nEvaluator / MCP Inspector"]
    end

    subgraph AgentTier["Genie Agent API (genie-mcp-client/ :8002)"]
        AuthProxy["Auth & Session Layer\n(HTTP-only Cookie + Fernet Store)"]
        Agent["LangChain create_agent\nGemini 3.5 Flash Lite\n+ HumanInTheLoopMiddleware"]
        MCPClient["MultiServerMCPClient\n(langchain-mcp-adapters)"]
        SSE["SSE Streaming Service\n(/api/chat, /resume, /orders/:id/stream)"]
    end

    subgraph MCPTier["MCP Server (mcp-server/ :8001)"]
        AuthMW["BearerAuthMiddleware\n(ContextVar per request)"]
        FastMCP["FastMCP Server\nStreamable HTTP (/mcp)"]
        EvalProxy["POST /api/eval/token\n(Transparent Proxy)"]
    end

    subgraph CommerceTier["Commerce API (backend/ :8000)"]
        Routers["FastAPI Routers\n(auth, restaurants, cart, orders)"]
        Guardrails["Business Logic & Guardrails\n(diet, Jain, allergen, ETA, CONF_)"]
        Worker["DB-Backed Order Simulator\n(order_worker.py)"]
    end

    subgraph DataTier["Supabase PostgreSQL"]
        SchemaC[("commerce schema\n9 relational tables")]
        SchemaA[("agent schema\nsessions, conversations,\nLangGraph checkpoints")]
    end

    FE -->|"Cookie + JSON / SSE"| AuthProxy
    FE -->|"SSE"| SSE
    AuthProxy -->|"Register / Login / Profile ONLY"| Routers
    SSE --> Agent
    Agent --> MCPClient
    MCPClient -->|"Streamable HTTP + Bearer"| AuthMW
    Ext -->|"POST /api/eval/token"| EvalProxy
    Ext -->|"/mcp + Bearer"| AuthMW
    EvalProxy -->|"POST /api/eval/token"| Routers
    AuthMW --> FastMCP
    FastMCP -->|"httpx + Forwarded Bearer"| Routers
    Routers --> Guardrails
    Guardrails --> SchemaC
    Worker --> SchemaC
    AuthProxy --> SchemaA
    Agent -->|"AsyncPostgresSaver"| SchemaA
```

---

## 3. Component-Level Architecture

### A. Commerce API (`backend/`)
- **Entrypoint**: `app/main.py` (FastAPI lifespan runs `init_db()` and starts `OrderSimulatorWorker`).
- **Core Modules**:
  - `app/config.py` / `app/database.py`: SQLAlchemy 2.x with `MetaData(schema="commerce")`, automatic `CREATE SCHEMA IF NOT EXISTS "commerce"` on PostgreSQL, and `schema_translate_map` for SQLite tests.
  - `app/services/validation_service.py`: Diet compatibility (`veg`, `jain`, `eggetarian`, `nonveg`), allergen normalization (maps plural/alias terms like `peanuts` → `peanut`), and open-restaurant checks.
  - `app/services/eta_service.py`: Haversine great-circle distance + configurable speed (`DELIVERY_SPEED_KMPH=25`), with documented city-center / fallback distance estimation flagged explicitly via `eta_is_estimated`.
  - `app/services/order_service.py`: SHA-256 cart hash, `CONF_...` snapshot generation, transactional placement with `SELECT ... FOR UPDATE` on PostgreSQL, high-value (> ₹2,000) approval enforcement, and status/cancellation guards.
  - `app/simulator/order_worker.py`: Daemon polling thread advancing `orders` whose persisted `next_status_at <= now`.
  - `scripts/seed_database.py`: Batched `INSERT ... ON CONFLICT (id) DO UPDATE` seeder preserving `R001`–`R120` and `D0001`–`D3000`.

### B. MCP Server (`mcp-server/`)
- **Entrypoint**: `app/main.py` (Starlette app returned by `mcp.streamable_http_app()` with `stateless_http=True`, `json_response=True`, DNS rebinding protection disabled for remote hosts, `GET /health`, and `POST /api/eval/token` proxy).
- **Auth Middleware**: `app/auth.py` (`BearerAuthMiddleware`) guards `/mcp`, validates the token against Commerce API `GET /api/profile`, and stores it inside a request-scoped `ContextVar`.
- **HTTP Client**: `app/services/commerce_client.py` forwards the user's Bearer token on every call via `httpx.AsyncClient` and maps network/timeout failures cleanly.
- **Tool Modules**: `app/tools/restaurant_tools.py`, `cart_tools.py`, `order_tools.py`.

### C. Genie Agent API (`genie-mcp-client/`)
- **Entrypoint**: `app/main.py` (lifespan initializes `agent` schema tables and LangGraph `AsyncPostgresSaver`).
- **Config**: `app/config.py` calls `load_dotenv(GENIE_DIR / ".env", override=False)` so `LANGSMITH_*` variables are exported to `os.environ`.
- **Auth & Session Store**: `app/auth.py` encrypts Commerce tokens with Fernet (key derived from SHA-256 of `SESSION_SECRET`) inside `agent.user_sessions`, returning only an opaque signed session JWT in an HTTP-only cookie.
- **Agent Builder**: `app/services/agent_service.py` creates a single `create_agent` graph using `ChatGoogleGenerativeAI` (`GEMINI_MODEL`, default `gemini-3.5-flash-lite`) and `HumanInTheLoopMiddleware(interrupt_on={"place_order": {"allowed_decisions": ["approve", "reject"]}})`.
- **Prompt & Personalisation**: `app/services/prompt.py` injects safe user profile context (`city` for "near me", `diet`, `allergens`, `default_budget`) and `app/services/preference_service.py` computes deterministic past-order summaries from `get_order_history`.
- **Streaming**: `app/services/streaming_service.py` transforms LangGraph `astream_events(version="v2")` into SSE events (`message`, `tool_start`, `tool_result`, `approval_required`, `final`, `error`), normalizing MCP content blocks via `parse_mcp_tool_output`.

### D. React Frontend (`frontend/`)
- **API Layer**: `src/api/axios.ts` (`withCredentials: true`), `auth.ts`, `conversations.ts`, `orders.ts`, and `chat.ts` (custom `fetch` `ReadableStream` SSE parser supporting `POST` requests and `AbortController`).
- **State**: `AuthContext.tsx` (current user profile) and `AppStateContext.tsx` (shared conversation list across tabs, live cart synced from MCP tool results + `GET /api/cart`, order preview, recent orders).
- **UI**: `AppLayout.tsx`, `Chat.tsx`, `MessageBubble.tsx`, `ToolTrace.tsx`, `CartPanel.tsx`, `ApprovalModal.tsx`, `OrderTimeline.tsx`, `Orders.tsx`, `Settings.tsx`, `Login.tsx`, `Register.tsx`.

---

## 4. Request and Data Flow

```mermaid
sequenceDiagram
    participant U as User (Browser)
    participant FE as React Frontend
    participant G as Genie Agent API
    participant M as FastMCP Server
    participant C as Commerce API
    participant DB as PostgreSQL

    U->>FE: "Order paneer under 400 near me"
    FE->>G: POST /api/chat (cookie: genie_session)
    G->>DB: Validate session & decrypt Commerce token
    G->>C: GET /api/profile (auth/profile context)
    G->>M: Connect /mcp (Authorization: Bearer <token>)
    M->>C: GET /api/profile (validate Bearer token)
    G-->>FE: SSE: tool_start (search_restaurants)
    G->>M: tools/call search_restaurants(city, diet, max_price)
    M->>C: GET /api/restaurants (forwarded Bearer)
    C->>DB: Query commerce.restaurants & dishes
    C-->>M: Matching open restaurants + ETA
    M-->>G: Tool output
    G-->>FE: SSE: tool_result + streamed message + final
    FE-->>U: Renders Markdown response & tool trace
```

When the agent later calls `place_order`, `HumanInTheLoopMiddleware` pauses execution before the tool runs, persists the interrupt in `agent.checkpoints` / `agent.checkpoint_writes`, and emits `approval_required`. Clicking **Approve** or **Reject** calls `POST /api/chat/resume` with `Command(resume={"decisions": [{"type": "approve" | "reject"}]})`.

---

## 5. Authentication and Authorization

| Hop | Mechanism | Stored / Exposed |
|---|---|---|
| Browser ↔ Genie | HTTP-only cookie `genie_session` (HS256 JWT containing only `sid`, `sub`) + Bearer fallback (Bearer takes precedence) | Cookie only; no Commerce token in browser storage |
| Genie DB (`agent.user_sessions`) | Fernet-encrypted Commerce JWT | Encrypted at rest using key derived from `SESSION_SECRET` |
| Genie ↔ MCP Server | `Authorization: Bearer <commerce_jwt>` header passed per request to `MultiServerMCPClient` | Never placed in LLM prompts or checkpoints |
| External Evaluator ↔ MCP Server | `POST /api/eval/token` → returns fresh user's JWT → used as `Authorization: Bearer <jwt>` on `/mcp` | Token issued by Commerce API |
| MCP Server ↔ Commerce API | `BearerAuthMiddleware` validates via `GET /api/profile`, stores in `ContextVar`, forwards unchanged on `httpx` call | No global mutable token variable |
| Commerce API | Decodes JWT, scopes all carts/orders/confirmations/profiles strictly to `user_id` | Source of truth |

---

## 6. Agent Architecture

- **Single-agent orchestration**: `langchain.agents.create_agent` with Gemini (`gemini-3.5-flash-lite`) avoids unnecessary multi-agent overhead while handling discovery, menu exploration, cart edits, previews, tracking, and cancellations.
- **Tool binding**: Remote MCP tools are discovered dynamically per user via `MultiServerMCPClient`, binding each user's Bearer token directly into the MCP HTTP headers.
- **Checkpointing**: `AsyncPostgresSaver` runs inside `agent` schema using `AsyncConnectionPool` with `options="-csearch_path=agent,public"` and `prepare_threshold=0` (compatible with Supabase Transaction Pooler).
- **HITL**: Only `place_order` triggers `HumanInTheLoopMiddleware`; read-only and cart tools run immediately.
- **Prompt injection defense**: System instructions explicitly treat restaurant descriptions and dish text as untrusted data, backed up by hard server-side validation in Commerce API.

---

## 7. Database Architecture

Two isolated PostgreSQL schemas coexist inside Supabase PostgreSQL:

- **`commerce` schema** (owned by `backend/`): `users`, `user_profiles`, `restaurants`, `dishes`, `carts`, `cart_items`, `orders`, `order_items`, `order_confirmations`.
- **`agent` schema** (owned by `genie-mcp-client/`): `user_sessions`, `conversations`, plus LangGraph tables (`checkpoint_migrations`, `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`).

```mermaid
erDiagram
    USERS ||--|| USER_PROFILES : has
    USERS ||--o| CARTS : owns
    USERS ||--o{ ORDERS : places
    USERS ||--o{ ORDER_CONFIRMATIONS : creates
    RESTAURANTS ||--o{ DISHES : serves
    RESTAURANTS ||--o{ ORDERS : fulfills
    CARTS ||--o{ CART_ITEMS : contains
    DISHES ||--o{ CART_ITEMS : referenced_by
    ORDERS ||--o{ ORDER_ITEMS : contains
    DISHES ||--o{ ORDER_ITEMS : snapshotted_in

    USERS {
        string id PK
        string email UK
        string password_hash
        bool is_eval_user
        datetime created_at
    }
    USER_PROFILES {
        string user_id PK,FK
        string city
        string diet
        json allergens
        int default_budget
        float lat
        float lng
    }
    RESTAURANTS {
        string id PK
        string name
        string city
        string cuisine
        float rating
        bool is_open
        int price_band
    }
    DISHES {
        string id PK
        string restaurant_id FK
        string veg_type
        bool jain_friendly
        int spice_level
        json allergens
        int price
        int prep_minutes
    }
    CARTS {
        string id PK
        string user_id UK,FK
    }
    CART_ITEMS {
        int id PK
        string cart_id FK
        string dish_id FK
        int quantity
        int price_at_addition
    }
    ORDERS {
        string id PK
        string user_id FK
        string restaurant_id FK
        string status
        int total_amount
        string confirmation_id UK
        datetime next_status_at
    }
    ORDER_ITEMS {
        int id PK
        string order_id FK
        string dish_id FK
        string dish_name_snapshot
        int quantity
        int unit_price
    }
    ORDER_CONFIRMATIONS {
        string confirmation_id PK
        string user_id FK
        string cart_hash
        int total_amount
        bool requires_extra_approval
        datetime expires_at
        bool is_used
    }
```

---

## 8. MCP Tool Architecture

Using FastMCP keeps all business operations behind a standard protocol usable identically by **Genie** and **external AI assistants** (Claude, ChatGPT, Cursor, MCP Inspector), without giving any LLM direct database access.

The 8 required tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`) plus the bonus `get_order_history` tool all delegate straight to Commerce API REST endpoints using the caller's forwarded Bearer token.

---

## 9. Order Lifecycle and Business Rules

- **Diet enforcement**: `veg` (veg only), `jain` (veg + `jain_friendly=true`), `eggetarian` (veg + egg), `nonveg` (all).
- **Allergens**: Normalized before comparison (`peanuts` → `peanut`, `tree_nuts` → `tree_nut`, etc.); any overlap rejects `add_to_cart` and `preview_order`.
- **Availability**: Restaurants with `is_open=false` cannot receive items or orders.
- **Single-restaurant cart**: Adding an item from a second restaurant returns `409 Conflict` until the cart is cleared.
- **Confirmation security**: `POST /api/orders/preview` stores a SHA-256 hash of sorted `(dish_id, quantity, unit_price)` items with a 5-minute TTL. `POST /api/orders/place` locks the confirmation row (`FOR UPDATE` on PostgreSQL), verifies owner, expiry, single-use status, and matching cart hash, and requires `user_confirmed_high_value=true` for totals above **₹2,000**.
- **Lifecycle**: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (configurable delay `ORDER_STATUS_STEP_SECONDS`). Cancellation is permitted only in `PLACED` or `ACCEPTED`.

---

## 10. Design Decisions and Trade-offs

| Decision | Benefit | Trade-off |
|---|---|---|
| **Four separate services** | Clean boundaries, independent scaling, external MCP reuse | Higher local/cloud orchestration overhead (4 deployments, CORS) |
| **FastMCP Streamable HTTP (`stateless_http=True`)** | Works cleanly behind serverless/cloud load balancers without sticky sessions | No server-side session push beyond request/response streams |
| **LangChain `create_agent` + HITL** | Minimal code, native `Command(resume=...)` persistence | Tied to LangChain 1.x / LangGraph 1.x API versions |
| **Gemini 3.5 Flash Lite** | Low latency and cost for conversational tool calling | Configured via `GEMINI_MODEL`; model availability must be verified per API key |
| **Two schemas (`commerce`, `agent`)** | Zero coupling between transactional data and LangGraph internals on one Supabase project | Requires `search_path=agent,public` for `AsyncPostgresSaver.setup()` |
| **Per-user Bearer forwarding** | Single source of truth for auth & ownership | Extra `/api/profile` validation round-trip on each `/mcp` request |
| **Deterministic order-history preferences** | Fast, explainable, zero hallucinated preferences, no vector DB | Less semantic than embedding-based similarity search |

---

## 11. Deployment Architecture

- **Commerce API** exposes REST + OpenAPI `/docs` and talks to `commerce` schema.
- **MCP Server** exposes both **`/mcp`** and **`POST /api/eval/token`** on the **same public base URL**, forwarding to Commerce API (`COMMERCE_API_BASE_URL` / `COMMERCE_API_URL`).
- **Genie Agent API** exposes `/api/auth/*`, `/api/conversations/*`, `/api/chat`, `/api/chat/resume`, `/api/orders`, `/api/cart`, and `/api/orders/{order_id}/stream`. Connects to MCP Server via `MCP_SERVER_URL` and to `agent` schema via `DATABASE_URL`.
- **Frontend** serves static Vite assets (`dist/`) pointing solely at `VITE_GENIE_API_URL`.

---

## 12. Security and Reliability

- **No secrets in repo**: All credentials live in `.env` (gitignored); `.env.example` holds placeholders only.
- **Startup schema migrations**: Both `commerce` and `agent` schemas are created idempotently during FastAPI lifespan startup, never per request.
- **Graceful failure handling**: Network timeouts (`504`), unreachable services (`503`), and upstream HTTP errors (`502` / passthrough status) return structured, safe JSON or SSE `error` events without stack traces.
- **Persistent order progression**: Because `next_status_at` is stored in `commerce.orders`, in-flight orders resume progressing automatically after server restarts.
