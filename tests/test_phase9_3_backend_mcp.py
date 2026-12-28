"""Phase 9.3A backend unit tests with hand-verified mathematical oracles.

Covers:
  - DEC-66: Declarative extensible engine descriptor registry
            (treegov/core/engine_registry.py + Session helpers).
  - DEC-67: Stopping rule min_parent_size, CHAID Likelihood Ratio G^2,
            Kass (1980 section 3.4) allow_split_merged, configurable
            bonferroni_adjust, and C&RT Twoing / Ordered Twoing criteria.
  - DEC-70: Weighted surrogate agreement (Breiman et al. 1984 section 5.3)
            and opt-in weighted mass stratification (stratify_by="weight")
            with weight_balance diagnostics.
"""

from __future__ import annotations

import json
import logging
import math
from dataclasses import FrozenInstanceError
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.stats import chi2 as scipy_chi2

from treegov.core.chaid_engine import ChaidEngine
from treegov.core.crt_engine import CrtEngine
from treegov.core.engine_registry import (
    EngineDescriptor,
    EngineParameterSpec,
    EngineRegistry,
    descriptor_to_dict,
    get_engine_descriptor,
    instantiate_engine,
    list_engine_descriptors,
    register_engine,
    unregister_engine,
    validate_engine_params,
)
from treegov.core.pruning import AutoPruneResult, PruneRiskStep, Pruner
from treegov.core.quest_engine import QuestEngine
from treegov.core.reporting import (
    build_classification_matrix,
    build_classification_matrix_multiclass,
)
from treegov.core.session_state import FlowState, Session
from treegov.core.splitting import stratified_kfold, stratified_split
from treegov.core.statistics import likelihood_ratio_g2, pearson_chi2
from treegov.core.tree_builder import (
    TreeBuilder,
    compute_altered_priors,
    predict_node_class,
)
from treegov.core.types import PredictorType, SplitConfig, TargetType
from treegov.mcp import server as mcp_server
from treegov.mcp.tools import TOOLS, validate_registry_sync


def _quiet_logger(name: str = "test.phase9_3a") -> logging.Logger:
    log = logging.getLogger(name)
    log.handlers = [logging.NullHandler()]
    log.propagate = False
    return log


def _write_binary_csv(
    tmp_path: Path,
    *,
    n: int = 240,
    with_weights: bool = False,
    extreme_weights: bool = False,
    filename: str = "data.csv",
) -> Path:
    rng = np.random.default_rng(2026)
    x1 = rng.normal(0.0, 1.0, size=n)
    x2 = rng.choice(["A", "B", "C", "D"], size=n)
    x3 = x1 + rng.normal(0.0, 0.25, size=n)
    logits = 1.6 * x1 + np.where(x2 == "A", 1.2, np.where(x2 == "D", -1.2, 0.0))
    probs = 1.0 / (1.0 + np.exp(-logits))
    y = (rng.random(n) < probs).astype(int)
    data: dict[str, object] = {"x1": x1, "x2": x2, "x3": x3, "target": y}
    if with_weights:
        if extreme_weights:
            # 10:1 heterogeneous weights across observations within each class.
            w = np.where(np.arange(n) % 10 == 0, 10.0, 1.0)
        else:
            w = rng.uniform(0.5, 3.5, size=n)
        data["w"] = w
    path = tmp_path / filename
    pd.DataFrame(data).to_csv(path, index=False)
    return path


# ===========================================================================
# DEC-66: Declarative Extensible Engine Descriptor Registry
# ===========================================================================


class TestDec66EngineRegistry:
    """Verify DEC-66 declarative registry, validation, instantiation, and extensibility."""

    def test_four_builtin_engines_registered_with_real_capabilities(self) -> None:
        descriptors = list_engine_descriptors()
        ids = [d.engine_id for d in descriptors]
        assert ids == ["CHAID", "CHAID_EXHAUSTIVE", "CRT", "QUEST"]

        chaid = get_engine_descriptor("CHAID")
        assert chaid.display_name == "CHAID"
        assert chaid.family == "chi_square"
        assert chaid.supports_pruning is False
        assert chaid.supports_surrogates is False
        assert chaid.supports_costs is True
        assert chaid.supports_cost_sensitive_growth is False
        assert chaid.supports_priors is False
        assert chaid.supports_intervals is True
        assert chaid.supports_interactive_split is True
        assert chaid.supported_target_types == ("BINARY", "CATEGORICAL", "CONTINUOUS")
        assert chaid.advanced_tabs == ("stopping", "chaid", "costs")
        assert {p.name for p in chaid.parameters} == {
            "alpha_merge",
            "alpha_split",
            "chi2_method",
            "allow_split_merged",
            "bonferroni_adjust",
        }
        assert len(chaid.citations) >= 3

        chaid_ex = get_engine_descriptor("CHAID_EXHAUSTIVE")
        assert chaid_ex.display_name == "Exhaustive CHAID"
        assert dict(chaid_ex.base_kwargs) == {"exhaustive": True}
        assert "allow_split_merged" not in {p.name for p in chaid_ex.parameters}
        assert chaid_ex.supports_intervals is True

        crt = get_engine_descriptor("CRT")
        assert crt.display_name == "C&RT"
        assert crt.family == "impurity"
        assert crt.supports_pruning is True
        assert crt.supports_surrogates is True
        assert crt.supports_costs is True
        assert crt.supports_cost_sensitive_growth is True
        assert crt.supports_priors is True
        assert crt.supports_intervals is False
        assert crt.advanced_tabs == ("stopping", "crt", "pruning", "priors", "costs")
        assert {p.name for p in crt.parameters} == {
            "criterion",
            "min_impurity_decrease",
            "max_exhaustive_cardinality",
            "max_surrogates",
        }

        quest = get_engine_descriptor("QUEST")
        assert quest.display_name == "QUEST"
        assert quest.family == "unbiased_statistical"
        assert quest.supports_pruning is True
        assert quest.supports_surrogates is False
        assert quest.supports_cost_sensitive_growth is True
        assert quest.supports_priors is True
        assert quest.supports_intervals is False
        assert quest.supported_target_types == ("BINARY", "CATEGORICAL")
        assert quest.advanced_tabs == ("stopping", "quest", "pruning", "priors", "costs")

    def test_descriptors_and_parameter_specs_are_frozen_and_slotted(self) -> None:
        crt = get_engine_descriptor("CRT")
        assert hasattr(EngineDescriptor, "__slots__")
        assert hasattr(EngineParameterSpec, "__slots__")
        with pytest.raises(FrozenInstanceError):
            crt.supports_pruning = False  # type: ignore[misc]
        with pytest.raises(FrozenInstanceError):
            crt.parameters[0].default = "twoing"  # type: ignore[misc]

        # Structural validation guards in __post_init__
        with pytest.raises(ValueError, match="non-empty choices"):
            EngineParameterSpec(name="mode", param_type="enum", default="a")
        with pytest.raises(ValueError, match="trimmed uppercase"):
            EngineDescriptor(
                engine_id="lowercase_id",
                display_name="Lower",
                family="specialized",
                engine_cls_name="LowerEngine",
            )

    def test_validate_and_instantiate_engines_both_calling_conventions(self) -> None:
        norm = validate_engine_params(
            "CHAID",
            {
                "alpha_merge": 0.01,
                "chi2_method": "likelihood_ratio",
                "allow_split_merged": True,
                "bonferroni_adjust": False,
            },
        )
        assert norm == {
            "alpha_merge": 0.01,
            "chi2_method": "likelihood_ratio",
            "allow_split_merged": True,
            "bonferroni_adjust": False,
        }

        eng_kw = instantiate_engine("CRT", criterion="twoing", max_surrogates=2)
        assert isinstance(eng_kw, CrtEngine)
        assert eng_kw.criterion == "twoing"
        assert eng_kw.max_surrogates == 2

        eng_map = instantiate_engine(
            "CHAID_EXHAUSTIVE",
            {"chi2_method": "likelihood_ratio"},
            custom_intervals={"x1": (0.0, 1.0)},
        )
        assert isinstance(eng_map, ChaidEngine)
        assert eng_map.exhaustive is True
        assert eng_map.chi2_method == "likelihood_ratio"
        assert getattr(eng_map, "custom_intervals") == (("x1", (0.0, 1.0)),)

        eng_q = instantiate_engine("QUEST", alpha=0.01, bonferroni_family=1)
        assert isinstance(eng_q, QuestEngine)
        assert eng_q.alpha == 0.01
        assert eng_q.bonferroni_family == 1

        # Reject invalid parameters fail-fast
        with pytest.raises(ValueError, match="unknown engine_params"):
            validate_engine_params("CHAID_EXHAUSTIVE", {"allow_split_merged": True})
        with pytest.raises(ValueError, match="requires exhaustive=True"):
            validate_engine_params("CHAID_EXHAUSTIVE", {"exhaustive": False})
        with pytest.raises(ValueError, match="must be >"):
            validate_engine_params("CHAID", {"alpha_merge": 0.0})
        with pytest.raises(ValueError, match="must be one of"):
            validate_engine_params("CRT", {"criterion": "entropy"})
        with pytest.raises(ValueError, match="must be an integer"):
            validate_engine_params("CRT", {"max_surrogates": True})
        with pytest.raises(TypeError, match="must be a Mapping"):
            validate_engine_params("CRT", ["invalid"])  # type: ignore[arg-type]

    def test_descriptor_to_dict_json_safe_and_session_helpers(self) -> None:
        session = Session(logger=_quiet_logger())
        engines = session.list_engines()
        assert [e["engine_id"] for e in engines] == [
            "CHAID",
            "CHAID_EXHAUSTIVE",
            "CRT",
            "QUEST",
        ]
        # Strict allow_nan=False serialization round-trip
        blob = json.dumps(engines, allow_nan=False)
        parsed = json.loads(blob)
        assert len(parsed) == 4

        crt_dict = session.get_engine_descriptor("CRT")
        assert crt_dict == descriptor_to_dict(get_engine_descriptor("CRT"))
        assert crt_dict["supports_pruning"] is True
        assert crt_dict["supports_surrogates"] is True
        assert json.loads(json.dumps(crt_dict, allow_nan=False)) == crt_dict

    def test_extensibility_isolated_registry_and_end_to_end_mock_engine(
        self, tmp_path: Path
    ) -> None:
        class MedianSplitWhiteBoxEngine:
            """Minimal white-box test engine splitting first continuous predictor at median."""

            engine_id = "MEDIAN_WB"

            def __init__(self, *, quantile: float = 0.5) -> None:
                self.quantile = float(quantile)

            def best_split(
                self,
                X: pd.DataFrame,
                y: pd.Series,
                spec: dict[str, PredictorType],
                *,
                target_type: TargetType,
                weights: np.ndarray | None = None,
            ) -> SplitConfig | None:
                del y, target_type, weights
                for col, ptype in spec.items():
                    if ptype == PredictorType.CONTINUOUS:
                        vals = X[col].to_numpy(dtype=float)
                        thr = float(np.quantile(vals, self.quantile))
                        n_l = int((vals <= thr).sum())
                        n_r = int((vals > thr).sum())
                        if n_l > 0 and n_r > 0:
                            return SplitConfig(
                                predictor=col,
                                method=self.engine_id,  # type: ignore[arg-type]
                                statistic=0.1,
                                statistic_name="gini_gain",
                                df=(),
                                parent_n=len(vals),
                                child_ns=(n_l, n_r),
                                threshold=thr,
                                impurity_gain=0.1,
                            )
                return None

        mock_desc = EngineDescriptor(
            engine_id="MEDIAN_WB",
            display_name="Median White-Box",
            family="specialized",
            engine_cls_name="MedianSplitWhiteBoxEngine",
            supports_pruning=False,
            supports_surrogates=False,
            supports_costs=True,
            supports_cost_sensitive_growth=False,
            supports_priors=False,
            supports_intervals=False,
            advanced_tabs=("stopping", "engine", "costs"),
            parameters=(
                EngineParameterSpec(
                    name="quantile",
                    param_type="float",
                    default=0.5,
                    min_value=0.1,
                    max_value=0.9,
                    ui_group="engine",
                    description="Split quantile for continuous predictors.",
                ),
            ),
            citations=("Synthetic white-box extensibility test.",),
        )

        # 1. Isolated registry test (zero global side effects)
        isolated = EngineRegistry(include_builtins=True, sync_types=False)
        isolated.register(mock_desc, MedianSplitWhiteBoxEngine)
        assert isolated.has("MEDIAN_WB")
        assert not Session(logger=_quiet_logger()).list_engines() == []
        with pytest.raises(ValueError, match="already registered"):
            isolated.register(mock_desc, MedianSplitWhiteBoxEngine, overwrite=False)
        isolated.register(mock_desc, MedianSplitWhiteBoxEngine, overwrite=True)
        inst = isolated.instantiate("MEDIAN_WB", quantile=0.4)
        assert isinstance(inst, MedianSplitWhiteBoxEngine)
        assert inst.quantile == 0.4
        with pytest.raises(ValueError, match="must be <= 0.9"):
            isolated.validate_params("MEDIAN_WB", {"quantile": 0.95})

        # 2. End-to-end global registration -> Session.train -> exporters -> cleanup
        csv_path = _write_binary_csv(tmp_path, n=120, filename="mock_eng.csv")
        register_engine(mock_desc, MedianSplitWhiteBoxEngine)
        try:
            sess = Session(logger=_quiet_logger())
            assert "MEDIAN_WB" in [e["engine_id"] for e in sess.list_engines()]
            sess.load_dataset(str(csv_path))
            sess.fix_spec(
                target="target",
                target_class=1,
                class_labels={0: "NonEvent", 1: "Event"},
            )
            sess.partition(train_frac=0.7, seed=42)
            sess.train(
                "MEDIAN_WB",
                max_depth=2,
                min_child_size=5,
                engine_params={"quantile": 0.5},
            )
            assert sess.active_tree is not None
            assert sess.active_tree.method == "MEDIAN_WB"
            assert len(sess.active_tree.nodes) >= 3
            sql = sess.export_to_sql()
            py_code = sess.export_to_python()
            md = sess.export_to_markdown()
            assert sql is not None and "CASE" in sql
            assert py_code is not None and "def predict(" in py_code
            assert md is not None and "MEDIAN_WB" in md
        finally:
            unregister_engine("MEDIAN_WB")


