from sqlalchemy import func, select

from app.models import Dish, Restaurant
from tests.conftest import auth_headers, get_eval_token


def test_dataset_ids_and_counts_preserved(db_session):
    assert db_session.scalar(select(func.count(Restaurant.id))) == 120
    assert db_session.scalar(select(func.count(Dish.id))) == 3000
    assert db_session.get(Restaurant, "R001") is not None
    assert db_session.get(Restaurant, "R120") is not None
    assert db_session.get(Dish, "D0001") is not None
    assert db_session.get(Dish, "D3000") is not None


def test_restaurant_search_filters_and_pagination(client):
    resp = client.get("/api/restaurants", params={"city": "Bengaluru", "is_open": True, "page": 1, "page_size": 10})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] > 0
    assert len(body["items"]) <= 10
    assert all(r["city"] == "Bengaluru" and r["is_open"] is True for r in body["items"])
    # Without user coordinates, ETA should be clearly flagged as estimated
    assert all(r["eta_is_estimated"] is True and r["eta_note"] for r in body["items"])

    # Exact coordinates switch ETA to non-estimated Haversine calculation
    with_coords = client.get(
        "/api/restaurants",
        params={"city": "Bengaluru", "user_lat": 12.9716, "user_lng": 77.5946, "max_eta_minutes": 45},
    )
    assert with_coords.status_code == 200
    items = with_coords.json()["items"]
    assert len(items) > 0
    assert all(r["eta_is_estimated"] is False and r["estimated_eta_minutes"] <= 45 for r in items)


def test_menu_retrieval_r001(client):
    resp = client.get("/api/restaurants/R001/menu")
    assert resp.status_code == 200
    data = resp.json()
    assert data["restaurant"]["id"] == "R001"
    assert data["total_dishes"] == 25
    assert any(d["id"] == "D0001" for d in data["dishes"])


def test_menu_marks_compatibility_for_authenticated_user(client):
    token = get_eval_token(client, diet="jain", allergens=[], city="Bengaluru")
    resp = client.get("/api/restaurants/R001/menu", headers=auth_headers(token))
    assert resp.status_code == 200
    d0001 = next(d for d in resp.json()["dishes"] if d["id"] == "D0001")
    # Inspected dataset: D0001 is veg, jain_friendly=False
    assert d0001["compatible"] is False
    assert d0001["incompatibility_reasons"]
