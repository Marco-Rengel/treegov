<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Marco-Rengel/treegov/main/docs/assets/treegov_banner_dark.jpg">
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Marco-Rengel/treegov/main/docs/assets/treegov_banner_light.jpg">
    <img src="https://raw.githubusercontent.com/Marco-Rengel/treegov/main/docs/assets/treegov_banner_light.jpg" alt="TreeGov — Risk Segmentation Workbench" width="760">
  </picture>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-v1.0.0rc15-0D47A1?style=flat-square" alt="Version v1.0.0rc15">
  <a href="https://github.com/Marco-Rengel/treegov/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-Apache--2.0-2E7D32?style=flat-square" alt="License Apache-2.0"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-37474F?style=flat-square" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Tests-1%2C073%2F1%2C073%20passing-2E7D32?style=flat-square" alt="Tests 1,073/1,073 passing">
  <img src="https://img.shields.io/badge/MCP-45%20tools-1565C0?style=flat-square" alt="MCP 45 tools">
  <img src="https://img.shields.io/badge/Architecture-Clean--Room%20White--Box-37474F?style=flat-square" alt="Architecture Clean-Room White-Box">
</p>

<p align="center">
  <strong>English</strong> | <a href="https://github.com/Marco-Rengel/treegov/blob/main/README.es.md">Español</a><br/>
  <a href="#executive-summary">Overview</a> ·
  <a href="#analytical-capabilities">Capabilities</a> ·
  <a href="#known-methodological-boundaries">Methodological Boundaries</a> ·
  <a href="#optional-automation-python--local-mcp-45-tools">Python &amp; MCP</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#project-status">Status</a> ·
  <a href="#academic-references">References</a>
</p>

> **Institutional Governance, Data Privacy & Regulatory Scope.** TreeGov aligns with **SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, and **EBA/GL/2017/16**; production deployment of any model built with TreeGov rests within each institution's independent validation framework.
>
> - **Local Offline Execution (Desktop & Python):** Developed exclusively with public and synthetic data, both `treegov-gui` and the Python interface run 100% locally and offline with zero telemetry or network traffic. Treat `DEBUG` logs, exported HTML reports, `.tgproj` project files, and scored CSV or Parquet files produced from live portfolios as confidential institutional material.
> - **Optional Local MCP AI Boundary:** The optional `treegov-mcp` server runs locally without outbound network access, but its responses enter the context of the configured LLM client. Enabling AI assistants and choosing local versus authorized corporate models is governed strictly by each institution's Information Security policy.
> - **Segment-Level PD vs. Institutional TTC/PIT & ECL Scope:** In `BANKING` mode, TreeGov estimates a generic segment-level statistical PD (Jeffreys smoothing and the BCBS CRE 32.4 floor $\ge 0.05\%$) for IRB rank-ordering, not a substitute for calibrated internal TTC or unfloored **IFRS 9** PIT models; its single-period ECL calculator is strictly an analytical reference designed to feed or complement — never replace — a governed corporate ECL engine.

---

## Executive Summary

TreeGov is an open-source, **Clean-Room** analytical workbench built so credit-risk analysts, econometricians, actuaries, biostatisticians, applied statisticians, applied data scientists, researchers, and independent Model Risk Management (MRM) validators can devote their time to statistical inference, risk segmentation, and economic interpretation rather than programming repetitive infrastructure. General-purpose statistical libraries (`scikit-learn`, `statsmodels`, R packages) require boilerplate code for partitioning, diagnostics, and rule export without native MRM governance; closed proprietary corporate suites restrict methodological transparency; and classic visual decision-tree workstations were discontinued without replacement. TreeGov restores an interactive, visual, white-box analytical environment with native regulatory governance (**SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, **EBA/GL/2017/16**, **IFRS 9**), alongside optional Python and local MCP interfaces for automated workflows.

The workbench implements four classical white-box decision-tree engines — **CHAID** (classic and **Exhaustive CHAID**), **C&RT**, and **QUEST** — where every test statistic, split criterion, and calibration formula is written explicitly and cited to its primary peer-reviewed publication (`26` academic references and `4` regulatory standards). Governance is explicit under **two official modes — `BANKING` (default prudential MRM/IFRS 9, applying Jeffreys Bayesian smoothing and the BCBS CRE 32.4 non-sovereign PD floor $\ge 0.05\%$) and `RESEARCH` (raw empirical frequencies $k/n$ with domain-neutral statistical terminology for health, economics, marketing, biology, and academia)** — cryptographically stamped into every model's SHA-256 fingerprint. TreeGov unifies automated induction, interactive step-by-step tree construction and node-level editing, active misclassification costs and class priors, automated Breiman 1-SE cost-complexity pruning, executive MRM diagnostics, reproducible `.tgproj` project files, and a standalone **Massive Univariate Screening Studio** scalable to **1,000+ candidate predictors**.

