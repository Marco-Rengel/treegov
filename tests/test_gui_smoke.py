"""Smoke, Clean-Room AST, i18n, and theme tests for TreeGov v2 GUI.

Dual execution: pytest or direct python.
    pytest tests/test_gui_smoke.py -v
    python tests/test_gui_smoke.py

Headless: QT_QPA_PLATFORM defaults to offscreen (setdefault).
"""

from __future__ import annotations

import ast
import csv
import os
import re
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QDockWidget,
    QLabel,
    QTabWidget,
)

from treegov.gui.algorithm_step import AlgorithmStep  # noqa: E402
from treegov.gui.app import create_app  # noqa: E402
from treegov.gui.i18n import (  # noqa: E402
    SUPPORTED,
    _STRINGS,
    detect_system_language,
    get_language,
    set_language,
    tr,
    tr_term,
)
from treegov.gui.predictors_step import PredictorsStep  # noqa: E402
from treegov.gui.session_coordinator import SessionCoordinator  # noqa: E402
from treegov.gui.theme import (  # noqa: E402
    apply_palette,
    apply_theme,
    available_themes,
)
from treegov.gui.workbench_shell import WorkbenchShell  # noqa: E402

_BANNED = frozenset(
    {
        "numpy",
        "pandas",
        "scipy",
        "sklearn",
        "scikit_learn",
        "statsmodels",
        "xgboost",
        "lightgbm",
        "catboost",
        "torch",
        "optbinning",
        "scorecardpy",
        "tensorflow",
        "keras",
    }
)

# Strict per-file whitelist for treegov.core imports inside treegov/gui/ (DEC-35, DEC-84).
_ALLOWED_BACKEND_BY_FILE: dict[str, frozenset[str]] = {
    "__init__.py": frozenset({"treegov.core.import_guard"}),
    "__main__.py": frozenset({"treegov.core.import_guard"}),
    "app.py": frozenset({"treegov.core.import_guard", "treegov.core.log_config"}),
    "session_coordinator.py": frozenset(
        {"treegov.core.session_state", "treegov.core.tree_builder"}
    ),
}

_TOKEN_RE = re.compile(r"\$[A-Z_]+")
_REPO_ROOT = Path(__file__).resolve().parents[1]
_FRONTEND_ROOT = _REPO_ROOT / "treegov" / "gui"
_BACKEND_ROOT = _REPO_ROOT / "treegov" / "core"


def _get_app() -> QApplication:
    """Reuse the running QApplication or create one (Qt is a singleton)."""
    app = QApplication.instance()
    if app is None:
        app = create_app([])
    return app


def _make_shell(
    tmp_dir: str | Path, coordinator: SessionCoordinator | None = None
) -> WorkbenchShell:
    settings = QSettings(
        str(Path(tmp_dir) / "gui_smoke.ini"), QSettings.Format.IniFormat
    )
    return WorkbenchShell(coordinator, settings=settings, theme="light")


