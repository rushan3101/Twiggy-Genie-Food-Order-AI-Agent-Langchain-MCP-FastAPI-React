"""Order preview, placement, tracking, and cancellation MCP tools."""

from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from app.auth import get_current_token
from app.services.commerce_client import CommerceAPIError, get_commerce_client


def _error_payload(exc: CommerceAPIError, hint: str | None = None) -> dict[str, Any]:
    return {
        "ok": False,
        "status_code": exc.status_code,
        "error": exc.detail,
        **({"hint": hint} if hint else {}),
    }


def register_order_tools(mcp: FastMCP) -> None:
    @mcp.tool(
        name="preview_order",
        description=(
            "Call this tool after the user has finished making cart changes and before attempting to place an order. "
            "It revalidates every cart item against the user's diet, allergens, and restaurant availability, "
            "recalculates prices and delivery ETA, and generates a short-lived, single-use confirmation_id (5-minute expiry). "
            "It does NOT place the order. "
            "Present the returned items, total, ETA, and any high-value approval notice (`requires_extra_approval` for totals above ₹2,000) "
            "to the user and wait for explicit approval before calling place_order."
        ),
    )
    async def preview_order() -> dict[str, Any]:
        try:
            token = get_current_token()
            data = await get_commerce_client().preview_order(token)
            return {"ok": True, **data}
        except CommerceAPIError as exc:
            return _error_payload(
                exc,
                hint="Ensure your cart is non-empty and all items are valid before previewing.",
            )

    @mcp.tool(
        name="place_order",
        description=(
            "IRREVERSIBLE ACTION: Only call this tool after the user has explicitly approved the preview returned by preview_order. "
            "A valid, unexpired, single-use confirmation_id from preview_order is MANDATORY — never attempt to place an order without one. "
            "The Commerce API verifies ownership, expiry, single-use status, and that the cart has not changed since preview. "
            "If preview_order returned requires_extra_approval=true (order total above ₹2,000), obtain explicit user approval for the high-value amount "
            "and pass user_confirmed_high_value=true. "
            "Returns the placed order ID (e.g. ORD_...) and initial status 'PLACED'. "
            "Next step: use track_order with the returned order_id to check delivery progress."
        ),
    )
    async def place_order(
        confirmation_id: Annotated[
            str,
            Field(min_length=1, description="Mandatory confirmation ID returned by preview_order (e.g. 'CONF_...')."),
        ],
        user_confirmed_high_value: Annotated[
            bool,
            Field(description="Set to true ONLY if the user explicitly approved an order total above ₹2,000."),
        ] = False,
        delivery_address: Annotated[
            str | None,
            Field(description="Optional delivery address override for this order."),
        ] = None,
    ) -> dict[str, Any]:
        cleaned_conf = confirmation_id.strip() if confirmation_id else ""
        if not cleaned_conf:
            return {
                "ok": False,
                "status_code": 400,
                "error": "confirmation_id is mandatory. Call preview_order first and get user approval.",
            }
        try:
            token = get_current_token()
            data = await get_commerce_client().place_order(
                token,
                confirmation_id=cleaned_conf,
                delivery_address=delivery_address,
                user_confirmed_high_value=user_confirmed_high_value,
            )
            return {"ok": True, **data}
        except CommerceAPIError as exc:
            return _error_payload(
                exc,
                hint="If the confirmation expired, was already used, or the cart changed, call preview_order again.",
            )

    @mcp.tool(
        name="track_order",
        description=(
            "Retrieve the current delivery status and lifecycle timeline of one of the authenticated user's orders. "
            "Order lifecycle progresses through: PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED. "
            "Returns current status, step index, estimated_delivery_minutes, updated_at timestamp, and whether the order can still be cancelled (`can_cancel`). "
            "Cannot access another user's orders."
        ),
    )
    async def track_order(
        order_id: Annotated[
            str,
            Field(min_length=1, description="Order ID returned by place_order (e.g. 'ORD_...')."),
        ],
    ) -> dict[str, Any]:
        try:
            token = get_current_token()
            data = await get_commerce_client().track_order(token, order_id.strip())
            return {"ok": True, **data}
        except CommerceAPIError as exc:
            return _error_payload(exc, hint="Verify the order_id belongs to the authenticated user.")

    @mcp.tool(
        name="get_order_history",
        description=(
            "Retrieve past orders for the authenticated user to answer questions about previous orders "
            "or infer food preferences (favourite dishes, restaurants, typical spending range). "
            "Takes an optional limit (1-50, default 10). Ownership is determined strictly from the Bearer token. "
            "Returns orders with restaurant names, ordered dishes, quantities, unit prices, total_amount, status, and timestamps."
        ),
    )
    async def get_order_history(
        limit: Annotated[
            int,
            Field(ge=1, le=50, description="Maximum number of recent orders to return (default 10)."),
        ] = 10,
    ) -> dict[str, Any]:
        try:
            token = get_current_token()
            orders = await get_commerce_client().get_order_history(token)
            if not isinstance(orders, list):
                orders = []
            sliced = orders[:limit]
            return {"ok": True, "total": len(orders), "orders": sliced}
        except CommerceAPIError as exc:
            return _error_payload(exc, hint="Unable to retrieve order history right now.")

    @mcp.tool(
        name="cancel_order",
        description=(
            "Attempt to cancel an eligible order belonging to the authenticated user. "
            "The Commerce API enforces cancellation rules (allowed only while in PLACED or ACCEPTED status; "
            "rejected once PREPARING, OUT_FOR_DELIVERY, DELIVERED, or already CANCELLED). "
            "Returns the updated cancellation status or the backend's rejection reason."
        ),
    )
    async def cancel_order(
        order_id: Annotated[
            str,
            Field(min_length=1, description="Order ID to cancel (e.g. 'ORD_...')."),
        ],
    ) -> dict[str, Any]:
        try:
            token = get_current_token()
            data = await get_commerce_client().cancel_order(token, order_id.strip())
            return {"ok": True, **data}
        except CommerceAPIError as exc:
            return _error_payload(
                exc,
                hint="Orders can only be cancelled in PLACED or ACCEPTED status.",
            )
