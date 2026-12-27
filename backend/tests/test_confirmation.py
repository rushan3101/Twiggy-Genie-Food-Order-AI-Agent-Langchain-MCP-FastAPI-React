from datetime import datetime, timedelta, timezone

from app.models import OrderConfirmation
from tests.conftest import auth_headers, get_eval_token


def test_preview_and_place_order_happy_path(client):
    token = get_eval_token(client, diet="veg", city="Bengaluru")
    assert client.post("/api/cart/items", headers=auth_headers(token), json={"dish_id": "D0001", "quantity": 1}).status_code == 201

    preview = client.post("/api/orders/preview", headers=auth_headers(token))
    assert preview.status_code == 200, preview.text
    p = preview.json()
    assert p["confirmation_id"].startswith("CONF_")
    assert p["total"] == 343
    assert p["expires_in_seconds"] == 300
    assert p["requires_extra_approval"] is False

    place = client.post(
        "/api/orders/place",
        headers=auth_headers(token),
        json={"confirmation_id": p["confirmation_id"]},
    )
    assert place.status_code == 201, place.text
    order = place.json()
    assert order["status"] == "PLACED"
    assert order["total_amount"] == 343
    assert order["items"][0]["dish_id"] == "D0001"

    # Cart should now be empty
    assert client.get("/api/cart", headers=auth_headers(token)).json()["items"] == []


def test_place_without_valid_confirmation_rejected(client):
    token = get_eval_token(client, diet="veg", city="Bengaluru")
    assert client.post("/api/cart/items", headers=auth_headers(token), json={"dish_id": "D0001", "quantity": 1}).status_code == 201

    assert client.post("/api/orders/place", headers=auth_headers(token), json={"confirmation_id": "CONF_FAKE"}).status_code == 404
    assert client.post("/api/orders/place", headers=auth_headers(token), json={}).status_code == 422


def test_expired_confirmation_rejected(client, db_session):
    token = get_eval_token(client, diet="veg", city="Bengaluru")
    assert client.post("/api/cart/items", headers=auth_headers(token), json={"dish_id": "D0001", "quantity": 1}).status_code == 201

    conf_id = client.post("/api/orders/preview", headers=auth_headers(token)).json()["confirmation_id"]
    conf = db_session.get(OrderConfirmation, conf_id)
    conf.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    db_session.commit()

    resp = client.post("/api/orders/place", headers=auth_headers(token), json={"confirmation_id": conf_id})
    assert resp.status_code == 400
    assert "expired" in resp.json()["detail"].lower()


def test_reused_confirmation_rejected(client):
    token = get_eval_token(client, diet="veg", city="Bengaluru")
    assert client.post("/api/cart/items", headers=auth_headers(token), json={"dish_id": "D0001", "quantity": 1}).status_code == 201

    conf_id = client.post("/api/orders/preview", headers=auth_headers(token)).json()["confirmation_id"]
    assert client.post("/api/orders/place", headers=auth_headers(token), json={"confirmation_id": conf_id}).status_code == 201

    # Re-add item and attempt to reuse the old confirmation
    assert client.post("/api/cart/items", headers=auth_headers(token), json={"dish_id": "D0001", "quantity": 1}).status_code == 201
    reuse = client.post("/api/orders/place", headers=auth_headers(token), json={"confirmation_id": conf_id})
    assert reuse.status_code == 409
    assert "already been used" in reuse.json()["detail"].lower()


def test_changed_cart_invalidates_confirmation(client):
    token = get_eval_token(client, diet="veg", city="Bengaluru")
    add = client.post("/api/cart/items", headers=auth_headers(token), json={"dish_id": "D0001", "quantity": 1})
    assert add.status_code == 201
    item_id = add.json()["items"][0]["id"]

    conf_id = client.post("/api/orders/preview", headers=auth_headers(token)).json()["confirmation_id"]
    # Change quantity after preview
    assert client.patch(f"/api/cart/items/{item_id}", headers=auth_headers(token), json={"quantity": 2}).status_code == 200

    place = client.post("/api/orders/place", headers=auth_headers(token), json={"confirmation_id": conf_id})
    assert place.status_code == 409
    assert "changed" in place.json()["detail"].lower()


def test_confirmation_cannot_be_used_by_another_user(client):
    token_a = get_eval_token(client, diet="veg", city="Bengaluru")
    token_b = get_eval_token(client, diet="veg", city="Bengaluru")
    assert client.post("/api/cart/items", headers=auth_headers(token_a), json={"dish_id": "D0001", "quantity": 1}).status_code == 201
    assert client.post("/api/cart/items", headers=auth_headers(token_b), json={"dish_id": "D0001", "quantity": 1}).status_code == 201

    conf_a = client.post("/api/orders/preview", headers=auth_headers(token_a)).json()["confirmation_id"]
    stolen = client.post("/api/orders/place", headers=auth_headers(token_b), json={"confirmation_id": conf_a})
    assert stolen.status_code == 403


def test_high_value_order_requires_extra_approval(client):
    token = get_eval_token(client, diet="veg", city="Bengaluru", budget=5000)
    # 7 * 343 = ₹2,401 (> ₹2,000)
    assert client.post("/api/cart/items", headers=auth_headers(token), json={"dish_id": "D0001", "quantity": 7}).status_code == 201

    preview = client.post("/api/orders/preview", headers=auth_headers(token)).json()
    assert preview["total"] == 2401
    assert preview["requires_extra_approval"] is True

    # Without explicit approval -> rejected with 409
    blocked = client.post(
        "/api/orders/place",
        headers=auth_headers(token),
        json={"confirmation_id": preview["confirmation_id"]},
    )
    assert blocked.status_code == 409

    # With explicit approval -> succeeds
    approved = client.post(
        "/api/orders/place",
        headers=auth_headers(token),
        json={"confirmation_id": preview["confirmation_id"], "user_confirmed_high_value": True},
    )
    assert approved.status_code == 201
    assert approved.json()["total_amount"] == 2401
