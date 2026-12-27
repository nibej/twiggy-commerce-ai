from typing import Literal
from types import SimpleNamespace
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from app.models.account import User
from mcp.server.fastmcp import FastMCP, Context

from app.core.database import SessionLocal

from app.api.restaurants import (
    search_restaurants as rest_search_restaurants,
    get_optional_profile,
    get_restaurant_menu,
)

from app.api.cart import (
    add_to_cart as rest_add_to_cart,
    view_cart as rest_view_cart,
    update_cart_item as rest_update_cart_item,
    remove_cart_item as rest_remove_cart_item,
    AddCartItemRequest,
    UpdateCartItemRequest,
)

from app.api.orders import (
    preview_order as rest_preview_order,
    place_order as rest_place_order,
    track_order as rest_track_order,
    cancel_order as rest_cancel_order,
    PlaceOrderRequest,
)

mcp = FastMCP(
    name="Twiggy MCP Server",
    stateless_http=True,
    json_response=True,
    streamable_http_path="/",
)


def get_bearer_credentials(
    ctx: Context,
    required: bool = False,
) -> HTTPAuthorizationCredentials | None:
    """
    Extract the Authorization bearer token from the incoming MCP HTTP request.
    """

    request = ctx.request_context.request

    if request is None:
        raise ValueError("HTTP request context is unavailable")

    authorization = request.headers.get("authorization")

    if not authorization:
        if required:
            raise ValueError(
                "Authentication required. Provide Authorization: Bearer <token>."
            )
        return None

    parts = authorization.split(" ", 1)

    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise ValueError("Invalid Authorization header. Expected Bearer token.")

    return HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials=parts[1].strip(),
    )


@mcp.tool()
def get_my_profile(ctx: Context) -> dict:
    """
    Get the authenticated user's profile.

    Requires a valid JWT bearer token in the MCP HTTP Authorization header.
    Returns the user's city, dietary preference, allergens and default budget.
    """

    credentials = get_bearer_credentials(ctx, required=True)

    db = SessionLocal()

    try:
        profile = get_optional_profile(credentials, db)

        if profile is None:
            raise ValueError("User profile not found")

        return {
            "city": profile.city,
            "diet": profile.diet,
            "allergens": profile.allergens or [],
            "default_budget": profile.default_budget,
            "latitude": profile.latitude,
            "longitude": profile.longitude,
        }

    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc

    finally:
        db.close()


@mcp.tool()
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None,
    price_band: int | None = None,
    is_open: bool | None = None,
    search: str | None = None,
    customer_lat: float | None = None,
    customer_lng: float | None = None,
    sort_by: Literal["rating", "distance", "delivery_eta"] = "rating",
    page: int = 1,
    page_size: int = 10,
    ctx: Context = None,
) -> dict:
    """
    Search Twiggy restaurants.

    Supports city, cuisine, rating, price band, availability,
    distance, delivery ETA, sorting and pagination.

    When an authenticated user calls this tool, their saved city
    and coordinates are used as defaults.
    Explicit arguments override saved location information.
    """

    if ctx is None:
        raise ValueError("MCP request context is unavailable")

    credentials = get_bearer_credentials(ctx, required=False)

    db = SessionLocal()

    try:
        result = rest_search_restaurants(
            city=city,
            cuisine=cuisine,
            min_rating=min_rating,
            price_band=price_band,
            is_open=is_open,
            search=search,
            customer_lat=customer_lat,
            customer_lng=customer_lng,
            sort_by=sort_by,
            page=page,
            page_size=page_size,
            credentials=credentials,
            db=db,
        )

        return result.model_dump(mode="json")

    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc

    finally:
        db.close()


@mcp.tool()
def get_menu(
    restaurant_id: str,
    min_price: int | None = None,
    max_price: int | None = None,
    max_spice_level: int | None = None,
    jain_friendly: bool | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
    ctx: Context = None,
) -> dict:
    """
    Get a restaurant's menu.

    Requires an authenticated user.

    Automatically applies the authenticated user's saved dietary
    preference and allergen restrictions. These restrictions cannot
    be weakened through tool arguments.

    Supports price, spice, Jain-friendly, dish-name and pagination filters.
    """

    if ctx is None:
        raise ValueError("MCP request context is unavailable")

    credentials = get_bearer_credentials(ctx, required=True)

    # Validate arguments because this function is called directly,
    # not through FastAPI's HTTP parameter validation.
    if min_price is not None and min_price < 0:
        raise ValueError("min_price cannot be negative")

    if max_price is not None and max_price < 0:
        raise ValueError("max_price cannot be negative")

    if (
        min_price is not None
        and max_price is not None
        and min_price > max_price
    ):
        raise ValueError("min_price cannot exceed max_price")

    if max_spice_level is not None and not 0 <= max_spice_level <= 5:
        raise ValueError("max_spice_level must be between 0 and 5")

    if page < 1:
        raise ValueError("page must be at least 1")

    if not 1 <= page_size <= 100:
        raise ValueError("page_size must be between 1 and 100")

    db = SessionLocal()

    try:
        result = get_restaurant_menu(
            restaurant_id=restaurant_id,

            # Do not allow the caller to override profile restrictions.
            diet=None,
            allergens=None,

            min_price=min_price,
            max_price=max_price,
            max_spice_level=max_spice_level,
            jain_friendly=jain_friendly,
            search=search,
            page=page,
            page_size=page_size,

            credentials=credentials,
            db=db,
        )

        return result.model_dump(mode="json")

    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc

    finally:
        db.close()


def get_authenticated_user_for_cart(ctx: Context):
    """
    Validate the MCP bearer token and return the authenticated user ID.
    """
    credentials = get_bearer_credentials(ctx, required=True)

    db = SessionLocal()
    try:
        profile = get_optional_profile(credentials, db)

        if profile is None:
            raise ValueError("User profile not found")

        return profile.user_id

    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()


