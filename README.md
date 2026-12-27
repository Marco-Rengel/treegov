<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/treegov_banner_dark.jpg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/treegov_banner_light.jpg">
    <img src="docs/assets/treegov_banner_light.jpg" alt="TreeGov — Risk Segmentation Workbench" width="760">
  </picture>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-v1.0.0rc10-0D47A1?style=flat-square" alt="Version v1.0.0rc10">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache--2.0-2E7D32?style=flat-square" alt="License Apache-2.0"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-37474F?style=flat-square" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Tests-943%2F943%20passing-2E7D32?style=flat-square" alt="Tests 943/943 passing">
  <img src="https://img.shields.io/badge/MCP-42%20tools-1565C0?style=flat-square" alt="MCP 42 tools">
  <img src="https://img.shields.io/badge/Architecture-Clean--Room%20White--Box-37474F?style=flat-square" alt="Architecture Clean-Room White-Box">
</p>

<p align="center">
  <strong>English</strong> | <a href="README.es.md">Español</a><br/>
  <a href="#executive-summary">Overview</a> ·
  <a href="#analytical--workbench-capabilities">Capabilities</a> ·
  <a href="#known-methodological-boundaries">Methodological Boundaries</a> ·
  <a href="#local-mcp-layer-42-tools">Architecture &amp; MCP</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#architectural-milestones">Milestones</a> ·
  <a href="#academic-references">References</a>
</p>

> **Regulatory Notice, 100% Local Privacy & Prudential vs. IFRS 9 PIT Boundary.** TreeGov is under technical Model Risk Management (MRM) validation. **Restricted use: technical MRM validation only — not certified for regulated banking production without independent institutional validation, formal approval, and integration into the institution's model governance framework.**
>
> - **100% Local Data Privacy:** TreeGov is developed exclusively with public datasets (German Credit, UCI) and synthetic data; zero real data is ever transmitted to external AI APIs. In end use, datasets, training runs, and exports remain strictly on the analyst's machine with zero telemetry or remote calls. Treat `DEBUG` logs, exported HTML/Summary reports, and scored CSVs produced from real portfolios (which contain per-node PDs, segment counts, real column names, and file paths) as confidential institutional material.
> - **Prudential PD vs. IFRS 9 PIT Accounting Boundary:** In `BANKING` mode (default), TreeGov applies Jeffreys smoothing and the **BCBS CRE 32.4** prudential PD floor (≥ 0.05% / 5 bps for non-sovereign exposures) for IRB rank-ordering and risk segmentation. This prudential PD is **explicitly distinct from unfloored Point-in-Time (PIT) accounting PD** required under **IFRS 9 §5.5 / Appendix A**. TreeGov's IFRS 9 ECL calculator (`PD × LGD × EAD`) is a simplified, single-period, single-scenario engine and does not certify full accounting compliance.

---

## Executive summary

TreeGov is an open-source, **Clean-Room** analytical workbench for building, validating, and auditing decision-tree models in regulated environments and transparent scientific research. It fills the void left by discontinued classic visual tree stations while addressing the governance deficit of general-purpose scripting libraries (scikit-learn, statsmodels, or R packages): unlike closed corporate suites or black-box machine learning frameworks, TreeGov embeds regulatory traceability (**SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, **EBA/GL/2017/16**, **IFRS 9**) directly into its data structures, numerical routines, PySide6 desktop workbench, and local MCP interface.

The platform implements four white-box decision-tree engines — **CHAID** (classic and **Exhaustive CHAID**), **C&RT**, and **QUEST** — over a declarative extensible **`EngineRegistry`** (`backend_v3/engine_registry.py`) designed to accommodate future extensible algorithm families, where every statistical formula is written explicitly in auditable Python and traced to its original peer-reviewed publication (`26` academic references and `4` regulatory standards). Governance is explicit and never silent: the desktop workbench and Model Wizard expose strictly **two official governance modes — `BANKING` (default MRM / IFRS 9, enforcing Jeffreys estimation and prudential PD floors) and `RESEARCH` (raw empirical probabilities with domain-neutral terminology for healthcare, biology, marketing, or social sciences)** — while the programmatic Python / MCP layer retains an automatic fail-closed **`CUSTOM`** classification safeguard (`classify_governance_mode`) whenever a script explicitly relaxes prudential invariants (`pd_floor < 0.0005` or `apply_jeffreys=False` outside `RESEARCH`), cryptographically stamping the deviation into the SHA-256 `params_fingerprint`.

TreeGov combines automated modeling with full **Interactive Tree Growth & Node-Level Editing** (`Grow One Level`, `Grow Branch`, `Select Predictor`, `Select Surrogate`, `Define Split` for continuous, ordinal, and nominal predictors, `Reorder Children`, `max_depth=0` root-only interactive construction, and reversible `Ctrl+Z`/`Ctrl+Y` snapshot undo/redo backed by an immutable `Manual Override Audit Trail`), reproducible **`.tgproj` v2** full tree persistence with non-destructive live training-cache rehydration, active cost/prior-sensitive growth, automated `1-SE` cost-complexity pruning, **5 executive MRM diagnostic charts** (`Cumulative Gains`, `KS Curve`, `ROC / AUC & Gini`, `Response Rate`, and `Lift` with individual PNG copy and bidirectional `Gains ↔ TreeMap` sync), a **2-column Master-Detail Algorithm Catalog**, a searchable **Academic & Regulatory References** dialog with clickable DOI and official links, and a standalone **2-tab Massive Univariate Screening Studio** (`Variables | Parameters`, `Bins / Leaves | Rule Preview`, configurable Holdout % and CV folds) scalable to **1,000+ candidate predictors** for credit scoring and logistic regression feature engineering.

