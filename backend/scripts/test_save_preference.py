from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import User
from app.services.preference_service import (
    save_preference,
    get_explicit_preferences,
)


def main():
    db = SessionLocal()

    try:
        user = db.scalar(select(User).limit(1))

        if user is None:
            print("No user found.")
            return

        user_id = user.id

        # Save two explicit preferences.
        save_preference(
            db,
            user_id,
            "preferred_restaurant",
            "Meghana Foods",
        )

        save_preference(
            db,
            user_id,
            "spice_preference",
            "medium",
        )

        print("Preferences saved.")

        # Update an existing preference.
        save_preference(
            db,
            user_id,
            "spice_preference",
            "high",
        )

        print("Existing preference updated.")

        # Retrieve preferences.
        preferences = get_explicit_preferences(db, user_id)

        print("\nRetrieved preferences:")
        print(preferences)

        assert preferences["preferred_restaurant"] == "Meghana Foods"
        assert preferences["spice_preference"] == "high"

        print("\nAll preference tests passed.")

    finally:
        db.close()


if __name__ == "__main__":
    main()
