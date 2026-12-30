
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.models import Cart, CartItem, Dish, Restaurant, User, UserProfile
from app.api.auth import get_current_user
from app.services.location import validate_restaurant_city_for_user


router = APIRouter()


# -------------------------
# Request and response schemas
# -------------------------

class AddCartItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=99)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(ge=1, le=99)


class CartItemResponse(BaseModel):
    id: str
    dish_id: str
    dish_name: str
    restaurant_name: str
    quantity: int
    unit_price: int
    line_total: int


class CartResponse(BaseModel):
    cart_id: str
    items: list[CartItemResponse]
    item_count: int
    subtotal: int


# -------------------------
# Helper functions
# -------------------------

def get_or_create_cart(db: Session, user_id: str) -> Cart:
    cart = db.scalar(
        select(Cart)
        .where(Cart.user_id == user_id)
    )

    if cart is None:
        cart = Cart(user_id=user_id)
        db.add(cart)
        db.flush()

    return cart


def validate_dish_for_user(
    dish: Dish,
    restaurant: Restaurant,
    profile: UserProfile,
):
    # Enforce the user's saved city before allowing cart or checkout actions.
    validate_restaurant_city_for_user(restaurant, profile)

    if not restaurant.is_open:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This restaurant is currently closed",
        )

    diet = profile.diet.lower()

    if diet == "veg" and dish.veg_type != "veg":
        raise HTTPException(
            status_code=400,
            detail="Your veg profile does not allow this dish",
        )

    if diet == "eggetarian" and dish.veg_type == "nonveg":
        raise HTTPException(
            status_code=400,
            detail="Your eggetarian profile does not allow non-vegetarian dishes",
        )

    if diet == "jain":
        if dish.veg_type != "veg" or not dish.jain_friendly:
            raise HTTPException(
                status_code=400,
                detail="Your Jain profile requires a vegetarian Jain-friendly dish",
            )

    user_allergens = {
        allergen.strip().lower()
        for allergen in (profile.allergens or [])
    }

    # Unknown allergen metadata must not be treated as safe.
    # An explicit empty array is treated as no declared allergens.
    if user_allergens and dish.allergens is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Cannot verify allergen safety because "
                "this dish has missing allergen information"
            ),
        )

    dish_allergens = {
        allergen.strip().lower()
        for allergen in (dish.allergens or [])
    }

    conflicts = user_allergens.intersection(dish_allergens)

    if conflicts:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Dish contains allergens from your profile",
                "conflicting_allergens": sorted(conflicts),
            },
        )


def build_cart_response(cart: Cart) -> CartResponse:
    items = []

    for item in cart.items:
        dish = item.dish
        restaurant = dish.restaurant

        items.append(
            CartItemResponse(
                id=item.id,
                dish_id=dish.id,
                dish_name=dish.name,
                restaurant_name=restaurant.name,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=item.quantity * item.unit_price,
            )
        )

    return CartResponse(
        cart_id=cart.id,
        items=items,
        item_count=sum(item.quantity for item in cart.items),
        subtotal=sum(
            item.quantity * item.unit_price
            for item in cart.items
        ),
    )


# -------------------------
# Add item to cart
# -------------------------

@router.post(
    "/cart/items",
    response_model=CartResponse,
    status_code=status.HTTP_200_OK,
)
def add_to_cart(
    request: AddCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.get(UserProfile, current_user.id)

    if profile is None:
        raise HTTPException(status_code=404, detail="User profile not found")

    dish = db.scalar(
        select(Dish)
        .where(Dish.id == request.dish_id)
        .options(joinedload(Dish.restaurant))
    )

    if dish is None:
        raise HTTPException(status_code=404, detail="Dish not found")

    validate_dish_for_user(dish, dish.restaurant, profile)

    cart = get_or_create_cart(db, current_user.id)

    existing_item = db.scalar(
        select(CartItem).where(
            CartItem.cart_id == cart.id,
            CartItem.dish_id == dish.id,
        )
    )

    if existing_item:
        new_quantity = existing_item.quantity + request.quantity

        if new_quantity > 99:
            raise HTTPException(
                status_code=400,
                detail="Maximum quantity of 99 exceeded",
            )

        existing_item.quantity = new_quantity
        existing_item.unit_price = dish.price

    else:
        db.add(
            CartItem(
                id=str(uuid4()),
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=request.quantity,
                unit_price=dish.price,
            )
        )

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    cart = (
        db.execute(
        select(Cart)
        .where(Cart.id == cart.id)
        .options(
            joinedload(Cart.items).joinedload(CartItem.dish)
            .joinedload(Dish.restaurant)
        )
    )
    .unique()
    .scalar_one_or_none()
    )

    return build_cart_response(cart)


# -------------------------
# View cart
# -------------------------

@router.get("/cart", response_model=CartResponse)
def view_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cart = (
    db.execute(
        select(Cart)
        .where(Cart.user_id == current_user.id)
        .options(
            joinedload(Cart.items)
            .joinedload(CartItem.dish)
            .joinedload(Dish.restaurant)
        )
    )
    .unique()
    .scalar_one_or_none()
)

    if cart is None:
        return CartResponse(
            cart_id="",
            items=[],
            item_count=0,
            subtotal=0,
        )

    return build_cart_response(cart)


# -------------------------
# Update cart item quantity
# -------------------------

@router.put("/cart/items/{item_id}", response_model=CartResponse)
def update_cart_item(
    item_id: str,
    request: UpdateCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.get(UserProfile, current_user.id)

    if profile is None:
        raise HTTPException(
            status_code=404,
            detail="User profile not found",
        )

    cart_item = db.scalar(
        select(CartItem)
        .join(Cart, Cart.id == CartItem.cart_id)
        .where(
            CartItem.id == item_id,
            Cart.user_id == current_user.id,
        )
        .options(
            joinedload(CartItem.dish)
            .joinedload(Dish.restaurant)
        )
    )

    if cart_item is None:
        raise HTTPException(
            status_code=404,
            detail="Cart item not found",
        )

    validate_dish_for_user(
        cart_item.dish,
        cart_item.dish.restaurant,
        profile,
    )

    cart_item.quantity = request.quantity
    db.commit()

    cart = (
        db.execute(
            select(Cart)
            .where(Cart.user_id == current_user.id)
            .options(
                joinedload(Cart.items)
                .joinedload(CartItem.dish)
                .joinedload(Dish.restaurant)
            )
        )
        .unique()
        .scalar_one_or_none()
    )

    return build_cart_response(cart)


# -------------------------
# Remove cart item
# -------------------------

@router.delete("/cart/items/{item_id}", response_model=CartResponse)
def remove_cart_item(
    item_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cart_item = db.scalar(
        select(CartItem)
        .join(Cart, Cart.id == CartItem.cart_id)
        .where(
            CartItem.id == item_id,
            Cart.user_id == current_user.id,
        )
    )

    if cart_item is None:
        raise HTTPException(status_code=404, detail="Cart item not found")

    db.delete(cart_item)
    db.commit()

    cart = (
        db.execute(
        select(Cart)
        .where(Cart.user_id == current_user.id)
        .options(
            joinedload(Cart.items).joinedload(CartItem.dish)
            .joinedload(Dish.restaurant)
        )
    )
    .unique()
    .scalar_one_or_none()
)

    return build_cart_response(cart)