---

## Philosophy

> *"Python gives you the engine. TreeGov gives you the engine, the brakes, the dashboard, the seatbelt, and the maintenance log. Which would you choose for a model that will be audited by the regulator?"*

TreeGov starts from one premise: model governance is not a reporting layer bolted on after training, but an architectural invariant woven into every component. While statistical libraries and scripting environments provide the analytical engine, TreeGov provides in addition the brakes (MRM controls), the dashboard (graphical workbench), the seatbelt (mathematical auditability), and the maintenance log (immutable audit trail). For a model that will be examined by an internal validator or banking supervisor, the choice is not merely technical — it is a governance decision.

Beyond embedding MRM controls inside the workbench, **the software itself is engineered under MRM discipline**: formal design audits before writing code, human-in-the-loop review, adversarial verification against hand-calculated mathematical oracles, and immutable traceability for every release. TreeGov is a strict **Clean-Room** reimplementation derived exclusively from peer-reviewed academic literature (Kass, Biggs et al., Breiman et al., Loh & Shih) and documented classic tree-station methodology (circa 2001), guaranteeing algorithmic independence and end-to-end auditability (`docs/design_decisions.md` §0.5).

*Read the full project philosophy → [docs/philosophy.md](docs/philosophy.md) · [Español](docs/philosophy.es.md)*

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

    ARQ --> ST["<b>📊 Current status</b><br/>✅ Phases 0 → 9.4 Completed<br/>📦 v1.0.0rc10 (release candidate)<br/>🧪 943/943 PASSED · 47 SVGs + brand · 42 MCP tools · EN=1,610 == ES=1,610<br/>📅 26 Dec 2026"]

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

---

## What is TreeGov?

TreeGov is a desktop and programmatic decision-tree workbench engineered for **radical auditability**. Unlike general-purpose machine learning libraries where analysts operate inside opaque abstractions, every stage of the TreeGov modeling lifecycle produces verifiable, deterministic evidence for internal MRM validators and external supervisors:

- **The code:** every split criterion, variance estimator, p-value adjustment, and calibration metric is written explicitly in Python and cited to its primary academic publication.
- **The decisions:** architectural invariants, numerical defaults, and methodological trade-offs are documented in [docs/design_decisions.md](docs/design_decisions.md) (§0–§41, `DEC-01..81`).
- **The model:** every trained or manually intervened tree carries an immutable SHA-256 `params_fingerprint` (canonical `<base_fp>-iN` progression on manual overrides) and an immutable `GovernanceStamp`.
- **The evidence:** transactional `DEBUG` logging records each modeling step, backed by **`943` automated verification tests** (`49` suites) anchored to hand-verified mathematical oracles and `6` public UCI datasets.

### Why TreeGov?

| If your team needs... | Use... |
|---|---|
| Dozens or hundreds of exploratory ML algorithms | scikit-learn |
| Deep neural networks (Deep Learning) | PyTorch or TensorFlow |
| Black-box Gradient Boosting | XGBoost or LightGBM |
| **Auditable decision trees with native MRM governance** | **TreeGov** |

---

## Design principles

1. **Bidirectional Clean-Room AST architecture:** strict isolation across all three layers — `backend_v3/` has zero Qt/GUI dependencies, `frontend_v3/` (Layers L0–L4) has zero analytical logic (`numpy`, `pandas`, and `scipy` strictly forbidden outside coordinator/mapper boundaries), and `mcp_v3/` is completely headless (zero Qt imports) — enforced continuously by bidirectional AST guardrails (`test_backend_clean_room` and `test_frontend_clean_room`).
2. **Interpreter-level white-box enforcement & explicit numerical stability:** `backend_v3/import_guard.py` installs a `sys.meta_path` blocker across all packages and entry points (`backend_v3`, `frontend_v3`, `mcp_v3`, `treegov.py`, `treegov_gui.py`, `treegov_mcp.py`, `scripts/validate_uci.py`), rejecting `12` black-box ML library roots at import time. Core numerical routines prioritize documented stability: centered variance estimation (Chan, Golub & LeVeque 1983), Citardauq stable quadratic roots for QUEST QDA (Press et al. 2007), scale-invariant reliability-weighted variance (Kish 1965), overflow-free log-space Bonferroni adjustment, exact Hamilton-Hare stratified partitioning (`Q_j = N_j * train_frac`), and tie-preserving row-order-invariant OOS Hosmer-Lemeshow (`df = G_eff`, `_HL_EPS = 1e-6`).
3. **Native MRM governance & anti-leakage discipline:** `SplitConfig` is an immutable `@dataclass(frozen=True)` contract; SHA-256 `params_fingerprint` seals configuration, population filters, governance mode, and manual override state (`<base_fp>-iN`); `TrainOnlyImputer` fits statistics strictly on Training folds (training-set mode for all `ORDINAL` and `NOMINAL` predictors, fail-fast `±inf` rejection); the desktop GUI exposes strictly `BANKING` and `RESEARCH` while `classify_governance_mode` stamps any programmatic non-prudential deviation fail-closed as `CUSTOM`; exploratory full-dataset `scheme="none"` surfaces mandatory non-dismissible `UNVALIDATED — 100% Training` alerts; and interactive structural overrides are recorded in an immutable `Manual Override Audit Trail` (`manual_overrides` with ISO-8601 UTC timestamps, mandatory category/justification in `BANKING`, `strict_audit`, and reversible snapshot undo/redo).

