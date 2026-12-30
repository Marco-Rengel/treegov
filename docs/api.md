# TreeGov Public API

## API stability

The modules and symbols listed here are **public and stable** within
version 1.x. Any change breaks compatibility and requires a major version
bump. Symbols not listed (in particular, those starting with an
underscore) are internal and may change without notice.

## treegov (Canonical Package & Console Entry Points — DEC-84)

- `from treegov import Session, FlowState, PredictorType, TargetType, __version__` —
  top-level canonical package (`treegov/__init__.py`) installing the white-box
  `import_guard` automatically on import and owning `__version__ = "1.0.0rc14"`.
- Subpackages:
  - `treegov.core` — pure white-box analytical layer (`30` modules (`31` `.py` files including `__init__.py`), `0` Qt imports).
  - `treegov.gui` — PySide6 Desktop Workbench (`53` live modules + `__main__.py`, `0` analytical math).
  - `treegov.mcp` — headless local `stdio` MCP adapter (`4` core modules + `entrypoint.py` + `__main__.py`, `45` tools, `0` Qt imports, zero external `mcp` SDK shadowing).
  - `treegov.cli` (`treegov/__main__.py`) — headless CLI demo (`python -m treegov`).
- Console scripts registered in `pyproject.toml` (`[project.scripts]`):
  - `treegov` → `treegov.cli:main`
  - `treegov-gui` → `treegov.gui.app:main` (local launcher: `treegov_gui.py`)
  - `treegov-mcp` → `treegov.mcp.entrypoint:main` (local launcher: `treegov_mcp.py`)

## treegov.core.types

- `SplitConfig` (frozen dataclass) — common contract of the 4 engines.
  - `SplitConfig.bin_edges`: tuple[float, ...] (added in Phase 3.10.b). Stores numeric cutpoints for binned continuous predictors. Empty by default.
- `SurrogateRule` (frozen dataclass, Phase 9.1 — `DEC-53`) — immutable surrogate split metadata (`split: SplitConfig`, `agreement: float`, `majority_agreement: float`, `n_used: int`, `invert: bool`) persisted additively on internal `TreeNode.surrogates` (Breiman et al. 1984 §5.3) without altering `params_fingerprint`.
- `TargetType`, `PredictorType`, `CutKind` (Enums).
- `GovernanceMode` (Enum): `BANKING` (Jeffreys + PD Floor, default) |
  `RESEARCH` (raw k/n, no floor).
  - Note on terminology: The Python Enum class is `GovernanceMode.BANKING`
    (kept for historical fingerprint compatibility and backward
    compatibility). However, in business and GUI documentation, this is
    referred to as 'Regulatory mode' (Modo Regulatorio) because it applies
    to banks, credit bureaus, and any regulated MRM environment. The
    fingerprint stores the string 'BANKING'.
- `MethodName`, `StatisticName` (Literal validation aliases of the contract).

## treegov.core.engine_registry (Phase 9.3, DEC-66)

Declarative white-box engine descriptor and plugin registry (`0` Qt imports, `0` black-box ML imports):

- `EngineParameterSpec` (frozen, slotted dataclass) — typed hyperparameter declaration (`name`, `param_type ∈ {"int", "float", "bool", "enum"}`, `default`, `min_value`, `max_value`, `strict_min`, `strict_max`, `choices`, `step`, `decimals`, `ui_group`, `affects_fingerprint`, `description`, `citation`).
- `EngineDescriptor` (frozen, slotted dataclass) — immutable engine capability and parameter contract (`engine_id`, `display_name`, `family`, `engine_cls_name`, `base_kwargs`, `supports_pruning`, `supports_surrogates`, `supports_costs`, `supports_cost_sensitive_growth`, `supports_priors`, `supports_intervals`, `supports_interactive_split`, `supports_multiclass`, `supports_sample_weights`, `supported_target_types`, `supported_predictor_types`, `advanced_tabs`, `parameters`, `citations`, `icon_name`). Built-in descriptors cover `CHAID`, `CHAID_EXHAUSTIVE`, `CRT`, and `QUEST`.
- `EngineRegistry` — thread-safe registry class holding built-in and custom registered white-box engines.
- `list_engine_descriptors() -> tuple[EngineDescriptor, ...]` — returns all registered descriptors in deterministic order (exposed as JSON dicts via `Session.list_engines()` and MCP tool `list_engines`).
- `get_engine_descriptor(engine_id: str) -> EngineDescriptor` — resolves a registered descriptor by canonical ID (raises `KeyError` / `ValueError` if unknown).
- `register_engine(descriptor: EngineDescriptor, factory: Callable[..., Any]) -> None` and `unregister_engine(engine_id: str) -> None` — register or remove custom post-v1.0 white-box engines cleanly without editing `Session`, `TreeBuilder`, `exporters.py`, `treegov.mcp`, or `AdvancedOptionsDialog`.
- `validate_engine_params(engine_id: str, engine_params: Mapping[str, object] | None) -> dict[str, object]` — fail-fast parameter validation against `EngineDescriptor.parameters`.
- `instantiate_engine(engine_id: str, engine_params: Mapping[str, object] | None = None, *, custom_intervals: Mapping[str, tuple[float, ...]] | None = None) -> Any` — resolves and instantiates a registered engine.
- `descriptor_to_dict(descriptor: EngineDescriptor) -> dict[str, Any]` — serializes a descriptor to a strict JSON-native dictionary, including both mathematical `supported_target_types` and `session_supported_target_types` (`["BINARY", "CATEGORICAL"]`, `DEC-83` `OP-5`, documenting the v1.0 session/MCP scope).

## treegov.core.statistics

- `TestResult` (frozen dataclass): canonical output of a statistical test.
- `pearson_chi2(table) -> TestResult`
- `likelihood_ratio_g2(table) -> TestResult` — Likelihood Ratio chi-square $G^2 = 2 \sum_{O_{ij} > 0} O_{ij} \ln(O_{ij} / E_{ij})$ with exact zero-cell limit and `df = (I - 1)(J - 1)` (Agresti 2013 §3.2.1; Phase 9.3, `DEC-67`).
- `f_oneway(*groups) -> TestResult`
- `brown_forsythe(*groups) -> TestResult`
- `stirling_second_kind(c, r) -> int`
- `kass_multiplier(c, r, *, ordinal) -> int`
- `bonferroni_adjust(p, m) -> float` — evaluates `min(1.0, p * m)` in log space
  (`math.log(p) + math.log(m)`) so arbitrarily large integer multipliers
  (`m > 1.8e308`, e.g. high-cardinality Kass multipliers) never raise
  `OverflowError`, returning `0.0` for `p == 0.0`, `1.0` on saturation, and
  accurate finite values even for subnormal `p` (Block 2E, 20/11/2026;
  `design_decisions.md` §31).

## treegov.core.chaid_engine

- `ChaidEngine(*, alpha_merge=0.05, alpha_split=0.05, exhaustive=False, custom_intervals=None, chi2_method="pearson", allow_split_merged=False, bonferroni_adjust=True)`, `MergeDiagnostics` (with `n_resplits: int = 0`), `MergeStep`, `MAX_INTERVALS` (`= 100`), `validate_custom_intervals(intervals)`
  - Since Block 2E (20/11/2026): rejects non-finite `±inf` in continuous
    predictors and continuous targets, centers continuous targets before
    accumulating sufficient statistics (avoiding catastrophic cancellation),
    handles constant `CONTINUOUS` predictors cleanly under `exhaustive=True`,
    and restricts Exhaustive CHAID final selection to Cochran-valid steps
    whenever at least one exists (while keeping the full merge history in
    `diagnostics.exhaustive_steps`).
  - Since Phase 8.0 — Wave 1 (29/11/2026, `EXT-03`): `validate_custom_intervals(intervals)`
    validates and normalizes per-predictor custom continuous cut points
    (strictly increasing finite floats defining `2..MAX_INTERVALS` bounded intervals).
  - Since Phase 9.3 (16/12/2026, `DEC-67`): `chi2_method ∈ {"pearson", "likelihood_ratio"}`
    selects Pearson $\chi^2$ (`statistic_name="chi2"`) vs. Likelihood Ratio $G^2$ (`statistic_name="g2"`, Agresti 2013 §3.2.1); `allow_split_merged: bool = False` enables Kass (1980 §3.4) re-splitting of merged compound groups in classic CHAID (fail-fast rejected when `exhaustive=True`, with cycle guard); `bonferroni_adjust: bool = True` toggles Kass Bonferroni multiplicity adjustment (when `False`, sets `M=1`, logs a structured MRM warning, enters `params_fingerprint`, and emits an MRM warning in `Session.get_summary()`).

## treegov.core.crt_engine

- `CrtEngine(*, min_impurity_decrease=1e-9, max_exhaustive_cardinality=10, max_surrogates=3, criterion="gini")`, `SurrogateSplit`
  - Since Block 2E (20/11/2026): Gini evaluation normalizes class probabilities
    before squaring and avoids subtraction cancellation under extreme weight
    magnitudes or weight ratios (reverse cumulative sums / direct complement),
    regression centers targets (`y - mean`) before variance evaluation, and
    `surrogate_splits` rejects `±inf` in numeric primary/candidate predictors.
  - Since Phase 9.3 (16/12/2026, `DEC-67`, `DEC-68`, `DEC-70`): `criterion ∈ {"gini", "twoing", "ordered_twoing"}` implements Breiman et al. (1984 §4.3.2–§4.3.3) Twoing (`twoing_gain`) and Ordered Twoing (`ordered_twoing_gain`, honoring true ascending domain class order); supports prior-weighted growth, altered priors, and Generalized Gini Impurity (§4.4) when supplied by `TreeBuilder`; and `surrogate_splits()` computes scale-invariant weighted quadrant agreement $\lambda_w$ (`DEC-70`, superseding `§13.3` while preserving bit-for-bit unweighted parity when `weights=None`).

## treegov.core.quest_engine

- `QuestEngine(*, alpha=0.05, max_exhaustive_cardinality=10,
  bonferroni_family=2, nominal_high_card="rate",
  qda_root_restriction=True)`, `QuestSelection`
  - `bonferroni_family` (int ≥ 1, default 2) — family multiplier in the
    Stage-1 Bonferroni threshold `alpha / (family * J)`. Default 2
    controls the FWER over the two test families (means + variance);
    `1` reproduces the canonical Loh & Shih (1997) single-family
    threshold. See `design_decisions.md` §4.1.
  - `nominal_high_card` (str, default "rate") — strategy for nominal
    predictors with K > `max_exhaustive_cardinality`. `"rate"` uses the
    supervised-rate heuristic (Breiman/C&RT style); `"dummies_lda"`
    (canonical Loh & Shih) is reserved for Phase 3.4 and raises
    `NotImplementedError` if requested. See `design_decisions.md` §4.2.
  - `qda_root_restriction` (bool, default True) — restricts the QDA
    cutpoint (and linear LDA cutpoint) to the inter-means interval. `False`
    accepts any real root (canonical mode), tie-broken by closeness to the
    weighted mean. See `design_decisions.md` §4.3.
  - Numerical & Stage-1 guarantees (Block 2E, 20/11/2026; `design_decisions.md`
    §13.4 & §31): weighted QDA variance uses Kish's unbiased reliability-weight
    divisor `W_k - sum(w_i^2) / W_k` (strictly scale-invariant under
    `w -> c * w`, safe for normalized weights `sum(w) = 1`, exact `n_k - 1`
    parity under uniform weights); QDA roots are solved via Citardauq's stable
    quadratic formula; all returned thresholds are bounded to `[min(x), max(x))`
    so child splits are never empty; and Stage 1 prioritizes finite significant
    statistics so a degenerate predictor with `F = inf` never hijacks valid
    finite predictors (preserving the `"no representable"` warning + `None`
    return only when no finite significant predictor exists).

## treegov.core.imputation

- `TrainOnlyImputer`, `ImputationSpec`
  - Since Block 2E (20/11/2026): both `fit()` and `transform()` reject
    non-finite values (`±inf`) in numeric columns with `ValueError`
    (`design_decisions.md` §31).
  - Since Phase 9.4 (26/12/2026, `DEC-78`): `TrainOnlyImputer.fit()` applies
    deterministic **training-set mode imputation to all `PredictorType.ORDINAL`
    predictors** (both numeric-coded and symbolic), preventing synthetic
    fractional ordinal categories while preserving strict train-only
    anti-leakage and `±inf` rejection.
  - Since Amendment `DEC-83` (28/12/2026, `OP-2`): `TrainOnlyImputer.fit()` and
    `transform()` normalize non-null values of `NOMINAL` and non-numeric
    `ORDINAL` columns with `object`/string or mixed scalar types consistently to
    `str` (leaving pure numeric `ORDINAL` and `NOMINAL` columns untouched),
    paired with `low_memory=False` on full-file CSV reads so `> 100 MB`
    portfolios never split identical numeric-coded categories across chunks.

## treegov.core.tree_builder

- `BASEL_PD_FLOOR_MIN: float = 0.0005` — minimum Basel III CRE 32.4 PD floor
  required for `BANKING` governance classification (Block 2B, 20/11/2026).
- `classify_governance_mode(apply_jeffreys: bool, pd_floor: float | None) -> str` —
  single source of truth for effective governance mode classification
  (`"BANKING"` iff `apply_jeffreys is True` and `pd_floor >= BASEL_PD_FLOOR_MIN`;
  `"RESEARCH"` iff `apply_jeffreys is False` and `pd_floor is None`;
  `"CUSTOM"` otherwise, including `0.0` or legacy `0.0003`; serves as an automatic
  fail-closed safeguard in programmatic Python/MCP workflows while the desktop
  GUI exposes strictly `BANKING` and `RESEARCH`, `DEC-78`).
