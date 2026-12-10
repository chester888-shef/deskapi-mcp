import os

DEFAULT_URL = "http://localhost:8000"


def base_url() -> str:
    return os.environ.get("DESKAPI_URL", DEFAULT_URL).rstrip("/")


def token_from_env() -> str | None:
    """Token of the one user who started this (stdio) process."""
    return os.environ.get("DESKAPI_TOKEN") or None


def refund_guard_settings() -> dict:
    return {
        "max_count": int(os.environ.get("DESKAPI_MCP_MAX_REFUNDS", "5")),
        "max_cents": int(float(os.environ.get("DESKAPI_MCP_MAX_REFUND_EUR", "500")) * 100),
    }


def allowed_hosts() -> list[str]:
    """Host header values the HTTP server accepts (protection against DNS rebinding)."""
    raw = os.environ.get("DESKAPI_MCP_ALLOWED_HOSTS", "localhost:*,127.0.0.1:*")
    return [h.strip() for h in raw.split(",") if h.strip()]
