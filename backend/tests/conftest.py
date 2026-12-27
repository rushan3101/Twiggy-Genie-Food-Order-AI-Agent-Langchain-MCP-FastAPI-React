import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Use an isolated test SQLite database and disable the background simulator thread during pytest
TEST_DB_PATH = BACKEND_DIR / "tests" / "_test_twiggy.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["ENABLE_ORDER_SIMULATOR"] = "false"
os.environ["SECRET_KEY"] = "test-secret-key-twiggy-genie-123456"

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings

get_settings.cache_clear()

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Dish, Restaurant
from scripts.seed_database import seed_from_json


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_from_json(db)
    yield
    engine.dispose()
    if TEST_DB_PATH.exists():
        try:
            TEST_DB_PATH.unlink()
        except OSError:
            pass


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def db_session():
    with SessionLocal() as db:
        yield db


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def get_eval_token(client: TestClient, *, diet="veg", allergens=None, city="Bengaluru", budget=500) -> str:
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
    data = resp.json()
    assert "token" in data and isinstance(data["token"], str)
    return data["token"]


def find_dish(db, *, veg_type=None, jain_friendly=None, allergen=None, no_allergens=False, is_open=True, min_price=None, max_price=None) -> Dish:
    from sqlalchemy import select

    stmt = select(Dish).join(Restaurant).where(Restaurant.is_open.is_(is_open))
    if veg_type is not None:
        stmt = stmt.where(Dish.veg_type == veg_type)
    if jain_friendly is not None:
        stmt = stmt.where(Dish.jain_friendly.is_(jain_friendly))
    if min_price is not None:
        stmt = stmt.where(Dish.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    for dish in db.scalars(stmt).all():
        if allergen is not None and allergen not in (dish.allergens or []):
            continue
        if no_allergens and (dish.allergens or []):
            continue
        return dish
    raise AssertionError("Could not find a matching dish in the seeded dataset.")