---

## Analytical & Workbench Capabilities

| Capability | Reference | Regulatory anchor | Key characteristics |
|---|---|---|---|
| **Extensible `EngineRegistry`** | — | SR 11-7 | Declarative white-box engine descriptor & plugin contract (`backend_v3/engine_registry.py`) declaring typed capabilities/parameters for `CHAID`, `Exhaustive CHAID`, `C&RT`, `QUEST`, and future extensible algorithm families with automatic `Session`, `mcp_v3` (`list_engines`), `ModelWizard` Master-Detail catalog, and `AdvancedOptionsDialog` (`GenericEngineTab`) discovery |
| **CHAID (Classic & Exhaustive)** | Kass (1980 §3.4); Biggs, de Ville & Suen (1991); Cochran (1954); Agresti (2013); Chan, Golub & LeVeque (1983) | — | Pearson $\chi^2$ vs. Likelihood Ratio $G^2$, iterative merging with optional compound-group re-splitting (`allow_split_merged`), configurable log-space Bonferroni adjustment (with MRM warning when disabled), Exhaustive binary merging with Cochran-eligible selection, `min_parent_size`, multiclass (`K ≥ 2`), 10-cut quantile continuous binning (`(a, b]`), and custom intervals (`MAX_INTERVALS=100`) |
| **C&RT** | Breiman et al. (1984 §4.3.2–§4.3.3, §4.4, §5.3); Chan, Golub & LeVeque (1983) | — | Overflow/cancellation-safe **Gini**, **Twoing**, and **Ordered Twoing** (honoring natural ascending domain class order) criteria, Generalized Gini / prior-weighted growth, persistent `SurrogateRule` splits with scale-invariant **weighted surrogate agreement $\lambda_w$**, `min_parent_size`, and multiclass (`K ≥ 2`) |
| **QUEST** | Loh & Shih (1997); Breiman et al. (1984 §4.4); Kish (1965); Press et al. (2007) | — | Unbiased Stage-1 predictor selection (ANOVA, Brown-Forsythe, Levene, Chi-square), Kish scale-invariant reliability-weighted variance, Citardauq stable quadratic roots with cost/prior-sensitive QDA log-odds shift (`K = 2`), hybrid prior/cost-aware Gini sweep for multiclass `K > 2` |
| **Active Costs, Class Priors & Altered Priors** | Breiman et al. (1984 §4.4) | SR 11-7 | Active $K \times K$ `cost_matrix`, class `priors` (`"training"` / `"equal"` / custom vector), and altered priors (`adjust_priors_by_costs`) governing growth, pruning, and Bayes minimum-expected-cost terminal assignment while **strictly preserving calibrated `pd_final`** and the Basel PD floor; mandatory SHA-256 `params_fingerprint` inclusion (bit-identical defaults) |
| **Multiclass Support (`K ≥ 2`)** | Hand & Till (2001) | — | End-to-end `K ≥ 2` support (including string/non-integer targets), canonically translated gains table, multiclass Gini and pairwise KS, dynamic `K × K` classification matrix in GUI and HTML |
| **Sample Weighting & Weighted Stratification** | Heeringa et al. (2010); Graham (1969) | SR 11-7 | Sample bias adjustment across engines, tree construction, **scale-invariant weighted surrogate agreement $\lambda_w$**, opt-in **weight-stratified Holdout/K-Fold partitioning (`stratify_by="weight"`, LPT)** with `weight_balance` drift diagnostics, OOS/OOT metrics, weighted binary gains globals (`§13.7`), and stability monitoring |
| **Population Categories** | — | SR 11-7 | Opt-in population filter to exclude `Indet`, `Insufficient`, or `No Perf` observations prior to training, cryptographically tracked in `params_fingerprint` |
| **Jeffreys Estimator + PD Floor (2-Mode GUI + Fail-Closed `CUSTOM`)** | Jeffreys (1946) | BCBS CRE 32.4 | Zero-probability mitigation for low-default portfolios; desktop GUI & Model Wizard expose strictly **`BANKING`** (`apply_jeffreys=True`, `pd_floor >= 0.0005` non-sovereign) and **`RESEARCH`** (raw empirical `k/n`, neutral terminology via `tr_term`); in Python/MCP scripts, any non-prudential deviation (`0.0`, legacy `0.0003`, or hybrid settings) is automatically stamped fail-closed as **`CUSTOM`** in the SHA-256 fingerprint |
| **Hamilton-Hare Partition, K-Fold CV & `scheme="none"`** | Kohavi (1995); Graham (1969) | SR 11-7 | Exact stratified Holdout (`stratify_by="count"` Hamilton-Hare or `"weight"` LPT, fail-fast `NaN` rejection), stratified K-Fold Cross-Validation, and exploratory full-dataset `scheme="none"` (`100%` Training, fail-fast `evaluate_oos()`, active external `Load OOT`, mandatory non-dismissible `UNVALIDATED — 100% Training` alerts) |
| **Anti-Leakage Imputation (`TrainOnlyImputer`)** | — | SR 11-7 / OCC 2011-12 | Training-only statistics (mean/median for `CONTINUOUS`, deterministic **training-set mode for all `ORDINAL` and `NOMINAL` predictors** per `DEC-78`) with fail-fast `±inf` rejection, propagated automatically as `COALESCE` defaults to production rule exporters and `.tgproj` v2 persistence |
| **Interactive Tree Growth, Node-Level Editing & Automated `1-SE` Pruning** | Breiman et al. (1984 §3.4.3, §11.5) | SR 11-7 / EBA | Full node-level interactive editing (`Grow One Level`, `Grow Branch`, `Remove Branch/Level`, `Select Predictor`, `Select Surrogate`, `Define Split` for continuous/ordinal/nominal predictors, `Reorder Children`, and `max_depth=0` root-only interactive mode), reversible `Ctrl+Z`/`Ctrl+Y` snapshot undo/redo, strict `Testing`/`OOT` sample lock, mandatory `Manual Override Audit Trail` (`<base_fp>-iN` canonical fingerprint progression), plus automated **`1-SE` (`m-SE`) cost-complexity pruning** (`auto_prune`, `grow_and_prune`, blocked on `scheme="none"`) and explicit reversible **`unprune()`** |
| **OOS / OOT Validation** | Hanley & McNeil (1982); Hosmer & Lemeshow (1980); Hosmer, Lemeshow & Sturdivant (2013); Brier (1950); Massey (1951); Davis & Goadrich (2006) | Basel; SR 11-7 | Gini, KS, tie-preserving row-order-invariant Hosmer-Lemeshow with external degrees of freedom `df = G_eff` (§5.2.2) and `_HL_EPS = 1e-6`, Brier, ROC/AUC, PR-AUC, binary `w_accuracy`, and CV-compatible `evaluate_oot` |
| **Stability Monitoring (PSI / CSI / Gini Drop)** | Siddiqi (2006) | Basel / EBA | Leaf-level `PSI` and covariate-level `CSI` with validated `eps`, `(a, b]` intervals (`right=True`), explicit `<MISSING>` bin for `NaN`, constant-continuous drift detection, and `UNDETERMINED` `Gini Drop` guard when `Gini_train <= 0` |
| **UCI Dataset Validation** | UCI ML Repository | SR 11-7 | Reproducible benchmark verification anchored to `6` public UCI datasets (`German Credit`, `Car Evaluation`, `Balance Scale`, `Breast Cancer WDBC`, `Iris`, `Blood Transfusion`) and hand-verified statistical oracles |
| **Massive Univariate Screening Studio (2-Tab)** | — | SR 11-7 | Standalone non-modal Master-Detail `QMainWindow` scalable to **1,000+ candidate predictors** with 2-tab left configuration (`Variables | Parameters`, configurable Holdout % & CV folds) and 2-tab right inspector (`Bins / Leaves | Rule Preview`), leak-free per-fold imputed `K-Fold CV` / `Holdout` / warned `In-Sample`, cross-engine parameter isolation (`DEC-80`), binary/multiclass OvR MRM guards, async `QThread` execution with cancellation, one-click Workbench tab promotion (`UNIVARIATE` scope provenance), and Training-fitted logistic regression exports (`pd_<var>`, `node_<var>`, `bin_<var>`, `logit_pd_<var>`, zero `WOE`/`IV`) to formula-safe CSV, Parquet, Consolidated Bins CSV, Bulk Rules, and unified ANSI SQL |
| **Governed Production Exports** | — | SR 11-7 / EBA | **6 rule formats** (`SQL CASE WHEN`, `SQL Selecting Cases`, `SQL Assigning Values`, `Python`, `Decision IF...THEN`, `Markdown`) with optional persistent surrogate cascades (`include_surrogates`), human-readable labels (`use_labels`), Training `COALESCE`, `unseen_policy` (`"exclude"`, `"majority"`, `"error"`), exact `SQL (SQLite) == Python == predict_pd` parity, JSON/XML exports with `governance_context`, and script-free HTML5 reports (zero `<script>`) |
| **Desktop Workbench (PySide6)** | — | SR 11-7 | `53` live Layer L0–L4 modules: **`.tgproj` v2** full tree persistence with non-destructive live training-cache rehydration, 5-step `ModelWizard` with 2-column Master-Detail Algorithm Catalog & 2-mode Governance (`BANKING`/`RESEARCH`), dynamic descriptor-driven `AdvancedOptionsDialog`, interactive `TD`/`LR`/`RL` canvas with atomic split labels, true per-node `Testing`/`OOT` breakdowns & predicted-class row shading, **5 executive MRM diagnostic charts** (`Cumulative Gains`, `KS Curve`, `ROC / AUC & Gini`, `Response Rate`, `Lift` with individual PNG copy & bidirectional `Gains ↔ TreeMap` sync), searchable **Academic & Regulatory References** + Keyboard Shortcuts + Governance Guide Help suite, Light/Dark themes, official transparent brand identity, and exact bilingual EN/ES parity (`1,610 == 1,610`) |
| **Batch Scoring, Champion-Challenger & Simplified IFRS 9 ECL** | — | SR 11-7; IFRS 9 §5.5 | Chunked atomic `score_batch` (anti-overwrite & `output_path == csv_path` guards); isolated Champion-Challenger comparison on common routed populations with `mixed_governance_warning`; strictly `BANKING`-only single-period ECL (`PD × LGD × EAD`, deterministic Staging 1/2/3, `% -> decimal` `eir >= 0`, mandatory Stage 3 `PD = 1.0`, combined staged provision) |

