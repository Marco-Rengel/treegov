"""Console entry point for the TreeGov MCP server (``treegov-mcp``).

Runs the FastMCP server over stdio, keeping all data local.
"""

from __future__ import annotations

import sys

from treegov.core.import_guard import install_import_guard

install_import_guard()


def main() -> None:
    """Install the white-box import guard and run the FastMCP server."""
    install_import_guard()
    try:
        from treegov.mcp.server import app
    except ImportError:
        print(
            "Error: The MCP SDK is not installed. "
            "Install it with: pip install treegov[mcp]",
            file=sys.stderr,
        )
        sys.exit(1)
    app.run()


if __name__ == "__main__":
    main()
