<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Marco-Rengel/treegov/main/docs/assets/treegov_banner_dark.jpg">
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Marco-Rengel/treegov/main/docs/assets/treegov_banner_light.jpg">
    <img src="https://raw.githubusercontent.com/Marco-Rengel/treegov/main/docs/assets/treegov_banner_light.jpg" alt="TreeGov — Risk Segmentation Workbench" width="760">
  </picture>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-v1.0.0rc12-0D47A1?style=flat-square" alt="Version v1.0.0rc12">
  <a href="https://github.com/Marco-Rengel/treegov/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-Apache--2.0-2E7D32?style=flat-square" alt="License Apache-2.0"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-37474F?style=flat-square" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Tests-991%2F991%20passing-2E7D32?style=flat-square" alt="Tests 991/991 passing">
  <img src="https://img.shields.io/badge/MCP-45%20tools-1565C0?style=flat-square" alt="MCP 45 tools">
  <img src="https://img.shields.io/badge/Architecture-Clean--Room%20White--Box-37474F?style=flat-square" alt="Architecture Clean-Room White-Box">
</p>

<p align="center">
  <strong>English</strong> | <a href="https://github.com/Marco-Rengel/treegov/blob/main/README.es.md">Español</a><br/>
  <a href="#executive-summary">Overview</a> ·
  <a href="#analytical--workbench-capabilities">Capabilities</a> ·
  <a href="#known-methodological-boundaries">Methodological Boundaries</a> ·
  <a href="#local-mcp-layer-45-tools">Architecture &amp; MCP</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#architectural-milestones">Milestones</a> ·
  <a href="#academic-references">References</a>
</p>

> **Institutional MRM Governance, Local Privacy vs. MCP AI-Agent Boundary & Prudential vs. IFRS 9 PIT Scope.** TreeGov is a white-box analytical workbench designed to align with **SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, and **EBA/GL/2017/16**. As with any quantitative software, regulated production deployment of models built with TreeGov rests within each institution's independent validation and model governance framework.
>
> - **Desktop Workbench (`treegov-gui`) and Python API — 100% Local Offline Execution:** TreeGov is developed exclusively with public datasets and synthetic data. In analytical use, both the Desktop Workbench and the Python API execute 100% locally and offline with zero telemetry and zero external network traffic — portfolio data never leaves the analyst's workstation. Treat `DEBUG` logs, exported HTML/Summary reports, `.tgproj` project files, and scored CSV files produced from live portfolios (which contain per-node PD estimates, segment counts, real column names, and file paths) as confidential institutional material.
> - **Local MCP Server (`treegov-mcp`) & AI-Agent Governance:** The MCP server process runs strictly locally over `stdio` without outbound network access, **but** tool responses returned to an MCP client (such as column names, metrics, decision rules, or sample rows from `get_data_preview` and `get_node_cases`) enter the context of the LLM configured in that client. In regulated banking institutions, enabling AI agents and selecting local/on-premise models versus authorized corporate models is governed strictly by each institution's Technology and Information Security policies.
> - **Generic Segment-Level PD, Prudential Floor & Institutional ECL Non-Replacement:** In `BANKING` mode (default), TreeGov estimates a **generic, segment-level statistical PD** (per-segment empirical default rate with Jeffreys Bayesian smoothing and the **BCBS CRE 32.4** prudential floor of $\ge 0.05\%$ / 5 bps for non-sovereign exposures) intended for IRB rank-ordering and risk segmentation — it is **not** a substitute for an institution's calibrated internal Through-the-Cycle (TTC) or Point-in-Time (PIT) PD models required under **IFRS 9 §5.5 / Appendix A**. Likewise, TreeGov's simplified single-period ECL calculator ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$) serves strictly as an **analytical reference and sensitivity estimator** to gauge the economic impact of a segmentation scheme; it is designed to **complement or feed** an institution's governed corporate Expected Credit Loss engine (lifetime PD curves, macroeconomic scenarios, and internal LGD/CCF/EAD models) via auditable rules — **never to replace it**.

---

## Executive summary

TreeGov is an open-source, **Clean-Room** analytical workbench built so **credit-risk analysts, econometricians, actuaries, and applied data scientists do not have to spend their time programming infrastructure and leaving statistical analysis as a secondary task**. General-purpose scripting libraries (`scikit-learn`, `statsmodels`, `R` packages) require writing boilerplate code for data partitioning, diagnostics, and rule export while offering no native Model Risk Management (MRM) governance; meanwhile, classic visual decision-tree workstations were discontinued without replacement. TreeGov restores a visual, interactive, white-box analytical environment with native regulatory governance (**SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, **EBA/GL/2017/16**, **IFRS 9**), while also offering a Python API and a local MCP interface for teams that want headless automation.

The platform implements four white-box decision-tree engines — **CHAID** (classic and **Exhaustive CHAID**), **C&RT**, and **QUEST** — over a declarative, extensible engine architecture designed to welcome future algorithm families, where every statistical formula is written explicitly in auditable Python and traced to its original peer-reviewed publication (`26` academic references and `4` regulatory standards). Governance is explicit and never silent: TreeGov operates under **two official governance modes — `BANKING` (default prudential MRM / IFRS 9, enforcing Jeffreys Bayesian smoothing and the BCBS CRE 32.4 non-sovereign PD floor of $\ge 0.05\%$) and `RESEARCH` (raw empirical probabilities $k/n$ with domain-neutral statistical terminology for healthcare, biology, marketing, or social sciences)** — cryptographically stamped into every model's SHA-256 fingerprint.

