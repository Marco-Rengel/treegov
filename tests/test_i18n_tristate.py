"""Tests for tri-state i18n (DEC-33), AST duplicate-key hygiene, and bus cleanup."""

from __future__ import annotations

import ast
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from treegov.gui.i18n import (  # noqa: E402
    _STRINGS,
    VALID_GOVERNANCE_MODES,
    disconnect_language_bus,
    get_language,
    language_bus,
    set_language,
    tr,
    tr_term,
)

_I18N_PATH = Path(__file__).resolve().parents[1] / "treegov" / "gui" / "i18n.py"

_CANONICAL_CONCEPTS: tuple[str, ...] = (
    "pd",
    "bad_rate",
    "capture_rate",
    "event",
    "no_event",
    "class_interest",
    "default",
    "menu_validation",
    "act_oot",
    "act_batch",
    "act_cc",
    "act_audit_trail",
    "stab_low",
    "stab_mod",
    "stab_high",
    "stab_undet",
)


def _get_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_en_and_es_keys_exact_parity():
    """EN and ES translation tables contain the exact same key set."""
    en_keys = set(_STRINGS["en"].keys())
    es_keys = set(_STRINGS["es"].keys())
    assert en_keys == es_keys, (
        f"Mismatched keys: only_en={sorted(en_keys - es_keys)}, "
        f"only_es={sorted(es_keys - en_keys)}"
    )


def test_i18n_ast_zero_duplicate_keys():
    """Neither EN nor ES dictionary literal contains duplicate keys (MEN-07)."""
    tree = ast.parse(_I18N_PATH.read_text(encoding="utf-8"))
    found_langs: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "_STRINGS"
            and isinstance(node.value, ast.Dict)
        ):
            for lang_node, dict_node in zip(node.value.keys, node.value.values):
                assert isinstance(lang_node, ast.Constant)
                assert isinstance(dict_node, ast.Dict)
                lang = str(lang_node.value)
                found_langs.add(lang)
                seen: set[str] = set()
                duplicates: list[str] = []
                for key_node in dict_node.keys:
                    assert isinstance(key_node, ast.Constant)
                    key = str(key_node.value)
                    if key in seen:
                        duplicates.append(key)
                    seen.add(key)
                assert not duplicates, f"Duplicate keys in {lang}: {duplicates}"
    assert found_langs == {"en", "es"}


@pytest.mark.parametrize("lang", ("en", "es"))
@pytest.mark.parametrize("mode", ("BANKING", "RESEARCH", "CUSTOM"))
def test_tr_term_all_canonical_concepts_tristate(lang: str, mode: str):
    """Every canonical concept resolves cleanly across all 3 governance modes."""
    prev = get_language()
    try:
        set_language(lang)
        for concept in _CANONICAL_CONCEPTS:
            text = tr_term(concept, mode)
            assert isinstance(text, str) and text.strip(), (
                f"Empty text for concept={concept!r}, mode={mode!r}, lang={lang!r}"
            )
            # Normalization (lowercase + surrounding whitespace) must match
            assert tr_term(concept, f" {mode.lower()} ") == text
    finally:
        set_language(prev)


def test_tr_term_banking_preserved_bit_for_bit():
    """BANKING terminology remains bit-for-bit identical to v1 contracts."""
    assert VALID_GOVERNANCE_MODES == frozenset({"BANKING", "RESEARCH", "CUSTOM"})
    assert tr_term("pd", "BANKING", lang="en") == "PD"
    assert tr_term("pd", "BANKING", lang="es") == "PD"
    assert tr_term("bad_rate", "BANKING", lang="en") == "Bad rate"
    assert tr_term("bad_rate", "BANKING", lang="es") == "Tasa de malos"
    assert tr_term("capture_rate", "BANKING", lang="en") == "Bad capture rate"
    assert tr_term("capture_rate", "BANKING", lang="es") == "Tasa de captura de malos"
    assert tr_term("event", "BANKING", lang="en") == "Bad"
    assert tr_term("event", "BANKING", lang="es") == "Malo"
    assert tr_term("no_event", "BANKING", lang="en") == "Good"
    assert tr_term("no_event", "BANKING", lang="es") == "Bueno"
    assert tr_term("default", "BANKING", lang="en") == "Default"
    assert tr_term("default", "BANKING", lang="es") == "Default"


def test_tr_term_custom_no_longer_raises_keyerror():
    """CUSTOM mode resolves explicitly with non-regulatory qualification (DEC-33)."""
    assert tr_term("pd", "CUSTOM", lang="en") == "Probability (Non-reg.)"
    assert tr_term("pd", "CUSTOM", lang="es") == "Probabilidad (No reg.)"
    assert tr_term("menu_validation", "CUSTOM", lang="en") == "Analysis (Non-reg.)"
    assert tr_term("menu_validation", "CUSTOM", lang="es") == "Análisis (No reg.)"
    assert tr_term("act_audit_trail", "RESEARCH", lang="en") == (
        "Edit History (Manual Edits)..."
    )


@pytest.mark.parametrize("bad_mode", ("", "UNKNOWN", "BANK", "PRD", "   ", None, 123))
def test_tr_term_invalid_mode_fail_fast(bad_mode):
    """Invalid governance modes raise ValueError without silent fallback."""
    with pytest.raises(ValueError, match="Unsupported governance mode"):
        tr_term("pd", bad_mode)  # type: ignore[arg-type]


def test_tr_term_unknown_concept_raises_keyerror():
    """Valid mode with unknown concept fails fast with KeyError."""
    with pytest.raises(KeyError):
        tr_term("nonexistent_concept", "CUSTOM")


def test_shell_v2_required_keys_present():
    """Key Shell v2 strings exist in both EN and ES."""
    required = (
        "menu_file_save_project",
        "menu_file_open_project",
        "menu_file_revert_project",
        "menu_edit_find_node",
        "banner_custom_title",
        "banner_custom_body",
        "sample_lock_testing",
        "sample_lock_oot",
        "sample_lock_banner",
        "gov_badge_banking",
        "gov_badge_research",
        "gov_badge_custom",
        "stab_neutral_low",
        "stab_neutral_moderate",
        "stab_neutral_high",
        "stab_neutral_undetermined",
    )
    for key in required:
        assert tr(key, "en").strip()
        assert tr(key, "es").strip()


def test_disconnect_language_bus_is_safe_and_idempotent():
    """disconnect_language_bus stops future signals and never raises twice."""
    _get_app()
    received: list[str] = []

    def _slot(lang: str) -> None:
        received.append(lang)

    language_bus.language_changed.connect(_slot)
    language_bus.language_changed.emit("es")
    assert received == ["es"]

    assert disconnect_language_bus(_slot) is True
    assert disconnect_language_bus(_slot) is False

    language_bus.language_changed.emit("en")
    assert received == ["es"]
