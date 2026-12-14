<p align="center"><img src="docs/assets/treegov_logo.png" alt="TreeGov — Risk Segmentation Workbench" width="460"></p>

<p align="center">
  <strong>v1.0.0rc9</strong> ·
  <a href="LICENSE">Apache 2.0</a> ·
  <strong>778/778 tests passing</strong> ·
  <strong>36 MCP tools</strong> ·
  Python 3.11+ · PySide6<br/>
  <strong>English</strong> · <a href="README.es.md">Español</a>
</p>

> **Regulatory & Methodological Notice.** TreeGov is under technical Model Risk Management (MRM) validation. **Restricted use: technical MRM validation only — not certified for regulated banking production without independent institutional validation, formal approval, and integration into the institution's model governance framework.**
>
> - **100% Local Data Scope:** TreeGov is developed exclusively with public datasets (German Credit, UCI) and synthetic data; zero real data is ever sent to third-party AI APIs. In end use, datasets, training runs, and exports remain strictly on the analyst's machine with zero telemetry or remote calls. Treat `DEBUG` logs, exported HTML/Summary reports, and scored CSVs produced from real portfolios as confidential material.
> - **Prudential PD vs. IFRS 9 PIT Boundary:** In `BANKING` mode, TreeGov applies Jeffreys smoothing and the **BCBS CRE 32.4** prudential PD floor (≥ 0.05% non-sovereign) for IRB rank-ordering and segmentation. This prudential PD is **explicitly distinct from unfloored Point-in-Time (PIT) accounting PD** required under **IFRS 9 §5.5 / Appendix A**. TreeGov's IFRS 9 ECL calculator (`PD × LGD × EAD`) is a simplified, single-period, single-scenario engine and does not certify full accounting compliance.

---

## Executive summary

TreeGov is an open-source, **Clean-Room** analytical workbench for building, validating, and auditing decision-tree models in regulated risk environments and transparent scientific research. It fills the gap left by discontinued classic visual tree stations while addressing the governance deficit of general-purpose scripting libraries: unlike closed corporate suites or black-box machine learning frameworks, TreeGov embeds regulatory traceability (SR 11-7 / OCC 2011-12, BCBS CRE 32.4, EBA/GL/2017/16, IFRS 9) directly into its data structures, numerical routines, desktop workbench, and local MCP interface.

The platform implements four white-box decision-tree engines — **CHAID** (classic and **Exhaustive CHAID**), **C&RT**, and **QUEST** — where every statistical formula is written explicitly in auditable Python and traced to its original peer-reviewed publication (`24` academic references + `4` regulatory standards). Governance is explicit and never silent through three states (`BANKING`, `RESEARCH`, and `CUSTOM`): regulatory banking mode enforces Jeffreys estimation and prudential PD floors, research mode emits raw empirical probabilities with domain-neutral terminology for health, biology, or social sciences, and any custom parameter deviation is cryptographically stamped in the model fingerprint.

---

## Philosophy

> *"Python gives you the engine. TreeGov gives you the engine, the brakes, the dashboard, the seatbelt, and the maintenance log. Which would you choose for a model that will be audited by the regulator?"*

Model governance in TreeGov is not a reporting layer bolted on after training; it is an architectural invariant woven into every component. Beyond embedding MRM controls inside the workbench, **the software itself is engineered under MRM discipline**: formal design audits before code, human-in-the-loop review, adversarial verification against hand-calculated mathematical oracles, and immutable traceability for every release.

TreeGov is a strict **Clean-Room** reimplementation derived exclusively from academic literature (Kass, Biggs et al., Breiman et al., Loh & Shih) and documented classic tree-station methodology (circa 2001), guaranteeing algorithmic independence and end-to-end auditability (`docs/design_decisions.md` §0.5).

*Read the full project philosophy → [docs/philosophy.md](docs/philosophy.md) · [Español](docs/philosophy.es.md)*

---

## What is TreeGov?

TreeGov is a desktop and programmatic decision-tree workbench engineered for **radical auditability**. Every stage of the modeling lifecycle produces verifiable, deterministic evidence for internal MRM validators and external supervisors:

