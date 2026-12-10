# deskapi-mcp

MCP-сервер, через який support-команда або агент працює з DeskAPI **через його REST API**
(не напряму з БД). Права ролей перевіряє DeskAPI, сервер їх не обходить.

## Статус
Усі 8 tools готові (stdio): `search_orders`, `get_order`, `get_sales_report`, `explain_price`,
`list_reservations`, `resend_receipt`, `create_promo_code`, `refund_order`.
Далі: resources, prompts, видимість tools за роллю, маркування недовірених даних,
Streamable HTTP, Dockerfile, Inspector, `.mcp.json`.

## Запобіжники для `refund_order`
1. Без `confirm` повернення **не виконується**: лише точна сума від DeskAPI (`dry_run`).
2. `confirm=true` потребує `expected_amount_cents` із прев'ю. Якщо сума змінилась, відмова.
3. Ліміт на користувача: 5 повернень і 500 EUR за годину (`DESKAPI_MCP_MAX_REFUNDS`,
   `DESKAPI_MCP_MAX_REFUND_EUR`). Лічильник у пам'яті процесу й скидається при перезапуску.
4. Права й ліміт support 200 EUR на замовлення перевіряє DeskAPI, не цей сервер.
5. Кожен запит має заголовок `X-Client-Channel: mcp`, тож в audit log дія позначена «mcp».

## Запуск (stdio)
```sh
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
DESKAPI_URL=http://localhost:8010 DESKAPI_TOKEN=<токен користувача> .venv/bin/python -m deskapi_mcp
```
Токен у кожного користувача свій. Сервер не зберігає його між запитами.

## Тести
```sh
.venv/bin/pytest
```
Unit-тести працюють із підміненим DeskAPI (`httpx.MockTransport`), модель не потрібна.
