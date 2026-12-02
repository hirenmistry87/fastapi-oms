"""MCP server for the Order Management API.

Any MCP client (Claude Desktop, Claude Code, Cursor, MCP Inspector, ...) can use these tools.
The server is a thin client of the REST API, so JWT auth, RBAC, validation and business rules
are enforced in exactly one place: the API.

Env vars:
    OMS_API_URL              default http://localhost:8000/api/v1
    OMS_EMAIL / OMS_PASSWORD credentials of the account the tools act as (required)
    OMS_ENABLE_ADMIN_TOOLS   "true" to also register admin tools (default off = least privilege)
    MCP_TRANSPORT            stdio (default) | streamable-http | sse
"""
import os

import httpx
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

API_URL = os.environ.get("OMS_API_URL", "http://localhost:8000/api/v1")
ENABLE_ADMIN = os.environ.get("OMS_ENABLE_ADMIN_TOOLS", "false").lower() == "true"

mcp = FastMCP(
    "order-management",
    instructions=(
        "Tools for browsing products and managing orders. Prices are integers in cents. "
        "Customers can only see their own orders."
    ),
)


class OrderLine(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=1000)


class _ApiClient:
    def __init__(self) -> None:
        self._http = httpx.AsyncClient(base_url=API_URL, timeout=15)
        self._token: str | None = None

    async def _login(self) -> None:
        email, password = os.environ.get("OMS_EMAIL"), os.environ.get("OMS_PASSWORD")
        if not email or not password:
            raise RuntimeError("OMS_EMAIL and OMS_PASSWORD must be set for the MCP server")
        r = await self._http.post("/auth/login", data={"username": email, "password": password})
        if r.is_error:
            raise RuntimeError(f"Login to Order API failed ({r.status_code})")
        self._token = r.json()["access_token"]

    async def call(self, method: str, path: str, **kwargs):
        for attempt in (1, 2):
            if self._token is None:
                await self._login()
            r = await self._http.request(
                method, path, headers={"Authorization": f"Bearer {self._token}"}, **kwargs
            )
            if r.status_code == 401 and attempt == 1:  # token expired -> log in again once
                self._token = None
                continue
            break
        if r.is_error:
            try:
                detail = r.json().get("detail", r.text)
            except ValueError:
                detail = r.text
            raise RuntimeError(f"API error {r.status_code}: {detail}")
        return r.json() if r.content else None


api = _ApiClient()


@mcp.tool()
async def list_products(search: str | None = None, limit: int = 20, offset: int = 0) -> dict:
    """Browse the active product catalogue. `search` matches name or SKU."""
    params = {"limit": limit, "offset": offset}
    if search:
        params["q"] = search
    return await api.call("GET", "/products", params=params)


@mcp.tool()
async def get_product(product_id: int) -> dict:
    """Get one product by id (price in cents, current stock)."""
    return await api.call("GET", f"/products/{product_id}")


@mcp.tool()
async def place_order(items: list[OrderLine], shipping_address: str | None = None) -> dict:
    """Place an order. Stock is reserved immediately; fails if any item is out of stock."""
    body = {"items": [i.model_dump() for i in items], "shipping_address": shipping_address}
    return await api.call("POST", "/orders", json=body)


@mcp.tool()
async def list_orders(status: str | None = None, limit: int = 20, offset: int = 0) -> dict:
    """List orders. status: pending | paid | shipped | delivered | cancelled."""
    params = {"limit": limit, "offset": offset}
    if status:
        params["status"] = status
    return await api.call("GET", "/orders", params=params)


@mcp.tool()
async def get_order(order_id: int) -> dict:
    """Get one order with its line items."""
    return await api.call("GET", f"/orders/{order_id}")


@mcp.tool()
async def cancel_order(order_id: int) -> dict:
    """Cancel a pending or paid order and return its stock to inventory."""
    return await api.call("POST", f"/orders/{order_id}/cancel")


if ENABLE_ADMIN:

    @mcp.tool()
    async def update_order_status(order_id: int, status: str) -> dict:
        """ADMIN: move an order along its lifecycle (paid, shipped, delivered, cancelled)."""
        return await api.call("PATCH", f"/orders/{order_id}/status", json={"status": status})

    @mcp.tool()
    async def create_product(
        sku: str, name: str, price_cents: int, stock: int = 0, description: str | None = None
    ) -> dict:
        """ADMIN: add a product to the catalogue."""
        body = {
            "sku": sku, "name": name, "price_cents": price_cents,
            "stock": stock, "description": description,
        }
        return await api.call("POST", "/products", json=body)


if __name__ == "__main__":
    mcp.run(transport=os.environ.get("MCP_TRANSPORT", "stdio"))
