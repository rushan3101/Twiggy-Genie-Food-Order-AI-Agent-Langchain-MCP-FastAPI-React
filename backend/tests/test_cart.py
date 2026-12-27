from tests.conftest import auth_headers, find_dish, get_eval_token


def test_add_d0001_compatible_profile_update_remove(client):
    # D0001 is Mysore Masala Dosa (veg, jain_friendly=False, allergens=[], R001 is open)
    token = get_eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru")

    add = client.post(
        "/api/cart/items",
        headers=auth_headers(token),
        json={"dish_id": "D0001", "quantity": 1},
    )
    assert add.status_code == 201, add.text
    cart = add.json()
    assert cart["total_items"] == 1
    assert cart["items"][0]["dish_id"] == "D0001"
    item_id = cart["items"][0]["id"]

    upd = client.patch(
        f"/api/cart/items/{item_id}",
        headers=auth_headers(token),
        json={"quantity": 2},
    )
    assert upd.status_code == 200
    assert upd.json()["total_items"] == 2
    assert upd.json()["total_amount"] == cart["items"][0]["current_price"] * 2

    rem = client.delete(f"/api/cart/items/{item_id}", headers=auth_headers(token))
    assert rem.status_code == 200
    assert rem.json()["total_items"] == 0


def test_cart_isolation_between_users(client, db_session):
    token_a = get_eval_token(client, diet="veg", city="Bengaluru")
    token_b = get_eval_token(client, diet="veg", city="Bengaluru")

    add_a = client.post("/api/cart/items", headers=auth_headers(token_a), json={"dish_id": "D0001", "quantity": 1})
    assert add_a.status_code == 201
    item_a_id = add_a.json()["items"][0]["id"]

    cart_b = client.get("/api/cart", headers=auth_headers(token_b))
    assert cart_b.status_code == 200
    assert cart_b.json()["items"] == []

    # User B cannot modify or delete User A's cart item
    assert (
        client.patch(f"/api/cart/items/{item_a_id}", headers=auth_headers(token_b), json={"quantity": 5}).status_code
        == 404
    )
    assert client.delete(f"/api/cart/items/{item_a_id}", headers=auth_headers(token_b)).status_code == 404


def test_cart_rejects_different_restaurant_until_cleared(client, db_session):
    token = get_eval_token(client, diet="nonveg", city="Bengaluru")
    assert client.post("/api/cart/items", headers=auth_headers(token), json={"dish_id": "D0001", "quantity": 1}).status_code == 201

    other_dish = find_dish(db_session, is_open=True)
    # Pick a dish not in R001
    from sqlalchemy import select
    from app.models import Dish, Restaurant

    other = db_session.scalar(
        select(Dish).join(Restaurant).where(Restaurant.is_open.is_(True), Dish.restaurant_id != "R001")
    )
    assert other is not None
    conflict = client.post("/api/cart/items", headers=auth_headers(token), json={"dish_id": other.id, "quantity": 1})
    assert conflict.status_code == 409

    assert client.delete("/api/cart", headers=auth_headers(token)).status_code == 200
    assert client.post("/api/cart/items", headers=auth_headers(token), json={"dish_id": other.id, "quantity": 1}).status_code == 201