---

## Philosophy

> *"Python gives you the engine. TreeGov gives you the engine, the brakes, the dashboard, the seatbelt, and the maintenance log. Which would you choose for a model that will be audited by the regulator?"*

TreeGov rests on two convictions: quantitative specialists should spend their judgment on statistical inference and economic interpretation rather than plumbing code, and model governance must be an invariant woven into every calculation rather than a report attached afterward. Built as a strict **Clean-Room** reimplementation from peer-reviewed literature (Kass, Biggs et al., Breiman et al., Loh & Shih), TreeGov guarantees algorithmic independence, hand-verifiable mathematics, and end-to-end auditability ([docs/design_decisions.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/design_decisions.md) §0.5).

*Read the full project philosophy → [docs/philosophy.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.md) · [Español](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.es.md)*

```mermaid
flowchart TB
    TG["<b>🌳 TreeGov</b><br/>Risk Segmentation Workbench<br/><i>by Marco Rengel</i>"]

    TG --> P["<b>🎯 Purpose</b><br/>Risk segmentation &<br/>Univariate Screening<br/>MRM/IFRS 9 governance"]
    TG --> M["<b>🧮 Engines</b><br/>CHAID · Exhaustive CHAID<br/>C&RT · QUEST<br/>White box + citations"]
    TG --> G["<b>🔒 Governance</b><br/>Immutable configuration<br/>SHA-256 fingerprint<br/>Audit log"]
    TG --> S["<b>🛠️ Stack</b><br/>Python 3.11+ · PySide6<br/>numpy · pandas · scipy<br/>Apache 2.0"]

    P --> ARQ["<b>🏗️ Separation</b><br/>Strict clean room"]
    M --> ARQ
    G --> ARQ
    S --> ARQ

    ARQ --> BE["<b>treegov.core</b><br/>Analytical engine<br/>zero GUI coupling"]
    ARQ --> FE["<b>treegov.gui</b><br/>Visual workbench<br/>zero analytical math"]
    ARQ --> MC["<b>treegov.mcp</b><br/>Programmatic MCP<br/>zero GUI coupling"]

    BE -.->|Session| FE
    BE -.->|Session| MC

    ARQ --> ST["<b>📊 Current status</b><br/>✅ Phases 0 → 9.4 Completed<br/>📦 v1.0.0rc15 (release candidate)<br/>🧪 4 white-box engines · 1,073/1,073 tests · 45 MCP tools · Bilingual EN/ES Manual<br/>📅 Dec 31, 2026"]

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

An analytical segmentation workbench conceived for credit risk with native MRM/IFRS 9 governance — implementing CHAID (Kass, 1980), Exhaustive CHAID (Biggs et al., 1991), C&RT (Breiman et al., 1984), and QUEST (Loh & Shih, 1997) with auditable white-box mathematics — and designed to serve both regulated finance and non-banking quantitative disciplines without programming infrastructure.

Every stage of the modeling lifecycle produces deterministic, verifiable evidence for internal MRM validators, peer reviewers, and banking supervisors:

- **The code & formulas:** every split criterion, variance estimator, p-value adjustment, and calibration metric is written explicitly in Python and cited to its primary peer-reviewed publication.
- **The methodological decisions:** numerical defaults, statistical conventions, and methodological trade-offs are documented transparently in [docs/design_decisions.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/design_decisions.md).
- **The model fingerprint:** every trained or manually edited tree carries an immutable SHA-256 configuration fingerprint (updated deterministically on every manual override) and a cryptographically stamped governance mode.
- **The empirical evidence:** transactional audit logging records every modeling action, backed by **`1,073` automated verification tests** across **`56` suites** anchored to hand-verified mathematical oracles and **`6` public UCI datasets**.

### Why TreeGov?

| If your team needs... | Use... |
|---|---|
| Broad exploratory ML libraries via custom programming | `scikit-learn` |
| Deep neural networks | `PyTorch` or `TensorFlow` |
| Black-box gradient boosting for maximum raw lift | `XGBoost` or `LightGBM` |
| Closed proprietary corporate suites with opaque internals | Commercial legacy enterprise suites |
| Interactive visual decision-tree workflows once offered by discontinued classic tools — now rebuilt as auditable white-box software with native MRM governance | **TreeGov** |

### Beyond Banking: Applied Disciplines

**Conceived for Banking, Built for Multiple Disciplines.** Although TreeGov was conceived for regulated credit risk, it is **not exclusive to banking**. Its explicit two-mode contract (`BANKING` vs. `RESEARCH`) lets quantitative specialists across six applied disciplines work with the same classical white-box decision-tree methodology without banking jargon where regulation does not apply:

1. **Banking, Credit Bureaus, Credit Risk & Insurance (`BANKING`):** credit scoring, bureau score development, origination, collections, risk-based pricing, actuarial loss and claims segmentation, fraud screening, and independent MRM validation.
2. **Health, Biostatistics & Epidemiology (`RESEARCH`):** clinical patient stratification, multiclass diagnosis, prognosis, epidemiological risk factors, and interpretable triage.
3. **Applied Economics, Social Sciences & Complex Surveys (`RESEARCH`):** socioeconomic studies, demography, public policy, and survey analysis with expansion weights (Kish / Heeringa).
4. **Marketing & Market Research (`RESEARCH`):** customer segmentation, purchase propensity, churn and retention modeling, and response profiling.
5. **Biology, Agronomy, Ecology & Industrial Quality Engineering (`RESEARCH`):** multiclass biological and taxonomic classification, experimental analysis, fault diagnostics, and statistical process control.
6. **Academia & Statistical Education (`RESEARCH`):** teaching classical decision-tree methodology (Kass, Breiman et al., Loh & Shih) with transparent, hand-verifiable formulas.

---

## Design Principles

1. **Explicit white-box statistical mathematics & documented numerical stability:** Every number originates from peer-reviewed formulas written in plain, auditable Python: centered variance estimation (Chan, Golub & LeVeque 1983), numerically stable Citardauq quadratic roots for QUEST discriminant splits (Press et al. 2007), scale-invariant reliability-weighted variance (Kish 1965), overflow-free log-space Bonferroni adjustment, exact Hamilton-Hare stratified partitioning ($Q_j = N_j \cdot p_{\text{train}}$), and tie-preserving, row-order-invariant out-of-sample Hosmer-Lemeshow goodness-of-fit testing ($\text{df} = G_{\text{eff}}$, numerical floor $\varepsilon = 10^{-6}$). An interpreter-level safeguard blocks `12` third-party black-box machine learning libraries from being imported anywhere in TreeGov, guaranteeing mathematical transparency by construction.
2. **Native MRM governance & anti-leakage discipline:** Model specifications are sealed into an immutable configuration and cryptographically fingerprinted with SHA-256 across hyperparameters, population filters, governance mode, and manual interventions. Missing-value imputation is fitted strictly on training folds (mean or median for continuous variables; deterministic training-set mode for ordinal and nominal predictors, rejecting non-finite values immediately). TreeGov enforces its explicit bimodal contract (`BANKING` vs. `RESEARCH`) across every calculation and export, displays mandatory non-dismissible MRM warnings for unpartitioned exploratory runs (100% training), and records every manual branch override in an immutable audit trail with ISO-8601 UTC timestamps, mandatory regulatory justification in `BANKING`, and reversible undo/redo snapshots.
3. **Clean separation between mathematical engine and visual interface:** TreeGov maintains a strict separation between mathematical calculation (`treegov.core`) and visual presentation (`treegov.gui`), with zero statistical logic inside the interface and zero visual coupling inside the engine. Every statistic, split threshold, calibration metric, and rule export is numerically identical whether executed interactively in the Desktop Workbench, programmatically in Python, or through the optional local MCP interface.

---

## Analytical Capabilities

| Capability | Academic reference | Regulatory anchor | Key analytical characteristics |
|---|---|---|---|
| **CHAID (Classic & Exhaustive)** | Kass (1980 §3.4); Biggs, de Ville & Suen (1991); Cochran (1954); Agresti (2013); Chan, Golub & LeVeque (1983) | — | Pearson $\chi^2$ and Likelihood Ratio $G^2$ tests, iterative category merging with optional compound-group re-splitting, configurable overflow-free log-space Bonferroni adjustment (with MRM warning when disabled), Exhaustive binary merging with Cochran-eligible selection, minimum parent and child node size controls, multiclass support ($K \ge 2$), 10-quantile continuous binning $(a, b]$, and custom intervals (`2`–`100` bins / up to `99` cuts) |
| **C&RT** | Breiman et al. (1984 §4.3.2–§4.3.3, §4.4, §5.3); Chan, Golub & LeVeque (1983) | — | Numerically stable **Gini**, **Twoing**, and **Ordered Twoing** (honoring natural ascending class order) criteria, generalized Gini and prior-weighted growth, persistent surrogate splits with scale-invariant **weighted surrogate agreement $\lambda_w$**, minimum parent and child size controls, and multiclass support ($K \ge 2$) |
| **QUEST** | Loh & Shih (1997); Breiman et al. (1984 §4.4); Kish (1965); Press et al. (2007) | — | Unbiased Stage-1 predictor selection (ANOVA $F$, Brown-Forsythe, Levene, Pearson $\chi^2$), Kish scale-invariant reliability-weighted variance, Citardauq stable quadratic roots with cost- and prior-sensitive QDA log-odds shift ($K = 2$), and hybrid prior/cost-aware Gini sweep for multiclass targets ($K > 2$) |
| **Active Costs, Class Priors & Altered Priors** | Breiman et al. (1984 §4.4) | SR 11-7 | Active $K \times K$ misclassification cost matrix, class priors (training empirical, equal, or user-defined vector), and altered priors governing tree growth, pruning, and Bayes minimum-expected-cost terminal assignment while **strictly preserving calibrated leaf PD estimates** and the Basel PD floor; sealed into the SHA-256 fingerprint |
| **Multiclass & Arbitrary Binary Support ($K \ge 2$)** | Hand & Till (2001) | — | End-to-end $K \ge 2$ classification including arbitrary non-null 2-class binary targets (e.g., `'Yes'`/`'No'`, `'no'`/`'yes'`, `1`/`2`) and text or non-integer multiclass labels, canonically ordered gains table, multiclass Gini and pairwise KS statistics, and dynamic $K \times K$ classification matrices |
| **Sample Weighting & Weighted Stratification** | Heeringa et al. (2010); Graham (1969) | SR 11-7 | Observation weighting across split criteria, tree induction, **scale-invariant weighted surrogate agreement $\lambda_w$**, optional **weight-stratified Holdout and $K$-Fold partitioning** (LPT balancing with weight-drift diagnostics), OOS/OOT metrics, weighted binary gains, and stability monitoring |
| **Population Filters** | — | SR 11-7 | Optional exclusion of indeterminate, insufficient-history, or no-performance observations prior to training, cryptographically recorded in the model fingerprint |
| **Jeffreys Estimator & Prudential PD Floor** | Jeffreys (1946) | BCBS CRE 32.4 | Zero-event mitigation for low-default portfolios under TreeGov's two explicit governance modes: **`BANKING`** (Jeffreys Bayesian smoothing and BCBS CRE 32.4 non-sovereign PD floor $\ge 0.05\%$) and **`RESEARCH`** (raw empirical frequencies $k/n$ with domain-neutral statistical terminology), cryptographically sealed into the SHA-256 fingerprint |
| **Stratified Partitioning, $K$-Fold CV & Exploratory Mode** | Kohavi (1995); Graham (1969) | SR 11-7 | Exact count-stratified Holdout via Hamilton-Hare quotas ($Q_j = N_j \cdot p_{\text{train}}$) or weight-stratified LPT partitioning (rejecting missing targets immediately), stratified $K$-Fold cross-validation, and exploratory unpartitioned mode (100% training, blocking out-of-sample evaluation while allowing external out-of-time validation, with permanent non-dismissible MRM warnings) |
| **Anti-Leakage Imputation & Large-Portfolio Consistency** | — | SR 11-7 / OCC 2011-12 | Statistics fitted strictly on training folds (mean or median for continuous variables; deterministic training-set mode for ordinal and nominal predictors, rejecting $\pm\infty$ values immediately), deterministic full-scan type loading and consistent categorical normalization for large `> 100 MB` datasets, propagated automatically as SQL `COALESCE` defaults to rule exporters and saved `.tgproj` projects |
| **Interactive Tree Construction, Node Editing & 1-SE Pruning** | Breiman et al. (1984 §3.4.3, §11.5) | SR 11-7 / EBA | Step-by-step interactive tree construction from the root node, growing one level or a single branch, pruning branches or levels, selecting alternative predictors or surrogates, manually defining continuous, ordinal, or nominal split rules, and reordering child nodes — with reversible undo/redo snapshots, strict protection of Testing/OOT holdout samples, and an immutable manual-override audit trail. Complemented by **automated Breiman 1-SE ($m$-SE) cost-complexity pruning** (blocked in unpartitioned exploratory mode) and reversible unpruning |
| **OOS / OOT Validation** | Hanley & McNeil (1982); Hosmer & Lemeshow (1980); Hosmer, Lemeshow & Sturdivant (2013); Brier (1950); Massey (1951); Davis & Goadrich (2006) | Basel; SR 11-7 | Discrimination and calibration diagnostics: $\text{Gini} = 2 \cdot \text{AUC} - 1$, $\text{KS} = \max \lvert \text{TPR} - \text{FPR} \rvert$, tie-preserving row-order-invariant Hosmer-Lemeshow goodness-of-fit ($\text{df} = G_{\text{eff}}$, $\varepsilon = 10^{-6}$), Brier score, ROC/AUC, PR-AUC, weighted binary accuracy, configurable unseen-category handling (`exclude`, `majority`, `error`) across Holdout OOS, $K$-Fold CV, and OOT validation, and cross-validation-compatible out-of-time evaluation |
| **Stability Monitoring (PSI / CSI / Gini Drop)** | Siddiqi (2006) | Basel / EBA | Leaf-level `PSI` and predictor-level `CSI` with validated smoothing guard, half-open intervals $(a, b]$, explicit missing-value category, constant-variable drift detection, and an undetermined Gini-drop guard whenever training Gini is non-positive |
| **UCI Benchmark Validation** | UCI ML Repository | SR 11-7 | Reproducible benchmark suite anchored to `6` public UCI datasets (`German Credit`, `Car Evaluation`, `Balance Scale`, `Breast Cancer WDBC`, `Iris`, `Blood Transfusion`) and hand-verified statistical oracles |
| **Massive Univariate Screening Studio** | — | SR 11-7 | Standalone screening studio scalable to **1,000+ candidate predictors**, supporting leak-free per-fold imputed $K$-Fold CV, Holdout, or warned exploratory mode, binary and multiclass MRM guards, one-click promotion of any variable tree to the main workbench with full univariate provenance, and training-fitted logistic-regression feature exports (prefixes `pd`, `node`, `bin`, and $\text{logit}(p)$ with prefix `logit_pd` — e.g., `pd_age`, `logit_pd_age` — zero `WOE`/`IV`) to formula-safe CSV, Parquet, consolidated bin tables, bulk rules, and unified ANSI SQL |
| **Governed Production Exports** | — | SR 11-7 / EBA | **6 rule formats** (`SQL CASE WHEN`, `SQL Selecting Cases`, `SQL Assigning Values`, `Python`, `Decision IF...THEN`, `Markdown`) with optional persistent surrogate cascades, human-readable category labels, training-set `COALESCE` defaults, explicit unseen-category policies (`exclude`, `majority`, `error`), verified numerical parity across SQL (SQLite), Python, and internal scoring, structured JSON and XML model exports with full governance metadata, and script-free HTML5 audit reports |
| **Visual Desktop Workbench** | — | SR 11-7 | Reproducible **`.tgproj` project files** (reopen saved projects and continue interactive editing without retraining), guided 5-step modeling wizard, interactive top-down or horizontal tree canvas with per-node Testing/OOT breakdowns and predicted-class highlighting, **5 executive MRM diagnostic charts** (Cumulative Gains, KS Curve, ROC/AUC & Gini, Response Rate, and Lift, with PNG export and Gains ↔ TreeMap synchronization), searchable Academic & Regulatory References, Light/Dark themes, and full bilingual EN/ES interface |
| **Batch Scoring, Champion-Challenger & Reference ECL** | — | SR 11-7; IFRS 9 §5.5 | Chunked atomic batch scoring to CSV or Parquet (with overwrite and in-place protection); isolated Champion-Challenger comparison over common routed populations (flagging mixed-governance comparisons); and a strictly `BANKING`-only single-period reference ECL calculator ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$, deterministic Staging 1/2/3, non-negative EIR discounting $\frac{1}{1 + \text{EIR}}$, mandatory Stage 3 $\text{PD} = 1.0$, and combined staged provision) |

### Node Header Color Semantics

In the interactive tree canvas, node header coloring reflects the active governance mode:

- **`BANKING` mode:** Node headers encode relative risk against the root portfolio event rate $r_0$:
  - **Blue:** Root node (portfolio baseline reference $r_0$).
  - **Green:** Low relative risk ($r < 0.7 \cdot r_0$).
  - **Amber:** Moderate / baseline risk band ($0.7 \cdot r_0 \le r \le 1.3 \cdot r_0$).
  - **Red:** Elevated relative risk ($r > 1.3 \cdot r_0$).
- **`RESEARCH` mode:** All nodes (root and descendants) use a uniform neutral header without credit-risk traffic-light coloring.

### Large-Scale Empirical Validation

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

1. **Generic Segment-Level PD vs. Institutional TTC/PIT Models & Single-Period ECL Scope:** In `BANKING` mode, TreeGov produces a **generic, segment-level statistical PD** (empirical segment default rate with Jeffreys Bayesian smoothing and the **BCBS CRE 32.4** floor of $\ge 0.05\%$ for non-sovereign exposures) for IRB rank-ordering and risk segmentation; it does **not** replace an institution's own calibrated internal Through-the-Cycle (TTC) or unfloored Point-in-Time (PIT) accounting PD models required under **IFRS 9 §5.5 / Appendix A**. Likewise, TreeGov's single-period, single-scenario ECL calculator ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$, deterministic Staging 1/2/3, optional $\frac{1}{1 + \text{EIR}}$ discounting) is strictly an **analytical reference and sensitivity estimator** to evaluate the economic impact of a segmentation scheme: regulated institutions rely on their own governed corporate Expected Credit Loss engines (multi-period lifetime PD curves, macroeconomic scenario weighting, and internal LGD/CCF/EAD models), which TreeGov is designed to **complement or feed** through auditable rules — **never to replace** ([docs/7.0_design_ifrs9.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/7.0_design_ifrs9.md) §5–§6; [docs/design_decisions.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/design_decisions.md) §29).
2. **Continuous Regression Targets:** While the underlying CHAID (ANOVA $F$) and C&RT (centered variance) mathematical kernels support continuous response variables, the end-to-end modeling session, Desktop Workbench, and MRM validation workflow are currently scoped to classification targets (binary and multiclass categorical outcomes, $K \ge 2$).
3. **Direct Weight-Mass Scaling (No Complex-Survey Rao-Scott / DEFF Corrections):** Sample weights apply direct weight-mass moments without complex-survey design-effect (Rao-Scott / DEFF) adjustments (Heeringa et al. 2010 §5.3). Consequently, weighted Pearson $\chi^2$, Likelihood Ratio $G^2$, and weighted Hosmer-Lemeshow $\chi^2_{\text{HL}}$ scale linearly with mean weight $\bar{w}$: when raw monetary weights with large mean ($\bar{w} \gg 1$, e.g., EAD) are supplied, analysts should interpret $p_{\text{HL}}$ accordingly or supply unit-mean normalized weights ($\sum w_i = n$) when case-weight calibration inference is desired ([docs/methodology.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/methodology.md) §1.9bis, §8.9bis).
4. **Deliberate Exclusion of `WOE` / `IV`:** TreeGov intentionally omits Weight of Evidence (`WOE`) and Information Value (`IV`) in favor of calibrated segment probabilities (prefix `pd`) and boundary-safe log-odds discretization (prefix `logit_pd`, e.g., `pd_age` and `logit_pd_age`). Because $\text{logit}(p) = \ln\left(\frac{p}{1 - p}\right)$ satisfies the exact identity $\text{WOE}_i = \text{logit}(p_i) - \text{logit}(p_0)$ (where $p_0$ is the portfolio baseline default rate), calibrated logit-PD discretization retains full mathematical equivalence with `WOE` up to an intercept shift while preventing target-rate leakage and preserving strict probability calibration ([docs/design_decisions.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/design_decisions.md) §39).

---

## Optional Automation: Python & Local MCP (45 Tools)

Every analytical capability available in the Desktop Workbench — data loading, stratified partitioning, training across all four white-box engines, interactive node editing, Breiman 1-SE pruning, OOS/OOT validation, PSI/CSI stability monitoring, Massive Univariate Screening, governed rule and JSON/XML exports, batch scoring, Champion-Challenger comparison, and reference IFRS 9 ECL — is equally callable programmatically from Python (`from treegov import Session`) or through an optional local Model Context Protocol server (`treegov-mcp`, `45` synchronized tools) compatible with Claude Desktop, Claude Code, Antigravity, OpenCode, and other local MCP clients. Both interfaces execute the exact same underlying analytical engine with workspace confinement (`TREEGOV_MCP_ROOT`) and anti-overwrite protection; as noted in the institutional notice above, enabling AI assistants in regulated environments is governed strictly by each institution's Information Security policy (see [User Manual §13](https://github.com/Marco-Rengel/treegov/blob/main/docs/user_manual.md#13-local-mcp-server-treegov-mcp-45-tools--institutional-ai-governance) and [docs/api.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/api.md)).

### Technology Stack

| Layer | Dependencies | Purpose |
|---|---|---|
| **Runtime** | Python `>= 3.11` (verified on 3.11 / 3.12) | Core language runtime |
| **Analytical core** | `numpy >= 1.24`, `pandas >= 2.0`, `scipy >= 1.10` (`scipy.stats`) | Explicit white-box numerical and statistical computation |
| **Data ingestion & export** | `pyarrow >= 12.0`, `openpyxl >= 3.1` | 7 input formats (`.csv`, `.csv.gz`, `.tsv`, `.txt`, `.xlsx`, `.parquet`, `.feather`) and atomic `.csv` / `.parquet` outputs |
| **Desktop workbench** | `PySide6 >= 6.5` | Cross-platform visual workbench (`treegov/gui/`) |
| **Optional integrations** | `mcp >= 1.0.0, < 2.0.0`, `pytest >= 7.0` | Optional local MCP server (`treegov/mcp/`) and verification runner |

**Blocked black-box ML libraries (`12` roots enforced at interpreter import time by `treegov/core/import_guard.py`):**
`sklearn`, `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`, `tensorflow`, `keras`.

### Repository Structure

```text
TreeGov/
├── treegov/                     # Canonical Python package (import treegov)
│   ├── __init__.py              # Public analytical API (Session, FlowState, PredictorType, TargetType) & import_guard
│   ├── cli.py                   # Command-line demonstration entry point (treegov / python -m treegov)
│   ├── core/                    # Pure white-box statistical engine (zero GUI coupling, zero black-box ML)
│   │   ├── chaid_engine.py      # Classic CHAID (Pearson chi-square, G², Bonferroni) & Exhaustive CHAID
│   │   ├── crt_engine.py        # C&RT (Gini, Twoing, Ordered Twoing, costs/priors, weighted surrogates)
│   │   ├── quest_engine.py      # QUEST (unbiased Stage-1 tests, Citardauq QDA, multiclass Gini sweep)
│   │   ├── statistics.py        # Explicit peer-reviewed statistical tests & numerical routines
│   │   ├── splitting.py         # Stratified Holdout (Hamilton-Hare / LPT weight) & K-Fold CV
│   │   ├── imputation.py        # Leakage-free training-only imputation & categorical normalization
│   │   ├── validation.py        # OOS/OOT metrics (Gini, KS, tie-preserving Hosmer-Lemeshow, Brier, ROC/PR)
│   │   ├── pruning.py           # Cost-complexity pruning & automated Breiman 1-SE selection
│   │   ├── stability.py         # PSI, CSI, and Gini-drop drift monitoring
│   │   ├── exporters.py         # 6 governed rule formats (SQL, Python, IF...THEN, Markdown) & JSON/XML exports
│   │   ├── scoring.py           # Chunked atomic batch scoring & Champion-Challenger comparison
│   │   ├── ecl.py               # Reference single-period IFRS 9 ECL calculator (BANKING only)
│   │   ├── project_io.py        # Reproducible .tgproj project persistence
│   │   ├── session_state.py     # Unified analytical session shared by Desktop Workbench, Python, and MCP
│   │   └── import_guard.py      # Interpreter-level blocker for 12 black-box ML libraries
│   ├── gui/                     # Cross-platform PySide6 Desktop Workbench (zero analytical math logic)
│   │   ├── app.py               # Desktop Workbench entry point (treegov-gui)
│   │   └── resources/           # Interface icons, Light/Dark brand assets & embedded bilingual manual (58 figures)
│   └── mcp/                     # Optional local MCP adapter (45 analytical tools, zero GUI coupling)
│       └── entrypoint.py        # MCP server entry point (treegov-mcp)
├── docs/                        # User Manual (EN/ES), methodology, API reference, governance decisions & security audit
├── tests/                       # 56 verification suites (1,073/1,073 passing, hand-verified oracles, 1M benchmark)
├── scripts/                     # Public UCI dataset download & reproducible validation utilities
├── CHANGELOG.md                 # Full chronological release and phase history
├── pyproject.toml               # Package metadata, console scripts & optional [mcp]/[dev] dependencies (v1.0.0rc15)
├── LICENSE                      # Apache License 2.0
└── NOTICE.md                    # Legal notice and attribution
```

---

## Quick Start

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

### 3. Command-Line Demo

```bash
treegov
```

### 4. Programmatic Python API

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

### 5. Local MCP Server (45 Tools)

```bash
# Linux / macOS:
export TREEGOV_MCP_ROOT="/path/to/workspace"
treegov-mcp
```

```powershell
# Windows PowerShell:
$env:TREEGOV_MCP_ROOT = "C:\path\to\workspace"
treegov-mcp
```

### 6. Large-Scale Performance Benchmark (`N = 1,000,000`)

```bash
python tests/benchmark_1m.py --n 1000000 --seed 42
```

### 7. Verification Suite

```bash
python -m pytest tests -q
# Expected: 1073 passed, 0 failed
```

---

## Project Status

TreeGov is currently at **`v1.0.0rc15`** (release candidate), with all core statistical, validation, governance, and interactive modeling capabilities complete and verified across both `BANKING` and `RESEARCH` modes:

- **Verification coverage:** **`1,073/1,073` automated tests passing** across **`56` suites**, anchored to hand-verified mathematical oracles and strict numerical parity across visual, Python, SQL (SQLite), and MCP execution.
- **Empirical benchmarks:** Validated on **`6` public UCI datasets** and **`4` large-scale public credit, marketing, and insurance portfolios** spanning `30,000` to `595,212` observations (`119.6 MB`).
- **Complete analytical suite:** Four classical white-box engines (**CHAID**, **Exhaustive CHAID**, **C&RT**, **QUEST**), active costs and class priors, automated Breiman 1-SE pruning, step-by-step interactive node editing with `.tgproj` persistence, Massive Univariate Screening (`1,000+` predictors), `6` governed rule export formats, batch scoring, Champion-Challenger comparison, and `45` synchronized MCP tools.
- **Bilingual documentation:** Embedded **15-section bilingual User Manual** (English and Spanish, **`EN=1,668 == ES=1,668`** i18n parity) illustrated with **`58` figures** (`29` EN + `29` ES) and `26` academic + `4` regulatory references.

For the full chronological history by phase and release, see [CHANGELOG.md](https://github.com/Marco-Rengel/treegov/blob/main/CHANGELOG.md). For active roadmap items and post-`v1.0` plans, see [docs/roadmap.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/roadmap.md).

---

## Academic References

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

## Regulatory References

- **SR 11-7 / OCC 2011-12:** Supervisory Guidance on Model Risk Management (conceptual soundness, outcomes analysis, ongoing monitoring, and immutable governance documentation).
- **Basel (BCBS CRE 32.4):** Prudential IRB PD floors ($\ge 0.05\%$ / 5 bps for corporate, bank, and retail exposures; sovereign exceptions such as $0.03\%$ must be configured explicitly outside the default non-sovereign `BANKING` floor).
- **EBA/GL/2017/16:** Guidelines on the specification, estimation, and validation of PD/LGD parameters and treatment of defaulted exposures under the IRB approach.
- **IFRS 9 §5.5 / Appendix A:** TreeGov provides a `BANKING`-only single-period reference ECL calculator ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$, deterministic Staging 1/2/3, optional $\frac{1}{1 + \text{EIR}}$ discounting, and mandatory Stage 3 $\text{PD} = 1.0$) for economic sensitivity analysis ([docs/7.0_design_ifrs9.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/7.0_design_ifrs9.md) §5–§6). See [Known Methodological Boundaries (#1)](#known-methodological-boundaries) for the full scope distinction between segment-level prudential PD and institutional TTC/PIT/ECL engines.

---

## Documentation Map

| Document | Description |
|---|---|
| [docs/user_manual.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/user_manual.md) · [Español](https://github.com/Marco-Rengel/treegov/blob/main/docs/user_manual.es.md) | Complete 15-section bilingual User Manual: installation, supported data formats, Desktop Workbench tour, node color semantics, statistical algorithm rationale, 5-step modeling wizard, multiclass ($K \ge 3$), `RESEARCH` walkthrough, interactive editing, MRM diagnostic charts & thresholds, univariate screening studio, validation & FAQ, menu/shortcut reference, local MCP setup, and full `26 + 4` bibliography (`58` figures: 29 EN + 29 ES) |
| [CHANGELOG.md](https://github.com/Marco-Rengel/treegov/blob/main/CHANGELOG.md) | Full chronological release and phase history (`v1.0.0rc15`) |
| [docs/philosophy.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.md) · [Español](https://github.com/Marco-Rengel/treegov/blob/main/docs/philosophy.es.md) | Governance-first principles, multidisciplinary scope, bimodal design, data privacy regimes, and MRM discipline |
| [docs/methodology.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/methodology.md) | Explicit white-box statistical formulas and full academic/regulatory bibliography (`26` + `4`) |
| [docs/api.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/api.md) | Stable 1.x Python API, unified session interface, `.tgproj` project persistence, and local MCP (`45` tools) |
| [docs/design_decisions.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/design_decisions.md) | Complete methodological and numerical decision log |
| [docs/roadmap.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/roadmap.md) | Active roadmap (`v1.0.0` Stable & PyPI) and post-`v1.0` plans |
| [docs/security_audit.md](https://github.com/Marco-Rengel/treegov/blob/main/docs/security_audit.md) | Threat model, sensitive-data handling policy, and MCP/export security controls |

---

## License & Contact

Licensed under the **Apache License 2.0** — see [LICENSE](https://github.com/Marco-Rengel/treegov/blob/main/LICENSE) and [NOTICE.md](https://github.com/Marco-Rengel/treegov/blob/main/NOTICE.md).

**Author:** Marco Rengel — marcrengel@gmail.com — [github.com/Marco-Rengel](https://github.com/Marco-Rengel)
