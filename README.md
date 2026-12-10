# deskapi-mcp

MCP-сервер, через який support-команда або агент працює з DeskAPI **через його REST API**
(не напряму з БД). Права ролей перевіряє DeskAPI, сервер їх не обходить.

## Статус
Усі 8 tools готові (stdio): `search_orders`, `get_order`, `get_sales_report`, `explain_price`,
`list_reservations`, `resend_receipt`, `create_promo_code`, `refund_order`.
Видимість за роллю: analyst бачить 5 tools, support 7, manager 8. Це зручність (економія токенів),
а не захист: кожен виклик іде з токеном користувача, і права перевіряє DeskAPI.
Resources: `deskapi://policies/refunds`, `deskapi://orders/{id}`, `deskapi://templates/{name}`.
Prompts: `investigate_double_charge`, `weekly_report`, `explain_price_to_customer`.
Далі: маркування недовірених даних, Streamable HTTP, Dockerfile, Inspector, `.mcp.json`.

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
