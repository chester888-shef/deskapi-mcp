"""Who is calling, and which tools they are shown.

Hiding tools is for convenience: the agent does not waste tokens on tools it cannot use and does
not try them. It is NOT the security boundary. Every call still goes to DeskAPI with the user's
own token, and DeskAPI refuses what the role may not do.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextvars import ContextVar
from typing import Any

from mcp import MCPError

from deskapi_mcp.client import DeskApiError

READ_TOOLS = frozenset(
    {"search_orders", "get_order", "get_sales_report", "explain_price", "list_reservations"}
)
TOOLS_BY_ROLE: dict[str, frozenset[str]] = {
    "analyst": READ_TOOLS,
    "support": READ_TOOLS | {"resend_receipt", "refund_order"},
    "manager": READ_TOOLS | {"resend_receipt", "refund_order", "create_promo_code"},
}

# Headers of the request being handled. None on stdio, where the token comes from the environment.
current_headers: ContextVar[Mapping[str, str] | None] = ContextVar("current_headers", default=None)


def token_for_request(env_token: Callable[[], str | None]) -> str | None:
    headers = current_headers.get()
    if headers is None:  # stdio: one user, the one who started this process
        return env_token()
    # HTTP: only the header counts. Never fall back to a token of the server itself, or an
    # anonymous caller would act with somebody's rights.
    scheme, _, value = headers.get("authorization", "").partition(" ")
    return value.strip() or None if scheme.lower() == "bearer" else None


def allowed_tools(role: str | None) -> frozenset[str]:
    return TOOLS_BY_ROLE.get(role or "", READ_TOOLS)  # unknown role: least rights


def make_middleware(client_factory: Callable[[], Any]):
    async def scope_and_filter(ctx, call_next):
        reset = current_headers.set(getattr(getattr(ctx, "request", None), "headers", None))
        try:
            result = await call_next(ctx)
            if ctx.method == "tools/list":
                result = await _only_allowed(result, client_factory)
            return result
        finally:
            current_headers.reset(reset)

    return scope_and_filter


async def _only_allowed(result, client_factory):
    try:
        async with client_factory() as api:
            role = (await api.get("/me")).get("role")
    except DeskApiError as exc:
        raise MCPError(code=-32001, message=str(exc)) from None
    keep = allowed_tools(role)
    if isinstance(result, dict):  # the SDK hands middleware the already serialized result
        return {**result, "tools": [t for t in result["tools"] if t["name"] in keep]}
    return result.model_copy(update={"tools": [t for t in result.tools if t.name in keep]})
