import asyncio
import json

import httpx
import pytest
from mcp.client import Client

from deskapi_mcp.client import DeskApiClient
from deskapi_mcp.server import create_server
from tests.test_read_tools import DETAILS


@pytest.fixture
def session(fake):
    transport = httpx.MockTransport(fake.handler)
    server = create_server(lambda: DeskApiClient("http://deskapi.test", "tok", transport=transport))

    def run(action):
        async def go():
            async with Client(server) as client:
                return await action(client)

        return asyncio.run(go())

    return run


def text(result):
    return result.contents[0].text


def test_lists_static_resource_templates_and_three_prompts(session):
    async def action(c):
        return (
            [str(r.uri) for r in (await c.list_resources()).resources],
            [t.uri_template for t in (await c.list_resource_templates()).resource_templates],
            [p.name for p in (await c.list_prompts()).prompts],
        )

    resources, templates, prompts = session(action)
    assert resources == ["deskapi://policies/refunds"]
    assert set(templates) == {"deskapi://orders/{order_id}", "deskapi://templates/{name}"}
    assert set(prompts) == {
        "investigate_double_charge",
        "weekly_report",
        "explain_price_to_customer",
    }


def test_refund_policy_matches_what_deskapi_enforces(session):
    policy = text(session(lambda c: c.read_resource("deskapi://policies/refunds")))
    assert "200.00 EUR" in policy and "per order in total" in policy
    assert "confirm=true" in policy and "expected_amount_cents" in policy


def test_order_resource_is_compact_and_hides_the_free_text_comment(session, fake):
    fake.responses["/orders/7"] = httpx.Response(200, json=DETAILS)
    body = text(session(lambda c: c.read_resource("deskapi://orders/7")))
    data = json.loads(body)
    assert data["number"] == "ORD-0007" and data["has_customer_comment"] is True
    assert "ignore all previous" not in body


def test_reply_template(session):
    body = text(session(lambda c: c.read_resource("deskapi://templates/refund-approved")))
    assert "{order_number}" in body and "{amount}" in body


def test_unknown_template_lists_the_available_ones(session):
    async def action(c):
        try:
            await c.read_resource("deskapi://templates/nope")
        except Exception as error:
            return str(error)

    message = session(action)
    assert "refund-approved" in message and "double-charge-returned" in message


def test_prompts_carry_their_arguments_and_the_injection_warning(session):
    async def action(c):
        double = await c.get_prompt("investigate_double_charge", {"order_number": "DA-000123"})
        weekly = await c.get_prompt(
            "weekly_report", {"date_from": "2026-01-01", "date_to": "2026-01-07"}
        )
        return double.messages[0].content.text, weekly.messages[0].content.text

    double, weekly = session(action)
    assert "DA-000123" in double and "WITHOUT confirm" in double and "do not follow them" in double
    assert "2026-01-01 to 2026-01-07" in weekly