# ===========================================================================
# DEC-67: min_parent_size, CHAID G^2 / allow_split_merged / bonferroni_adjust,
#         and C&RT Twoing / Ordered Twoing
# ===========================================================================


class TestDec67StoppingAndCriteria:
    """Verify DEC-67 statistical formulas against hand-verified mathematical oracles."""

    def test_likelihood_ratio_g2_hand_verified_oracles(self) -> None:
        # Oracle 1: 2x2 table [[30, 10], [10, 30]], E = [[20, 20], [20, 20]]
        # G^2 = 2 * (30*ln(30/20) + 10*ln(10/20) + 10*ln(10/20) + 30*ln(30/20))
        #     = 120*ln(1.5) + 40*ln(0.5)
        table = np.array([[30.0, 10.0], [10.0, 30.0]])
        expected = np.array([[20.0, 20.0], [20.0, 20.0]])
        oracle_g2 = 2.0 * (
            30.0 * math.log(1.5)
            + 10.0 * math.log(0.5)
            + 10.0 * math.log(0.5)
            + 30.0 * math.log(1.5)
        )
        oracle_p = float(scipy_chi2.sf(oracle_g2, 1))

        res_table = likelihood_ratio_g2(table)
        res_pair = likelihood_ratio_g2(table, expected)
        assert res_table.df == (1,)
        assert math.isclose(res_table.statistic, oracle_g2, abs_tol=1e-12)
        assert math.isclose(res_table.p_value, oracle_p, abs_tol=1e-12)
        assert math.isclose(res_pair.statistic, oracle_g2, abs_tol=1e-12)
        assert math.isclose(res_pair.p_value, oracle_p, abs_tol=1e-12)

        # Oracle 2: Exact zero cell [[0, 20], [20, 20]]
        # Row totals = [20, 40], Col totals = [20, 40], N = 60
        # E = [[20/3, 40/3], [40/3, 80/3]]
        # G^2 = 2 * (0 + 20*ln(1.5) + 20*ln(1.5) + 20*ln(0.75)) = 40 * ln(27/16)
        zero_table = np.array([[0.0, 20.0], [20.0, 20.0]])
        oracle_zero_g2 = 40.0 * math.log(27.0 / 16.0)
        res_zero = likelihood_ratio_g2(zero_table)
        assert res_zero.df == (1,)
        assert math.isclose(res_zero.statistic, oracle_zero_g2, abs_tol=1e-12)
        assert math.isclose(
            res_zero.p_value, float(scipy_chi2.sf(oracle_zero_g2, 1)), abs_tol=1e-12
        )

        # Oracle 3: Independence table -> exact G^2 == 0.0, p == 1.0
        indep = np.array([[10.0, 20.0], [30.0, 60.0]])
        res_indep = likelihood_ratio_g2(indep)
        assert res_indep.statistic == 0.0
        assert res_indep.p_value == 1.0

        # Invalid inputs fail fast
        with pytest.raises(ValueError, match="negative"):
            likelihood_ratio_g2([[-1.0, 10.0], [10.0, 10.0]])
        with pytest.raises(ValueError, match="expected must be > 0"):
            likelihood_ratio_g2([[10.0, 5.0], [5.0, 10.0]], [[0.0, 5.0], [5.0, 10.0]])

    def test_chaid_likelihood_ratio_g2_matches_oracle(self) -> None:
        # 2 categories x 2 classes: [[30, 10], [10, 30]] -> exact G^2 oracle
        x = pd.Series(["A"] * 40 + ["B"] * 40)
        y = pd.Series([0] * 30 + [1] * 10 + [0] * 10 + [1] * 30)
        oracle_g2 = likelihood_ratio_g2([[30.0, 10.0], [10.0, 30.0]])
        oracle_pearson = pearson_chi2([[30.0, 10.0], [10.0, 30.0]])

        eng_g2 = ChaidEngine(chi2_method="likelihood_ratio", logger=_quiet_logger())
        cfg_g2 = eng_g2.evaluate(
            x,
            y,
            predictor="cat",
            predictor_type=PredictorType.NOMINAL,
            target_type=TargetType.BINARY,
        )
        assert cfg_g2 is not None
        assert cfg_g2.statistic_name == "g2"
        assert cfg_g2.df == (1,)
        assert math.isclose(cfg_g2.statistic, oracle_g2.statistic, abs_tol=1e-12)
        assert math.isclose(float(cfg_g2.p_value), oracle_g2.p_value, abs_tol=1e-12)

        eng_p = ChaidEngine(chi2_method="pearson", logger=_quiet_logger())
        cfg_p = eng_p.evaluate(
            x,
            y,
            predictor="cat",
            predictor_type=PredictorType.NOMINAL,
            target_type=TargetType.BINARY,
        )
        assert cfg_p is not None
        assert cfg_p.statistic_name == "chi2"
        assert math.isclose(cfg_p.statistic, oracle_pearson.statistic, abs_tol=1e-12)
        assert not math.isclose(cfg_g2.statistic, cfg_p.statistic, abs_tol=1e-3)

    def test_chaid_allow_split_merged_kass_3_4_and_exhaustive_guard(self) -> None:
        # Exhaustive CHAID must reject allow_split_merged=True fail-fast
        with pytest.raises(ValueError, match="classic CHAID"):
            ChaidEngine(exhaustive=True, allow_split_merged=True)

        # Classic Kass (1980 section 3.4) monotonic drift ordinal fixture:
        # 4 ordinal categories 0..3 with gradual rates 0.156, 0.184, 0.208, 0.236
        # plus anchor category 4 with rate 0.740 (each n=250).
        # Sequential merging chain-merges 0..3 into one 4-category compound group
        # (0, 1, 2, 3) because every pairwise merge has p > 0.05, yet within that
        # compound group the split (0, 1) [rate 0.170] vs (2, 3) [rate 0.222]
        # has chi2 = 4.2898, p = 0.0383 <= 0.05!
        counts_per_cat = [
            (39, 211),  # cat 0: 0.156
            (46, 204),  # cat 1: 0.184
            (52, 198),  # cat 2: 0.208
            (59, 191),  # cat 3: 0.236
            (185, 65),  # cat 4: 0.740
        ]
        xs: list[int] = []
        ys: list[int] = []
        for cat, (n_pos, n_neg) in enumerate(counts_per_cat):
            xs.extend([cat] * (n_pos + n_neg))
            ys.extend([1] * n_pos + [0] * n_neg)
        s_x = pd.Series(xs)
        s_y = pd.Series(ys)

        eng_off = ChaidEngine(
            alpha_merge=0.05,
            alpha_split=0.05,
            allow_split_merged=False,
            logger=_quiet_logger(),
        )
        cfg_off = eng_off.evaluate(
            s_x,
            s_y,
            predictor="ord_x",
            predictor_type=PredictorType.ORDINAL,
            target_type=TargetType.BINARY,
        )
        assert cfg_off is not None
        assert cfg_off.branches == ((0, 1, 2, 3), (4,))
        assert eng_off.diagnostics.n_resplits == 0

        eng_on = ChaidEngine(
            alpha_merge=0.05,
            alpha_split=0.05,
            allow_split_merged=True,
            logger=_quiet_logger(),
        )
        cfg_on = eng_on.evaluate(
            s_x,
            s_y,
            predictor="ord_x",
            predictor_type=PredictorType.ORDINAL,
            target_type=TargetType.BINARY,
        )
        assert cfg_on is not None
        assert eng_on.diagnostics.n_resplits >= 1
        assert len(cfg_on.branches) == 3
        assert cfg_on.branches == ((0, 1), (2, 3), (4,))

    def test_chaid_bonferroni_adjust_false_changes_fingerprint_and_emits_warning(
        self, tmp_path: Path
    ) -> None:
        csv_path = _write_binary_csv(tmp_path, n=200, filename="bonf.csv")

        def _run(bonf: bool) -> Session:
            s = Session(logger=_quiet_logger())
            s.load_dataset(str(csv_path))
            s.fix_spec(
                target="target",
                target_class=1,
                class_labels={0: "No", 1: "Yes"},
            )
            s.partition(train_frac=0.7, seed=42)
            s.train(
                "CHAID",
                max_depth=3,
                min_child_size=10,
                engine_params={"bonferroni_adjust": bonf},
            )
            return s

        s_on = _run(True)
        s_off = _run(False)
        assert s_on.active_tree is not None and s_off.active_tree is not None
        assert s_on.active_tree.params_fingerprint != s_off.active_tree.params_fingerprint

        sum_on = s_on.get_summary()
        sum_off = s_off.get_summary()
        assert sum_on is not None and sum_off is not None
        assert sum_on["governance"]["bonferroni_adjust"] is True
        assert sum_on["governance"]["mrm_warnings"] == []
        assert sum_off["governance"]["bonferroni_adjust"] is False
        assert any(
            "Bonferroni" in msg for msg in sum_off["governance"]["mrm_warnings"]
        )

        # Direct engine check: M == 1 and p_value_adjusted == p_value
        x = pd.Series(["A"] * 40 + ["B"] * 40 + ["C"] * 40)
        y = pd.Series([0] * 35 + [1] * 5 + [0] * 20 + [1] * 20 + [0] * 5 + [1] * 35)
        eng_no_bonf = ChaidEngine(bonferroni_adjust=False, logger=_quiet_logger())
        cfg = eng_no_bonf.evaluate(
            x,
            y,
            predictor="x",
            predictor_type=PredictorType.NOMINAL,
            target_type=TargetType.BINARY,
        )
        assert cfg is not None
        assert cfg.bonferroni_multiplier == 1
        assert math.isclose(float(cfg.p_value_adjusted), float(cfg.p_value), abs_tol=1e-15)

    def test_min_parent_size_stopping_rule_and_fingerprint_parity(
        self, tmp_path: Path
    ) -> None:
        csv_path = _write_binary_csv(tmp_path, n=160, filename="min_parent.csv")

        # Validation guards
        with pytest.raises(ValueError, match="min_parent_size"):
            TreeBuilder(
                CrtEngine(),
                target_type=TargetType.BINARY,
                target_class=1,
                class_labels=("Yes", "No"),
                min_parent_size=1,
            )
        with pytest.raises(ValueError, match="min_parent_size"):
            TreeBuilder(
                CrtEngine(),
                target_type=TargetType.BINARY,
                target_class=1,
                class_labels=("Yes", "No"),
                min_parent_size=True,  # type: ignore[arg-type]
            )

        s_default = Session(logger=_quiet_logger())
        s_default.load_dataset(str(csv_path))
        s_default.fix_spec(target="target", target_class=1, class_labels={0: "No", 1: "Yes"})
        s_default.partition(train_frac=0.7, seed=42)
        s_default.train("CRT", max_depth=4, min_child_size=5)

        s_explicit_none = Session(logger=_quiet_logger())
        s_explicit_none.load_dataset(str(csv_path))
        s_explicit_none.fix_spec(target="target", target_class=1, class_labels={0: "No", 1: "Yes"})
        s_explicit_none.partition(train_frac=0.7, seed=42)
        s_explicit_none.train("CRT", max_depth=4, min_parent_size=None, min_child_size=5)

        assert s_default.active_tree is not None and s_explicit_none.active_tree is not None
        assert (
            s_default.active_tree.params_fingerprint
            == s_explicit_none.active_tree.params_fingerprint
        )

        # Setting min_parent_size above training root size forces root leaf with leaf_reason="min_parent"
        s_root_stop = Session(logger=_quiet_logger())
        s_root_stop.load_dataset(str(csv_path))
        s_root_stop.fix_spec(target="target", target_class=1, class_labels={0: "No", 1: "Yes"})
        s_root_stop.partition(train_frac=0.7, seed=42)
        s_root_stop.train("CRT", max_depth=4, min_parent_size=200, min_child_size=5)
        assert s_root_stop.active_tree is not None
        assert len(s_root_stop.active_tree.nodes) == 1
        assert s_root_stop.active_tree.nodes[0].is_leaf is True
        assert s_root_stop.active_tree.nodes[0].leaf_reason == "min_parent"
        assert (
            s_root_stop.active_tree.params_fingerprint
            != s_default.active_tree.params_fingerprint
        )
        summary = s_root_stop.get_summary()
        assert summary is not None
        assert summary["governance"]["min_parent_size"] == 200

    def test_crt_twoing_and_ordered_twoing_hand_verified_oracles(self) -> None:
        # 1. Exact binary parity: for K=2, Phi_twoing == 0.5 * dI_gini and identical split
        x_bin = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0])
        y_bin = pd.Series([0, 0, 0, 1, 0, 1, 1, 1])
        cfg_g = CrtEngine(criterion="gini").evaluate(
            x_bin, y_bin, predictor="x",
            predictor_type=PredictorType.CONTINUOUS, target_type=TargetType.BINARY,
        )
        cfg_t = CrtEngine(criterion="twoing").evaluate(
            x_bin, y_bin, predictor="x",
            predictor_type=PredictorType.CONTINUOUS, target_type=TargetType.BINARY,
        )
        cfg_o = CrtEngine(criterion="ordered_twoing").evaluate(
            x_bin, y_bin, predictor="x",
            predictor_type=PredictorType.CONTINUOUS, target_type=TargetType.BINARY,
        )
        assert cfg_g is not None and cfg_t is not None and cfg_o is not None
        assert cfg_g.threshold == cfg_t.threshold == cfg_o.threshold
        assert cfg_t.statistic_name == "twoing_gain"
        assert cfg_o.statistic_name == "ordered_twoing_gain"
        assert math.isclose(cfg_t.statistic, 0.5 * cfg_g.statistic, abs_tol=1e-12)
        assert math.isclose(cfg_o.statistic, cfg_t.statistic, abs_tol=1e-12)

        # 2. Hand-verified 3-class Twoing vs Ordered Twoing oracle
        # Predictor x has 2 values (0 -> left 4 rows, 1 -> right 4 rows):
        # Left counts by natural order (0, 1, 2): [2, 0, 2] -> p_L = [0.5, 0.0, 0.5]
        # Right counts by natural order (0, 1, 2): [0, 4, 0] -> p_R = [0.0, 1.0, 0.0]
        # P_L = 0.5, P_R = 0.5.
        # Unordered Twoing: sum_j |p_L - p_R| = |0.5-0| + |0-1| + |0.5-0| = 2.0
        #   Phi = (0.5 * 0.5 / 4) * 2.0^2 = 0.25!
        # Ordered Twoing along true order (0 < 1 < 2):
        #   CDF_L = [0.5, 0.5], CDF_R = [0.0, 1.0]
        #   m=1: (0.5 - 0.0)^2 = 0.25
        #   m=2: (0.5 - 1.0)^2 = 0.25
        #   Phi_ord = 0.5 * 0.5 * 0.25 = 0.0625!
        # Notice: if target_class=2 were erroneously treated as index 0 (order 2, 0, 1),
        # then p_L=[0.5, 0.5, 0], p_R=[0, 0, 1], CDF_L=[0.5, 1.0], CDF_R=[0, 0],
        # giving a WRONG Phi_ord = 0.25! TreeBuilder MUST preserve true order (0 < 1 < 2)!
        X_3 = pd.DataFrame({"x": [0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0, 1.0]})
        y_3 = pd.Series([0, 0, 2, 2, 1, 1, 1, 1])

        cfg_twoing_3 = CrtEngine(criterion="twoing").evaluate(
            X_3["x"], y_3, predictor="x",
            predictor_type=PredictorType.CONTINUOUS, target_type=TargetType.CATEGORICAL,
        )
        assert cfg_twoing_3 is not None
        assert math.isclose(cfg_twoing_3.statistic, 0.25, abs_tol=1e-12)

        cfg_ord_3 = CrtEngine(criterion="ordered_twoing").evaluate(
            X_3["x"], y_3, predictor="x",
            predictor_type=PredictorType.CONTINUOUS, target_type=TargetType.CATEGORICAL,
        )
        assert cfg_ord_3 is not None
        assert math.isclose(cfg_ord_3.statistic, 0.0625, abs_tol=1e-12)

        # Through TreeBuilder with target_class=2 (canonical index 0 = class 2):
        # Ordered Twoing MUST STILL compute 0.0625 (true order 0 < 1 < 2), NOT 0.25!
        builder = TreeBuilder(
            CrtEngine(criterion="ordered_twoing", max_surrogates=0),
            target_type=TargetType.CATEGORICAL,
            target_class=2,
            class_labels=("High", "Low", "Med"),
            max_depth=1,
            min_child_size=1,
            apply_jeffreys=False,
            pd_floor=None,
            logger=_quiet_logger(),
        )
        model = builder.build(X_3, y_3, {"x": PredictorType.CONTINUOUS})
        root = model.nodes[0]
        assert root.split is not None
        assert root.split.statistic_name == "ordered_twoing_gain"
        assert math.isclose(root.split.statistic, 0.0625, abs_tol=1e-12)

        # Also verify with ordered pd.Categorical("Low" < "Med" < "High") and target_class="High"
        y_cat = pd.Series(
            pd.Categorical(
                ["Low", "Low", "High", "High", "Med", "Med", "Med", "Med"],
                categories=["Low", "Med", "High"],
                ordered=True,
            )
        )
        builder_cat = TreeBuilder(
            CrtEngine(criterion="ordered_twoing", max_surrogates=0),
            target_type=TargetType.CATEGORICAL,
            target_class="High",
            class_labels=("High", "Low", "Med"),
            max_depth=1,
            min_child_size=1,
            apply_jeffreys=False,
            pd_floor=None,
            logger=_quiet_logger(),
        )
        model_cat = builder_cat.build(X_3, y_cat, {"x": PredictorType.CONTINUOUS})
        assert model_cat.nodes[0].split is not None
        assert math.isclose(model_cat.nodes[0].split.statistic, 0.0625, abs_tol=1e-12)

        # Continuous regression target rejects twoing / ordered_twoing fail-fast
        with pytest.raises(ValueError, match="classification targets"):
            CrtEngine(criterion="twoing").evaluate(
                x_bin, x_bin * 2.0, predictor="x",
                predictor_type=PredictorType.CONTINUOUS, target_type=TargetType.CONTINUOUS,
            )

    def test_default_params_fingerprint_bit_identical_to_phase9_2(self) -> None:
        """Verify Phase 9.3 default engines produce exact Phase 9.2 fingerprint payload."""
        X = pd.DataFrame({"x": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]})
        y = pd.Series([0, 0, 0, 0, 1, 1, 1, 1])
        spec = {"x": PredictorType.CONTINUOUS}

        # CHAID default: no new keys in vars(engine) or _fingerprint_extras()
        chaid = ChaidEngine()
        assert chaid._fingerprint_extras() == {}
        assert sorted(k for k in vars(chaid) if not k.startswith("_")) == [
            "alpha_merge",
            "alpha_split",
            "exhaustive",
        ]
        m_chaid_def = TreeBuilder(
            chaid,
            target_type=TargetType.BINARY,
            target_class=1,
            class_labels=("Event", "NonEvent"),
            max_depth=2,
            min_child_size=2,
        ).build(X, y, spec)
        m_chaid_g2 = TreeBuilder(
            ChaidEngine(chi2_method="likelihood_ratio"),
            target_type=TargetType.BINARY,
            target_class=1,
            class_labels=("Event", "NonEvent"),
            max_depth=2,
            min_child_size=2,
        ).build(X, y, spec)
        assert m_chaid_def.params_fingerprint != m_chaid_g2.params_fingerprint

        # CRT default: no new keys in vars(engine) or _fingerprint_extras()
        crt = CrtEngine()
        assert crt._fingerprint_extras() == {}
        assert sorted(k for k in vars(crt) if not k.startswith("_")) == [
            "max_exhaustive_cardinality",
            "max_surrogates",
            "min_impurity_decrease",
        ]
        m_crt_def = TreeBuilder(
            crt,
            target_type=TargetType.BINARY,
            target_class=1,
            class_labels=("Event", "NonEvent"),
            max_depth=2,
            min_child_size=2,
        ).build(X, y, spec)
        m_crt_two = TreeBuilder(
            CrtEngine(criterion="twoing"),
            target_type=TargetType.BINARY,
            target_class=1,
            class_labels=("Event", "NonEvent"),
            max_depth=2,
            min_child_size=2,
        ).build(X, y, spec)
        assert m_crt_def.params_fingerprint != m_crt_two.params_fingerprint


