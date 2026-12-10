"""Integration: a real MCP client talks to the real Streamable HTTP server over a socket.

DeskAPI is replaced by an in-process fake that knows three users. Nothing here needs a model.
"""

import asyncio
import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from mcp import MCPError
from mcp.client import Client
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from deskapi_mcp.guard import RefundGuard
from deskapi_mcp.http_app import create_app

USERS = {"tok-analyst": "analyst", "tok-support": "support", "tok-manager": "manager"}


class FakeDeskApi:
    def __init__(self):
        self.seen: list[tuple[str, str, str]] = []  # method, path, authorization

    def handler(self, request: httpx.Request) -> httpx.Response:
        auth = request.headers.get("authorization", "")
        self.seen.append((request.method, request.url.path, auth))
        role = USERS.get(auth.removeprefix("Bearer "))
        if role is None:
            return httpx.Response(401, json={"detail": "Missing or invalid bearer token"})
        if request.url.path == "/me":
            return httpx.Response(200, json={"id": 1, "email": "u@example.test", "role": role})
        if request.url.path == "/orders/7/refunds":
            if role == "analyst":
                return httpx.Response(403, json={"detail": "Role 'analyst' may not do this"})
            body = json.loads(request.content)
            return httpx.Response(
                200,
                json={
                    "refund_id": None if body["dry_run"] else 5,
                    "amount_cents": 1500,
                    "remaining_cents": 0,
                    "order_status": "refunded",
                },
            )
        return httpx.Response(404, json={"detail": "Not found"})


@pytest.fixture(scope="module")
def running():
    fake = FakeDeskApi()
    app = create_app(
        "http://deskapi.test",
        allowed_hosts=["127.0.0.1:*"],
        transport=httpx.MockTransport(fake.handler),
        guard=RefundGuard(max_count=5, max_cents=500_00),
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield fake, f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


def with_client(base, token, action):
    async def go():
        http = create_mcp_http_client(headers={"Authorization": f"Bearer {token}"})
        async with Client(streamable_http_client(f"{base}/mcp", http_client=http)) as client:
            try:
                return await action(client)
            except MCPError as error:  # leave the client first, or the error is re-wrapped
                return error

    return asyncio.run(go())


async def tool_names(client):
    return {t.name for t in (await client.list_tools()).tools}


def test_request_without_a_token_is_rejected_before_mcp(running):
    _, base = running
    response = httpx.post(f"{base}/mcp", json={})
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert httpx.get(f"{base}/health").status_code == 200


def test_one_server_gives_each_user_their_own_tools(running):
    _, base = running
    assert len(with_client(base, "tok-analyst", tool_names)) == 5
    assert len(with_client(base, "tok-support", tool_names)) == 7
    assert len(with_client(base, "tok-manager", tool_names)) == 8


def test_each_deskapi_call_carries_the_callers_own_token(running, monkeypatch):
    fake, base = running
    monkeypatch.setenv("DESKAPI_TOKEN", "tok-manager")  # a server token must never be used
    fake.seen.clear()
    with_client(base, "tok-analyst", tool_names)
    assert fake.seen and {auth for _, _, auth in fake.seen} == {"Bearer tok-analyst"}


def test_unknown_token_is_told_so_and_gets_no_tools(running):
    _, base = running
    outcome = with_client(base, "tok-stolen", tool_names)
    assert isinstance(outcome, MCPError) and "rejected the token" in str(outcome)


def test_refund_over_http_needs_the_right_role_and_confirmation(running):
    _, base = running

    async def preview_then_do(client):
        args = {"order_id": 7, "reason": "Customer was charged twice"}
        first = await client.call_tool("refund_order", args)
        done = await client.call_tool(
            "refund_order", {**args, "confirm": True, "expected_amount_cents": 1500}
        )
        return json.loads(first.content[0].text), json.loads(done.content[0].text)

    preview, done = with_client(base, "tok-support", preview_then_do)
    assert preview["executed"] is False and done["executed"] is True

    async def analyst_tries(client):
        return await client.call_tool(
            "refund_order", {"order_id": 7, "reason": "Trying without permission"}
        )

    refused = with_client(base, "tok-analyst", analyst_tries)
    assert refused.is_error and "refused" in refused.content[0].text


def test_foreign_host_header_is_refused(running):
    _, base = running
    response = httpx.post(
        f"{base}/mcp", json={}, headers={"Authorization": "Bearer tok-manager", "Host": "evil.test"}
    )
    assert response.status_code in (400, 403, 421)
