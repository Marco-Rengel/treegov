"""Application bootstrap for the TreeGov GUI (Phase 2.0).

run() sequence: transactional log (authorized channel) -> custom
excepthook -> QApplication (org/app names so QSettings is deterministic)
-> default theme -> MainWindow -> event loop.

CI smoke: set QT_QPA_PLATFORM=offscreen and TREEGOV_GUI_AUTOQUIT_MS=<ms>
so the event loop quits by itself and the process exits cleanly.
"""

from __future__ import annotations

import logging
import os
import sys
from datetime import datetime
from typing import Sequence

from PySide6.QtCore import QCoreApplication, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from backend_v3.log_config import get_logger, setup_logging
from frontend_v3.main_window import MainWindow
from frontend_v3.theme import apply_palette, apply_theme

APP_NAME: str = "TreeGov — Risk Segmentation Workbench"
_ORG_NAME: str = "TreeGov"
_APP_NAME: str = "TreeGovGUI"
_AUTOQUIT_ENV: str = "TREEGOV_GUI_AUTOQUIT_MS"
_UI_V2_ENV: str = "TREEGOV_UI_V2"


def create_app(argv: Sequence[str] | None = None) -> QApplication:
    """Build (or reuse) the QApplication and fix org/app names for QSettings."""
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        app = existing
    else:
        app = QApplication(list(argv) if argv is not None else sys.argv)
    # Force Fusion so QDialog/QWizard honor the QSS (Phase 3.11.a).
    app.setStyle("Fusion")
    QCoreApplication.setOrganizationName(_ORG_NAME)
    QCoreApplication.setApplicationName(_APP_NAME)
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
    """Start the GUI; return the event-loop exit code."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = os.path.join("logs", f"gui_{stamp}.log")
    setup_logging(log_path)
    logger = get_logger("gui")
    logger.info("GUI startup (pid=%d)", os.getpid())

    args = list(argv) if argv is not None else list(sys.argv)
    use_v2 = ("--v2" in args) or (os.environ.get(_UI_V2_ENV) == "1")

    _install_excepthook(logger)
    app = create_app(args)
    apply_theme("light", app)  # fixed default in 2.0; persistence deferred
    # Phase 3.11.a.1: force the TreeGov QPalette as well — without it,
    # native-rendered chrome (QWizard/QDialog) inherits the WINDOWS
    # light/dark mode instead of the app theme.
    apply_palette("light", app)

    if use_v2:
        from frontend_v3.workbench_shell import WorkbenchShell

        window = WorkbenchShell(logger=logger)
    else:
        window = MainWindow(logger=logger)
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