---

## Known Methodological Boundaries

In accordance with SR 11-7 conceptual soundness and transparent MRM disclosure, TreeGov explicitly documents four open post-v1.0 methodological boundaries (note that active `cost_matrix` / `priors` in growth and fingerprinting, scale-invariant weighted surrogate agreement $\lambda_w$, and opt-in weight-stratified partitioning were closed in Phase 9.3):

1. **Prudential PD vs. IFRS 9 PIT Accounting PD & Single-Period ECL Scope:** `BANKING` mode produces prudential PDs incorporating Jeffreys smoothing and the **BCBS CRE 32.4** floor (≥ 0.05% non-sovereign) for IRB rank-ordering and segmentation, strictly separated from unfloored Point-in-Time (PIT) accounting PDs required by **IFRS 9 §5.5 / Appendix A**. Likewise, `backend_v3/ecl.py` (`PD × LGD × EAD`, Staging 1/2/3, optional `1 / (1 + EIR)` discounting) is intentionally scoped to a single period and single scenario; multi-period lifetime PD curves and macroeconomic scenario weighting remain outside scope (`docs/7.0_design_ifrs9.md` §5–§6; `docs/design_decisions.md` §29).
2. **Continuous Regression Targets (`TargetType.CONTINUOUS`):** While the underlying `ChaidEngine` (ANOVA $F$) and `CrtEngine` (centered variance) kernels support continuous targets, the end-to-end `Session`, Desktop Workbench, and MRM validation pipeline is currently scoped to classification targets (`BINARY` and multiclass `CATEGORICAL`, $K \ge 2$).
3. **Direct Weight-Mass Scaling (No Complex-Survey Rao-Scott/DEFF Corrections):** Sample weights apply direct weight-mass moments without complex-survey design-effect (Rao-Scott / DEFF) adjustments (Heeringa et al. 2010 §5.3). Consequently, weighted Pearson $\chi^2$, Likelihood Ratio $G^2$, and weighted Hosmer-Lemeshow $\chi^2_{\text{HL}}$ scale linearly with mean weight $\bar{w}$: when raw monetary weights with large mean ($\bar{w} \gg 1$, e.g., EAD) are supplied, analysts should interpret $p_{\text{HL}}$ accordingly or supply unit-mean normalized weights ($\sum w_i = n$) when case-weight calibration inference is desired (`docs/methodology.md` §1.9bis, §8.9bis).
4. **Deliberate Exclusion of `WOE` / `IV`:** TreeGov intentionally omits Weight of Evidence (`WOE`) and Information Value (`IV`) in favor of calibrated `pd_<var>` and boundary-safe `logit_pd_<var>` discretization (`logit(p)` is mathematically equivalent to `WOE` up to the portfolio intercept shift) to prevent target-rate leakage and preserve strict probability calibration (`docs/design_decisions.md` §39, `DEC-58`).