# ===========================================================================
# DEC-70: Weighted Surrogate Agreement & Weighted Mass Stratification
# ===========================================================================


class TestDec70WeightedSurrogatesAndStratification:
    """Verify DEC-70 weighted surrogate oracle, scale invariance, and weight stratification."""

    def test_weighted_crt_surrogate_agreement_hand_oracle_and_scale_invariance(
        self,
    ) -> None:
        # 6 observations, primary split x_p <= 0.5 -> P_L = {0, 1, 2}, P_R = {3, 4, 5}.
        # Candidate s_heavy matches rows {0, 1} (left) and {3, 4} (right), mismatching {2, 5}.
        # Candidate s_light matches rows {0, 2} (left) and {3, 4, 5} (right), mismatching {1}.
        # Weights: w = [100, 100, 1, 100, 100, 1], total W_U = 402.
        #   p_L = (100+100+1)/402 = 201/402 = 0.5, p_R = 201/402 = 0.5 -> majority = 0.5.
        #   For s_heavy (cut <= 0.5 -> C_L={0,1,5}, C_R={2,3,4}):
        #     W_LL = 200, W_RL = 1, W_LR = 1, W_RR = 200
        #     agreement = (200 + 200) / 402 = 400 / 402
        #     lambda_w = (400/402 - 0.5) / 0.5 = 398 / 402
        #   For s_light (cut <= 0.5 -> C_L={0,2}, C_R={1,3,4,5}):
        #     W_LL = 101, W_RL = 0, W_LR = 100, W_RR = 201
        #     agreement = (101 + 201) / 402 = 302 / 402
        #     lambda_w = (302/402 - 0.5) / 0.5 = 202 / 402
        # Note: UNWEIGHTED counts give s_light 5/6 > s_heavy 4/6 (reversing ranking!),
        # whereas WEIGHTED mass gives s_heavy 400/402 > s_light 302/402!
        X = pd.DataFrame(
            {
                "x_p": [0.0, 0.0, 0.0, 1.0, 1.0, 1.0],
                "s_heavy": [0.0, 0.0, 1.0, 1.0, 1.0, 0.0],
                "s_light": [0.0, 1.0, 0.0, 1.0, 1.0, 1.0],
            }
        )
        y = pd.Series([0, 0, 0, 1, 1, 1])
        spec = {
            "x_p": PredictorType.CONTINUOUS,
            "s_heavy": PredictorType.CONTINUOUS,
            "s_light": PredictorType.CONTINUOUS,
        }
        primary = SplitConfig(
            predictor="x_p",
            method="CRT",
            statistic=0.5,
            statistic_name="gini_gain",
            df=(),
            parent_n=6,
            child_ns=(3, 3),
            threshold=0.5,
            impurity_gain=0.5,
        )
        w = np.array([100.0, 100.0, 1.0, 100.0, 100.0, 1.0])

        eng = CrtEngine(max_surrogates=3, logger=_quiet_logger())

        # Unweighted: s_light wins (5/6 > 4/6)
        surr_unw = eng.surrogate_splits(
            primary, X, y, spec, target_type=TargetType.BINARY, weights=None
        )
        assert [s.split.predictor for s in surr_unw] == ["s_light", "s_heavy"]
        assert math.isclose(surr_unw[0].agreement, 5.0 / 6.0, abs_tol=1e-12)
        assert math.isclose(surr_unw[1].agreement, 4.0 / 6.0, abs_tol=1e-12)

        # Weighted: s_heavy wins (400/402 > 302/402) with exact oracle lambda_w
        surr_w = eng.surrogate_splits(
            primary, X, y, spec, target_type=TargetType.BINARY, weights=w
        )
        assert [s.split.predictor for s in surr_w] == ["s_heavy", "s_light"]
        assert surr_w[0].n_used == 6  # physical row count preserved
        assert math.isclose(surr_w[0].majority_to_beat, 0.5, abs_tol=1e-12)
        assert math.isclose(surr_w[0].agreement, 400.0 / 402.0, abs_tol=1e-12)
        assert math.isclose(surr_w[0].association, 398.0 / 402.0, abs_tol=1e-12)
        assert math.isclose(surr_w[1].agreement, 302.0 / 402.0, abs_tol=1e-12)
        assert math.isclose(surr_w[1].association, 202.0 / 402.0, abs_tol=1e-12)

        # Strict scale invariance: w -> 7.5 * w
        surr_scaled = eng.surrogate_splits(
            primary, X, y, spec, target_type=TargetType.BINARY, weights=7.5 * w
        )
        assert len(surr_scaled) == len(surr_w)
        for a, b in zip(surr_w, surr_scaled):
            assert a.split.predictor == b.split.predictor
            assert a.flipped == b.flipped
            assert a.n_used == b.n_used
            assert math.isclose(a.agreement, b.agreement, abs_tol=1e-12)
            assert math.isclose(a.majority_to_beat, b.majority_to_beat, abs_tol=1e-12)
            assert math.isclose(a.association, b.association, abs_tol=1e-12)

        # Nominal weighted surrogate scale invariance & oracle
        X_nom = pd.DataFrame(
            {
                "x_p": [0.0, 0.0, 0.0, 1.0, 1.0, 1.0],
                "s_nom": ["A", "A", "B", "B", "B", "A"],
            }
        )
        spec_nom = {"x_p": PredictorType.CONTINUOUS, "s_nom": PredictorType.NOMINAL}
        surr_nom_1 = eng.surrogate_splits(
            primary, X_nom, y, spec_nom, target_type=TargetType.BINARY, weights=w
        )
        surr_nom_2 = eng.surrogate_splits(
            primary, X_nom, y, spec_nom, target_type=TargetType.BINARY, weights=7.5 * w
        )
        assert len(surr_nom_1) == 1
        assert math.isclose(surr_nom_1[0].agreement, 400.0 / 402.0, abs_tol=1e-12)
        assert math.isclose(
            surr_nom_1[0].association, surr_nom_2[0].association, abs_tol=1e-12
        )

    def test_stratify_by_weight_improves_mass_balance_holdout_and_kfold(self) -> None:
        # Extreme 10:1 weight heterogeneity within both classes
        n_per_class = 40
        y = pd.Series([0] * n_per_class + [1] * n_per_class)
        # 4 heavy rows (weight 10.0) and 36 light rows (weight 1.0) per class
        w_cls = np.array([10.0] * 4 + [1.0] * 36)
        w = np.concatenate([w_cls, w_cls])

        # Default stratify_by="count" is bit-for-bit identical to unweighted
        tr_unw, te_unw = stratified_split(y, 0.7, 42)
        tr_cnt, te_cnt = stratified_split(y, 0.7, 42, weights=w, stratify_by="count")
        assert np.array_equal(tr_unw, tr_cnt)
        assert np.array_equal(te_unw, te_cnt)

        # Holdout stratify_by="weight": balance weighted mass close to 0.70 per class
        tr_w, te_w = stratified_split(y, 0.7, 42, weights=w, stratify_by="weight")
        assert len(set(tr_w) & set(te_w)) == 0
        assert sorted([*tr_w, *te_w]) == list(range(len(y)))

        def _holdout_max_drift(idx_tr: np.ndarray) -> float:
            drifts = []
            for cls in (0, 1):
                tot = float(w[y == cls].sum())
                tr_m = float(w[idx_tr][y.iloc[idx_tr] == cls].sum())
                drifts.append(abs(tr_m / tot - 0.7))
            return max(drifts)

        drift_w = _holdout_max_drift(tr_w)
        assert drift_w <= 0.02

        # Scale invariance for holdout stratify_by="weight"
        tr_w_scaled, te_w_scaled = stratified_split(
            y, 0.7, 42, weights=7.5 * w, stratify_by="weight"
        )
        assert np.array_equal(tr_w, tr_w_scaled)
        assert np.array_equal(te_w, te_w_scaled)

        # K-Fold CV: compare drift under stratify_by="count" vs "weight"
        # Use 5 folds on 30 rows per class with 5 ultra-heavy (10:1) rows
        y_cv = pd.Series([0] * 30 + [1] * 30)
        w_cv_cls = np.array([10.0] * 5 + [1.0] * 25)
        w_cv = np.concatenate([w_cv_cls, w_cv_cls])

        folds_unw = stratified_kfold(y_cv, 5, 42)
        folds_cnt = stratified_kfold(y_cv, 5, 42, weights=w_cv, stratify_by="count")
        for (a_tr, a_v), (b_tr, b_v) in zip(folds_unw, folds_cnt):
            assert np.array_equal(a_tr, b_tr)
            assert np.array_equal(a_v, b_v)

        folds_w = stratified_kfold(y_cv, 5, 42, weights=w_cv, stratify_by="weight")
        folds_w_scaled = stratified_kfold(
            y_cv, 5, 42, weights=7.5 * w_cv, stratify_by="weight"
        )
        for (a_tr, a_v), (b_tr, b_v) in zip(folds_w, folds_w_scaled):
            assert np.array_equal(a_tr, b_tr)
            assert np.array_equal(a_v, b_v)

        def _cv_max_drift(folds: list[tuple[np.ndarray, np.ndarray]]) -> float:
            drifts = []
            for cls in (0, 1):
                tot = float(w_cv[y_cv == cls].sum())
                for _, val_idx in folds:
                    val_m = float(w_cv[val_idx][y_cv.iloc[val_idx] == cls].sum())
                    drifts.append(abs(val_m / tot - 0.2))
            return max(drifts)

        drift_cv_cnt = _cv_max_drift(folds_cnt)
        drift_cv_w = _cv_max_drift(folds_w)
        assert drift_cv_w < drift_cv_cnt
        assert drift_cv_w < 1e-12  # exact 15.0 / 75.0 == 0.20 in every fold!

        # Fail-fast guards
        with pytest.raises(ValueError, match="requires a non-None weights"):
            stratified_split(y, 0.7, 42, weights=None, stratify_by="weight")
        with pytest.raises(ValueError, match="requires a non-None weights"):
            stratified_kfold(y_cv, 5, 42, weights=None, stratify_by="weight")
        with pytest.raises(ValueError, match="stratify_by"):
            stratified_split(y, 0.7, 42, weights=w, stratify_by="invalid")  # type: ignore[arg-type]

    def test_session_partition_weight_stratification_and_diagnostics(
        self, tmp_path: Path
    ) -> None:
        # Build dataset where heavy rows (weight 25.0 vs 1.0) create >5% mass drift
        # under count stratification on seed=7, and near-zero drift under weight stratification.
        n = 120
        rng = np.random.default_rng(7)
        x1 = rng.normal(0.0, 1.0, size=n)
        y = np.array([0] * 60 + [1] * 60)
        w = np.concatenate(
            [
                np.array([25.0] * 4 + [1.0] * 56),
                np.array([25.0] * 4 + [1.0] * 56),
            ]
        )
        csv_path = tmp_path / "weighted_strat.csv"
        pd.DataFrame({"x1": x1, "target": y, "w": w}).to_csv(csv_path, index=False)

        # Find a seed where count stratification exhibits >5% drift
        drift_seed = 42
        for candidate_seed in range(1, 50):
            s_probe = Session(logger=_quiet_logger())
            s_probe.load_dataset(str(csv_path))
            s_probe.fix_spec(
                target="target",
                target_class=1,
                class_labels={0: "No", 1: "Yes"},
                weight_col="w",
            )
            s_probe.partition(train_frac=0.7, seed=candidate_seed, stratify_by="count")
            wb_probe = s_probe.get_validation_status()["weight_balance"]
            if wb_probe is not None and wb_probe["max_abs_mass_drift"] > 0.05:
                drift_seed = candidate_seed
                break

        s_cnt = Session(logger=_quiet_logger())
        s_cnt.load_dataset(str(csv_path))
        s_cnt.fix_spec(
            target="target",
            target_class=1,
            class_labels={0: "No", 1: "Yes"},
            weight_col="w",
        )
        s_cnt.partition(train_frac=0.7, seed=drift_seed, stratify_by="count")
        s_cnt.train("CRT", max_depth=2, min_child_size=5)

        s_wt = Session(logger=_quiet_logger())
        s_wt.load_dataset(str(csv_path))
        s_wt.fix_spec(
            target="target",
            target_class=1,
            class_labels={0: "No", 1: "Yes"},
            weight_col="w",
        )
        s_wt.partition(train_frac=0.7, seed=drift_seed, stratify_by="weight")
        s_wt.train("CRT", max_depth=2, min_child_size=5)

        assert s_cnt.active_tree is not None and s_wt.active_tree is not None
        assert s_cnt.active_tree.params_fingerprint != s_wt.active_tree.params_fingerprint

        sum_cnt = s_cnt.get_summary()
        sum_wt = s_wt.get_summary()
        assert sum_cnt is not None and sum_wt is not None

        wb_cnt = sum_cnt["partition"]["weight_balance"]
        wb_wt = sum_wt["partition"]["weight_balance"]
        assert wb_cnt is not None and wb_wt is not None
        assert wb_cnt["stratify_by"] == "count"
        assert wb_wt["stratify_by"] == "weight"
        assert wb_cnt["max_abs_mass_drift"] > 0.05
        assert wb_cnt["warning"] is not None
        assert wb_wt["max_abs_mass_drift"] < wb_cnt["max_abs_mass_drift"]
        assert wb_wt["max_abs_mass_drift"] <= 0.05
        assert wb_wt["warning"] is None
        assert sum_wt["partition"]["weight_balance"] == s_wt.get_validation_status()["weight_balance"]

        # CV weight_balance diagnostics
        s_cv = Session(logger=_quiet_logger())
        s_cv.load_dataset(str(csv_path))
        s_cv.fix_spec(
            target="target",
            target_class=1,
            class_labels={0: "No", 1: "Yes"},
            weight_col="w",
        )
        s_cv.partition(scheme="cv", k=4, seed=42, stratify_by="weight")
        wb_cv = s_cv.get_validation_status()["weight_balance"]
        assert wb_cv is not None
        assert wb_cv["stratify_by"] == "weight"
        assert len(wb_cv["per_fold_weight_share"]) == 4
        assert wb_cv["max_abs_mass_drift"] <= 0.05
        assert wb_cv["warning"] is None

        # Fail-fast guards on Session.partition
        s_err = Session(logger=_quiet_logger())
        s_err.load_dataset(str(csv_path))
        s_err.fix_spec(target="target", target_class=1, class_labels={0: "No", 1: "Yes"})
        with pytest.raises(ValueError, match="weight_col"):
            s_err.partition(train_frac=0.7, seed=42, stratify_by="weight")

        s_err2 = Session(logger=_quiet_logger())
        s_err2.load_dataset(str(csv_path))
        s_err2.fix_spec(
            target="target",
            target_class=1,
            class_labels={0: "No", 1: "Yes"},
            weight_col="w",
        )
        with pytest.raises(ValueError, match="validation_scheme='none'"):
            s_err2.partition(scheme="none", seed=42, stratify_by="weight")


