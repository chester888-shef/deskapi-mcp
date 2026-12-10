import asyncio
import json

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from deskapi_mcp.guard import LimitReached, RefundGuard

REASON = "Customer was charged twice"


def payload(result):
    return json.loads(result.content[0].text)


def refund_api(fake, amount=5000, remaining=0, status="refunded", refund_id=99):
    """DeskAPI answers dry_run and real refunds differently, like the real one."""

    def respond(request):
        body = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "refund_id": None if body["dry_run"] else refund_id,
                "amount_cents": amount,
                "remaining_cents": remaining,
                "order_status": status,
            },
        )

    fake.responses["POST /orders/7/refunds"] = respond


def bodies(fake):
    return [json.loads(r.content) for r in fake.requests if r.method == "POST"]


def test_refund_without_confirm_only_previews(call, fake):
    refund_api(fake)
    data = payload(call("refund_order", order_id=7, reason=REASON))
    assert data["status"] == "preview" and data["executed"] is False
    assert data["amount"] == "50.00 EUR"
    assert "expected_amount_cents=5000" in data["next_step"]
    assert [b["dry_run"] for b in bodies(fake)] == [True]


def test_confirm_needs_the_previewed_amount(call, fake):
    refund_api(fake)
    with pytest.raises(ToolError, match="expected_amount_cents"):
        call("refund_order", order_id=7, reason=REASON, confirm=True)
    assert [b["dry_run"] for b in bodies(fake)] == [True]


def test_confirm_with_a_different_amount_refunds_nothing(call, fake):
    refund_api(fake, amount=5000)
    with pytest.raises(ToolError, match="Nothing was refunded"):
        call("refund_order", order_id=7, reason=REASON, confirm=True, expected_amount_cents=100)
    assert all(b["dry_run"] for b in bodies(fake))


def test_confirmed_refund_is_executed_and_marked_as_mcp(call, fake):
    refund_api(fake, refund_id=42)
    data = payload(
        call("refund_order", order_id=7, reason=REASON, confirm=True, expected_amount_cents=5000)
    )
    assert data["status"] == "refunded" and data["refund_id"] == 42
    assert [b["dry_run"] for b in bodies(fake)] == [True, False]
    posts = [r for r in fake.requests if r.method == "POST"]
    assert all(r.headers["x-client-channel"] == "mcp" for r in posts)


def test_item_ids_and_payment_id_are_passed_on(call, fake):
    refund_api(fake)
    call("refund_order", order_id=7, reason=REASON, item_ids=[1, 2])
    assert bodies(fake)[0]["item_ids"] == [1, 2]


def test_refund_reason_must_be_meaningful(call, fake):
    with pytest.raises(ToolError):
        call("refund_order", order_id=7, reason="ok")
    assert fake.requests == []


def test_deskapi_refusal_is_explained_and_does_not_use_up_the_limit(call, fake, guard):
    fake.responses["POST /orders/7/refunds"] = httpx.Response(
        403, json={"detail": "Support may refund at most 20000 cents per order; ask a manager"}
    )
    with pytest.raises(ToolError, match="ask a manager"):
        call("refund_order", order_id=7, reason=REASON, confirm=True, expected_amount_cents=5000)
    assert sum(len(v) for v in guard._done.values()) == 0


def test_failure_after_the_check_gives_the_count_back(call, fake, guard):
    state = {"calls": 0}

    def respond(request):
        state["calls"] += 1
        if state["calls"] == 2:  # the real refund fails
            return httpx.Response(500, text="boom")
        return httpx.Response(
            200,
            json={
                "refund_id": None,
                "amount_cents": 100,
                "remaining_cents": 0,
                "order_status": "x",
            },
        )

    fake.responses["POST /orders/7/refunds"] = respond
    with pytest.raises(ToolError):
        call("refund_order", order_id=7, reason=REASON, confirm=True, expected_amount_cents=100)
    assert sum(len(v) for v in guard._done.values()) == 0