- `TreeBuilder`, `TreeModel`, `TreeNode`, `BuildContext`, `GrowSeed`, `route_rows`, `SurrogateRule` (re-exported from `treegov.core.types` since Phase 9.1, `DEC-53`), `predict_node_class(pd_vec, cost_matrix=None) -> int` (Phase 9.3, `DEC-68`)
  - Since Phase 9.4 (`DEC-73`, `DEC-79`): `TreeBuilder.prepare(X, y, spec) -> BuildContext`, `TreeBuilder.grow_from(ctx, X, spec, *, seeds, depth_limit, first_node_id) -> tuple[TreeNode, ...]`, and module-level `route_rows(X, idx, cfg)` expose a behavior-preserving seam for interactive tree growth and forced splits; `max_depth=0` is accepted to initialize a valid calibrated root-only leaf (`Node 0`) ready for interactive step-by-step growth without altering any `max_depth >= 1` tree or fingerprint. Each built-in engine (`ChaidEngine`, `CrtEngine`, `QuestEngine`) also provides `score_split(...)` (`DEC-75`) to score analyst-supplied partitions without searching.
  - `TreeNode.gini_impurity -> float` (read-only property, Block 2G,
    20/11/2026): empirical node Gini impurity
    $I_G(t) = 1 - \sum_{k=0}^{K-1} (n_k / n)^2$ computed from raw counts
    (`n_events / n`, Breiman et al. 1984 §4.3; `0.0` if `n <= 0`), avoiding
    Jeffreys/floor distortion and keeping impurity calculations out of
    `treegov.gui` (rendered in `TreeView` as `Impurity (I_G)` to prevent
    terminological collision with discriminatory Gini `2*AUC - 1`).
  - `TreeNode.surrogates: tuple[SurrogateRule, ...] = ()` and `TreeModel.has_surrogates -> bool` (Phase 9.1, `DEC-53`): additive surrogate rules populated during `TreeBuilder.build(...)` when the engine provides `surrogate_splits` and `max_surrogates > 0` (C&RT), with zero impact on split routing or `params_fingerprint`.
  - `TreeNode.predicted_class_index: int | None = None` (Phase 9.3, `DEC-68`): Bayes minimum-expected-cost predicted class index ($\arg\min_i \sum_j C(j, i)\,p(j \mid t)$) populated when non-uniform `cost_matrix` or non-`"training"` `priors` is active, without distorting calibrated `TreeNode.pd_final`.
- `TreeBuilder(..., min_parent_size=None, validation_scheme="holdout", cv_k=None, cost_matrix=None, priors_mode="training", priors_vector=(), adjust_priors_by_costs=False, stratify_by="count")` — keyword-only arguments (extended in Phase 9.1 `DEC-55` and Phase 9.3 `DEC-67`/`DEC-68`/`DEC-70`). `min_parent_size` (`int >= 2` or `None`, `leaf_reason="min_parent"`), `validation_scheme != "holdout"`, non-uniform `cost_matrix`, non-`"training"` `priors_mode`/`priors_vector`, active `adjust_priors_by_costs`, `stratify_by != "count"`, and non-default engine options enter `TreeModel.params_fingerprint` canonically, while defaults are omitted to preserve existing Phase 8.0–9.2 SHA-256 hashes bit-for-bit.
  Since Block 2B, `pd_floor` must be `None` or a finite float in `[0.0, 0.5)`
  (booleans and non-finite values raise `ValueError`).

## treegov.core.exporters

- `export_to_sql(model: TreeModel, imputer: ImputationSpec, *, unseen_policy: str = "exclude", node_id: int | None = None, governance_context: Mapping[str, object] | None = None, include_surrogates: bool = False) -> str` —
  ANSI SQL with nested `CASE WHEN` and `COALESCE` for training-time
  imputation; the fingerprint rides as a leading comment. (Phase
  4.0.a, 31/10/2026; `include_surrogates` added in Phase 9.1, `DEC-53`.)
- `export_to_sql_select(model: TreeModel, imputer: ImputationSpec, *, table_name: str = "scoring_table", unseen_policy: str = "exclude", node_id: int | None = None, node_ids: Sequence[int] | None = None, governance_context: Mapping[str, object] | None = None, include_surrogates: bool = False) -> str` —
  ANSI SQL `SELECT * FROM "<table_name>" WHERE ...` selecting cases routed to the target node(s) with training-fitted `COALESCE` predicates and ANSI double-quoted identifiers. (Phase 9.1, 07/12/2026, `DEC-53`.)
- `export_to_sql_assign(model: TreeModel, imputer: ImputationSpec, *, table_name: str = "scoring_table", score_col: str = "prediction_score", node_col: str = "predicted_node_id", unseen_policy: str = "exclude", node_id: int | None = None, governance_context: Mapping[str, object] | None = None, include_surrogates: bool = False) -> str` —
  ANSI SQL `UPDATE "<table_name>" SET "<score_col>" = CASE ... END, "<node_col>" = CASE ... END;` assigning calibrated `pd_final[0]` and terminal `node_id`, honoring training-fitted `COALESCE` and `unseen_policy`. (Phase 9.1, 07/12/2026, `DEC-53`.)
- `export_to_python(model: TreeModel, imputer: ImputationSpec, *, unseen_policy: str = "exclude", node_id: int | None = None, governance_context: Mapping[str, object] | None = None, include_surrogates: bool = False) -> str` —
  dependency-free Python module (`predict(row: dict) -> float | None`),
  same fingerprint header. (Phase 4.0.a, 31/10/2026; `include_surrogates` added in Phase 9.1, `DEC-53`.)
- `export_to_decision(model: TreeModel, imputer: ImputationSpec, *, unseen_policy: str = "exclude", node_id: int | None = None, node_ids: Sequence[int] | None = None, use_labels: bool = True, governance_context: Mapping[str, object] | None = None, include_surrogates: bool = False) -> str` —
  structured MRM `IF...THEN` rulebook supporting `use_labels=True/False` (human-readable labels vs. raw technical codes/identifiers), multi-node `node_ids`, explicit imputation/`unseen_policy` header, and optional surrogate fallback annotations. (Phase 9.1, 07/12/2026, `DEC-53`.)
- `export_to_markdown(model: TreeModel, *, unseen_policy: str = "exclude", node_id: int | None = None, governance_context: Mapping[str, object] | None = None, include_surrogates: bool = False) -> str` — human-readable
  Markdown report (fingerprint + method + nested decision rules).
  Takes only the model: no imputation is needed because the
  artefact is descriptive, not scoring. (Phase 4.0.b, 01/11/2026; `include_surrogates` added in Phase 9.1, `DEC-53`.)
- `export_model_json(model: TreeModel, *, governance_context: Mapping[str, object] | None = None) -> str` — strict JSON (`allow_nan=False`) structural export of the model, node topology, split rules, and optional governance metadata. (Phase 8.0 — Wave 1, 29/11/2026, `EXT-05`.)
- `export_model_xml(model: TreeModel, *, governance_context: Mapping[str, object] | None = None) -> str` — well-formed UTF-8 XML structural export of the model and optional governance metadata. (Phase 8.0 — Wave 1, 29/11/2026, `EXT-05`.)

Since Phase 9.1 (07/12/2026, `DEC-53`), all six rule exporters (`export_to_sql`, `export_to_sql_select`, `export_to_sql_assign`, `export_to_python`, `export_to_decision`, `export_to_markdown`) accept keyword-only `include_surrogates: bool = False` (failing loudly with `ValueError` if `True` on a model where `model.has_surrogates is False`). When called with defaults (`governance_context=None`, `include_surrogates=False`), `export_to_sql`, `export_to_python`, and `export_to_markdown` remain byte-for-byte identical to the pre-Phase-8.0 contract (`tests/test_exporters.py` 100% untouched).

Since Phase 8.0 — Wave 1 (29/11/2026, `EXT-05`), all exporters accept the additive keyword-only `governance_context: Mapping[str, object] | None = None`.

Since Phase 3.12.a, all three accept the additive keyword-only `node_id`.
`None` (default) preserves the previous whole-tree output. An explicit id
exports that node and its descendants as a new root, without prepending the
path from the original root; an unknown id raises `KeyError`. The global
`unseen_policy` contract is unchanged.

Since Phase 4.0.1.a, `unseen_policy="exclude"` leaves unseen categorical
rows unscored (`NULL` in SQL, `None` in Python).

Since Phase 5.0.c, all three exporters route CHAID continuous splits by
their consolidated `SplitConfig.branches`, not by individual bins: each
branch yields a condition from its real merged-bin interval (H-5.0.c-1;
`docs/design_decisions.md` §16.4).

Since Phase 4.0.1.b, `unseen_policy` accepts `"error"`, `"exclude"`
(default), and `"majority"`. In `"error"` mode, SQL emits `ELSE 1/0`:
fatal on PostgreSQL/SQL Server/Oracle, but `NULL` with a warning on
MySQL/SQLite, where the receiver must filter the row. Python raises
`ValueError` identifying the predictor and the unseen/missing value. In
`"majority"` mode, the fallback is the majority leaf's `pd_final[0]`,
selected via `treegov.core.validation.select_majority_leaf` (maximum physical
`n`, deterministic minimum `node_id` tie-break). The generated Python
functions are annotated `float` in `"error"` and `"majority"` modes; they
remain `float | None` in `"exclude"` mode.

Since Block 2A (20/11/2026; `docs/design_decisions.md` §27), the exporters
enforce strict scoring parity and hardening:
- ANSI SQL double-quoted identifiers (`"..."`) on every predictor column and
  sanitized single-line header comments.
- Preserved numeric vs. text scalar types in categorical `IN (...)` / Python
  tuples and imputation modes.
- Dependency-free `None` and `NaN` handling (`val is None or val != val`) in
  Python imputation and numeric split guards, plus explicit `WHEN >` and
  policy-governed `ELSE` on merged CHAID SQL splits so `NULL` never falls
  into the top bin.
- Fail-fast `ValueError` on non-finite constants (`NaN`/`±inf`), booleans in
  numeric contexts, and cycles in `child_ids`; f-string-free `ValueError`
  emission in Python `"error"` mode.
- Explicit multiclass transparency (`len(model.class_labels) > 2`): SQL and
  Python add a header comment documenting that class index 0 is exported and
  classes `1..K-1` are omitted, while Markdown adds a header note and renders
  the full class probability vector on every leaf (binary `K == 2` output
  contract unchanged).

## treegov.core.scoring

Phase 6.0 public scoring contracts:

- `ScoringBundle` (frozen dataclass) — immutable scoring context containing a
  `TreeModel`, its training-fitted `ImputationSpec`, predictor spec, original
  target classes and class of interest.
- `BatchScoreSummary` (frozen dataclass) — bounded batch metadata: paths,
  fingerprint, policy, chunksize, row/fallback counts and per-predictor
  imputation counts.
- `score_batch_to_csv(bundle, input_csv, output_csv, *, unseen_policy="exclude",
  chunksize=50000, include_rules=True) -> BatchScoreSummary` — scores any
  supported Group 1 tabular input (`.csv`, `.csv.gz`, `.tsv`, `.txt`, `.xlsx`,
  `.parquet`, `.feather`) in chunks via `treegov.core._io_tabular.iter_tabular_chunks`
  (reading string-mode predictors with `dtype=str` and applying frozen
  transforms via `TrainOnlyImputer.from_spec`, `DEC-83` `OP-2` & `DEC-85`),
  preserves input rows/order, and atomically writes `.csv` (with anti-formula
  protection) or `.parquet` (via `pyarrow.parquet.ParquetWriter`). An existing
  output raises `FileExistsError` before the temporary file is created; input
  and output must be different paths, and unsupported output extensions raise
  `ValueError`.
- `ChampionChallengerRequest` and `ChampionChallengerResult` (frozen
  dataclasses) — comparison inputs/outputs, including both bundles, common
  routed count, coverage, six metric rows `(name, champion, challenger,
  delta)` (**delta sign convention:** every `delta` — AUC, Gini, KS, PR-AUC,
  Brier, Brier Skill — is computed as **`challenger - champion`**, so positive
  means Challenger exceeds Champion and negative means Champion exceeds
  Challenger; for Brier score, lower is better so a negative delta favors
  Challenger), and since Phase 8.0 — Wave 1 (29/11/2026, `EXT-09`), additive
  governance metadata fields `champion_governance_mode: str = ""` and
  `challenger_governance_mode: str = ""`.
- `compare_champion_challenger(req) -> ChampionChallengerResult` — applies each
  bundle's frozen imputation and computes AUC, Gini, KS, PR-AUC, Brier and
  Brier Skill on the intersection routed by both models, returning
  `delta = challenger - champion` for each metric. Missing metric values
  and their deltas remain `None`; no champion promotion is performed.

## treegov.core.ecl

Phase 7.0 public IFRS 9 / ECL contracts (hardened in Block 2C, 20/11/2026):

- `ECLConfig(eir: float | None = None)` (frozen dataclass) — immutable
  configuration for the simplified ECL calculation. `eir=None` disables
  discounting; otherwise `eir` must be a non-boolean finite float in annual
  decimal scale with **`eir >= 0.0`** (negative rates are rejected to prevent
  discount factors `> 1`), defining the v1 one-period discount factor
  `1 / (1 + eir)`.
- `ECLRow` (frozen dataclass) — immutable exposure-level result with fields
  `exposure_id`, `stage`, `pd_12m`, `pd_lifetime`, `lgd`, `ead`, `ecl_12m`,
  `ecl_lifetime`, and `ecl_applicable` (`ecl_12m` for Stage 1; `ecl_lifetime`
  for Stages 2 and 3).
- `ECLSummary` (frozen dataclass) — immutable portfolio summary with fields
  `total_ecl_12m`, `total_ecl_lifetime`, `stage_counts` (Stage 1, Stage 2,
  Stage 3), and `total_ecl_staged` (`math.fsum` of `ecl_applicable` across
  exposures: Stage 1 at 12-month horizon plus Stages 2 and 3 at lifetime
  horizon per IFRS 9 §5.5).
- `calculate_ecl(df, pd_column, config) -> tuple[ECLSummary, list[ECLRow]]` —
  validates input types (`pd.DataFrame`, non-empty, `ECLConfig`), non-empty
  `pd_column` not colliding with reserved input columns (`exposure_id`, `ead`,
  `lgd`, `days_past_due`, `pd_initial`, `is_default`), rejects boolean numeric
  columns and `pd_lifetime + 1e-12 < pd_12m`, assigns Stages 1/2/3 with
  deterministic rules, forces **`pd_12m = 1.0` and `pd_lifetime = 1.0` for
  Stage 3** (credit-impaired / default per IFRS 9 §5.5 & Appendix A), and
  computes discounted 12-month, lifetime and staged applicable ECL.
  `pd_lifetime` is optional; when absent, the 12-month PD is reused with an
  explicit `UserWarning`. The input DataFrame is not mutated. This is a
  single-scenario, single-period simplification anchored to IFRS 9 §5.5, not a
  full accounting-compliance engine.