---

## Local MCP Layer (42 Tools)

TreeGov exposes its analytical backend to LLM agents through the **Model Context Protocol (MCP)** over local `stdio` transport — completely headless (zero Qt/GUI imports) with zero telemetry and zero external data transmission.

- **Synchronized Tool Contract (`42 == 42`):** All **`42` tools** (verified continuously via `validate_registry_sync`) operate over the exact `Session` contract used by the Desktop Workbench, covering engine registry discovery (**`list_engines`**), dataset profiling (`describe_all_variables`), partitioning (`holdout`/`cv`/`none` + `stratify_by="weight"`), all 4 tree engines (`max_depth >= 0`, `min_parent_size`, `engine_params`, active `cost_matrix`/`priors`/`adjust_priors_by_costs`), atomic **`grow_and_prune`** (`1-SE` pruning) and interactive cost-complexity pruning, **Phase 9.4 interactive node-level editing (`list_node_candidates`, `grow_node`, `edit_node_split`, `reorder_node_children`, plus `revert_override`/`redo_override` via `intervene_node`)**, OOS/OOT & PSI/CSI stability, all 6 governed rule formats (`include_surrogates`, `use_labels`), Training-locked gains (`hold_training_order`), Massive Univariate Screening (`run_univariate_study`, `export_univariate_features`, `get_univariate_bins_table`, `get_univariate_rules_bundle`), Batch Scoring, Champion-Challenger, and `BANKING`-only IFRS 9 ECL.
- **Security & Runtime Hardening:** Strict path confinement inside `TREEGOV_MCP_ROOT` (defaults to `CWD`) for `.csv`, `.parquet`, `.sql`, `.json`, and `.xml` artifacts; anti-overwrite and `output_path == csv_path` blocking in `score_batch`; `threading.RLock` serialization across all `42` tools; strict JSON serialization (`allow_nan=False`); fail-fast parameter and governance validation; and interpreter-level `import_guard` activation in `treegov_mcp.py`.
- **Installation & Invocation:** `pip install ".[mcp]"` and launch via `treegov-mcp`.

