"""Module entry point for ``python -m treegov.gui``."""

from __future__ import annotations

import sys

from treegov.core.import_guard import install_import_guard

install_import_guard()

from treegov.gui.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
