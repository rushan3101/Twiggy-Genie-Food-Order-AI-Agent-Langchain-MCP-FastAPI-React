from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class OrderPreviewItem(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: int
    line_total: int


class OrderPreviewOut(BaseModel):
    confirmation_id: str
    restaurant_id: str
    restaurant_name: str
    total: int
    items: list[OrderPreviewItem]
    eta_minutes: int
    eta_is_estimated: bool
    eta_note: str
    expires_in_seconds: int
    requires_extra_approval: bool
    high_value_threshold: int
    approval_reason: str | None = None


class OrderPlaceIn(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=80)
    delivery_address: str | None = Field(default=None, max_length=500)
    user_confirmed_high_value: bool = False


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    dish_id: str
    dish_name_snapshot: str
    quantity: int
    unit_price: int


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    restaurant_id: str
    restaurant_name: str | None = None
    status: str
    total_amount: int
    delivery_address: str
    estimated_delivery_minutes: int
    confirmation_id: str
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemOut]


class OrderTrackOut(BaseModel):
    order_id: str
    restaurant_id: str
    restaurant_name: str
    status: str
    timeline: list[str]
    current_step_index: int
    estimated_delivery_minutes: int
    can_cancel: bool
    next_status_at: datetime | None = None
    updated_at: datetime


class OrderCancelOut(BaseModel):
    order_id: str
    status: str
    message: str
