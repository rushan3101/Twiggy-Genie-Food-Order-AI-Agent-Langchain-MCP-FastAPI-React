"""Restaurant search and menu retrieval services."""

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import UserProfile
from app.schemas.restaurant import DishOut, MenuOut, RestaurantListOut, RestaurantOut
from app.services.eta_service import calculate_eta
from app.services.validation_service import is_diet_compatible, validate_dish_for_profile


def _restaurant_to_out(
    restaurant: Restaurant,
    prep_minutes: int,
    user_lat: float | None,
    user_lng: float | None,
    user_city: str | None,
) -> RestaurantOut:
    eta = calculate_eta(
        restaurant_lat=restaurant.lat,
        restaurant_lng=restaurant.lng,
        prep_minutes=prep_minutes,
        user_lat=user_lat,
        user_lng=user_lng,
        user_city=user_city,
        restaurant_city=restaurant.city,
    )
    return RestaurantOut(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        description=restaurant.description,
        lat=restaurant.lat,
        lng=restaurant.lng,
        rating=restaurant.rating,
        open_hours=restaurant.open_hours,
        is_open=restaurant.is_open,
        price_band=restaurant.price_band,
        estimated_eta_minutes=eta.eta_minutes,
        distance_km=eta.distance_km,
        eta_is_estimated=eta.is_estimated,
        eta_note=eta.note,
    )


def search_restaurants(
    db: Session,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    veg_only: bool | None = None,
    diet: str | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    is_open: bool | None = None,
    query: str | None = None,
    user_lat: float | None = None,
    user_lng: float | None = None,
    user_profile: UserProfile | None = None,
    page: int = 1,
    page_size: int = 20,
) -> RestaurantListOut:
    stmt = select(Restaurant)

    if city:
        stmt = stmt.where(func.lower(Restaurant.city) == city.strip().lower())
    if cuisine:
        stmt = stmt.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if is_open is not None:
        stmt = stmt.where(Restaurant.is_open.is_(is_open))
    if query:
        pattern = f"%{query.strip().lower()}%"
        stmt = stmt.where(
            func.lower(Restaurant.name).like(pattern)
            | func.lower(Restaurant.cuisine).like(pattern)
        )

    restaurants = db.scalars(stmt.order_by(Restaurant.rating.desc(), Restaurant.id.asc())).all()

    # Load dish statistics per restaurant (avg/min prep_minutes + filtering support)
    if restaurants:
        r_ids = [r.id for r in restaurants]
        all_dishes = db.scalars(select(Dish).where(Dish.restaurant_id.in_(r_ids))).all()
        dishes_by_rest: dict[str, list[Dish]] = {rid: [] for rid in r_ids}
        for d in all_dishes:
            dishes_by_rest[d.restaurant_id].append(d)
    else:
        dishes_by_rest = {}

    eff_lat = user_lat if user_lat is not None else (user_profile.lat if user_profile else None)
    eff_lng = user_lng if user_lng is not None else (user_profile.lng if user_profile else None)
    eff_city = city or (user_profile.city if user_profile else None)
    eff_diet = diet or ("veg" if veg_only else None)

    results: list[RestaurantOut] = []
    for r in restaurants:
        r_dishes = dishes_by_rest.get(r.id, [])
        matching_dishes = r_dishes

        if max_price is not None:
            matching_dishes = [d for d in matching_dishes if d.price <= max_price]
        if eff_diet is not None:
            matching_dishes = [d for d in matching_dishes if is_diet_compatible(eff_diet, d)]
        if min_rating is not None and matching_dishes:
            # Restaurant rating is already filtered; keep dishes intact unless none match earlier filters
            pass

        if (max_price is not None or eff_diet is not None) and not matching_dishes:
            continue

        avg_prep = (
            min(d.prep_minutes for d in matching_dishes)
            if matching_dishes
            else 15
        )
        r_out = _restaurant_to_out(r, avg_prep, eff_lat, eff_lng, eff_city)

        if max_eta_minutes is not None and (
            r_out.estimated_eta_minutes is None or r_out.estimated_eta_minutes > max_eta_minutes
        ):
            continue

        results.append(r_out)

    total = len(results)
    start = (page - 1) * page_size
    end = start + page_size
    return RestaurantListOut(
        total=total,
        page=page,
        page_size=page_size,
        items=results[start:end],
    )


def get_restaurant(
    db: Session,
    restaurant_id: str,
    user_profile: UserProfile | None = None,
) -> RestaurantOut:
    restaurant = db.get(Restaurant, restaurant_id)
    if not restaurant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{restaurant_id}' not found.",
        )
    min_prep = db.scalar(
        select(func.min(Dish.prep_minutes)).where(Dish.restaurant_id == restaurant_id)
    ) or 15
    return _restaurant_to_out(
        restaurant,
        int(min_prep),
        user_profile.lat if user_profile else None,
        user_profile.lng if user_profile else None,
        user_profile.city if user_profile else restaurant.city,
    )


def get_restaurant_menu(
    db: Session,
    restaurant_id: str,
    *,
    veg_only: bool | None = None,
    jain_only: bool | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_spice: int | None = None,
    compatible_only: bool = False,
    user_profile: UserProfile | None = None,
) -> MenuOut:
    restaurant = db.get(Restaurant, restaurant_id)
    if not restaurant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{restaurant_id}' not found.",
        )

    stmt = select(Dish).where(Dish.restaurant_id == restaurant_id)
    if veg_only:
        stmt = stmt.where(Dish.veg_type == "veg")
    if jain_only:
        stmt = stmt.where(Dish.veg_type == "veg", Dish.jain_friendly.is_(True))
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if min_rating is not None:
        stmt = stmt.where(Dish.rating >= min_rating)
    if max_spice is not None:
        stmt = stmt.where(Dish.spice_level <= max_spice)

    dishes = db.scalars(stmt.order_by(Dish.id.asc())).all()
    dish_outs: list[DishOut] = []

    for d in dishes:
        compatible: bool | None = None
        reasons: list[str] | None = None
        if user_profile is not None:
            violations = validate_dish_for_profile(d, restaurant, user_profile)
            compatible = len(violations) == 0
            reasons = violations if violations else None
            if compatible_only and not compatible:
                continue

        dish_outs.append(
            DishOut(
                id=d.id,
                restaurant_id=d.restaurant_id,
                name=d.name,
                veg_type=d.veg_type,
                jain_friendly=d.jain_friendly,
                spice_level=d.spice_level,
                allergens=list(d.allergens or []),
                price=d.price,
                prep_minutes=d.prep_minutes,
                rating=d.rating,
                compatible=compatible,
                incompatibility_reasons=reasons,
            )
        )

    min_prep = min((d.prep_minutes for d in dishes), default=15)
    r_out = _restaurant_to_out(
        restaurant,
        min_prep,
        user_profile.lat if user_profile else None,
        user_profile.lng if user_profile else None,
        user_profile.city if user_profile else restaurant.city,
    )
    return MenuOut(restaurant=r_out, dishes=dish_outs, total_dishes=len(dish_outs))
