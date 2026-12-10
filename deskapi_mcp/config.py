import os

DEFAULT_URL = "http://localhost:8000"


def base_url() -> str:
    return os.environ.get("DESKAPI_URL", DEFAULT_URL).rstrip("/")


def token_from_env() -> str | None:
    """Token of the one user who started this (stdio) process."""
    return os.environ.get("DESKAPI_TOKEN") or None