## treegov.core.session_state

- `FlowState` (Enum), `SessionState` (`39` exact fields; Phase 9.2 `DEC-60` added `model_scope` and `univariate_predictor`; Phase 9.3 `DEC-68`/`DEC-70` added `stratify_by: str = "count"`, `priors_mode: str = "training"`, `priors_vector: tuple[float, ...] = ()`, and `adjust_priors_by_costs: bool = False`), `Session`, plus re-exports `save_project`, `load_project`, `validate_project_manifest` from `treegov.core.project_io`.
  - Since Phase 8.0 — Wave 1 (29/11/2026, `BR-06`, `docs/design_decisions.md` §34; extended in Phase 9.1 `§38`, Phase 9.2 `§39`, Phase 9.3 `§40`, and Phase 9.4 `§41`), `treegov/core/session_state.py` is a backward-compatible Facade delegating to eight internal domain modules (`_session_data.py`, `_session_modeling.py`, `_session_structure.py`, `_session_univariate.py`, `_session_validation.py`, `_session_reporting.py`, `_session_interventions.py`, `_session_scoring.py`) and `engine_registry.py` with *validate-then-commit* atomicity, defensive `copy.deepcopy` in `get_cv_report()`, and `0` Qt imports.
- `Session.list_engines() -> list[dict[str, Any]]` and `Session.get_engine_descriptor(engine_id: str) -> dict[str, Any]` — read-only Phase 9.3 Facade methods (`DEC-66`, available from `FlowState.EMPTY`) returning serialized descriptors from `treegov.core.engine_registry`, including `session_supported_target_types` (`["BINARY", "CATEGORICAL"]`, `DEC-83` `OP-5`).
- `Session.univariate_models -> Mapping[str, TreeModel]`, `Session.model_scope -> str`, `Session.univariate_predictor -> str | None` — read-only Phase 9.2 Facade properties (`DEC-56`, `DEC-60`) exposing the persisted univariate model catalog (`MappingProxyType`) and immutable session scope provenance.
- `Session.active_tree -> TreeModel | None` — read-only property returning the
  active model (`state.pruned_tree` when cost-complexity pruning has been
  applied, otherwise `state.tree`; Block 2B, 20/11/2026). All downstream
  analytical consumers (`get_gains_table`, `get_classification_matrix`,
  `evaluate_oos`, `evaluate_oot`, `get_summary`, `get_node_cases`,
  `score_batch`, `compare_champion_challenger`, `export_to_*`, `get_rules`,
  `intervene_node`) operate on `active_tree`.
- `Session.class_labels_dict -> dict[int | str, str]` — read-only property
  returning a dictionary view (`dict(state.class_labels)`) mapping each target
  class value to its human-readable label.
- Nuevos campos de `SessionState` (Fase 2.1.b):
  - `validation_scheme: str = "holdout"`
  - `cv_k: int | None = None`
  - `cv_folds: tuple[tuple[tuple[int, ...], tuple[int, ...]], ...] = ()`
- `Session.describe_dataset() -> (columns, types)` — read-only profile of
  the loaded dataset (types as `PredictorType.name` strings; Phase 2.1).
- `Session.describe_target(target: str) -> dict` — read-only observed value
  counts `{value: count}` for `target` sorted ascending (excluding `NaN`).
  Raises `RuntimeError` if no dataset is loaded or `ValueError` if `target`
  is not present in the loaded dataset.
- `Session.describe_weight_column(col: str) -> dict` — read-only diagnostic
  profile of a candidate sample-weight column returning
  `{"exists": bool, "n": int, "n_nonpositive": int, "n_nan": int}`. Raises
  `RuntimeError` if no dataset is loaded.
- `Session.describe_population_column(col: str) -> dict` — read-only profile
  of a candidate population-filter column returning
  `{"exists": bool, "n": int, "values": tuple[tuple[str, int], ...]}` sorted by
  `(-count, value_str)` (with `"<NaN>"` for missing values). Raises
  `RuntimeError` if no dataset is loaded.
- `Session.describe_all_variables(*, max_categories=200, promote_target=False) -> list[dict[str, object]]` — read-only JSON-safe profiling metadata for every column in the loaded dataset (Phase 9.1, 07/12/2026, `DEC-52`). Preserves original column names (`REM-04`), returns pure Python scalars/tuples (`name`, `role`, `inferred_type`, `current_level`, `n_total`, `n_valid`, `n_missing`, `n_unique`, `is_integer`, `min_val`, `max_val`, `valid_values` sorted by `(-count, value_str)`, `values_truncated`), optionally promotes the active target column to index 0, and never mutates `SessionState` or caches. Raises `RuntimeError` if no dataset is loaded.
- `Session.get_data_preview(n_rows=50) -> dict` — read-only raw preview
  of the loaded CSV (no imputation, no encoding, no split):
  `{"columns": list[str], "rows": list[tuple], "n_total": int,
  "truncated": bool}`. Every cell is a native Python type
  (`int`/`float`/`str`/`bool`) and missing CSV values are returned as
  `None` — no numpy/pandas scalars, JSON-serializable. Without a loaded
  dataset it returns the empty dict (`n_total=0`, `truncated=False`)
  instead of raising `RuntimeError` — conscious divergence from the
  `describe_*` family, see `docs/design_decisions.md` §18.7. (Phase
  3.11.b.1).
- `Session.get_rules(format="markdown", node_id=None,
  unseen_policy="exclude", *, governance_context=None,
  include_surrogates=False, table_name="scoring_table",
  use_labels=True, node_ids=None) -> str | None` — read-only rules facade (Phase
  3.12.a; `governance_context` added in Phase 8.0 — Wave 1, `EXT-05`; extended in Phase 9.1, `DEC-53`). `format` accepts all **6** governed codes (`"sql"`, `"sql_select"`, `"sql_assign"`, `"python"`, `"decision"`, `"markdown"`); `unseen_policy` strictly accepts `"exclude"`, `"majority"`, or `"error"`. Returns `None` without a trained model. Providing both `node_id` and `node_ids` raises `ValueError`. `include_surrogates=True` raises `ValueError` if `active_tree.has_surrogates is False`.
- `Session.get_summary() -> dict | None` — read-only model-act DTO (Phase
  3.12.b; extended in Phase 9.1 `DEC-55` and Phase 9.3 `DEC-67..72`), `None` without a trained model. Top-level keys are `model`,
  `dataset`, `partition`, `governance`, `validation`, `manual_overrides`
  and `event_log`; all values are native Python types. Validation reuses
  the existing OOS/OOT and CV reports. `model.governance_mode` records the
  effective `BANKING`/`RESEARCH`/`CUSTOM` mode. In `"cv"` and `"none"`,
  `partition.n_train` is the population-approved row count and `partition.n_test`
  is `0`; `partition` also includes `has_oos`, `has_cv`, `is_unvalidated`,
  `validation_warning` (`"UNVALIDATED — 100% Training"` when `scheme == "none"`, else `None`),
  and `weight_balance` (when a weight column is active under `holdout`/`cv`, `DEC-70`). `governance` includes `min_parent_size` (`DEC-67`/`DEC-72`), `auto_prune` (`DEC-69`), and `mrm_warnings` (e.g., when CHAID Bonferroni adjustment is disabled, `DEC-67`).
- `Session.get_validation_status() -> dict[str, Any]` — read-only JSON-safe validation status snapshot (Phase 9.1, `DEC-55`; extended in Phase 9.3, `DEC-70`) returning `scheme`, `has_oos`, `has_cv`, `has_oot`, `n_train`, `n_test`, `n_oot`, `is_unvalidated`, `validation_warning`, and `weight_balance` (when weighted under `holdout`/`cv`).
- `Session.get_tree_sample_stats(partition="oos") -> dict[int, dict[str, object]]`
  — read-only per-node sample statistics across `"train"`, `"oos"`, or `"oot"`
  partitions computed without mutating `TreeModel` (Phase 8.0 — Wave 1,
  29/11/2026, `EXT-01`).
- `Session.get_node_cases(node_id=None, *, partition="train", n_rows=50, offset=0, node_ids=None) -> dict`
  — read-only raw cases routed to the requested node (or disjoint `node_ids`)
  and their descendants (Phase 3.12.c; paginated `offset` and multi-node
  `node_ids` added in Phase 8.0 — Wave 1, `EXT-04`). Returns the same native
  DTO shape as `get_data_preview`.
  `partition` accepts `"train"`, `"oos"`, `"oot"` and `"all"`. Displayed
  cells come from the raw CSV (`None` for missing values), while routing
  uses the partition's imputed matrix so missing predictors do not silently
  discard train/OOS/OOT rows. `"all"` routes the raw development frame with
  `unseen_policy="exclude"`. An empty/unloaded partition returns columns,
  no rows, `n_total=0` and `truncated=False`. No model or an unknown node
  raises `ValueError`; an unknown partition also raises `ValueError`.
- `Session.fix_spec(target, spec=None, *, predictors=None, target_class,
  class_labels, weight_col=None, population_col=None,
  population_ok_values=None, cost_matrix=None, intervals=None,
  priors=None, adjust_priors_by_costs=False)` — optional predictor subset filter applied
  inside the backend (Phase 2.1; extended in Phase 9.3 `DEC-68` and Amendment `DEC-83` `OP-4`). `target_class` and `class_labels` are
  **mandatory** as of Phase 3.1: they name the class of interest and the
  label for each target class (see `docs/3.1_design_multiclass.md` §1bis).
  Since Amendment `DEC-83` (`OP-4`, 28/12/2026), binary (`K == 2`) targets
  accept arbitrary non-null, non-boolean 2-class values (such as `'No'`/`'Yes'`,
  `'no'`/`'yes'`, or `1`/`2`), preserving original observed `target_classes`
  while deterministically encoding `target_class -> 1` internally and preserving
  bit-for-bit parity for `{0, 1}` targets.
  `weight_col` (Phase 3.2) declares the sample-weight column;
  `population_col` + `population_ok_values` (Phase 3.3) declare the
  opt-in population filter; `intervals: Mapping[str, Sequence[float]] | None = None`
  (Phase 8.0 — Wave 1, `EXT-03`) declares custom CHAID continuous cut points
  validated via `chaid_engine.validate_custom_intervals` (`MAX_INTERVALS = 100`);
  `priors` (`None` / `"training"`, `"equal"`, or positive vector/mapping summing to `1.0 ± 1e-9`) and `adjust_priors_by_costs: bool = False` (`DEC-68`) configure class priors and Breiman altered priors $\pi'(j)$, enforced fail-fast against `EngineDescriptor.supports_priors`.
- `Session.train(engine, *, target_type=None, max_depth=4, min_parent_size=None, min_child_size=50,
  min_child_weight=None, pd_floor=0.0005, apply_jeffreys=True, engine_params=None)` —
  `engine` accepts an engine instance or any registered engine ID (`"CHAID"` |
  `"CHAID_EXHAUSTIVE"` | `"CRT"` | `"QUEST"` or custom registered engine, `DEC-66`); `pd_floor=None` +
  `apply_jeffreys=False` yields Research mode (Phase 2.1). Since Phase 9.3 (`DEC-67`), `min_parent_size: int | None = None` (`>= 2`, physical rows, `leaf_reason="min_parent"`) enforces a pre-split parent node floor. Since Phase 8.0 —
  Wave 1 (29/11/2026, `EXT-02`), opt-in `engine_params: Mapping[str, object] | None = None`
  forwards validated engine hyperparameters (validated via `engine_registry.validate_engine_params`) without breaking existing callers. Since Block 2D
  (20/11/2026), `target_type: TargetType | str | None = None` auto-resolves
  from `len(state.target_classes)` when `None` (`TargetType.BINARY` for
  `K == 2`, `TargetType.CATEGORICAL` for `K > 2`), accepts strict `"binary"`
  or `"categorical"` strings (case-insensitive; any other string/type raises
  `ValueError`), preserves fail-fast `TargetType` pass-through to
  `TreeBuilder`, and stores the resolved `TargetType` in
  `_last_train_params`. Multiclass targets (K > 2, including string targets
  such as `"Low"/"Mid"/"High"` or `"01"/"02"/"A3"` and negative integers) are
  supported end to end across `partition`, CV, `train`, `evaluate_oos`,
  `get_gains_table`, `get_classification_matrix`, `load_oot` and
  `evaluate_oot`. `min_child_weight` (Phase 3.7.c) is the weighted-mass
  floor per branch, complementary to `min_child_size` (which measures
  physical rows); it is only meaningful when a `weight_col` was declared
  in `fix_spec`. `None` (default) disables the check.
- `Session.grow_and_prune(engine, *, target_type=None, max_depth=None, min_parent_size=None, min_child_size=50, min_child_weight=None, pd_floor=0.0005, apply_jeffreys=True, engine_params=None, se_multiplier=1.0) -> SessionState` — atomic single-step Phase 9.3 workflow (`DEC-69`) that validates `supports_pruning=True`, `validation_scheme ∈ {"holdout", "cv"}`, and `se_multiplier ∈ [0.0, 2.5]`, grows maximal tree $T_{\max}$ (safety ceiling `max_depth=20` when `None`), selects the optimal subtree via Breiman `m-SE` pruning, and commits `tree=T_max`, `pruned_tree=T_selected`, and `prune_alpha=selected_alpha` atomically (`FlowState.TRAINED`).
- `Session.get_gains_table(*, partition="oos", by="leaf", n_buckets=10, tie="preserve", seed=None, hold_training_order=False)` —
  flat DTO of a gains table for a routed partition (Phase 2.4.c.1; extended in Phase 9.1, `DEC-54`).
  Supports K > 2 since Phase 3.5; since Block 2D (20/11/2026), translates
  multiclass targets via `_translate_y_to_internal` before calling
  `build_gains_table` so `n_bad` and index 0 always correspond to
  `target_class` (including string targets; binary `K == 2` unchanged).
  Since Phase 9.1 (`DEC-54`), `hold_training_order=True` on `partition != "train"` locks row order to `training_label_order` via `fixed_label_order`, returning additive keys `hold_training_order` and `training_label_order` (zero-count OOS/OOT leaves emit `n=0`, `bad_rate=math.nan` with monotonic cumulative totals). Under `validation_scheme == "none"`, `partition="oos"` raises `RuntimeError`.
