"""Cart management with strict backend guardrails and per-user isolation."""

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.cart import Cart, CartItem
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import UserProfile
from app.schemas.cart import CartItemOut, CartOut
from app.services.validation_service import validate_dish_for_profile


def get_or_create_cart(db: Session, user_id: str) -> Cart:
    cart = db.scalar(
        select(Cart)
        .options(joinedload(Cart.items).joinedload(CartItem.dish).joinedload(Dish.restaurant))
        .where(Cart.user_id == user_id)
    )
    if cart is None:
        cart = Cart(id=f"CART_{uuid.uuid4().hex[:16]}", user_id=user_id)
        db.add(cart)
        db.commit()
        db.refresh(cart)
    return cart


def serialize_cart(cart: Cart) -> CartOut:
    item_outs: list[CartItemOut] = []
    total_items = 0
    total_amount = 0
    restaurant_id: str | None = None
    restaurant_name: str | None = None

    for item in cart.items:
        dish = item.dish
        rest = dish.restaurant
        line_total = dish.price * item.quantity
        total_items += item.quantity
        total_amount += line_total
        if restaurant_id is None:
            restaurant_id = rest.id
            restaurant_name = rest.name

        item_outs.append(
            CartItemOut(
                id=item.id,
                dish_id=dish.id,
                dish_name=dish.name,
                restaurant_id=rest.id,
                restaurant_name=rest.name,
                quantity=item.quantity,
                price_at_addition=item.price_at_addition,
                current_price=dish.price,
                line_total=line_total,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                allergens=list(dish.allergens or []),
            )
        )

    return CartOut(
        id=cart.id,
        user_id=cart.user_id,
        restaurant_id=restaurant_id,
        restaurant_name=restaurant_name,
        items=item_outs,
        total_items=total_items,
        total_amount=total_amount,
        updated_at=cart.updated_at,
    )


def get_cart_out(db: Session, user_id: str) -> CartOut:
    return serialize_cart(get_or_create_cart(db, user_id))


def add_cart_item(db: Session, user_id: str, dish_id: str, quantity: int) -> CartOut:
    if quantity <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Quantity must be greater than zero.",
        )

    dish = db.get(Dish, dish_id)
    if not dish:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dish '{dish_id}' not found.",
        )

    restaurant = db.get(Restaurant, dish.restaurant_id)
    if not restaurant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{dish.restaurant_id}' not found.",
        )

    profile = db.get(UserProfile, user_id)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found.",
        )

    violations = validate_dish_for_profile(dish, restaurant, profile)
    if violations:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="; ".join(violations),
        )

    cart = get_or_create_cart(db, user_id)

    # Keep a cart tied to one restaurant so orders have a single restaurant_id
    if cart.items:
        existing_rest_id = cart.items[0].dish.restaurant_id
        if existing_rest_id != restaurant.id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Your cart currently contains items from restaurant '{existing_rest_id}'. "
                    f"Clear your cart before adding items from '{restaurant.id}'."
                ),
            )

    existing_item = next((i for i in cart.items if i.dish_id == dish.id), None)
    if existing_item:
        existing_item.quantity += quantity
    else:
        new_item = CartItem(
            cart_id=cart.id,
            dish_id=dish.id,
            quantity=quantity,
            price_at_addition=dish.price,
        )
        db.add(new_item)

    cart.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.expire_all()
    return get_cart_out(db, user_id)


def update_cart_item(db: Session, user_id: str, item_id: int, quantity: int) -> CartOut:
    if quantity <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Quantity must be greater than zero.",
        )

    cart = get_or_create_cart(db, user_id)
    item = db.scalar(
        select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart.id)
    )
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Cart item {item_id} not found.",
        )

    dish = db.get(Dish, item.dish_id)
    restaurant = db.get(Restaurant, dish.restaurant_id) if dish else None
    profile = db.get(UserProfile, user_id)
    if not dish or not restaurant or not profile:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cart item references an unavailable dish or restaurant.",
        )

    violations = validate_dish_for_profile(dish, restaurant, profile)
    if violations:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="; ".join(violations),
        )

    item.quantity = quantity
    cart.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.expire_all()
    return get_cart_out(db, user_id)


def remove_cart_item(db: Session, user_id: str, item_id: int) -> CartOut:
    cart = get_or_create_cart(db, user_id)
    item = db.scalar(
        select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart.id)
    )
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Cart item {item_id} not found.",
        )
    db.delete(item)
    cart.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.expire_all()
    return get_cart_out(db, user_id)


def clear_cart(db: Session, user_id: str) -> CartOut:
    cart = get_or_create_cart(db, user_id)
    for item in list(cart.items):
        db.delete(item)
    cart.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.expire_all()
    return get_cart_out(db, user_id)