TreeGov combines automated tree induction with full **interactive step-by-step tree construction and node-level editing** — starting from the root node or refining any branch by growing one level or a full subtree, selecting alternative predictors or surrogates, manually defining split thresholds or category groupings for continuous, ordinal, and nominal variables, reordering child nodes, and undoing/redoing edits reversibly, with every structural intervention recorded in an immutable manual-override audit trail. Reproducible **`.tgproj` project files** preserve full tree structures, split rules, training-set imputations, and audit history so analysts can reopen saved projects and continue interactive editing without retraining. The workbench also delivers active misclassification-cost and class-prior modeling, automated cost-complexity pruning using Breiman's one-standard-error rule (1-SE, Breiman et al., 1984), **5 executive MRM diagnostic charts** (Cumulative Gains, KS Curve, ROC/AUC & Gini, Response Rate, and Lift, with individual PNG copy and bidirectional Gains ↔ TreeMap synchronization), a 2-column algorithm catalog, a searchable Academic & Regulatory References guide with clickable links, and a standalone **Massive Univariate Screening Studio** scalable to **1,000+ candidate predictors** for credit scoring and logistic-regression feature engineering.

---

## Philosophy

> *"Python gives you the engine. TreeGov gives you the engine, the brakes, the dashboard, the seatbelt, and the maintenance log. Which would you choose for a model that will be audited by the regulator?"*

TreeGov starts from two convictions. First, quantitative specialists should devote their time to statistical inference, risk segmentation, and economic interpretation — not to maintaining ad-hoc scripts and boilerplate reporting pipelines. Second, model governance is not a reporting layer bolted on after training, but an architectural invariant woven into every calculation. While scripting libraries provide the analytical engine, TreeGov also provides the brakes (MRM controls), the dashboard (visual interactive workbench), the seatbelt (mathematical auditability), and the maintenance log (immutable audit trail). For a model that will be scrutinized by an internal validator or banking supervisor, the choice is not merely technical — it is a governance decision.

Beyond embedding MRM controls inside the workbench, **the software itself is engineered under MRM discipline**: formal design audits before writing code, human-in-the-loop review, adversarial verification against hand-calculated mathematical oracles, and immutable traceability for every release. TreeGov is a strict **Clean-Room** reimplementation derived exclusively from peer-reviewed academic literature (Kass, Biggs et al., Breiman et al., Loh & Shih) and the documented methodology of classic visual decision-tree workstations, guaranteeing algorithmic independence and end-to-end auditability (`docs/design_decisions.md` §0.5).

*Read the full project philosophy → [docs/philosophy.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.md) · [Español](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.es.md)*

