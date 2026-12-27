"""Two-step order confirmation, placement, tracking, and cancellation."""

import hashlib
import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models.cart import Cart, CartItem
from app.models.confirmation import OrderConfirmation
from app.models.dish import Dish
from app.models.order import (
    CANCELLABLE_STATUSES,
    Order,
    OrderItem,
    OrderStatus,
)
from app.models.restaurant import Restaurant
from app.models.user import UserProfile
from app.schemas.order import (
    OrderCancelOut,
    OrderItemOut,
    OrderOut,
    OrderPlaceIn,
    OrderPreviewItem,
    OrderPreviewOut,
    OrderTrackOut,
)
from app.services.eta_service import calculate_eta
from app.services.validation_service import validate_dish_for_profile

ORDER_TIMELINE: list[str] = [
    OrderStatus.PLACED.value,
    OrderStatus.ACCEPTED.value,
    OrderStatus.PREPARING.value,
    OrderStatus.OUT_FOR_DELIVERY.value,
    OrderStatus.DELIVERED.value,
]


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_cart_hash(items: list[dict]) -> str:
    canonical = sorted(
        (
            {
                "dish_id": i["dish_id"],
                "quantity": int(i["quantity"]),
                "unit_price": int(i["unit_price"]),
            }
            for i in items
        ),
        key=lambda x: x["dish_id"],
    )
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _load_and_validate_cart(
    db: Session,
    user_id: str,
) -> tuple[Cart, Restaurant, list[dict], int, UserProfile]:
    profile = db.get(UserProfile, user_id)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found.",
        )

    cart = db.scalar(
        select(Cart)
        .options(joinedload(Cart.items).joinedload(CartItem.dish).joinedload(Dish.restaurant))
        .where(Cart.user_id == user_id)
    )
    if not cart or not cart.items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your cart is empty.",
        )

    restaurant_ids = {item.dish.restaurant_id for item in cart.items}
    if len(restaurant_ids) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cart contains items from multiple restaurants. Keep items from a single restaurant.",
        )

    restaurant = cart.items[0].dish.restaurant
    if not restaurant.is_open:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed.",
        )

    snapshot: list[dict] = []
    total_amount = 0
    max_prep = 0

    for item in cart.items:
        dish = item.dish
        if item.quantity <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid quantity for dish '{dish.id}'.",
            )
        violations = validate_dish_for_profile(dish, restaurant, profile)
        if violations:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="; ".join(violations),
            )

        line_total = dish.price * item.quantity
        total_amount += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        snapshot.append(
            {
                "dish_id": dish.id,
                "dish_name": dish.name,
                "quantity": item.quantity,
                "unit_price": dish.price,
                "line_total": line_total,
            }
        )

    return cart, restaurant, snapshot, total_amount, profile


def preview_order(db: Session, user_id: str) -> OrderPreviewOut:
    settings = get_settings()
    _cart, restaurant, snapshot, total_amount, profile = _load_and_validate_cart(db, user_id)

    max_prep = max(
        (db.get(Dish, item["dish_id"]).prep_minutes for item in snapshot),
        default=15,
    )
    eta = calculate_eta(
        restaurant_lat=restaurant.lat,
        restaurant_lng=restaurant.lng,
        prep_minutes=max_prep,
        user_lat=profile.lat,
        user_lng=profile.lng,
        user_city=profile.city,
        restaurant_city=restaurant.city,
    )

    now = datetime.now(timezone.utc)
    expires_in = settings.confirmation_ttl_seconds
    requires_extra = total_amount > settings.high_value_order_threshold
    approval_reason = (
        f"Order total (₹{total_amount}) exceeds ₹{settings.high_value_order_threshold}. "
        "Explicit user approval is required before placing this order "
        "(pass user_confirmed_high_value=true)."
        if requires_extra
        else None
    )

    confirmation_id = f"CONF_{secrets.token_urlsafe(16)}"
    confirmation = OrderConfirmation(
        confirmation_id=confirmation_id,
        user_id=user_id,
        restaurant_id=restaurant.id,
        cart_hash=compute_cart_hash(snapshot),
        cart_snapshot=snapshot,
        total_amount=total_amount,
        eta_minutes=eta.eta_minutes,
        requires_extra_approval=requires_extra,
        expires_at=now + timedelta(seconds=expires_in),
        is_used=False,
    )
    db.add(confirmation)
    db.commit()

    return OrderPreviewOut(
        confirmation_id=confirmation_id,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        total=total_amount,
        items=[OrderPreviewItem(**item) for item in snapshot],
        eta_minutes=eta.eta_minutes,
        eta_is_estimated=eta.is_estimated,
        eta_note=eta.note,
        expires_in_seconds=expires_in,
        requires_extra_approval=requires_extra,
        high_value_threshold=settings.high_value_order_threshold,
        approval_reason=approval_reason,
    )


