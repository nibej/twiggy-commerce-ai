from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import jwt
from jwt.exceptions import InvalidTokenError

from app.core.config import settings
from app.core.database import get_db
from app.models.account import User, UserProfile
from app.models.catalog import Dish, Restaurant
import math

from app.services.delivery import calculate_delivery_estimate
from app.services.location import normalize_city, validate_restaurant_city_for_user

optional_bearer = HTTPBearer(auto_error=False)

router = APIRouter()


# -------------------------
# Response schemas
# -------------------------

class RestaurantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    description: str | None
    rating: float
    is_open: bool
    open_hours: str
    price_band: int
    distance_km: float | None = None
    prep_minutes: int | None = None
    delivery_eta_minutes: int | None = None


class RestaurantSearchResponse(BaseModel):
    total: int
    page: int
    page_size: int
    total_pages: int
    restaurants: list[RestaurantResponse]


class DishResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float


class MenuResponse(BaseModel):
    restaurant_id: str
    restaurant_name: str
    total: int
    page: int
    page_size: int
    total_pages: int
    applied_diet: str | None
    applied_allergens: list[str]
    dishes: list[DishResponse]


def get_optional_profile(
    credentials: HTTPAuthorizationCredentials | None,
    db: Session,
) -> UserProfile | None:
    """
    Return the authenticated user's profile when a bearer token is supplied.
    Public menu browsing is allowed when no token is supplied.
    """

    if credentials is None:
        return None

    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )

        user_id = payload.get("sub")
        if not user_id:
            raise InvalidTokenError("Token subject is missing")

    except InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.get(User, user_id)

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return db.get(UserProfile, user_id)