```mermaid
flowchart TB
    TG["<b>🌳 TreeGov</b><br/>Risk Segmentation Workbench<br/><i>by Marco Rengel</i>"]

    TG --> P["<b>🎯 Purpose</b><br/>Risk segmentation &<br/>Univariate Screening<br/>MRM/IFRS 9 governance"]
    TG --> M["<b>🧮 Engines</b><br/>CHAID · Exhaustive CHAID<br/>C&RT · QUEST<br/>White box + citations"]
    TG --> G["<b>🔒 Governance</b><br/>Immutable configuration<br/>SHA-256 fingerprint<br/>Audit log"]
    TG --> S["<b>🛠️ Stack</b><br/>Python 3.11+ · PySide6<br/>numpy · pandas · scipy<br/>Apache 2.0"]

    P --> ARQ["<b>🏗️ Architecture</b><br/>Strict clean room"]
    M --> ARQ
    G --> ARQ
    S --> ARQ

    ARQ --> BE["<b>treegov.core</b><br/>Analytical layer<br/>zero GUI coupling"]
    ARQ --> FE["<b>treegov.gui</b><br/>Presentation layer<br/>zero analytical math"]
    ARQ --> MC["<b>treegov.mcp</b><br/>MCP layer<br/>headless, zero GUI"]

    BE -.->|Session| FE
    BE -.->|Session| MC

    ARQ --> ST["<b>📊 Current status</b><br/>✅ Phases 0 → 9.4 Completed<br/>📦 v1.0.0rc12 (release candidate)<br/>🧪 991/991 PASSED · 47 SVG icons + brand · 45 MCP tools · EN=1,643 == ES=1,643<br/>📅 29 Dec 2026"]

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
- **The decisions:** architectural invariants, numerical defaults, and methodological trade-offs are documented transparently in [docs/design_decisions.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/design_decisions.md).
- **The model:** every trained or manually edited tree carries an immutable SHA-256 configuration fingerprint (updated deterministically on every manual override) and an immutable governance stamp.
- **The evidence:** transactional audit logging records each modeling step, backed by **`991` automated verification tests** (`49` suites) anchored to hand-verified mathematical oracles and `6` public UCI datasets.

### Why TreeGov?

| If your team needs... | Use... |
|---|---|
| Dozens or hundreds of exploratory ML algorithms | scikit-learn |
| Deep neural networks (Deep Learning) | PyTorch or TensorFlow |
| Black-box Gradient Boosting | XGBoost or LightGBM |
| **Auditable decision trees with native MRM governance** | **TreeGov** |

---

## Design principles

1. **Strict Clean-Room separation of concerns:** The canonical `treegov` package strictly decouples the analytical engine (`treegov/core/`), desktop interface (`treegov/gui/`), and headless MCP server (`treegov/mcp/`), verified continuously by automated architectural checks. Every statistical calculation lives solely in the analytical engine with zero GUI coupling, guaranteeing identical numerical outputs across visual, Python, and MCP workflows.
2. **Interpreter-level white-box enforcement & numerical stability:** An interpreter-level safeguard prevents `12` third-party black-box machine learning libraries from being imported anywhere in the platform, ensuring that every number originates from auditable, peer-reviewed formulas: centered variance estimation (Chan, Golub & LeVeque 1983), numerically stable Citardauq quadratic roots for QUEST discriminant splits (Press et al. 2007), scale-invariant reliability-weighted variance (Kish 1965), overflow-free log-space Bonferroni adjustment, exact Hamilton-Hare stratified partitioning ($Q_j=N_j \cdot p_{\text{train}}$), and tie-preserving, row-order-invariant out-of-sample Hosmer-Lemeshow goodness-of-fit testing ($\text{df} = G_{\text{eff}}$, numerical floor $\varepsilon = 10^{-6}$).
3. **Native MRM governance & anti-leakage discipline:** Model specifications are sealed into an immutable configuration and cryptographically fingerprinted with SHA-256 across hyperparameters, population filters, governance mode, and manual interventions. Missing-value imputation is fitted strictly on training folds (mean or median for continuous variables; deterministic training-set mode for ordinal and nominal predictors, with immediate rejection of non-finite values). TreeGov enforces a strict two-mode governance contract (`BANKING` and `RESEARCH`), stamped cryptographically into every model and export. Exploratory unpartitioned runs (100% training) display mandatory, non-dismissible MRM warnings, and interactive structural edits are logged to an immutable manual-override audit trail with ISO-8601 UTC timestamps, mandatory regulatory justification in `BANKING`, and reversible undo/redo snapshots.

---

## Analytical & Workbench Capabilities

| Capability | Reference | Regulatory anchor | Key characteristics |
|---|---|---|---|
| **Extensible White-Box Engine Registry** | — | SR 11-7 | Declarative white-box engine architecture exposing typed capabilities and parameters for **CHAID**, **Exhaustive CHAID**, **C&RT**, and **QUEST** (and designed to onboard future algorithm families cleanly) with automatic discovery across the Desktop Workbench, 5-step modeling wizard, advanced option panels, Python API, and local MCP tools |
| **CHAID (Classic & Exhaustive)** | Kass (1980 §3.4); Biggs, de Ville & Suen (1991); Cochran (1954); Agresti (2013); Chan, Golub & LeVeque (1983) | — | Pearson $\chi^2$ and Likelihood Ratio $G^2$ tests, iterative category merging with optional compound-group re-splitting, configurable overflow-free log-space Bonferroni adjustment (with MRM warning when disabled), Exhaustive binary merging with Cochran-eligible selection, minimum parent and child node size controls, multiclass support ($K \ge 2$), 10-quantile continuous binning $(a, b]$, and custom intervals (up to 100 cuts) |
| **C&RT** | Breiman et al. (1984 §4.3.2–§4.3.3, §4.4, §5.3); Chan, Golub & LeVeque (1983) | — | Numerically stable **Gini**, **Twoing**, and **Ordered Twoing** (honoring natural ascending class order) criteria, generalized Gini and prior-weighted growth, persistent surrogate splits with scale-invariant **weighted surrogate agreement $\lambda_w$**, minimum parent and child size controls, and multiclass support ($K \ge 2$) |
| **QUEST** | Loh & Shih (1997); Breiman et al. (1984 §4.4); Kish (1965); Press et al. (2007) | — | Unbiased Stage-1 predictor selection (ANOVA $F$, Brown-Forsythe, Levene, Pearson $\chi^2$), Kish scale-invariant reliability-weighted variance, Citardauq stable quadratic roots with cost- and prior-sensitive QDA log-odds shift ($K = 2$), and hybrid prior/cost-aware Gini sweep for multiclass targets ($K > 2$) |
| **Active Costs, Class Priors & Altered Priors** | Breiman et al. (1984 §4.4) | SR 11-7 | Active $K \times K$ misclassification cost matrix, class priors (training empirical, equal, or user-defined vector), and altered priors governing tree growth, pruning, and Bayes minimum-expected-cost terminal assignment while **strictly preserving calibrated leaf PD estimates** and the Basel PD floor; sealed into the SHA-256 model fingerprint |
| **Multiclass & Arbitrary Binary Support ($K \ge 2$)** | Hand & Till (2001) | — | End-to-end $K \ge 2$ classification including arbitrary non-null 2-class binary targets (e.g., `'Yes'`/`'No'`, `'no'`/`'yes'`, `1`/`2`) and text or non-integer multiclass labels, canonically ordered gains table, multiclass Gini and pairwise KS statistics, and dynamic $K \times K$ classification matrices across the Desktop Workbench and HTML reports |
| **Sample Weighting & Weighted Stratification** | Heeringa et al. (2010); Graham (1969) | SR 11-7 | Observation weighting across split criteria, tree induction, **scale-invariant weighted surrogate agreement $\lambda_w$**, optional **weight-stratified Holdout and $K$-Fold partitioning** (LPT balancing with weight-drift diagnostics), OOS/OOT metrics, weighted binary gains, and stability monitoring |
| **Population Filters** | — | SR 11-7 | Optional exclusion of indeterminate, insufficient-history, or no-performance observations prior to training, cryptographically recorded in the model fingerprint |
| **Jeffreys Estimator & Prudential PD Floor** | Jeffreys (1946) | BCBS CRE 32.4 | Zero-event mitigation for low-default portfolios; TreeGov operates strictly under two official governance modes — **`BANKING`** (Jeffreys Bayesian smoothing and BCBS CRE 32.4 non-sovereign PD floor $\ge 0.05\%$) and **`RESEARCH`** (raw empirical frequencies $k/n$ with domain-neutral statistical terminology) — cryptographically sealed into the model's SHA-256 fingerprint |
| **Stratified Partitioning, $K$-Fold CV & Exploratory Mode** | Kohavi (1995); Graham (1969) | SR 11-7 | Exact count-stratified Holdout via Hamilton-Hare quotas ($Q_j=N_j \cdot p_{\text{train}}$) or weight-stratified LPT partitioning (rejecting missing targets immediately), stratified $K$-Fold cross-validation, and exploratory unpartitioned mode (100% training, blocking out-of-sample evaluation while allowing external out-of-time validation, with permanent non-dismissible MRM warnings) |
| **Anti-Leakage Imputation & Large-CSV Type Consistency** | — | SR 11-7 / OCC 2011-12 | Statistics fitted strictly on training folds (mean or median for continuous variables; deterministic training-set mode for all ordinal and nominal predictors, rejecting $\pm\infty$ values immediately), deterministic full-scan loading (`low_memory=False`) and consistent categorical scalar normalization for large `> 100 MB` CSV portfolios, propagated automatically as SQL `COALESCE` defaults to production rule exporters and saved `.tgproj` project files |
| **Interactive Tree Growth, Node-Level Editing & Automated 1-SE Pruning** | Breiman et al. (1984 §3.4.3, §11.5) | SR 11-7 / EBA | Full node-level interactive editing — interactive step-by-step tree construction starting from the root node, growing one level or a single branch, removing branches or levels, selecting alternative predictors or surrogates, manually defining continuous, ordinal, or nominal split rules, and reordering child nodes — with reversible undo/redo snapshots, strict protection of Testing/OOT holdout samples, and an immutable manual-override audit trail. Complemented by **automated cost-complexity pruning using Breiman's one-standard-error rule (1-SE / $m$-SE, Breiman et al., 1984)** (blocked in unpartitioned exploratory mode) and explicit reversible unpruning |
| **OOS / OOT Validation** | Hanley & McNeil (1982); Hosmer & Lemeshow (1980); Hosmer, Lemeshow & Sturdivant (2013); Brier (1950); Massey (1951); Davis & Goadrich (2006) | Basel; SR 11-7 | Discrimination and calibration diagnostics: $\text{Gini} = 2 \cdot \text{AUC} - 1$, $\text{KS} = \max \lvert \text{TPR} - \text{FPR} \rvert$, tie-preserving row-order-invariant Hosmer-Lemeshow goodness-of-fit ($\text{df} = G_{\text{eff}}$, $\varepsilon = 10^{-6}$), Brier score, ROC/AUC, PR-AUC, weighted binary accuracy, configurable unseen-category handling (`exclude`, `majority`, `error`) across Holdout OOS, $K$-Fold CV, and OOT validation, and cross-validation-compatible out-of-time evaluation |
| **Stability Monitoring (PSI / CSI / Gini Drop)** | Siddiqi (2006) | Basel / EBA | Leaf-level `PSI` and predictor-level `CSI` with validated smoothing guard, half-open intervals $(a, b]$, explicit missing-value category, constant-variable drift detection, and an undetermined Gini-drop guard whenever training Gini is non-positive |
| **UCI Benchmark Validation** | UCI ML Repository | SR 11-7 | Reproducible benchmark suite anchored to `6` public UCI datasets (`German Credit`, `Car Evaluation`, `Balance Scale`, `Breast Cancer WDBC`, `Iris`, `Blood Transfusion`) and hand-verified statistical oracles |
| **Massive Univariate Screening Studio** | — | SR 11-7 | Standalone master-detail workspace scalable to **1,000+ candidate predictors**, featuring two configuration tabs (`Variables` & `Parameters`, configurable Holdout % and CV folds) and two inspection tabs (`Bins / Leaves` & `Rule Preview`), leak-free per-fold imputed $K$-Fold CV, Holdout, or warned exploratory mode, cross-engine parameter isolation, binary and multiclass MRM guards, responsive background execution with cancellation, one-click promotion of any variable tree to the main workbench with full univariate provenance, and training-fitted logistic-regression feature exports (prefixes `pd`, `node`, `bin`, and $\text{logit}(p)$ with prefix `logit_pd` — e.g., `pd_age`, `logit_pd_age` — zero `WOE`/`IV`) to formula-safe CSV, Parquet, consolidated bin tables, bulk rules, and unified ANSI SQL |
| **Governed Production Exports** | — | SR 11-7 / EBA | **6 rule formats** (`SQL CASE WHEN`, `SQL Selecting Cases`, `SQL Assigning Values`, `Python`, `Decision IF...THEN`, `Markdown`) with optional persistent surrogate cascades, human-readable category labels, training-set `COALESCE` defaults, explicit unseen-category policies (`exclude`, `majority`, `error`), verified numerical parity across SQL (SQLite), Python, and internal scoring, structured JSON and XML model exports with full governance metadata, and script-free HTML5 audit reports |
| **Desktop Workbench (PySide6)** | — | SR 11-7 | Reproducible **`.tgproj` project files** (reopen saved projects and continue interactive editing without retraining), guided 5-step modeling wizard with a 2-column algorithm catalog and strict two-mode governance (`BANKING` / `RESEARCH`), dynamic engine parameter panels, interactive top-down or horizontal tree canvas with per-node Testing/OOT breakdowns and predicted-class highlighting, **5 executive MRM diagnostic charts** (Cumulative Gains, KS Curve, ROC/AUC & Gini, Response Rate, and Lift, with individual PNG copy and bidirectional Gains ↔ TreeMap sync), searchable Academic & Regulatory References, Keyboard Shortcuts, and Governance Guide help suite, Light/Dark themes, and exact bilingual EN/ES parity (`1,643 == 1,643`) |
| **Batch Scoring, Champion-Challenger & Simplified IFRS 9 ECL** | — | SR 11-7; IFRS 9 §5.5 | Chunked atomic batch scoring (with overwrite and in-place protection); isolated Champion-Challenger comparison over common routed populations (automatically flagging mixed-governance comparisons); and a strictly `BANKING`-only single-period Expected Credit Loss calculator ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$, deterministic Staging 1/2/3, non-negative effective interest rate discounting $\frac{1}{1 + \text{EIR}}$, mandatory Stage 3 $\text{PD} = 1.0$, and combined staged provision) |

### Node Header Color Semantics

In the interactive tree canvas (`treegov/gui/node_item.py`), node header coloring reflects the active governance mode:

- **`BANKING` mode:** Node headers encode relative risk against the root portfolio event rate $r_0$:
  - **Blue:** Root node (portfolio baseline reference $r_0$).
  - **Green:** Low relative risk ($r < 0.7 \cdot r_0$).
  - **Amber:** Moderate / baseline risk band ($0.7 \cdot r_0 \le r \le 1.3 \cdot r_0$).
  - **Red:** Elevated relative risk ($r > 1.3 \cdot r_0$).
- **`RESEARCH` mode:** All nodes (root and descendants) use a uniform neutral header without credit-risk traffic-light coloring.

### Large-Scale Public Portfolio Empirical Validation

Beyond the bundled `6`-dataset UCI regression suite, TreeGov has been verified live across four large-scale public credit, marketing, and insurance portfolios spanning `30,000` to `595,212` observations (`119.6 MB`). *Note: these public UCI/OpenML portfolios are downloaded locally for verification and are not redistributed inside this repository.*

| Public Portfolio | Dimensions & Target | Engine & Mode | Runtime | OOS Discrimination |
|---|---|---|---|---|
| **Taiwan Credit Card Default** (OpenML #42477) | `30,000 × 25` | `CHAID_EXHAUSTIVE` ($G^2$, `BANKING`) | `2.8 s` | `AUC = 0.7668` · `Gini = 0.5336` · `KS = 0.3981` |
| **Bank Marketing Full** (UCI #222) | `45,211 × 17` (`'no'`/`'yes'`) | `CHAID` (`RESEARCH`) | `0.8 s` | `AUC = 0.8010` · `Gini = 0.6020` · `KS = 0.4431` |
| **Give Me Some Credit** (OpenML #46929) | `150,000 × 11` (`'No'`/`'Yes'`) | `QUEST` (`BANKING`) | `0.4 s` | `AUC = 0.8045` · `Gini = 0.6089` · `KS = 0.5033` |
| **Porto Seguro Safe Driver** (OpenML #42742) | `595,212 × 58` (`119.6 MB`) | `C&RT` (10:1 costs + adjusted priors + 2 surrogates, `BANKING`) | Load `0.9 s` / Partition `1.3 s` / Train `14.4 s` / OOS `0.6 s` | `AUC = 0.5943` · `Gini = 0.1885` · `KS = 0.1539` |

---

## Known Methodological Boundaries

In accordance with SR 11-7 conceptual soundness and transparent MRM disclosure, TreeGov explicitly documents **four methodological scope boundaries of version 1.0**:

1. **Generic Segment-Level PD vs. Institutional TTC/PIT Models & Single-Period ECL Scope:** In `BANKING` mode, TreeGov produces a **generic, segment-level statistical PD** (empirical segment default rate with Jeffreys Bayesian smoothing and the **BCBS CRE 32.4** floor of $\ge 0.05\%$ for non-sovereign exposures) for IRB rank-ordering and risk segmentation; it does **not** replace an institution's own calibrated internal Through-the-Cycle (TTC) or unfloored Point-in-Time (PIT) accounting PD models required under **IFRS 9 §5.5 / Appendix A**. Likewise, TreeGov's single-period, single-scenario ECL calculator ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$, deterministic Staging 1/2/3, optional $\frac{1}{1 + \text{EIR}}$ discounting) is strictly an **analytical reference and sensitivity estimator** to evaluate the economic impact of a segmentation scheme: regulated institutions rely on their own governed corporate Expected Credit Loss engines (multi-period lifetime PD curves, macroeconomic scenario weighting, and internal LGD/CCF/EAD models), which TreeGov is designed to **complement or feed** through auditable rules — **never to replace** (`docs/7.0_design_ifrs9.md` §5–§6; `docs/design_decisions.md` §29).
2. **Continuous Regression Targets:** While the underlying CHAID (ANOVA $F$) and C&RT (centered variance) mathematical kernels support continuous response variables, the end-to-end modeling session, Desktop Workbench, and MRM validation pipeline are currently scoped to classification targets (binary and multiclass categorical outcomes, $K \ge 2$).
3. **Direct Weight-Mass Scaling (No Complex-Survey Rao-Scott / DEFF Corrections):** Sample weights apply direct weight-mass moments without complex-survey design-effect (Rao-Scott / DEFF) adjustments (Heeringa et al. 2010 §5.3). Consequently, weighted Pearson $\chi^2$, Likelihood Ratio $G^2$, and weighted Hosmer-Lemeshow $\chi^2_{\text{HL}}$ scale linearly with mean weight $\bar{w}$: when raw monetary weights with large mean ($\bar{w} \gg 1$, e.g., EAD) are supplied, analysts should interpret $p_{\text{HL}}$ accordingly or supply unit-mean normalized weights ($\sum w_i = n$) when case-weight calibration inference is desired (`docs/methodology.md` §1.9bis, §8.9bis).
4. **Deliberate Exclusion of `WOE` / `IV`:** TreeGov intentionally omits Weight of Evidence (`WOE`) and Information Value (`IV`) in favor of calibrated segment probabilities (prefix `pd`) and boundary-safe log-odds discretization (prefix `logit_pd`, e.g., `pd_age` and `logit_pd_age`). Because $\text{logit}(p) = \ln\left(\frac{p}{1 - p}\right)$ satisfies the exact identity $\text{WOE}_i = \text{logit}(p_i) - \text{logit}(p_0)$ (where $p_0$ is the portfolio baseline default rate), calibrated logit-PD discretization retains full mathematical equivalence with `WOE` up to an intercept shift while preventing target-rate leakage and preserving strict probability calibration (`docs/design_decisions.md` §39).

---

## Local MCP Layer (45 Tools)

TreeGov exposes its analytical engine to LLM agents through the **Model Context Protocol (MCP)** over local `stdio` transport — completely headless (zero GUI dependencies), with zero telemetry and zero outbound network traffic from the server process itself. Note that tool responses returned to an MCP client enter the context of whichever LLM is configured in that client; in regulated banking environments, enabling AI agents and selecting local/on-premise versus corporately authorized models is governed strictly by each institution's Technology and Information Security policies.

- **Complete Analytical Parity (`45` Synchronized Tools):** All **`45` tools** operate over the exact same analytical session used by the Desktop Workbench, covering engine discovery (distinguishing mathematical capabilities from session-supported v1.0 target types), full session reset for multi-dataset workflows, dataset variable profiling, stratified Holdout/$K$-Fold/exploratory partitioning (including weight-stratified balancing), all four decision-tree engines (with active misclassification costs, class priors, and arbitrary 2-class binary targets), automated cost-complexity pruning using Breiman's one-standard-error rule (1-SE) and interactive cost-complexity pruning, interactive node-level editing (candidate inspection, targeted branch growth, manual split definition, child reordering, and undo/redo), OOS/OOT validation with configurable `unseen_policy` and PSI/CSI stability monitoring, all 6 governed rule formats, structured JSON and XML model exports, training-locked gains tables, Massive Univariate Screening and logistic-regression feature exports, batch scoring, Champion-Challenger comparison (`challenger - champion` deltas), and `BANKING`-only simplified IFRS 9 ECL.
- **Local Security, Compact Payloads & Integrity Controls:** Strict filesystem confinement inside `TREEGOV_MCP_ROOT` (defaults to the current working directory) for CSV, Parquet, SQL, JSON, and XML artifacts; compact session responses stripping raw row-index arrays (`n_train`, `n_test`, `n_cv_folds`) so 500k+ portfolios stay cleanly within LLM context windows; atomic write and overwrite/in-place protection across batch scoring and file exports; thread-safe request serialization across all `45` tools; strict integer schema typing (rejecting boolean-to-integer coercion) and strict finite-number JSON validation; clean pre-training guards and immediate parameter/governance checks; and interpreter-level black-box ML blocking active at startup.
- **Installation & Invocation:** `pip install --pre "treegov[mcp]"` and launch via `treegov-mcp`. Compatible with **Claude Desktop**, **Claude Code**, **Antigravity**, **OpenCode**, and any standard local `stdio` MCP client (see [docs/user_manual.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/user_manual.md#13-local-mcp-server-treegov-mcp-45-tools--institutional-ai-governance) for exact client configuration and institutional Information Security guidance).

### Technology stack

| Layer | Dependencies | Purpose |
|---|---|---|
| **Runtime** | Python `>= 3.11` (verified on 3.11 / 3.12) | Core language runtime |
| **Analytical core** | `numpy >= 1.24`, `pandas >= 2.0`, `scipy >= 1.10` (`scipy.stats`) | Explicit white-box numerical and statistical computation |
| **Data ingestion & export** | `pyarrow >= 12.0`, `openpyxl >= 3.1` | 7 Group 1 input formats (`.csv`, `.csv.gz`, `.tsv`, `.txt`, `.xlsx`, `.parquet`, `.feather`) and atomic `.csv` / `.parquet` outputs |
| **Desktop GUI** | `PySide6 >= 6.5` | Cross-platform Desktop Workbench (`treegov/gui/`) |
| **Optional integrations** | `mcp >= 1.0.0, < 2.0.0`, `pytest >= 7.0` | Headless local MCP `stdio` server (`treegov/mcp/`) and test runner |

**Blocked black-box ML libraries (`12` roots enforced at interpreter import time by `treegov/core/import_guard.py`):**
`sklearn`, `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`, `tensorflow`, `keras`.

### Repository structure

```text
TreeGov/
├── treegov/                     # Canonical top-level Python package (import treegov)
│   ├── __init__.py              # Public API exports (Session, FlowState, PredictorType, TargetType) & import_guard
│   ├── cli.py                   # Headless CLI entry point (console script: treegov / python -m treegov)
│   ├── core/                    # Pure white-box analytical engine (0 GUI deps, 0 black-box ML)
│   │   ├── chaid_engine.py      # Classic CHAID (Pearson chi-square, G², Bonferroni) & Exhaustive CHAID
│   │   ├── crt_engine.py        # C&RT (Gini, Twoing, Ordered Twoing, costs/priors, weighted surrogates)
│   │   ├── quest_engine.py      # QUEST (unbiased Stage-1 tests, Citardauq QDA, multiclass Gini sweep)
│   │   ├── statistics.py        # Explicit peer-reviewed statistical tests & numerical routines
│   │   ├── splitting.py         # Stratified Holdout (Hamilton-Hare / LPT weight) & K-Fold CV
│   │   ├── imputation.py        # Leakage-free training-only imputation & categorical normalization
│   │   ├── validation.py        # OOS/OOT metrics (Gini, KS, tie-preserving Hosmer-Lemeshow, Brier, ROC/PR)
│   │   ├── pruning.py           # Cost-complexity pruning & automated 1-SE selection
│   │   ├── stability.py         # PSI, CSI, and Gini-drop drift monitoring
│   │   ├── exporters.py         # 6 governed rule formats (SQL, Python, IF...THEN, Markdown) & JSON/XML model exports
│   │   ├── scoring.py           # Chunked atomic batch scoring & Champion-Challenger comparison
│   │   ├── ecl.py               # Simplified single-period IFRS 9 ECL calculator (BANKING only)
│   │   ├── project_io.py        # Reproducible .tgproj project persistence
│   │   ├── session_state.py     # Unified analytical session API (shared by GUI, Python, and MCP)
│   │   └── import_guard.py      # Interpreter-level blocker for 12 black-box ML libraries
│   ├── gui/                     # Cross-platform PySide6 Desktop Workbench (zero analytical math logic)
│   │   ├── app.py               # Desktop Workbench entry point (console script: treegov-gui)
│   │   └── resources/           # 47 semantic SVG icons & Light/Dark brand identity assets
│   └── mcp/                     # Headless local stdio MCP adapter (45 analytical tools, zero GUI deps)
│       └── entrypoint.py        # MCP server entry point (console script: treegov-mcp)
├── docs/                        # Methodology, API reference, governance decisions, security audit & banners
├── tests/                       # 49 test suites (991/991 passing, hand-verified oracles, 1M benchmark)
├── scripts/                     # Public UCI dataset download & reproducible validation utilities
├── CHANGELOG.md                 # Full chronological release and phase history
├── treegov_gui.py               # Thin local launcher delegating to treegov.gui.app:main
├── treegov_mcp.py               # Thin local launcher delegating to treegov.mcp.entrypoint:main
├── pyproject.toml               # Package metadata, console scripts & optional [mcp]/[dev] dependencies (v1.0.0rc12)
├── requirements.txt             # Working minimum pins (pyproject.toml is source of truth)
├── LICENSE                      # Apache License 2.0
└── NOTICE.md                    # Legal notice and attribution
```

---

## Quick start

### 1. Installation (PyPI)

```bash
pip install --pre treegov
# With the optional local MCP adapter for LLM clients:
pip install --pre "treegov[mcp]"
```

*(From a local source checkout: `pip install -e ".[mcp,dev]"`.)*

### 2. Desktop Workbench (PySide6)

```bash
treegov-gui
```

### 3. Headless CLI Demo

```bash
treegov
```

### 4. Headless Python API

```python
from treegov import Session