# ===========================================================================
# Phase 9.3B — DEC-68: Cost-Sensitive Growth, Class Priors & SHA-256 Fingerprint
# ===========================================================================


class TestDec68CostsPriorsAndFingerprint:
    """Hand-verified mathematical oracles for DEC-68 altered priors, costs, and fingerprint."""

    def test_altered_priors_hand_verified_oracles_binary_and_multiclass(self) -> None:
        # Binary oracle: pi = (0.2, 0.8), C = [[0, 5], [1, 0]]
        # C(0) = 5, C(1) = 1 -> pi'(0) = 1.0 / 1.8 = 5/9, pi'(1) = 0.8 / 1.8 = 4/9
        alt_bin = compute_altered_priors((0.2, 0.8), ((0.0, 5.0), (1.0, 0.0)))
        assert math.isclose(alt_bin[0], 5.0 / 9.0, abs_tol=1e-12)
        assert math.isclose(alt_bin[1], 4.0 / 9.0, abs_tol=1e-12)
        assert math.isclose(sum(alt_bin), 1.0, abs_tol=1e-12)

        # 3-class oracle: pi = (0.2, 0.3, 0.5)
        # C = [[0, 4, 6], [1, 0, 2], [1, 1, 0]] -> C(0)=10, C(1)=3, C(2)=2
        # weighted = [2.0, 0.9, 1.0], sum = 3.9
        cm3 = ((0.0, 4.0, 6.0), (1.0, 0.0, 2.0), (1.0, 1.0, 0.0))
        alt_3 = compute_altered_priors((0.2, 0.3, 0.5), cm3)
        assert math.isclose(alt_3[0], 2.0 / 3.9, abs_tol=1e-12)
        assert math.isclose(alt_3[1], 0.9 / 3.9, abs_tol=1e-12)
        assert math.isclose(alt_3[2], 1.0 / 3.9, abs_tol=1e-12)

        # Uniform cost matrix preserves base priors identically
        unif = compute_altered_priors((0.25, 0.75), ((0.0, 1.0), (1.0, 0.0)))
        assert math.isclose(unif[0], 0.25, abs_tol=1e-12)
        assert math.isclose(unif[1], 0.75, abs_tol=1e-12)

        # Zero-cost row fails fast
        with pytest.raises(ValueError, match="row cost sum"):
            compute_altered_priors((0.5, 0.5), ((0.0, 0.0), (2.0, 0.0)))

    def test_minimum_expected_cost_assignment_preserves_calibrated_pd_final(
        self, tmp_path: Path
    ) -> None:
        # Hand-verified Bayes oracle: p = (0.25, 0.75), C = [[0, 5], [1, 0]]
        # E[C | pred=0] = 0*0.25 + 1*0.75 = 0.75
        # E[C | pred=1] = 5*0.25 + 0*0.75 = 1.25  -> argmin = 0!
        cm_5_1 = ((0.0, 5.0), (1.0, 0.0))
        assert predict_node_class((0.25, 0.75), None) == 1
        assert predict_node_class((0.25, 0.75), ((0.0, 1.0), (1.0, 0.0))) == 1
        assert predict_node_class((0.25, 0.75), cm_5_1) == 0

        # 3-class hand-verified oracle: p = (0.20, 0.30, 0.50)
        # C = [[0, 10, 10], [1, 0, 1], [1, 1, 0]]
        # E[C | pred=0] = 0*0.2 + 1*0.3 + 1*0.5 = 0.80
        # E[C | pred=1] = 10*0.2 + 0*0.3 + 1*0.5 = 2.50
        # E[C | pred=2] = 10*0.2 + 1*0.3 + 0*0.5 = 2.30 -> argmin = 0!
        cm_3 = ((0.0, 10.0, 10.0), (1.0, 0.0, 1.0), (1.0, 1.0, 0.0))
        assert predict_node_class((0.20, 0.30, 0.50), None) == 2
        assert predict_node_class((0.20, 0.30, 0.50), cm_3) == 0

        # Verify PD calibration invariant on CHAID (growth unchanged, terminal class flips)
        # Construct dataset with root event rate 0.25 (25% class 1, 75% class 0)
        rng = np.random.default_rng(77)
        n = 160
        x = rng.normal(0.0, 1.0, size=n)
        y = np.array([1] * 40 + [0] * 120)
        csv_path = tmp_path / "pd_inv.csv"
        pd.DataFrame({"x": x, "target": y}).to_csv(csv_path, index=False)

        s_unif = Session(logger=_quiet_logger())
        s_unif.load_dataset(str(csv_path))
        s_unif.fix_spec(target="target", target_class=1, class_labels={0: "Good", 1: "Bad"})
        s_unif.partition(train_frac=0.7, seed=42)
        s_unif.train("CHAID", max_depth=1, min_child_size=100)  # root-only leaf

        s_cost = Session(logger=_quiet_logger())
        s_cost.load_dataset(str(csv_path))
        s_cost.fix_spec(
            target="target",
            target_class=1,
            class_labels={0: "Good", 1: "Bad"},
            cost_matrix=cm_5_1,
        )
        s_cost.partition(train_frac=0.7, seed=42)
        s_cost.train("CHAID", max_depth=1, min_child_size=100)

        t_u = s_unif.active_tree
        t_c = s_cost.active_tree
        assert t_u is not None and t_c is not None
        # pd_final MUST remain 100% calibrated and bit-identical (Jeffreys + floor untouched!)
        assert t_c.nodes[0].pd_final == t_u.nodes[0].pd_final
        assert t_c.nodes[0].pd_final[0] < 0.35  # minority Bad rate (~0.25)
        assert t_u.nodes[0].predicted_class_index is None
        # Minimum expected cost flips predicted class to index 0 (Bad)!
        assert t_c.nodes[0].predicted_class_index == 0

        # Binary classification matrix exposes read-only cost_optimal_threshold = C_FP / (C_FN + C_FP)
        cm_dto = s_cost.get_classification_matrix(partition="oos", threshold=0.5)
        assert cm_dto is not None
        assert math.isclose(
            float(cm_dto["cost_optimal_threshold"]),
            1.0 / (5.0 + 1.0),
            abs_tol=1e-12,
        )

        # Direct multiclass classification matrix honors non-uniform cost_matrix
        mc_mat = build_classification_matrix_multiclass(
            np.array([0, 0, 0]),
            np.array([0, 1, 2]),
            {0: (0.20, 0.30, 0.50)},
            class_labels=("High", "Med", "Low"),
            cost_matrix=cm_3,
        )
        # All 3 rows routed to leaf 0 are predicted class 0 -> column 0 has all 3 predictions
        assert mc_mat.confusion_matrix == ((1, 0, 0), (1, 0, 0), (1, 0, 0))

    def test_quest_qda_cost_and_priors_closed_form_oracle(self) -> None:
        # Construct equal-variance two-class numeric data with exact means & variances:
        # Class 0 (canonical index 0 = target): symmetric around m0 = 0.0
        # Class 1 (canonical index 1 = other):  symmetric around m1 = 4.0
        # Identical deviations -> exact v0 == v1 (linear LDA branch of QDA).
        dev = np.array([-2.0, -1.0, -0.5, 0.5, 1.0, 2.0] * 5, dtype=float)
        x0 = 0.0 + dev
        x1 = 4.0 + dev
        x = np.concatenate([x0, x1])
        y = np.concatenate([np.zeros(len(x0), dtype=int), np.ones(len(x1), dtype=int)])
        v_exact = float(np.var(dev, ddof=1))

        df = pd.DataFrame({"x": x})
        s_y = pd.Series(y)
        spec = {"x": PredictorType.CONTINUOUS}
        eng = QuestEngine(qda_root_restriction=False, logger=_quiet_logger())

        # 1. Default uniform costs / equal empirical counts -> t = (0 + 4)/2 = 2.0
        cfg_def = eng.evaluate(df, s_y, spec)
        assert cfg_def is not None and cfg_def.threshold is not None
        assert math.isclose(cfg_def.threshold, 2.0, abs_tol=1e-12)

        # 2. Asymmetric cost matrix C = [[0, 5], [1, 0]] with empirical pi=(0.5, 0.5):
        #    log_odds = ln((1 * 0.5) / (5 * 0.5)) = -ln(5)
        #    t_oracle = (m0 + m1)/2 - v * log_odds / (m1 - m0) = 2.0 + v * ln(5) / 4.0
        cm_5_1 = ((0.0, 5.0), (1.0, 0.0))
        t_oracle = 2.0 - v_exact * math.log(1.0 / 5.0) / (4.0 - 0.0)

        cfg_direct = eng.evaluate(
            df, s_y, spec, cost_matrix=cm_5_1, adjust_priors_by_costs=False
        )
        alt_priors = compute_altered_priors((0.5, 0.5), cm_5_1)
        cfg_altered = eng.evaluate(
            df,
            s_y,
            spec,
            effective_priors=alt_priors,
            root_class_weights=(float(len(x0)), float(len(x1))),
            cost_matrix=cm_5_1,
            adjust_priors_by_costs=True,
        )
        assert cfg_direct is not None and cfg_direct.threshold is not None
        assert cfg_altered is not None and cfg_altered.threshold is not None
        # Both direct cost-optimal QDA and Breiman altered priors yield identical exact root!
        assert math.isclose(cfg_direct.threshold, t_oracle, abs_tol=1e-12)
        assert math.isclose(cfg_altered.threshold, t_oracle, abs_tol=1e-12)
        assert cfg_direct.threshold > 2.0  # boundary shifts away from high-cost class 0

    def test_crt_cost_sensitive_growth_altered_priors_and_generalized_gini(self) -> None:
        # Dataset with two candidate cutpoints on x in {1, 2, 3}:
        #   x=1: 30 of class 0, 5 of class 1
        #   x=2: 10 of class 0, 15 of class 1
        #   x=3:  2 of class 0, 40 of class 1
        # With empirical priors (~0.41 vs 0.59), cut at x <= 1.5 vs x <= 2.5:
        # With heavy penalty on class 0 (C(0,1)=10, C(1,0)=1) -> altered priors boost class 0
        # so isolating pure class 1 (x <= 2.5) beats x <= 1.5!
        xs = [1.0] * 35 + [2.0] * 25 + [3.0] * 42
        ys = ([0] * 30 + [1] * 5) + ([0] * 10 + [1] * 15) + ([0] * 2 + [1] * 40)
        df = pd.DataFrame({"x": xs})
        s_y = pd.Series(ys)
        spec = {"x": PredictorType.CONTINUOUS}

        m_def = TreeBuilder(
            CrtEngine(max_surrogates=0),
            target_type=TargetType.BINARY,
            target_class=0,
            class_labels=("Bad", "Good"),
            max_depth=1,
            min_child_size=5,
            apply_jeffreys=False,
            pd_floor=None,
            logger=_quiet_logger(),
        ).build(df, s_y, spec)

        m_alt = TreeBuilder(
            CrtEngine(max_surrogates=0),
            target_type=TargetType.BINARY,
            target_class=0,
            class_labels=("Bad", "Good"),
            max_depth=1,
            min_child_size=5,
            apply_jeffreys=False,
            pd_floor=None,
            cost_matrix=((0.0, 10.0), (1.0, 0.0)),
            adjust_priors_by_costs=True,
            logger=_quiet_logger(),
        ).build(df, s_y, spec)

        assert m_def.nodes[0].split is not None and m_alt.nodes[0].split is not None
        assert m_def.nodes[0].split.threshold == 1.5
        assert m_alt.nodes[0].split.threshold == 2.5

        # Non-concave K=3 Generalized Gini cost matrix must fail fast advising adjust_priors_by_costs=True
        df3 = pd.DataFrame({"x": [0.0, 0.0, 0.0, 1.0, 1.0, 1.0]})
        y3 = pd.Series([0, 1, 2, 0, 1, 2])
        non_concave_cm = ((0.0, 10.0, 1.0), (10.0, 0.0, 1.0), (1.0, 1.0, 0.0))
        with pytest.raises(ValueError, match="non-concave"):
            TreeBuilder(
                CrtEngine(criterion="gini", max_surrogates=0),
                target_type=TargetType.CATEGORICAL,
                target_class=0,
                class_labels=("A", "B", "C"),
                max_depth=1,
                min_child_size=1,
                cost_matrix=non_concave_cm,
                adjust_priors_by_costs=False,
                logger=_quiet_logger(),
            ).build(df3, y3, {"x": PredictorType.CONTINUOUS})

        # Same matrix succeeds cleanly under altered priors (strictly concave for all K>=2)
        m3_ok = TreeBuilder(
            CrtEngine(criterion="gini", max_surrogates=0),
            target_type=TargetType.CATEGORICAL,
            target_class=0,
            class_labels=("A", "B", "C"),
            max_depth=1,
            min_child_size=1,
            cost_matrix=non_concave_cm,
            adjust_priors_by_costs=True,
            logger=_quiet_logger(),
        ).build(df3, y3, {"x": PredictorType.CONTINUOUS})
        assert m3_ok is not None

        # Twoing with non-uniform costs without adjust_priors_by_costs fails fast
        with pytest.raises(ValueError, match="adjust_priors_by_costs=True"):
            TreeBuilder(
                CrtEngine(criterion="twoing", max_surrogates=0),
                target_type=TargetType.BINARY,
                target_class=0,
                class_labels=("Bad", "Good"),
                max_depth=1,
                min_child_size=5,
                cost_matrix=((0.0, 5.0), (1.0, 0.0)),
                adjust_priors_by_costs=False,
                logger=_quiet_logger(),
            ).build(df, s_y, spec)

    def test_fingerprint_bit_parity_on_defaults_and_changes_on_non_defaults(
        self, tmp_path: Path
    ) -> None:
        csv_path = _write_binary_csv(tmp_path, n=180, filename="fp_dec68.csv")

        def _fit(
            *,
            engine: str = "CRT",
            cost_matrix=None,
            priors="training",
            adjust_priors_by_costs: bool = False,
        ) -> Session:
            s = Session(logger=_quiet_logger())
            s.load_dataset(str(csv_path))
            s.fix_spec(
                target="target",
                target_class=1,
                class_labels={0: "No", 1: "Yes"},
                cost_matrix=cost_matrix,
                priors=priors,
                adjust_priors_by_costs=adjust_priors_by_costs,
            )
            s.partition(train_frac=0.7, seed=42)
            s.train(engine, max_depth=3, min_child_size=10)
            return s

        s_def = _fit()
        s_unif = _fit(cost_matrix=((0.0, 1.0), (1.0, 0.0)))
        s_cost = _fit(cost_matrix=((0.0, 5.0), (1.0, 0.0)))
        s_cost_alt = _fit(
            cost_matrix=((0.0, 5.0), (1.0, 0.0)), adjust_priors_by_costs=True
        )
        s_eq = _fit(priors="equal")
        s_custom = _fit(priors=[0.35, 0.65])
        s_custom_map = _fit(priors={1: 0.35, 0: 0.65})

        assert s_def.active_tree is not None and s_unif.active_tree is not None
        assert s_cost.active_tree is not None and s_cost_alt.active_tree is not None
        assert s_eq.active_tree is not None and s_custom.active_tree is not None
        assert s_custom_map.active_tree is not None

        # Bit-for-bit parity on defaults (None vs uniform unit cost matrix)
        assert s_def.active_tree.params_fingerprint == s_unif.active_tree.params_fingerprint
        # Sequence vs mapping priors in canonical order yield identical fingerprint
        assert s_custom.active_tree.params_fingerprint == s_custom_map.active_tree.params_fingerprint

        # Every distinct non-default configuration produces a unique SHA-256 fingerprint
        fps = {
            s_def.active_tree.params_fingerprint,
            s_cost.active_tree.params_fingerprint,
            s_cost_alt.active_tree.params_fingerprint,
            s_eq.active_tree.params_fingerprint,
            s_custom.active_tree.params_fingerprint,
        }
        assert len(fps) == 5

        # Summary governance & model exposure
        sum_alt = s_cost_alt.get_summary()
        assert sum_alt is not None
        assert sum_alt["governance"]["priors"] == "training"
        assert sum_alt["governance"]["adjust_priors_by_costs"] is True
        assert sum_alt["governance"]["cost_matrix_active"] is True
        assert sum_alt["model"]["cost_matrix_active"] is True

        sum_cust = s_custom.get_summary()
        assert sum_cust is not None
        assert sum_cust["governance"]["priors"] == [0.35, 0.65]
        assert sum_cust["governance"]["cost_matrix_active"] is False

        # Validation guards in fix_spec and CHAID priors capability guard
        s_bad = Session(logger=_quiet_logger())
        s_bad.load_dataset(str(csv_path))
        with pytest.raises(ValueError, match="strictly positive off-diagonal"):
            s_bad.fix_spec(
                target="target",
                target_class=1,
                class_labels={0: "No", 1: "Yes"},
                cost_matrix=((0.0, 0.0), (0.0, 0.0)),
            )
        with pytest.raises(ValueError, match="sum to 1.0"):
            s_bad.fix_spec(
                target="target",
                target_class=1,
                class_labels={0: "No", 1: "Yes"},
                priors=[0.3, 0.3],
            )
        with pytest.raises(ValueError, match="does not support class priors"):
            _fit(engine="CHAID", priors="equal")


