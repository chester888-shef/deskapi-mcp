#!/usr/bin/env python3
"""Measure how big the tool answers are, and how much the compact form saves.

Needs a running DeskAPI and a token in DESKAPI_TOKEN (any staff role; only previews are made).
No model is called, so this costs no usage limit.

Tokens are ESTIMATED as characters / 4. The Claude tokenizer is not public, so treat the numbers
as +-30%: good for comparing tools and before/after, not for billing.

Usage: measure_sizes.py > docs/response-sizes.md
"""

import asyncio
import json
import os
import sys

import httpx
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters

URL = os.environ.get("DESKAPI_URL", "http://localhost:8010")
TOKEN = os.environ["DESKAPI_TOKEN"]
CHARS_PER_TOKEN = 4


def tokens(text: str) -> int:
    return round(len(text) / CHARS_PER_TOKEN)


def raw(path: str, params: dict | None = None, body: dict | None = None) -> str:
    headers = {"Authorization": f"Bearer {TOKEN}"}
    if body is not None:
        response = httpx.post(URL + path, json=body, headers=headers)
    else:
        response = httpx.get(URL + path, params=params, headers=headers)
    response.raise_for_status()
    return response.text


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "deskapi_mcp"],
        env={**os.environ, "DESKAPI_URL": URL, "DESKAPI_TOKEN": TOKEN},
    )
    paid = json.loads(raw("/orders", {"status": "paid", "page_size": 100}))["items"]
    cheap = next(o for o in paid if o["total_cents"] <= 15000)["id"]
    typical, attacked = 436, 25  # the second one has a long comment with an injection
    cases = [
        (
            "search_orders (10)",
            "search_orders",
            {"status": "paid"},
            ("/orders", {"status": "paid", "page_size": 10}, None),
        ),
        (
            "search_orders (50)",
            "search_orders",
            {"status": "paid", "page_size": 50},
            ("/orders", {"status": "paid", "page_size": 50}, None),
        ),
        ("get_order", "get_order", {"order_id": typical}, (f"/orders/{typical}", None, None)),
        (
            "get_order (long comment)",
            "get_order",
            {"order_id": attacked},
            (f"/orders/{attacked}", None, None),
        ),
        (
            "explain_price",
            "explain_price",
            {"order_id": typical},
            (f"/orders/{typical}/price", None, None),
        ),
        (
            "get_sales_report",
            "get_sales_report",
            {"date_from": "2026-01-01", "date_to": "2026-12-31"},
            ("/reports/sales", {"date_from": "2026-01-01", "date_to": "2026-12-31"}, None),
        ),
        ("list_reservations (20)", "list_reservations", {}, ("/reservations", {"limit": 20}, None)),
        (
            "refund_order (preview)",
            "refund_order",
            {"order_id": cheap, "reason": "Measuring the preview size"},
            (
                f"/orders/{cheap}/refunds",
                None,
                {"reason": "Measuring the preview size", "dry_run": True},
            ),
        ),
    ]
    rows = []
    async with Client(params) as client:
        listing = await client.list_tools()
        schema_text = json.dumps([t.model_dump(mode="json", by_alias=True) for t in listing.tools])
        for label, tool, arguments, (path, query, body) in cases:
            answer = await client.call_tool(tool, arguments)
            ours = answer.content[0].text
            rows.append((label, tokens(raw(path, query, body)), tokens(ours)))
    print("# Розмір відповідей tools\n")
    print(
        "Токени **оцінені** як символи / 4 (токенайзер Claude не публічний), похибка близько 30%."
    )
    print("Виміряно проти локального DeskAPI з синтетичними даними; модель не викликалась.\n")
    print("| Tool | Сира відповідь DeskAPI, токенів | Відповідь MCP, токенів | Зміна |")
    print("|---|---|---|---|")
    for label, before, after in rows:
        change = f"{(after - before) / before:+.0%}" if before else "-"
        print(f"| {label} | {before} | {after} | {change} |")
    count = len(listing.tools)
    print(
        f"\nОпис усіх {count} tools (їхні назви, описи й схеми аргументів) займає приблизно "
        f"**{tokens(schema_text)} токенів**. Це постійна ціна підключення сервера, яку агент "
        "платить у кожній сесії, поки tools не відкладені механізмом tool search."
    )


asyncio.run(main())