- **The mathematics:** every split criterion, variance estimator, p-value adjustment, and calibration metric is written explicitly in Python and cited to its primary bibliographic source.
- **The decisions:** architectural invariants, numerical defaults, and methodological trade-offs are documented in `docs/design_decisions.md` (§0–§39, `DEC-01..65`).
- **The model:** every trained or manually intervened tree carries an immutable SHA-256 `params_fingerprint` (`-iN` progression on manual overrides) and an immutable `GovernanceStamp`.
- **The evidence:** transactional `DEBUG` logging records each modeling step, backed by `778` automated verification tests (`45` suites) anchored to hand-verified oracles and `6` public UCI datasets.

| If your team needs... | Use... |
|---|---|
| Broad exploratory ML model catalogs | *scikit-learn* |
| Deep neural networks | *PyTorch* or *TensorFlow* |
| Black-box gradient boosting | *XGBoost* or *LightGBM* |
| **Auditable decision trees with native MRM governance** | **TreeGov** |

---

## Design principles

1. **Bidirectional Clean-Room AST architecture:** `backend_v3/` has zero Qt/GUI dependencies and `frontend_v3/` (Layers L0–L4) has zero analytical logic (`numpy`/`pandas`/`scipy` forbidden), enforced continuously by bidirectional AST guardrails (`test_backend_clean_room` and `test_frontend_clean_room`).
2. **White-box mathematics with interpreter-level enforcement:** `backend_v3/import_guard.py` installs a `sys.meta_path` blocker across all packages and entry points (`treegov.py`, `treegov_gui.py`, `treegov_mcp.py`, `scripts/validate_uci.py`) rejecting `12` black-box ML library roots at import time.
3. **Explicit numerical stability:** centered variance estimation (Chan, Golub & LeVeque 1983), Citardauq stable quadratic roots for QUEST QDA (Press et al. 2007), Kish (1965) scale-invariant reliability-weighted variance, log-space overflow-free Bonferroni p-value adjustment, Hamilton-Hare exact stratified partitioning (`Q_j = N_j * train_frac`), and tie-preserving row-order-invariant OOS Hosmer-Lemeshow (`df = G_eff`, `_HL_EPS = 1e-6`).
4. **Native tri-state governance & anti-leakage discipline:** `classify_governance_mode` strictly separates `BANKING`, `RESEARCH`, and `CUSTOM`; `TrainOnlyImputer` fits statistics exclusively on Training data with fail-fast `±inf` rejection; `SplitConfig` is a `@dataclass(frozen=True)` contract; and SHA-256 `params_fingerprint` seals configuration, population filters, governance mode, and manual overrides.

---

## Analytical capabilities

### (a) Four white-box decision-tree engines

| Engine / Core Capability | Reference | Key characteristics |
|---|---|---|
| **CHAID** (classic) | Kass (1980); Chan, Golub & LeVeque (1983) | Iterative Bonferroni-adjusted category merging, multiclass (`K ≥ 2`), automatic 10-cut quantile continuous binning (up to 11 `(a, b]` bins, `right=True`), custom user-defined intervals (`MAX_INTERVALS=100`), centered continuous variance |
| **Exhaustive CHAID** | Biggs, de Ville & Suen (1991); Cochran (1954) | Exhaustive category merging down to binary partitions with Cochran-eligible split selection and overflow-free log-space Bonferroni adjustment |
| **C&RT** | Breiman et al. (1984); Chan, Golub & LeVeque (1983) | Overflow/cancellation-safe normalized Gini impurity and centered variance reduction, persistent `SurrogateRule` splits (`TreeNode.surrogates` without fingerprint drift), cost-complexity post-pruning (`α` sequence, deterministic BFS re-indexing) |
| **QUEST** | Loh & Shih (1997); Kish (1965); Press et al. (2007) | Unbiased ANOVA/Levene/Chi-square predictor selection, Kish reliability-weighted variance, Citardauq stable quadratic roots for `K = 2` QDA, hybrid Gini sweep for multiclass `K > 2` |
| **Multiclass, Weighting & Filters** | Hand & Till (2001); Heeringa et al. (2010) | End-to-end `K ≥ 2` (including string targets), dynamic `K × K` matrices, weighted engines/metrics/gains tables (physical-row stratification & unweighted surrogate agreement documented in `design_decisions.md` §13), opt-in population filters (`Indet`/`No Perf`) tracked in `params_fingerprint` |

### (b) MRM governance, partitioning & audit traceability

