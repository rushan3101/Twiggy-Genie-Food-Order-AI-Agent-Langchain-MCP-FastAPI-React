"""Async HTTP client for the Twiggy Genie Commerce API.

Forwards the authenticated user's Bearer token on every request and converts
HTTP/network failures into clean `CommerceAPIError` exceptions without leaking
credentials or stack traces.
"""

from typing import Any

import httpx

from app.config import get_settings


class CommerceAPIError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _extract_error_detail(response: httpx.Response) -> str:
    try:
        body = response.json()
        if isinstance(body, dict):
            if "detail" in body:
                detail = body["detail"]
                return detail if isinstance(detail, str) else str(detail)
            if "error" in body:
                return str(body["error"])
    except ValueError:
        pass
    text = response.text.strip()
    return text[:300] if text else f"Commerce API returned HTTP {response.status_code}."


class CommerceClient:
    def __init__(
        self,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.normalized_commerce_url).rstrip("/")
        self.timeout_seconds = timeout_seconds or settings.commerce_timeout_seconds
        self._transport = transport

    async def _request(
        self,
        method: str,
        path: str,
        token: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.request(
                    method,
                    path,
                    headers=headers,
                    params=params,
                    json=json_body,
                )
        except httpx.TimeoutException:
            raise CommerceAPIError(
                status_code=504,
                detail="Commerce API request timed out. Please try again.",
            )
        except httpx.ConnectError:
            raise CommerceAPIError(
                status_code=503,
                detail="Commerce API is currently unavailable. Verify it is running and reachable.",
            )
        except httpx.HTTPError:
            raise CommerceAPIError(
                status_code=502,
                detail="Failed to communicate with the Commerce API.",
            )

        if response.status_code >= 400:
            raise CommerceAPIError(
                status_code=response.status_code,
                detail=_extract_error_detail(response),
            )

        try:
            return response.json()
        except ValueError:
            raise CommerceAPIError(
                status_code=502,
                detail="Commerce API returned an invalid JSON response.",
            )

    async def get_profile(self, token: str) -> dict[str, Any]:
        return await self._request("GET", "/api/profile", token)

    async def search_restaurants(
        self,
        token: str,
        *,
        city: str | None = None,
        cuisine: str | None = None,
        diet: str | None = None,
        max_price: int | None = None,
        min_rating: float | None = None,
        max_eta_minutes: int | None = None,
        query: str | None = None,
        is_open: bool = True,
        limit: int = 10,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "is_open": is_open,
            "page": 1,
            "page_size": max(1, min(int(limit), 100)),
        }
        if city:
            params["city"] = city
        if cuisine:
            params["cuisine"] = cuisine
        if diet:
            params["diet"] = diet
        if max_price is not None:
            params["max_price"] = int(max_price)
        if min_rating is not None:
            params["min_rating"] = min_rating
        if max_eta_minutes is not None:
            params["max_eta_minutes"] = int(max_eta_minutes)
        if query:
            params["query"] = query
        return await self._request("GET", "/api/restaurants", token, params=params)

    async def get_menu(
        self,
        token: str,
        restaurant_id: str,
    ) -> dict[str, Any]:
        return await self._request("GET", f"/api/restaurants/{restaurant_id}/menu", token)

    async def add_to_cart(
        self,
        token: str,
        dish_id: str,
        quantity: int = 1,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/cart/items",
            token,
            json_body={"dish_id": dish_id, "quantity": quantity},
        )

    async def view_cart(self, token: str) -> dict[str, Any]:
        return await self._request("GET", "/api/cart", token)

    async def preview_order(self, token: str) -> dict[str, Any]:
        return await self._request("POST", "/api/orders/preview", token)

    async def place_order(
        self,
        token: str,
        confirmation_id: str,
        delivery_address: str | None = None,
        user_confirmed_high_value: bool = False,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "confirmation_id": confirmation_id,
            "user_confirmed_high_value": user_confirmed_high_value,
        }
        if delivery_address:
            body["delivery_address"] = delivery_address
        return await self._request("POST", "/api/orders/place", token, json_body=body)

    async def track_order(self, token: str, order_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/api/orders/{order_id}/track", token)

    async def get_order_history(self, token: str) -> list[dict[str, Any]]:
        return await self._request("GET", "/api/orders", token)

    async def cancel_order(self, token: str, order_id: str) -> dict[str, Any]:
        return await self._request("POST", f"/api/orders/{order_id}/cancel", token)


_default_client: CommerceClient | None = None


def get_commerce_client() -> CommerceClient:
    global _default_client
    if _default_client is None:
        _default_client = CommerceClient()
    return _default_client


def set_commerce_client(client: CommerceClient | None) -> None:
    """Override the shared client (used in unit tests with MockTransport)."""
    global _default_client
    _default_client = client