- `Session.get_classification_matrix(*, partition, threshold)` — flat
  DTO of a classification matrix (Phase 2.4.c.1). Supports K > 2 since
  Phase 3.5.c and propagates `tree.class_labels` in canonical order since
  Block 2D (20/11/2026; see the extended entry below).
- `Session.reset_session() -> SessionState` — resets the session completely to `FlowState.EMPTY`, clearing `_df` and all modeling/evaluation/override/univariate caches idempotently from any `FlowState` (audit event `"reset_session"`, `DEC-82`), allowing `load_dataset(new_csv)` to succeed immediately.
- `Session.reset_to_data_loaded()` — back to DATA_LOADED keeping the
  cached DataFrame (no CSV re-read; Phase 2.1).
- `Session.partition(train_frac=0.7, seed=42, *, scheme="holdout", k=5, stratify_by="count")`
  — dataset partitioning (Phase 2.1.b; extended in Phase 9.1 `DEC-55` and Phase 9.3 `DEC-70`). `scheme="holdout"` (default) applies stratified train/test splitting; `scheme="cv"` applies stratified k-fold CV (`_X_train` = 100% of population-eligible data, `_X_test = None`, `cv_folds` populated); `scheme="none"` (`DEC-55`) assigns 100% of population-eligible rows to Training (`train_frac=1.0`, `n_test=0`, `test_idx=()`, `_X_test=None`), fits `TrainOnlyImputer` on Training, records `"validation_scheme": "none"` in `params_fingerprint`, disables `evaluate_oos()`, and preserves full `load_oot()`/`evaluate_oot()` support. `stratify_by ∈ {"count", "weight"}` (`DEC-70`) defaults to `"count"` (Hamilton-Hare physical counts, bit-identical to pre-9.3); `"weight"` requires an active `weight_col` under `holdout`/`cv` and applies deterministic scale-invariant LPT mass stratification (Graham 1969), recording `stratify_by` on `SessionState` and in `params_fingerprint`.
- `Session.get_cv_report() -> dict | None` — read-only DTO of the latest computed cross-validation report (`None` if CV has not been evaluated). Structure: `{"scheme": "cv", "k": int, "metrics_mean": dict, "metrics_std": dict, "metrics_per_fold": list[dict]}`.
- `Session.get_prune_sequence() -> list[dict[str, Any]]` — Read-only method that returns the cost-complexity pruning sequence for the trained model (`state.tree`). Each dictionary contains `alpha` (float), `n_leaves` (int), and `r_subtree` (float). Returns an empty list if the model has no internal nodes. (Phase 3.9; negative-zero clamped in Phase 9.3, `DEC-72`.)
- `Session.get_unpruned_tree_stats() -> dict[str, Any] | None` — read-only summary statistics for the base unpruned tree $T_0$ (`state.tree`): `{"alpha": 0.0, "n_leaves": int, "r_subtree": float, "n_nodes": int, "is_base": True}`, or `None` when no tree is trained.
- `Session.prune(alpha: float) -> SessionState` — applies cost-complexity
  pruning idempotently from the original `state.tree`, stores the result in
  `state.pruned_tree` (activating it via `Session.active_tree`), and
  invalidates stale metrics (`oos_metrics=None`, `oot_report=None`,
  `_cv_report=None`; Block 2B, 20/11/2026).
- `Session.unprune() -> SessionState` — explicit idempotent unprune contract (Phase 9.3, `DEC-72`): restores the original unpruned `state.tree` cleanly (clearing `pruned_tree=None`, `prune_alpha=None`, stale `oos_metrics`/`oot_report`/`_cv_report`/`_auto_prune_report`, and logging `unprune:nodes=<n>`), solving the ambiguity where `prune(0.0)` cannot restore $T_0$ when a weak-link step has $\alpha_k = 0.0$.
- `Session.auto_prune(se_multiplier: float = 1.0) -> dict[str, Any]` — executes Breiman et al. (1984 §3.4.3 / §11.5) automated `m-SE` pruning (`se_multiplier ∈ [0.0, 2.5]`) over Holdout or leak-free K-Fold CV on the active trained tree (fail-fast blocked on `scheme="none"` and engines with `supports_pruning=False`), commits `pruned_tree` and `prune_alpha` atomically, caches `auto_prune_report`, and returns a JSON-safe summary dict (Phase 9.3, `DEC-69`).
- `Session.load_oot(csv_path, *, time_col=None) -> SessionState` — atomically
  validates and loads an external OOT cohort from any Group 1 tabular format
  (`.csv`, `.csv.gz`, `.tsv`, `.txt`, `.xlsx`, `.parquet`, `.feather`; `DEC-85`).
  Permitted from `{FlowState.TRAINED, FlowState.OOT_LOADED, FlowState.OOT_EVALUATED}`
  so sequential OOT cohorts can be evaluated on the same trained model (clearing
  stale `oot_report=None` on commit to `OOT_LOADED`). Enforces all required
  columns (`spec ∪ {target} ∪ {time_col?} ∪ {weight_col?} ∪ {population_col?}`)
  strictly while ignoring extra unreferenced columns cleanly and recording
  `extra_cols_ignored=<n>` in `event_log`. Rejects empty cohorts after
  population filtering, `NaN` or unseen target classes outside
  `state.target_classes` (preserving string/non-int multiclass dtypes since
  Block 2D), non-finite/non-positive OOT weights, and any missing /
  `NaT` values in `time_col` (in development or OOT) before checking
  `t_oot.min() > t_dev.max()`. Failed calls leave `FlowState`, prior `oot_report`,
  and OOT caches untouched (Block 2B/2D, 20/11/2026; `DEC-85`).
- `Session.get_univariate_trees(max_depth=3, *, predictors=None, progress_callback=None, cancel_check=None) -> list[dict[str, Any]]` — multi-scheme univariate tree screening delegated to `treegov.core._session_univariate` (Phase 3.11.c.1; expanded in Phase 9.2, 13/12/2026, `DEC-56`, `DEC-63`, closing `MAY-02`): fits one governed univariate tree per predictor across `holdout` (`eval_basis="oos"`), leak-free per-fold imputed K-Fold `cv` (`eval_basis="cv_kfold"`), or `none` (`eval_basis="in_sample"` with `"UNVALIDATED — In-Sample"` warning); persists fitted `TreeModel` instances in `Session.univariate_models`; supports binary and multiclass ($K \ge 3$) One-vs-Rest evaluation, continuous/categorical `split_summary` (zero `bin_N` labels), deterministic `monotonicity_flag`, cooperative `progress_callback`/`cancel_check` (`UnivariateCancelledError`), and additive backward-compatible keys (`predictor`, `predictor_type`, `gini`, `ks`, `auc`, `gini_std`, `ks_std`, `n_leaves`, `max_depth_actual`, `cut_points`, `split_summary`, `monotonicity_flag`, `eval_basis`, `validation_warning`, `governance_mode`, `params_fingerprint`, `status`).
- `Session.run_univariate_study(*, target_col=None, target_class=None, target_label=None, class_labels=None, predictors=None, spec=None, method=None, max_depth=3, min_child_size=None, min_child_weight=None, validation_scheme=None, train_frac=None, cv_k=None, seed=None, governance_mode=None, pd_floor=None, apply_jeffreys=None, weight_col=None, population_col=None, population_ok_values=None, engine_params=None, intervals=None, progress_callback=None, cancel_check=None) -> list[dict[str, Any]]` — project-level autonomous univariate screening directly from `FlowState.DATA_LOADED` (or any subsequent state) inside an isolated study session without mutating any active multivariate tree (`DEC-59`, `DEC-61`, `DEC-63`).
- `Session.get_univariate_model(predictor: str) -> TreeModel` — returns the persisted univariate `TreeModel` from the active univariate catalog (`DEC-56`).
- `Session.create_univariate_child_session(predictor: str, *, max_depth=None) -> Session` — materializes a standalone inspectable child `Session` stamped immutably with `model_scope="UNIVARIATE"` and `univariate_predictor=predictor`, sharing the read-only DataFrame reference with bit-identical `params_fingerprint` and zero mutation of the parent `Session` (`DEC-57`, `DEC-60`).
- `Session.get_univariate_bins_table(predictors=None, *, logit_eps=None) -> list[dict[str, Any]]` & `Session.export_univariate_bins_csv(output_path, predictors=None, *, logit_eps=None, overwrite=False) -> dict[str, Any]` — consolidated per-leaf bins/leaves table (`predictor`, `predictor_type`, `node_id`, `split_rule`, `n`, `pct_pop`, `n_events`, `pd`, `logit_pd`, `gini`, `ks`, `auc`, `monotonicity_flag`) and atomic, formula-injection-safe UTF-8 LF CSV export (`DEC-59`).
- `Session.get_univariate_rules_bundle(predictors=None, *, fmt="sql", unseen_policy="majority", table_name="dataset", use_labels=True, governance_context=None) -> str` — generates a consolidated multi-predictor rule bundle (`"sql"`, `"python"`, `"decision"`, `"markdown"`) stamped with a single `UNIVARIATE_BUNDLE` `GovernanceStamp` header (`DEC-59`).
- `Session.export_univariate_features(output_path, *, predictors=None, top_n=None, rank_by="gini", max_depth=None, include_pd=True, include_node=False, include_bin=True, include_logit_pd=False, include_target=True, include_id_cols=None, row_scope="all", include_oot_in_all=False, file_format=None, unseen_policy="exclude", sql_output_path=None, table_name="scoring_table", logit_eps=None, overwrite=False) -> dict[str, Any]` & `Session.export_univariate_sql(...) -> str` — leakage-free Training-fitted feature export (`pd_<var>`, `node_<var>`, `bin_<var>`, boundary-safe `logit_pd_<var>` — strictly zero `WOE`/`IV`) to atomic formula-safe CSV, Parquet with governance metadata, and portable ANSI SQL (`CASE WHEN` + Training `COALESCE` + precomputed finite literals verified against SQLite) (`DEC-58`).

## treegov.core._session_univariate (Phase 9.2, DEC-56..64)

Internal delegate module (`0` Qt imports, `0` black-box ML libraries) backing all `Session` univariate screening, study, child-session materialization, consolidated bins, bulk rules, and credit-scoring feature export methods:

- `UnivariateCancelledError(RuntimeError)` — controlled cooperative cancellation exception raised when `cancel_check()` returns `True`, aborting screening cleanly without mutating `SessionState` or committing partial catalogs (`DEC-63`).
- Delegate functions: `get_univariate_trees`, `run_univariate_study`, `get_univariate_model`, `create_univariate_child_session`, `get_univariate_bins_table`, `export_univariate_bins_csv`, `get_univariate_rules_bundle`, `export_univariate_features`, and `export_univariate_sql`.
- `Session.score_batch(csv_path, output_path, *, unseen_policy="exclude",
  chunksize=50000, include_rules=True) -> dict[str, Any]` — public Phase 6
  facade over `treegov.core.scoring.score_batch_to_csv`. Builds a `ScoringBundle`
  from the active tree and training imputer, reads any Group 1 tabular input in
  chunks, writes the scored `.csv` or `.parquet` output atomically (`DEC-85`),
  and returns `BatchScoreSummary` as a plain dict. Requires a trained model and
  a populated imputer cache; does not change `FlowState` or the model. Existing
  output paths are rejected without being overwritten.
- `Session.compare_champion_challenger(evaluation_csv, *,
  challenger_engine=None, challenger_params=None, target=None, weight_col=None,
  unseen_policy="exclude", n_groups=10) -> dict[str, Any]` — trains an isolated
  challenger with a new engine instance and the cloned training parameters plus
  explicit overrides, then evaluates champion and challenger on the common
  routed population. Returns `ChampionChallengerResult` as a plain dict with
  both fingerprints, coverage, metric deltas computed as **`challenger - champion`**
  (positive favors Challenger; negative favors Champion; for Brier score, lower
  is better so a negative delta favors Challenger), and (since Phase 8.0 — Wave 1,
  `EXT-09`) `champion_governance_mode` / `challenger_governance_mode`. The champion, its fingerprint,
  training caches and session state remain unchanged; no promotion is applied.
- `Session.calculate_ecl(csv_path, *, pd_column="pd_current", eir=None) -> dict[str, Any]` —
  Phase 7 facade over `treegov.core.ecl.calculate_ecl`. Requires a trained model
  in **`BANKING`** governance mode (since Phase 8.0 — Wave 1, `EXT-07`, raises
  `ValueError` with `ECL_REQUIRES_BANKING` under `RESEARCH` or `CUSTOM`),
  reads the exposure tabular file (any Group 1 format, `DEC-85`) and returns
  only the bounded summary with
  `total_ecl_12m`, `total_ecl_lifetime`, `stage_counts` and `total_ecl_staged`
  (Block 2C, 20/11/2026). The per-exposure detail is discarded; `FlowState`,
  the tree and the session event log remain unchanged.
- `Session.export_to_sql(*, unseen_policy: str = "exclude", governance_context: Mapping[str, object] | None = None, include_surrogates: bool = False) -> str | None` — wrapper of
  `treegov.core.exporters.export_to_sql` using the trained tree and
  the training-partition imputer. `None` without a trained model;
  `RuntimeError` if the model exists but the imputer cache is empty
  (defensive guard for a broken invariant). (Phase 4.0.c,
  01/11/2026; `governance_context` added in Wave 1; `include_surrogates` added in Phase 9.1, `DEC-53`.)
- `Session.export_to_python(*, unseen_policy: str = "exclude", governance_context: Mapping[str, object] | None = None, include_surrogates: bool = False) -> str | None` — wrapper of
  `treegov.core.exporters.export_to_python`. Same contract as
  `export_to_sql`. (Phase 4.0.c, 01/11/2026; `governance_context` added in Wave 1; `include_surrogates` added in Phase 9.1, `DEC-53`.)
- `Session.export_to_markdown(*, unseen_policy: str = "exclude", governance_context: Mapping[str, object] | None = None, include_surrogates: bool = False) -> str | None` — wrapper of
  `treegov.core.exporters.export_to_markdown`. `None` without a
  trained model; does not require the imputer (the Markdown
  artefact is descriptive, not scoring). (Phase 4.0.c, 01/11/2026; `governance_context` added in Wave 1; `include_surrogates` added in Phase 9.1, `DEC-53`.)