s = Session()
s.load_dataset("data/credit_risk_dataset.csv")
s.fix_spec(target="default", target_class=1, class_labels={1: "Default", 0: "Non-Default"})
s.partition(train_frac=0.7, seed=42, scheme="holdout")
s.train("CRT", max_depth=4, min_child_size=50, pd_floor=0.0005, apply_jeffreys=True)
s.evaluate_oos(unseen_policy="exclude")

print(s.active_tree.params_fingerprint)
print(s.get_rules(format="sql", unseen_policy="majority", include_surrogates=True))
```

### 5. Local MCP Server (`stdio`, 45 Tools)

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
# Expected: 991 passed, 0 failed
```

---

## Architectural Milestones

| Milestone | Scope | Status |
|---|---|---|
| **Core Engines & White-Box Math** | CHAID (classic & Exhaustive), C&RT, QUEST, explicit peer-reviewed statistical routines, leakage-free training-only imputation, immutable model specifications, interpreter-level black-box ML blocking, multiclass ($K \ge 2$), sample weighting, population filters, UCI validation, and BCBS CRE 32.4 alignment | Completed |
| **Validation, Pruning & Stability** | Exact Hamilton-Hare stratified holdout, stratified $K$-Fold CV, OOS/OOT validation (tie-preserving Hosmer-Lemeshow, Gini, KS, Brier, ROC/PR), weighted cost-complexity pruning, PSI/CSI/Gini-drop stability monitoring, and Gains/Summary/Rules inspection | Completed |
| **Production Exporters & Batch Scoring** | Governed SQL, Python, and Markdown rule exporters (`COALESCE` defaults, unseen-category policies, verified SQLite parity), structured JSON and XML model exports, chunked atomic batch scoring, and isolated Champion-Challenger comparison | Completed |
| **IFRS 9 ECL & MRM Audit Remediation** | Single-period `BANKING`-only IFRS 9 ECL ($\text{PD} \times \text{LGD} \times \text{EAD}$, deterministic Staging 1/2/3, EIR discounting), repository hygiene, full remediation of all critical MRM audit findings, and verified bibliographic parity | Completed |
| **Local MCP Server** | Headless local `stdio` adapter expanded to **`45` synchronized analytical tools** (including full session reset and structured JSON/XML model exports), strict integer schema typing, clean trained-model guards, workspace directory confinement, overwrite protection, finite-number JSON validation, and thread-safe execution | Completed |
| **Desktop Workbench Architecture** | Unified analytical session facade, multi-tree `.tgproj` project persistence, WCAG 2.1 AA visual system (`47` semantic SVG icons), guided 5-step modeling wizard, interactive top-down and horizontal tree canvas, and full MRM diagnostic dialogs | Completed |
| **Extended Rules, Surrogates & Exploratory Mode** | Multi-variable role definition, persistent surrogate splits across `6` governed rule formats, training-locked gains ordering, and exploratory unpartitioned mode (100% training) with permanent MRM alerts | Completed |
| **Massive Univariate Screening Studio & Brand Identity** | Standalone 1,000+ predictor master-detail screening studio, leak-free per-fold imputed $K$-Fold CV, calibrated logistic-regression feature exports (CSV, Parquet, ANSI SQL; zero `WOE`/`IV`), refined visual hierarchy, `RESEARCH` parity, and official brand identity | Completed |
| **Extensible Engine Registry & Algorithmic Completeness** | Declarative white-box engine registry, CHAID $G^2$ / merged-group re-splitting / log-space Bonferroni, C&RT Twoing and Ordered Twoing, minimum parent size controls, active misclassification costs and class priors sealed in SHA-256 fingerprints, automated cost-complexity pruning under Breiman's one-standard-error rule (1-SE) and reversible unpruning, scale-invariant weighted surrogates $\lambda_w$, weight-stratified partitioning, dynamic engine parameter panels, and live summary metrics | Completed |
| **Interactive Tree Growth, Large-Scale Hardening & Canonical `treegov` Package** | Step-by-step interactive tree construction from the root node, node-level growth, predictor/surrogate selection, manual split definition (continuous, ordinal, nominal), child reordering, training-set mode imputation for ordinal predictors, reversible undo/redo snapshots with canonical override fingerprinting, full `.tgproj` project persistence (reopen and edit without retraining), two-mode governance (`BANKING` / `RESEARCH`), 5 executive MRM diagnostic charts (Cumulative Gains, KS, ROC/AUC, Response Rate, Lift) with PNG copy and Gains ↔ TreeMap sync, 2-column algorithm catalog, institutional Help suite (`26+4` clickable references), 2-tab Univariate Studio, Light/Dark brand assets, large-scale 30k–595k portfolio hardening (arbitrary 2-class binary targets, configurable `unseen_policy` on OOS/CV/OOT, large-CSV `> 100 MB` type consistency, compact MCP session payloads), canonical `treegov/` package namespace (`treegov`, `treegov-gui`, `treegov-mcp`), bilingual EN/ES User Manual with automated screenshots, **`v1.0.0rc12`**, **`991/991` passing** | Completed |

