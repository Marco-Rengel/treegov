"""TreeGov — Governed decision trees for credit risk (CHAID, C&RT, QUEST).

Canonical top-level package (DEC-84):
  - ``treegov.core``: Pure white-box analytical engine layer (0 Qt imports).
  - ``treegov.gui``:  PySide6 desktop workbench (Layers L0-L4).
  - ``treegov.mcp``:  Local stdio Model Context Protocol server (45 tools).
  - ``treegov.cli``:  Headless CLI orchestrator.
"""

from __future__ import annotations

from treegov.core.import_guard import install_import_guard

install_import_guard()

from treegov.core.session_state import FlowState, Session  # noqa: E402
from treegov.core.types import PredictorType, TargetType  # noqa: E402

__version__ = "1.0.0rc11"

__all__ = [
    "FlowState",
    "PredictorType",
    "Session",
    "TargetType",
    "__version__",
]