- `Session.export_model_json(*, governance_context: Mapping[str, object] | None = None) -> str | None` and `Session.export_model_xml(*, governance_context: Mapping[str, object] | None = None) -> str | None` — wrappers over `treegov.core.exporters.export_model_json` / `export_model_xml` for the active tree (`None` without a trained model; Phase 8.0 — Wave 1, 29/11/2026, `EXT-05`).
- `Session.intervene_node(node_id, action, payload=None, *, strict_audit=False) -> SessionState` —
  manual intervention entry point (Phase 3.11.d.1; hardened in Phase 8.0 — Wave 1, `EXT-08`; extended in Phase 9.4, `DEC-73`, `DEC-78`). Implemented actions:
  `"prune_branch"` (the node becomes a leaf with `leaf_reason="podado"`,
  its descendants are dropped and the tree is BFS-reindexed via
  `_reindex_tree`, preserving the `node_id == index` invariant),
  `"revert_override"` (delegates to `undo_last_intervention()`), and
  `"redo_override"` (delegates to `redo_last_intervention()`). Timestamps are recorded in ISO-8601 UTC (`%Y-%m-%dT%H:%M:%SZ`, `timezone.utc`), and opt-in `strict_audit=True` enforces structured justification metadata in `payload`. The
  original frozen `TreeModel` is never mutated: a new one is built with
  the canonical fingerprint `<base_fp>-iN` (`N` = override counter, stripping any prior `-i\d+` suffix while preserving `-p` CCP suffixes per `DEC-78`) and the action
  is appended to the immutable `SessionState.manual_overrides` log
  `(timestamp, node_id, action, params_str, fp_before, fp_after)`
  (see `docs/design_decisions.md` §18.9, §34, §41). Requires a trained model
  (`ValueError` otherwise; also if `node_id` is a `bool`, does not exist, or
  is already a leaf). Since Block 2B (20/11/2026), operates on
  `Session.active_tree`, remaps `parent_id` during BFS re-indexing so
  non-root internal nodes in trees of depth ≥ 3 re-index cleanly, and
  invalidates stale artifacts (`pruned_tree=None`, `prune_alpha=None`,
  `oos_metrics=None`, `oot_report=None`, `_cv_report=None`). Unimplemented
  actions raise `NotImplementedError`.
- **Phase 9.4 Interactive Structural Editing, Undo/Redo, Persistence & Sample Breakdown (`DEC-73..80`, delegated via `treegov/core/_session_structure.py`, `_session_interventions.py`, and `_session_reporting.py`):**
  - `Session.list_node_candidates(node_id: int) -> dict[str, Any]` — read-only JSON-safe evaluation of all predictors in `spec` at `node_id` (ranked identically to `best_split`, with observed range/decile or category summaries and capability-driven weighted surrogates $\lambda_w$; `DEC-74`).
  - `Session.grow_node(action: str, node_id: int | None = None, max_additional_depth: int | None = None, *, category: str, reason: str) -> SessionState` — thin audited dispatcher over `grow_one_level`, `grow_branch`, `remove_branch`, and `remove_one_level` (direct methods of the same names are also exposed on `Session`; `DEC-73`).
  - `Session.edit_node_split(action: str, node_id: int, predictor: str | None = None, surrogate_index: int | None = None, split_spec: Mapping[str, object] | None = None, *, category: str, reason: str) -> SessionState` — thin audited dispatcher over `select_predictor`, `select_surrogate`, and `define_split` (continuous `{"thresholds": [...]}`, contiguous ordinal `{"groups": [...]}`, disjoint nominal `{"groups": [...]}`; companion read-only `Session.preview_split(node_id, predictor, split_spec)` validates and returns exact child counts/weights without mutation; `DEC-74`, `DEC-75`).
  - `Session.move_node_sibling(node_id: int, direction: str, *, category: str, reason: str) -> SessionState` — routing-invariant lock-step swap of a categorical or CHAID-binned child with its `"left"` or `"right"` sibling (fail-fast rejected on fixed binary threshold splits; `DEC-73`).
  - `Session.undo_last_intervention() -> SessionState`, `Session.redo_last_intervention() -> SessionState`, `Session.can_undo_intervention -> bool`, and `Session.can_redo_intervention -> bool` — snapshot-based reversible structural edit history appending audited `revert_override` / `redo_override` rows with canonical `<base_fp>-iN` progression (`DEC-73`, `DEC-78`).
  - `Session.restore_persisted_tree(tree, *, pruned_tree=None, prune_alpha=None, manual_overrides=(), model_scope="MULTIVARIATE", univariate_predictor=None, imputer_spec=None, spec=None, target=None, class_labels=None, train_params=None, engine_params=None, apply_jeffreys=None, pd_floor=None, seed=None, validation_scheme=None, train_frac=None, cv_k=None, stratify_by=None, partition=None, weight_col=None, population_col=None, population_ok_values=None, intervals=None, dataset_n_rows=None, df=None) -> SessionState` — restores a `.tgproj` v2 tree directly into `FlowState.TRAINED` (preserving exact `params_fingerprint`, `manual_overrides`, `imputer_spec`, and `dataset_n_rows`) and optionally triggers live cache rehydration when `df` is provided (`DEC-78`, `DEC-79`, `DEC-80`).
  - `Session.rehydrate_live_training_cache(df, *, partition=None, train_params=None, engine_params=None, weight_col=None, population_col=None, population_ok_values=None, intervals=None, dataset_n_rows=None) -> bool` — non-destructively reconstructs live training caches (`_X_train`, `_y_train`, `_last_train_engine`, `_last_train_params`) from a compatible `DataFrame` without modifying or retraining the restored `TreeModel` or `params_fingerprint`, returning `False` gracefully to stay in read-only inspection mode if incompatible (`DEC-80`).
  - `Session.get_node_sample_breakdown(sample: str) -> dict[int, dict[str, object]]` — read-only exact bottom-up per-node row count, `pct_pop`, canonical `class_counts`, `class_rates`, and `event_rate` for `"Testing"` or `"OOT"` (`DEC-79`).
