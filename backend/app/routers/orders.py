from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.order import (
    OrderCancelOut,
    OrderOut,
    OrderPlaceIn,
    OrderPreviewOut,
    OrderTrackOut,
)
from app.services import order_service

router = APIRouter(prefix="/api/orders", tags=["Orders"])


@router.post("/preview", response_model=OrderPreviewOut)
def preview_order(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return order_service.preview_order(db, current_user.id)


@router.post("/place", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: OrderPlaceIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return order_service.place_order(db, current_user.id, payload)


@router.get("", response_model=list[OrderOut])
def list_my_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return order_service.list_orders(db, current_user.id)


@router.get("/{order_id}", response_model=OrderOut)
def get_order_details(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return order_service.get_order(db, current_user.id, order_id)


@router.get("/{order_id}/track", response_model=OrderTrackOut)
def track_order_status(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return order_service.track_order(db, current_user.id, order_id)


@router.post("/{order_id}/cancel", response_model=OrderCancelOut)
def cancel_my_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return order_service.cancel_order(db, current_user.id, order_id)
