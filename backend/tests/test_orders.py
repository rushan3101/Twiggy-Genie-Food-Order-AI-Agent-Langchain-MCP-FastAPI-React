from datetime import datetime, timedelta, timezone

from app.models import Order
from app.simulator.order_worker import advance_due_orders
from tests.conftest import auth_headers, get_eval_token


def _place_sample_order(client, token: str) -> str:
    assert client.post("/api/cart/items", headers=auth_headers(token), json={"dish_id": "D0001", "quantity": 1}).status_code == 201
    conf_id = client.post("/api/orders/preview", headers=auth_headers(token)).json()["confirmation_id"]
    placed = client.post("/api/orders/place", headers=auth_headers(token), json={"confirmation_id": conf_id})
    assert placed.status_code == 201
    return placed.json()["id"]


def test_order_lifecycle_progresses_and_rejects_late_cancel(client, db_session):
    token = get_eval_token(client, diet="veg", city="Bengaluru")
    order_id = _place_sample_order(client, token)

    expected_sequence = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    assert client.get(f"/api/orders/{order_id}/track", headers=auth_headers(token)).json()["status"] == "PLACED"

    for next_expected in expected_sequence[1:]:
        order = db_session.get(Order, order_id)
        order.next_status_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db_session.commit()
        assert advance_due_orders(db_session) >= 1

        track = client.get(f"/api/orders/{order_id}/track", headers=auth_headers(token)).json()
        assert track["status"] == next_expected

        if next_expected in {"PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"}:
            assert track["can_cancel"] is False
            late_cancel = client.post(f"/api/orders/{order_id}/cancel", headers=auth_headers(token))
            assert late_cancel.status_code == 409


def test_cancel_eligible_order_and_user_isolation(client):
    token_a = get_eval_token(client, diet="veg", city="Bengaluru")
    token_b = get_eval_token(client, diet="veg", city="Bengaluru")
    order_id = _place_sample_order(client, token_a)

    # Another user cannot read, track, or cancel User A's order
    assert client.get(f"/api/orders/{order_id}", headers=auth_headers(token_b)).status_code == 403
    assert client.get(f"/api/orders/{order_id}/track", headers=auth_headers(token_b)).status_code == 403
    assert client.post(f"/api/orders/{order_id}/cancel", headers=auth_headers(token_b)).status_code == 403

    cancel = client.post(f"/api/orders/{order_id}/cancel", headers=auth_headers(token_a))
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "CANCELLED"

    # Double cancel rejected
    assert client.post(f"/api/orders/{order_id}/cancel", headers=auth_headers(token_a)).status_code == 409
