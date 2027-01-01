"""Packaging and canonical namespace tests (DEC-84).

Verifies the canonical ``treegov`` package layout (``treegov.core``,
``treegov.gui``, ``treegov.mcp``), all 3 PyPI console entry points
(``treegov``, ``treegov-gui``, ``treegov-mcp``), absence of loose root
``py-modules`` in site-packages, single-source ``__version__`` parity,
47 tokenized SVG icons, brand assets, offscreen GUI launch, and strict
Layer L0-L4 AST isolation of ``treegov/gui/``.

Dual: runnable with pytest or ``python tests/test_packaging.py``.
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


def test_console_scripts_and_no_loose_py_modules():
    """All 3 official console scripts are declared and no loose py-modules ship."""
    data = _load_pyproject()
    scripts = data["project"].get("scripts", {})
    expected_scripts = {
        "treegov": "treegov.cli:main",
        "treegov-gui": "treegov.gui.app:main",
        "treegov-mcp": "treegov.mcp.entrypoint:main",
    }
    assert scripts == expected_scripts, (
        f"[project.scripts] mismatch: expected {expected_scripts}, got {scripts}"
    )
    py_modules = data["tool"]["setuptools"].get("py-modules", [])
    assert not py_modules, (
        f"Loose py-modules must not be packaged in site-packages: {py_modules}"
    )


def test_canonical_entrypoints_and_launchers_exist_on_disk():
    """Canonical treegov package modules and thin root launchers exist (and root treegov.py is gone)."""
    required_files = (
        _ROOT / "treegov" / "__init__.py",
        _ROOT / "treegov" / "__main__.py",
        _ROOT / "treegov" / "cli.py",
        _ROOT / "treegov" / "core" / "__init__.py",
        _ROOT / "treegov" / "gui" / "__init__.py",
        _ROOT / "treegov" / "gui" / "__main__.py",
        _ROOT / "treegov" / "gui" / "app.py",
        _ROOT / "treegov" / "mcp" / "__init__.py",
        _ROOT / "treegov" / "mcp" / "__main__.py",
        _ROOT / "treegov" / "mcp" / "entrypoint.py",
        _ROOT / "treegov_gui.py",
        _ROOT / "treegov_mcp.py",
    )
    for path in required_files:
        assert path.is_file(), f"Missing canonical entrypoint or launcher: {path}"
    assert not (_ROOT / "treegov.py").exists(), (
        "Root treegov.py must be removed so it cannot shadow the treegov/ package"
    )


def test_packages_declared():
    """All 10 canonical packages are declared in [tool.setuptools].packages."""
    data = _load_pyproject()
    packages = data["tool"]["setuptools"].get("packages", [])
    expected = {
        "treegov",
        "treegov.core",
        "treegov.gui",
        "treegov.gui.resources",
        "treegov.gui.resources.icons",
        "treegov.gui.resources.brand",
        "treegov.gui.resources.manual",
        "treegov.gui.resources.manual.en",
        "treegov.gui.resources.manual.es",
        "treegov.mcp",
    }
    assert set(packages) == expected, (
        f"packages must equal {expected}, got: {packages}"
    )


def test_version_matches_between_pyproject_and_package():
    """pyproject.toml version matches treegov.__version__ and treegov.gui.__version__."""
    data = _load_pyproject()
    pyproject_version = data["project"]["version"]

    import treegov
    from treegov.gui import __version__ as gui_version

    assert pyproject_version == "1.0.0rc15", (
        f"Expected pyproject version '1.0.0rc15', got {pyproject_version!r}"
    )
    assert pyproject_version == treegov.__version__, (
        f"pyproject={pyproject_version} != treegov={treegov.__version__}"
    )
    assert pyproject_version == gui_version, (
        f"pyproject={pyproject_version} != treegov.gui={gui_version}"
    )


def test_license_files_include_notice():
    """Apache-2.0 §4(d): LICENSE and NOTICE.md are declared in project.license-files and exist."""
    data = _load_pyproject()
    license_files = data["project"].get("license-files", [])
    assert "LICENSE" in license_files, (
        f"LICENSE missing from [project].license-files: {license_files}"
    )
    assert "NOTICE.md" in license_files, (
        f"NOTICE.md missing from [project].license-files: {license_files}"
    )
    assert (_ROOT / "LICENSE").is_file(), "Missing root LICENSE file"
    assert (_ROOT / "NOTICE.md").is_file(), "Missing root NOTICE.md file"


def test_svg_icons_inventory_47():
    """Verify flat icon packaging declaration and 47 tokenized duotone SVGs (DEC-43, DEC-48)."""
    import re

    data = _load_pyproject()
    packages = set(data["tool"]["setuptools"].get("packages", []))
    assert "treegov.gui.resources.icons" in packages, (
        f"treegov.gui.resources.icons missing from pyproject.toml packages: {packages}"
    )
    pkg_data = data["tool"]["setuptools"].get("package-data", {}).get("treegov.gui", [])
    assert "resources/icons/*.svg" in pkg_data, (
        f"resources/icons/*.svg missing from package-data: {pkg_data}"
    )

    icons_dir = _ROOT / "treegov" / "gui" / "resources" / "icons"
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
    assert "treegov.gui.resources.brand" in packages, (
        f"treegov.gui.resources.brand missing from pyproject.toml packages: {packages}"
    )
    pkg_data = data["tool"]["setuptools"].get("package-data", {}).get("treegov.gui", [])
    assert "resources/brand/*" in pkg_data, (
        f"resources/brand/* missing from package-data: {pkg_data}"
    )

    brand_dir = _ROOT / "treegov" / "gui" / "resources" / "brand"
    mark_path = brand_dir / "treegov_mark.svg"
    logo_path = brand_dir / "treegov_logo.png"
    logo_dark_path = brand_dir / "treegov_logo_dark.png"
    assert mark_path.is_file(), f"Missing brand mark SVG: {mark_path}"
    assert logo_path.is_file(), f"Missing brand logo PNG: {logo_path}"
    assert logo_dark_path.is_file(), f"Missing dark brand logo PNG: {logo_dark_path}"
    assert logo_path.stat().st_size > 0, "treegov_logo.png must be non-empty"
    assert logo_dark_path.stat().st_size > 0, "treegov_logo_dark.png must be non-empty"

    raw_svg = mark_path.read_bytes()
    assert not raw_svg.startswith(b"\xef\xbb\xbf"), "treegov_mark.svg must not have BOM"
    assert b"\r\n" not in raw_svg, "treegov_mark.svg must use LF line endings"
    svg_text = raw_svg.decode("utf-8")
    assert "currentColor" in svg_text, "treegov_mark.svg must use currentColor"
    hex_color_re = re.compile(r"#[0-9A-Fa-f]{3,8}\b")
    assert not hex_color_re.search(svg_text), "treegov_mark.svg must contain zero hardcoded hex"


def test_treegov_gui_launches_workbench_shell_by_default():
    """Verify treegov_gui.py and treegov/gui/app.py launch WorkbenchShell by default."""
    import ast
    import os
    import subprocess

    app_src = (_ROOT / "treegov" / "gui" / "app.py").read_text(encoding="utf-8")
    assert "WorkbenchShell" in app_src
    assert "main_window" not in app_src
    assert "MainWindow" not in app_src

    app_tree = ast.parse(app_src, filename="treegov/gui/app.py")
    imported = {
        node.module
        for node in ast.walk(app_tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }
    assert "treegov.gui.workbench_shell" in imported
    assert "treegov.gui.main_window" not in imported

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


def test_treegov_gui_strict_l0_l4_isolation():
    """Verify 0 treegov.core/numpy/pandas/scipy imports in treegov/gui/ except L4/bootstrap."""
    import ast

    fe_root = _ROOT / "treegov" / "gui"
    banned_roots = {
        "numpy", "pandas", "scipy", "sklearn", "scikit_learn", "statsmodels",
        "xgboost", "lightgbm", "catboost", "torch", "optbinning", "scorecardpy",
        "tensorflow", "keras",
    }
    allowed_core = {
        "__init__.py": {"treegov.core.import_guard"},
        "__main__.py": {"treegov.core.import_guard"},
        "app.py": {"treegov.core.import_guard", "treegov.core.log_config"},
        "session_coordinator.py": {
            "treegov.core.session_state",
            "treegov.core.tree_builder",
        },
    }

    def _is_core_mod(mod: str) -> bool:
        return mod == "treegov.core" or mod.startswith("treegov.core.")

    offenders: list[str] = []
    prod_asserts: list[str] = []
    for py_path in sorted(fe_root.rglob("*.py")):
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
        ok_core = allowed_core.get(py_path.name, set())
        for node in ast.walk(tree):
            if isinstance(node, ast.Assert):
                prod_asserts.append(f"{py_path.name}:{node.lineno}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root in banned_roots or (_is_core_mod(alias.name) and alias.name not in ok_core):
                        offenders.append(f"{py_path.name}: {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".")[0]
                if root in banned_roots:
                    offenders.append(f"{py_path.name}: {node.module}")
                elif _is_core_mod(node.module):
                    if node.module == "treegov.core":
                        for alias in node.names:
                            full = f"treegov.core.{alias.name}"
                            if full not in ok_core:
                                offenders.append(f"{py_path.name}: {full}")
                    elif node.module not in ok_core:
                        offenders.append(f"{py_path.name}: {node.module}")

    assert not offenders, f"Clean-room architecture violations: {offenders}"
    assert not prod_asserts, f"Production asserts in treegov/gui: {prod_asserts}"


def test_manual_assets_packaged_single_copy_and_parity():
    """Verify DEC-87/DEC-88/DEC-89 single-copy packaged manual assets, 15 H2 parity, and zero broken links."""
    import re

    data = _load_pyproject()
    pkg_data = data["tool"]["setuptools"].get("package-data", {}).get("treegov.gui", [])
    for required_glob in (
        "resources/manual/*.md",
        "resources/manual/en/*.png",
        "resources/manual/es/*.png",
    ):
        assert required_glob in pkg_data, (
            f"{required_glob!r} missing from treegov.gui package-data: {pkg_data}"
        )

    legacy_dir = _ROOT / "docs" / "assets" / "manual"
    assert not legacy_dir.exists(), (
        f"Legacy duplicated manual image directory must be removed: {legacy_dir}"
    )

    manual_dir = _ROOT / "treegov" / "gui" / "resources" / "manual"
    en_pngs = sorted((manual_dir / "en").glob("*.png"))
    es_pngs = sorted((manual_dir / "es").glob("*.png"))
    assert len(en_pngs) == 29, f"Expected 29 EN manual PNGs, found {len(en_pngs)}"
    assert len(es_pngs) == 29, f"Expected 29 ES manual PNGs, found {len(es_pngs)}"
    assert [p.name for p in en_pngs] == [p.name for p in es_pngs], (
        "EN and ES manual PNG filenames must match 1:1"
    )
    for png in (*en_pngs, *es_pngs):
        assert png.stat().st_size > 0, f"Empty manual screenshot: {png}"

    img_re = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
    html_asset_re = re.compile(r'(?:src|srcset)="([^"]+\.(?:svg|png))"', re.IGNORECASE)
    h2_re = re.compile(r"^##\s+.+$", re.MULTILINE)
    h2_counts: dict[str, int] = {}

    for md_name in ("user_manual.md", "user_manual.es.md"):
        doc_path = _ROOT / "docs" / md_name
        pkg_path = manual_dir / md_name
        assert doc_path.is_file(), f"Missing docs manual: {doc_path}"
        assert pkg_path.is_file(), f"Missing packaged manual: {pkg_path}"

        doc_raw = doc_path.read_bytes()
        pkg_raw = pkg_path.read_bytes()
        assert not doc_raw.startswith(b"\xef\xbb\xbf"), f"BOM in {doc_path}"
        assert not pkg_raw.startswith(b"\xef\xbb\xbf"), f"BOM in {pkg_path}"
        assert b"\r\n" not in doc_raw, f"CRLF in {doc_path}"
        assert b"\r\n" not in pkg_raw, f"CRLF in {pkg_path}"

        doc_text = doc_raw.decode("utf-8")
        pkg_text = pkg_raw.decode("utf-8")
        normalized_doc = (
            doc_text.replace("../treegov/gui/resources/manual/", "")
            .replace("../treegov/gui/resources/icons/", "../icons/")
            .replace("../treegov/gui/resources/brand/", "../brand/")
        )
        assert normalized_doc == pkg_text, (
            f"Content drift detected between {doc_path} and {pkg_path}"
        )

        h2_counts[md_name] = len(h2_re.findall(doc_text))
        assert h2_counts[md_name] == 15, (
            f"Expected 15 H2 sections in {doc_path}, found {h2_counts[md_name]}"
        )
        for placeholder in ("<var>", "<base_fp>", "<predictor>"):
            assert placeholder not in doc_text, f"Placeholder {placeholder!r} in {doc_path}"
            assert placeholder not in pkg_text, f"Placeholder {placeholder!r} in {pkg_path}"

        # Verify all 29 figure links and all embedded icon/brand links resolve cleanly.
        doc_imgs = img_re.findall(doc_text)
        pkg_imgs = img_re.findall(pkg_text)
        assert len(doc_imgs) == 29, f"Expected 29 images in {doc_path}, found {len(doc_imgs)}"
        assert len(pkg_imgs) == 29, f"Expected 29 images in {pkg_path}, found {len(pkg_imgs)}"
        for rel in doc_imgs:
            assert (doc_path.parent / rel).resolve().is_file(), (
                f"Broken relative image link in {doc_path}: {rel}"
            )
        for rel in pkg_imgs:
            assert (pkg_path.parent / rel).resolve().is_file(), (
                f"Broken relative image link in {pkg_path}: {rel}"
            )
        for rel in html_asset_re.findall(doc_text):
            assert (doc_path.parent / rel).resolve().is_file(), (
                f"Broken embedded icon/brand link in {doc_path}: {rel}"
            )
        for rel in html_asset_re.findall(pkg_text):
            assert (pkg_path.parent / rel).resolve().is_file(), (
                f"Broken embedded icon/brand link in {pkg_path}: {rel}"
            )

    assert h2_counts["user_manual.md"] == h2_counts["user_manual.es.md"] == 15


if __name__ == "__main__":
    tests = [
        obj for name, obj in sorted(globals().items())
        if name.startswith("test_") and callable(obj)
    ]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\nOK - {len(tests)} tests superados")
