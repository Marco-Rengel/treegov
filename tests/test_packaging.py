"""Tests de empaquetado: previenen la regresión del bug de rc1-rc5.

Regresión de rc6: pyproject.toml declaraba `packages` pero no `py-modules`,
y `treegov.py`, `treegov_gui.py`, `treegov_mcp.py` quedaban fuera del wheel
publicado en PyPI. Cualquier persona que hiciera `pip install treegov` y luego
`treegov-mcp` recibía ModuleNotFoundError.

Dual: ejecutable con pytest o con python tests/test_packaging.py.
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

_ROOT = Path(__file__).resolve().parents[1]
_PYPROJECT = _ROOT / "pyproject.toml"


def _load_pyproject() -> dict:
    with _PYPROJECT.open("rb") as f:
        return tomllib.load(f)


def test_py_modules_declared():
    """Los 3 .py raíz están declarados en py-modules."""
    data = _load_pyproject()
    py_modules = data["tool"]["setuptools"].get("py-modules", [])
    expected = {"treegov", "treegov_gui", "treegov_mcp"}
    assert expected <= set(py_modules), (
        f"py-modules debe contener {expected}, recibido: {py_modules}"
    )


def test_py_modules_exist_on_disk():
    """Los 3 .py raíz existen en la raíz del repo."""
    for module in ("treegov", "treegov_gui", "treegov_mcp"):
        path = _ROOT / f"{module}.py"
        assert path.is_file(), f"Falta {path}"


def test_packages_declared():
    """Las 4 carpetas de código están declaradas en packages."""
    data = _load_pyproject()
    packages = data["tool"]["setuptools"].get("packages", [])
    expected = {"backend_v3", "frontend_v3", "frontend_v3.resources", "mcp_v3"}
    assert expected <= set(packages), (
        f"packages debe contener {expected}, recibido: {packages}"
    )


def test_version_matches_between_pyproject_and_frontend():
    """La versión en pyproject.toml coincide con frontend_v3.__version__."""
    data = _load_pyproject()
    pyproject_version = data["project"]["version"]

    from frontend_v3 import __version__ as frontend_version
    assert pyproject_version == frontend_version, (
        f"pyproject={pyproject_version} != frontend={frontend_version}"
    )


def test_svg_icons_inventory_47():
    """Verify flat icon packaging declaration and 47 tokenized duotone SVGs (DEC-43, DEC-48)."""
    import re

    data = _load_pyproject()
    packages = set(data["tool"]["setuptools"].get("packages", []))
    assert "frontend_v3.resources.icons" in packages, (
        f"frontend_v3.resources.icons missing from pyproject.toml packages: {packages}"
    )
    pkg_data = data["tool"]["setuptools"].get("package-data", {}).get("frontend_v3", [])
    assert "resources/icons/*.svg" in pkg_data, (
        f"resources/icons/*.svg missing from package-data: {pkg_data}"
    )

    icons_dir = _ROOT / "frontend_v3" / "resources" / "icons"
    svg_paths = sorted(icons_dir.glob("*.svg"))
    assert len(svg_paths) == 47, f"Expected 47 SVG icons, found {len(svg_paths)}"

    hex_color_re = re.compile(r"#[0-9A-Fa-f]{3,8}\b")
    missing_current_color: list[str] = []
    hardcoded_hex: list[str] = []
    for svg_path in svg_paths:
        text = svg_path.read_text(encoding="utf-8")
        if "currentColor" not in text:
            missing_current_color.append(svg_path.name)
        if hex_color_re.search(text):
            hardcoded_hex.append(svg_path.name)

    assert not missing_current_color, (
        f"SVGs missing currentColor: {missing_current_color}"
    )
    assert not hardcoded_hex, (
        f"SVGs containing hardcoded hex colors: {hardcoded_hex}"
    )


def test_brand_assets_packaged_and_tokenized():
    """Verify DEC-65 brand assets exist, are declared in pyproject.toml, and stay tokenized."""
    import re

    data = _load_pyproject()
    packages = set(data["tool"]["setuptools"].get("packages", []))
    assert "frontend_v3.resources.brand" in packages, (
        f"frontend_v3.resources.brand missing from pyproject.toml packages: {packages}"
    )
    pkg_data = data["tool"]["setuptools"].get("package-data", {}).get("frontend_v3", [])
    assert "resources/brand/*" in pkg_data, (
        f"resources/brand/* missing from package-data: {pkg_data}"
    )

    brand_dir = _ROOT / "frontend_v3" / "resources" / "brand"
    mark_path = brand_dir / "treegov_mark.svg"
    logo_path = brand_dir / "treegov_logo.png"
    assert mark_path.is_file(), f"Missing brand mark SVG: {mark_path}"
    assert logo_path.is_file(), f"Missing brand logo PNG: {logo_path}"
    assert logo_path.stat().st_size > 0, "treegov_logo.png must be non-empty"

    raw_svg = mark_path.read_bytes()
    assert not raw_svg.startswith(b"\xef\xbb\xbf"), "treegov_mark.svg must not have BOM"
    assert b"\r\n" not in raw_svg, "treegov_mark.svg must use LF line endings"
    svg_text = raw_svg.decode("utf-8")
    assert "currentColor" in svg_text, "treegov_mark.svg must use currentColor"
    hex_color_re = re.compile(r"#[0-9A-Fa-f]{3,8}\b")
    assert not hex_color_re.search(svg_text), "treegov_mark.svg must contain zero hardcoded hex"


def test_treegov_gui_launches_workbench_shell_by_default():
    """Verify treegov_gui.py and frontend_v3/app.py launch WorkbenchShell by default."""
    import ast
    import os
    import subprocess

    app_src = (_ROOT / "frontend_v3" / "app.py").read_text(encoding="utf-8")
    assert "WorkbenchShell" in app_src
    assert "main_window" not in app_src
    assert "MainWindow" not in app_src

    app_tree = ast.parse(app_src, filename="frontend_v3/app.py")
    imported = {
        node.module
        for node in ast.walk(app_tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }
    assert "frontend_v3.workbench_shell" in imported
    assert "frontend_v3.main_window" not in imported

    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["TREEGOV_GUI_AUTOQUIT_MS"] = "100"
    env.pop("TREEGOV_UI_V2", None)
    proc = subprocess.run(
        [sys.executable, str(_ROOT / "treegov_gui.py")],
        cwd=str(_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, f"stderr={proc.stderr!r}\nstdout={proc.stdout!r}"


def test_frontend_v3_strict_l0_l4_isolation():
    """Verify 0 backend_v3/numpy/pandas/scipy imports in frontend_v3/ except L4/bootstrap."""
    import ast

    fe_root = _ROOT / "frontend_v3"
    banned_roots = {
        "numpy", "pandas", "scipy", "sklearn", "scikit_learn", "statsmodels",
        "xgboost", "lightgbm", "catboost", "torch", "optbinning", "scorecardpy",
        "tensorflow", "keras",
    }
    allowed_backend = {
        "__init__.py": {"backend_v3.import_guard"},
        "app.py": {"backend_v3.log_config"},
        "session_coordinator.py": {
            "backend_v3.session_state",
            "backend_v3.tree_builder",
        },
    }
    offenders: list[str] = []
    prod_asserts: list[str] = []
    for py_path in sorted(fe_root.rglob("*.py")):
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
        ok_be = allowed_backend.get(py_path.name, set())
        for node in ast.walk(tree):
            if isinstance(node, ast.Assert):
                prod_asserts.append(f"{py_path.name}:{node.lineno}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root in banned_roots or (root == "backend_v3" and alias.name not in ok_be):
                        offenders.append(f"{py_path.name}: {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".")[0]
                if root in banned_roots or (root == "backend_v3" and node.module not in ok_be):
                    offenders.append(f"{py_path.name}: {node.module}")

    assert not offenders, f"Clean-room architecture violations: {offenders}"
    assert not prod_asserts, f"Production asserts in frontend_v3: {prod_asserts}"


if __name__ == "__main__":
    tests = [
        obj for name, obj in sorted(globals().items())
        if name.startswith("test_") and callable(obj)
    ]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\nOK - {len(tests)} tests superados")