### Technology stack

| Layer | Dependencies | Purpose |
|---|---|---|
| **Runtime** | Python `>= 3.11` (verified on 3.11 / 3.12) | Core language runtime |
| **Analytical core** | `numpy >= 1.24`, `pandas >= 2.0`, `scipy >= 1.10` (`scipy.stats`) | Explicit white-box numerical and statistical computation |
| **Data ingestion & export** | `pyarrow >= 12.0`, `openpyxl >= 3.1` | Parquet (with governance metadata) and Excel (`.xlsx`) support |
| **Desktop GUI** | `PySide6 >= 6.5` | Cross-platform desktop Workbench (`frontend_v3/`) |
| **Optional integrations** | `mcp >= 1.0.0, < 2.0.0`, `pytest >= 7.0` | Headless local MCP `stdio` server and test runner |

**Blocked black-box ML libraries (`12` roots enforced at interpreter import time by `backend_v3/import_guard.py`):**
`sklearn`, `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`, `tensorflow`, `keras`.

### Repository structure

```text
TreeGov/
├── backend_v3/                  # Pure white-box analytical layer (30 modules, 0 Qt, 0 black-box ML)
│   ├── import_guard.py          # Interpreter-level 12-root black-box ML blocker
│   ├── log_config.py            # Transactional DEBUG audit logger
│   ├── types.py                 # Immutable SplitConfig (frozen) + GovernanceMode enums
│   ├── engine_registry.py       # Declarative extensible EngineDescriptor & plugin registry
│   ├── statistics.py            # chi2, G², F, Brown-Forsythe, Stirling, log-Bonferroni, Kish
│   ├── imputation.py            # TrainOnlyImputer (anti-leakage, ORDINAL mode, fail-fast ±inf)
│   ├── chaid_engine.py          # Classic CHAID (G², Kass resplit, Bonferroni) + Exhaustive CHAID
│   ├── crt_engine.py            # C&RT (Gini/Twoing/Ordered Twoing, costs/priors, weighted surrogates)
│   ├── quest_engine.py          # QUEST multiclass + cost/prior-aware Citardauq QDA / Gini sweep
│   ├── splitting.py             # Stratified holdout & K-Fold CV (Hamilton-Hare count + LPT weight)
│   ├── profiling.py             # Predictor profiling & cardinality diagnostics
│   ├── tree_builder.py          # BFS builder, prepare/grow_from seam, max_depth>=0, SHA-256 fingerprint
│   ├── session_state.py         # Backward-compatible Session Facade + 8 _session_*.py delegates
│   ├── _session_structure.py    # Interactive tree growth, forced splits, sibling reorder & previews
│   ├── _session_univariate.py   # Massive Univariate Screening backend & bulk logistic exports
│   ├── project_io.py            # Atomic .tgproj v2 full tree persistence & live rehydration schema
│   ├── validation.py            # OOS/OOT metrics (Gini, KS, tie-preserving HL, Brier, ROC/PR)
│   ├── pruning.py               # Breiman cost/prior-weighted CCP & automated 1-SE pruning
│   ├── reporting.py             # Gains table, Training-locked ordering & classification DTOs
│   ├── stability.py             # PSI / CSI / Gini Drop drift monitoring
│   ├── exporters.py             # 6 governed rule formats + JSON/XML model exporters
│   ├── scoring.py               # Chunked atomic Batch Scoring & Champion-Challenger
│   └── ecl.py                   # Simplified single-period IFRS 9 ECL (BANKING-only)
├── frontend_v3/                 # PySide6 desktop GUI across Layers L0–L4 (53 live modules, 0 numpy outside coordinator/mappers)
│   └── resources/
│       ├── icons/               # 47 tokenized duotone semantic SVGs
│       └── brand/               # Official transparent Light/Dark lockups, 7-hollow-node mark & vector widgets
├── mcp_v3/                      # Headless local stdio MCP adapter (4 modules, 42 synced tools, allow_nan=False, RLock)
├── docs/                        # Technical documentation & official Light/Dark brand/banner assets
├── tests/                       # 49 test suites (943/943 passing, hand-verified mathematical oracles, benchmark_1m.py)
├── scripts/                     # Public UCI dataset fetch & reproducible validation utilities
├── CHANGELOG.md                 # Full chronological release & phase history (Phases 0–9.4)
├── treegov.py                   # Headless CLI entry point
├── treegov_gui.py               # Desktop WorkbenchShell entry point
├── treegov_mcp.py               # Local MCP stdio server entry point (console script: treegov-mcp)
├── pyproject.toml               # Package metadata & optional [mcp]/[dev] dependencies (v1.0.0rc10)
├── requirements.txt             # Working minimum pins (pyproject.toml is source of truth)
├── LICENSE                      # Apache License 2.0
└── NOTICE.md                    # Legal notice and attribution
```