@mcp.tool()
def add_to_cart(
    dish_id: str,
    ctx: Context,
    quantity: int = 1,
) -> dict:
    """
    Add a dish to the authenticated user's cart.

    Enforces saved dietary and allergen restrictions.
    Quantity must be between 1 and 99.
    """
    if quantity < 1 or quantity > 99:
        raise ValueError("Quantity must be between 1 and 99")

    credentials = get_bearer_credentials(ctx, required=True)

    db = SessionLocal()
    try:
        profile = get_optional_profile(credentials, db)

        if profile is None:
            raise ValueError("User profile not found")

        current_user = SimpleNamespace(id=profile.user_id)

        result = rest_add_to_cart(
            request=AddCartItemRequest(
                dish_id=dish_id,
                quantity=quantity,
            ),
            current_user=current_user,
            db=db,
        )

        return result.model_dump(mode="json")

    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()


@mcp.tool()
def view_cart(ctx: Context) -> dict:
    """
    View the authenticated user's shopping cart.
    """
    credentials = get_bearer_credentials(ctx, required=True)

    db = SessionLocal()
    try:
        profile = get_optional_profile(credentials, db)

        if profile is None:
            raise ValueError("User profile not found")

        current_user = SimpleNamespace(id=profile.user_id)

        result = rest_view_cart(
            current_user=current_user,
            db=db,
        )

        return result.model_dump(mode="json")

    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()


@mcp.tool()
def update_cart_item(
    item_id: str,
    quantity: int,
    ctx: Context,
) -> dict:
    """
    Update the quantity of an item in the authenticated user's cart.
    Quantity must be between 1 and 99.
    """
    if quantity < 1 or quantity > 99:
        raise ValueError("Quantity must be between 1 and 99")

    credentials = get_bearer_credentials(ctx, required=True)

    db = SessionLocal()
    try:
        profile = get_optional_profile(credentials, db)

        if profile is None:
            raise ValueError("User profile not found")

        current_user = SimpleNamespace(id=profile.user_id)

        result = rest_update_cart_item(
            item_id=item_id,
            request=UpdateCartItemRequest(quantity=quantity),
            current_user=current_user,
            db=db,
        )

        return result.model_dump(mode="json")

    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()


@mcp.tool()
def remove_from_cart(
    item_id: str,
    ctx: Context,
) -> dict:
    """
    Remove an item from the authenticated user's cart.
    """
    credentials = get_bearer_credentials(ctx, required=True)

    db = SessionLocal()
    try:
        profile = get_optional_profile(credentials, db)

        if profile is None:
            raise ValueError("User profile not found")

        current_user = SimpleNamespace(id=profile.user_id)

        result = rest_remove_cart_item(
            item_id=item_id,
            current_user=current_user,
            db=db,
        )

        return result.model_dump(mode="json")

    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()

# -------------------------
# Order management MCP tools
# -------------------------


@mcp.tool()
def preview_order(ctx: Context) -> dict:
    """Preview the authenticated user's cart and generate a confirmation ID."""

    credentials = get_bearer_credentials(ctx, required=True)
    db = SessionLocal()

    try:
        profile = get_optional_profile(credentials, db)

        if profile is None:
            raise ValueError("User profile not found")

        # Retrieve the actual user from the database.
        user = db.get(User, profile.user_id)

        if user is None:
            raise ValueError("User not found")

        current_user = SimpleNamespace(
            id=user.id,
            email=user.email,
        )

        result = rest_preview_order(
            current_user=current_user,
            db=db,
        )

        return result.model_dump(mode="json")

    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc

    finally:
        db.close()



@mcp.tool()
def place_order(
    confirmation_id: str,
    ctx: Context,
) -> dict:
    """Place an order using a valid, unexpired preview confirmation ID."""

    credentials = get_bearer_credentials(ctx, required=True)
    db = SessionLocal()

    try:
        profile = get_optional_profile(credentials, db)

        if profile is None:
            raise ValueError("User profile not found")

        # Retrieve the actual user from the database.
        user = db.get(User, profile.user_id)

        if user is None:
            raise ValueError("User not found")

        current_user = SimpleNamespace(
            id=user.id,
            email=user.email,
        )

        result = rest_place_order(
            request=PlaceOrderRequest(
                confirmation_id=confirmation_id
            ),
            current_user=current_user,
            db=db,
        )

        return result.model_dump(mode="json")

    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc

    finally:
        db.close()



@mcp.tool()
def track_order(
    order_id: str,
    ctx: Context,
) -> dict:
    """Get order details and current delivery status."""

    credentials = get_bearer_credentials(ctx, required=True)
    db = SessionLocal()

    try:
        profile = get_optional_profile(credentials, db)

        if profile is None:
            raise ValueError("User profile not found")

        current_user = SimpleNamespace(id=profile.user_id)

        result = rest_track_order(
            order_id=order_id,
            current_user=current_user,
            db=db,
        )

        return result.model_dump(mode="json")

    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc

    finally:
        db.close()


@mcp.tool()
def cancel_order(
    order_id: str,
    ctx: Context,
) -> dict:
    """Cancel an order if its current status permits cancellation."""

    credentials = get_bearer_credentials(ctx, required=True)
    db = SessionLocal()

    try:
        profile = get_optional_profile(credentials, db)

        if profile is None:
            raise ValueError("User profile not found")

        current_user = SimpleNamespace(id=profile.user_id)

        result = rest_cancel_order(
            order_id=order_id,
            current_user=current_user,
            db=db,
        )

        return result.model_dump(mode="json")

    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc

    finally:
        db.close()