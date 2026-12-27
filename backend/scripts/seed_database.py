"""Fast, idempotent database seeding script for Twiggy Genie.

Reads restaurants.json and dishes.json from backend/data/ and bulk-upserts
every record while preserving the original IDs (R001-R120, D0001-D3000).
Uses dialect-native INSERT ... ON CONFLICT DO UPDATE in batches so remote
Supabase PostgreSQL seeding completes in a few seconds instead of thousands
of per-row round-trips.
"""

import json
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.models import Dish, Restaurant  # noqa: F401 - ensures all models are registered


def _bulk_upsert(
    db: Session,
    model,
    rows: list[dict],
    conflict_cols: list[str],
    batch_size: int = 500,
) -> None:
    if not rows:
        return

    dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"
    if dialect_name == "postgresql":
        insert_fn = pg_insert
    elif dialect_name == "sqlite":
        insert_fn = sqlite_insert
    else:
        for row in rows:
            db.merge(model(**row))
        db.flush()
        return

    update_cols = [k for k in rows[0].keys() if k not in conflict_cols]
    for i in range(0, len(rows), batch_size):
        chunk = rows[i : i + batch_size]
        stmt = insert_fn(model).values(chunk)
        update_map = {col: getattr(stmt.excluded, col) for col in update_cols}
        stmt = stmt.on_conflict_do_update(
            index_elements=conflict_cols,
            set_=update_map,
        )
        db.execute(stmt)
    db.flush()


def seed_from_json(db: Session, data_dir: Path | None = None) -> tuple[int, int]:
    """Bulk-upsert all restaurants and dishes from JSON files into the given session."""
    settings = get_settings()
    resolved_dir = data_dir or settings.data_dir

    restaurants_path = resolved_dir / "restaurants.json"
    dishes_path = resolved_dir / "dishes.json"

    with restaurants_path.open("r", encoding="utf-8") as f:
        restaurants_data = json.load(f)
    with dishes_path.open("r", encoding="utf-8") as f:
        dishes_data = json.load(f)

    restaurant_rows = [
        {
            "id": r["id"],
            "name": r["name"],
            "city": r["city"],
            "cuisine": r["cuisine"],
            "description": r.get("description", ""),
            "lat": float(r["lat"]),
            "lng": float(r["lng"]),
            "rating": float(r["rating"]),
            "open_hours": r["open_hours"],
            "is_open": bool(r["is_open"]),
            "price_band": int(r["price_band"]),
        }
        for r in restaurants_data
    ]

    dish_rows = [
        {
            "id": d["id"],
            "restaurant_id": d["restaurant_id"],
            "name": d["name"],
            "veg_type": d["veg_type"],
            "jain_friendly": bool(d["jain_friendly"]),
            "spice_level": int(d["spice_level"]),
            "allergens": list(d.get("allergens") or []),
            "price": int(d["price"]),
            "prep_minutes": int(d["prep_minutes"]),
            "rating": float(d["rating"]),
        }
        for d in dishes_data
    ]

    _bulk_upsert(db, Restaurant, restaurant_rows, ["id"], batch_size=120)
    _bulk_upsert(db, Dish, dish_rows, ["id"], batch_size=500)

    db.commit()
    return len(restaurant_rows), len(dish_rows)


def main() -> None:
    start = time.perf_counter()
    schema = get_settings().db_schema
    print(f"Ensuring schema '{schema}' and tables exist...")
    init_db()
    db = SessionLocal()
    try:
        print("Seeding restaurants and dishes in bulk batches...")
        r_count, d_count = seed_from_json(db)
        elapsed = time.perf_counter() - start
        print(
            f"Seeded {r_count} restaurants and {d_count} dishes into schema '{schema}' "
            f"in {elapsed:.2f}s."
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
