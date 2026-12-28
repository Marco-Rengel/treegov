"""Module entry point for ``python -m treegov`` (delegates to ``treegov.cli:main``)."""

from __future__ import annotations

import sys

from treegov.cli import main

if __name__ == "__main__":
    sys.exit(main())
