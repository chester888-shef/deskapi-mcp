# Перевірка в MCP Inspector

Inspector v2.13.0, транспорт Streamable HTTP, сервер у Docker (`http://127.0.0.1:8090/mcp`), DeskAPI
із синтетичними даними. Токен кожного користувача передається заголовком `Authorization`.

| Знімок | Що показує |
|---|---|
| [inspector-0-connected.png](inspector-0-connected.png) | підключення: Connected, Streamable HTTP, `INITIALIZE` OK |
| [inspector-1-tools-manager.png](inspector-1-tools-manager.png) | токен `manager`: 8 tools, `refund_order` позначений DESTRUCTIVE, опис двокрокової процедури |
| [inspector-2-search.png](inspector-2-search.png) | `search_orders`: компактна відповідь із пагінацією (`has_more`, `next_page`) |
| [inspector-3-refund-preview.png](inspector-3-refund-preview.png) | `refund_order` без `confirm`: `"executed": false`, точна сума, `next_step`; повернення не виконано |
| [inspector-4-resources.png](inspector-4-resources.png) | resources: `refund-policy` і 2 шаблони (`order`, `reply-template`) |
| [inspector-4b-prompts.png](inspector-4b-prompts.png) | 3 prompts з аргументами |
| [inspector-5-analyst-tools.png](inspector-5-analyst-tools.png) | токен `analyst`: лише 5 читальних tools |