- `Session.get_cv_report() -> dict | None` — returns a defensive `copy.deepcopy` of the cached cross-validation report (`None` if CV has not been evaluated; `MAY-02` immutability fix in Phase 8.0 — Wave 1).
- `Session.fix_spec(..., cost_matrix=None, priors=None, adjust_priors_by_costs=False)` — `cost_matrix` is an immutable $K \times K$ misclassification-cost matrix (rows: actual class; columns: predicted class; diagonal fixed at `0.0`; finite off-diagonal values $\ge 0.0$), stored in `SessionState.cost_matrix` as a tuple of tuples (empty `()` = uniform unit costs). **Active since Phase 9.3 (`DEC-68`, superseding `§18.8`):** governs minimum-expected-cost terminal assignment across all engines (preserving calibrated `pd_final`), cost-sensitive split growth in `CrtEngine` (Generalized Gini / altered priors) and `QuestEngine` (cost-optimal QDA log-prior shift), cost-weighted `Pruner` risk, and **mandatorily enters SHA-256 `params_fingerprint`** whenever non-uniform (uniform/empty costs remain omitted for bit-for-bit backward compatibility). `priors` (`"training"`, `"equal"`, or custom positive vector summing to `1.0 ± 1e-9`) and `adjust_priors_by_costs` (Breiman altered priors $\pi'(j)$) enter `params_fingerprint` whenever active and are rejected fail-fast on engines with `supports_priors=False`.
- `Session.evaluate_oos(*, n_groups=10, unseen_policy="exclude")` — evaluates the active model on the test partition (supports K > 2 since Phase 3.5.c). Since Amendment `DEC-83` (`OP-3`, 28/12/2026), `unseen_policy ∈ {"exclude", "majority", "error"}` defaults to `"exclude"`, excluding unroutable unseen-category rows with a warning, enforcing `n_valid >= 15`, adapting `g_eff` safely, and logging `unseen_excluded=<n>` when exclusions occur. Under `scheme="cv"` (Phase 2.1.b), evaluates across the k folds in `cv_folds` applying `unseen_policy` per fold and returns `scheme`, `k`, `metrics_mean`, `metrics_std`, `metrics_per_fold` (`SessionState.oos_metrics` remains `None`). Under `scheme="none"` (Phase 9.1, `DEC-55`), fails fast with `ValueError` (`UNVALIDATED — 100% Training; load an external OOT cohort instead`).
- `Session.evaluate_oot(*, n_groups=10, weight_oot=True, unseen_policy="exclude")` — supports
  K > 2 since Phase 3.5.c and configurable `unseen_policy ∈ {"exclude", "majority", "error"}`
  since Amendment `DEC-83` (`OP-3`, default `"exclude"`). Same label translation. Works under both `scheme="cv"` (Block 2F) and `scheme="none"` (Phase 9.1, `DEC-55`) without prior `oos_metrics`
  (or after `prune()`), setting `gini_oos=None` and
  `alert_oos="UNDETERMINED"` when no holdout partition exists (when
  holdout exists, computes `gini_oos` over routable rows via the active
  `unseen_policy`); returns `drop=None` (`"UNDETERMINED"`)
  with a warning whenever `gini_train <= 0.0` to prevent sign inversion.
- `Session.get_classification_matrix(*, partition="oos",
  threshold=0.5)` — supports K > 2 since Phase 3.5.c. With K = 2 it
  calls the binary function with the threshold; with K > 2 it calls
  `build_classification_matrix_multiclass` (argmax assignment,
  threshold ignored and recorded as NaN).

## treegov.core.project_io (Phase 8.0 — Wave 1, EXT-11; upgraded to Schema v2 in Phase 9.4, DEC-78..80)

Headless `.tgproj` reproducible project manifest and full tree persistence (`0` Qt imports, zero-pickle JSON; re-exported via `treegov.core.session_state`; supports schema versions `"1.0"` and `"2.0"`):

- `validate_project_manifest(manifest: Mapping[str, object]) -> dict[str, object]` — validates schema version (`"1.0"` or `"2.0"`), ISO-8601 UTC timestamps, SHA-256 dataset/model hashes, tree entries (including optional v2 `tree_snapshot`, `pruned_tree_snapshot`, `prune_alpha`, `manual_overrides`, `model_scope`, `univariate_predictor`, `imputer_spec`, `dataset_n_rows`, `train_params`, `engine_params`, `partition`, `summary_metrics`), and strict finite JSON values, returning a normalized copy.
- `save_project(manifest: Mapping[str, object], path: str | Path) -> Path` — validates `manifest` and writes UTF-8 (no BOM) JSON with `allow_nan=False` atomically via temporary file + `os.replace`.
- `load_project(path: str | Path) -> dict[str, object]` — reads and validates a `.tgproj` v1 or v2 manifest from disk with fail-fast error reporting on corrupt or invalid payloads.
- `serialize_tree_model(tree: TreeModel, *, target: str | None = None, target_type: str | None = None, predictors: Sequence[str] | None = None) -> dict[str, object]` and `deserialize_tree_model(data: Mapping[str, object]) -> TreeModel` — lossless, JSON-safe (`allow_nan=False`) serialization and deserialization of `TreeModel`, `TreeNode`, `SplitConfig`, and `SurrogateRule` structures (`DEC-78`).
- `serialize_imputation_spec(spec: ImputationSpec) -> dict[str, object]` and `deserialize_imputation_spec(data: Mapping[str, object]) -> ImputationSpec` — JSON-safe serialization and deserialization of training-fitted imputation parameters (`means`, `modes`, `fitted_n`) for offline scoring and live cache rehydration (`DEC-78`, `DEC-80`).

## treegov.core.validation

- `OOSMetrics` (frozen dataclass) — multiclass-aware metrics
  container. Fields `hl_stat`, `hl_df`, `hl_p` are Optional as of
  Phase 3.5.a (None in multiclass mode); `hl_groups` remains int.
  Three new fields since Phase 3.5.a, all with empty defaults:
  `ks_pairs: tuple[tuple[int, int, float], ...]`,
  `auc_pairs: tuple[tuple[int, int, float], ...]`,
  `roc_per_class: tuple[tuple[tuple[float, float, float], ...], ...]`.
- `select_majority_leaf(model: TreeModel) -> TreeNode` — single source of
  truth for `unseen_policy="majority"` (Block 2A, 20/11/2026): selects the
  leaf with maximum physical `n` (not weighted) and breaks ties
  deterministically by minimum `node_id`; raises `ValueError` if the model
  contains no leaves.
- `predict_pd(model, X, *, unseen_policy="error")` — returns a 2D
  array of shape (n_rows, K) since Phase 3.1.
- `predict_leaf_assignment(model, X, *, unseen_policy="error")`.
- `compute_oos_metrics(p, y, *, n_groups=10, weights=None)` — the
  input `p` accepts two forms (Phase 3.5.a, decision D15): 1D
  (classic binary path) or 2D with shape (n, K) for multiclass. For
  K = 2, the 2D path reduces internally to column 0 and executes
  the binary path; the caller must pass `y_2d = 1 - y_1d` to
  preserve the uniform "column c ↔ label c" contract. For K > 2,
  `y` must be a 1D array of labels in {0, 1, ..., K-1}. Since Block 2F
  (20/11/2026): strictly validates `p` (non-empty, finite, in `[0, 1]`)
  and `y` prior to integer casting (rejects `NaN`, `None`, `±inf`,
  booleans, strings and fractional floats; binary 1D requires `y` in
  `{0, 1}`); binary Hosmer-Lemeshow uses tie-preserving grouping
  (invariant to row order), external OOS degrees of freedom
  `hl_df = hl_groups = g_eff` (Hosmer, Lemeshow & Sturdivant 2013,
  §5.2.2) and `_HL_EPS = 1e-6` with warning on extreme clipping.

## treegov.core.reporting

- `build_oos_oot_report(st)` — flat OOS/OOT DTO (Phase 2.3.d). Since
  Block 2G (20/11/2026), when `st.oot_report is not None`, precomputes
  `oot["csi_worst_flag"]` in the backend (`None` if `csi` is empty,
  `"UNDETERMINED"` if any CSI value is non-finite, otherwise the `.flag`
  of the covariate with maximum `csi`), eliminating frontend aggregation.
- `GainsRow` (frozen dataclass) — one gains-table line. Extended in
  Phase 3.5.b with 6 additive fields (`n_per_class`, `n_per_class_cum`,
  `n_per_class_decum`, and the weighted siblings `w_n_per_class`,
  `w_n_per_class_cum`, `w_n_per_class_decum`; empty in the binary path)
  and in Block 2G (20/11/2026) with 2 additive cumulative-share fields
  defaulting to `0.0`: `pop_cum_pct` (`n_cum / n_total`) and
  `bad_cum_pct` (`n_bad_cum / n_bad` if `n_bad > 0` else `0.0`),
  populated by `build_gains_table()` for direct consumption by gains
  charts without frontend arithmetic.
- `GainsTableResult` (frozen dataclass) — extended in Phase 3.5.b
  with 5 additive fields: `class_labels`, `n_per_class_global`,
  `w_n_per_class_global`, `ks_pairs`, `auc_pairs`. Empty in the binary
  path.
- `build_gains_table(model, leaf_assignment, y, *, by="leaf",
  n_buckets=10, tie="preserve", seed=None, weights=None,
  fixed_label_order=None)` — dispatch
  by K since Phase 3.5.b. K=2 keeps the pre-3.5.b path (weight-aware
  via `validation._pair_auc_ks`); K>2 uses
  `validation.compute_oos_metrics` with adaptive `n_groups =
  min(10, max(3, n // 5))` and returns ks/auc/gini = None when
  n < 15 (D20). Since Phase 9.1 (`DEC-54`), keyword-only `fixed_label_order: Sequence[str] | None = None` locks row order to the supplied Training sequence, emitting zero-count rows (`n=0`, `bad_rate=math.nan`) safely with monotonic cumulative totals while leaving global discrimination metrics (`ks`, `auc`, `gini`) invariant.
- `ClassificationMatrix` (frozen dataclass) — extended in Phase 3.5.b
  with 12 additive fields (`confusion_matrix`, `n_per_class`,
  `precision_per_class`, `recall_per_class`, `f1_per_class`, `accuracy`,
  and weighted siblings) and in Block 2D (20/11/2026) with additive
  `class_labels: tuple[str, ...] = ()` (empty in `K == 2`, canonical class
  labels in `K > 2`). `accuracy` is populated in both K=2 and K>2. The
  binary fields (`tp`, `tn`, `fp`, `fn`, `precision`, `recall`, `f1`,
  `bad_capture_rate`, `n_good`, `n_bad`) keep their meaning in K>2 by
  grouping the class of interest (index 0) as positive and the rest as
  negative (D19).
- `build_classification_matrix(leaf_assignment, y, pd_per_leaf, *,
  threshold=0.5, weights=None)` — binary, unchanged signature.
  Populates `accuracy` since Phase 3.5.b and `w_accuracy` since
  Block 2F (20/11/2026, exact parity `w_accuracy == accuracy` when
  `weights=None`); rejects `NaN`/non-finite/non-integer values in
  `leaf_assignment` and `y`, and non-finite or out-of-`[0, 1]`
  probabilities in `pd_per_leaf`.
- `build_classification_matrix_multiclass(leaf_assignment, y,
  pd_per_leaf: dict[int, tuple[float, ...]], *, weights=None,
  class_labels=())` — new in Phase 3.5.b; extended in Block 2D (20/11/2026)
  with optional keyword-only `class_labels: tuple[str, ...] = ()` (validated
  for `len(class_labels) == K` when non-empty). Argmax assignment, K×K
  matrix, per-class metrics, accuracy, binary legacy fields from class 0 vs
  rest. `threshold` records NaN. Since Block 2F (20/11/2026): validates
  all `pd_per_leaf` probability components are finite in `[0, 1]` and
  rejects `NaN`/non-integer entries in `leaf_assignment` and `y`.

## treegov.core.stability

- `PSIReport`, `CSIReport`, `GiniDropReport`, `OOTReport`.
- `StabilityMonitor(*, eps=1e-4, renormalize=False)` (`leaf_psi` /
  `covariate_csi` / `report`). Since Block 2F (20/11/2026): validates
  `eps` in `(0, 0.5)` finite (no booleans) and forwards `self.eps` to
  `psi_index`; `leaf_psi` is scale-invariant for OOT weight sums `< 1`
  and rejects empty/zero-mass cohorts; `covariate_csi` uses `(a, b]`
  decile bins (`right=True`), handles constant and all-`NaN` continuous
  predictors, tracks missing values in an explicit `"<MISSING>"` bin
  for both continuous and nominal predictors, and rejects `±inf`.
- `psi_index(expected, actual, *, eps=1e-4, renormalize=False)`,
  `traffic_light(value)`, `gini_drop_alert(drop)`.
  - `eps` (float, default `1e-4`, Block 2F) — finite clip floor in
    `(0, 0.5)` applied before the logarithm (booleans rejected).
  - `renormalize` (bool, default False) — whether to renormalize both
    distributions after the ε-clip. Default `False` preserves the
    signal of vanishing bins (TreeGov convention); `True` is the
    canonical renormalized variant. See `design_decisions.md` §7.4.

## treegov.core.pruning

- `Pruner`, `PruneStep`, `PruneRiskStep`, `AutoPruneResult`, `validate_se_multiplier`
  - Interactive and weighted cost-complexity pruning since Phase 3.9 (wired into `PruneDialog` and `Session.get_prune_sequence()`).
  - Since Phase 9.3 (`DEC-68`, `DEC-69`, `DEC-72`): uses cost/prior-weighted node risk when non-uniform `cost_matrix` or non-`"training"` `priors` is active; clamps IEEE 754 negative-zero noise (`-0.0 → +0.0`) under large sample weights; adds `Pruner.select_by_se_rule(...)` and `Pruner.evaluate_holdout_sequence(...)` for Breiman et al. (1984 §3.4.3) automated `m-SE` (`1-SE`) pruning (`se_multiplier ∈ [0.0, 2.5]`).

## treegov.core.splitting

- `stratified_split(y, train_frac, seed, log=None, *, weights=None, stratify_by="count")` —
  stratified holdout split: Hamilton-Hare physical count allocation (`stratify_by="count"`, default, bit-identical to pre-9.3) or deterministic scale-invariant weighted-mass LPT allocation (`stratify_by="weight"`, Graham 1969; requires strictly positive finite `weights`; enforces Check B2 `>= 2` physical rows per class in train and test; Phase 9.3, `DEC-70`). Rejects `NaN`/missing in `y` with `ValueError` (Block 2F).
- `stratified_kfold(y, k, seed, log=None, *, weights=None, stratify_by="count") -> list[tuple[np.ndarray, np.ndarray]]`
  — deterministic disjoint stratified k-fold CV (`stratify_by="count"` default, or `stratify_by="weight"` via LPT mass balancing across $k$ folds when `weights` is provided; Phase 9.3, `DEC-70`). Rejects `NaN`/missing in `y` with `ValueError`.

## treegov.core.profiling

- `infer_spec(df, target, log=None)`, `MAX_ORDINAL_CATS`

## treegov.core.log_config

- `setup_logging(log_path, level) -> Logger`
- `get_logger(name) -> Logger`

## treegov.core.import_guard

- `install_import_guard()`, `is_installed()`
  - White-box meta-path blocker (`_BANNED_ROOTS`): blocks `sklearn`,
    `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`,
    `catboost` and, since Block 2G (20/11/2026), also `torch`,
    `optbinning`, `scorecardpy`, `tensorflow` and `keras`.
  - Auto-installed idempotently at package/entry-point load in
    `treegov/core/__init__.py`, `treegov/mcp/__init__.py`,
    `treegov/gui/__init__.py`, `treegov_mcp.py` and
    `scripts/validate_uci.py`.

## treegov.mcp (Phase 5.0 — headless MCP layer, extended in Phase 8.0 — Wave 1, Phases 9.1–9.4 & `DEC-82`)

- `treegov.mcp.tools.TOOLS` — registry of **45** frozen `ToolDescriptor`
  entries (`name`, `description`, `method_name`, `min_state`), each
  mapping 1:1 to a public `Session` method/property (Invariant I-4).
  Phases 6.0 and 7.0 added `score_batch`, `compare_champion_challenger`,
  and `calculate_ecl`; Phase 8.0 — Wave 1 (`EXT-10`) added `get_rules`,
  `get_summary`, `get_node_cases`, and `get_cv_report`; Phase 9.1 (07/12/2026,
  `DEC-52`) added tool #32 `describe_all_variables`; Phase 9.2 (13/12/2026,
  `DEC-58`, `DEC-59`) added tools #33–#36 (`export_univariate_features`,
  `run_univariate_study`, `get_univariate_bins_table`,
  `get_univariate_rules_bundle`); Phase 9.3 (16/12/2026, `DEC-66`, `DEC-69`,
  `DEC-71`) added tools #37–#38 (`list_engines` and `grow_and_prune`); Phase 9.4 (26/12/2026, `DEC-76`) added tools #39–#42 (`list_node_candidates`, `grow_node`, `edit_node_split`, `reorder_node_children`); Amendment `DEC-82` (27/12/2026) adds tools #43–#45:
  - **`reset_session`** (`method_name="reset_session"`, `min_state=FlowState.EMPTY`): full session reset back to `FlowState.EMPTY` (clearing cached CSV and all modeling/evaluation/override/univariate caches so a second CSV can be loaded in the same MCP process).
  - **`export_model_json`** (`method_name="export_model_json"`, `min_state=FlowState.TRAINED`): exports the active trained model structure and governance metadata as strict JSON (in-memory string when `output_path=None`, or atomic UTF-8 without BOM write confined to `TREEGOV_MCP_ROOT` with `.json` suffix & anti-overwrite returning a JSON receipt string).
  - **`export_model_xml`** (`method_name="export_model_xml"`, `min_state=FlowState.TRAINED`): exports the active trained model structure and governance metadata as well-formed `<TreeGovModel>` XML (in-memory string when `output_path=None`, or atomic UTF-8 without BOM write confined to `TREEGOV_MCP_ROOT` with `.xml` suffix & anti-overwrite returning a JSON receipt string).
- `treegov.mcp.tools.validate_registry_sync(registered_names: Iterable[str]) -> None`
  — verifies exact **`45 == 45`** 1:1 parity between `TOOLS` and registered
  FastMCP server tool names, raising `ValueError` on any missing or extra
  tool (`EXT-10` / `MAY-05` / `DEC-52` / `DEC-58` / `DEC-59` / `DEC-66` / `DEC-69` / `DEC-76` / `DEC-82`).
- `treegov.mcp.dto._jsonable` — underscore prefix = internal under the
  stability rule above. Invariant I-3: `json.dumps(_jsonable(x),
  allow_nan=False)` never raises (NaN/Inf → None). Enums serialize
  as their `.name` (Phase 5.0.b: `FlowState` rides as `"DATA_LOADED"`
  etc.). Since Block 2C (20/11/2026), dictionary keys are also normalized
  (`np.bool_` → `bool`, `np.integer` → `int`, finite `np.floating` → `float`,
  `enum.Enum` → `.name`).
