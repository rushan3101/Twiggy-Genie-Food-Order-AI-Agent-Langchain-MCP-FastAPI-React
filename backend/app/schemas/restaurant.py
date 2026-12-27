from pydantic import BaseModel, ConfigDict


class DishOut(BaseModel):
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
    compatible: bool | None = None
    incompatibility_reasons: list[str] | None = None


class RestaurantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    estimated_eta_minutes: int | None = None
    distance_km: float | None = None
    eta_is_estimated: bool | None = None
    eta_note: str | None = None


class RestaurantListOut(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[RestaurantOut]


class MenuOut(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]
    total_dishes: int