| Capability | Reference / Anchor | Key characteristics |
|---|---|---|
| **Bimodal / Tri-State Governance** | Jeffreys (1946); BCBS CRE 32.4 | `BANKING` strictly requires `apply_jeffreys=True` and `pd_floor >= 0.0005` (non-sovereign); `RESEARCH` emits raw empirical `k/n` with neutral terminology (`tr_term`); deviations (`pd_floor=0.0` or legacy `0.0003`) classify explicitly as `CUSTOM` |
| **Partitioning & `scheme="none"`** | Kohavi (1995); SR 11-7 | Hamilton-Hare exact stratified Holdout, Stratified K-Fold Cross-Validation, and exploratory full-dataset `scheme="none"` (`100%` Training, fail-fast `evaluate_oos()`, active external `Load OOT`, mandatory non-dismissible `UNVALIDATED — 100% Training` alerts) |
| **Anti-Leakage Imputation** | SR 11-7 / OCC 2011-12 | `TrainOnlyImputer` fits medians/modes strictly on Training folds (`±inf` fail-fast rejection) and propagates Training `COALESCE` defaults to production exporters |
| **Manual Override Audit Trail** | SR 11-7 / EBA | Interactive manual branch pruning (`Session.intervene_node`) with mandatory MRM category and justification (`>= 10` chars in `BANKING`), ISO-8601 UTC timestamps, immutable `manual_overrides` ledger, `strict_audit`/`revert_override`, and `-iN` fingerprint progression |

### (c) Massive Univariate Screening Studio (Credit Scoring & Logistic Regression)

| Capability | Scope & Contract | Key characteristics |
|---|---|---|
| **Standalone Master-Detail Studio** | `Tree > Univariate Screening Study...` (`DEC-56..64`) | Non-modal `QMainWindow` scalable to **1,000+ candidate predictors** directly from a loaded dataset (`FlowState.DATA_LOADED`), supporting `Holdout`, leak-free per-fold imputed `K-Fold CV`, and warned `In-Sample` (`scheme="none"`) |
| **MRM Target Guards & Async Execution** | Multiclass OvR & Binary | Explicit target/event selection with binary majority (`> 50%`) and multiclass modal MRM warnings, non-blocking `QThread` execution with live progress and cooperative cancellation, readable continuous/categorical `split_summary` (zero `bin_N` labels), deterministic `monotonicity_flag` |
| **Workbench Promotion & Logistic Export** | Zero `WOE`/`IV` · Leakage-Free | One-click promotion of shortlisted univariate trees into independent Workbench tabs stamped with immutable `UNIVARIATE` scope provenance; Training-fitted feature export (`pd_<var>`, `node_<var>`, `bin_<var>`, boundary-safe `logit_pd_<var>`) to formula-safe CSV, Parquet (governance metadata), Consolidated Bins CSV, Bulk Rules, and unified ANSI SQL (`CASE WHEN` + `COALESCE` + SQLite parity) |

### (d) Validation, stability monitoring, scoring & IFRS 9 ECL

| Capability | Reference / Anchor | Key characteristics |
|---|---|---|
| **OOS / OOT Validation** | Hanley & McNeil (1982); Hosmer, Lemeshow & Sturdivant (2013) | Gini, KS, tie-preserving row-order-invariant Hosmer-Lemeshow (`df = G_eff`, `_HL_EPS = 1e-6`), Brier, ROC/AUC, PR-AUC, binary `w_accuracy`, CV-compatible `evaluate_oot`, and reproducible benchmarking across `6` public UCI datasets |
| **Stability Monitoring** | Siddiqi (2006); Basel / EBA | Leaf-level `PSI` and covariate-level `CSI` with validated `eps`, `(a, b]` bins, explicit `<MISSING>` bin, constant-continuous drift detection, and `UNDETERMINED` `Gini Drop` guard when `Gini_train <= 0` |
| **Champion-Challenger & Batch Scoring** | SR 11-7 | Isolated Champion-Challenger comparison on common routed populations with `mixed_governance_warning`; chunked atomic `score_batch` with anti-overwrite and `output_path == csv_path` guards |
| **Simplified IFRS 9 ECL** | IFRS 9 §5.5 (single-period scope) | Strictly `BANKING`-only (`ECL_REQUIRES_BANKING`); `PD × LGD × EAD`, deterministic Staging 1/2/3, `% -> decimal` EIR conversion (`eir >= 0`), mandatory Stage 3 `PD = 1.0`, and combined staged provision (`total_ecl_staged` / `ecl_applicable`) |