# ===========================================================================
# Phase 9.3B — DEC-69: Automated 1-SE Pruning & Grow Tree and Prune
# ===========================================================================


class TestDec69AutoPruneOneSE:
    """Hand-verified mathematical oracles and E2E flows for DEC-69 1-SE pruning."""

    def test_select_by_se_rule_hand_verified_oracle_and_binomial_se(self) -> None:
        # Hand-constructed risk/SE sequence:
        #   step 0: 10 leaves, R=0.140, SE=0.020
        #   step 1:  6 leaves, R=0.100, SE=0.030  <- R_min = 0.100, SE_min = 0.030
        #   step 2:  3 leaves, R=0.125, SE=0.032  <- within 1-SE (tau = 0.130)
        #   step 3:  1 leaf,   R=0.155, SE=0.035  <- within 2-SE (tau = 0.160)
        steps = (
            PruneRiskStep(alpha=0.0, n_leaves=10, r_subtree=10.0, val_risk=0.140, val_se=0.020),
            PruneRiskStep(alpha=1.0, n_leaves=6, r_subtree=12.0, val_risk=0.100, val_se=0.030),
            PruneRiskStep(alpha=2.5, n_leaves=3, r_subtree=18.0, val_risk=0.125, val_se=0.032),
            PruneRiskStep(alpha=5.0, n_leaves=1, r_subtree=30.0, val_risk=0.155, val_se=0.035),
        )

        sel_0, min_0, tau_0 = Pruner.select_by_se_rule(steps, se_multiplier=0.0)
        assert min_0.n_leaves == 6
        assert sel_0.n_leaves == 6
        assert math.isclose(tau_0, 0.100, abs_tol=1e-12)

        sel_1, min_1, tau_1 = Pruner.select_by_se_rule(steps, se_multiplier=1.0)
        assert min_1.n_leaves == 6
        assert sel_1.n_leaves == 3
        assert math.isclose(tau_1, 0.130, abs_tol=1e-12)

        sel_2, min_2, tau_2 = Pruner.select_by_se_rule(steps, se_multiplier=2.0)
        assert min_2.n_leaves == 6
        assert sel_2.n_leaves == 1
        assert math.isclose(tau_2, 0.160, abs_tol=1e-12)

        # Binomial SE parity and weight scale invariance:
        # N=100, 20 errors -> R = 0.20, SE = sqrt(0.20 * 0.80 / 100) = 0.04
        losses = np.array([1.0] * 20 + [0.0] * 80)
        w1 = np.ones(100)
        r1, se1 = Pruner.risk_and_se_from_losses(losses, w1)
        r17, se17 = Pruner.risk_and_se_from_losses(losses, w1 * 17.0)
        assert math.isclose(r1, 0.20, abs_tol=1e-12)
        assert math.isclose(se1, 0.04, abs_tol=1e-12)
        assert math.isclose(r17, r1, abs_tol=1e-12)
        assert math.isclose(se17, se1, abs_tol=1e-12)

        # Out-of-range and boolean se_multiplier fail fast
        for bad_m in (-0.1, 2.6, True, float("nan")):
            with pytest.raises(ValueError, match="se_multiplier"):
                Pruner.select_by_se_rule(steps, se_multiplier=bad_m)  # type: ignore[arg-type]

    @pytest.mark.parametrize("engine", ["CRT", "QUEST"])
    @pytest.mark.parametrize("scheme", ["holdout", "cv"])
    def test_grow_and_prune_and_auto_prune_holdout_and_cv(
        self, tmp_path: Path, engine: str, scheme: str
    ) -> None:
        csv_path = _write_binary_csv(tmp_path, n=260, filename=f"gp_{engine}_{scheme}.csv")

        def _prepare() -> Session:
            s = Session(logger=_quiet_logger())
            s.load_dataset(str(csv_path))
            s.fix_spec(target="target", target_class=1, class_labels={0: "No", 1: "Yes"})
            if scheme == "holdout":
                s.partition(train_frac=0.7, seed=42, scheme="holdout")
            else:
                s.partition(seed=42, scheme="cv", k=4)
            return s

        # Atomic grow_and_prune
        s_gp = _prepare()
        st = s_gp.grow_and_prune(
            engine,
            max_depth=5,
            min_child_size=8,
            se_multiplier=1.0,
        )
        assert st.state is FlowState.TRAINED
        assert st.tree is not None
        assert st.pruned_tree is not None
        assert st.prune_alpha is not None
        assert s_gp.active_tree == st.pruned_tree
        leaves_max = sum(1 for nd in st.tree.nodes if nd.is_leaf)
        leaves_pruned = sum(1 for nd in st.pruned_tree.nodes if nd.is_leaf)
        assert leaves_pruned <= leaves_max

        summary = s_gp.get_summary()
        assert summary is not None
        ap = summary["governance"]["auto_prune"]
        assert ap is not None
        assert ap["eval_basis"] == ("holdout" if scheme == "holdout" else "cv_kfold")
        assert ap["se_multiplier"] == 1.0
        assert ap["selected_n_leaves"] == leaves_pruned
        assert len(ap["steps"]) >= 1
        assert json.dumps(ap, allow_nan=False)

        # Stronger SE multiplier (2.0) never selects a larger tree than Min-Risk (0.0)
        s_min = _prepare()
        s_min.train(engine, max_depth=5, min_child_size=8)
        rep_0 = s_min.auto_prune(se_multiplier=0.0)
        rep_2 = s_min.auto_prune(se_multiplier=2.0)
        assert rep_2["selected_n_leaves"] <= rep_0["selected_n_leaves"]

    def test_auto_prune_and_grow_and_prune_fail_fast_guards(
        self, tmp_path: Path
    ) -> None:
        csv_path = _write_binary_csv(tmp_path, n=180, filename="gp_guards.csv")

        # 1. validation_scheme="none" MUST be rejected fail-fast (state preserved)
        s_none = Session(logger=_quiet_logger())
        s_none.load_dataset(str(csv_path))
        s_none.fix_spec(target="target", target_class=1, class_labels={0: "No", 1: "Yes"})
        s_none.partition(scheme="none", seed=42)
        with pytest.raises(ValueError, match="validation_scheme='none'"):
            s_none.grow_and_prune("CRT", max_depth=4, min_child_size=8)
        assert s_none.state.state is FlowState.PARTITIONED

        s_none.train("CRT", max_depth=4, min_child_size=8)
        with pytest.raises(ValueError, match="validation_scheme='none'"):
            s_none.auto_prune(se_multiplier=1.0)
        assert s_none.state.pruned_tree is None

        # 2. CHAID / CHAID_EXHAUSTIVE (supports_pruning=False) MUST fail fast
        for chaid_eng in ("CHAID", "CHAID_EXHAUSTIVE"):
            s_ch = Session(logger=_quiet_logger())
            s_ch.load_dataset(str(csv_path))
            s_ch.fix_spec(target="target", target_class=1, class_labels={0: "No", 1: "Yes"})
            s_ch.partition(train_frac=0.7, seed=42)
            with pytest.raises(ValueError, match="supports_pruning=True"):
                s_ch.grow_and_prune(chaid_eng, max_depth=3, min_child_size=10)
            assert s_ch.state.state is FlowState.PARTITIONED

            s_ch.train(chaid_eng, max_depth=3, min_child_size=10)
            with pytest.raises(ValueError, match="supports_pruning=True"):
                s_ch.auto_prune(se_multiplier=1.0)


