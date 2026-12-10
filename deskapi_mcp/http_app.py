"""Streamable HTTP transport: one server for many users, each with their own bearer token."""

from __future__ import annotations

import json

import httpx
from mcp.server.transport_security import TransportSecuritySettings

from deskapi_mcp import config
from deskapi_mcp.access import token_for_request
from deskapi_mcp.client import DeskApiClient
from deskapi_mcp.guard import RefundGuard
from deskapi_mcp.server import create_server


class RequireBearer:
    """Reject a request with no bearer token before it reaches the MCP handler.

    This only checks that a token is present. Whether it is valid, and what its owner may do,
    is decided by DeskAPI on every call. /health is open so that Docker can probe the server.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if scope["path"] == "/health":
            return await self._reply(send, 200, {"status": "ok"})
        headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
        scheme, _, value = headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not value.strip():
            return await self._reply(
                send,
                401,
                {"error": "Send your DeskAPI token as 'Authorization: Bearer <token>'."},
                {"www-authenticate": "Bearer"},
            )
        return await self.app(scope, receive, send)

    @staticmethod
    async def _reply(send, status, body, extra=None):
        payload = json.dumps(body).encode()
        headers = [(b"content-type", b"application/json")]
        headers += [(k.encode(), v.encode()) for k, v in (extra or {}).items()]
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": payload})


def create_app(
    deskapi_url: str | None = None,
    *,
    allowed_hosts: list[str] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    guard: RefundGuard | None = None,
):
    url = deskapi_url or config.base_url()
    server = create_server(
        # No fallback to a token of the server itself: only what the caller sent counts.
        lambda: DeskApiClient(url, token_for_request(lambda: None), transport=transport),
        guard=guard or RefundGuard(**config.refund_guard_settings()),
    )
    hosts = allowed_hosts or config.allowed_hosts()
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts,
        allowed_origins=[f"http://{h}" for h in hosts],
    )
    # Stateless: no session is kept on the server, so any replica can answer any request.
    app = server.streamable_http_app(stateless_http=True, transport_security=security)
    return RequireBearer(app)