### (e) Desktop Workbench (PySide6), governed rule formats & local MCP server

| Surface | Key characteristics |
|---|---|
| **PySide6 Desktop Workbench** | Multi-tree `.tgproj` persistence, modular 5-step `ModelWizard`, multi-variable `DefineVariableDialog` (with integrated CHAID `Intervals...`), interactive `TD`/`LR`/`RL` tree canvas with collapsible audit-sheet nodes (`both`/`table`/`chart`) and relative-to-root risk coloring (`BANKING`/`CUSTOM`) vs. neutral headers (`RESEARCH`), clean `TreeMap`, virtualized `Data Viewer`, `Summary` dossier, `Gains & Risks` (9 executive columns, Training-locked OOS/OOT sort order, synchronized Cumulative Gains / Response Rate / Lift charts), reversible `QUndoStack` pruning, bilingual EN/ES (`1,231 == 1,231` keys), Light/Dark themes, and official TreeGov brand identity |
| **6 Governed Rule Formats** | `SQL CASE WHEN`, `SQL Selecting Cases`, `SQL Assigning Values`, `Python`, `Decision IF...THEN`, and `Markdown` with optional persistent surrogate cascades (`include_surrogates`), human-readable labels (`use_labels`), Training `COALESCE` imputation, `unseen_policy` (`"exclude"`, `"majority"`, `"error"`), and exact `SQL (SQLite) == Python == predict_pd` scoring parity |
| **Local `mcp_v3` `stdio` Server** | Headless local Model Context Protocol adapter exposing **`36` synchronized tools** (`36 == 36` via `validate_registry_sync`) over the same `Session` contract, with strict `TREEGOV_MCP_ROOT` path confinement (`.csv`, `.parquet`, `.sql`, `.json`, `.xml`), `allow_nan=False` strict JSON, anti-overwrite guards, and `threading.RLock` serialization |

---

## Technology stack

| Layer | Dependencies | Purpose |
|---|---|---|
| **Runtime** | Python `>= 3.11` (verified on 3.11 / 3.12) | Core language runtime |
| **Analytical core** | `numpy >= 1.24`, `pandas >= 2.0`, `scipy >= 1.10` (`scipy.stats`) | Explicit white-box numerical & statistical computation |
| **Data ingestion & export** | `pyarrow >= 12.0`, `openpyxl >= 3.1` | Parquet (with governance metadata) and Excel support |
| **Desktop GUI** | `PySide6 >= 6.5` | Cross-platform desktop Workbench (`frontend_v3/`) |
| **Optional integrations** | `mcp >= 1.0.0, < 2.0.0`, `pytest >= 7.0` | Headless local MCP `stdio` server and test runner |

**Blocked black-box ML libraries (`12` roots enforced at interpreter import time by `backend_v3/import_guard.py`):**
`sklearn`, `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`, `tensorflow`, `keras`.

---

## Repository structure

```mermaid
flowchart TB
    TG["<b>🌳 TreeGov</b><br/>Risk Segmentation Workbench<br/><i>by Marco Rengel</i>"]

    TG --> P["<b>🎯 Purpose</b><br/>Risk segmentation &<br/>Univariate Screening<br/>MRM/IFRS 9 governance"]
    TG --> M["<b>🧮 Engines</b><br/>CHAID · Exhaustive CHAID<br/>C&RT · QUEST<br/>White box + citations"]
    TG --> G["<b>🔒 Governance</b><br/>SplitConfig frozen<br/>Fingerprint sha256<br/>Audit log"]
    TG --> S["<b>🛠️ Stack</b><br/>Python 3.11+ · PySide6<br/>numpy · pandas · scipy<br/>Apache 2.0"]

    P --> ARQ["<b>🏗️ Architecture</b><br/>Strict clean room"]
    M --> ARQ
    G --> ARQ
    S --> ARQ

    ARQ --> BE["<b>backend_v3</b><br/>Analytical layer<br/>zero Qt imports"]
    ARQ --> FE["<b>frontend_v3</b><br/>Presentation layer<br/>zero numpy imports"]
    ARQ --> MC["<b>mcp_v3</b><br/>MCP layer<br/>headless, zero Qt imports"]

    BE -.->|Session| FE
    BE -.->|Session| MC

    ARQ --> ST["<b>📊 Current status</b><br/>✅ Phases 0 → 7 + 3.12 · 16/16 MRM + Phase 8.0 + Phase 9.1 + Phase 9.2 Completed<br/>📦 v1.0.0rc9 (release candidate)<br/>🧪 778 / 778 tests PASSED · 47 SVGs + brand · 36 MCP tools · EN=1,231 == ES=1,231<br/>📅 13 Dec 2026"]

    style TG fill:#0D47A1,color:#fff,stroke:#002171,stroke-width:2px
    style P fill:#2E7D32,color:#fff
    style M fill:#2E7D32,color:#fff
    style G fill:#2E7D32,color:#fff
    style S fill:#2E7D32,color:#fff
    style ARQ fill:#E65100,color:#fff
    style BE fill:#37474F,color:#fff
    style FE fill:#37474F,color:#fff
    style MC fill:#37474F,color:#fff
    style ST fill:#1565C0,color:#fff
```

