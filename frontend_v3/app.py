"""Application bootstrap for the TreeGov v2 GUI (WorkbenchShell default).

run() sequence: transactional log (authorized channel) -> custom
excepthook -> QApplication (org/app names so QSettings is deterministic)
-> default palette & theme -> WorkbenchShell (v2) -> event loop.

Passing ``--v2`` or ``TREEGOV_UI_V2=1`` is accepted benignly for backward
compatibility; WorkbenchShell (v2) is always the sole GUI shell.

CI smoke: set QT_QPA_PLATFORM=offscreen and TREEGOV_GUI_AUTOQUIT_MS=<ms>
so the event loop quits by itself and the process exits cleanly.
"""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Sequence
from datetime import datetime

from PySide6.QtCore import QCoreApplication, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from backend_v3.log_config import get_logger, setup_logging
from frontend_v3.icons import load_brand_icon
from frontend_v3.theme import apply_palette, apply_theme, available_themes
from frontend_v3.workbench_shell import WorkbenchShell

APP_NAME: str = "TreeGov — Risk Segmentation Workbench"
_ORG_NAME: str = "TreeGov"
_APP_NAME: str = "TreeGovGUI"
_AUTOQUIT_ENV: str = "TREEGOV_GUI_AUTOQUIT_MS"
_DEFAULT_THEME: str = available_themes()[0]


def create_app(argv: Sequence[str] | None = None) -> QApplication:
    """Build (or reuse) the QApplication and fix org/app names for QSettings."""
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        app = existing
    else:
        raw_args = list(argv) if argv is not None else list(sys.argv)
        clean_args = [arg for arg in raw_args if arg != "--v2"]
        app = QApplication(clean_args)
    # Force Fusion so QDialog/QWizard honor the active QSS stylesheet.
    app.setStyle("Fusion")
    QCoreApplication.setOrganizationName(_ORG_NAME)
    QCoreApplication.setApplicationName(_APP_NAME)
    app.setWindowIcon(load_brand_icon(theme=_DEFAULT_THEME))
    return app


def _install_excepthook(logger: logging.Logger) -> None:
    """Route uncaught exceptions to the 'treegov.gui' audit log.

    A critical dialog is shown only on a real display: under offscreen
    (CI) a modal QMessageBox would hang the process forever.
    """
    previous = sys.excepthook

    def hook(exc_type, exc_value, exc_tb) -> None:  # type: ignore[no-untyped-def]
        logger.critical(
            "Uncaught GUI exception", exc_info=(exc_type, exc_value, exc_tb)
        )
        app = QApplication.instance()
        if app is not None and app.platformName() != "offscreen":
            QMessageBox.critical(None, APP_NAME, f"Unexpected error:\n{exc_value}")
        previous(exc_type, exc_value, exc_tb)

    sys.excepthook = hook


def run(argv: Sequence[str] | None = None) -> int:
    """Start the TreeGov v2 GUI (WorkbenchShell); return the exit code."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = os.path.join("logs", f"gui_{stamp}.log")
    setup_logging(log_path)
    logger = get_logger("gui")
    logger.info("GUI startup (pid=%d)", os.getpid())

    raw_args = list(argv) if argv is not None else list(sys.argv)
    qt_args = [arg for arg in raw_args if arg != "--v2"]

    _install_excepthook(logger)
    app = create_app(qt_args)
    apply_theme(_DEFAULT_THEME, app)
    apply_palette(_DEFAULT_THEME, app)

    window = WorkbenchShell(logger=logger)
    window.show()

    autoquit = os.environ.get(_AUTOQUIT_ENV)
    if autoquit:
        def _auto_close() -> None:
            window.close()
            app.quit()

        QTimer.singleShot(int(autoquit), _auto_close)

    code = app.exec()
    window.close()
    logger.info("GUI event loop finished (exit=%d)", code)
    return code