For the full chronological history by phase and release, see [CHANGELOG.md](https://github.com/Marco-Rengel/treegov/blob/main/CHANGELOG.md). For active roadmap items and deferred technical debt, see [docs/roadmap.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/roadmap.md).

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
- **Basel (BCBS CRE 32.4):** Prudential IRB PD floors ($\ge 0.05\%$ / 5 bps for corporate, bank, and retail exposures; sovereign exceptions such as $0.03\%$ must be configured explicitly outside the default non-sovereign `BANKING` floor).
- **EBA/GL/2017/16:** Guidelines on the specification, estimation, and validation of PD/LGD parameters and treatment of defaulted exposures under the IRB approach.
- **IFRS 9 §5.5 / Appendix A:** TreeGov includes a simplified, single-period, single-scenario Expected Credit Loss calculator ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$) with deterministic Staging 1/2/3, non-negative effective interest rate discounting ($\frac{1}{1 + \text{EIR}}$), mandatory Stage 3 $\text{PD} = 1.0$ (credit-impaired/default), and combined staged provision across the Desktop Workbench, Python API, and local MCP (`docs/7.0_design_ifrs9.md` §5–§6; `docs/design_decisions.md` §29). As stated in the regulatory notice, the leaf PD in `BANKING` mode is a generic, segment-level statistical probability (with Jeffreys smoothing and the BCBS CRE 32.4 floor) distinct from an institution's unfloored Point-in-Time (PIT) accounting PD, and the simplified ECL calculator serves strictly as an analytical reference and sensitivity estimator designed to complement — never replace — an institution's governed corporate Expected Credit Loss engine.

