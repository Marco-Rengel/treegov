"""Thin local launcher for the TreeGov MCP server (delegates to ``treegov.mcp.entrypoint:main``).

Runs the server over stdio, keeping all data local.
"""

from __future__ import annotations

from treegov.core.import_guard import install_import_guard

install_import_guard()


def main() -> None:
    """Install the white-box import guard and run the FastMCP server."""
    install_import_guard()
    from treegov.mcp.entrypoint import main as mcp_main

    mcp_main()


if __name__ == "__main__":
    main()
