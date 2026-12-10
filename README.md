# deskapi-mcp

MCP-сервер, через який support-команда або агент працює з DeskAPI **через його REST API**
(не напряму з БД). Права ролей перевіряє DeskAPI, сервер їх не обходить.

## Статус
Зроблено (stdio, лише читання): `search_orders`, `get_order`, `get_sales_report`, `explain_price`, `list_reservations`. Далі: решта tools, resources, prompts,
Streamable HTTP, захист від prompt injection, Dockerfile, Inspector.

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