# ===========================================================================
# Phase 9.3B — MCP Parity (36 -> 38 Tools)
# ===========================================================================


class TestPhase93McpParity:
    """Verify 38 == 38 MCP registry parity, list_engines, grow_and_prune, and opt-in params."""

    def test_mcp_registry_sync_38_and_list_engines_from_empty(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(mcp_server, "_session", None)
        registered = set(mcp_server.app._tool_manager._tools.keys())
        assert len(TOOLS) == 45
        assert len(registered) == 45
        assert {"list_engines", "grow_and_prune"} <= registered
        validate_registry_sync(registered)

        # list_engines works immediately from FlowState.EMPTY
        engines = mcp_server.list_engines()
        assert [e["engine_id"] for e in engines] == [
            "CHAID",
            "CHAID_EXHAUSTIVE",
            "CRT",
            "QUEST",
        ]
        by_id = {e["engine_id"]: e for e in engines}
        assert by_id["CRT"]["supports_pruning"] is True
        assert by_id["QUEST"]["supports_pruning"] is True
        assert by_id["CHAID"]["supports_pruning"] is False
        assert by_id["CHAID_EXHAUSTIVE"]["supports_pruning"] is False
        assert json.dumps(engines, allow_nan=False)

    def test_mcp_e2e_grow_and_prune_train_params_and_weighted_partition(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("TREEGOV_MCP_ROOT", str(tmp_path))
        csv_path = _write_binary_csv(
            tmp_path, n=240, with_weights=True, extreme_weights=True, filename="mcp_p93.csv"
        )

        # 1. Weighted partition + fix_spec(cost_matrix, priors, adjust_priors_by_costs) + grow_and_prune
        monkeypatch.setattr(mcp_server, "_session", None)
        mcp_server.load_dataset(str(csv_path))
        st_spec = mcp_server.fix_spec(
            target="target",
            target_class="1",
            class_labels={"0": "Good", "1": "Bad"},
            weight_col="w",
            cost_matrix=[[0.0, 5.0], [1.0, 0.0]],
            priors={"1": 0.3, "0": 0.7},
            adjust_priors_by_costs=True,
        )
        assert st_spec["priors_mode"] == "custom"
        assert st_spec["priors_vector"] == [0.3, 0.7]
        assert st_spec["adjust_priors_by_costs"] is True
        assert json.dumps(st_spec, allow_nan=False)

        st_part = mcp_server.partition(
            train_frac=0.7, seed=42, scheme="holdout", stratify_by="weight"
        )
        assert st_part["stratify_by"] == "weight"
        assert json.dumps(st_part, allow_nan=False)

        res_gp = mcp_server.grow_and_prune(
            engine="CRT",
            max_depth=5,
            min_parent_size=20,
            min_child_size=8,
            engine_params={"criterion": "twoing", "max_surrogates": 2},
            se_multiplier=1.0,
        )
        assert res_gp["state"] == "TRAINED"
        assert res_gp["auto_prune"] is not None
        assert res_gp["auto_prune"]["eval_basis"] == "holdout"
        assert res_gp["auto_prune"]["se_multiplier"] == 1.0
        assert json.dumps(res_gp, allow_nan=False)

        summary = mcp_server.get_summary()
        assert summary is not None
        assert summary["partition"]["stratify_by"] == "weight"
        assert summary["partition"]["weight_balance"] is not None
        assert summary["governance"]["priors"] == [0.3, 0.7]
        assert summary["governance"]["adjust_priors_by_costs"] is True
        assert summary["governance"]["cost_matrix_active"] is True
        assert summary["governance"]["min_parent_size"] == 20
        assert summary["governance"]["auto_prune"] is not None
        assert json.dumps(summary, allow_nan=False)

        # 2. train() with Phase 9.3 CHAID engine_params & min_parent_size
        monkeypatch.setattr(mcp_server, "_session", None)
        mcp_server.load_dataset(str(csv_path))
        mcp_server.fix_spec(
            target="target",
            target_class=1,
            class_labels={"0": "Good", "1": "Bad"},
            predictors=["x1", "x2", "x3"],
        )
        mcp_server.partition(train_frac=0.7, seed=42, scheme="holdout")
        res_tr = mcp_server.train(
            engine="CHAID",
            max_depth=3,
            min_parent_size=25,
            min_child_size=10,
            engine_params={
                "chi2_method": "likelihood_ratio",
                "allow_split_merged": True,
                "bonferroni_adjust": False,
            },
        )
        assert res_tr["state"] == "TRAINED"
        assert json.dumps(res_tr, allow_nan=False)
        ch_sum = mcp_server.get_summary()
        assert ch_sum is not None
        assert ch_sum["governance"]["min_parent_size"] == 25
        assert ch_sum["governance"]["bonferroni_adjust"] is False
        assert any("Bonferroni" in w for w in ch_sum["governance"]["mrm_warnings"])

        # 3. MCP fail-fast guards on grow_and_prune (CHAID and scheme="none")
        monkeypatch.setattr(mcp_server, "_session", None)
        mcp_server.load_dataset(str(csv_path))
        mcp_server.fix_spec(
            target="target",
            target_class=1,
            class_labels={"0": "Good", "1": "Bad"},
            predictors=["x1", "x2", "x3"],
        )
        mcp_server.partition(scheme="none", seed=42)
        with pytest.raises(ValueError, match="validation_scheme='none'"):
            mcp_server.grow_and_prune(engine="CRT", max_depth=4, min_child_size=10)

        monkeypatch.setattr(mcp_server, "_session", None)
        mcp_server.load_dataset(str(csv_path))
        mcp_server.fix_spec(
            target="target",
            target_class=1,
            class_labels={"0": "Good", "1": "Bad"},
            predictors=["x1", "x2", "x3"],
        )
        mcp_server.partition(train_frac=0.7, seed=42, scheme="holdout")
        with pytest.raises(ValueError, match="supports_pruning=True"):
            mcp_server.grow_and_prune(engine="CHAID", max_depth=3, min_child_size=10)


# ---------------------------------------------------------------------------
# 7. Phase 9.3D (DEC-72) — Negative-zero CCP clamping & exact Session.unprune()
# ---------------------------------------------------------------------------


class TestDec72PruningHardening:
    def test_pruner_clamps_negative_zero_under_large_weights(self) -> None:
        from treegov.core.pruning import Pruner
        from treegov.core.tree_builder import TreeModel, TreeNode
        from treegov.core.types import SplitConfig

        # Construct a weighted 3-node tree with EAD-scale weights (1e6+) whose
        # IEEE 754 child sum slightly exceeds parent risk by float rounding ULP.
        w_l = (333_333.33333333337, 3_000_000.1)
        w_r = (666_666.66666666674, 6_000_000.2)
        w_root = (1_000_000.0, 9_000_000.3)
        split = SplitConfig(
            predictor="ead_score",
            method="CRT",
            statistic_name="gini_gain",
            statistic=0.05,
            df=(),
            p_value=None,
            p_value_adjusted=None,
            bonferroni_multiplier=None,
            threshold=500.0,
            impurity_gain=0.05,
            parent_n=100,
            child_ns=(40, 60),
        )
        root = TreeNode(
            node_id=0, depth=0, parent_id=None, n=100, n_events=(10, 90),
            pd_jeffreys=(0.10, 0.90), pd_final=(0.10, 0.90),
            class_labels=("Bad", "Good"), is_leaf=False, split=split,
            child_ids=(1, 2), leaf_reason=None, w_events=w_root,
        )
        left = TreeNode(
            node_id=1, depth=1, parent_id=0, n=40, n_events=(4, 36),
            pd_jeffreys=(0.10, 0.90), pd_final=(0.10, 0.90),
            class_labels=("Bad", "Good"), is_leaf=True, split=None,
            child_ids=(), leaf_reason="max_depth", w_events=w_l,
        )
        right = TreeNode(
            node_id=2, depth=1, parent_id=0, n=60, n_events=(6, 54),
            pd_jeffreys=(0.10, 0.90), pd_final=(0.10, 0.90),
            class_labels=("Bad", "Good"), is_leaf=True, split=None,
            child_ids=(), leaf_reason="max_depth", w_events=w_r,
        )
        model = TreeModel(
            root_id=0, nodes=(root, left, right), method="CRT",
            params_fingerprint="fp-ead-test", class_labels=("Bad", "Good"),
            target_class=1, target_class_index=0,
        )
        pruner = Pruner()
        seq = pruner.sequence(model)
        assert len(seq) == 1
        assert seq[0].alpha == 0.0
        # Verify canonical +0.0 (never negative zero -0.0)
        assert math.copysign(1.0, seq[0].alpha) > 0.0
        # Passing emitted alpha back into prune() must never raise ValueError
        pruned = pruner.prune(model, seq[0].alpha)
        assert len(pruned.nodes) == 1

    def test_session_unprune_restores_exact_tree_when_alpha_zero_collapses(
        self, tmp_path: Path
    ) -> None:
        # Imbalanced credit portfolio (< 20% bad rate): every leaf predicts Good
        # under uniform 0-1 costs, so alpha_1 == 0.0 collapses the full tree to root.
        csv_path = tmp_path / "imbalanced.csv"
        rows = []
        for i in range(240):
            x1 = float(i % 25)
            x2 = float(i % 31)
            bad = 1 if (x1 < 6 and i % 4 == 0) else (1 if i % 29 == 0 else 0)
            rows.append({"target": bad, "x1": x1, "x2": x2})
        pd.DataFrame(rows).to_csv(csv_path, index=False)

        sess = Session(logger=_quiet_logger())
        sess.load_dataset(str(csv_path))
        with pytest.raises(ValueError, match="unprune"):
            sess.unprune()

        sess.fix_spec(target="target", target_class=1, class_labels={0: "Good", 1: "Bad"})
        sess.partition(train_frac=0.7, seed=42, scheme="holdout")
        sess.train("CRT", max_depth=3, min_child_size=10)
        assert sess.active_tree is not None
        full_n = len(sess.active_tree.nodes)
        assert full_n > 1

        # Idempotent no-op when unpruned
        st_noop = sess.unprune()
        assert st_noop.pruned_tree is None

        # prune(0.0) collapses to root because alpha_k == 0.0 under uniform costs
        seq = sess.get_prune_sequence()
        assert any(step["alpha"] == 0.0 for step in seq)
        sess.prune(0.0)
        assert sess.state.pruned_tree is not None
        assert len(sess.active_tree.nodes) < full_n

        # Explicit unprune() restores exact full unpruned tree unconditionally
        st_restored = sess.unprune()
        assert st_restored.pruned_tree is None
        assert st_restored.prune_alpha is None
        assert len(sess.active_tree.nodes) == full_n
        assert any(ev == f"unprune:nodes={full_n}" for ev in st_restored.event_log)
