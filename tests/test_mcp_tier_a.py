"""Additive MCP Tier A parity tests (EXT-06, EXT-07, EXT-08, EXT-10)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

mcp = pytest.importorskip("mcp")

from treegov.core.session_state import Session  # noqa: E402
from treegov.mcp import server  # noqa: E402
from treegov.mcp.tools import TOOLS, validate_registry_sync  # noqa: E402

_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


@pytest.fixture()
def mcp_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    monkeypatch.setenv("TREEGOV_MCP_ROOT", str(tmp_path))
    server._session = None

    rng = np.random.default_rng(77)
    n = 180
    age = rng.integers(20, 65, size=n)
    seg = rng.choice(["A", "B", "C"], size=n)
    y = ((age >= 42) | (seg == "C")).astype(int)
    data_csv = tmp_path / "data.csv"
    pd.DataFrame({"age": age, "seg": seg, "y": y}).to_csv(data_csv, index=False)

    ecl_csv = tmp_path / "ecl.csv"
    pd.DataFrame(
        {
            "exposure_id": [f"E{i:03d}" for i in range(20)],
            "ead": [1000.0 + 50.0 * i for i in range(20)],
            "lgd": [0.45] * 20,
            "days_past_due": [[0, 40, 95, 5][i % 4] for i in range(20)],
            "pd_initial": [0.02] * 20,
            "pd_current": [0.03 + 0.01 * (i % 4) for i in range(20)],
            "pd_lifetime": [0.12 + 0.03 * (i % 4) for i in range(20)],
        }
    ).to_csv(ecl_csv, index=False)

    yield {"data": data_csv, "ecl": ecl_csv}
    server._session = None


def _prepare_partitioned(csv_path: Path, *, scheme: str = "holdout", k: int = 3) -> None:
    server.load_dataset(str(csv_path))
    server.fix_spec(
        target="y",
        target_class=1,
        class_labels={"0": "Non-event", "1": "Event"},
        predictors=["age", "seg"],
    )
    server.partition(train_frac=0.7, seed=42, scheme=scheme, k=k)


# ---------------------------------------------------------------------------
# EXT-06: MCP train fail-closed banking & explicit custom mode
# ---------------------------------------------------------------------------


def test_ext06_mcp_train_fail_closed_banking_and_custom(
    mcp_env: dict[str, Path],
) -> None:
    _prepare_partitioned(mcp_env["data"])

    # Fail-closed BANKING rejects pd_floor < 0.0005 or apply_jeffreys=False.
    with pytest.raises(ValueError, match="pd_floor"):
        server.train(engine="CRT", governance_mode="banking", pd_floor=0.0003)
    with pytest.raises(ValueError, match="apply_jeffreys"):
        server.train(
            engine="CRT", governance_mode="banking", apply_jeffreys=False
        )

    # RESEARCH rejects conflicting banking knobs.
    with pytest.raises(ValueError, match="RESEARCH"):
        server.train(engine="CRT", governance_mode="research", pd_floor=0.001)

    # CUSTOM requires explicit apply_jeffreys and non-standard combination.
    with pytest.raises(ValueError, match="apply_jeffreys"):
        server.train(engine="CRT", governance_mode="custom", pd_floor=0.0003)
    with pytest.raises(ValueError, match="BANKING"):
        server.train(
            engine="CRT",
            governance_mode="custom",
            apply_jeffreys=True,
            pd_floor=0.0005,
        )

    # Explicit valid CUSTOM succeeds and serializes with allow_nan=False.
    st_custom = server.train(
        engine="CRT",
        max_depth=3,
        min_child_size=10,
        governance_mode="custom",
        apply_jeffreys=True,
        pd_floor=0.0003,
    )
    assert st_custom["state"] == "TRAINED"
    json.dumps(st_custom, allow_nan=False)

    summary = server.get_summary()
    assert summary is not None
    assert summary["model"]["governance_mode"] == "CUSTOM"
    json.dumps(summary, allow_nan=False)


# ---------------------------------------------------------------------------
# EXT-07: MCP calculate_ecl BANKING-only guard
# ---------------------------------------------------------------------------


def test_ext07_mcp_calculate_ecl_blocks_research_and_custom(
    mcp_env: dict[str, Path],
) -> None:
    _prepare_partitioned(mcp_env["data"])
    server.train(
        engine="CRT",
        max_depth=3,
        min_child_size=10,
        governance_mode="research",
    )
    with pytest.raises(ValueError, match="ECL_REQUIRES_BANKING"):
        server.calculate_ecl(str(mcp_env["ecl"]))

    server.reset_to_data_loaded()
    server.fix_spec(
        target="y",
        target_class=1,
        class_labels={"0": "Non-event", "1": "Event"},
        predictors=["age", "seg"],
    )
    server.partition()
    server.train(
        engine="CRT",
        max_depth=3,
        min_child_size=10,
        governance_mode="custom",
        apply_jeffreys=True,
        pd_floor=0.0003,
    )
    with pytest.raises(ValueError, match="ECL_REQUIRES_BANKING"):
        server.calculate_ecl(str(mcp_env["ecl"]))


# ---------------------------------------------------------------------------
# EXT-08: MCP intervene_node UTC, strict_audit, revert_override
# ---------------------------------------------------------------------------


def test_ext08_mcp_intervene_node_strict_audit_and_revert(
    mcp_env: dict[str, Path],
) -> None:
    _prepare_partitioned(mcp_env["data"])
    st0 = server.train(
        engine="CRT", max_depth=3, min_child_size=10, governance_mode="banking"
    )
    orig_nodes = len(st0["tree"]["nodes"])
    assert orig_nodes > 1

    with pytest.raises(ValueError, match="non-empty category"):
        server.intervene_node(
            0, "prune_branch", payload={"reason": "short"}, strict_audit=True
        )
    with pytest.raises(ValueError, match="at least 10"):
        server.intervene_node(
            0,
            "prune_branch",
            payload={"category": "Business Policy", "reason": "short"},
            strict_audit=True,
        )

    st1 = server.intervene_node(
        0,
        "prune_branch",
        payload={
            "category": "Business Policy",
            "reason": "Committee approved temporary pruning",
        },
        strict_audit=True,
    )
    assert len(st1["tree"]["nodes"]) == 1
    assert _UTC_RE.match(st1["manual_overrides"][0][0]) is not None
    json.dumps(st1, allow_nan=False)

    st2 = server.intervene_node(
        0,
        "revert_override",
        payload={
            "category": "Business Policy",
            "reason": "Reverting temporary pruning action",
        },
        strict_audit=True,
    )
    assert len(st2["tree"]["nodes"]) == orig_nodes
    assert len(st2["manual_overrides"]) == 2
    assert st2["manual_overrides"][1][2] == "revert_override"
    json.dumps(st2, allow_nan=False)


# ---------------------------------------------------------------------------
# EXT-10: MCP partition(scheme="cv", k=...) + 4 read tools + registry sync
# ---------------------------------------------------------------------------


def test_ext10_mcp_cv_partition_and_four_read_tools(
    mcp_env: dict[str, Path],
) -> None:
    _prepare_partitioned(mcp_env["data"], scheme="cv", k=3)
    st = server.train(engine="CRT", max_depth=3, min_child_size=10)
    assert st["validation_scheme"] == "cv"
    assert st["cv_k"] == 3

    server.evaluate_oos(n_groups=5)
    cv_report = server.get_cv_report()
    assert cv_report is not None
    assert cv_report["scheme"] == "cv"
    assert cv_report["k"] == 3
    json.dumps(cv_report, allow_nan=False)

    rules_md = server.get_rules(format="markdown")
    rules_sql = server.get_rules(format="sql")
    assert isinstance(rules_md, str) and "TreeGov" in rules_md
    assert isinstance(rules_sql, str) and "SELECT" in rules_sql
    json.dumps({"md": rules_md, "sql": rules_sql}, allow_nan=False)

    summary = server.get_summary()
    assert summary is not None
    assert summary["partition"]["scheme"] == "cv"
    json.dumps(summary, allow_nan=False)

    cases_p1 = server.get_node_cases(node_id=0, partition="train", n_rows=10, offset=0)
    cases_p2 = server.get_node_cases(node_id=0, partition="train", n_rows=10, offset=10)
    assert len(cases_p1["rows"]) == 10
    assert len(cases_p2["rows"]) == 10
    assert cases_p1["rows"] != cases_p2["rows"]
    json.dumps({"p1": cases_p1, "p2": cases_p2}, allow_nan=False)


def test_ext10_registry_sync_between_tools_and_server() -> None:
    registered = set(server.app._tool_manager._tools.keys())
    assert len(TOOLS) == 45
    assert len(registered) == 45
    assert "reset_session" in registered
    assert "export_model_json" in registered
    assert "export_model_xml" in registered
    assert "list_engines" in registered
    assert "grow_and_prune" in registered
    assert "describe_all_variables" in registered
    assert "export_univariate_features" in registered
    assert "run_univariate_study" in registered
    assert "get_univariate_bins_table" in registered
    assert "get_univariate_rules_bundle" in registered
    validate_registry_sync(registered)

    # Every descriptor in TOOLS maps to an actual Session attribute.
    for tool in TOOLS:
        assert hasattr(Session, tool.method_name)

    with pytest.raises(ValueError, match="tool registry mismatch"):
        validate_registry_sync(registered - {"get_summary"})
