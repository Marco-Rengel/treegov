"""treegov.gui — Presentation layer (TreeGov Workbench, Layers L0-L4).

Clean-room rules:
  - No analytical logic here: numpy/pandas/scipy imports are forbidden
    (enforced by tests/test_gui_smoke.py::test_frontend_clean_room and
    tests/test_packaging.py).
  - Backend communication exclusively via treegov.gui.session_coordinator
    over treegov.core.session_state.Session.
  - Log writes only via treegov.core.log_config (authorized channel).
"""

from __future__ import annotations

# Defense-in-depth: install the import guard when the GUI package is imported.
from treegov.core.import_guard import install_import_guard

install_import_guard()

from treegov import __version__  # noqa: E402

__all__ = ["__version__"]