---

## Quick start

### 1. Installation

```bash
pip install -r requirements.txt
# Optional local MCP adapter for LLM clients:
pip install ".[mcp]"
```

### 2. Desktop Workbench (PySide6)

```bash
python treegov_gui.py
```

### 3. Headless CLI Demo

```bash
python treegov.py
```

### 4. Headless Python API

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

### 5. Local MCP Server (`stdio`, 42 Tools)

```bash
# Linux / macOS:
export TREEGOV_MCP_ROOT="/path/to/workspace"
treegov-mcp
```

```powershell
# Windows PowerShell:
$env:TREEGOV_MCP_ROOT = "<WORKSPACE_PATH>"
treegov-mcp
```

### 6. Large-Scale Performance Benchmark (`N = 1,000,000`)

```bash
python tests/benchmark_1m.py --n 1000000 --seed 42
```

### 7. Verification Suite

```bash
python -m pytest tests -q
# Expected: 943 passed, 0 failed
```

---

## Architectural Milestones

| Milestone | Scope | Status |
|---|---|---|
| **Core Engines & White-Box Math** | CHAID (classic & Exhaustive), C&RT, QUEST, explicit statistics, `TrainOnlyImputer`, `SplitConfig` frozen, `import_guard`, multiclass (`K ≥ 2`), sample weighting, population filters, UCI validation, BCBS CRE 32.4 alignment | Completed |
| **Validation, Pruning & Stability** | Hamilton-Hare holdout, stratified K-Fold CV, OOS/OOT metrics (tie-preserving HL, Gini, KS, Brier, ROC/PR), weighted cost-complexity pruning (`active_tree`), PSI/CSI/Gini Drop monitoring, Gains/Summary/Rules inspection | Completed |
| **Production Exporters & Batch Scoring** | Governed SQL/Python/Markdown exporters (`COALESCE`, `unseen_policy`, SQLite parity), JSON/XML exports, chunked atomic `score_batch`, isolated Champion-Challenger comparison | Completed |
| **IFRS 9 / ECL & MRM Audit Remediation** | Single-period `BANKING`-only IFRS 9 ECL (`PD × LGD × EAD`, Staging 1/2/3, EIR), repository hygiene, closure of `16/16` critical MRM audit findings (`CRIT-01..16`) + `MEN-05` bibliographic parity (`24` academic + `4` regulatory) | Completed |
| **Local MCP Server (`mcp_v3`)** | Headless local `stdio` adapter expanded from initial release to **`42/42` synchronized tools**, `TREEGOV_MCP_ROOT` confinement, `allow_nan=False`, anti-overwrite guards, and `threading.RLock` | Completed |
| **Desktop Workbench v2 (Phase 8.0)** | Backward-compatible `Session` Facade, `.tgproj` multi-tree persistence, Visual System v2 (`35` WCAG 2.1 AA tokens, `47` duotone SVGs), 5-step `ModelWizard`, interactive `TD`/`LR`/`RL` canvas, 7 Layer-L2 MRM dialogs, legacy v1 retirement | Completed |
| **Phase 9.1 — UX Dialogs, Extended Rules & Surrogates** | Multi-variable `DefineVariableDialog` (`DEC-52`), persistent `SurrogateRule` + `6` governed rule formats (`DEC-53`), Training-locked gains order (`DEC-54`), exploratory `scheme="none"` with mandatory MRM alerts (`DEC-55`) | Completed |
| **Phase 9.2 — Massive Univariate Screening Studio & Brand Identity** | Standalone 1,000+ predictor Master-Detail Studio, leak-free per-fold imputed K-Fold CV (`MAY-02`), logistic regression exports (CSV/Parquet/ANSI SQL, zero `WOE`/`IV`), tonal UI hierarchy, `RESEARCH` parity, official brand identity (`DEC-56..65`) | Completed |
| **Phase 9.3 — Extensible Engine Registry, Algorithmic Completeness & Live MRM Hardening** | Declarative `EngineRegistry`, CHAID $G^2$/Kass resplit/Bonferroni, C&RT Twoing/Ordered Twoing, `min_parent_size`, active `cost_matrix`/`priors`/altered priors in SHA-256 fingerprint, automated `1-SE` pruning + `unprune()`, weighted surrogates $\lambda_w$ & LPT `stratify_by="weight"`, dynamic `AdvancedOptionsDialog`, `38` MCP tools, live Summary hydration & executive UX (`DEC-66..72`), **`823/823` passing** | Completed |
| **Phase 9.4 — Interactive Tree Growth, `.tgproj` v2 & Institutional Polish** | `TreeBuilder` `prepare`/`grow_from` seam, `backend_v3/_session_structure.py`, `42` MCP tools (`+4` interactive tools), reversible `Ctrl+Z`/`Ctrl+Y` snapshot undo/redo, `Select Predictor`/`Select Surrogate`/`Define Split` (continuous/ordinal/nominal), `ORDINAL` mode imputation, canonical `<base_fp>-iN` fingerprint, `max_depth=0` root-only mode, `.tgproj` v2 full tree persistence & live rehydration, 2-mode GUI (`BANKING`/`RESEARCH`) + fail-closed `CUSTOM`, 5 MRM diagnostic charts (`Gains`, `KS`, `ROC/AUC`, `Response`, `Lift`) with individual PNG copy & bidirectional `Gains ↔ TreeMap` sync, 2-column Master-Detail Algorithm Catalog, institutional Help suite (`26+4` clickable references), 2-tab Univariate Studio, official Light/Dark brand lockups & GitHub hero banners (`DEC-73..81`), **`v1.0.0rc10`**, **`943/943` passing** | Completed |

For the full chronological history by phase, wave, and release, see [CHANGELOG.md](CHANGELOG.md). For active roadmap items and deferred technical debt, see [docs/roadmap.md](docs/roadmap.md).

---

## Academic references

- Agresti, A. (2013). *Categorical Data Analysis* (3rd ed.), §3.2.1. Wiley.
- Biggs, D., de Ville, B. & Suen, E. (1991). *A Method of Choosing Multiway Partitions for Classification and Decision Trees*. Journal of Applied Statistics 18(1), 49–62.
- Breiman, L., Friedman, J.H., Olshen, R.A. & Stone, C.J. (1984). *Classification and Regression Trees*. Wadsworth.
- Brier, G.W. (1950). *Verification of forecasts expressed in terms of probability*. Monthly Weather Review 78(1), 1–3.
- Brown, M.B. & Forsythe, A.B. (1974). *Robust Tests for the Equality of Variances*. Journal of the American Statistical Association 69(346), 364–367.
- Chan, T.F., Golub, G.H. & LeVeque, R.J. (1983). *Algorithms for Computing the Sample Variance: Analysis and Recommendations*. The American Statistician 37(3), 242–247.
- Cochran, W.G. (1954). *Some Methods for Strengthening the Common Chi-2 Tests*. Biometrics 10(4), 417–451.
- Davis, J. & Goadrich, M. (2006). *The relationship between Precision-Recall and ROC curves*. Proceedings of the 23rd International Conference on Machine Learning (ICML), 233–240.
- Fagerland, M.W., Hosmer, D.W. & Bofin, A.M. (2012). *Multinomial goodness-of-fit tests for logistic regression models*. Statistics in Medicine 31(30), 4238–4253.
- Fisher, R.A. (1925). *Statistical Methods for Research Workers*. Oliver & Boyd, Edinburgh.
- Graham, R.L. (1969). *Bounds on Multiprocessing Timing Anomalies*. SIAM Journal on Applied Mathematics 17(2), 416–429.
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
- **EBA/GL/2017/16:** Guidelines on the specification, estimation, and validation of PD/LGD parameters and treatment of defaulted exposures under the IRB approach.
- **IFRS 9 §5.5 / Appendix A:** TreeGov implements a simplified, single-period, single-scenario ECL engine (`PD × LGD × EAD`) with deterministic Staging 1/2/3, UI `% -> decimal` EIR conversion, non-negative `eir >= 0`, mandatory Stage 3 `PD = 1.0` (credit-impaired/default), and combined staged provision (`total_ecl_staged` / `ecl_applicable`) across backend, GUI, and MCP (`docs/7.0_design_ifrs9.md` §5–§6; `docs/design_decisions.md` §29). Prudential `BANKING` PDs (Jeffreys + BCBS floor) are explicitly separated from unfloored PIT accounting PDs; multi-period curves, macroeconomic scenarios, and asymmetric threshold optimization remain outside scope.

---

## Documentation map

| Document | Description |
|---|---|
| [CHANGELOG.md](CHANGELOG.md) | Full chronological release and phase history (Phases 0 through 9.4, `v1.0.0rc10`) |
| [docs/philosophy.md](docs/philosophy.md) · [Español](docs/philosophy.es.md) | Governance-first principles, bimodal design, data privacy regimes, and MRM engineering discipline |
| [docs/methodology.md](docs/methodology.md) | Explicit white-box statistical formulas and full academic/regulatory bibliography (`26` + `4`) |
| [docs/api.md](docs/api.md) | Stable 1.x Python API, `EngineRegistry`, `Session` Facade, `.tgproj` v2, `mcp_v3` (`42` tools), and `frontend_v3` layers |
| [docs/design_decisions.md](docs/design_decisions.md) | Architectural and numerical decision log (§0–§41, `DEC-01..81`) |
| [docs/roadmap.md](docs/roadmap.md) | Active roadmap (Live MCP Audit → `v1.0.0` Stable & PyPI), deferred technical debt, and post-v1.0 backlog |
| [docs/security_audit.md](docs/security_audit.md) | Threat model, sensitive-data handling policy, and MCP/export security controls |
| [docs/estado_proyecto.md](docs/estado_proyecto.md) | Executive project dossier and audited test inventory (Spanish) |

---

## License & Contact

Licensed under the **Apache License 2.0** — see [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md).

**Author:** Marco Rengel — marcrengel@gmail.com — [github.com/Marco-Rengel](https://github.com/Marco-Rengel)
