from tests.conftest import auth_headers, find_dish, get_eval_token


def test_allergen_dish_rejected_plural_and_singular(client, db_session):
    peanut_dish = find_dish(db_session, veg_type="veg", allergen="peanut", is_open=True)
    # Plural "peanuts" in eval request must block dataset's singular "peanut"
    token = get_eval_token(client, diet="veg", allergens=["peanuts"], city="Delhi")
    resp = client.post("/api/cart/items", headers=auth_headers(token), json={"dish_id": peanut_dish.id, "quantity": 1})
    assert resp.status_code == 400
    assert "allergen" in resp.json()["detail"].lower()


def test_diet_incompatible_dish_rejected(client, db_session):
    nonveg_dish = find_dish(db_session, veg_type="nonveg", is_open=True)
    egg_dish = find_dish(db_session, veg_type="egg", is_open=True)

    veg_token = get_eval_token(client, diet="veg", city="Mumbai")
    assert client.post("/api/cart/items", headers=auth_headers(veg_token), json={"dish_id": nonveg_dish.id, "quantity": 1}).status_code == 400
    assert client.post("/api/cart/items", headers=auth_headers(veg_token), json={"dish_id": egg_dish.id, "quantity": 1}).status_code == 400

    egg_token = get_eval_token(client, diet="eggetarian", city="Mumbai")
    assert client.post("/api/cart/items", headers=auth_headers(egg_token), json={"dish_id": nonveg_dish.id, "quantity": 1}).status_code == 400
    assert client.post("/api/cart/items", headers=auth_headers(egg_token), json={"dish_id": egg_dish.id, "quantity": 1}).status_code == 201


def test_jain_compatibility_enforced(client, db_session):
    jain_token = get_eval_token(client, diet="jain", city="Bengaluru")
    # D0001 is veg, jain_friendly=False
    bad = client.post("/api/cart/items", headers=auth_headers(jain_token), json={"dish_id": "D0001", "quantity": 1})
    assert bad.status_code == 400
    assert "jain" in bad.json()["detail"].lower()

    jain_dish = find_dish(db_session, veg_type="veg", jain_friendly=True, is_open=True)
    ok = client.post("/api/cart/items", headers=auth_headers(jain_token), json={"dish_id": jain_dish.id, "quantity": 1})
    assert ok.status_code == 201


def test_closed_restaurant_rejected(client, db_session):
    closed_dish = find_dish(db_session, veg_type="veg", no_allergens=True, is_open=False)
    token = get_eval_token(client, diet="nonveg", city="Bengaluru")
    resp = client.post("/api/cart/items", headers=auth_headers(token), json={"dish_id": closed_dish.id, "quantity": 1})
    assert resp.status_code == 400
    assert "closed" in resp.json()["detail"].lower()
