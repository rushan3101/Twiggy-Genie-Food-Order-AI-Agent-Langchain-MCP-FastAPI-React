import uuid

from tests.conftest import register_and_get_token


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["checkpoint_schema"] == "agent"


def test_register_login_me_logout_and_cookie_security(client):
    email = f"genie_{uuid.uuid4().hex[:8]}@example.com"
    session_token, user_id = register_and_get_token(client, email)

    # Commerce token must NEVER be returned to the client
    login_resp = client.post("/api/auth/login", json={"email": email, "password": "Secret1234"})
    assert login_resp.status_code == 200
    body = login_resp.json()
    assert body["user_id"] == user_id
    assert "COMMERCE_TOK_" not in str(body)
    assert "genie_session" in login_resp.cookies

    # Wrong password rejected
    bad_login = client.post("/api/auth/login", json={"email": email, "password": "WrongPassword"})
    assert bad_login.status_code == 401

    # /api/auth/me works with Bearer session token
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {session_token}"})
    assert me.status_code == 200
    assert me.json()["email"] == email
    assert me.json()["diet"] == "veg"

    # Logout revokes the session token
    logout = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {session_token}"})
    assert logout.status_code == 200
    after_logout = client.get("/api/auth/me", headers={"Authorization": f"Bearer {session_token}"})
    assert after_logout.status_code == 401


def test_unauthenticated_requests_rejected(client):
    client.cookies.clear()
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/conversations").status_code == 401
    assert client.post("/api/conversations", json={}).status_code == 401
