import argparse

from deskapi_mcp import config
from deskapi_mcp.access import token_for_request
from deskapi_mcp.client import DeskApiClient
from deskapi_mcp.guard import RefundGuard
from deskapi_mcp.server import create_server


def main() -> None:
    parser = argparse.ArgumentParser(prog="deskapi-mcp")
    parser.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    if args.transport == "http":
        import uvicorn

        from deskapi_mcp.http_app import create_app

        uvicorn.run(create_app(), host=args.host, port=args.port)
        return
    url = config.base_url()
    server = create_server(
        lambda: DeskApiClient(url, token_for_request(config.token_from_env)),
        guard=RefundGuard(**config.refund_guard_settings()),
    )
    server.run("stdio")


if __name__ == "__main__":
    main()
