
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Order, Restaurant
from dotenv import load_dotenv

router = APIRouter()

STATUS_DURATIONS = {
    "PLACED": timedelta(seconds=30),
    "ACCEPTED": timedelta(seconds=30),
    "PREPARING": timedelta(seconds=60),
    "OUT_FOR_DELIVERY": timedelta(seconds=60),
}

NEXT_STATUS = {
    "PLACED": "ACCEPTED",
    "ACCEPTED": "PREPARING",
    "PREPARING": "OUT_FOR_DELIVERY",
    "OUT_FOR_DELIVERY": "DELIVERED",
}


class SimulationResult(BaseModel):
    processed: int
    transitioned: int
    skipped: int
    transitions: list[dict]

load_dotenv()

def verify_simulator_key(
    x_simulator_key: str | None = Header(default=None, alias="X-Simulator-Key"),
):
    configured_key = os.getenv("SIMULATOR_API_KEY")

    if not configured_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Simulator authentication is not configured",
        )

    if (
        not x_simulator_key
        or not secrets.compare_digest(x_simulator_key, configured_key)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid simulator API key",
        )


@router.post(
    "/internal/simulator/orders/advance",
    response_model=SimulationResult,
    dependencies=[Depends(verify_simulator_key)],
)
def advance_order_lifecycle(
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)

    orders = db.scalars(
        select(Order)
        .where(Order.status.in_(list(NEXT_STATUS.keys())))
        .order_by(Order.created_at.asc())
        .with_for_update(skip_locked=True)
    ).all()

    transitioned = 0
    skipped = 0
    transition_results = []

    for order in orders:
        current_status = order.status
        next_status = NEXT_STATUS[current_status]

        duration = STATUS_DURATIONS[current_status]
        eligible_at = order.status_updated_at + duration

        if now < eligible_at:
            skipped += 1
            continue

        if current_status == "PLACED":
            restaurant = db.get(Restaurant, order.restaurant_id)

            if restaurant is None or not restaurant.is_open:
                skipped += 1
                continue

        order.status = next_status
        order.status_updated_at = now

        transition_results.append({
            "order_id": order.id,
            "previous_status": current_status,
            "new_status": next_status,
        })

        transitioned += 1

    db.commit()

    return SimulationResult(
        processed=len(orders),
        transitioned=transitioned,
        skipped=skipped,
        transitions=transition_results,
    )
