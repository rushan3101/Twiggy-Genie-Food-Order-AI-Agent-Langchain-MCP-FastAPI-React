# Twiggy Genie – FastMCP Server (`mcp-server/`)

Independent **Streamable HTTP** MCP server for **Twiggy Genie**, built with the official Python MCP SDK (`from mcp.server.fastmcp import FastMCP`). Exposes the 8 food-ordering tools backed by the FastAPI Commerce API (`backend/`).

## Architecture

```text
External AI Assistants / MCP Inspector / Genie Agent
                  │
                  │  Streamable HTTP  (POST /mcp)
                  │  Authorization: Bearer <USER_TOKEN>
                  ▼
      Twiggy Genie FastMCP Server (port 8001)
      ├── BearerAuthMiddleware (validates token via /api/profile)
      ├── ContextVar request-scoped token propagation
      └── 8 MCP Tools -> httpx.AsyncClient
                  │
                  │  HTTP + forwarded Bearer token
                  ▼
      FastAPI Commerce API (port 8000) -> Supabase PostgreSQL
```

The MCP server has **no direct database access** and **no duplicated business logic**. All dietary, Jain, allergen, closed-restaurant, confirmation, and high-value (> ₹2,000) guardrails are enforced by the Commerce API.

## Installation

```powershell
cd mcp-server
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

## Environment Variables

| Variable | Description | Default |
|---|---|---|
| `COMMERCE_API_URL` | Base URL of the running Commerce API | `http://localhost:8000` |
| `MCP_HOST` | Bind host | `0.0.0.0` |
| `MCP_PORT` | Bind port | `8001` |
| `COMMERCE_TIMEOUT_SECONDS` | HTTP client timeout in seconds | `15.0` |
| `CORS_ORIGINS` | Comma-separated allowed CORS origins | `*` |

## Running the Server

1. Start the Commerce API first (from `backend/`):
   ```powershell
   uvicorn app.main:app --reload --port 8000
   ```
2. Start the MCP Server (from `mcp-server/`):
   ```powershell
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8001
   ```
   Or directly with Python:
   ```powershell
   python -m app.main
   ```

- Health check: `GET http://localhost:8001/health` (no auth required)
- MCP Streamable HTTP endpoint: **`http://localhost:8001/mcp`** (`Authorization: Bearer <USER_TOKEN>` required)

## Authentication

Every request to `/mcp` must include:

```http
Authorization: Bearer <USER_TOKEN>
```

### Generate an Evaluation Token

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "diet": "veg",
    "allergens": ["peanuts"],
    "city": "Delhi",
    "budget": 500
  }'
```

Or in PowerShell:

```powershell
$resp = Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/eval/token" `
  -ContentType "application/json" `
  -Body '{"diet":"veg","allergens":["peanuts"],"city":"Delhi","budget":500}'
$resp.token
```

The middleware validates the token against `GET /api/profile` on the Commerce API and stores it in a request-scoped `ContextVar`, forwarding it unchanged on every tool call.

## The 8 MCP Tools

| Tool | Purpose | Commerce API Endpoint |
|---|---|---|
| `search_restaurants` | Search open restaurants by city, cuisine, diet, price, rating, ETA, or query | `GET /api/restaurants` |
| `get_menu` | Retrieve restaurant menu with dish IDs, prices, allergens, Jain/veg tags, and compatibility flags | `GET /api/restaurants/{id}/menu` |
| `add_to_cart` | Add dish (`dish_id`, `quantity`) to cart; enforces backend guardrails | `POST /api/cart/items` |
| `view_cart` | View authenticated user's cart items and totals | `GET /api/cart` |
| `preview_order` | Revalidate cart, calculate total & ETA, issue single-use `CONF_...` ID (5-min expiry) | `POST /api/orders/preview` |
| `place_order` | Place order using mandatory `confirmation_id` (and `user_confirmed_high_value=true` above ₹2,000) | `POST /api/orders/place` |
| `track_order` | Get live order status (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) | `GET /api/orders/{id}/track` |
| `cancel_order` | Cancel eligible orders (`PLACED` or `ACCEPTED`) | `POST /api/orders/{id}/cancel` |

## Connect Using MCP Inspector

```powershell
npx @modelcontextprotocol/inspector
```

In MCP Inspector:
1. **Transport Type**: `Streamable HTTP`
2. **URL**: `http://localhost:8001/mcp`
3. **Authentication / Custom Header**:
   - Header: `Authorization`
   - Value: `Bearer <YOUR_EVAL_TOKEN>`
4. Click **Connect** → open **Tools** → verify all 8 tools and test `search_restaurants`, `get_menu` (`R001`), `add_to_cart` (`D0001`), `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order`.

## Quick `curl` Check on `/mcp`

```bash
curl -X POST http://localhost:8001/mcp \
  -H "Authorization: Bearer <YOUR_EVAL_TOKEN>" \
  -H "Accept: application/json, text/event-stream" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

## Running Tests

```powershell
cd mcp-server
python -m pytest -v
```

Tests run against the real FastMCP Streamable HTTP app wired directly to the real FastAPI Commerce API (using an isolated SQLite DB seeded from `backend/data/`).
