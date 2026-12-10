from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from deskapi_mcp import formatting
from deskapi_mcp.client import DeskApiClient, DeskApiError

ClientFactory = Callable[[], DeskApiClient]

READ_ONLY = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)

INSTRUCTIONS = (
    "Tools for support work with DeskAPI orders. Every call runs with the permissions of the "
    "user's own token; DeskAPI decides what is allowed. Amounts are in EUR."
)


def create_server(client_factory: ClientFactory) -> MCPServer:
    server = MCPServer("deskapi", instructions=INSTRUCTIONS)

    async def fetch(path: str, params: dict | None = None):
        try:
            async with client_factory() as api:
                return await api.get(path, params)
        except DeskApiError as exc:
            raise ToolError(str(exc)) from None

    @server.tool(annotations=READ_ONLY)
    async def search_orders(
        email: Annotated[str | None, Field(description="Customer e-mail, exact match")] = None,
        order_number: Annotated[str | None, Field(description="Order number, exact match")] = None,
        status: Annotated[str | None, Field(description="Order status, for example paid")] = None,
        date_from: Annotated[str | None, Field(description="First day, YYYY-MM-DD")] = None,
        date_to: Annotated[str | None, Field(description="Last day, YYYY-MM-DD")] = None,
        page: Annotated[int, Field(ge=1, description="Page number, starting at 1")] = 1,
        page_size: Annotated[int, Field(ge=1, le=50, description="Orders per page")] = 10,
    ) -> dict:
        """Find orders by e-mail, number, status or date range, newest first.

        Returns a compact list. Use get_order for the details of one order. If has_more is true,
        call again with next_page.
        """
        params = {
            "email": email,
            "order_number": order_number,
            "status": status,
            "date_from": date_from,
            "date_to": date_to,
            "page": page,
            "page_size": page_size,
        }
        return formatting.order_page(await fetch("/orders", params))

    @server.tool(annotations=READ_ONLY)
    async def get_order(
        order_id: Annotated[int, Field(ge=1, description="Order id (not the order number)")],
    ) -> dict:
        """Details of one order: items, payments, refunds and the last 5 history entries."""
        return formatting.order_details(await fetch(f"/orders/{order_id}"))

    return server
