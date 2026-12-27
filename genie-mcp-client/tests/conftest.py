import os
import sys
from pathlib import Path

GENIE_DIR = Path(__file__).resolve().parent.parent
if str(GENIE_DIR) not in sys.path:
    sys.path.insert(0, str(GENIE_DIR))

TEST_DB = GENIE_DIR / "tests" / "_test_genie.db"
TEST_CP_DB = GENIE_DIR / "tests" / "_test_genie_cp.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["SESSION_SECRET"] = "test-genie-secret-key-for-fernet-and-jwt-987654"
os.environ["GEMINI_API_KEY"] = "test-fake-gemini-key"
os.environ["ORDER_TRACK_POLL_INTERVAL_SECONDS"] = "0.05"

import httpx
import pytest
from fastapi.testclient import TestClient

from app.auth import CommerceAuthClient, set_commerce_auth_client
from app.config import get_settings

get_settings.cache_clear()

from app.database import engine, init_metadata_db
from app.main import app


def _make_fake_commerce_auth_transport():
    """Minimal mock of Commerce API auth-only endpoints for unit testing Genie auth."""
    users: dict[str, dict] = {}
    tokens: dict[str, dict] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        import json

        path = request.url.path
        if path == "/api/auth/register" and request.method == "POST":
            body = json.loads(request.content.decode())
            email = body["email"].lower()
            if email in users:
                return httpx.Response(409, json={"detail": "An account with this email already exists."})
            uid = f"U_{len(users) + 1}"
            tok = f"COMMERCE_TOK_{uid}"
            users[email] = {**body, "user_id": uid, "password": body["password"]}
            tokens[tok] = users[email]
            return httpx.Response(201, json={"access_token": tok, "token": tok, "user_id": uid})

        if path == "/api/auth/login" and request.method == "POST":
            body = json.loads(request.content.decode())
            email = body["email"].lower()
            user = users.get(email)
            if not user or user["password"] != body["password"]:
                return httpx.Response(401, json={"detail": "Invalid email or password."})
            tok = f"COMMERCE_TOK_{user['user_id']}"
            tokens[tok] = user
            return httpx.Response(200, json={"access_token": tok, "token": tok, "user_id": user["user_id"]})

        if path == "/api/profile" and request.method == "GET":
            auth = request.headers.get("authorization", "")
            tok = auth.replace("Bearer ", "").strip()
            user = tokens.get(tok)
            if not user:
                return httpx.Response(401, json={"detail": "Invalid authentication token."})
            return httpx.Response(
                200,
                json={
                    "user_id": user["user_id"],
                    "name": user.get("name"),
                    "address": user.get("address"),
                    "city": user.get("city", "Bengaluru"),
                    "diet": user.get("diet", "veg"),
                    "allergens": user.get("allergens", []),
                    "default_budget": user.get("default_budget", 500),
                },
            )

        return httpx.Response(404, json={"detail": "Not found"})

    return httpx.MockTransport(handler)


@pytest.fixture(scope="session", autouse=True)
def setup_genie_test_env():
    set_commerce_auth_client(CommerceAuthClient(transport=_make_fake_commerce_auth_transport()))
    init_metadata_db()
    yield
    engine.dispose()
    for p in (TEST_DB, TEST_CP_DB):
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def register_and_get_token(client: TestClient, email: str, password: str = "Secret1234", diet: str = "veg") -> tuple[str, str]:
    resp = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": password,
            "name": "Test User",
            "city": "Bengaluru",
            "diet": diet,
            "allergens": ["peanuts"],
            "default_budget": 500,
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    return body["session_token"], body["user_id"]
