
from sqlalchemy import select, func

from app.core.database import SessionLocal
from app.models import User, Order
from app.services.preference_service import (
    get_explicit_preferences,
    get_preference_context,
)


def main():
    db = SessionLocal()

    try:
        # Find a user who has placed orders.
        user = db.scalar(
            select(User)
            .join(Order, Order.user_id == User.id)
            .limit(1)
        )

        if user is None:
            print("No users with orders found in the database.")
            return

        print("Testing preference service...")
        print(f"User ID: {user.id}")

        # Test explicit preference retrieval.
        preferences = get_explicit_preferences(db, user.id)

        print("\nExplicit preferences:")
        print(preferences)

        # Test order-history analysis.
        context = get_preference_context(db, user.id)

        print("\nPreference context:")
        print(context)

        print("\nPreference service test completed.")

    except Exception as exc:
        print(f"Test failed: {exc}")
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
