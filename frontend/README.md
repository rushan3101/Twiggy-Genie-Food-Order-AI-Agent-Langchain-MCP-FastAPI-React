# Twiggy Genie – React Frontend (`frontend/`)

Responsive React + TypeScript + Vite + Tailwind CSS v4 frontend for **Twiggy Genie**. Connects exclusively to the **Genie Agent API** (`genie-mcp-client/` on port `8002`) using HTTP-only session cookies and Server-Sent Events (SSE).

## Tech Stack

- React 19 + TypeScript + Vite 6
- Tailwind CSS v4 (`@tailwindcss/vite`)
- Axios (`withCredentials: true`)
- React Router v7
- Lucide React icons
- `react-markdown` + `remark-gfm`
- `sonner` toast notifications

## Setup & Run

```powershell
cd frontend
npm install
Copy-Item .env.example .env
# Ensure VITE_GENIE_API_URL=http://localhost:8002 matches your running Genie API
npm run dev
```

App runs at **`http://localhost:5173`**.

## Production Build & Type Check

```powershell
npm run typecheck
npm run build
```

## Pages

- **`/login`** – Sign in via `POST /api/auth/login` (HTTP-only session cookie).
- **`/register`** – Register with city, dietary preference, allergens, address, and default budget via `POST /api/auth/register`.
- **`/`** – Main 3-column AI chat interface (sidebar drawer, streaming Markdown chat with expandable tool traces, live cart panel, and HITL order confirmation modal).
- **`/orders`** – Live SSE order tracking by Order ID (`GET /api/orders/{order_id}/stream`) and orders placed during the current session.
- **`/settings`** – Read-only user profile from `GET /api/auth/me` and logout.

## Environment Variables

| Variable | Description | Default |
|---|---|---|
| `VITE_GENIE_API_URL` | Genie Agent API base URL | `http://localhost:8002` |