def _assert_raises(exc_type, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except exc_type:
        return
    except Exception as exc:  # pragma: no cover
        raise AssertionError(
            f"{fn.__name__} raised {type(exc).__name__} "
            f"instead of {exc_type.__name__}: {exc}"
        ) from exc
    raise AssertionError(f"{fn.__name__} did not raise {exc_type.__name__}")


# ---------------------------------------------------------------------------
# Smoke tests (WorkbenchShell v2)
# ---------------------------------------------------------------------------


def test_main_window_constructs():
    _get_app()
    with tempfile.TemporaryDirectory() as tmp:
        w = _make_shell(tmp)
        try:
            assert w.windowTitle(), "window title must not be empty"
        finally:
            w.close()
            w.deleteLater()


def test_layout_structure():
    _get_app()
    with tempfile.TemporaryDirectory() as tmp:
        w = _make_shell(tmp)
        try:
            dock_left = w.findChild(QDockWidget, "dockProjectMap")
            dock_right = w.findChild(QDockWidget, "dockPropertiesHud")
            assert dock_left is not None
            assert dock_right is not None
            tabs = w.findChild(QTabWidget, "analysisSubTabs")
            assert tabs is not None and tabs.count() == 5
            assert tabs.tabPosition() == QTabWidget.TabPosition.South
        finally:
            w.close()
            w.deleteLater()


def test_hud_panel_bounded_and_toggleable():
    """Properties HUD dock: compact initial hint, flexible expansion (DEC-61), and toggleable."""
    _get_app()
    with tempfile.TemporaryDirectory() as tmp:
        w = _make_shell(tmp)
        try:
            assert w.properties_hud.minimumWidth() == 180
            assert w.properties_hud.maximumWidth() >= 640
            assert w.properties_hud.sizeHint().width() <= 240
            w.set_governance_mode("BANKING")
            act = w.action_registry["act_toggle_dock_hud"]
            assert act.isCheckable() and act.isEnabled()
            w.show()
            assert not w._dock_right.isHidden()
            act.trigger()
            assert w._dock_right.isHidden()
            act.trigger()
            assert not w._dock_right.isHidden()
        finally:
            w.close()
            w.deleteLater()


def test_menus_exist():
    _get_app()
    with tempfile.TemporaryDirectory() as tmp:
        w = _make_shell(tmp)
        try:
            top_names = [m.objectName() for m in w.top_level_menus]
            assert top_names == [
                "menu_file",
                "menu_edit",
                "menu_view",
                "menu_tree",
                "menu_validation",
                "menu_window",
                "menu_help",
            ]
            assert w.action_registry.audit() == []
            expected = [
                ("act_open_dataset", True),
                ("act_exit", True),
                ("act_train_grow", False),
                ("act_evaluate_oos", False),
                ("act_load_oot", False),
                ("act_about", True),
                ("act_theme_light", True),
                ("act_theme_dark", True),
                ("act_lang_en", True),
                ("act_lang_es", True),
                ("act_toggle_dock_project", True),
            ]
            for name, enabled in expected:
                act = w.action_registry[name]
                assert act.isEnabled() is enabled, f"wrong enabled state: {name}"
        finally:
            w.close()
            w.deleteLater()


def test_statusbar_indicators():
    _get_app()
    with tempfile.TemporaryDirectory() as tmp:
        w = _make_shell(tmp)
        try:
            lbl_flow = w.findChild(QLabel, "statusFlowLabel")
            lbl_summary = w.findChild(QLabel, "statusSummaryLabel")
            assert lbl_flow is not None and lbl_flow.text()
            assert lbl_summary is not None and lbl_summary.text()
        finally:
            w.close()
            w.deleteLater()


def test_theme_switch_both():
    app = _get_app()
    assert set(available_themes()) == {"light", "dark"}
    for name in available_themes():
        apply_theme(name, app)
        qss = app.styleSheet()
        assert qss, "stylesheet must not be empty"
        assert not _TOKEN_RE.findall(qss), f"unresolved $TOKEN in {name} theme"
    _assert_raises(ValueError, apply_theme, "neon", app)
    apply_theme("light", app)


def test_apply_palette_roles():
    """apply_palette pins TreeGov QPalette roles for both light and dark themes."""
    from PySide6.QtGui import QColor, QPalette

    from treegov.gui.theme import PALETTES

    app = _get_app()
    roles = QPalette.ColorRole
    for name in available_themes():
        apply_palette(name, app)
        pal = app.palette()
        expected = PALETTES[name]
        assert pal.color(roles.Window) == QColor(expected["BG"])
        assert pal.color(roles.WindowText) == QColor(expected["FG"])
        assert pal.color(roles.Base) == QColor(expected["SURFACE_ELEVATED"])
        assert pal.color(roles.AlternateBase) == QColor(expected["SURFACE"])
        assert pal.color(roles.Text) == QColor(expected["FG"])
        assert pal.color(roles.Button) == QColor(expected["SURFACE"])
        assert pal.color(roles.ButtonText) == QColor(expected["FG"])
    _assert_raises(ValueError, apply_palette, "neon", app)
    apply_palette("light", app)


# ---------------------------------------------------------------------------
# Clean-room AST & import guard tests
# ---------------------------------------------------------------------------


def test_frontend_clean_room():
    """Strict AST guardrail: zero numerical/ML libs in treegov/gui/, zero
    treegov.core outside the L4/bootstrap whitelist, and zero production asserts.
    """
    offenders: list[str] = []
    prod_asserts: list[str] = []

    def _is_core(mod: str) -> bool:
        return mod == "treegov.core" or mod.startswith("treegov.core.")

    for path in sorted(_FRONTEND_ROOT.rglob("*.py")):
        allowed_backend = _ALLOWED_BACKEND_BY_FILE.get(path.name, frozenset())
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assert):
                prod_asserts.append(f"{path.name}:{node.lineno}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root in _BANNED:
                        offenders.append(f"{path.name}: {alias.name}")
                    elif _is_core(alias.name) and alias.name not in allowed_backend:
                        offenders.append(f"{path.name}: {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".")[0]
                if root in _BANNED:
                    offenders.append(f"{path.name}: {node.module}")
                elif _is_core(node.module):
                    if node.module == "treegov.core":
                        for alias in node.names:
                            full = f"treegov.core.{alias.name}"
                            if full not in allowed_backend:
                                offenders.append(f"{path.name}: {full}")
                    elif node.module not in allowed_backend:
                        offenders.append(f"{path.name}: {node.module}")

    assert not offenders, f"forbidden imports in treegov.gui: {offenders}"
    assert not prod_asserts, f"production asserts in treegov.gui: {prod_asserts}"


def test_backend_clean_room():
    """Reverse AST guardrail: no Qt/treegov.gui nor black-box ML libraries
    inside treegov/core/.
    """
    from treegov.core.import_guard import _BANNED_ROOTS

    forbidden_roots = {"PySide6", "PyQt5", "PyQt6"} | set(_BANNED_ROOTS)
    offenders: list[str] = []
    for path in sorted(_BACKEND_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module]
            else:
                continue
            for mod in mods:
                root = mod.split(".")[0]
                if root in forbidden_roots or mod == "treegov.gui" or mod.startswith("treegov.gui."):
                    offenders.append(f"{path.name}: {mod}")
    assert not offenders, f"forbidden imports in treegov.core: {offenders}"


def test_import_guard_installed_via_frontend_init():
    """The import guard must be active after importing treegov.gui."""
    import treegov.gui  # noqa: F401
    from treegov.core.import_guard import is_installed

    assert is_installed() is True


def test_import_guard_installed_via_backend_and_mcp_init():
    """Both treegov.core and treegov.mcp auto-install the white-box import guard."""
    import importlib
    import treegov.core
    import treegov.mcp
    from treegov.core.import_guard import (
        _BlackBoxBlocker,
        install_import_guard,
        is_installed,
    )

    try:
        for pkg in (treegov.core, treegov.mcp):
            sys.meta_path[:] = [
                f for f in sys.meta_path if not isinstance(f, _BlackBoxBlocker)
            ]
            assert is_installed() is False
            importlib.reload(pkg)
            assert is_installed() is True
    finally:
        install_import_guard()


def test_sklearn_blocked_in_gui_process():
    """Black-box ML/scorecard libraries must raise ImportError."""
    import importlib
    import treegov.gui  # noqa: F401

    for pkg in (
        "sklearn",
        "torch",
        "optbinning",
        "scorecardpy",
        "tensorflow",
        "keras",
    ):
        _assert_raises(ImportError, importlib.import_module, pkg)


# ---------------------------------------------------------------------------
# i18n tests
# ---------------------------------------------------------------------------


def test_i18n_dict_keys_match():
    """No orphan keys: every locale holds exactly the same key set."""
    key_sets = [set(_STRINGS[lang]) for lang in SUPPORTED]
    assert key_sets[0], "dictionary must not be empty"
    assert all(s == key_sets[0] for s in key_sets)


def test_i18n_tr_and_language():
    assert tr("menu_file", "en") == "File"
    assert tr("menu_file", "es") == "Archivo"
    prev = get_language()
    try:
        set_language("es")
        assert get_language() == "es"
        assert tr("menu_file") == "Archivo"
    finally:
        set_language(prev)

    for lang in ("en", "es"):
        body = tr("about_body", lang).format(version="1.0.0a0")
        assert "1.0.0a0" in body

    _assert_raises(ValueError, set_language, "fr")
    _assert_raises(ValueError, tr, "menu_file", "fr")
    _assert_raises(KeyError, tr, "no_such_key", "en")


def test_detect_system_language_returns_valid():
    assert detect_system_language() in SUPPORTED


def test_tr_term_dynamic():
    prev = get_language()
    try:
        set_language("en")
        assert tr_term("pd", "BANKING") == "PD"
        assert tr_term("pd", "RESEARCH") == "Probability"
        assert tr_term("pd", "CUSTOM") == "Probability (Non-reg.)"
        assert tr_term("event", "BANKING") == "Bad"
        assert tr_term("event", "RESEARCH") == "Event"
    finally:
        set_language(prev)


# ---------------------------------------------------------------------------
# Project explorer, HUD research mode, i18n, and SVG icon smoke tests (v2)
# ---------------------------------------------------------------------------


def test_project_explorer_updates():
    _get_app()
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = Path(tmp) / "mini.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["age", "target"])
            writer.writerows((20 + i * 2, int(i >= 15)) for i in range(30))

        coord = SessionCoordinator()
        w = _make_shell(tmp, coordinator=coord)
        try:
            assert len(coord.list_tree_summaries()) == 0
            tid = coord.open_dataset(str(csv_path), tree_name="Tree 1")
            w.run_wizard_spec(
                tid,
                {
                    "engine": "CRT",
                    "target": "target",
                    "target_type": "BINARY",
                    "spec": {"age": "CONTINUOUS"},
                    "predictors": ["age"],
                    "target_class": 1,
                    "class_labels": {0: "No", 1: "Yes"},
                    "train_frac": 0.7,
                    "seed": 42,
                    "max_depth": 3,
                    "min_child_size": 3,
                    "apply_jeffreys": True,
                    "pd_floor": 0.0005,
                },
            )
            summaries = coord.list_tree_summaries()
            assert len(summaries) == 1
            assert summaries[0].engine == "CRT"
            assert summaries[0].params_fingerprint != ""
        finally:
            w.close()
            w.deleteLater()


def test_hud_research_mode():
    """Training in RESEARCH renders neutral HUD terminology in EN and ES."""
    _get_app()
    prev = get_language()
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = Path(tmp) / "research.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["age", "target"])
            writer.writerows((20 + idx * 3, int(idx >= 12)) for idx in range(24))

        coord = SessionCoordinator()
        w = _make_shell(tmp, coordinator=coord)
        try:
            set_language("en")
            w.retranslate_ui()
            tid = coord.open_dataset(str(csv_path), tree_name="Research Tree")
            w.run_wizard_spec(
                tid,
                {
                    "engine": "CRT",
                    "target": "target",
                    "target_type": "BINARY",
                    "spec": {"age": "CONTINUOUS"},
                    "predictors": ["age"],
                    "target_class": 1,
                    "class_labels": {0: "Non-event", 1: "Event"},
                    "train_frac": 0.75,
                    "seed": 42,
                    "max_depth": 2,
                    "min_child_size": 2,
                    "apply_jeffreys": False,
                    "pd_floor": None,
                },
            )
            assert w.current_mode == "RESEARCH"
            assert w.properties_hud.current_mode == "RESEARCH"
            assert "Event rate" in w.properties_hud._lbl_rate_cap.text()

            set_language("es")
            w.retranslate_ui()
            assert "Tasa de evento" in w.properties_hud._lbl_rate_cap.text()
        finally:
            set_language(prev)
            w.close()
            w.deleteLater()


def test_hud_labels_translated():
    """HUD labels use tr() and switch cleanly between ES and EN."""
    _get_app()
    prev = get_language()
    with tempfile.TemporaryDirectory() as tmp:
        w = _make_shell(tmp)
        try:
            w.set_language_code("es")
            texts_es = [lbl.text() for lbl in w.properties_hud.findChildren(QLabel)]
            for en_literal in (
                "File:",
                "Rows:",
                "Cols:",
                "Pop:",
                "Events:",
                "Bad Rate:",
                "Var:",
                "Cond:",
                "Stat:",
                "p-val:",
            ):
                assert en_literal not in texts_es, f"English string leaked: {en_literal}"
            w.set_language_code("en")
            texts_en = [lbl.text() for lbl in w.properties_hud.findChildren(QLabel)]
            assert "File:" in texts_en
        finally:
            w.set_language_code(prev)
            w.close()
            w.deleteLater()


def test_toolbar_icons_use_svg():
    """Project and tree toolbar actions carry non-null SVG icons."""
    _get_app()
    with tempfile.TemporaryDirectory() as tmp:
        w = _make_shell(tmp)
        try:
            actions = [
                act
                for act in w._menus.toolbar.actions()
                if not act.isSeparator() and act.objectName()
            ]
            assert len(actions) >= 10
            assert all(not act.icon().isNull() for act in actions)
        finally:
            w.close()
            w.deleteLater()


def test_wizard_engine_icons_use_svg():
    """All 4 algorithm catalog items in AlgorithmStep carry non-null SVG icons."""
    _get_app()
    step = AlgorithmStep()
    try:
        assert len(step._items) == 4
        assert all(not item.icon(0).isNull() for item in step._items.values())
    finally:
        step.close()
        step.deleteLater()


def test_wizard_move_buttons_have_icons():
    """All 4 dual-list move buttons in PredictorsStep carry non-null SVG icons."""
    _get_app()
    step = PredictorsStep()
    try:
        buttons = (
            step._btn_add,
            step._btn_remove,
            step._btn_add_all,
            step._btn_remove_all,
        )
        assert all(not btn.icon().isNull() for btn in buttons)
    finally:
        step.close()
        step.deleteLater()


if __name__ == "__main__":
    tests = [
        obj
        for name, obj in sorted(globals().items())
        if name.startswith("test_") and callable(obj)
    ]
    for test_fn in tests:
        test_fn()
        print(f"PASS {test_fn.__name__}")
    print(f"\nOK - {len(tests)} tests passed")
