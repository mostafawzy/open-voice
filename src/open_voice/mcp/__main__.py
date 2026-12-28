"""CLI entrypoint for running the Open Voice MCP server over stdio or streamable-http."""

from __future__ import annotations

import argparse

from .server import create_mcp_server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Open Voice Model Context Protocol (MCP) server.")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="MCP transport protocol (default: stdio for Claude Desktop / Cursor / Windsurf).",
    )
    args = parser.parse_args()
    server, _runtime = create_mcp_server()
    server.run(transport=args.transport)


if __name__ == "__main__":
    main()
