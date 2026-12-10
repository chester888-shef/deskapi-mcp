import asyncio
from types import MappingProxyType

import httpx
import pytest
from mcp import MCPError
from mcp.client import Client

from deskapi_mcp import access
from deskapi_mcp.client import DeskApiClient
from deskapi_mcp.server import create_server

READ = access.READ_TOOLS


def names_for(fake, role=None, response=None):
    fake.responses["/me"] = response or httpx.Response(
        200, json={"id": 1, "email": "x@example.test", "role": role}
    )
    transport = httpx.MockTransport(fake.handler)
    server = create_server(lambda: DeskApiClient("http://deskapi.test", "tok", transport=transport))

    async def run():
        async with Client(server) as client:
            try:
                return {t.name for t in (await client.list_tools()).tools}
            except MCPError as error:  # catch inside: leaving the client with an error re-wraps it
                return error

    outcome = asyncio.run(run())
    if isinstance(outcome, MCPError):
        raise outcome
    return outcome


def test_analyst_sees_five_read_tools(fake):
    assert names_for(fake, "analyst") == READ and len(READ) == 5


def test_support_sees_seven(fake):
    assert names_for(fake, "support") == READ | {"resend_receipt", "refund_order"}


def test_manager_sees_all_eight(fake):
    assert len(names_for(fake, "manager")) == 8


def test_unknown_role_gets_the_least_rights(fake):
    assert names_for(fake, "intern") == READ


def test_bad_token_makes_listing_fail_with_a_clear_message(fake):
    response = httpx.Response(401, json={"detail": "Missing or invalid bearer token"})
    with pytest.raises(MCPError, match="rejected the token"):
        names_for(fake, response=response)


def test_hiding_is_not_the_boundary_deskapi_still_decides(fake):
    # An analyst who calls refund_order by name anyway is stopped by DeskAPI, not by the list.
    fake.responses["/me"] = httpx.Response(200, json={"role": "analyst"})
    fake.responses["POST /orders/7/refunds"] = httpx.Response(
        403, json={"detail": "Role 'analyst'"}
    )
    transport = httpx.MockTransport(fake.handler)
    server = create_server(lambda: DeskApiClient("http://deskapi.test", "tok", transport=transport))

    async def run():
        async with Client(server) as client:
            return await client.call_tool(
                "refund_order", {"order_id": 7, "reason": "Trying without permission"}
            )

    result = asyncio.run(run())
    assert result.is_error and "refused" in result.content[0].text


def test_stdio_uses_the_environment_token():
    assert access.token_for_request(lambda: "env-token") == "env-token"


def test_http_uses_only_the_header_and_never_the_server_token():
    reset = access.current_headers.set(MappingProxyType({"authorization": "Bearer user-token"}))
    try:
        assert access.token_for_request(lambda: "env-token") == "user-token"
    finally:
        access.current_headers.reset(reset)
    for headers in ({}, {"authorization": "Basic abc"}, {"authorization": "Bearer "}):
        reset = access.current_headers.set(headers)
        try:
            assert access.token_for_request(lambda: "env-token") is None
        finally:
            access.current_headers.reset(reset)
