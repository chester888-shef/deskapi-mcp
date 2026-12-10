import asyncio

import httpx
import pytest

from deskapi_mcp.client import DeskApiClient
from deskapi_mcp.guard import RefundGuard
from deskapi_mcp.server import create_server

BASE = "http://deskapi.test"


class FakeDeskApi:
    """Stands in for DeskAPI: records requests and answers from a routing function."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.responses: dict = {}

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        outcome = self.responses.get(f"{request.method} {request.url.path}")
        outcome = outcome or self.responses.get(request.url.path)
        if callable(outcome):
            outcome = outcome(request)
        if outcome is None:
            return httpx.Response(404, json={"detail": "Not found"})
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def fake():
    return FakeDeskApi()


@pytest.fixture
def guard():
    return RefundGuard(max_count=3, max_cents=500_00)


@pytest.fixture
def server(fake, guard):
    transport = httpx.MockTransport(fake.handler)
    return create_server(
        lambda: DeskApiClient(BASE, "test-token-value", transport=transport), guard=guard
    )


@pytest.fixture
def call(server):
    def run(name, **arguments):
        return asyncio.run(server.call_tool(name, arguments))

    return run
