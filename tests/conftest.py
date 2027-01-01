"""Hermetic pytest isolation fixtures (DEC-93C, T29-01/T29-02/T29-09).

Guarantees:
1. ``TREEGOV_LOG_DIR`` is redirected to ``tmp_path / "logs"`` so no test ever
   writes GUI log files into the repository ``logs/`` directory.
2. ``treegov.gui.workbench_shell.QSettings`` is monkeypatched to return an
   ``IniFormat`` instance backed by ``tmp_path / "settings.ini"`` so no test
   ever reads or writes the host Windows Registry (``HKCU\\Software\\TreeGov\\TreeGovV2``).
3. ``treegov.gui.i18n`` active language is saved and restored in a
   ``try / finally`` block around every test (T29-09).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _hermetic_test_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """Isolate GUI logs, QSettings persistence, and i18n language per test."""
    monkeypatch.setenv("TREEGOV_LOG_DIR", str(tmp_path / "logs"))

    settings_file = str(tmp_path / "settings.ini")
    try:
        from PySide6.QtCore import QSettings as _RealQSettings
        import treegov.gui.workbench_shell as _ws_mod

        def _isolated_qsettings(
            *_args: object, **_kwargs: object
        ) -> _RealQSettings:
            return _RealQSettings(settings_file, _RealQSettings.Format.IniFormat)

        monkeypatch.setattr(_ws_mod, "QSettings", _isolated_qsettings)
    except Exception:
        pass

    prev_lang: str | None = None
    _i18n_mod = None
    try:
        import treegov.gui.i18n as _i18n_mod

        prev_lang = _i18n_mod.get_language()
    except Exception:
        _i18n_mod = None

    try:
        yield
    finally:
        if prev_lang is not None and _i18n_mod is not None:
            if _i18n_mod.get_language() != prev_lang:
                _i18n_mod.set_language(prev_lang)
