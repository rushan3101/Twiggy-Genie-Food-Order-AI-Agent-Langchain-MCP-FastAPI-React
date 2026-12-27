from tests.conftest import get_eval_token, mcp_rpc


def test_health_endpoint_open(mcp_client):
    resp = mcp_client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["mcp_endpoint"] == "/mcp"


def test_mcp_rejects_missing_bearer_token(mcp_client):
    resp = mcp_client.post(
        "/mcp",
        headers={"Accept": "application/json, text/event-stream"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert resp.status_code == 401
    assert "bearer" in resp.json()["detail"].lower()


def test_mcp_rejects_invalid_bearer_token(mcp_client):
    resp = mcp_client.post(
        "/mcp",
        headers={
            "Authorization": "Bearer not-a-real-jwt-token",
            "Accept": "application/json, text/event-stream",
        },
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert resp.status_code == 401


def test_mcp_accepts_valid_eval_token(mcp_client):
    token = get_eval_token(diet="veg", allergens=["peanuts"], city="Delhi", budget=500)
    resp = mcp_rpc(
        mcp_client,
        token,
        "initialize",
        params={
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "pytest-client", "version": "1.0.0"},
        },
    )
    assert "result" in resp
    assert resp["result"]["serverInfo"]["name"] == "Twiggy Genie"


def test_eval_token_proxy_returns_usable_mcp_bearer_token(mcp_client):
    resp = mcp_client.post(
        "/api/eval/token",
        json={
            "diet": "veg",
            "allergens": ["peanut"],
            "city": "Bengaluru",
            "budget": 500,
        },
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["token"]
    assert isinstance(token, str) and len(token) > 10

    # Returned token must immediately authenticate against /mcp on the same app
    init_resp = mcp_rpc(
        mcp_client,
        token,
        "initialize",
        params={
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "eval-proxy-test", "version": "1.0.0"},
        },
    )
    assert "result" in init_resp
    assert init_resp["result"]["serverInfo"]["name"] == "Twiggy Genie"

    # Invalid diet payload should pass Commerce API's 422 status code unchanged
    bad_resp = mcp_client.post("/api/eval/token", json={"diet": "invalid_diet"})
    assert bad_resp.status_code == 422