- `treegov.mcp.server` (Phase 5.0.b; hardened in Block 2C; expanded in Phase 8.0 — Wave 1, Phases 9.1–9.4, `DEC-82`, `DEC-83`, and `DEC-84`, 28/12/2026) — FastMCP server exposing the exact **45**
  registered tools against `treegov.core.session_state.Session` over local `stdio` (`4` core modules + `entrypoint.py` + `__main__.py` in `treegov/mcp/`, `0` Qt, zero shadowing of external `mcp` SDK); SDK pinned
  `mcp>=1.0.0,<2.0.0` (v2 renames FastMCP → MCPServer). `evaluate_oos`
  adapts `n_groups` to the OOS partition size by default (D20 rule) and accepts
  `unseen_policy: str = "exclude"` (as does `evaluate_oot`, `DEC-83` `OP-3`); all
  dict/list outputs go through `_jsonable` (Invariant I-3), every
  `SessionState`-returning tool passes through `_sanitize_session_state(...)`
  (`DEC-83` `OP-1`: strips raw `train_idx`/`test_idx`/`cv_folds` arrays and
  exposes compact scalar counts `n_train`, `n_test`, `n_cv_folds` for 500k+
  portfolios), and session access is guarded by a module-level `threading.RLock`.
  `compare_champion_challenger(...)` returns metric deltas computed strictly as
  **`challenger - champion`** (positive favors Challenger; negative favors
  Champion; for Brier score, lower is better so a negative delta favors
  Challenger). Security and validation contract (Block 2C + Wave 1 + Phases 9.1–9.4 + `DEC-82..84`):
  - **Path confinement (`TREEGOV_MCP_ROOT`):** file-accepting tools
    (`load_dataset`, `load_oot`, `compare_champion_challenger`,
    `calculate_ecl`, `score_batch`, `export_univariate_features`,
    `export_model_json`, `export_model_xml`) confine all paths strictly within the
    existing directory configured by `TREEGOV_MCP_ROOT` (or `Path.cwd()` if
    unset), reject null bytes, symlinks/`..` escaping the root, and enforce strict suffix allowlists (all 7 Group 1 tabular formats `.csv`, `.csv.gz`, `.tsv`, `.txt`, `.xlsx`, `.parquet`, `.feather` for read inputs via `_resolve_tabular_path` (`DEC-85`); `.csv`/`.parquet` for `score_batch` and `export_univariate_features` `output_path`, `.sql` for optional `sql_output_path`, `.json` for `export_model_json`, and `.xml` for `export_model_xml` via `_resolve_output_path`). Output-writing tools block overwriting existing files (`forbid_existing=True`), write atomically UTF-8 without BOM, and `score_batch` blocks `output_path == csv_path`.
  - **Fail-fast parameter validation, `StrictInt`, trained-model guards & parity (`EXT-06..10`, `DEC-52..82`):**
    All integer parameters across `treegov/mcp/server.py` use `pydantic.StrictInt` (rejecting JSON boolean-to-integer coercion at the FastMCP boundary alongside `_validate_int` defense-in-depth); all non-optional trained-model exporters and reporting endpoints (`export_sql`, `export_python`, `export_markdown`, `export_model_json`, `export_model_xml`, `get_oos_oot_report`, `get_gains_table`, `get_classification_matrix`) raise clean `ValueError("[mcp] <tool> requires a trained model")` before invoking backend helpers (eliminating raw Pydantic `input_value=None` output-validation errors); `treegov/mcp/` comments and error strings are 100% English (`DEC-82`).
    `list_node_candidates(node_id)`, `grow_node(action, node_id, max_additional_depth, category, reason)`, `edit_node_split(action, node_id, predictor, surrogate_index, split_spec, category, reason)`, and `reorder_node_children(node_id, direction, category, reason)` expose full Phase 9.4 interactive editing with compact structural receipts and mandatory server-side `BANKING` audit enforcement (`DEC-76`);
    `list_engines()` returns all registered white-box engine descriptors (`DEC-66`);
    `grow_and_prune(...)` executes atomic growth + automated `m-SE` pruning (`max_depth >= 0`, `se_multiplier ∈ [0.0, 2.5]`, `min_parent_size >= 2`, `engine_params` validated against `EngineDescriptor`, `DEC-69`, `DEC-79`);
    `fix_spec(...)` accepts opt-in `priors` (`"training"`, `"equal"`, or custom vector/dict) and `adjust_priors_by_costs: bool = False` alongside `cost_matrix` (`DEC-68`), rejects `population_ok_values=[]`, and coerces class keys safely against observed target classes;
    `partition(...)` accepts `scheme: str = "holdout"` (`"holdout"`, `"cv"`, or `"none"`, `EXT-10` / `DEC-55`), `k: int = 5`, and `stratify_by: str = "count"` (`"count"` | `"weight"`, `DEC-70`);
    `train()` uses `BASEL_PD_FLOOR_MIN` and accepts `max_depth >= 0` (`DEC-79`), opt-in `min_parent_size: int | None = None`, `engine_params: dict[str, Any] | None = None`, `governance_mode: str = "banking"`, `pd_floor: float | None = None`, and `apply_jeffreys: bool | None = None` (`EXT-06`, `DEC-67`);
    `describe_all_variables(max_categories=200, promote_target=False)` returns read-only column profiles (`DEC-52`);
    `get_univariate_trees(max_depth=3, predictors=None)` operates across `holdout`, `cv`, and `none` (`DEC-56`);
    `run_univariate_study(...)`, `get_univariate_bins_table(...)`, `get_univariate_rules_bundle(...)`, and `export_univariate_features(...)` expose full project-level screening, consolidated bins, bulk rules, and leakage-free CSV/Parquet/ANSI SQL export (`DEC-58`, `DEC-59`);
    `evaluate_oos()` propagates fail-fast `ValueError` under `scheme="none"` while `load_oot()`/`evaluate_oot()` remain operational (`DEC-55`);
    `intervene_node()` accepts `strict_audit: bool = False` and supports `action="revert_override"` and `action="redo_override"` with ISO-8601 UTC timestamps (`EXT-08`, `DEC-73`);
    `calculate_ecl()` enforces `ECL_REQUIRES_BANKING` (`EXT-07`);
    `get_gains_table(..., hold_training_order=False)` locks OOS/OOT gains order to Training (`DEC-54`);
    `get_rules(format="markdown", node_id=None, unseen_policy="exclude", include_surrogates=False, table_name="scoring_table", use_labels=True, node_ids=None)` supports all 6 formats and strict `unseen_policy` in `("exclude", "majority", "error")` (`DEC-53`);
    `get_summary()`, `get_node_cases(node_id=None, partition="train", n_rows=50, offset=0, node_ids=None)`, and `get_cv_report()` expose full read-only model inspection parity (`EXT-10`);
    all numeric tool arguments enforce explicit bounds, finiteness (`math.isfinite`), and rejection of `bool`.
  Phase 5.0.c verifies the full four-engine flow and strict JSON output
  end to end (`tests/test_mcp_parity.py`); no public symbol was added.
  `export_sql`, `export_python`, and `export_markdown` accept
  `unseen_policy: str = "exclude"` and `include_surrogates: bool = False` (`DEC-53`)
  and forward them to the corresponding `Session` wrapper.
- `treegov.mcp.entrypoint` — canonical entry point registered as the
  `treegov-mcp` console script (`treegov.mcp.entrypoint:main`; also invoked via
  `python -m treegov.mcp` or thin local launcher `treegov_mcp.py`); installs
  `install_import_guard()` (white-box guardrail) before importing
  `treegov.mcp.server`; requires the `[mcp]` extra.

> **Stability (Phase 5.0.b, 01/11/2026; updated through `DEC-82..91` & `v1.0.0rc13`, 30/12/2026).** The MCP adapter is a stable 1.x public API. The public surface is: `treegov.mcp.tools.TOOLS` (registry of **45** frozen `ToolDescriptor` entries), `treegov.mcp.tools.validate_registry_sync`, `treegov.mcp.dto._jsonable` (JSON-native converter, Invariant I-3), `treegov.mcp.server.app` (FastMCP stdio server), and `treegov.mcp.entrypoint.main` (console script `treegov-mcp`). The SDK dependency is optional (`pip install --pre "treegov[mcp]"`, pin `mcp>=1.0.0,<2.0.0`). The `_jsonable` name keeps its underscore prefix per the stability rule above (internal helper), but its contract is public and covered by tests.

## treegov.gui.view_models & treegov.gui.session_coordinator (Phase 8.0 — Waves 1–4 & Phases 9.1–9.4, Decoupled UI Boundary)

Internal presentation-layer boundary introduced in Phase 8.0 — Wave 1 (29/11/2026; `docs/design_decisions.md` §34) and extended through Wave 4 (`§37`), Phase 9.1 (`§38`), Phase 9.2 (`§39`), Phase 9.3 (`§40`), and Phase 9.4 (26/12/2026; `docs/design_decisions.md` §41) to decouple all v2 GUI panels and MRM dialogs from `treegov.core`:

- `treegov.gui.view_models` (**`0` Qt imports**, **`0` `treegov.core` imports**) — **29** frozen, slotted DTO dataclasses: `GovernanceStamp` (carrying `model_scope` & `univariate_predictor` `DEC-60`), `ActionContext`, `ProjectTreeSummaryDTO` (with synchronized engine identity `DEC-72`), `VariableProfileDTO` (`DEC-52`), `UnivariateRowDTO` (`DEC-56`), `UnivariateBinRowDTO` (`DEC-59`), `NodeViewDTO` (with `predicted_class` `DEC-68`/`DEC-72` and sample breakdowns `DEC-79`), `TreeViewSnapshot`, `DataPageDTO`, `GainsRisksSnapshotDTO`, `SummaryDTO` (with hydrated `validation_info` `DEC-72`), `RulesViewDTO`, `OverrideRowDTO`, `TaskProgressDTO`, `DialogBannerDTO`, `ECLSummaryDTO`, `BatchScoreSummaryDTO`, `ChampionChallengerDTO`, `OOTReportDTO`, `InterventionResultDTO`, `ProjectManifestDTO`, `EngineParameterSpecDTO` (`DEC-71`), `EngineDescriptorDTO` (`DEC-71`), `AutoPruneSummaryDTO` (`DEC-69`/`DEC-71`), plus Phase 9.4 interactive DTOs **`NodeCandidateDTO`**, **`SurrogateCandidateDTO`**, **`NodeCandidatesSnapshotDTO`**, **`SplitPreviewDTO`**, and **`NodeEditCapabilitiesDTO`** (`DEC-77`), alongside literal aliases `ModelScopeLiteral`, `RulesFormatLiteral` (6 formats), `UnseenPolicyLiteral = Literal["exclude", "majority", "error"]`, `ValidationSchemeLiteral = Literal["holdout", "cv", "none"]`, `MonotonicityFlagLiteral`, `EvalBasisLiteral`, and `UnivariateStatusLiteral`.
- `treegov.gui._coordinator_dto_mappers` (internal, **`0` Qt imports**, **`0` `treegov.core` imports**) — pure-Python translation helpers mapping plain session payloads into immutable view-model DTOs (including `build_variable_profiles`, `build_engine_descriptor_dto`, `build_auto_prune_summary_dto`, `build_summary_dto` with live `validation` hydration, interactive node candidate/preview mappers, univariate row/bin mappers, and `model_scope` propagation).
- `treegov.gui.session_coordinator` — sole Qt-to-backend bridge for the v2 GUI:
  - `SessionCoordinator(QObject)` — manages multi-tree sessions via `_sessions: dict[str, Session]`, exposes **13** Qt `Signal`s, engine descriptor discovery (`list_engine_descriptors`, `get_engine_descriptor`), `.tgproj` v2 project persistence & non-destructive live cache rehydration (`build_project_manifest`, `save_project`, `open_project`, `set_project_display_name`, `suggested_project_filename`), multi-tree lifecycle (`create_tree_session`, `select_active_tree`, `rename_tree`, `duplicate_tree`, `delete_tree`), inspection helpers (`dataset_path`, `get_governance_stamp`, `is_stale_eval`, `is_pruned`, `get_prune_alpha`, `get_variable_profiles`), interactive node-level editing & undo/redo (`get_node_candidates`, `preview_split`, `get_node_edit_capabilities`, `edit_node_structure`, `undo_intervention`, `redo_intervention`), project-level univariate screening & promotion (`describe_project_target`, `get_default_univariate_study_config`, `run_project_univariate_study`, `has_project_univariate_study`, `get_cached_project_univariate_study`, `set_project_univariate_selection`, `get_project_univariate_stamp`, `get_project_univariate_bins`, `export_project_univariate_bins_csv`, `get_project_univariate_rules_bundle`, `promote_project_univariate_trees`, `export_project_univariate_features`, `export_project_univariate_sql`, `get_univariate_trees`, `get_univariate_rows`, `promote_univariate_trees`, `export_univariate_features`, `export_univariate_sql`), and DTO-typed analytical methods (`run_wizard_pipeline`, `get_tree_snapshot`, `evaluate_oos`, `load_oot`, `load_and_evaluate_oot`, `get_data_page`, `get_gains_risks`, `get_summary`, `get_rules`, `export_model_json`, `export_model_xml`, `get_override_rows`, `intervene_prune_branch`, `get_prune_sequence`, `prune_tree`, `unprune_tree`, `auto_prune`, `grow_and_prune`, `calculate_ecl`, `score_batch`, `compare_champion_challenger`, `compare_project_trees`).
  - `CoordinatorTaskWorker(QObject)` — background worker synchronized via `threading.RLock` with cooperative cancellation (`threading.Event`) and signals (`started`, `progress`, `finished`, `cancelled`, `failed`).

## treegov.gui Live Module Architecture — 53 Modules Across Layers L0–L4 (Phase 8.0 & Phases 9.1–9.4 Completed)

Internal presentation-layer modules implementing the v2 GUI architecture across Phase 8.0 (`§34`–`§37`), Phase 9.1 (`§38`, `DEC-52..55`), Phase 9.2 (`§39`, `DEC-56..65`), Phase 9.3 (`§40`, `DEC-66..72`), and Phase 9.4 (`§41`, `DEC-73..81`; **`53` live modules** total in `treegov/gui/`). Strict per-file L0–L4 AST isolation (`tests/test_packaging.py::test_treegov_gui_strict_l0_l4_isolation` and `tests/test_gui_smoke.py`): zero `numpy`/`pandas`/`scipy` imports outside coordinator/mapper boundaries, zero production `assert` statements, zero inline hex colors outside `PALETTES`, and `treegov.core` imports restricted exclusively to `treegov/gui/__init__.py` (`import_guard`), `treegov/gui/app.py` (`log_config`), and `treegov/gui/session_coordinator.py` (`session_state`, `tree_builder`):

- **Layer L0 — Bootstrap, Visual System, Duotone Iconography (`47` SVGs) & Official Brand Identity (`resources/brand/`), Tri-State i18n, and Clipboard (`6` modules):**
  - `treegov.gui.__init__` — package version (`1.0.0rc14`) and automatic white-box `import_guard` installation.
  - `treegov.gui.app` — QApplication bootstrap, global brand icon (`load_brand_icon`), `treegov.gui` excepthook, CI auto-quit, and default launch of `WorkbenchShell`.
  - `treegov.gui.theme` — exposes `SEMANTIC_TOKENS_V2` (WCAG 2.1 AA semantic tokens across `"light"` and `"dark"` in `PALETTES`, plus vector checkmark/radio/spinbox SVG token substitution), pure-Python contrast helpers `relative_luminance` and `contrast_ratio`, plus `available_themes()`, `render_stylesheet()`, `apply_theme()`, and `apply_palette()`.
  - `treegov.gui.icons` (`DEC-48`, `DEC-65`, `DEC-81`) — exposes `ALL_ICON_NAMES` (**`47`** exact duotone / semantic SVGs under `treegov/gui/resources/icons/`, verified by `test_svg_icons_inventory_47`), `BRAND_DIR` (`treegov/gui/resources/brand/`: tokenized 7-hollow-node `treegov_mark.svg`, official transparent Light/Dark lockups `treegov_logo.png` / `treegov_logo_dark.png`, and vector widget SVGs), HiDPI cached `load_icon(...) -> QIcon`, theme-aware brand helpers `load_brand_icon(theme="light") -> QIcon` and `load_brand_pixmap(...) -> QPixmap`, plus `clear_icon_cache()` and `icon_cache_size()`.
  - `treegov.gui.i18n` — strict tri-state `tr_term(concept: str, mode: str) -> str` (`"BANKING"` / `"RESEARCH"` / `"CUSTOM"`, `VALID_GOVERNANCE_MODES`, `DEC-33`), exact **`EN=1,668 == ES=1,668`** key parity (`0` AST duplicates), and idempotent `disconnect_language_bus(slot)` (`MAY-04`).
  - `treegov.gui.clipboard_utils` (`DEC-08`, `REM-02`, `MAY-01`) — `sanitize_spreadsheet_cell`, `format_table_to_tsv`, `copy_table_to_tsv`, and `install_table_copy_shortcut` for locale-independent, formula-injection-safe `Ctrl+C → TSV` table copy.
- **Layer L1 — Pure DTOs & Pure Translators (`2` modules):**
  - `treegov.gui.view_models` (**`29` frozen DTOs**) and `treegov.gui._coordinator_dto_mappers`.
