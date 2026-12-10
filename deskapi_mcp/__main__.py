from deskapi_mcp import config
from deskapi_mcp.client import DeskApiClient
from deskapi_mcp.guard import RefundGuard
from deskapi_mcp.server import create_server


def main() -> None:
    url = config.base_url()
    server = create_server(
        lambda: DeskApiClient(url, config.token_from_env()),
        guard=RefundGuard(**config.refund_guard_settings()),
    )
    server.run("stdio")


if __name__ == "__main__":
    main()