@router.get(
    "/restaurants/{restaurant_id}/menu",
    response_model=MenuResponse,
)
def get_restaurant_menu(
    restaurant_id: str,
    diet: str | None = Query(
        default=None,
        description="veg, nonveg, eggetarian or jain",
    ),
    allergens: list[str] | None = Query(
        default=None,
        description="Repeat the parameter for multiple allergens",
    ),
    min_price: int | None = Query(default=None, ge=0),
    max_price: int | None = Query(default=None, ge=0),
    max_spice_level: int | None = Query(default=None, ge=0, le=5),
    jain_friendly: bool | None = Query(default=None),
    search: str | None = Query(default=None, min_length=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    credentials: HTTPAuthorizationCredentials | None = Depends(
        optional_bearer
    ),
    db: Session = Depends(get_db),
):
    # 1. Find restaurant
    restaurant = db.get(Restaurant, restaurant_id)

    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found",
        )

    # 2. Load profile if a JWT was supplied
    profile = get_optional_profile(credentials, db)

    # Authenticated users can only browse menus in their saved profile city.
    if profile is not None:
        validate_restaurant_city_for_user(restaurant, profile)

    # 3. Explicit query filters override saved profile settings
    effective_diet = (
        diet.strip().lower()
        if diet is not None
        else profile.diet.lower() if profile else None
    )

    if effective_diet not in {
        None, "veg", "nonveg", "eggetarian", "jain"
    }:
        raise HTTPException(
            status_code=400,
            detail="diet must be veg, nonveg, eggetarian or jain",
        )

    effective_allergens = (
        [a.strip().lower() for a in allergens if a.strip()]
        if allergens is not None
        else [
            a.strip().lower()
            for a in (profile.allergens or [])
            if a.strip()
        ] if profile else []
    )

    # 4. Build menu query
    query = select(Dish).where(
        Dish.restaurant_id == restaurant_id
    )

    # Diet restrictions
    if effective_diet == "veg":
        query = query.where(Dish.veg_type == "veg")

    elif effective_diet == "eggetarian":
        query = query.where(
            Dish.veg_type.in_(["veg", "egg"])
        )

    elif effective_diet == "jain":
        query = query.where(
            Dish.veg_type == "veg",
            Dish.jain_friendly.is_(True),
        )

    # Non-veg users can eat any category, subject to allergen filters.

    # Optional Jain-only filter
    if jain_friendly is True:
        query = query.where(
            Dish.veg_type == "veg",
            Dish.jain_friendly.is_(True),
        )

    # Allergen exclusion
    if effective_allergens:
        query = query.where(
            Dish.allergens.is_not(None),
            ~Dish.allergens.overlap(effective_allergens),
        )

    # Price filters
    if min_price is not None:
        query = query.where(Dish.price >= min_price)

    if max_price is not None:
        query = query.where(Dish.price <= max_price)

    if (
        min_price is not None
        and max_price is not None
        and min_price > max_price
    ):
        raise HTTPException(
            status_code=400,
            detail="min_price cannot be greater than max_price",
        )

    # Spice filter
    if max_spice_level is not None:
        query = query.where(
            Dish.spice_level <= max_spice_level
        )

    # Dish-name search
    if search:
        query = query.where(
            Dish.name.ilike(f"%{search.strip()}%")
        )

    # 5. Count matching dishes
    total = db.scalar(
        select(func.count()).select_from(query.subquery())
    ) or 0

    total_pages = (total + page_size - 1) // page_size

    # 6. Fetch paginated results
    dishes = db.scalars(
        query.order_by(
            Dish.rating.desc(),
            Dish.name.asc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return MenuResponse(
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        applied_diet=effective_diet,
        applied_allergens=effective_allergens,
        dishes=dishes,
    )

@router.get(
    "/restaurants",
    response_model=RestaurantSearchResponse,
)

def search_restaurants(
    city: str | None = Query(default=None, min_length=1),
    cuisine: str | None = Query(default=None, min_length=1),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    price_band: int | None = Query(default=None, ge=1, le=4),
    is_open: bool | None = Query(default=None),
    search: str | None = Query(default=None, min_length=1),
    customer_lat: float | None = Query(default=None, ge=-90, le=90),
    customer_lng: float | None = Query(default=None, ge=-180, le=180),
    sort_by: str = Query(
        default="rating",
        description="rating, distance or delivery_eta",
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    credentials: HTTPAuthorizationCredentials | None = Depends(
        optional_bearer
    ),
    db: Session = Depends(get_db),
):
    # 1. Validate sorting option
    if sort_by not in {"rating", "distance", "delivery_eta"}:
        raise HTTPException(
            status_code=400,
            detail="sort_by must be rating, distance or delivery_eta",
        )

    # 2. Validate customer coordinates
    if (customer_lat is None) != (customer_lng is None):
        raise HTTPException(
            status_code=400,
            detail="Provide both customer_lat and customer_lng",
        )

    # 3. Load authenticated user's profile, if supplied
    profile = get_optional_profile(credentials, db)

    # Explicit coordinates override saved coordinates
    origin_lat = (
        customer_lat
        if customer_lat is not None
        else profile.latitude if profile else None
    )

    origin_lng = (
        customer_lng
        if customer_lng is not None
        else profile.longitude if profile else None
    )

    # An authenticated user's saved city is authoritative.
    # An explicit city may narrow the request only when it matches that city.
    profile_city = (
        profile.city.strip()
        if profile and profile.city and profile.city.strip()
        else None
    )

    if profile is not None and profile_city is None:
        raise HTTPException(
            status_code=400,
            detail="Please set your city in your profile before searching restaurants.",
        )

    if profile_city and city and normalize_city(city) != normalize_city(profile_city):
        raise HTTPException(
            status_code=403,
            detail=(
                f"Your profile city is {profile_city}. "
                "You can only search restaurants in your profile city."
            ),
        )

    effective_city = profile_city or (city.strip() if city else None)

    # Use the authenticated profile's delivery origin whenever available.
    origin_city = profile_city or (city.strip() if city else None)

    has_origin = (
        origin_lat is not None and origin_lng is not None
    ) or origin_city is not None

    if sort_by in {"distance", "delivery_eta"} and not has_origin:
        raise HTTPException(
            status_code=400,
            detail=(
                "Provide a city filter, authenticate with a saved profile, "
                "or provide customer_lat and customer_lng to calculate delivery estimates"
            ),
        )

    # 4. Build restaurant query
    query = select(Restaurant)

    if effective_city:
        query = query.where(
            func.lower(Restaurant.city) == effective_city.lower()
        )

    if cuisine:
        query = query.where(
            Restaurant.cuisine.ilike(f"%{cuisine.strip()}%")
        )

    if min_rating is not None:
        query = query.where(
            Restaurant.rating >= min_rating
        )

    if price_band is not None:
        query = query.where(
            Restaurant.price_band == price_band
        )

    if is_open is not None:
        query = query.where(
            Restaurant.is_open == is_open
        )

    if search:
        query = query.where(
            Restaurant.name.ilike(f"%{search.strip()}%")
        )

    # 5. Fetch matching restaurants
    restaurants = db.scalars(
        query.order_by(Restaurant.name.asc())
    ).all()

    total = len(restaurants)

    if not restaurants:
        return RestaurantSearchResponse(
            total=0,
            page=page,
            page_size=page_size,
            total_pages=0,
            restaurants=[],
        )

    # 6. Calculate average preparation time for each restaurant
    restaurant_ids = [r.id for r in restaurants]

    prep_results = db.execute(
        select(
            Dish.restaurant_id,
            func.avg(Dish.prep_minutes).label("average_prep"),
        )
        .where(Dish.restaurant_id.in_(restaurant_ids))
        .group_by(Dish.restaurant_id)
    ).all()

    prep_by_restaurant = {
        row.restaurant_id: math.ceil(row.average_prep)
        for row in prep_results
        if row.average_prep is not None
    }

    # 7. Calculate delivery estimates
    enriched_restaurants = []

    for restaurant in restaurants:
        average_prep = prep_by_restaurant.get(restaurant.id)

        distance_km = None
        delivery_eta = None

        if has_origin and average_prep is not None:
            try:
                estimate = calculate_delivery_estimate(
                    restaurant_lat=restaurant.lat,
                    restaurant_lng=restaurant.lng,
                    customer_city=origin_city or "",
                    prep_minutes=average_prep,
                    customer_lat=origin_lat,
                    customer_lng=origin_lng,
                )

                distance_km = estimate["distance_km"]
                delivery_eta = estimate["delivery_eta_minutes"]

            except ValueError:
                # Keep restaurant discoverable if its city
                # has no configured fallback coordinates.
                pass

        restaurant_response = RestaurantResponse.model_validate(
            restaurant
        ).model_copy(
            update={
                "distance_km": distance_km,
                "prep_minutes": average_prep,
                "delivery_eta_minutes": delivery_eta,
            }
        )

        enriched_restaurants.append(restaurant_response)

    # 8. Sort results
    if sort_by == "rating":
        enriched_restaurants.sort(
            key=lambda r: (
                -(r.rating or 0),
                r.name,
            )
        )

    elif sort_by == "distance":
        enriched_restaurants.sort(
            key=lambda r: (
                r.distance_km is None,
                r.distance_km if r.distance_km is not None else float("inf"),
            )
        )

    elif sort_by == "delivery_eta":
        enriched_restaurants.sort(
            key=lambda r: (
                r.delivery_eta_minutes is None,
                r.delivery_eta_minutes
                if r.delivery_eta_minutes is not None
                else float("inf"),
            )
        )

    # 9. Pagination after sorting
    total_pages = (total + page_size - 1) // page_size

    start = (page - 1) * page_size
    end = start + page_size

    paginated_restaurants = enriched_restaurants[start:end]

    return RestaurantSearchResponse(
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        restaurants=paginated_restaurants,
    )