def place_order(db: Session, user_id: str, payload: OrderPlaceIn) -> OrderOut:
    settings = get_settings()
    now = datetime.now(timezone.utc)

    # Row-level lock on PostgreSQL to prevent concurrent confirmation reuse
    stmt = select(OrderConfirmation).where(
        OrderConfirmation.confirmation_id == payload.confirmation_id
    )
    if db.bind and db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update()

    confirmation = db.scalar(stmt)
    if not confirmation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid confirmation_id. Preview the order first.",
        )

    if confirmation.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This confirmation_id does not belong to the authenticated user.",
        )

    if confirmation.is_used:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This confirmation_id has already been used.",
        )

    if _ensure_utc(confirmation.expires_at) <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This confirmation_id has expired. Please preview the order again.",
        )

    # Re-validate cart, diet, allergens, restaurant status, and prices
    cart, restaurant, snapshot, total_amount, profile = _load_and_validate_cart(db, user_id)

    current_hash = compute_cart_hash(snapshot)
    if current_hash != confirmation.cart_hash or restaurant.id != confirmation.restaurant_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Your cart has changed since the preview. Please preview the order again.",
        )

    # Enforce explicit approval above ₹2,000
    if (
        confirmation.requires_extra_approval
        or total_amount > settings.high_value_order_threshold
    ) and not payload.user_confirmed_high_value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Order total (₹{total_amount}) exceeds ₹{settings.high_value_order_threshold}. "
                "Explicit user approval is required: re-submit with user_confirmed_high_value=true."
            ),
        )

    delivery_address = (
        payload.delivery_address
        or profile.address
        or f"{profile.city} (default address)"
    )

    order_id = f"ORD_{uuid.uuid4().hex[:12].upper()}"
    next_status_at = now + timedelta(seconds=settings.order_status_step_seconds)

    order = Order(
        id=order_id,
        user_id=user_id,
        restaurant_id=restaurant.id,
        status=OrderStatus.PLACED.value,
        total_amount=total_amount,
        delivery_address=delivery_address,
        estimated_delivery_minutes=confirmation.eta_minutes,
        confirmation_id=confirmation.confirmation_id,
        next_status_at=next_status_at,
        created_at=now,
        updated_at=now,
    )
    db.add(order)
    db.flush()

    for item in snapshot:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                dish_name_snapshot=item["dish_name"],
                quantity=item["quantity"],
                unit_price=item["unit_price"],
            )
        )

    confirmation.is_used = True
    confirmation.used_at = now

    for cart_item in list(cart.items):
        db.delete(cart_item)
    cart.updated_at = now

    db.commit()
    return get_order(db, user_id, order.id)


def _order_to_out(order: Order) -> OrderOut:
    return OrderOut(
        id=order.id,
        user_id=order.user_id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name if order.restaurant else None,
        status=order.status,
        total_amount=order.total_amount,
        delivery_address=order.delivery_address,
        estimated_delivery_minutes=order.estimated_delivery_minutes,
        confirmation_id=order.confirmation_id,
        created_at=order.created_at,
        updated_at=order.updated_at,
        items=[OrderItemOut.model_validate(i) for i in order.items],
    )


def list_orders(db: Session, user_id: str) -> list[OrderOut]:
    orders = db.scalars(
        select(Order)
        .options(joinedload(Order.items), joinedload(Order.restaurant))
        .where(Order.user_id == user_id)
        .order_by(Order.created_at.desc())
    ).unique().all()
    return [_order_to_out(o) for o in orders]


def _get_user_order_entity(db: Session, user_id: str, order_id: str) -> Order:
    order = db.scalar(
        select(Order)
        .options(joinedload(Order.items), joinedload(Order.restaurant))
        .where(Order.id == order_id)
    )
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order '{order_id}' not found.",
        )
    if order.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this order.",
        )
    return order


def get_order(db: Session, user_id: str, order_id: str) -> OrderOut:
    return _order_to_out(_get_user_order_entity(db, user_id, order_id))


def track_order(db: Session, user_id: str, order_id: str) -> OrderTrackOut:
    order = _get_user_order_entity(db, user_id, order_id)
    if order.status in ORDER_TIMELINE:
        idx = ORDER_TIMELINE.index(order.status)
    else:
        idx = -1

    return OrderTrackOut(
        order_id=order.id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name if order.restaurant else order.restaurant_id,
        status=order.status,
        timeline=ORDER_TIMELINE,
        current_step_index=idx,
        estimated_delivery_minutes=order.estimated_delivery_minutes,
        can_cancel=order.status in CANCELLABLE_STATUSES,
        next_status_at=order.next_status_at,
        updated_at=order.updated_at,
    )


def cancel_order(db: Session, user_id: str, order_id: str) -> OrderCancelOut:
    order = _get_user_order_entity(db, user_id, order_id)
    if order.status == OrderStatus.CANCELLED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Order is already cancelled.",
        )
    if order.status not in CANCELLABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Order cannot be cancelled once it is in status '{order.status}'.",
        )

    order.status = OrderStatus.CANCELLED.value
    order.next_status_at = None
    order.updated_at = datetime.now(timezone.utc)
    db.commit()

    return OrderCancelOut(
        order_id=order.id,
        status=order.status,
        message="Order cancelled successfully.",
    )
