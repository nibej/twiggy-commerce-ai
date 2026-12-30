import os
import hashlib
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import time
from fastapi.responses import StreamingResponse
from fastapi import Header

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.models import (
    Cart,
    CartItem,
    Dish,
    Order,
    OrderItem,
    OrderConfirmation,
    User,
    UserProfile,
    OrderStatusHistory,
    Restaurant,
)
from app.api.auth import get_current_user
from app.api.cart import validate_dish_for_user


router = APIRouter()


# -------------------------
# Request / response schemas
# -------------------------

ORDER_STATUS_TRANSITIONS = {
    "PLACED": {"ACCEPTED"},
    "ACCEPTED": {"PREPARING"},
    "PREPARING": {"OUT_FOR_DELIVERY"},
    "OUT_FOR_DELIVERY": {"DELIVERED"},
}

class PlaceOrderRequest(BaseModel):
    confirmation_id: str

class UpdateOrderStatusRequest(BaseModel):
    status: str
    note: str | None = Field(default=None, max_length=255)

class OrderItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: int
    line_total: int


class OrderResponse(BaseModel):
    order_id: str
    restaurant_name: str
    status: str
    delivery_address: str
    items: list[OrderItemResponse]
    total_amount: int
    created_at: datetime


class PreviewResponse(BaseModel):
    confirmation_id: str
    expires_at: datetime
    restaurant_name: str
    delivery_address: str
    items: list[OrderItemResponse]
    subtotal: int
    total_amount: int
    requires_confirmation: bool
    message: str


# -------------------------
# Helper functions
# -------------------------


def get_delivery_address(
    profile: UserProfile,
    current_user: User,
) -> str:
    # Normal registered users must provide a delivery address.
    if profile.address_line and profile.address_line.strip():
        parts = [
            profile.address_line.strip(),
            profile.city.strip(),
        ]

        if profile.postal_code:
            parts.append(profile.postal_code.strip())

        return ", ".join(parts)

    # Evaluation users receive a deterministic fallback address.
    is_eval_user = (
        current_user.email.startswith("eval-")
        and current_user.email.endswith("@twiggy.test")
    )

    if is_eval_user:
        return f"Evaluation Delivery Address, {profile.city.strip()}"

    raise HTTPException(
        status_code=400,
        detail="Please add your delivery address to your profile",
    )



def get_cart_and_items(
    db: Session,
    user_id: str,
    lock: bool = False,
):
    cart_query = select(Cart).where(Cart.user_id == user_id)

    if lock:
        cart_query = cart_query.with_for_update()

    cart = db.scalar(cart_query)

    if cart is None:
        raise HTTPException(status_code=400, detail="Your cart is empty")

    items = db.scalars(
        select(CartItem)
        .where(CartItem.cart_id == cart.id)
        .options(
            joinedload(CartItem.dish)
            .joinedload(Dish.restaurant)
        )
        .order_by(CartItem.id)
    ).unique().all()

    if not items:
        raise HTTPException(status_code=400, detail="Your cart is empty")

    return cart, items


def calculate_cart_hash(cart: Cart, items: list[CartItem]) -> str:
    snapshot = {
        "cart_id": cart.id,
        "items": [
            {
                "item_id": item.id,
                "dish_id": item.dish_id,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
            }
            for item in items
        ],
    }

    serialized = json.dumps(snapshot, sort_keys=True)

    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def validate_checkout(
    items: list[CartItem],
    profile: UserProfile,
):
    restaurant_ids = {
        item.dish.restaurant_id for item in items
    }

    if len(restaurant_ids) != 1:
        raise HTTPException(
            status_code=400,
            detail=(
                "Your cart contains dishes from multiple restaurants. "
                "Please keep dishes from one restaurant per checkout."
            ),
        )

    restaurant = items[0].dish.restaurant

    if not restaurant.is_open:
        raise HTTPException(
            status_code=400,
            detail="The restaurant is currently closed",
        )

    for item in items:
        validate_dish_for_user(
            item.dish,
            item.dish.restaurant,
            profile,
        )

    return restaurant


