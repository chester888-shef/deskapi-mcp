"""Thin async client for the DeskAPI REST API.

Every client is built for one user token. The server never stores a token between requests and
never decides who may do what: DeskAPI does, and its refusal is passed on as a readable message.
"""

from __future__ import annotations

import hashlib
from typing import Any

import httpx


class DeskApiError(Exception):
    """An error with a message written for the agent: what is wrong and what to do next."""


def _detail(response: httpx.Response) -> str:
    try:
        detail = response.json().get("detail")
    except ValueError:
        return ""
    if isinstance(detail, list):  # FastAPI validation errors
        parts = []
        for problem in detail:
            where = ".".join(str(p) for p in problem.get("loc", []) if p != "query")
            parts.append(f"{where}: {problem.get('msg', 'invalid')}")
        return "; ".join(parts)
    return str(detail or "")


def error_for(response: httpx.Response) -> DeskApiError:
    status, detail = response.status_code, _detail(response)
    if status == 401:
        return DeskApiError(
            "DeskAPI rejected the token (401): it is missing, wrong or revoked. "
            "Ask the user to check their token. Do not try other tokens."
        )
    if status == 403:
        return DeskApiError(
            f"DeskAPI refused this action (403): {detail}. "
            "The user's role is not allowed to do it. Tell the user and ask someone with a "
            "higher role; do not retry."
        )
    if status == 404:
        return DeskApiError(
            f"Not found (404): {detail}. Check the id, for example with search_orders."
        )
    if status in (400, 409, 422):
        return DeskApiError(
            f"DeskAPI rejected the request ({status}): {detail}. Fix the arguments."
        )
    return DeskApiError(
        f"DeskAPI failed with status {status}. Retry once; if it fails again, tell the user."
    )


class DeskApiClient:
    def __init__(
        self,
        base_url: str,
        token: str | None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 10.0,
    ):
        if not token:
            raise DeskApiError(
                "No DeskAPI token. Ask the user to set DESKAPI_TOKEN (stdio) or send an "
                "Authorization: Bearer header (HTTP)."
            )
        self._base_url = base_url
        # Not the token itself: a stable label to count one user's actions without keeping secrets.
        self.user_key = hashlib.sha256(token.encode()).hexdigest()[:16]
        self._http = httpx.AsyncClient(
            base_url=base_url,
            # The mark only labels the audit log "via MCP"; DeskAPI does not trust it for rights.
            headers={"Authorization": f"Bearer {token}", "X-Client-Channel": "mcp"},
            transport=transport,
            timeout=timeout,
        )

    async def __aenter__(self) -> DeskApiClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self._http.aclose()

    async def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        params = {k: v for k, v in (params or {}).items() if v is not None}
        return await self._send("GET", path, params=params)

    async def post(self, path: str, body: dict[str, Any] | None = None) -> Any:
        return await self._send("POST", path, json=body or {})

    async def _send(self, method: str, path: str, **options: Any) -> Any:
        try:
            response = await self._http.request(method, path, **options)
        except httpx.HTTPError as exc:
            raise DeskApiError(
                f"DeskAPI is not reachable at {self._base_url} ({type(exc).__name__}). "
                "Tell the user; retry at most once."
            ) from None
        if response.is_success:
            return response.json()
        raise error_for(response)
