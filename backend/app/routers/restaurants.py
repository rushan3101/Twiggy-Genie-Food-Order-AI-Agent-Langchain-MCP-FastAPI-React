from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_optional_profile
from app.models.user import UserProfile
from app.schemas.auth import DietType
from app.schemas.restaurant import MenuOut, RestaurantListOut, RestaurantOut
from app.services import restaurant_service

router = APIRouter(prefix="/api/restaurants", tags=["Restaurants & Menus"])


@router.get("", response_model=RestaurantListOut)
def list_restaurants(
    city: str | None = Query(default=None, description="Filter by city (case-insensitive)"),
    cuisine: str | None = Query(default=None, description="Filter by cuisine (case-insensitive)"),
    veg_only: bool | None = Query(default=None, description="Require at least one vegetarian dish"),
    diet: DietType | None = Query(default=None, description="Require compatibility with diet"),
    max_price: int | None = Query(default=None, gt=0, description="Require at least one dish at or below this price"),
    min_rating: float | None = Query(default=None, ge=0, le=5, description="Minimum restaurant rating"),
    max_eta_minutes: int | None = Query(default=None, gt=0, description="Maximum estimated delivery ETA (minutes)"),
    is_open: bool | None = Query(default=None, description="Filter by open/closed status"),
    query: str | None = Query(default=None, description="Search restaurant name or cuisine"),
    user_lat: float | None = Query(default=None, ge=-90, le=90, description="Override user latitude for ETA"),
    user_lng: float | None = Query(default=None, ge=-180, le=180, description="Override user longitude for ETA"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    profile: UserProfile | None = Depends(get_optional_profile),
):
    return restaurant_service.search_restaurants(
        db,
        city=city,
        cuisine=cuisine,
        veg_only=veg_only,
        diet=diet,
        max_price=max_price,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        is_open=is_open,
        query=query,
        user_lat=user_lat,
        user_lng=user_lng,
        user_profile=profile,
        page=page,
        page_size=page_size,
    )


@router.get("/{restaurant_id}", response_model=RestaurantOut)
def get_restaurant_detail(
    restaurant_id: str,
    db: Session = Depends(get_db),
    profile: UserProfile | None = Depends(get_optional_profile),
):
    return restaurant_service.get_restaurant(db, restaurant_id, user_profile=profile)


@router.get("/{restaurant_id}/menu", response_model=MenuOut)
def get_menu(
    restaurant_id: str,
    veg_only: bool | None = Query(default=None),
    jain_only: bool | None = Query(default=None),
    max_price: int | None = Query(default=None, gt=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    compatible_only: bool = Query(default=False, description="If authenticated, return only dishes safe for your profile"),
    db: Session = Depends(get_db),
    profile: UserProfile | None = Depends(get_optional_profile),
):
    return restaurant_service.get_restaurant_menu(
        db,
        restaurant_id,
        veg_only=veg_only,
        jain_only=jain_only,
        max_price=max_price,
        min_rating=min_rating,
        max_spice=max_spice,
        compatible_only=compatible_only,
        user_profile=profile,
    )