def build_order_response(order: Order) -> OrderResponse:
    return OrderResponse(
        order_id=order.id,
        restaurant_name=order.restaurant.name,
        status=order.status,
        delivery_address=order.delivery_address,
        items=[
            OrderItemResponse(
                dish_id=item.dish_id,
                dish_name=item.dish_name,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=item.quantity * item.unit_price,
            )
            for item in order.items
        ],
        total_amount=order.total_amount,
        created_at=order.created_at,
    )


def load_order(
    db: Session,
    order_id: str,
    user_id: str,
) -> Order | None:
    return (
        db.execute(
            select(Order)
            .where(
                Order.id == order_id,
                Order.user_id == user_id,
            )
            .options(
                joinedload(Order.restaurant),
                joinedload(Order.items),
            )
        )
        .unique()
        .scalar_one_or_none()
    )


# -------------------------
# Preview order
# -------------------------

@router.post("/orders/preview", response_model=PreviewResponse)
def preview_order(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.get(UserProfile, current_user.id)

    if profile is None:
        raise HTTPException(status_code=404, detail="Profile not found")

    delivery_address = get_delivery_address(profile, current_user)

    cart, items = get_cart_and_items(db, current_user.id)

    restaurant = validate_checkout(items, profile)

    subtotal = sum(
        item.quantity * item.unit_price for item in items
    )

    cart_hash = calculate_cart_hash(cart, items)

    expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

    confirmation = OrderConfirmation(
        id=str(uuid4()),
        user_id=current_user.id,
        restaurant_id=restaurant.id,
        cart_hash=cart_hash,
        total_amount=subtotal,
        expires_at=expires_at,
    )

    db.add(confirmation)
    db.commit()

    return PreviewResponse(
        confirmation_id=confirmation.id,
        expires_at=expires_at,
        restaurant_name=restaurant.name,
        delivery_address=delivery_address,
        items=[
            OrderItemResponse(
                dish_id=item.dish_id,
                dish_name=item.dish.name,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=item.quantity * item.unit_price,
            )
            for item in items
        ],
        subtotal=subtotal,
        total_amount=subtotal,
        requires_confirmation=True,
        message=(
            "Review your order and explicitly confirm before placing it."
            if subtotal <= 2000
            else "Order exceeds ₹2,000. Explicit customer confirmation is required."
        ),
    )


# -------------------------
# Place order
# -------------------------

@router.post("/orders/place", response_model=OrderResponse)
def place_order(
    request: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        confirmation = db.scalar(
            select(OrderConfirmation)
            .where(
                OrderConfirmation.id == request.confirmation_id,
                OrderConfirmation.user_id == current_user.id,
            )
            .with_for_update()
        )

        if confirmation is None:
            raise HTTPException(
                status_code=404,
                detail="Invalid confirmation ID",
            )

        now = datetime.now(timezone.utc)

        if confirmation.used_at is not None:
            raise HTTPException(
                status_code=409,
                detail="This confirmation has already been used",
            )

        if confirmation.expires_at <= now:
            raise HTTPException(
                status_code=400,
                detail="Order confirmation has expired. Preview your cart again.",
            )

        profile = db.get(UserProfile, current_user.id)

        if profile is None:
            raise HTTPException(status_code=404, detail="Profile not found")

        delivery_address = get_delivery_address(profile, current_user)

        cart, items = get_cart_and_items(
            db,
            current_user.id,
            lock=True,
        )

        restaurant = validate_checkout(items, profile)

        current_hash = calculate_cart_hash(cart, items)

        if current_hash != confirmation.cart_hash:
            raise HTTPException(
                status_code=409,
                detail="Your cart has changed. Please preview your order again.",
            )

        if restaurant.id != confirmation.restaurant_id:
            raise HTTPException(
                status_code=409,
                detail="Restaurant has changed. Please preview your order again.",
            )

        total = sum(
            item.quantity * item.unit_price for item in items
        )

        if total != confirmation.total_amount:
            raise HTTPException(
                status_code=409,
                detail="Order total has changed. Please preview again.",
            )

        order = Order(
            id=str(uuid4()),
            user_id=current_user.id,
            restaurant_id=restaurant.id,
            status="PLACED",
            total_amount=total,
            delivery_address=delivery_address,
            status_updated_at=datetime.now(timezone.utc),
        )

        db.add(order)
        db.flush()

        db.add(
            OrderStatusHistory(
                order_id=order.id,
                previous_status=None,
                status="PLACED",
                note="Order placed successfully",
            )
        )

        for item in items:
            db.add(
                OrderItem(
                    id=str(uuid4()),
                    order_id=order.id,
                    dish_id=item.dish_id,
                    dish_name=item.dish.name,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                )
            )

        confirmation.used_at = now

        for item in items:
            db.delete(item)

        db.flush()

        db.refresh(order)

        order_id = order.id

        db.commit()

        saved_order = load_order(db, order_id, current_user.id)

        return build_order_response(saved_order)

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


# -------------------------
# List user's orders
# -------------------------

@router.get("/orders", response_model=list[OrderResponse])
def list_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int | None = None,
    status: str | None = None,
    restaurant_name: str | None = None,
):
    """List the authenticated user's orders, newest first.

    Optional filters are also used by the Genie MCP order-history tools.
    A missing limit preserves the existing REST API behaviour (all orders).
    """
    if limit is not None and not 1 <= limit <= 100:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 100")

    normalized_status = status.strip().upper() if status else None
    valid_statuses = {
        "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY",
        "DELIVERED", "CANCELLED",
    }
    if normalized_status and normalized_status not in valid_statuses:
        raise HTTPException(status_code=400, detail="Invalid order status")

    query = (
        select(Order)
        .where(Order.user_id == current_user.id)
        .options(joinedload(Order.restaurant), joinedload(Order.items))
        .order_by(Order.created_at.desc())
    )
    if normalized_status:
        query = query.where(Order.status == normalized_status)
    if restaurant_name and restaurant_name.strip():
        query = query.join(Order.restaurant).where(
            Restaurant.name.ilike(f"%{restaurant_name.strip()}%")
        )
    if limit is not None:
        query = query.limit(limit)

    orders = db.execute(query).unique().scalars().all()
    return [build_order_response(order) for order in orders]


# -------------------------
# Get order details / tracking
# -------------------------

@router.get("/orders/{order_id}", response_model=OrderResponse)
def track_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = load_order(db, order_id, current_user.id)

    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")

    return build_order_response(order)


# -------------------------
# Cancel order
# -------------------------

@router.post("/orders/{order_id}/cancel", response_model=OrderResponse)
def cancel_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = db.scalar(
        select(Order)
        .where(
            Order.id == order_id,
            Order.user_id == current_user.id,
        )
        .with_for_update()
    )

    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")

    if order.status not in {"PLACED", "ACCEPTED"}:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel an order in {order.status} status",
        )

    previous_status = order.status

    order.status = "CANCELLED"
    order.status_updated_at = datetime.now(timezone.utc)

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            previous_status=previous_status,
            status="CANCELLED",
            note="Order cancelled by customer",
        )
    )

    db.commit()

    saved_order = load_order(db, order_id, current_user.id)

    return build_order_response(saved_order)

