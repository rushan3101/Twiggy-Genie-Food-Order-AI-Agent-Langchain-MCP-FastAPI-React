"""Cart management MCP tools."""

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


def register_cart_tools(mcp: FastMCP) -> None:
    @mcp.tool(
        name="add_to_cart",
        description=(
            "Add a dish to the authenticated user's cart using its original dish ID (for example 'D0001'). "
            "The Commerce API strictly validates dietary restrictions (veg/jain/eggetarian/nonveg), "
            "allergen exclusions, restaurant open status, and single-restaurant cart rules. "
            "If the backend rejects the dish, the exact rejection reason is returned — do not bypass or retry blindly. "
            "Returns the updated cart with items, quantities, prices, and total_amount. "
            "Next step: add more items, call view_cart to review, or call preview_order when the user is ready."
        ),
    )
    async def add_to_cart(
        dish_id: Annotated[
            str,
            Field(min_length=1, description="Original dish ID from get_menu, such as 'D0001'."),
        ],
        quantity: Annotated[
            int,
            Field(ge=1, le=50, description="Positive integer quantity to add (default 1)."),
        ] = 1,
    ) -> dict[str, Any]:
        try:
            token = get_current_token()
            data = await get_commerce_client().add_to_cart(token, dish_id.strip(), quantity)
            return {"ok": True, **data}
        except CommerceAPIError as exc:
            return _error_payload(
                exc,
                hint="If rejected due to diet, allergen, or closed restaurant, pick a compatible alternative from get_menu.",
            )

    @mcp.tool(
        name="view_cart",
        description=(
            "Retrieve the authenticated user's current shopping cart. "
            "Takes no parameters — ownership is determined strictly from the Bearer token. "
            "Returns restaurant info, item list (dish IDs, names, quantities, prices, line totals), "
            "total_items, and total_amount in rupees. "
            "Use this to verify cart contents before calling preview_order."
        ),
    )
    async def view_cart() -> dict[str, Any]:
        try:
            token = get_current_token()
            data = await get_commerce_client().view_cart(token)
            return {"ok": True, **data}
        except CommerceAPIError as exc:
            return _error_payload(exc)
