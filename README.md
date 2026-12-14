<p align="center"><img src="docs/assets/treegov_logo.png" alt="TreeGov — Risk Segmentation Workbench" width="460"></p>

<p align="center">
  <strong>v1.0.0rc9</strong> ·
  <a href="LICENSE">Apache 2.0</a> ·
  <strong>778/778 tests passing</strong> ·
  <strong>36 MCP tools</strong> ·
  Python 3.11+ · PySide6<br/>
  <strong>English</strong> · <a href="README.es.md">Español</a>
</p>

> **Regulatory & Methodological Notice.** TreeGov is under technical Model Risk Management (MRM) validation. **Restricted use: technical MRM validation only — not certified for regulated banking production without independent institutional validation and regulatory approval.**
>
> - **100% Local Privacy:** All datasets, modeling runs, and exports remain strictly on the analyst's machine with zero telemetry or remote calls. Treat `DEBUG` logs, HTML/Summary reports, and scored CSVs produced from real portfolios as confidential material.
> - **Prudential PD vs. IFRS 9 PIT Boundary:** In `BANKING` mode, TreeGov applies Jeffreys smoothing and the **BCBS CRE 32.4** prudential PD floor ($\ge 0.05\%$ non-sovereign) for IRB rank-ordering and segmentation. This prudential PD is **explicitly distinct from unfloored Point-in-Time (PIT) accounting PD** required under **IFRS 9 §5.5 / Appendix A**. TreeGov's IFRS 9 ECL calculator (`PD × LGD × EAD`) is a simplified, single-period, single-scenario engine and does not certify full accounting compliance.

---

## Why TreeGov?

> *"Python gives you the engine. TreeGov gives you the engine, the brakes, the dashboard, the seatbelt, and the maintenance log. Which would you choose for a model that will be audited by the regulator?"*

TreeGov is an open-source, **Clean-Room** decision-tree workbench designed for regulated risk modeling (SR 11-7 / OCC 2011-12, BCBS CRE 32.4, EBA/GL/2017/16, IFRS 9) and transparent statistical research. Every statistical formula is written explicitly in auditable Python and traced to its original academic publication (24 academic references + 4 regulatory frameworks).

---

## Key Capabilities

- **4 White-Box Tree Engines with Interpreter-Level Guardrails:** Implements classic **CHAID** (with automatic quantile binning and custom intervals), **Exhaustive CHAID** (Cochran-eligible selection), **C&RT** (with persistent surrogate splits), and **QUEST** (unbiased selection, Kish reliability-weighted variance, Citardauq stable QDA roots). `backend_v3/import_guard.py` blocks `12` black-box ML libraries (`sklearn`, `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`, `tensorflow`, `keras`) at interpreter import time across all entry points.
- **Native Bimodal Governance & Radical Auditability:** Explicit tri-state governance (`BANKING`, `RESEARCH`, `CUSTOM`) derived from `classify_governance_mode`, leakage-free `TrainOnlyImputer`, immutable `SplitConfig`, deterministic SHA-256 `params_fingerprint`, sample weighting, population filters (`Indet`/`No Perf`), multiclass ($K \ge 2$) support, and an immutable **Manual Override Audit Trail** (`-iN` fingerprint progression, ISO-8601 UTC timestamps).
- **Interactive Desktop Workbench (PySide6):** Multi-tree `.tgproj` projects, a modular 5-step Model Wizard, interactive `TD`/`LR`/`RL` tree canvas with collapsible audit-sheet nodes (`both`/`table`/`chart`) and relative-to-root risk coloring, clean `TreeMap`, virtualized `Data Viewer`, `Summary` dossier, `Gains & Risks` panel (9 executive columns, Training-locked OOS/OOT sort order, synchronized interactive Cumulative Gains / Response Rate / Lift charts), cost-complexity pruning (`QUndoStack`), and **6 governed rule export formats** (`SQL CASE WHEN`, `SQL Selecting Cases`, `SQL Assigning Values`, `Python`, `Decision IF...THEN`, `Markdown`) with optional surrogate cascades and `COALESCE` imputation.
- **Massive Univariate Screening Studio (Credit Scoring & Logistic Regression):** Standalone non-modal Master-Detail window (`Tree > Univariate Screening Study...`) scalable to **1,000+ candidate predictors** directly from a loaded dataset (`Holdout`, leak-free `K-Fold CV`, or warned `In-Sample`). Supports explicit target/event selection with majority/modal MRM guards, non-blocking background execution with live progress and cancellation, monotonicity flags, one-click promotion of shortlisted trees into full Workbench tabs, and leakage-free Training-fitted feature export (`pd_<var>`, `node_<var>`, `bin_<var>`, safe `logit_pd_<var>` — zero `WOE`/`IV`) to formula-safe CSV, Parquet, Consolidated Bins CSV, Bulk Rules, and unified ANSI SQL.
- **Banking Validation & Local MCP Adapter:** Full Holdout (Hamilton-Hare), Stratified K-Fold CV, exploratory `scheme="none"` (with mandatory `UNVALIDATED — 100% Training` warnings and active external OOT path), OOS/OOT discrimination (`Gini`, `KS`, tie-preserving `Hosmer-Lemeshow`, `Brier`, `ROC/AUC`, `PR-AUC`), stability monitoring (`PSI`/`CSI`/`Gini Drop`), Champion-Challenger, chunked atomic Batch Scoring, simplified IFRS 9 ECL, and a headless local **`mcp_v3` `stdio` server exposing `36` synchronized tools** strictly confined inside `TREEGOV_MCP_ROOT`.

