import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from starlette.testclient import TestClient

MCP_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = MCP_DIR.parent
BACKEND_DIR = ROOT_DIR / "backend"

# Put mcp-server on sys.path as primary app
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

# Configure isolated SQLite DB for the embedded Commerce API under test
TEST_DB_PATH = MCP_DIR / "tests" / "_test_mcp_commerce.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["ENABLE_ORDER_SIMULATOR"] = "false"
os.environ["SECRET_KEY"] = "test-mcp-secret-key-twiggy-genie-123456"

# Temporarily import backend app under a non-conflicting alias via subprocess? No:
# backend and mcp-server both use `app`, so we load backend's `app` modules in an isolated
# import context only via importlib or run a real TestClient on backend's app.
# Simplest clean approach: import Commerce API using its package path by swapping sys.modules['app'] once.


def _load_backend_app():
    saved_app_modules = {
        k: v for k, v in sys.modules.items() if k == "app" or k.startswith("app.")
    }
    for k in list(saved_app_modules.keys()):
        del sys.modules[k]

    sys.path.insert(0, str(BACKEND_DIR))
    try:
        from app.config import get_settings as backend_get_settings

        backend_get_settings.cache_clear()
        from app.database import Base, SessionLocal, engine, init_db
        from app.main import app as commerce_app
        from scripts.seed_database import seed_from_json

        init_db()
        with SessionLocal() as db:
            seed_from_json(db)

        return commerce_app, engine
    finally:
        # Remove backend `app.*` modules and restore mcp-server `app.*` modules
        for k in list(sys.modules.keys()):
            if k == "app" or k.startswith("app."):
                del sys.modules[k]
        sys.path.remove(str(BACKEND_DIR))
        sys.modules.update(saved_app_modules)


COMMERCE_APP, COMMERCE_ENGINE = _load_backend_app()

from app.main import app as mcp_app
from app.services.commerce_client import CommerceClient, set_commerce_client

# Wire the MCP server's httpx client directly to the live FastAPI Commerce API
_transport = httpx.ASGITransport(app=COMMERCE_APP)
set_commerce_client(CommerceClient(base_url="http://commerce.test", transport=_transport))


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_db():
    yield
    set_commerce_client(None)
    COMMERCE_ENGINE.dispose()
    if TEST_DB_PATH.exists():
        try:
            TEST_DB_PATH.unlink()
        except OSError:
            pass


@pytest.fixture(scope="session")
def mcp_client():
    with TestClient(mcp_app) as client:
        yield client


def get_eval_token(
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 500,
) -> str:
    with TestClient(COMMERCE_APP) as client:
        resp = client.post(
            "/api/eval/token",
            json={
                "diet": diet,
                "allergens": allergens or [],
                "city": city,
                "budget": budget,
            },
        )
        assert resp.status_code == 200, resp.text
        return resp.json()["token"]


def mcp_rpc(
    client: TestClient,
    token: str,
    method: str,
    params: dict[str, Any] | None = None,
    req_id: int = 1,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "jsonrpc": "2.0",
        "id": req_id,
        "method": method,
    }
    if params is not None:
        payload["params"] = params

    resp = client.post(
        "/mcp",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        },
        json=payload,
    )
    assert resp.status_code == 200, f"HTTP {resp.status_code}: {resp.text}"
    return resp.json()


def parse_tool_result(rpc_response: dict[str, Any]) -> dict[str, Any]:
    assert "result" in rpc_response, f"Expected result, got: {rpc_response}"
    result = rpc_response["result"]
    if "structuredContent" in result and isinstance(result["structuredContent"], dict):
        data = result["structuredContent"]
        # FastMCP wraps dict returns directly or under "result"
        if "result" in data and isinstance(data["result"], dict) and len(data) == 1:
            return data["result"]
        return data
    content = result.get("content", [])
    assert content and content[0].get("type") == "text", f"Unexpected content: {result}"
    return json.loads(content[0]["text"])