---

## Documentation map

| Document | Description |
|---|---|
| [docs/user_manual.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/user_manual.md) · [Español](https://github.com/Marco-Rengel/treegov/blob/main/docs/user_manual.es.md) | Complete 14-section bilingual User Manual: installation, Group 1 formats, Desktop Workbench tour, node color semantics, deep algorithm rationale, 5-step wizard, multiclass ($K \ge 3$), `RESEARCH` walkthrough, interactive editing, analytical sub-views & MRM thresholds, univariate studio, validation tools & FAQ, full menu/shortcut reference, local MCP setup (Claude Desktop, Claude Code, Antigravity, OpenCode), and complete `26 + 4` bibliography (28 EN + 28 ES screenshots) |
| [CHANGELOG.md](https://github.com/Marco-Rengel/treegov/blob/main/CHANGELOG.md) | Full chronological release and phase history (`v1.0.0rc12`) |
| [docs/philosophy.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.md) · [Español](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.es.md) | Governance-first principles, bimodal design, data privacy regimes, and MRM engineering discipline |
| [docs/methodology.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/methodology.md) | Explicit white-box statistical formulas and full academic/regulatory bibliography (`26` + `4`) |
| [docs/api.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/api.md) | Stable 1.x Python API, engine registry, unified session interface, `.tgproj` project persistence, and local MCP (`45` tools) |
| [docs/design_decisions.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/design_decisions.md) | Complete architectural and numerical decision log |
| [docs/roadmap.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/roadmap.md) | Active roadmap (`v1.0.0` Stable & PyPI), deferred technical debt, and post-v1.0 backlog |
| [docs/security_audit.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/security_audit.md) | Threat model, sensitive-data handling policy, and MCP/export security controls |

---

## License & Contact

Licensed under the **Apache License 2.0** — see [LICENSE](https://github.com/Marco-Rengel/treegov/blob/main/LICENSE) and [NOTICE.md](https://github.com/Marco-Rengel/treegov/blob/main/NOTICE.md).

**Author:** Marco Rengel — marcrengel@gmail.com — [github.com/Marco-Rengel](https://github.com/Marco-Rengel)
