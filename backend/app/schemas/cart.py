from datetime import datetime

from pydantic import BaseModel, Field


class CartItemAdd(BaseModel):
    dish_id: str = Field(min_length=1, max_length=16)
    quantity: int = Field(default=1, gt=0, le=50)


class CartItemUpdate(BaseModel):
    quantity: int = Field(gt=0, le=50)


class CartItemOut(BaseModel):
    id: int
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    quantity: int
    price_at_addition: int
    current_price: int
    line_total: int
    veg_type: str
    jain_friendly: bool
    allergens: list[str]


class CartOut(BaseModel):
    id: str
    user_id: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    items: list[CartItemOut]
    total_items: int
    total_amount: int
    updated_at: datetime
