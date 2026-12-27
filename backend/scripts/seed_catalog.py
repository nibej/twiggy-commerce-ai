
import sys
import csv
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.core.database import engine, SessionLocal
from app.models import Base, Dish, Restaurant

DATA_DIR = PROJECT_ROOT / "data"


def parse_bool(value: str) -> bool:
    return value.strip().lower() in {"true", "1", "yes"}


def seed() -> tuple[int, int]:
    restaurants_path = DATA_DIR / "restaurants.csv"
    dishes_path = DATA_DIR / "dishes.csv"

    if not restaurants_path.exists() or not dishes_path.exists():
        raise FileNotFoundError(f"Dataset not found in {DATA_DIR}")

    Base.metadata.create_all(bind=engine)

    restaurant_rows = []
    with restaurants_path.open("r", encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            restaurant_rows.append({
                "id": row["id"],
                "name": row["name"],
                "city": row["city"],
                "cuisine": row["cuisine"],
                "description": row.get("description") or None,
                "lat": float(row["lat"]),
                "lng": float(row["lng"]),
                "rating": float(row["rating"]),
                "open_hours": row["open_hours"],
                "is_open": parse_bool(row["is_open"]),
                "price_band": int(row["price_band"]),
            })

    dish_rows = []
    with dishes_path.open("r", encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            allergens = [
                item.strip().lower()
                for item in row["allergens"].split(";")
                if item.strip()
            ]

            dish_rows.append({
                "id": row["id"],
                "restaurant_id": row["restaurant_id"],
                "name": row["name"],
                "veg_type": row["veg_type"].strip().lower(),
                "jain_friendly": parse_bool(row["jain_friendly"]),
                "spice_level": int(row["spice_level"]),
                "allergens": allergens,
                "price": int(row["price"]),
                "prep_minutes": int(row["prep_minutes"]),
                "rating": float(row["rating"]),
            })

    db: Session = SessionLocal()

    try:
        # Bulk insert/update restaurants
        restaurant_stmt = insert(Restaurant).values(restaurant_rows)
        restaurant_stmt = restaurant_stmt.on_conflict_do_update(
            index_elements=["id"],
            set_={
                column: getattr(restaurant_stmt.excluded, column)
                for column in restaurant_rows[0]
                if column != "id"
            },
        )

        db.execute(restaurant_stmt)
        print(f"Processed {len(restaurant_rows)} restaurants")

        # Bulk insert/update dishes in batches
        batch_size = 500

        for start in range(0, len(dish_rows), batch_size):
            batch = dish_rows[start:start + batch_size]

            dish_stmt = insert(Dish).values(batch)
            dish_stmt = dish_stmt.on_conflict_do_update(
                index_elements=["id"],
                set_={
                    column: getattr(dish_stmt.excluded, column)
                    for column in batch[0]
                    if column != "id"
                },
            )

            db.execute(dish_stmt)
            print(f"Processed dishes: {min(start + batch_size, len(dish_rows))}/{len(dish_rows)}")

        db.commit()

        return len(restaurant_rows), len(dish_rows)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    restaurants, dishes = seed()
    print(f"Seed complete: {restaurants} restaurants, {dishes} dishes")