```text
TreeGov/
├── backend_v3/                  # Pure white-box analytical layer (0 Qt imports, 0 black-box ML)
│   ├── import_guard.py          # Interpreter-level 12-root black-box ML blocker
│   ├── log_config.py            # Transactional DEBUG audit logger
│   ├── types.py                 # Immutable SplitConfig (frozen) + GovernanceMode enums
│   ├── statistics.py            # chi2, F, Brown-Forsythe, Stirling, log-Bonferroni, Kish
│   ├── imputation.py            # TrainOnlyImputer (anti-leakage, fail-fast ±inf)
│   ├── chaid_engine.py          # Classic CHAID + Exhaustive CHAID
│   ├── crt_engine.py            # C&RT multiclass + persistent surrogate splits
│   ├── quest_engine.py          # QUEST multiclass + Citardauq QDA / Gini sweep
│   ├── splitting.py             # Hamilton-Hare stratified holdout & K-Fold CV
│   ├── profiling.py             # Predictor profiling & cardinality diagnostics
│   ├── tree_builder.py          # BFS builder, TreeModel, SHA-256 params_fingerprint
│   ├── session_state.py         # Backward-compatible Session Facade + 7 _session_*.py delegates
│   ├── _session_univariate.py   # Massive Univariate Screening backend & bulk logistic exports
│   ├── project_io.py            # Atomic .tgproj multi-tree project persistence
│   ├── validation.py            # OOS/OOT metrics (Gini, KS, tie-preserving HL, Brier, ROC/PR)
│   ├── pruning.py               # Breiman weighted cost-complexity pruning
│   ├── reporting.py             # Gains table, Training-locked ordering & classification DTOs
│   ├── stability.py             # PSI / CSI / Gini Drop drift monitoring
│   ├── exporters.py             # 6 governed rule formats + JSON/XML model exporters
│   ├── scoring.py               # Chunked atomic Batch Scoring & Champion-Challenger
│   └── ecl.py                   # Simplified single-period IFRS 9 ECL (BANKING-only)
├── frontend_v3/                 # PySide6 desktop GUI across Layers L0–L4 (45 live modules, 0 numpy/pandas/scipy)
│   └── resources/
│       ├── icons/               # 47 tokenized duotone semantic SVGs
│       └── brand/               # Official TreeGov vector mark & horizontal logo
├── mcp_v3/                      # Headless local stdio MCP adapter (36 synced tools, allow_nan=False, RLock)
├── docs/                        # Methodology, API, design decisions, philosophy, roadmap, security audit
│   └── assets/                  # Official TreeGov documentation logo (treegov_logo.png)
├── tests/                       # 45 test suites (778/778 passing, hand-verified mathematical oracles)
├── scripts/                     # Public UCI dataset fetch & reproducible validation utilities
├── CHANGELOG.md                 # Full chronological release & phase history (Phases 0–9.2)
├── treegov.py                   # Headless CLI entry point
├── treegov_gui.py               # Desktop WorkbenchShell entry point
└── treegov_mcp.py               # Local MCP stdio server entry point (console script: treegov-mcp)
```

---

## Quick start

### 1. Installation

```bash
pip install -r requirements.txt
# Optional local MCP adapter for LLM clients:
pip install ".[mcp]"
```