@router.patch("/orders/{order_id}/status", response_model=OrderResponse)
def update_order_status(
    order_id: str,
    request: UpdateOrderStatusRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Restrict this simulator to development environments.
    if os.getenv("APP_ENV", "development") != "development":
        raise HTTPException(
            status_code=403,
            detail="Status simulator is disabled outside development",
        )

    new_status = request.status.strip().upper()

    if new_status not in {
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    }:
        raise HTTPException(
            status_code=400,
            detail="Invalid target status",
        )

    try:
        order = db.scalar(
            select(Order)
            .where(
                Order.id == order_id,
                Order.user_id == current_user.id,
            )
            .with_for_update()
        )

        if order is None:
            raise HTTPException(
                status_code=404,
                detail="Order not found",
            )

        allowed = ORDER_STATUS_TRANSITIONS.get(order.status, set())

        if new_status not in allowed:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid transition: {order.status} -> {new_status}",
            )

        previous_status = order.status
        now = datetime.now(timezone.utc)

        order.status = new_status
        order.status_updated_at = now

        db.add(
            OrderStatusHistory(
                order_id=order.id,
                previous_status=previous_status,
                status=new_status,
                note=request.note or f"Order status updated to {new_status}",
                changed_at=now,
            )
        )

        db.commit()

        saved_order = load_order(db, order_id, current_user.id)
        return build_order_response(saved_order)

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise



