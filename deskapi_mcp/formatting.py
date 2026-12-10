"""Compact views of DeskAPI objects: only what an agent needs to decide the next step."""

from typing import Any

from deskapi_mcp import untrusted

HISTORY_LIMIT = 5


def money(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    euros, rest = divmod(abs(cents), 100)
    return f"{sign}{euros}.{rest:02d} EUR"


def order_summary(order: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": order["id"],
        "number": order["number"],
        "customer_email": untrusted.short(order["customer_email"]),
        "status": order["status"],
        "total": money(order["total_cents"]),
        "total_cents": order["total_cents"],
        "created_at": order["created_at"],
    }


def order_page(page: dict[str, Any]) -> dict[str, Any]:
    seen = page["page"] * page["page_size"]
    has_more = seen < page["total"]
    return {
        "total": page["total"],
        "page": page["page"],
        "page_size": page["page_size"],
        "has_more": has_more,
        "next_page": page["page"] + 1 if has_more else None,
        "orders": [order_summary(o) for o in page["items"]],
    }


def order_details(order: dict[str, Any]) -> dict[str, Any]:
    history = order.get("history", [])
    flagged = [
        field
        for field, text in {
            "customer_name": order["customer_name"],
            "customer_comment": order.get("customer_comment") or "",
            **{f"items[{n}].name": i["name"] for n, i in enumerate(order["items"])},
        }.items()
        if untrusted.suspicious_labels(text)
    ]
    return {
        **order_summary(order),
        "data_notice": untrusted.NOTICE,
        "fields_that_look_like_an_attack": flagged,
        "customer_name": untrusted.short(order["customer_name"]),
        "customer_comment": untrusted.comment(order.get("customer_comment")),
        "subtotal": money(order["subtotal_cents"]),
        "discount": money(order["discount_cents"]),
        "items": [
            {
                "id": i["id"],
                "sku": i["sku"],
                "name": untrusted.short(i["name"]),
                "quantity": i["quantity"],
                "unit_price": money(i["unit_price_cents"]),
                "discount": money(i["discount_cents"]),
                "refunded": i["refund_id"] is not None,
            }
            for i in order["items"]
        ],
        "payments": [
            {"id": p["id"], "amount": money(p["amount_cents"]), "status": p["status"]}
            for p in order["payments"]
        ],
        "refunds": [
            {
                "id": r["id"],
                "amount": money(r["amount_cents"]),
                "reason": untrusted.short(r["reason"]),
            }
            for r in order["refunds"]
        ],
        "history": [
            {"action": h["action"], "channel": h["channel"], "at": h["created_at"]}
            for h in history[-HISTORY_LIMIT:]
        ],
        "history_omitted": max(0, len(history) - HISTORY_LIMIT),
    }


def sales_report(report: dict[str, Any]) -> dict[str, Any]:
    return {
        "period": f"{report['date_from']}..{report['date_to']}",
        "orders_count": report["orders_count"],
        "gross": money(report["gross_cents"]),
        "discounts": money(report["discount_cents"]),
        "refunds": money(report["refunds_cents"]),
        "duplicate_charge_returns": money(report["duplicate_charge_returns_cents"]),
        "net": money(report["net_cents"]),
        "note": "Only orders with a captured payment are counted.",
    }


def price_breakdown(price: dict[str, Any]) -> dict[str, Any]:
    return {
        "order_id": price["order_id"],
        "lines": [
            {
                "item_id": line["item_id"],
                "name": line["name"],
                "quantity": line["quantity"],
                "unit_price": money(line["unit_price_cents"]),
                "gross": money(line["gross_cents"]),
                "discount": money(line["discount_cents"]),
                "net": money(line["net_cents"]),
            }
            for line in price["lines"]
        ],
        "subtotal": money(price["subtotal_cents"]),
        "promo_code": price["promo_code"],
        "discount": money(price["discount_cents"]),
        "total": money(price["total_cents"]),
        "vat_included": money(price["vat_included_cents"]),
        "steps": [
            "line gross = quantity x unit price",
            "minus line discount (promo code share) = line net",
            "subtotal = sum of line gross; total = subtotal minus discount",
        ],
    }


def reservations(items: list[dict[str, Any]], limit: int) -> dict[str, Any]:
    return {
        "count": len(items),
        "may_have_more": len(items) == limit,
        "reservations": [
            {
                "id": r["id"],
                "order_id": r["order_id"],
                "sku": r["sku"],
                "quantity": r["quantity"],
                "status": r["status"],
                "expires_at": r["expires_at"],
            }
            for r in items
        ],
    }


def refund_preview(result: dict[str, Any], order_id: int) -> dict[str, Any]:
    return {
        "status": "preview",
        "executed": False,
        "order_id": order_id,
        "amount": money(result["amount_cents"]),
        "amount_cents": result["amount_cents"],
        "refundable_left_after": money(result["remaining_cents"]),
        "order_status_after": result["order_status"],
        "next_step": (
            "Nothing was refunded. Show this to the user and ask for approval. If they approve, "
            f"call refund_order again with the same arguments, confirm=true and "
            f"expected_amount_cents={result['amount_cents']}."
        ),
    }


def refund_done(result: dict[str, Any], order_id: int) -> dict[str, Any]:
    return {
        "status": "refunded",
        "executed": True,
        "order_id": order_id,
        "refund_id": result["refund_id"],
        "amount": money(result["amount_cents"]),
        "refundable_left": money(result["remaining_cents"]),
        "order_status": result["order_status"],
    }