- **Layer L2 — 5-Step `ModelWizard` & Descriptor-Driven Advanced Options (`10` flat modules, `DEC-47`, `DEC-52`, `DEC-55`, `DEC-71`, `DEC-72`, `DEC-78`, `DEC-79`, `DEC-81`):**
  - `treegov.gui.model_wizard`, `treegov.gui.algorithm_step` (scalable 2-column Master-Detail Algorithm Catalog driven by `EngineDescriptorDTO`, no engine pre-selected by default `DEC-81`), `treegov.gui.data_variables_step` (modal Population Filter category selector `DEC-79`/`DEC-81`), `treegov.gui.predictors_step` (exclusive dual-list `Intervals` action with active-interval badge `DEC-81`), `treegov.gui.validation_step` (`#rbSchemeNone`, `#unvalidatedSchemeWarning`, `#comboStratifyBy` with weight-requirement hint), `treegov.gui.governance_step` (strict 2-mode `BANKING`/`RESEARCH` cards + `max_depth` `0..20` `DEC-78`/`DEC-79`), `treegov.gui.define_variable_dialog`, `treegov.gui.intervals_dialog`, `treegov.gui.advanced_options_dialog`, and `treegov.gui._advanced_tabs` (`GenericEngineTab`, single-layer table spinboxes).
- **Layer L2 — Interactive Tree Canvas, Node Editing Dialogs, Selection, Context Menu, and TreeMap (`11` modules, `DEC-46`, `DEC-49`, `DEC-51`, `DEC-77..81`):**
  - `treegov.gui.node_item` (true per-node `Testing`/`OOT` breakdowns `DEC-79`, predicted-class shading), `treegov.gui.tree_canvas` (atomic `_CanvasLabelItem` `DEC-80`, `NoFrame` borderless view), `treegov.gui.selection_controller`, `treegov.gui.node_context_menu`, `treegov.gui.tree_map`, `treegov.gui.terminal_rule_dialog`, plus Phase 9.4 interactive modules: **`treegov.gui.mrm_justification_strip`** (`MrmJustificationStrip` with live character counter & `QuickJustificationDialog`), **`treegov.gui.select_predictor_dialog`**, **`treegov.gui.select_surrogate_dialog`**, **`treegov.gui.define_split_dialog`**, and **`treegov.gui._define_split_editors`** (continuous thresholds, 4-column ordinal boundary table `REM-08`, and nominal multi-group editor `REM-09`).
- **Layer L2 — Four Executive Analytical Panels & Safe Exporters (`6` modules, `DEC-51`, `DEC-53..55`, `DEC-60`, `DEC-72`, `DEC-81`):**
  - `treegov.gui.data_viewer`, `treegov.gui.summary_panel`, `treegov.gui.gains_risks_panel` + `treegov.gui.gains_charts` (**5 executive MRM diagnostic charts**: `Cumulative Gains` net-gain wedge, `KS Curve`, `ROC / AUC & Gini`, `Response Rate`, `Lift` with Dark-Mode contrast, individual/composite PNG copy, and bidirectional `Gains ↔ TreeMap ↔ TreeCanvas` sync `DEC-81`), `treegov.gui.rules_panel`, and `treegov.gui.export_utils`.
- **Layer L2 — Seven Pure MRM Dialogs, 2-Tab Univariate Screening Studio & Institutional Help Suite (`8` modules, Wave 4A + Phases 9.2–9.4):**
  - `treegov.gui.prune_dialog`, `treegov.gui.univariate_dialog` (2-tab configuration `Variables | Parameters` with inline Holdout % & CV folds + 2-tab inspector `Bins / Leaves | Rule Preview` `DEC-81`), `treegov.gui.univariate_export_dialog`, `treegov.gui.batch_scoring_dialog`, `treegov.gui.champion_challenger_dialog` (non-modal with CSV/Markdown report export), `treegov.gui.ecl_dialog`, `treegov.gui.manual_override_dialog` (non-modal), and **`treegov.gui.help_dialogs`** *(Phase 9.4, `DEC-81`; extended in `DEC-92A`)* providing `KeyboardShortcutsDialog` (`F1`), `GovernanceGuideDialog` (`BANKING` vs. `RESEARCH`), `NodeColorsGuideDialog` (`BANKING` relative-risk header bands vs. `RESEARCH` neutral header, `DEC-92A`), searchable `AcademicReferencesDialog` (`26+4` clickable DOI/official URLs), and localized `QMessageBox`/`QDialogButtonBox` helpers.
- **Layer L3 — Multi-Tree Workbench Shell & Decoupled Wiring (`9` modules):**
  - `treegov.gui.action_registry`, `treegov.gui.project_explorer` (project rename & save-as context actions), `treegov.gui.properties_hud` (sample-synchronized metrics & full `<base_fp>-iN` fingerprint), `treegov.gui.workbench_shell` (`540/550 L`, `Split Side-by-Side` placeholder retired), `treegov.gui._shell_menus` (`543/545 L`), `treegov.gui._shell_workspace` (`447/500 L`), `treegov.gui._shell_wiring` (transparent Light/Dark `AboutTreeGovDialog`), `treegov.gui._shell_mrm_wiring`, and **`treegov.gui._shell_interactive_wiring`** *(new in Phase 9.4, `439/450 L`, `DEC-77`)* managing interactive dialog launchers and reversible `_StructuralEditCommand` `QUndoStack` synchronization.
- **Layer L4 — Single Backend Coordinator Boundary (`1` module):**
  - `treegov.gui.session_coordinator` (detailed above).

---

Nota (Fase 2.1.b, 03/11/2026): dos cambios en la capa de
presentación, sin alterar la API pública del backend. (a) El paquete
`treegov.gui` instala el guardrail de imports de
`treegov.core.import_guard` en su `__init__` (idempotente; bloquea
sklearn/statsmodels/xgboost/lightgbm/catboost también en procesos
GUI). (b) Nuevo helper interno
`treegov.gui.icons.load_icon(name: str, theme: str = "light") -> QIcon`
que carga SVG de Bootstrap Icons v1.11.3 (MIT) desde
`treegov/gui/resources/icons/`. Sustituye los iconos
`QStyle.StandardPixmap` en toolbar y wizard. Ninguno de los dos es
parte de la API pública del backend; se documentan aquí por
completitud de la capa de presentación.

## Cross-reference — design decisions

For the rationale behind the API's behaviour (defaults, invariants,
governance modes, non-canonical choices), see
[`docs/design_decisions.md`](design_decisions.md). That document
explains, for each public symbol, the design choices it embodies.

In particular:
- `GovernanceMode.BANKING` vs `RESEARCH`: `design_decisions.md` §0.3.
- `predict_pd(unseen_policy="error")` default: `design_decisions.md` §7.6.
- `SplitConfig` invariants: `design_decisions.md` §1.3.
- Fingerprint composition: `design_decisions.md` §10.1, §10.2.
- QUEST Bonferroni family and other canonical deviations:
  `design_decisions.md` §11.
- `compute_oos_metrics` input contract and `OOSMetrics` field
  additions: `docs/3.5_design_multiclass_weighted_reports.md` §2.0
  (D15), §2.4 (D16), §2.7 (D17).
- Reporting dispatch by K, superset DTOs, adaptive n_groups:
  `docs/3.5_design_multiclass_weighted_reports.md` §3.1 (D18, D20),
  §3.3 (D19).
- Session-level multiclass unblocking and label translation:
  `docs/3.5_design_multiclass_weighted_reports.md` §4 (Gini Drop),
  §5 (Session changes).
- Multiclass formulas (Hand & Till AUC, worst-case KS, Brier with
  1/2 factor, blocked Hosmer-Lemeshow, PR-AUC micro, K×K matrix,
  adaptive n_groups): `docs/methodology.md` §8.11 to §8.14.

> **Note:** this list reflects the stable 1.x public API through Phase 7,
> Phase 3.12, Phase 2 MRM Audit Remediation (Blocks 2A–2I, `v1.0.0rc9`,
> 16/16 `CRIT` + `MEN-05` closed), **Phase 8.0 Completed (Waves 1–4)**,
> **Phase 9.1 Completed (`DEC-52..55`)**, **Phase 9.2 Completed (`DEC-56..65`)**,
> **Phase 9.3 Completed (`DEC-66..72`)**, **Phase 9.4 Completed (`DEC-73..81`)**,
> **Amendment `DEC-82` (27/12/2026)**, **Amendment `DEC-83` (28/12/2026,
> large-scale 30k–595k hardening)**, **Amendment `DEC-84` (28/12/2026,
> canonical `treegov/` package namespace & console scripts `treegov` /
> `treegov-gui` / `treegov-mcp`)**, and **Pre-v1.0.0 Audit Remediation
> (`DEC-91`, `v1.0.0rc13`, 30/12/2026)**:
> `treegov/core/_session_structure.py` (`30` modules (`31` `.py` files including `__init__.py`), `0` Qt),
> `Session.reset_session()`, `TreeBuilder` `prepare`/`grow_from` seam and
> `max_depth=0`, `ORDINAL` mode imputation, `.tgproj` full tree persistence
> and non-destructive live cache rehydration, canonical `<base_fp>-iN` overrides,
> reversible snapshot undo/redo, exact per-node `Testing`/`OOT` breakdowns,
> real desktop XML/JSON model export wiring, arbitrary non-null 2-class binary
> targets, configurable `unseen_policy` on OOS/CV/OOT, `low_memory=False` +
> categorical normalization, `session_supported_target_types`, explicit
> `challenger - champion` deltas, **`45` MCP tools** (`4` core `treegov/mcp/`
> modules + `entrypoint.py` + `__main__.py`, `45 == 45`, compact `SessionState`
> payloads, `StrictInt`, trained-model guards, 100% English), **`29` frozen
> DTOs** in `treegov.gui.view_models`, **`53` live `treegov/gui/` modules** +
> `__main__.py` (`workbench_shell.py = 540 L`, `_shell_workspace.py = 447 L`,
> `_shell_menus.py = 543 L`), **`47` exact duotone SVGs** + official
> transparent Light/Dark brand lockups & GitHub banners, **`EN=1,668 ==
> ES=1,668`** parity (`0` duplicates), and release candidate **`1.0.0rc14`**
> without breaking 1.x analytical compatibility.

*Generated against the actual `__all__` of each module (verified at Phase
2.1 and maintained through Phase 9.4). `log_config` and `import_guard` declare no
`__all__`; the listing is their canonical public API (only non-underscore
functions). `treegov.gui` is the presentation layer (no analytical logic); its
53 live modules across Layers L0–L4 are internal to the desktop GUI and
summarized above for architectural completeness.*

Nota (Fase 3.10.a): La clase `TreePanel` expone ahora los métodos públicos `zoom_in()`, `zoom_out()` y `zoom_fit()` para que la `QToolBar` de `MainWindow` pueda controlar la vista sin acceder a atributos privados.

Nota (Fase 3.11.a.1, 24/10/2026): fase puramente visual (frontend: layout clásico, nodos QPainter, tema forzado vía QPalette, copia TSV en tablas). No alteró la superficie de la API pública: `treegov/core/` intacto y ningún módulo de `treegov.gui` ganó símbolos públicos nuevos (el método de copia TSV es privado: `ReportsPanel._copy_selection_to_clipboard`).

Nota (saneamiento post-auditoría externa, 25/10/2026): sin cambios de firma pública. Tres correcciones de coherencia interna con reflejo en este documento: (a) el sufijo del fingerprint de `Session.intervene_node` pasa de `-pN` a `-iN` (ver arriba); (b) el routing por `bin_edges` (`TreeBuilder._partition`, `predict_leaf_assignment`) y el binning de `ChaidEngine` usan `np.digitize(..., right=True)` — convención `(a, b]` ya documentada en `methodology.md`; (c) la pestaña Costs del wizard (interna, fuera de la API pública) es ahora N×N dinámica (`AdvancedOptionsDialog(n_classes=...)`), alineada con la validación N = nº de clases de `Session.fix_spec(cost_matrix=...)`.

Nota (Fase 3.6.e, 25/10/2026): terminología dinámica por modo de gobernanza. El frontend gana el resolvedor `tr_term(concept: str, mode: str) -> str` en `treegov/gui/i18n.py` (mapea `concept` a la clave `term_{banking|research}_{concept}`; paridad EN/ES). Es interno de la GUI (no forma parte de la API pública del backend, que sigue emitiendo los mismos campos de DTO: `pd`, `bad_rate`, `n_bad`, …). Los paneles `ReportsPanel`, `MetricsPanel` y `TreePanel` exponen `set_governance_mode(mode)`; el modo visible queda atado al `GovernanceMode` congelado en el `params_fingerprint` del modelo entrenado (sin toggle en caliente). En BANKING las etiquetas visibles son bit a bit idénticas a las anteriores a la fase (diseño `docs/3.6.e_design_non_banking.md` §5).

Nota (Fase 3.12, 14/11/2026): la API pública de consulta gana `get_rules`,
`get_summary` y `get_node_cases`; los exportadores ganan el filtro aditivo
`node_id=None`. Los nuevos contratos de partición, subárbol y DTO nativo se
documentan en `treegov.core.session_state` y su justificación en
`docs/design_decisions.md` §26.

Nota (Bloque 2D, 20/11/2026): en la capa de presentación interna (`treegov.gui`,
Sala Limpia), `ModelWizard.current_config()` expone `"target_type"` (`"BINARY"`
o `"CATEGORICAL"` como string plano) y rechaza con `ValueError` el esquema
`"NONE"` (radio `"No validar"` deshabilitado conforme a SR 11-7);
`AdvancedOptionsDialog` valida estrictamente celdas finitas `>= 0` y devuelve
`()` ante tablas todo-ceros; `GovernancePage` limpia `_cost_matrix` al cambiar
el target y muestra el esquema CV real (`k=<cv_k>`) en su resumen HTML
escapado; `ReportsPanel` renderiza la matriz $K \times K$ completa con
etiquetas reales en UI y exportación HTML cuando $K \ge 3$ (paridad `2 × 2`
intacta para $K = 2$). Ver `docs/design_decisions.md` §30.

> **Maintenance:** this document must be updated after any phase that adds
> public modules. See `docs/audit_log.md` for the history.