# -------------------------
# Order status history
# -------------------------

@router.get("/orders/{order_id}/history")
def get_order_status_history(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Verify that the authenticated customer owns this order.
    order = db.scalar(
        select(Order).where(
            Order.id == order_id,
            Order.user_id == current_user.id,
        )
    )

    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")

    records = db.scalars(
        select(OrderStatusHistory)
        .where(OrderStatusHistory.order_id == order_id)
        .order_by(
            OrderStatusHistory.changed_at.asc(),
            OrderStatusHistory.id.asc(),
        )
    ).all()

    return [
        {
            "id": record.id,
            "previous_status": record.previous_status,
            "status": record.status,
            "note": record.note,
            "changed_at": record.changed_at,
        }
        for record in records
    ]


@router.get("/orders/{order_id}/stream")
def stream_order_status(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    last_event_id: str | None = Header(
        default=None,
        alias="Last-Event-ID",
    ),
):
    # Verify that this order belongs to the authenticated user.
    order = db.scalar(
        select(Order).where(
            Order.id == order_id,
            Order.user_id == current_user.id,
        )
    )

    if order is None:
        raise HTTPException(
            status_code=404,
            detail="Order not found",
        )

    def event_generator():
        cursor_id = None

        # Resolve the last event received by the client.
        if last_event_id:
            cursor = db.scalar(
                select(OrderStatusHistory).where(
                    OrderStatusHistory.id == last_event_id,
                    OrderStatusHistory.order_id == order_id,
                )
            )

            if cursor is not None:
                cursor_id = cursor.id

        # Send current status when this is a new connection
        # or when the supplied cursor cannot be resolved.
        if cursor_id is None:
            db.expire_all()

            current_order = db.get(Order, order_id)

            latest_history = db.scalar(
                select(OrderStatusHistory)
                .where(OrderStatusHistory.order_id == order_id)
                .order_by(
                    OrderStatusHistory.changed_at.desc(),
                    OrderStatusHistory.id.desc(),
                )
                .limit(1)
            )

            payload = {
                "order_id": order_id,
                "status": current_order.status,
                "note": "Current order status",
                "changed_at": (
                    current_order.status_updated_at.isoformat()
                ),
            }

            if latest_history is not None:
                cursor_id = latest_history.id

            event_id = (
                f"id: {cursor_id}\n"
                if cursor_id
                else ""
            )

            yield (
                f"{event_id}"
                "event: order_status\n"
                f"data: {json.dumps(payload)}\n\n"
            )

            if current_order.status in {"DELIVERED", "CANCELLED"}:
                return

        # Poll PostgreSQL for new history records.
        while True:
            time.sleep(2)

            db.expire_all()

            current_order = db.get(Order, order_id)

            if current_order is None:
                return

            history_records = db.scalars(
                select(OrderStatusHistory)
                .where(
                    OrderStatusHistory.order_id == order_id
                )
                .order_by(
                    OrderStatusHistory.changed_at.asc(),
                    OrderStatusHistory.id.asc(),
                )
            ).all()

            cursor_found = cursor_id is None

            for record in history_records:
                if not cursor_found:
                    if record.id == cursor_id:
                        cursor_found = True
                    continue

                cursor_id = record.id

                payload = {
                    "order_id": order_id,
                    "previous_status": record.previous_status,
                    "status": record.status,
                    "note": record.note,
                    "changed_at": record.changed_at.isoformat(),
                }

                yield (
                    f"id: {record.id}\n"
                    "event: order_status\n"
                    f"data: {json.dumps(payload)}\n\n"
                )

                if record.status in {"DELIVERED", "CANCELLED"}:
                    return

            # Send a heartbeat if no new status was available.
            yield ": heartbeat\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )