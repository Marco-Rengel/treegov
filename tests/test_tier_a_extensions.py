"""Additive unit and integration tests for Backend Tier A extensions (EXT-01..05, EXT-07..09)."""

from __future__ import annotations

import json
import logging
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from treegov.core.chaid_engine import MAX_INTERVALS, ChaidEngine
from treegov.core.crt_engine import CrtEngine
from treegov.core.exporters import (
    export_model_json,
    export_model_xml,
    export_to_markdown,
    export_to_python,
    export_to_sql,
)
from treegov.core.scoring import ChampionChallengerResult
from treegov.core.session_state import Session
from treegov.core.types import PredictorType, TargetType

_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def _quiet_logger() -> logging.Logger:
    log = logging.getLogger("treegov.test.tier_a")
    log.handlers.clear()
    log.addHandler(logging.NullHandler())
    log.propagate = False
    return log


def _make_binary_csv(tmp_path: Path, name: str = "binary.csv", n: int = 240) -> Path:
    rng = np.random.default_rng(123)
    age = rng.integers(20, 70, size=n)
    income = rng.normal(50_000, 12_000, size=n).round(2)
    segment = rng.choice(["A", "B", "C"], size=n)
    prob = np.where((age >= 45) | (segment == "C"), 0.72, 0.18)
    target = (rng.random(n) < prob).astype(int)
    df = pd.DataFrame(
        {
            "age": age,
            "income": income,
            "segment": segment,
            "target": target,
        }
    )
    path = tmp_path / name
    df.to_csv(path, index=False)
    return path


def _make_ecl_csv(tmp_path: Path, name: str = "ecl.csv") -> Path:
    df = pd.DataFrame(
        {
            "exposure_id": [f"EXP_{i:03d}" for i in range(40)],
            "ead": [1000.0 + 25.0 * i for i in range(40)],
            "lgd": [0.45] * 40,
            "days_past_due": [[0, 45, 95, 10][i % 4] for i in range(40)],
            "pd_initial": [0.02] * 40,
            "pd_current": [0.02 + 0.01 * (i % 5) for i in range(40)],
            "pd_lifetime": [0.10 + 0.04 * (i % 5) for i in range(40)],
        }
    )
    path = tmp_path / name
    df.to_csv(path, index=False)
    return path


def _trained_session(
    tmp_path: Path,
    *,
    engine: str | object = "CRT",
    apply_jeffreys: bool = True,
    pd_floor: float | None = 0.0005,
    engine_params: dict | None = None,
    intervals: dict | None = None,
    with_oot: bool = False,
) -> tuple[Session, Path]:
    csv_path = _make_binary_csv(tmp_path)
    session = Session(logger=_quiet_logger())
    session.load_dataset(str(csv_path))
    session.fix_spec(
        target="target",
        spec={
            "age": PredictorType.CONTINUOUS,
            "income": PredictorType.CONTINUOUS,
            "segment": PredictorType.NOMINAL,
        },
        target_class=1,
        class_labels={0: "Non-event", 1: "Event"},
        intervals=intervals,
    )
    session.partition(train_frac=0.7, seed=42)
    session.train(
        engine,
        target_type=TargetType.BINARY,
        max_depth=3,
        min_child_size=10,
        pd_floor=pd_floor,
        apply_jeffreys=apply_jeffreys,
        engine_params=engine_params,
    )
    if with_oot:
        oot_path = _make_binary_csv(tmp_path, name="oot.csv", n=100)
        session.load_oot(str(oot_path))
    return session, csv_path


# ---------------------------------------------------------------------------
# EXT-01: Session.get_tree_sample_stats
# ---------------------------------------------------------------------------


def test_ext01_get_tree_sample_stats_train_oos_oot(tmp_path: Path) -> None:
    session, _ = _trained_session(tmp_path, with_oot=True)
    tree = session.active_tree
    assert tree is not None

    train_stats = session.get_tree_sample_stats("train")
    assert set(train_stats.keys()) == {nd.node_id for nd in tree.nodes}
    root_train = train_stats[tree.root_id]
    assert root_train["n"] == tree.nodes[tree.root_id].n
    assert root_train["pct_total"] == pytest.approx(1.0)
    assert root_train["n_events"] == tree.nodes[tree.root_id].n_events
    assert root_train["w_events"] == tree.nodes[tree.root_id].w_events
    assert sum(root_train["event_rates"]) == pytest.approx(1.0)
    assert root_train["predicted_class"] in tree.class_labels

    for nd in tree.nodes:
        assert train_stats[nd.node_id]["n"] == nd.n
        assert train_stats[nd.node_id]["n_events"] == nd.n_events

    oos_stats = session.get_tree_sample_stats("oos")
    assert oos_stats[tree.root_id]["n"] == len(session.state.test_idx or ())
    leaf_sum_oos = sum(
        oos_stats[nd.node_id]["n"] for nd in tree.nodes if nd.is_leaf
    )
    assert leaf_sum_oos == oos_stats[tree.root_id]["n"]

    oot_stats = session.get_tree_sample_stats("oot")
    assert oot_stats[tree.root_id]["n"] == session.state.n_oot


def test_ext01_get_tree_sample_stats_rejects_invalid_and_missing_partition(
    tmp_path: Path,
) -> None:
    session, _ = _trained_session(tmp_path, with_oot=False)

    with pytest.raises(ValueError, match="invalid partition"):
        session.get_tree_sample_stats("validation")

    with pytest.raises(RuntimeError, match="no cached data"):
        session.get_tree_sample_stats("oot")

    empty = Session(logger=_quiet_logger())
    with pytest.raises(ValueError, match="requires a trained model"):
        empty.get_tree_sample_stats("oos")


# ---------------------------------------------------------------------------
# EXT-02: Session.train(..., engine_params=None)
# ---------------------------------------------------------------------------


def test_ext02_engine_params_passthrough_and_fingerprint(tmp_path: Path) -> None:
    s_default, _ = _trained_session(tmp_path, engine="CHAID")
    s_none, _ = _trained_session(tmp_path, engine="CHAID", engine_params=None)
    s_empty, _ = _trained_session(tmp_path, engine="CHAID", engine_params={})
    s_custom, _ = _trained_session(
        tmp_path,
        engine="CHAID",
        engine_params={"alpha_merge": 0.01, "alpha_split": 0.01},
    )

    assert s_default.active_tree is not None
    assert s_none.active_tree is not None
    assert s_empty.active_tree is not None
    assert s_custom.active_tree is not None

    assert (
        s_default.active_tree.params_fingerprint
        == s_none.active_tree.params_fingerprint
        == s_empty.active_tree.params_fingerprint
    )
    assert (
        s_custom.active_tree.params_fingerprint
        != s_default.active_tree.params_fingerprint
    )

    s_crt_inst, _ = _trained_session(
        tmp_path,
        engine=CrtEngine(),
        engine_params={"min_impurity_decrease": 0.005, "max_surrogates": 1},
    )
    s_crt_default, _ = _trained_session(tmp_path, engine=CrtEngine())
    assert s_crt_inst.active_tree is not None
    assert s_crt_default.active_tree is not None
    assert (
        s_crt_inst.active_tree.params_fingerprint
        != s_crt_default.active_tree.params_fingerprint
    )


def test_ext02_engine_params_rejects_unknown_keys_and_bad_types(
    tmp_path: Path,
) -> None:
    csv_path = _make_binary_csv(tmp_path)
    session = Session(logger=_quiet_logger())
    session.load_dataset(str(csv_path))
    session.fix_spec(
        target="target",
        target_class=1,
        class_labels={0: "Non-event", 1: "Event"},
    )
    session.partition(train_frac=0.7, seed=42)

    with pytest.raises(ValueError, match="unknown engine_params"):
        session.train("CRT", engine_params={"nonexistent_knob": 123})

    with pytest.raises(ValueError, match="unknown engine_params"):
        session.train(CrtEngine(), engine_params={"alpha_merge": 0.05})

    with pytest.raises(TypeError, match="engine_params must be a Mapping"):
        session.train("CRT", engine_params=["bad"])  # type: ignore[arg-type]

    assert session.state.state.name == "PARTITIONED"


# ---------------------------------------------------------------------------
# EXT-03: Session.fix_spec(..., intervals=None) + ChaidEngine opt-in
# ---------------------------------------------------------------------------


def test_ext03_custom_intervals_chaid_opt_in_and_reproducibility(
    tmp_path: Path,
) -> None:
    cuts = [30.0, 45.0, 60.0]
    s_custom_1, _ = _trained_session(
        tmp_path, engine="CHAID", intervals={"age": cuts}
    )
    s_custom_2, _ = _trained_session(
        tmp_path, engine="CHAID", intervals={"age": cuts}
    )
    s_default, _ = _trained_session(tmp_path, engine="CHAID", intervals=None)

    assert s_custom_1.active_tree is not None
    assert s_custom_2.active_tree is not None
    assert s_default.active_tree is not None

    assert (
        s_custom_1.active_tree.params_fingerprint
        == s_custom_2.active_tree.params_fingerprint
    )
    assert (
        s_custom_1.active_tree.params_fingerprint
        != s_default.active_tree.params_fingerprint
    )

    age_splits = [
        nd.split
        for nd in s_custom_1.active_tree.nodes
        if nd.split is not None and nd.split.predictor == "age"
    ]
    assert age_splits, "Expected CHAID tree to split on 'age'"
    for split in age_splits:
        assert split.bin_edges == tuple(cuts)


def test_ext03_custom_intervals_validation_rejects_invalid_inputs(
    tmp_path: Path,
) -> None:
    csv_path = _make_binary_csv(tmp_path)
    spec = {
        "age": PredictorType.CONTINUOUS,
        "segment": PredictorType.NOMINAL,
    }

    bad_cases = [
        ({"age": []}, ValueError),
        ({"age": [40.0, 40.0]}, ValueError),
        ({"age": [50.0, 30.0]}, ValueError),
        ({"age": [float("nan"), 40.0]}, ValueError),
        ({"age": [20.0, float("inf")]}, ValueError),
        ({"age": [float(i) for i in range(MAX_INTERVALS)]}, ValueError),
        ({"segment": [1.0, 2.0]}, ValueError),
        ({"missing_col": [10.0]}, ValueError),
    ]
    for bad_intervals, exc_type in bad_cases:
        session = Session(logger=_quiet_logger())
        session.load_dataset(str(csv_path))
        with pytest.raises(exc_type):
            session.fix_spec(
                target="target",
                spec=spec,
                target_class=1,
                class_labels={0: "Non-event", 1: "Event"},
                intervals=bad_intervals,
            )
        assert session.state.state.name == "DATA_LOADED"

    with pytest.raises(ValueError, match="strictly increasing"):
        ChaidEngine(custom_intervals={"age": [30.0, 20.0]})


# ---------------------------------------------------------------------------
# EXT-04: Session.get_node_cases pagination & disjoint multi-node
# ---------------------------------------------------------------------------


def test_ext04_get_node_cases_pagination_and_disjoint_node_ids(
    tmp_path: Path,
) -> None:
    session, _ = _trained_session(tmp_path)
    tree = session.active_tree
    assert tree is not None

    full = session.get_node_cases(tree.root_id, partition="train", n_rows=1000)
    assert set(full.keys()) == {"columns", "rows", "n_total", "truncated"}
    page1 = session.get_node_cases(
        tree.root_id, partition="train", n_rows=10, offset=0
    )
    page2 = session.get_node_cases(
        tree.root_id, partition="train", n_rows=10, offset=10
    )
    assert page1["rows"] == full["rows"][:10]
    assert page2["rows"] == full["rows"][10:20]
    assert page1["truncated"] is True

    tail = session.get_node_cases(
        tree.root_id, partition="train", n_rows=50, offset=full["n_total"] - 5
    )
    assert len(tail["rows"]) == 5
    assert tail["truncated"] is False

    leaves = [nd.node_id for nd in tree.nodes if nd.is_leaf]
    assert len(leaves) >= 2
    pair = leaves[:2]
    c0 = session.get_node_cases(pair[0], partition="train", n_rows=1000)
    c1 = session.get_node_cases(pair[1], partition="train", n_rows=1000)
    merged = session.get_node_cases(
        node_ids=pair, partition="train", n_rows=1000
    )
    assert merged["n_total"] == c0["n_total"] + c1["n_total"]
    assert len(merged["rows"]) == merged["n_total"]


def test_ext04_get_node_cases_rejects_bad_offset_and_overlapping_nodes(
    tmp_path: Path,
) -> None:
    session, _ = _trained_session(tmp_path)
    tree = session.active_tree
    assert tree is not None
    child_id = tree.nodes[tree.root_id].child_ids[0]

    with pytest.raises(ValueError, match="offset"):
        session.get_node_cases(tree.root_id, offset=-1)

    with pytest.raises(ValueError, match="not both"):
        session.get_node_cases(tree.root_id, node_ids=[child_id])

    with pytest.raises(ValueError, match="requires node_id or node_ids"):
        session.get_node_cases()

    with pytest.raises(ValueError, match="pairwise disjoint"):
        session.get_node_cases(node_ids=[tree.root_id, child_id])

    with pytest.raises(ValueError, match="pairwise disjoint"):
        session.get_node_cases(node_ids=[child_id, child_id])


# ---------------------------------------------------------------------------
# EXT-05: export_model_json / export_model_xml & governance_context opt-in
# ---------------------------------------------------------------------------


def test_ext05_json_xml_exports_and_opt_in_governance_context(
    tmp_path: Path,
) -> None:
    session, _ = _trained_session(tmp_path)
    tree = session.active_tree
    assert tree is not None
    assert session._imputer is not None

    # Default governance_context=None must match legacy exports bit-for-bit.
    assert session.export_to_sql() == export_to_sql(tree, session._imputer.spec)
    assert session.export_to_python() == export_to_python(
        tree, session._imputer.spec
    )
    assert session.export_to_markdown() == export_to_markdown(tree)

    ctx = {"governance_mode": "BANKING", "reviewed_by": "MRM-Team"}
    sql_gov = session.export_to_sql(governance_context=ctx)
    py_gov = session.export_to_python(governance_context=ctx)
    md_gov = session.export_to_markdown(governance_context=ctx)
    assert sql_gov is not None and "-- Governance governance_mode: BANKING" in sql_gov
    assert py_gov is not None and "# Governance reviewed_by: MRM-Team" in py_gov
    assert md_gov is not None and "**Governance governance_mode:** BANKING" in md_gov

    json_str = session.export_model_json()
    assert json_str is not None
    parsed = json.loads(json_str)
    assert parsed["params_fingerprint"] == tree.params_fingerprint
    assert parsed["method"] == tree.method
    assert parsed["governance"]["governance_mode"] == "BANKING"
    assert len(parsed["nodes"]) == len(tree.nodes)
    assert json.dumps(parsed, allow_nan=False)

    xml_str = session.export_model_xml(
        governance_context={"note": "A < B & C > D"}
    )
    assert xml_str is not None
    assert "<?xml" in xml_str
    root_el = ET.fromstring(xml_str)
    assert root_el.tag == "TreeGovModel"
    assert root_el.attrib["params_fingerprint"] == tree.params_fingerprint
    node_els = root_el.findall("./Nodes/Node")
    assert len(node_els) == len(tree.nodes)
    gov_entries = {
        el.attrib["key"]: el.text for el in root_el.findall("./Governance/Entry")
    }
    assert gov_entries["governance_mode"] == "BANKING"
    assert gov_entries["note"] == "A < B & C > D"

    # Direct exporter helpers also work standalone.
    assert json.loads(export_model_json(tree))["root_id"] == tree.root_id
    assert ET.fromstring(export_model_xml(tree)).tag == "TreeGovModel"


# ---------------------------------------------------------------------------
# EXT-07: BANKING-only guard in Session.calculate_ecl
# ---------------------------------------------------------------------------


def test_ext07_calculate_ecl_requires_banking_mode(tmp_path: Path) -> None:
    ecl_csv = _make_ecl_csv(tmp_path)

    s_banking, _ = _trained_session(
        tmp_path, apply_jeffreys=True, pd_floor=0.0005
    )
    res = s_banking.calculate_ecl(str(ecl_csv))
    assert res["total_ecl_staged"] > 0

    s_research, _ = _trained_session(
        tmp_path, apply_jeffreys=False, pd_floor=None
    )
    with pytest.raises(ValueError, match="ECL_REQUIRES_BANKING"):
        s_research.calculate_ecl(str(ecl_csv))

    s_custom, _ = _trained_session(
        tmp_path, apply_jeffreys=True, pd_floor=0.0003
    )
    with pytest.raises(ValueError, match="ECL_REQUIRES_BANKING"):
        s_custom.calculate_ecl(str(ecl_csv))