### 2. Launch the Desktop Workbench

```bash
python treegov_gui.py
```

### 3. Headless Python API

```python
from backend_v3.session_state import Session

s = Session()
s.load_dataset("data/credit_risk_dataset.csv")
s.fix_spec(target="default", target_class=1, class_labels={1: "Default", 0: "Non-Default"})
s.partition(train_frac=0.7, seed=42, scheme="holdout")
s.train("CRT", max_depth=4, min_child_size=50, pd_floor=0.0005, apply_jeffreys=True)
s.evaluate_oos()

print(s.active_tree.params_fingerprint)
print(s.get_rules(format="sql", unseen_policy="majority", include_surrogates=True))
```

### 4. Local MCP Server (`stdio`, 36 Tools)

```bash
export TREEGOV_MCP_ROOT="/path/to/workspace"   # PowerShell: $env:TREEGOV_MCP_ROOT = "..."
treegov-mcp
```

### 5. Run the Verification Suite

```bash
python -m pytest tests -q
# Expected: 778 passed, 0 failed
```

---

## Project status

TreeGov is currently at **`v1.0.0rc9`** with **Phases 0 through 9.2 completed** and verified at **`778/778` tests passing** across `45` test suites (`0` Clean-Room violations, `36` synchronized MCP tools, `45` live `frontend_v3/` modules, `47` duotone SVGs, and exact bilingual parity `EN=1,231 == ES=1,231`). Phase 9.2 delivered the standalone Massive Univariate Screening Studio (1,000+ predictors with leak-free K-Fold CV and logistic-regression exports), tonal desktop refinement, strict `RESEARCH` vs. `BANKING` parity, and the official TreeGov brand identity. Remaining pre-GA milestones cover Phase 9.3 (algorithmic completeness and extensible engine descriptors) and Phase 9.4 (interactive tree growth and node-level editing with Manual Override Audit Trail).

For the complete chronological phase, wave, and release history, see [CHANGELOG.md](CHANGELOG.md). For active roadmap items and deferred technical debt, see [docs/roadmap.md](docs/roadmap.md).

---

## Academic references

- Biggs, D., de Ville, B. & Suen, E. (1991). *A Method of Choosing Multiway Partitions for Classification and Decision Trees*. Journal of Applied Statistics 18(1), 49–62.
- Breiman, L., Friedman, J.H., Olshen, R.A. & Stone, C.J. (1984). *Classification and Regression Trees*. Wadsworth.
- Brier, G.W. (1950). *Verification of forecasts expressed in terms of probability*. Monthly Weather Review 78(1), 1–3.
- Brown, M.B. & Forsythe, A.B. (1974). *Robust Tests for the Equality of Variances*. Journal of the American Statistical Association 69(346), 364–367.
- Chan, T.F., Golub, G.H. & LeVeque, R.J. (1983). *Algorithms for Computing the Sample Variance: Analysis and Recommendations*. The American Statistician 37(3), 242–247.
- Cochran, W.G. (1954). *Some Methods for Strengthening the Common Chi-2 Tests*. Biometrics 10(4), 417–451.
- Davis, J. & Goadrich, M. (2006). *The relationship between Precision-Recall and ROC curves*. Proceedings of the 23rd International Conference on Machine Learning (ICML), 233–240.
- Fagerland, M.W., Hosmer, D.W. & Bofin, A.M. (2012). *Multinomial goodness-of-fit tests for logistic regression models*. Statistics in Medicine 31(30), 4238–4253.
- Fisher, R.A. (1925). *Statistical Methods for Research Workers*. Oliver & Boyd, Edinburgh.
- Hand, D.J. & Till, R.J. (2001). *A simple generalisation of the area under the ROC curve for multiple class classification problems*. Machine Learning 45(2), 171–186.
- Hanley, J.A. & McNeil, B.J. (1982). *The meaning and use of the area under a receiver operating characteristic (ROC) curve*. Radiology 143(1), 29–36.
- Heeringa, S.G., West, B.T. & Berglund, P.A. (2010). *Applied Survey Data Analysis*. Chapman & Hall/CRC.
- Hosmer, D.W. & Lemeshow, S. (1980). *A goodness-of-fit test for the multiple logistic regression model*. Communications in Statistics A10, 1043–1069.
- Hosmer, D.W., Lemeshow, S. & Sturdivant, R.X. (2013). *Applied Logistic Regression* (3rd ed.). Wiley.
- Jeffreys, H. (1946). *An invariant form for the prior probability in estimation problems*. Proceedings of the Royal Society of London A 186(1007), 453–461.
- Kass, G.V. (1980). *An Exploratory Technique for Investigating Large Quantities of Categorical Data*. Applied Statistics 29(2), 119–127.
- Kish, L. (1965). *Survey Sampling*. Wiley.
- Kohavi, R. (1995). *A study of cross-validation and bootstrap for accuracy estimation and model selection*. Proceedings of the 14th International Joint Conference on Artificial Intelligence (IJCAI), 1137–1143.
- Levene, H. (1960). *Robust tests for equality of variances*. In *Contributions to Probability and Statistics*, Stanford University Press, 278–292.
- Loh, W.-Y. & Shih, Y.-S. (1997). *Split Selection Methods for Classification Trees*. Statistica Sinica 7(4), 815–840.
- Massey, F.J. (1951). *The Kolmogorov-Smirnov Test for Goodness of Fit*. Journal of the American Statistical Association 46(253), 68–78.
- Pearson, K. (1900). *On the criterion that a given system of deviations from the probable in the case of a correlated system of variables is such that it can be reasonably supposed to have arisen from random sampling*. Philosophical Magazine Ser. 5, 50(302), 157–175.
- Press, W.H., Teukolsky, S.A., Vetterling, W.T. & Flannery, B.P. (2007). *Numerical Recipes: The Art of Scientific Computing* (3rd ed.), §5.6. Cambridge University Press.
- Siddiqi, N. (2006). *Credit Risk Scorecards: Developing and Implementing Intelligent Credit Scoring*. Wiley.