---

## Clean-Room Architecture

TreeGov enforces strict bidirectional separation verified by automated AST guardrails:

```text
TreeGov/
├── backend_v3/   # Pure white-box analytical layer (0 Qt imports, 0 black-box ML libraries)
├── frontend_v3/  # PySide6 desktop GUI across Layers L0–L4 (0 numpy/pandas/scipy; 45 live modules)
│   └── resources/
│       ├── icons/  # 47 tokenized duotone semantic SVGs
│       └── brand/  # Official TreeGov vector mark & horizontal logo
├── mcp_v3/       # Headless local stdio MCP adapter (36 tools, allow_nan=False, RLock)
├── docs/         # Methodology, API, design decisions, roadmap, security audit & brand assets
├── tests/        # 45 test suites (778/778 passing, hand-verified mathematical oracles)
├── treegov.py    # Headless CLI entry point
├── treegov_gui.py# Desktop WorkbenchShell entry point
└── treegov_mcp.py# Local MCP stdio server entry point (console script: treegov-mcp)
```

---

## Quick Start

### 1. Installation

```bash
pip install -r requirements.txt
# Optional MCP adapter for local LLM clients:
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
print(s.get_rules(format="sql", unseen_policy="majority"))
```

### 4. Local MCP Server (`stdio`, 36 Tools)

```bash
export TREEGOV_MCP_ROOT="/path/to/workspace"   # Windows: $env:TREEGOV_MCP_ROOT = "..."
treegov-mcp
```

### 5. Run the Verification Suite

```bash
python -m pytest tests -q
# Expected: 778 passed, 0 failed
```

---

## Documentation Map

| Document | Description |
|---|---|
| [CHANGELOG.md](CHANGELOG.md) | Full chronological release and phase history (Phases 0 through 9.2) |
| [docs/philosophy.md](docs/philosophy.md) · [Español](docs/philosophy.es.md) | Governance-first principles, data privacy regimes, and MRM development discipline |
| [docs/methodology.md](docs/methodology.md) | Explicit white-box formulas and full academic/regulatory bibliography |
| [docs/api.md](docs/api.md) | Stable 1.x Python API, `Session` Facade, `mcp_v3` (36 tools), and `frontend_v3` layers |
| [docs/design_decisions.md](docs/design_decisions.md) | Architectural and numerical decision log (§0–§39, `DEC-01..65`) |
| [docs/roadmap.md](docs/roadmap.md) | Phase status, Phase 9.3–9.4 plan, deferred debt, and post-v1.0 backlog |
| [docs/security_audit.md](docs/security_audit.md) | Threat model, sensitive-data policy, and MCP/export security controls |
| [docs/estado_proyecto.md](docs/estado_proyecto.md) | Executive project dossier and audited test inventory (Spanish) |

---

## License & Contact

Licensed under the **Apache License 2.0** — see [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md).  
**Author:** Marco Rengel — marcrengel@gmail.com — [github.com/Marco-Rengel](https://github.com/Marco-Rengel)
