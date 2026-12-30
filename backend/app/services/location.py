from fastapi import HTTPException


def normalize_city(city: str | None) -> str | None:
    """Normalize a city name for case-insensitive comparisons."""
    if city is None:
        return None

    normalized = city.strip().casefold()
    return normalized or None


def validate_restaurant_city_for_user(restaurant, profile) -> None:
    """
    Enforce the authenticated user's saved profile city.

    A profile without a city cannot be used for ordering until the user
    completes their location details.
    """
    profile_city = normalize_city(profile.city if profile else None)

    if profile_city is None:
        raise HTTPException(
            status_code=400,
            detail="Please set your city in your profile before ordering.",
        )

    restaurant_city = normalize_city(restaurant.city)

    if restaurant_city != profile_city:
        raise HTTPException(
            status_code=403,
            detail=(
                f"This restaurant is in {restaurant.city}, but your profile "
                f"city is {profile.city}. You can only order from restaurants "
                f"in your profile city."
            ),
        )