---

## Regulatory references

- **SR 11-7 / OCC 2011-12:** Supervisory Guidance on Model Risk Management (conceptual soundness, outcomes analysis, ongoing monitoring, and immutable governance documentation).
- **Basel (BCBS CRE 32.4):** Prudential IRB PD floors (0.05% / 5 bps for corporate, bank, and retail exposures; sovereign exception of 0.03% or exemption must be supplied explicitly and classifies as `CUSTOM`).
- **EBA/GL/2017/16:** Guidelines on PD estimation, LGD estimation, and treatment of defaulted exposures under the IRB approach.
- **IFRS 9 §5.5 / Appendix A:** TreeGov implements a simplified, single-period, single-scenario ECL engine (`PD × LGD × EAD`) with deterministic Staging 1/2/3, non-negative EIR discounting (`% -> decimal`), mandatory Stage 3 `PD = 1.0`, and combined staged provision (`docs/design_decisions.md` §29). Prudential `BANKING` PDs (Jeffreys + BCBS floor) are explicitly separated from unfloored PIT accounting PDs; multi-period lifetime curves and macroeconomic scenarios remain outside scope.

---

## Documentation map

| Document | Description |
|---|---|
| [CHANGELOG.md](CHANGELOG.md) | Full chronological release and phase history (Phases 0 through 9.2) |
| [docs/philosophy.md](docs/philosophy.md) · [Español](docs/philosophy.es.md) | Governance-first principles, bimodal design, data privacy regimes, and MRM engineering discipline |
| [docs/methodology.md](docs/methodology.md) | Explicit white-box statistical formulas and full academic/regulatory bibliography |
| [docs/api.md](docs/api.md) | Stable 1.x Python API, `Session` Facade, `mcp_v3` (`36` tools), and `frontend_v3` layers |
| [docs/design_decisions.md](docs/design_decisions.md) | Architectural and numerical decision log (§0–§39, `DEC-01..65`) |
| [docs/roadmap.md](docs/roadmap.md) | Active roadmap (Phases 9.3–9.4), deferred technical debt, and post-v1.0 backlog |
| [docs/security_audit.md](docs/security_audit.md) | Threat model, sensitive-data handling policy, and MCP/export security controls |
| [docs/estado_proyecto.md](docs/estado_proyecto.md) | Executive project dossier and audited test inventory (Spanish) |

---

## License

Licensed under the **Apache License 2.0** — see [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md).

## Contact

**Author:** Marco Rengel — marcrengel@gmail.com — [github.com/Marco-Rengel](https://github.com/Marco-Rengel)
