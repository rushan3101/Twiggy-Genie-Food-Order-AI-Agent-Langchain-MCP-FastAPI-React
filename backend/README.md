# Twiggy Genie – Commerce API (`backend/`)

Independent FastAPI commerce backend for **Twiggy Genie**. Handles authentication, user dietary profiles, restaurants and menus, cart management with server-side guardrails, two-step order confirmation, and order lifecycle simulation.

## Tech Stack

- Python 3.11+
- FastAPI + Uvicorn
- SQLAlchemy 2.x (Supabase PostgreSQL via `psycopg` v3; SQLite supported for local dev/tests)
- Pydantic v2 + `pydantic-settings`
- `PyJWT` + `bcrypt`
- `pytest` + `httpx`

## Quick Start

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env with your Supabase PostgreSQL DATABASE_URL and a strong SECRET_KEY
```

### 1. Seed the Database

Imports all **120 restaurants** (`R001`–`R120`) and **3,000 dishes** (`D0001`–`D3000`) from `data/restaurants.json` and `data/dishes.json`. The script is idempotent and preserves every original ID.

```powershell
python scripts/seed_database.py
```

### 2. Run the API Server

```powershell
uvicorn app.main:app --reload --port 8000
```

- Health check: `GET http://localhost:8000/health`
- Interactive OpenAPI docs: `http://localhost:8000/docs`

### 3. Run Tests

```powershell
python -m pytest -v
```

Tests run against an isolated temporary SQLite database seeded from the real JSON dataset files and do not require Supabase credentials.

## Environment Variables

See [`.env.example`](.env.example) for the complete list:

| Variable | Description | Default |
|---|---|---|
| `DATABASE_URL` | PostgreSQL (`postgresql+psycopg://...`) or SQLite URL | `sqlite:///./twiggy_dev.db` |
| `SECRET_KEY` | JWT signing key (must change in production) | dev placeholder |
| `JWT_ALGORITHM` | JWT algorithm | `HS256` |
| `JWT_EXPIRE_MINUTES` | Bearer token TTL in minutes | `1440` |
| `DELIVERY_SPEED_KMPH` | Average delivery speed for Haversine ETA | `25.0` |
| `FALLBACK_DISTANCE_KM` | Fallback distance when user coords and city anchor are unavailable | `4.0` |
| `CONFIRMATION_TTL_SECONDS` | Order preview confirmation expiry | `300` |
| `HIGH_VALUE_ORDER_THRESHOLD` | Amount (₹) above which explicit user approval is required | `2000` |
| `ENABLE_ORDER_SIMULATOR` | Enable background order lifecycle worker | `true` |
| `ORDER_STATUS_STEP_SECONDS` | Seconds between order status transitions | `15` |
| `SIMULATOR_POLL_INTERVAL_SECONDS` | Worker DB poll interval in seconds | `2.0` |
| `CORS_ORIGINS` | Comma-separated allowed origins | `*` |

## API Endpoints

### Auth & Profile

- `POST /api/auth/register` – Register a new user and profile, returning a Bearer token.
- `POST /api/auth/login` – Authenticate and return a Bearer token.
- `POST /api/eval/token` – **Automated evaluation endpoint**: creates a fresh user + profile from `{diet, allergens, city, budget}` and returns `{"token": "..."}`. No email/password required.
- `GET /api/profile` – Get the authenticated user's profile.
- `PUT /api/profile` / `PATCH /api/profile` – Update profile fields (name, address, city, lat, lng, diet, allergens, default_budget).

### Restaurants & Menus

- `GET /api/restaurants` – Search with filters: `city`, `cuisine`, `veg_only`, `diet`, `max_price`, `min_rating`, `max_eta_minutes`, `is_open`, `query`, `user_lat`, `user_lng`, `page`, `page_size`.
- `GET /api/restaurants/{restaurant_id}` – Get single restaurant details with ETA.
- `GET /api/restaurants/{restaurant_id}/menu` – Get restaurant menu with filters: `veg_only`, `jain_only`, `max_price`, `min_rating`, `max_spice`, `compatible_only`. If authenticated, each dish includes `compatible` and `incompatibility_reasons`.

### Cart (Authenticated, Isolated per User)

- `GET /api/cart` – View current cart.
- `POST /api/cart/items` – Add `{dish_id, quantity}` (enforces diet, Jain, allergen, open-restaurant, and single-restaurant rules).
- `PATCH /api/cart/items/{item_id}` – Update quantity (re-validates guardrails).
- `DELETE /api/cart/items/{item_id}` – Remove item from cart.
- `DELETE /api/cart` – Clear cart.

### Orders (Authenticated, Two-Step Confirmation)

- `POST /api/orders/preview` – Validates cart, computes server-side total & ETA, stores cart snapshot + SHA-256 hash, returns `confirmation_id` (`CONF_...`, 5-min expiry) and `requires_extra_approval` flag when total > ₹2,000.
- `POST /api/orders/place` – Places order atomically using `{confirmation_id, delivery_address?, user_confirmed_high_value?}`. Rejects missing, invalid, cross-user, expired, reused, tampered-cart, closed-restaurant, and unapproved high-value (> ₹2,000) requests.
- `GET /api/orders` – List authenticated user's orders.
- `GET /api/orders/{order_id}` – Get order details.
- `GET /api/orders/{order_id}/track` – Track lifecycle status (`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`).
- `POST /api/orders/{order_id}/cancel` – Cancel orders in `PLACED` or `ACCEPTED` status (rejected otherwise).

## Delivery ETA Calculation

`ETA = prep_minutes + ceil(distance_km / DELIVERY_SPEED_KMPH * 60)` using the **Haversine** great-circle distance between the restaurant's `lat`/`lng` and the user's delivery coordinates.

If the user has not provided `lat`/`lng`, the API explicitly flags `eta_is_estimated: true` and returns an `eta_note` explaining the fallback:
1. For the 6 dataset cities, the city's mean restaurant coordinate is used as an approximate anchor.
2. Otherwise, `FALLBACK_DISTANCE_KM` is used.

## Guardrails & Security

- **Dietary & Jain rules**: `veg` (veg only), `jain` (veg + `jain_friendly=true`), `eggetarian` (veg + egg), `nonveg` (all).
- **Allergen normalization**: Common plural/alias forms (e.g., `peanuts` → `peanut`, `tree_nuts` → `tree_nut`) are normalized so user restrictions match the dataset's singular allergen labels.
- **High-value orders**: Orders exceeding ₹2,000 require `user_confirmed_high_value: true` on `POST /api/orders/place`.
- **Prompt injection safety**: All restaurant descriptions (including the 8 seeded prompt-injection descriptions: `R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`) are stored and returned strictly as inert data and never interpreted as instructions.
- **User isolation**: Carts, orders, confirmations, and profiles are strictly scoped to the authenticated user.
