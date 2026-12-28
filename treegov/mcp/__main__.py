"""Module entry point for ``python -m treegov.mcp``."""

from __future__ import annotations

from treegov.core.import_guard import install_import_guard

install_import_guard()

from treegov.mcp.entrypoint import main  # noqa: E402

if __name__ == "__main__":
    main()
