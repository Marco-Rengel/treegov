"""Thin local launcher for the TreeGov GUI (delegates to ``treegov.gui.app:main``).

Normal launch:
    python treegov_gui.py

Headless smoke run (CI): set QT_QPA_PLATFORM=offscreen and
TREEGOV_GUI_AUTOQUIT_MS=<milliseconds> so the event loop quits cleanly.
"""

from __future__ import annotations

# CRITICAL ORDER: install the import guard BEFORE importing treegov.gui/PySide6.
from treegov.core.import_guard import install_import_guard, is_installed

install_import_guard()

import sys  # noqa: E402


def main() -> int:
    """Install the white-box import guard and launch the TreeGov GUI."""
    install_import_guard()
    from treegov.gui.app import main as gui_main

    return gui_main()


if __name__ == "__main__":
    sys.exit(main())