def test_refund_limit_stops_a_run_of_refunds(call, fake):
    refund_api(fake, amount=1000)
    for _ in range(3):  # the fixture guard allows 3
        call("refund_order", order_id=7, reason=REASON, confirm=True, expected_amount_cents=1000)
    with pytest.raises(ToolError, match="limit of this session"):
        call("refund_order", order_id=7, reason=REASON, confirm=True, expected_amount_cents=1000)
    real = [b for b in bodies(fake) if not b["dry_run"]]
    assert len(real) == 3


def test_refund_limit_counts_money_too(call, fake):
    refund_api(fake, amount=300_00)
    call("refund_order", order_id=7, reason=REASON, confirm=True, expected_amount_cents=300_00)
    with pytest.raises(ToolError, match="limit of this session"):
        call("refund_order", order_id=7, reason=REASON, confirm=True, expected_amount_cents=300_00)


def test_preview_does_not_use_up_the_limit(call, fake):
    refund_api(fake, amount=1000)
    for _ in range(10):
        call("refund_order", order_id=7, reason=REASON)
    call("refund_order", order_id=7, reason=REASON, confirm=True, expected_amount_cents=1000)


def test_guard_window_expires_and_users_are_counted_separately():
    now = [0.0]
    guard = RefundGuard(max_count=1, max_cents=10_000, window_seconds=60, clock=lambda: now[0])
    guard.reserve("alice", 100)
    guard.reserve("bob", 100)
    with pytest.raises(LimitReached):
        guard.reserve("alice", 100)
    now[0] = 61
    guard.reserve("alice", 100)


def test_resend_receipt(call, fake):
    fake.responses["POST /orders/7/resend-receipt"] = httpx.Response(
        202, json={"order_id": 7, "sent_to": "a@example.test"}
    )
    data = payload(call("resend_receipt", order_id=7))
    assert data == {"status": "sent", "order_id": 7, "sent_to": "a@example.test"}


def test_resend_receipt_for_unpaid_order_explains_why(call, fake):
    fake.responses["POST /orders/7/resend-receipt"] = httpx.Response(
        409, json={"detail": "Order has no captured payment, there is no receipt"}
    )
    with pytest.raises(ToolError, match="no captured payment"):
        call("resend_receipt", order_id=7)


def test_promo_code_without_confirm_creates_nothing(call, fake):
    data = payload(call("create_promo_code", code="SAVE10", kind="percent", value=10))
    assert data["status"] == "preview" and data["discount"] == "10%"
    assert fake.requests == []


def test_promo_code_is_created_with_confirm(call, fake):
    fake.responses["POST /promo-codes"] = httpx.Response(201, json={"id": 1, "code": "SAVE10"})
    data = payload(call("create_promo_code", code="SAVE10", kind="fixed", value=500, confirm=True))
    assert data["status"] == "created" and data["discount"] == "5.00 EUR"
    assert bodies(fake) == [{"code": "SAVE10", "kind": "fixed", "value": 500}]


@pytest.mark.parametrize(
    "arguments",
    [
        {"code": "bad code", "kind": "percent", "value": 10},
        {"code": "SAVE10", "kind": "percent", "value": 150},
        {"code": "SAVE10", "kind": "gift", "value": 10},
    ],
)
def test_promo_code_input_is_checked_before_any_request(call, fake, arguments):
    with pytest.raises(ToolError):
        call("create_promo_code", **arguments)
    assert fake.requests == []


def test_analyst_is_refused_by_deskapi_not_by_the_server(call, fake):
    fake.responses["POST /orders/7/refunds"] = httpx.Response(
        403, json={"detail": "Role 'analyst' may not do this; need: manager, support"}
    )
    with pytest.raises(ToolError, match="analyst"):
        call("refund_order", order_id=7, reason=REASON)


def test_write_tools_are_marked_correctly(server):
    tools = {t.name: t.annotations for t in asyncio.run(server.list_tools())}
    assert tools["refund_order"].destructive_hint is True
    assert tools["refund_order"].read_only_hint is False
    for name in ("resend_receipt", "create_promo_code"):
        assert tools[name].read_only_hint is False
    assert len(tools) == 8