# ---------------------------------------------------------------------------
# EXT-08: UTC timestamp, strict_audit, and revert_override
# ---------------------------------------------------------------------------


def test_ext08_intervene_node_utc_strict_audit_and_revert(
    tmp_path: Path,
) -> None:
    session, _ = _trained_session(tmp_path)
    tree0 = session.active_tree
    assert tree0 is not None
    orig_nodes = len(tree0.nodes)
    assert orig_nodes > 1

    # Strict audit in BANKING rejects missing category or short justification.
    with pytest.raises(ValueError, match="non-empty category"):
        session.intervene_node(0, "prune_branch", strict_audit=True)
    with pytest.raises(ValueError, match="at least 10"):
        session.intervene_node(
            0,
            "prune_branch",
            payload={"category": "MRM_POLICY", "reason": "too short"},
            strict_audit=True,
        )
    assert len(session.state.manual_overrides) == 0

    # Valid BANKING strict audit succeeds with ISO-8601 UTC timestamp.
    st1 = session.intervene_node(
        0,
        "prune_branch",
        payload={"category": "MRM_POLICY", "reason": "Pruning unstable split"},
        strict_audit=True,
    )
    assert st1.tree is not None and len(st1.tree.nodes) == 1
    assert len(st1.manual_overrides) == 1
    entry1 = st1.manual_overrides[0]
    assert len(entry1) == 6
    assert _UTC_RE.match(entry1[0]) is not None
    assert entry1[2] == "prune_branch"

    # Revert override restores prior tree structure while keeping append-only log.
    st2 = session.intervene_node(
        0,
        "revert_override",
        payload={
            "category": "MRM_POLICY",
            "reason": "Restoring validated model structure",
        },
        strict_audit=True,
    )
    assert st2.tree is not None
    assert len(st2.tree.nodes) == orig_nodes
    assert len(st2.manual_overrides) == 2
    entry2 = st2.manual_overrides[1]
    assert len(entry2) == 6
    assert _UTC_RE.match(entry2[0]) is not None
    assert entry2[2] == "revert_override"
    assert entry2[4] == entry1[5]
    assert entry2[5] == st2.tree.params_fingerprint

    # Reverting with empty history fails cleanly.
    with pytest.raises(ValueError, match="no manual override available"):
        session.intervene_node(
            0,
            "revert_override",
            payload={
                "category": "MRM_POLICY",
                "reason": "Attempting revert on empty history",
            },
        )


def test_ext08_strict_audit_allows_research_without_reason(
    tmp_path: Path,
) -> None:
    session, _ = _trained_session(
        tmp_path, apply_jeffreys=False, pd_floor=None
    )
    st = session.intervene_node(0, "prune_branch", strict_audit=True)
    assert len(st.manual_overrides) == 1
    assert _UTC_RE.match(st.manual_overrides[0][0]) is not None


# ---------------------------------------------------------------------------
# EXT-09: ChampionChallengerResult governance modes
# ---------------------------------------------------------------------------


def test_ext09_champion_challenger_governance_modes(tmp_path: Path) -> None:
    # Default fields preserve backward-compatible dataclass construction.
    stub = ChampionChallengerResult(
        champion_fingerprint="fp1",
        challenger_fingerprint="fp2",
        n_total=10,
        n_common_routed=10,
        champion_coverage=1.0,
        challenger_coverage=1.0,
        metrics=(),
    )
    assert stub.champion_governance_mode == ""
    assert stub.challenger_governance_mode == ""

    session, csv_path = _trained_session(
        tmp_path, apply_jeffreys=True, pd_floor=0.0005
    )
    same_mode = session.compare_champion_challenger(
        str(csv_path), challenger_engine="CHAID"
    )
    assert same_mode["champion_governance_mode"] == "BANKING"
    assert same_mode["challenger_governance_mode"] == "BANKING"

    mixed_mode = session.compare_champion_challenger(
        str(csv_path),
        challenger_engine="CHAID",
        challenger_params={"apply_jeffreys": False, "pd_floor": None},
    )
    assert mixed_mode["champion_governance_mode"] == "BANKING"
    assert mixed_mode["challenger_governance_mode"] == "RESEARCH"
