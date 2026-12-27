import uuid

from tests.conftest import auth_headers


def test_eval_token_creates_fresh_user_and_works(client):
    r1 = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanuts"], "city": "Delhi", "budget": 500},
    )
    r2 = client.post(
        "/api/eval/token",
        json={"diet": "jain", "allergens": ["dairy"], "city": "Mumbai", "budget": 350},
    )
    assert r1.status_code == 200
    assert r2.status_code == 200
    t1 = r1.json()["token"]
    t2 = r2.json()["token"]
    assert t1 != t2

    p1 = client.get("/api/profile", headers=auth_headers(t1))
    p2 = client.get("/api/profile", headers=auth_headers(t2))
    assert p1.status_code == 200
    assert p2.status_code == 200
    assert p1.json()["user_id"] != p2.json()["user_id"]
    assert p1.json()["diet"] == "veg"
    assert p1.json()["city"] == "Delhi"
    assert p1.json()["default_budget"] == 500
    # Plural "peanuts" is normalized to singular "peanut" matching the dataset
    assert "peanut" in p1.json()["allergens"]
    assert p2.json()["diet"] == "jain"


def test_register_login_and_profile_update(client):
    email = f"user_{uuid.uuid4().hex[:8]}@example.com"
    reg = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "name": "Asha",
            "city": "Bengaluru",
            "diet": "eggetarian",
            "allergens": ["shellfish"],
            "default_budget": 600,
        },
    )
    assert reg.status_code == 201
    token = reg.json()["token"]

    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    assert login.json()["user_id"] == reg.json()["user_id"]

    bad_login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    upd = client.patch(
        "/api/profile",
        headers=auth_headers(token),
        json={"address": "MG Road, Bengaluru", "lat": 12.9756, "lng": 77.6066, "allergens": ["peanut", "soy"]},
    )
    assert upd.status_code == 200
    assert upd.json()["address"] == "MG Road, Bengaluru"
    assert upd.json()["allergens"] == ["peanut", "soy"]


def test_protected_endpoint_requires_bearer_token(client):
    assert client.get("/api/profile").status_code == 401
    assert client.get("/api/cart").status_code == 401
    assert client.get("/api/orders").status_code == 401
