from sqlalchemy import select, func, desc
from sqlalchemy.orm import Session

from app.models import (
    CustomerPreference,
    Order,
    OrderItem,
    Restaurant,
)


def save_preference(
    db: Session,
    user_id: str,
    preference_key: str,
    preference_value: str,
) -> CustomerPreference:
    """
    Save or update an explicit customer preference.
    """

    preference_key = preference_key.strip().lower()
    preference_value = preference_value.strip()

    if not preference_key or not preference_value:
        raise ValueError("Preference key and value cannot be empty")

    preference = db.scalar(
        select(CustomerPreference).where(
            CustomerPreference.user_id == user_id,
            CustomerPreference.preference_key == preference_key,
        )
    )

    if preference:
        preference.preference_value = preference_value
    else:
        preference = CustomerPreference(
            user_id=user_id,
            preference_key=preference_key,
            preference_value=preference_value,
            source="explicit",
        )
        db.add(preference)

    db.commit()
    db.refresh(preference)

    return preference


def get_explicit_preferences(
    db: Session,
    user_id: str,
) -> dict:
    """
    Retrieve explicitly saved customer preferences.
    """

    preferences = db.scalars(
        select(CustomerPreference).where(
            CustomerPreference.user_id == user_id
        )
    ).all()

    return {
        preference.preference_key: preference.preference_value
        for preference in preferences
    }


def get_preference_context(
    db: Session,
    user_id: str,
) -> dict:
    """
    Build customer preference context using explicit preferences
    and delivered order history.
    """

    explicit_preferences = get_explicit_preferences(db, user_id)

    # Count delivered orders.
    delivered_orders = db.scalar(
        select(func.count(Order.id)).where(
            Order.user_id == user_id,
            Order.status == "DELIVERED",
        )
    ) or 0

    context = {
        "explicit_preferences": explicit_preferences,
        "order_history": {
            "delivered_order_count": delivered_orders,
            "frequent_restaurants": [],
            "frequent_cuisines": [],
            "frequent_dishes": [],
        },
    }

    # Avoid drawing conclusions from insufficient history.
    if delivered_orders < 2:
        return context

    # Frequently ordered restaurants.
    restaurant_results = db.execute(
        select(
            Restaurant.name,
            func.count(Order.id).label("order_count"),
        )
        .join(Order, Order.restaurant_id == Restaurant.id)
        .where(
            Order.user_id == user_id,
            Order.status == "DELIVERED",
        )
        .group_by(Restaurant.id, Restaurant.name)
        .order_by(desc("order_count"))
        .limit(3)
    ).all()

    context["order_history"]["frequent_restaurants"] = [
        {
            "name": name,
            "order_count": count,
        }
        for name, count in restaurant_results
        if count >= 2
    ]

    # Frequently ordered cuisines.
    cuisine_results = db.execute(
        select(
            Restaurant.cuisine,
            func.count(Order.id).label("order_count"),
        )
        .join(Order, Order.restaurant_id == Restaurant.id)
        .where(
            Order.user_id == user_id,
            Order.status == "DELIVERED",
        )
        .group_by(Restaurant.cuisine)
        .order_by(desc("order_count"))
        .limit(3)
    ).all()

    context["order_history"]["frequent_cuisines"] = [
        {
            "cuisine": cuisine,
            "order_count": count,
        }
        for cuisine, count in cuisine_results
        if count >= 2
    ]

    # Frequently ordered dishes.
    dish_results = db.execute(
        select(
            OrderItem.dish_name,
            func.sum(OrderItem.quantity).label("quantity_ordered"),
        )
        .join(Order, Order.id == OrderItem.order_id)
        .where(
            Order.user_id == user_id,
            Order.status == "DELIVERED",
        )
        .group_by(OrderItem.dish_name)
        .order_by(desc("quantity_ordered"))
        .limit(5)
    ).all()

    context["order_history"]["frequent_dishes"] = [
        {
            "dish_name": dish_name,
            "quantity_ordered": quantity,
        }
        for dish_name, quantity in dish_results
        if quantity >= 2
    ]

    return context
