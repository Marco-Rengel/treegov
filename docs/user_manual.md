<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../treegov/gui/resources/brand/treegov_logo_dark.png">
    <source media="(prefers-color-scheme: light)" srcset="../treegov/gui/resources/brand/treegov_logo.png">
    <img src="../treegov/gui/resources/brand/treegov_logo.png" alt="TreeGov — Risk Segmentation Workbench" width="280">
  </picture>
</p>

# TreeGov User Manual (`v1.0.0rc15`)

<p align="center">
  <strong>English</strong> | <a href="user_manual.es.md">Español</a><br/>
  <a href="#1-installation-supported-formats--launch">1. Installation</a> ·
  <a href="#2-desktop-workbench-tour-light-dark--research-modes">2. Workbench Tour</a> ·
  <a href="#3-node-header-color-semantics-banking-vs-research">3. Color Semantics</a> ·
  <a href="#4-algorithms-statistical-mechanics--design-decisions">4. Algorithms &amp; Math</a> ·
  <a href="#5-guided-5-step-modeling-workflow--advanced-options">5. 5-Step Wizard</a> ·
  <a href="#6-multiclass-target-modeling-k--3">6. Multiclass</a> ·
  <a href="#7-end-to-end-research-mode-walkthrough-non-banking-demonstration">7. RESEARCH Walkthrough</a><br/>
  <a href="#8-interactive-node-level-editing-pruning--tgproj-projects">8. Interactive Editing</a> ·
  <a href="#9-analytical-sub-views-mrm-stability-thresholds--production-exports">9. Sub-Views &amp; MRM</a> ·
  <a href="#10-massive-univariate-screening-studio--feature-export">10. Univariate Studio</a> ·
  <a href="#11-validation--mrm-tools--operational-faq">11. Validation &amp; FAQ</a> ·
  <a href="#12-complete-menu--keyboard-shortcuts-reference">12. Menus &amp; Shortcuts</a> ·
  <a href="#13-local-mcp-server-treegov-mcp-45-tools--institutional-ai-governance">13. Local MCP (45 Tools)</a> ·
  <a href="#14-glossary-of-acronyms">14. Glossary</a> ·
  <a href="#15-academic-bibliography--regulatory-framework-26--4">15. Bibliography (26+4)</a>
</p>

Welcome to the official **TreeGov — Risk Segmentation Workbench** User Manual. TreeGov is an open-source, white-box decision-tree workbench engineered for **credit-risk analysts, econometricians, actuaries, applied data scientists, and Model Risk Management (MRM) validators** who require transparent statistical inference and interactive visual modeling.

Its native governance workflows are **designed to support model development, validation, and documentation workflows under SR 11-7 / OCC 2011-12, BCBS CRE 32.4, EBA/GL/2017/16, and IFRS 9** *(regulatory compliance and formal model approval remain the responsibility of the user institution)*.

> **Institutional MRM Governance, Local Privacy & Scope Notice.**
>
> - **Generic Segment-Level Estimated PD & Prudential Floor:** In `BANKING` mode (default), TreeGov estimates a **generic, segment-level statistical probability of default (PD)** — each terminal segment's empirical default rate adjusted with Jeffreys Bayesian regularization / smoothing ($\alpha = 0.5$, *Jeffreys, 1946*) and the **BCBS CRE 32.4** prudential floor of $\ge 0.05\%$ (5 bps) for non-sovereign exposures. Neither Bayesian smoothing nor a prudential floor constitutes external predictive calibration by itself; this segment-level estimated PD is designed for IRB rank-ordering and risk segmentation and is **not** a substitute for an institution's calibrated internal Through-the-Cycle (TTC) or Point-in-Time (PIT) PD models.
> - **Institutional ECL Non-Replacement:** TreeGov's simplified single-period IFRS 9 Expected Credit Loss calculator ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$) serves strictly as an **analytical reference and sensitivity estimator** designed to complement or feed — never replace — an institution's governed corporate Expected Credit Loss engine.
> - **100% Offline Desktop/Python vs. Institution-Governed MCP AI Boundary:** Both the Desktop Workbench (`treegov-gui`) and the Python API execute **100% locally and offline** with zero telemetry and zero outbound network traffic. The optional local MCP server (`treegov-mcp`) runs strictly locally over `stdio` confined to `TREEGOV_MCP_ROOT`, while any JSON response returned to an MCP client enters the context window of the configured AI model; in regulated banking, AI-agent usage is governed strictly by each institution's **Technology and Information Security policies**.

**Document Control**

| Field | Specification |
|---|---|
| **Manual Version** | `v1.0.0rc15` |
| **Compatible TreeGov Version** | `v1.0.0rc15` |
| **Release Status** | Release Candidate — `v1.0.0rc15` |
| **Repository** | [https://github.com/Marco-Rengel/treegov](https://github.com/Marco-Rengel/treegov) |
| **License** | Apache-2.0 |
| **Scope** | Complete operational, methodological, and MRM reference aligned with the codebase |

---

## 1. Installation, Supported Formats & Launch

TreeGov requires **Python 3.11 or newer** (verified on Python 3.11 and 3.12) across Windows, macOS, and Linux, using only transparent open-source scientific libraries (`numpy`, `pandas`, `scipy`, `pyarrow`, `openpyxl`, and `PySide6`). An interpreter-level safeguard (`treegov/core/import_guard.py`) actively prevents 12 black-box machine learning libraries from being imported anywhere in the analytical stack, ensuring every number comes from explicit, peer-reviewed Python code.

### Installing from PyPI

Install the standard release-candidate package (includes the white-box analytical core, headless CLI, and PySide6 Desktop Workbench):

```bash
pip install --pre treegov
```

To also include the optional headless local **Model Context Protocol (MCP)** server (`treegov-mcp`) for AI-agent clients:

```bash
pip install --pre "treegov[mcp]"
```

If you are working from a local repository checkout for development, verification, or contributing:

```bash
pip install -e ".[mcp,dev]"
```

### Console Entry Points

Installing `treegov` registers three console commands in your Python environment:

| Command | Interface | Typical Analytical Use Case |
|---|---|---|
| `treegov-gui` | **PySide6 Desktop Workbench** | Interactive visual tree construction, node-level editing, MRM charts, univariate screening, offline manual viewer, and `.tgproj` projects |
| `treegov-mcp` | **Local MCP Server (`stdio`, 45 tools)** | Headless automation driven by local or corporately authorized AI clients |
| `treegov` | **Headless CLI Demo** | Quick command-line verification of the white-box analytical engine |

### Supported Group 1 Input & Output Tabular Formats

TreeGov uses a unified analytical ingestion engine supporting **strictly the 7 Group 1 tabular input formats** across the Desktop Workbench, Python `Session` API, Out-of-Time (OOT) loader, Batch Scoring, Champion-Challenger, IFRS 9 ECL, and local MCP tools:

| Category | Extension | Delimiter & Encoding Behavior | Operational Notes |
|---|---|---|---|
| **Delimited text** | `.csv` | Automatic delimiter sniffing (comma `,`, semicolon `;`, tab `\t`, or vertical bar `\|`) with `UTF-8` (including BOM) and automatic `Latin-1` fallback | Full-scan typing (`low_memory=False`) prevents mixed-type corruption on large `> 100 MB` portfolios |
| **Compressed delimited text** | `.csv.gz` | Same automatic delimiter sniffing and `UTF-8` / `Latin-1` fallback over gzip-compressed streams | Supports chunked streaming in Batch Scoring without decompressing to disk |
| **Tab-separated text** | `.tsv` | Fixed tab (`\t`) delimiter with `UTF-8` / `Latin-1` fallback | Preserves NaN-safe string normalization on categorical columns |
| **Delimited plain text** | `.txt` | Automatic delimiter sniffing (comma, semicolon, tab, or vertical bar) with `UTF-8` / `Latin-1` fallback | Suitable for bank mainframe or data-warehouse flat exports |
| **Excel workbook (OOXML)** | `.xlsx` | Reads first worksheet via `openpyxl` | Modern OOXML Excel format only |
| **Apache Parquet** | `.parquet` | Native columnar ingestion via `pyarrow` | Streams batch-by-batch in Batch Scoring with minimal memory footprint |
| **Apache Arrow Feather** | `.feather` | Native columnar ingestion via `pyarrow` | High-speed local columnar interchange format |

> **Warning — Honest Format Scope:** Legacy or proprietary binary formats — specifically **`.xls`**, **`.sav`**, **`.dta`**, and **`.sas7bdat`** — are **not supported** and are explicitly rejected with a clear error message. Convert those files to `.csv`, `.xlsx`, or `.parquet` before loading. For **output** datasets, both **Batch Scoring** and **Univariate Feature Export** write atomically to **`.csv`** (with spreadsheet formula-injection neutralization) or **`.parquet`** (embedding governance metadata).

### End-to-End Python `Session` API Quick Start

Every operation exposed in the Desktop Workbench runs over the exact same `Session` facade in `treegov`. Numerical equivalence across interfaces and production exports is verified through automated regression and parity tests:

```python
from treegov import Session

s = Session()
s.load_dataset("tests/fixtures/uci/german_credit/german_credit.csv")

s.fix_spec(
    target="target",
    target_class=1,
    class_labels={1: "Default", 0: "Non-Default"},
)

s.partition(train_frac=0.70, seed=42, scheme="holdout")

s.train(
    "CRT",
    max_depth=3,
    min_parent_size=100,
    min_child_size=45,
    pd_floor=0.0005,
    apply_jeffreys=True,
    engine_params={"criterion": "gini", "max_surrogates": 2},
)

# Out-of-Sample (OOS) validation
s.evaluate_oos(unseen_policy="exclude")

# External Out-of-Time (OOT) cohort validation & stability monitoring
s.load_oot("data/german_credit_oot.parquet")
s.evaluate_oot(unseen_policy="exclude")

# Governed production SQL export & chunked batch scoring
print("SHA-256 Fingerprint:", s.active_tree.params_fingerprint)
print(s.get_rules(format="sql", unseen_policy="exclude", table_name="credit_portfolio"))
s.score_batch(
    "data/new_applications.parquet",
    "exports/new_applications_scored.parquet",
    unseen_policy="exclude",
    include_rules=True,
)
```

---

## 2. Desktop Workbench Tour: Light, Dark & `RESEARCH` Modes

Launch the desktop application by running `treegov-gui`. The workbench is organized into **four synchronized regions** plus a **five-slot status bar**, engineered to remain clean, balanced, and unclipped from standard laptop resolutions (`1024×640`) up to `4K` monitors.

![TreeGov Desktop Workbench in Light Theme (BANKING Mode)](../treegov/gui/resources/manual/en/01_workbench_light_banking.png)

### The Four Synchronized Workspace Regions

1. **Top Menu Bar & Global Project Toolbar:**
   - **Seven top-level menus** (**File**, **Edit**, **View**, **Tree**, **Validation & MRM**, **Window**, **Help**) with complete keyboard accessibility (`Shift+F1` opens this offline User Manual; `F1` opens the Keyboard Shortcuts Reference). In `RESEARCH` mode, **Validation & MRM** automatically adapts its label to **Analysis**.
   - **Compact Global Project Toolbar:** Single-row icon bar providing instant access to project creation/opening/saving, undo/redo (`Ctrl+Z` / `Ctrl+Y`), table copy, HTML5 tree export, New Tree, Train, Prune Tree, Define Variable, Advanced Options, the **Global Sample Switcher** (`Training`, `Testing (OOS)`, `Out-of-Time (OOT)`), OOS/OOT evaluation, IFRS 9 ECL (`BANKING` only), Univariate Screening Studio, Audit Trail, left/right dock visibility toggles (`F7` / `F8`), a contextual **Read-only** chip when inspecting holdout/OOT cohorts, and the active **Governance Mode Pill** (`BANKING`, `RESEARCH`, or automatic non-regulatory `CUSTOM` when custom API parameters are loaded).
2. **Left Dock — Project Explorer & Tree Map (`F7`):**
   - **Project Explorer:** Manages multiple models side by side inside a single `.tgproj` project. Right-click the project root to **Rename Project** or **Save Project As**; right-click any tree entry to **Rename** (`F2`), **Duplicate**, **Delete**, or create a **New Tree**.
   - **Tree Map:** Renders a live bird's-eye structural overview of the active tree synchronized bidirectionally with the canvas. Clicking any node in the Tree Map selects and centers it in the canvas, updates the Inspector HUD, and highlights the corresponding row and point in the Gains table and diagnostic charts.
3. **Central Workspace — Multi-Tree Tabs, Contextual Canvas Toolbar & 5 Analytical Sub-Views:**
   - **North Multi-Tree Tabs:** Display every multivariate model and promoted univariate tree in the project, tagged with its governance badge (`[B]` for `BANKING`, `[R]` for `RESEARCH`) and an unsaved-changes marker (`*`). Right-clicking the tab strip opens tab-management actions (*Close This Tab*, *Close All Except This*, *Close Only Univariate Trees [U]*, *Close All Project Trees*).
   - **South Analytical Sub-Views (`Alt+1` through `Alt+5`):**
     1. **Tree (`Alt+1`):** Interactive vector canvas hosted beneath its own contextual **Tree Canvas Toolbar** (node display mode, layout orientation, terminal selection, node search, zoom controls).
     2. **Summary (`Alt+2`):** Structured four-section MRM model record with Markdown/TSV copy.
     3. **Gains & Risks (`Alt+3`):** Four sub-views — *Gains*, *Charts (Lift · KS · ROC)*, *Risks*, and *Validation & Stability*.
     4. **Rules (`Alt+4`):** Syntax-highlighted production code generator across 6 governed formats.
     5. **Data Viewer (`Alt+5`):** Virtualized, paginated case inspector automatically filtered to the active sample and selected node(s).
4. **Right Dock — Inspector & Governance HUD (`F8`):**
   - Summarizes the active **Governance** regime (mode pill, algorithm and splitting criterion, truncated SHA-256 `params_fingerprint` with one-click copy, Jeffreys/PD-floor status, manual override counter, and direct **View Audit Trail** button), **Dataset** metadata (file name, active sample row count, column count, sample name), **Selected Node** statistics (population count and share, event count, Bad rate / Event rate, Gini impurity $I_G$ with proportional bar), and **Partition Rule** (splitting variable, incoming branch condition, split statistic, and $p$-value).

### Visual Toolbar & Semantic Icon Legend

TreeGov uses a curated inventory of theme-aware vector icons that recolor dynamically across Light and Dark themes so analysts recognize modeling actions, variable measurement levels, algorithms, and governance regimes instantaneously:

| Icon | Element | Semantic Role & Action |
|---|---|---|
| <img class="tg-icon" src="../treegov/gui/resources/icons/new-project.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/open-project.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/save-project.svg" width="16" height="16" alt=""/> | **Project Lifecycle** | New Project (`Ctrl+Shift+N`), Open `.tgproj` (`Ctrl+Shift+O`), Save Project (`Ctrl+S`) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/open-dataset.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/new-model.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/train.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/prune.svg" width="16" height="16" alt=""/> | **Data & Model Growth** | Open Dataset (`Ctrl+O`), New Tree (`Ctrl+N`), Train (`F5`), Prune Tree (`Ctrl+Shift+P`) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/define-variable.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/define-split.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/undo.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/redo.svg" width="16" height="16" alt=""/> | **Configuration & History** | Define Variable (`Ctrl+Shift+V`), Advanced Options (`Ctrl+Shift+A`), Undo (`Ctrl+Z`), Redo (`Ctrl+Y`) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/evaluate-oos.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/load-oot.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/audit-shield.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **MRM & Export** | Evaluate OOS (`Ctrl+Shift+E`), Load OOT Cohort, View Audit Trail (`Ctrl+Shift+M`), Export HTML5 / Artifacts |
| <img class="tg-icon" src="../treegov/gui/resources/icons/gov-banking.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/gov-research.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/sample-lock.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/warning-amber.svg" width="16" height="16" alt=""/> | **Governance & Locks** | `BANKING` Regulatory Mode, `RESEARCH` Exploratory Mode, Read-Only Sample Lock, MRM Advisory |
| <img class="tg-icon" src="../treegov/gui/resources/icons/engine-chaid.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/engine-chaid-exhaustive.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/engine-crt.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/engine-quest.svg" width="16" height="16" alt=""/> | **White-Box Engines** | CHAID, Exhaustive CHAID, C&RT, QUEST |
| <img class="tg-icon" src="../treegov/gui/resources/icons/type-continuous.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/type-ordinal.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/type-nominal.svg" width="16" height="16" alt=""/> | **Variable Types** | Continuous (numeric interval), Ordinal (ordered categories), Nominal (unordered categories) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/node-table.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/node-chart.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/node-both.svg" width="16" height="16" alt=""/> | **Node Card Display** | Table Only, Bar Chart Only, Table & Bar Chart Combined |
| <img class="tg-icon" src="../treegov/gui/resources/icons/orient-td.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/orient-lr.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/orient-rl.svg" width="16" height="16" alt=""/> | **Tree Orientation** | Top-Down (TD), Left-to-Right (LR), Right-to-Left (RL) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/select-terminals.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/find-node.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/zoom-out.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/zoom-in.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/zoom-fit.svg" width="16" height="16" alt=""/> | **Canvas Navigation** | Select Terminal Leaves (`Ctrl+Shift+T`), Find Node (`Ctrl+F`), Zoom Out (`Ctrl+-`), Zoom In (`Ctrl++`), Zoom Fit (`Ctrl+0`) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/dock-left.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/dock-right.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/copy-tsv.svg" width="16" height="16" alt=""/> | **Workspace Chrome** | Toggle Project & Map Dock (`F7`), Toggle Inspector HUD (`F8`), Copy Table as TSV (`Ctrl+C`) |

### The Five-Slot Status Bar

Along the bottom edge of the main window, TreeGov maintains five dedicated status indicators:
1. **Session & Status Messages (left stretch):** Live action confirmations, zoom feedback, and export notifications.
2. **Active Sample Indicator:** Displays `Training`, `Testing (OOS) — Read-only`, or `Out-of-Time (OOT) — Read-only`.
3. **Background Task Progress & Cancel:** Displays `Ready` when idle, or an inline progress bar with a cancel (`×`) button during long operations.
4. **Governance Mode Pill:** Compact `BANKING` or `RESEARCH` badge synchronized with the active tree.
5. **Project Summary Slot:** Displays total open tree count, active language (`EN` / `ES`), and active visual theme (`Light` / `Dark`).

### Sample Switcher, Read-Only Protection, Themes & Bilingual Switching

- **Sample Switcher (`View > Sample` or Toolbar Dropdown):** Switch seamlessly between **Training**, **Testing (OOS)**, and **Out-of-Time (OOT)** once evaluated. Every node card, tooltip, Inspector HUD, Gains table, chart, and Data Viewer refreshes to show exact metrics on that cohort.
  - Whenever **Testing (OOS)** or **Out-of-Time (OOT)** is active, TreeGov displays a prominent purple **Read-only** lock banner across the top of the workspace and disables all structural tree modifications to prevent holdout or OOT data leakage.
- **Light & Dark Themes (`View > Theme`):** Both themes comply with WCAG 2.1 AA contrast standards across the tree canvas, 5 diagnostic charts, tables, syntax-highlighted rules, offline User Manual viewer, and auxiliary dialogs.

![TreeGov Desktop Workbench in Dark Theme](../treegov/gui/resources/manual/en/02_workbench_dark_mode.png)

- **Instant Bilingual EN / ES Interface (`View > Language`):** Switches every menu, dialog, chart, stability metric, tooltip, and generic default tree name (`Tree 1` ↔ `Árbol 1`) immediately in place while leaving analyst-customized tree names intact.
- **`RESEARCH` Mode Visual & Vocabulary Adaptation (and `CUSTOM` Audit Label):** When working in `RESEARCH` mode (for biostatistics, healthcare, marketing, or social sciences), the top pill switches to `RESEARCH`, node cards adopt uniform neutral headers, and prudential credit vocabulary automatically adapts to neutral statistical terminology (`Event rate`, `Events`, `Validation & MRM` -> `Analysis`, `Load Out-of-Time Cohort (OOT)` -> `Out-of-Time Evaluation`, `Batch Scoring` -> `Batch Prediction`, `Champion-Challenger Comparison` -> `Model Comparison`, and `View Audit Trail` -> `Edit History (Manual Edits)`). In addition, whenever custom governance parameters outside the canonical `BANKING` or `RESEARCH` presets are supplied via the Python API or loaded from external artifacts, TreeGov automatically emits the non-regulatory **`CUSTOM`** audit label on the governance pill, model stamp, and exports.

![TreeGov Desktop Workbench in RESEARCH Mode](../treegov/gui/resources/manual/en/03_workbench_research_mode.png)

---

## 3. Node Header Color Semantics (`BANKING` vs. `RESEARCH`)

TreeGov encodes governance intent directly into node card headers so credit-risk analysts and MRM validators can visually audit risk separation at a glance while keeping scientific exploratory work completely free of credit-risk color framing.

### `BANKING` Mode — Relative-to-Root Risk Bands

In `BANKING` mode, every node header is color-coded relative to the portfolio baseline event rate at the root node, $r_0$:

| Header Color | Node Scope & Mathematical Condition | Prudential Risk Interpretation |
|---|---|---|
| **Blue** | Root node ($r_0$) | Portfolio baseline reference event rate |
| **Green** | Descendant node with $r < 0.7 \cdot r_0$ | Low relative risk segment (at least 30% below portfolio average) |
| **Amber** | Descendant node with $0.7 \cdot r_0 \le r \le 1.3 \cdot r_0$ | Moderate / baseline-aligned risk band |
| **Red** | Descendant node with $r > 1.3 \cdot r_0$ | Elevated relative risk segment (more than 30% above portfolio average) |

Because thresholds scale proportionally to $r_0$, the palette remains equally informative across low-default corporate portfolios and higher-default retail portfolios:
- **Corporate low-default example ($r_0 = 1.5\%$):** Green covers segments with $r < 1.05\%$, Amber covers $1.05\% \le r \le 1.95\%$, and Red highlights segments with $r > 1.95\%$.
- **Retail consumer example (German Credit in Figure 1, $r_0 = 30.0\%$):** Green Nodes 2 and 4 sit below $21.0\%$, Amber Node 5 sits at $25.0\%$, and Red Nodes 1, 3, and 6 exceed $39.0\%$.

### `RESEARCH` Mode — Uniform Neutral Scientific Headers

In `RESEARCH` mode (illustrated in Figure 3 and Figure 27), **all nodes — root and descendants alike — render with a uniform neutral scientific teal header**, without credit-risk traffic-light semantics. Across the Inspector HUD, Gains table, Summary, and menus, credit-specific terminology (`PD`, `Bad rate`, `Validation & MRM`) transitions automatically to domain-neutral statistical terms (`Event rate`, `Events`, `Analysis`).

Analysts and validators can open this visual color legend at any time from **`Help > Node Colors Guide`**.

![Node Colors Guide — BANKING relative risk bands and RESEARCH neutral header](../treegov/gui/resources/manual/en/29_node_colors_guide.png)

---

## 4. Algorithms, Statistical Mechanics & Design Decisions

Under **SR 11-7 / OCC 2011-12** (*Conceptual Soundness*), an institution must be able to explain not only *which* algorithm was trained, but *why* every split test, multiplicity correction, missing-value rule, and probability regularization transform behaves the way it does.

TreeGov implements four complementary white-box decision-tree engines over a declarative engine registry, writing every statistical formula explicitly in auditable Python.

### 4.1 <img class="tg-icon" src="../treegov/gui/resources/icons/engine-chaid.svg" width="16" height="16" alt=""/> CHAID *(Kass, 1980; Cochran, 1954; Agresti, 2013)*

**Chi-square Automatic Interaction Detection (CHAID)** induces **multiway** trees ($\ge 2$ branches per node) by testing statistical independence between each predictor's categories and the target variable. Unlike binary engines, CHAID merges statistically indistinguishable predictor categories into compact, interpretable risk tiers — making it a classic benchmark for retail underwriting grids and univariate credit-scoring binning.

- **Split Statistics — Pearson $\chi^2$ vs. Likelihood Ratio $G^2$:** For an $I \times K$ contingency table with observed cell counts $O_{ij}$ and expected independence counts $E_{ij} = \frac{R_i \cdot C_j}{N}$ (degrees of freedom $\text{df} = (I - 1)(K - 1)$), TreeGov supports both Pearson's chi-square *(Pearson, 1900)* and the Likelihood Ratio statistic *(Agresti, 2013 §3.2.1)*:

$$\chi^2 = \sum_{i=1}^{I}\sum_{j=1}^{K} \frac{(O_{ij} - E_{ij})^2}{E_{ij}}, \qquad G^2 = 2 \sum_{O_{ij} > 0} O_{ij} \ln\left(\frac{O_{ij}}{E_{ij}}\right)$$

  No Yates continuity correction is applied (original Kass convention). Pairwise merges evaluate the exact $2 \times K$ sub-table of the two candidate categories so unrelated categories do not distort the local similarity test.
- **Why TreeGov Enforces Cochran's Eligibility Rule *(Cochran, 1954)*?** The asymptotic $\chi^2$ distribution loses validity when cells are sparse — specifically when **any expected cell count satisfies $E_{ij} < 1$** or **more than $20\%$ of cells satisfy $E_{ij} < 5$**. Without a guard, sparse categories produce severely inflated false-positive split significance.
  - TreeGov executes preventive, governed forced merges of the smallest-total eligible category until Cochran's criterion holds; if a $2 \times K$ table remains irreducibly sparse, it sets `cochran_ok = False` and emits a formal MRM warning.
  - Critically, forced merges **count toward the final $c \to r$ reduction** in the Bonferroni multiplier so family-wise error control is never under-corrected.
- **Step 3 of Kass — Compound-Group Re-Splitting (`allow_split_merged`):** Following *Kass (1980 §3.4)*, once merging stabilizes, any compound category $G$ containing $\lvert G \rvert \ge 3$ original categories may be tested for an internal binary re-split $(G_1, G_2)$ whenever $p(G_1, G_2) \le \alpha_{\text{merge}}$ (guarded against cycles). This recovers valid subgroups that greedy pairwise merging might have temporarily absorbed.
- **Overflow-Free Log-Space Bonferroni Multiplicity Adjustment:** When $c$ original categories are merged into $r$ final groups, there are many candidate partitions to test, which inflates Type I error unless corrected by Kass's exact Bonferroni multiplier $M(c, r)$:
  - **Ordinal / binned continuous predictors** (adjacent merges only): $M(c, r) = \binom{c - 1}{r - 1}$.
  - **Nominal predictors** (arbitrary subsets): $M(c, r) = S(c, r)$, the Stirling number of the second kind.
  - Because $S(c, r)$ grows combinatorially and overflows IEEE-754 doubles for large $c$, TreeGov computes $\ln p_{\text{adj}} = \min\bigl(0, \ln p_{\text{raw}} + \ln M(c, r)\bigr)$ in **log-space**, preventing silent numerical overflow or underflow. Disabling Bonferroni (`bonferroni_adjust=False`) is permitted only explicitly and appends a mandatory MRM Type I error inflation warning to the model record.
- **Continuous Predictors & Half-Open Intervals $(a, b]$:** Continuous variables are discretized into `2` to `100` ordered half-open intervals/bins (up to `99` internal cuts, default `10` quantile bins, or user-defined cutpoints in `IntervalsDialog`), treated as ordinal categories during Kass merging. Missing values are handled deterministically without leakage via training-fitted imputation or floating-category treatment in exploratory workflows.

### 4.2 <img class="tg-icon" src="../treegov/gui/resources/icons/engine-chaid-exhaustive.svg" width="16" height="16" alt=""/> Exhaustive CHAID *(Biggs, de Ville & Suen, 1991)*

Classical CHAID stops merging as soon as every remaining pair of categories is statistically distinct at $\alpha_{\text{merge}}$. That greedy stopping rule can trap the search in a local optimum — especially on **U-shaped or non-monotonic risk profiles** (for instance, very young and very old borrowers both exhibiting elevated delinquency relative to middle-aged borrowers) or high-cardinality nominal variables (such as occupation codes or geographic regions).

- **Full Merge Trajectory Down to $r = 2$:** Exhaustive CHAID continues merging the most similar pair unconditionally all the way down to two super-categories ($r = 2$), recording the complete sequence of intermediate partitions — **including step 0** ($r = c$, unmerged, $M = 1$).
- **Cochran-Eligible Optimal Partition Selection:** Across the entire merge trajectory, TreeGov selects the partition step $t^*$ that minimizes the Bonferroni-adjusted $p$-value using the Biggs–de Ville–Suen multiplicity factor **strictly among Cochran-eligible steps** whenever at least one Cochran-valid partition exists.
- **Practical Trade-Off:** Exhaustive CHAID explores a broader search space and reduces sensitivity to category ordering, at a modest runtime cost (e.g., `2.8 s` on the `30,000 × 25` Taiwan Credit portfolio). Because it already evaluates the full trajectory to $r = 2$, compound re-splitting (`allow_split_merged`) is intentionally disallowed on Exhaustive CHAID.

### 4.3 <img class="tg-icon" src="../treegov/gui/resources/icons/engine-crt.svg" width="16" height="16" alt=""/> C&RT *(Breiman, Friedman, Olshen & Stone, 1984)*

**Classification and Regression Trees (C&RT)** induces **strictly binary** trees ($2$ children per split) by maximizing weighted impurity reduction $\Delta I(s, t) = I(t) - P_L I(t_L) - P_R I(t_R)$ across all candidate thresholds (midpoints between distinct sorted values for continuous predictors; exhaustive $2^{c-1} - 1$ bipartitions for nominal predictors with $c \le 10$, or supervised rate-ordered sweeps for $c > 10$).

- **Three Classification Splitting Criteria:**
  1. **Gini Impurity (`gini`):** $I_G(t) = 1 - \sum_{k=1}^{K} p_k^2$, implemented using the cancellation-free identity $I_G = q(2 - q) - \sum_{k \ne m} p_k^2$ (where $m = \arg\max_k p_k$, $q = \sum_{k \ne m} p_k$) to prevent floating-point cancellation under extreme sample weights. Ideal for binary credit risk and isolating pure high-risk pockets quickly.
  2. **Twoing (`twoing`, *Breiman et al., 1984 §4.3.2*):** $\Phi(s, t) = \frac{P_L P_R}{4} \bigl(\sum_{j=1}^{K} \lvert p(j \mid t_L) - p(j \mid t_R) \rvert \bigr)^2$. For $K = 2$, Twoing is mathematically proportional to Gini ($\Phi = \frac{1}{2}\Delta I_G$) and produces the identical split; for **multiclass targets ($K \ge 3$)**, Twoing groups similar classes into two balanced super-classes near the top of the tree before refining individual classes lower down, often yielding more balanced multiclass hierarchies than Gini.
  3. **Ordered Twoing (`ordered_twoing`, *Breiman et al., 1984 §4.3.3*):** Restricts super-class bipartitions to the $K - 1$ contiguous cumulative cuts $\{c_1, \dots, c_m\}$ vs. $\{c_{m+1}, \dots, c_K\}$ along the natural ascending class order — ideal for ordinal delinquency buckets (e.g., *Current < 30 DPD < 60 DPD < Default*).
- **Persistent Weighted Surrogate Splits ($\lambda_w > 0$, *Breiman et al., 1984 §5.3*):** For each C&RT internal node, TreeGov computes secondary splits that best mimic the primary split's left/right routing over jointly non-null observations. Using explicit quadrant mass identities ($W_{LL} + W_{LR} + W_{RL} + W_{RR} = W_U$), a surrogate is retained **if and only if** its weighted agreement strictly beats the trivial majority-branch baseline ($p_{\text{agree}} > \max(p_L, p_R)$), quantified by scale-invariant predictive association:

$$\lambda_w = \frac{p_{\text{agree}} - \max(p_L, p_R)}{1 - \max(p_L, p_R)} > 0$$

  Surrogates are persisted on every node, can be promoted interactively via **Select Surrogate**, and can be emitted directly into production ANSI SQL and Python scoring cascades for zero-leakage missing-value resilience.
- **Active $K \times K$ Misclassification Costs, Class Priors & Breiman Altered Priors *(Breiman et al., 1984 §4.4)*:** Credit portfolios are heavily imbalanced (missing a default is far costlier than reviewing a good applicant). TreeGov supports active $K \times K$ misclassification cost matrices $C(j, i)$, base class priors $\pi$ (`training`, `equal`, or custom), Generalized Gini Impurity $I_{G,C}(t)$, and Breiman's altered priors $\pi'(j) \propto C(j) \cdot \pi(j)$ where $C(j) = \sum_i C(j, i)$.
  - **Crucial MRM Invariant:** Non-uniform costs and priors govern tree growth, pruning risk, and Bayes minimum-expected-cost terminal class assignment ($\hat{y}(t) = \arg\min_i \sum_j C(j, i) p(j \mid t)$), but **never distort smoothed and floored terminal PD estimates or the BCBS CRE 32.4 floor**. Every active cost and prior setting is recorded deterministically in the SHA-256 `params_fingerprint`.
  - **Worked Example ($K \times K$ Asymmetric Costs):** Consider a leaf with $\text{PD} = 18\%$ (classified as *Good* under uniform costs since $18\% < 50\%$). Under a $10:1$ missed-default cost ($C(\text{Bad}, \text{Good}) = 10$, $C(\text{Good}, \text{Bad}) = 1$), predicting *Good* incurs expected cost $10 \times 0.18 = 1.80$ whereas predicting *Bad* incurs $1 \times 0.82 = 0.82$. TreeGov therefore assigns class *Bad* **while leaving the calibrated leaf $\text{PD} = 18\%$ untouched**.
- **Cost-Complexity Pruning & Breiman's $m$-SE Rule *(Breiman et al., 1984 §3.4.3, §11.5)*:** Rather than relying solely on greedy pre-pruning, C&RT supports growing a rich base tree $T_0$ and computing the nested sequence of weakest-link subtrees minimizing penalized risk:

$$R_\alpha(T) = R(T) + \alpha \lvert \tilde{T} \rvert$$

  where $\lvert \tilde{T} \rvert$ is the number of terminal leaves and $\alpha \ge 0$ is the complexity penalty. Under **Breiman's $m$-SE rule** (default $1$-SE), TreeGov evaluates every subtree on Holdout OOS or leak-free $K$-Fold CV, finds the minimum validation risk $R_{\min}$ with standard error $\text{SE}(R_{\min})$, and selects the **smallest subtree** satisfying $R(T) \le R_{\min} + m \cdot \text{SE}(R_{\min})$ — delivering maximal parsimony without sacrificing predictive power.
  - **Worked Example (Breiman 1-SE Pruning):** Suppose a 12-leaf subtree achieves $R_{\min} = 0.210$ with $\text{SE} = 0.015$, setting the 1-SE threshold at $0.210 + 0.015 = 0.225$. If a simpler 6-leaf subtree achieves $R = 0.221 \le 0.225$, TreeGov selects the 6-leaf subtree — half the complexity with statistically equivalent validation risk.
  - **Evaluation Basis Note (`holdout` vs. `cv_kfold`):** TreeGov implements two distinct validation bases for 1-SE pruning: `holdout` computes an observation-level binomial/cost standard error on the held-out test set, whereas `cv_kfold` computes an out-of-fold standard error across the $K$ validation folds. Because those two standard errors measure different sources of sampling variability, they are **not interchangeable** when comparing pruning thresholds across validation schemes.

### 4.4 <img class="tg-icon" src="../treegov/gui/resources/icons/engine-quest.svg" width="16" height="16" alt=""/> QUEST *(Loh & Shih, 1997; Levene, 1960; Brown & Forsythe, 1974)*

**Quick, Unbiased, Efficient Statistical Tree (QUEST)** solves a well-known statistical bias shared by greedy exhaustive-search engines (including C&RT): when candidate predictors have unequal numbers of cutpoints, exhaustive search systematically favors continuous predictors and high-cardinality nominal variables even when all predictors are pure noise. QUEST eliminates this bias by decoupling **variable selection** from **split-point estimation**:

- **Stage 1 — Unbiased Predictor Selection:**
  - Continuous and ordinal predictors are tested with **one-way ANOVA $F$** *(Fisher, 1925)*; nominal predictors are tested with **Pearson's $\chi^2$** *(Pearson, 1900)*.
  - Each predictor's $p$-value is evaluated against a conservative two-family Bonferroni threshold $\alpha / (2J)$ across all $J$ declared predictors (`bonferroni_family=2` default, preventing false discoveries across the mean and variance test families).
  - If no predictor passes the primary mean/association threshold, Stage 1 runs the robust **Brown-Forsythe test** (Levene test centered on class medians, *Levene, 1960; Brown & Forsythe, 1974*) across continuous/ordinal variables to detect pure variance-heterogeneity splits.
- **Stage 2 — Numerically Stable Citardauq QDA ($K = 2$) & Hybrid Gini Sweep ($K > 2$):**
  - For binary targets ($K = 2$), QUEST computes the univariate **Quadratic Discriminant Analysis (QDA)** decision boundary $\ell_1(x) - \ell_0(x) = 0$ using scale-invariant **Kish reliability-weighted class variances** *(Kish, 1965; Heeringa, West & Berglund, 2010)* evaluated with shifted numerically stable variance accumulation *(Chan, Golub & LeVeque, 1983)* and cost/prior-adjusted log-odds $\ln\bigl(\frac{C(1,0)\pi_1}{C(0,1)\pi_0}\bigr)$.
  - To prevent catastrophic floating-point cancellation when $s_0^2 \approx s_1^2$ (making the leading quadratic coefficient $A = 1/s_0^2 - 1/s_1^2 \approx 0$), TreeGov solves $A x^2 + B x + C = 0$ using **Citardauq's numerically stable quadratic formula** *(Press et al., 2007 §5.6)*: $q = -\frac{1}{2}(B + \operatorname{sign}(B)\sqrt{B^2 - 4AC})$, $r_1 = q/A$, $r_2 = C/q$, accepting the root inside the inter-means interval $[\min(m_0, m_1), \max(m_0, m_1)]$ (falling back cleanly to the weighted midpoint if needed).
  - For multiclass targets ($K > 2$), Stage 1 naturally generalizes to $K$-group ANOVA $F$ / Brown-Forsythe / $c \times K$ $\chi^2$, while Stage 2 executes a cost- and prior-aware binary Gini reduction sweep over the unbiased winning predictor. Nominal predictors with $c > 10$ categories use supervised rate-ordering consistent with C&RT.

### 4.5 Cross-Cutting Governance, Probability Regularization & Feature-Engineering Decisions

1. **Jeffreys Bayesian Regularization / Smoothing & BCBS CRE 32.4 Floor *(Jeffreys, 1946; BCBS CRE 32.4)*:** In low-default portfolios, an empirical leaf with $0$ defaults out of $n$ observations would naively estimate $\text{PD} = 0\%$, causing infinite log-odds and violating IRB prudence.
   - In `BANKING` mode, TreeGov applies the invariant Jeffreys Beta$(\frac{1}{2}, \frac{1}{2})$ posterior mean $\hat{p} = \frac{k + 0.5}{n + 1.0}$ (generalized symmetrically to $\frac{k_c + 0.5}{n + 0.5 K}$ for $K$ classes) and enforces the **BCBS CRE 32.4** non-sovereign PD floor ($\ge 0.05\%$, configurable in $[0.05\%, 20\%]$).
   - Together these produce a **generic, smoothed and floored segment-level estimated PD** (empirical calibration is evaluated separately via Hosmer-Lemeshow and Brier Score). In `RESEARCH` mode, both transforms are disabled so raw empirical frequencies $k/n$ are reported.
2. **Exact Stratified Partitioning — Hamilton–Hare Quotas & LPT Weight Balancing *(Graham, 1969; Kohavi, 1995)*:** Standard random train/test splits can distort rare-event rates across partitions. TreeGov computes exact per-class integer counts via **Hamilton–Hare largest-remainder apportionment** (the classical integer-rounding method attributed to Alexander Hamilton, 1792, and Thomas Hare, 1859), allocating floor quotas $\lfloor Q_j \rfloor$ where $Q_j = N_j \cdot p_{\text{train}}$ and distributing remaining units strictly in descending order of fractional remainders so class counts sum exactly to $N_{\text{train}}$. When a sample-weight column is active, analysts can enable **weight-stratified balancing (`stratify_by="weight"`)**, which uses deterministic Longest-Processing-Time (LPT) scheduling *(Graham, 1969)* to balance cumulative exposure mass across splits and folds with explicit drift diagnostics.
3. **Anti-Leakage Imputation & Strict `min_child_size` Floors:** Missing-value statistics (mean or median for continuous variables; deterministic training-set mode for ordinal and nominal predictors) are fitted **strictly on training rows** and frozen into `.tgproj` archives and SQL `COALESCE` exports. Similarly, `min_child_size` (and `min_child_weight`) acts as an **absolute rejection floor per branch** — TreeGov never silently merges an undersized branch into a sibling, ensuring complete alignment between the split reported and the split executed.
4. **Deliberate Exclusion of `WOE` / `IV` in Favor of Segment-Estimated `pd` and `logit_pd` Features:** Weight of Evidence (`WOE`) and Information Value (`IV`) depend on the sample baseline event rate $p_0$, break whenever a bin has $0$ events or $0$ non-events, and encourage univariate feature selection without probability-scale discipline. TreeGov deliberately excludes `WOE`/`IV` and exports training-fitted segment-level estimated probabilities (prefix `pd`) and boundary-safe log-odds (prefix `logit_pd`, equal to $\ln\bigl(\frac{p}{1 - p}\bigr)$) instead — for example, for predictor `age`, TreeGov generates `pd_age` and `logit_pd_age`.
   - **Algebraic Equivalence & Optimism Control:** The algebraic identity $\text{WOE}_i = \text{logit}(p_i) - \text{logit}(p_0)$ holds up to a constant intercept shift under consistent binning, smoothing, and floor conventions. Because the exported `pd` and `logit_pd` columns are supervised transformations fitted on Training, downstream models built on them must still be evaluated on independent OOS/OOT (or out-of-fold) data to control optimism.

### 4.6 Decision Matrix — "Which Algorithm Should I Choose?"

| Dimension | <img class="tg-icon" src="../treegov/gui/resources/icons/engine-chaid.svg" width="16" height="16" alt=""/> **CHAID** | <img class="tg-icon" src="../treegov/gui/resources/icons/engine-chaid-exhaustive.svg" width="16" height="16" alt=""/> **Exhaustive CHAID** | <img class="tg-icon" src="../treegov/gui/resources/icons/engine-crt.svg" width="16" height="16" alt=""/> **C&RT** | <img class="tg-icon" src="../treegov/gui/resources/icons/engine-quest.svg" width="16" height="16" alt=""/> **QUEST** |
|---|---|---|---|---|
| **Primary Citation** | Kass (1980) | Biggs, de Ville & Suen (1991) | Breiman et al. (1984) | Loh & Shih (1997) |
| **Split Arity** | Multiway ($\ge 2$) | Multiway ($\ge 2$) | Strictly binary ($2$) | Strictly binary ($2$) |
| **Selection Bias** | Bonferroni-corrected | Bonferroni-corrected | Greedy (favors high cardinality) | **Unbiased** (two-stage inference) |
| **Missing Values** | Training imputation / bin | Training imputation / bin | Training imputation + **weighted surrogates ($\lambda_w$)** | Training imputation |
| **CCP & 1-SE Pruning** | Pre-pruning ($\alpha_{\text{split}}$) | Pre-pruning ($\alpha_{\text{split}}$) | **Full CCP + Breiman $m$-SE** | **Full CCP + Breiman $m$-SE** |
| **Active Costs / Priors** | Terminal assignment | Terminal assignment | **Growth, pruning & terminal** | **Stage-2 growth, pruning & terminal** |
| **Multiclass ($K \ge 3$)** | Native $I \times K$ $\chi^2$ / $G^2$ | Native $I \times K$ $\chi^2$ / $G^2$ | Gini, **Twoing**, **Ordered Twoing** | $K$-group ANOVA/$\chi^2$ + Gini sweep |
| **Custom Continuous Cuts** | **Yes** (`IntervalsDialog`, `2`–`100` bins / up to `99` cuts) | **Yes** (`IntervalsDialog`, `2`–`100` bins / up to `99` cuts) | Optimal exact midpoints | Citardauq QDA / exact sweep |
| **Empirical Benchmark Runtime** | `0.8 s` (`45k × 17` Bank Marketing, `AUC 0.801`) | `2.8 s` (`30k × 25` Taiwan Credit, `AUC 0.767`) | `14.4 s` (`595k × 58` Porto Seguro `119.6 MB`, 10:1 costs + 2 surrogates) | `0.4 s` (`150k × 11` Give Me Some Credit, `AUC 0.805`) |
| **Ideal Use Cases** | Compact multi-tier risk grids, univariate binning, committee clarity | Non-monotonic / U-shaped risk curves, complex nominal predictors | Imbalanced cost-sensitive credit risk, missing-data resilience via surrogates, 1-SE parsimony, multiclass Twoing | Mixed continuous + categorical portfolios where unbiased variable selection and speed matter |

> **Tip — Practical Model Selection Workflow:** Start with **Univariate Screening** using `CHAID` or `Exhaustive CHAID` to inspect monotonic risk tiers across all predictors, train a primary `C&RT` (with 1-SE pruning or asymmetric FN:FP costs) or `CHAID` Champion model, and benchmark an unbiased `QUEST` or alternative-engine Challenger inside **Champion-Challenger Comparison** on the exact same routed population.

---

## 5. Guided 5-Step Modeling Workflow & Advanced Options

Open any supported Group 1 dataset via **File > Open Dataset** (`Ctrl+O`), then launch the guided wizard via **Tree > Train** (`F5`) or **File > New Tree** (`Ctrl+N`).

### Step 1 of 5 — Growing Algorithm

The scalable 2-column **Algorithm Catalog** lists every registered white-box decision-tree engine on the left and displays its complete technical profile on the right — peer-reviewed primary citation, split arity, supported target types, active capabilities (pruning, surrogates, cost-sensitive growth, class priors, custom intervals), and MRM governance notes.

![ModelWizard Step 1 — 2-Column Algorithm Catalog](../treegov/gui/resources/manual/en/04_wizard_step1_algorithm.png)

### Step 2 of 5 — Target & Variables

Configure variable roles and inspect dataset distributions before selecting predictors:

![ModelWizard Step 2 — Target, Class Labels, Weights, Population Filter & Variable Roles](../treegov/gui/resources/manual/en/05_wizard_step2_target_variables.png)

- **Target Variable:** Supports both binary targets (`0`/`1` as well as arbitrary non-null 2-class text or numeric labels such as `'Yes'`/`'No'`, `'no'`/`'yes'`, or `1`/`2`) and multiclass categorical targets ($K \ge 2$). The selected target is automatically pinned to Row 1 of the Variables Overview table.
- **Event / Interest Class & Editable Labels:** Select the event class of interest (TreeGov automatically suggests the minority class and shows a non-blocking amber MRM advisory if a majority class $> 50\%$ is chosen) and edit human-readable labels (e.g., `Default` / `Non-Default`). Those exact labels propagate throughout node cards, Gains tables, Misclassification Matrices, and exported HTML5 reports.
- **Sample Weight Column (Optional):** Assign a strictly positive numeric weight column (available across all 4 engines, including QUEST). Non-positive or missing weights trigger an immediate inline validation alert.
- **Population Filter (Optional):** Exclude indeterminate, insufficient-history, or no-performance accounts prior to partitioning by selecting a numeric or text `population_col` and choosing the valid ("OK") population values via **Configure values**. Numeric population columns compare cleanly across integer/float representations (e.g., `1` and `1.0`), missing values are always excluded, and the exact population filter is sealed into the SHA-256 fingerprint.
- **Variables Table & Define Variable:** Review inferred types, valid/missing counts, distinct counts, and low-cardinality advisories ($\le 10$ distinct integers). Click **Define Variable** (or **Tree > Define Variable**, `Ctrl+Shift+V`) to inspect full valid/missing frequency breakdowns, adjust measurement levels (`Continuous`, `Ordinal`, `Nominal`, `Ignore`), or configure CHAID intervals across all variables from one master-detail dialog.

### Step 3 of 5 — Predictors & Custom Intervals

Choose candidate predictors and, for CHAID / Exhaustive CHAID, customize continuous discretization boundaries:

![ModelWizard Step 3 — Dual-List Predictors & CHAID Intervals](../treegov/gui/resources/manual/en/06_wizard_step3_predictors.png)

- **Selection Mode:** Toggle between **Custom** (default, allowing targeted dual-list selection with multi-select buttons or double-click transfer — the right place to exclude identifier columns such as `customer_id`) and **All others** (automatically includes every eligible column not reserved as target, weight, or population filter).
- **Measurement Level Icons:** Every variable displays its semantic type icon — <img class="tg-icon" src="../treegov/gui/resources/icons/type-continuous.svg" width="16" height="16" alt=""/> **Continuous**, <img class="tg-icon" src="../treegov/gui/resources/icons/type-ordinal.svg" width="16" height="16" alt=""/> **Ordinal**, or <img class="tg-icon" src="../treegov/gui/resources/icons/type-nominal.svg" width="16" height="16" alt=""/> **Nominal**.
- **Custom Continuous Intervals (`Intervals`):** Enabled whenever the active engine is **CHAID** or **Exhaustive CHAID** and a **Continuous** predictor is highlighted.

![Custom Continuous Cutpoints Dialog for CHAID / Exhaustive CHAID](../treegov/gui/resources/manual/en/07_dialog_custom_intervals.png)

In the **Intervals** dialog, you can either select **Automatic quantile intervals** (`2` to `100` bins / up to `99` cuts, default `10` bins) or switch to **Custom cutpoints** to edit half-open intervals $(a, b]$ directly (`-Inf` to `c1`, `(c1, c2]`, …, `> ck`), add or delete cutpoints, or reset to data-driven quantiles. TreeGov validates strict finiteness and strictly increasing monotonicity in real time before accepting changes.

### Step 4 of 5 — Validation Scheme

Select one of three explicit validation regimes:

![ModelWizard Step 4 — Validation Scheme (Holdout, K-Fold CV, No Validation)](../treegov/gui/resources/manual/en/08_wizard_step4_validation.png)

1. **Stratified Holdout (Train / Testing OOS):** Configure the training proportion (`50%`–`90%`, default `70%`) and deterministic random seed (`42`). Uses exact Hamilton-Hare count quotas ($Q_j = N_j \cdot p_{\text{train}}$) by default; when a sample-weight column is active, switch stratification to **Weighted mass balancing (`stratify_by="weight"`)** using deterministic LPT scheduling with automatic weight-drift diagnostics.
2. **Stratified $K$-Fold Cross-Validation (CV):** Choose $K \in [2, 20]$ (default `5`, *Kohavi, 1995*). Each fold performs strictly leak-free training-fold imputation and reports out-of-fold mean and standard deviation across discrimination and calibration metrics.
3. **No Validation (100% Training — Exploratory Only):** Uses every eligible row for tree induction (`n_test = 0`). TreeGov displays permanent, non-dismissible `UNVALIDATED` MRM alerts across Step 4, Summary, Properties HUD, and Validation & Stability, blocks internal OOS evaluation and automated 1-SE pruning, and still permits loading an external **Out-of-Time (OOT)** cohort for independent testing.

### Step 5 of 5 — Governance, Stopping Rules & Advanced Options

Finalize governance mode, growth stopping rules, and review the transactional Configuration Summary Card before clicking **Finish**:

![ModelWizard Step 5 — Two-Mode Governance & Configuration Summary](../treegov/gui/resources/manual/en/09_wizard_step5_governance.png)

- **Two Official Governance Modes:**
  - <img class="tg-icon" src="../treegov/gui/resources/icons/gov-banking.svg" width="16" height="16" alt=""/> `BANKING` **(Regulatory, Default):** Locks Jeffreys Bayesian smoothing ON ($\alpha = 0.5$) and enforces a configurable prudential PD floor in $[0.0005, 0.2000]$ (default `0.0005`, matching the BCBS CRE 32.4 non-sovereign minimum).
  - <img class="tg-icon" src="../treegov/gui/resources/icons/gov-research.svg" width="16" height="16" alt=""/> `RESEARCH` **(Exploratory):** Reports raw empirical class frequencies $k/n$ with no PD floor and adapts workspace terminology to domain-neutral statistical labels.
- **Growth Stopping Rules (accessible via `Advanced Options`):** Configure `Max depth` (set **`0`** to start with a root-only node for step-by-step interactive tree building), `Min parent size`, `Min child size`, and optional `Min child weight` (active when a weight column is configured).
- **Dynamic Advanced Options (`Ctrl+Shift+A`):** Adapts its tabs automatically to the selected engine's registered capabilities:
  - **Stopping Rules:** `Max depth`, `Min parent size`, `Min child size`, `Min child weight`.
  - **Engine Parameters:** Engine-specific controls (`C&RT`: Gini / Twoing / Ordered Twoing, `min_impurity_decrease`, `max_exhaustive_cardinality`, `max_surrogates`; `CHAID` / `Exhaustive CHAID`: $\alpha_{\text{merge}}$, $\alpha_{\text{split}}$, Pearson $\chi^2$ vs. Likelihood Ratio $G^2$, compound-group re-splitting, log-space Bonferroni toggle; `QUEST`: Stage-1 $\alpha$, Bonferroni family, QDA root restriction).
  - **Pruning (C&RT / QUEST):** Enable **Automated 1-SE Pruning** ($m$-SE rule, *Breiman et al., 1984 §3.4.3, §11.5*) choosing either minimum validation risk (`0-SE`) or the most parsimonious subtree within $m$ standard errors (`0.00`–`2.50`, default `1.00`).
  - **Priors (C&RT / QUEST):** Select **Empirical (Training)**, **Equal**, or **Custom** class prior vectors, plus optional **Breiman altered priors** (`adjust_priors_by_costs`).
  - **Costs (C&RT / QUEST):** Configure an active $K \times K$ **Misclassification Cost Matrix** (Observed rows × Predicted columns) with symmetry toggle and one-click reset. Non-uniform costs and class priors govern split growth, pruning risk, and Bayes minimum-expected-cost terminal class assignment while **strictly preserving smoothed and floored leaf PD estimates** and the Basel PD floor; every active cost and prior setting is recorded deterministically in the SHA-256 `params_fingerprint`.

![Advanced Options — Active Misclassification Cost Matrix](../treegov/gui/resources/manual/en/10_dialog_advanced_options.png)

---

## 6. Multiclass Target Modeling ($K \ge 3$)

TreeGov supports multi-category classification targets ($K \ge 3$) end to end across all four engines, desktop visualizations, batch scoring, Python `Session`, and local MCP tools. Real-world multiclass applications include **credit delinquency staging** (*Current / Early Arrears 30–89 DPD / Default 90+ DPD*), **commercial product or risk-grade tiering** (*Tier A / Tier B / Tier C*), **insurance claim severity**, and **scientific taxonomy** (demonstrated below on the public UCI Iris dataset with `Iris-setosa`, `Iris-versicolor`, and `Iris-virginica`).

![Multiclass (K = 3) Iris Tree in RESEARCH Mode using C&RT Twoing](../treegov/gui/resources/manual/en/27_multiclass_research_tree.png)

### How Each White-Box Engine Splits Multiclass Nodes

- **CHAID & Exhaustive CHAID:** Construct full $I \times K$ contingency tables natively and merge categories via pairwise $2 \times K$ $\chi^2$ or $G^2$ tests under exact Cochran and log-space Bonferroni controls.
- **C&RT (Gini vs. Twoing vs. Ordered Twoing):**
  - `gini` minimizes $1 - \sum_{k=1}^{K} p_k^2$ directly, favoring splits that isolate one highly pure class at a time.
  - `twoing` *(Breiman et al., 1984 §4.3.2)* groups the $K$ classes into two balanced super-classes at upper nodes (as seen in Figure 27, where `petal_length <= 2.45` separates `Iris-setosa` cleanly from `{Iris-versicolor, Iris-virginica}`, and `petal_length <= 4.75` separates the remaining two species).
  - `ordered_twoing` *(Breiman et al., 1984 §4.3.3)* preserves natural ascending class order for ordinal multi-stage targets (e.g., *Current < Arrears < Default*).
- **QUEST ($K > 2$):** Preserves unbiased Stage-1 selection using $K$-group ANOVA $F$, $K$-group Brown-Forsythe variance tests, and $c \times K$ Pearson $\chi^2$, paired with a Stage-2 cost- and prior-aware binary Gini reduction sweep on the selected predictor.

### Reading Multiclass Node Cards, Misclassification Matrices & Metrics

- **Multi-Row Node Cards & Probability Vectors:** Every node card renders one row per class (with your configured human-readable labels, percentage share, and observation count) plus a multi-color proportional stacked bar at the bottom of the card. The row corresponding to the Bayes predicted class is subtly highlighted.
- **$K \times K$ Misclassification Matrix & Asymmetric Cost Matrices:** Open **Gains & Risks > Risks** to inspect the complete $K \times K$ confusion matrix with real class labels alongside **Risk Estimate**, **Standard Error (SE)**, and **Overall Accuracy** (Figure 28). In **Advanced Options > Costs**, you can assign distinct costs $C(j, i)$ to every pair of observed class $j$ and predicted class $i$ (e.g., penalizing classifying *Default* as *Current* far more heavily than classifying *Early Arrears* as *Default*).

![Multiclass 3x3 Misclassification Matrix (Iris-virginica, Iris-setosa, Iris-versicolor)](../treegov/gui/resources/manual/en/28_multiclass_confusion_matrix.png)

- **Multiclass Discrimination, Calibration & Class of Interest (aligned with `treegov/core/validation.py`):**
  - **Multiclass AUC & Gini *(Hand & Till, 2001)*:** Exact **pairwise One-vs-One (OvO)** arithmetic mean $M$ across all $\binom{K}{2}$ class pairs $(i, j)$ (with each pair symmetrized as $\frac{1}{2}(\hat{A}_{i|j} + \hat{A}_{j|i})$), and $\text{Gini} = 2M - 1$ (returning `None` cleanly if any class has zero mass).
  - **Multiclass KS *(Massey, 1951)*:** Conservative **worst-case pairwise symmetrized KS**, computed as $\min_{i < j} \frac{1}{2}(\text{KS}_{i|j} + \text{KS}_{j|i})$ across all class pairs.
  - **Multiclass Brier Score & Skill Score *(Brier, 1950)*:** Full $K$-class probability vector Brier score with standard factor $\frac{1}{2}$, $\text{BS} = \frac{1}{2N}\sum_{i=1}^{N}\sum_{k=1}^{K}(p_{ik} - Y_{ik})^2$, evaluated against the climatological reference $\text{BS}_{\text{ref}} = \frac{1}{2}\sum_{k=1}^{K} \pi_k (1 - \pi_k)$.
  - **Multiclass PR-AUC *(Davis & Goadrich, 2006)*:** Micro-average stepped Average Precision pooled across all $N \cdot K$ `(observation, class)` pairs.
  - **ROC Curves & Class of Interest:** Per-class One-vs-Rest curves are exposed in `roc_per_class`, while the primary Gains, ROC, and Lift views track the selected **Class of Interest** (Class 0, e.g., `Iris-virginica` in Figure 27 or `Default` in a 3-stage delinquency model).
  - **Hosmer-Lemeshow Binary-Only Scope:** Hosmer-Lemeshow goodness-of-fit is **binary-only by design** — it returns `None` for $K > 2$, as multinomial extensions *(Fagerland, Hosmer & Bofin, 2012)* were evaluated and excluded.
- **Batch Scoring (`treegov_pd_vector`) & Binary-Only Controls:** During **Batch Scoring**, every scored row includes `treegov_pd` (probability of the focal class of interest) **and** `treegov_pd_vector` (JSON array of all $K$ class probabilities summing to `1.0`). Prudential **IFRS 9 ECL** staging remains strictly gated to binary `BANKING` credit portfolios and is automatically blocked on multiclass or `RESEARCH` models.

---

## 7. End-to-End `RESEARCH` Mode Walkthrough (Non-Banking Demonstration)

TreeGov is not limited to credit risk. Its official `RESEARCH` governance mode provides the same white-box statistical rigor, interactive node editing, and reproducible `.tgproj` / SQL / Python exports for **marketing analytics, biostatistics, clinical stratification, insurance, and social sciences** — completely free of banking jargon or Basel PD floors.

### Practical Walkthrough (Marketing Conversion or Scientific Classification)

Consider an analyst segmenting customer campaign conversion on a public marketing portfolio (such as UCI Bank Marketing, `45,211 × 17`, target `'no'`/`'yes'`) or botanical species classification (UCI Iris, `150 × 5`, shown in Figures 27–28):

1. **Load Dataset (`Ctrl+O`):** Open the `.csv` or `.parquet` file via **File > Open Dataset**. TreeGov automatically sniffs semicolon (`;`) delimiters commonly found in European marketing files and detects non-numeric binary labels (`'no'`/`'yes'`) or multiclass labels automatically.
2. **Launch Guided Wizard (`F5`):**
   - **Step 1:** Select <img class="tg-icon" src="../treegov/gui/resources/icons/engine-chaid.svg" width="16" height="16" alt=""/> **CHAID** (for compact multiway marketing cohorts) or <img class="tg-icon" src="../treegov/gui/resources/icons/engine-crt.svg" width="16" height="16" alt=""/> **C&RT** with `criterion="twoing"` (for multiclass scientific classification).
   - **Step 2:** Choose the target column (`y` or `target`), pick the focal outcome (`'yes'` or `Iris-virginica`), and assign clear display labels (`Subscribed` / `No Subscription`, or `Iris-setosa` / `Iris-versicolor` / `Iris-virginica`).
   - **Step 3:** Select candidate explanatory features via the dual-list picker (excluding any record IDs or post-outcome leakage columns).
   - **Step 4:** Choose **Stratified Holdout (70/30)** or **Stratified 5-Fold CV** with a fixed seed (`42`) for reproducible publication results.
   - **Step 5:** Select <img class="tg-icon" src="../treegov/gui/resources/icons/gov-research.svg" width="16" height="16" alt=""/> `RESEARCH` mode. Review the Summary Card confirming `Jeffreys smoothing: Off` and `PD floor: None`, then click **Finish**.
3. **Evaluate & Export:** Press `Ctrl+Shift+E` to evaluate OOS / CV performance, inspect the neutral-styled tree canvas, Gains/Lift charts, and $K \times K$ Confusion Matrix, save the reproducible `.tgproj` project (`Ctrl+S`), and export clean Python or SQL scoring rules (`Alt+4`).

### Exact Behavioral Differences: `BANKING` vs. `RESEARCH`

| Feature / Governance Control | <img class="tg-icon" src="../treegov/gui/resources/icons/gov-banking.svg" width="16" height="16" alt=""/> `BANKING` Mode (Default) | <img class="tg-icon" src="../treegov/gui/resources/icons/gov-research.svg" width="16" height="16" alt=""/> `RESEARCH` Mode |
|---|---|---|
| **Leaf Probability Estimator** | Jeffreys Bayesian smoothing ($\alpha = 0.5$) locked ON | Raw empirical frequencies $k/n$ (no smoothing) |
| **Prudential PD Floor** | Enforced $\ge 0.05\%$ (BCBS CRE 32.4, configurable up to `20%`) | None (`pd_floor = None`) |
| **Node Header Colors** | Relative-to-root $r_0$ risk bands (Blue / Green / Amber / Red) | Uniform neutral scientific teal headers on all nodes |
| **Workspace Terminology** | `PD`, `Bad rate`, `Validation & MRM` | `Event rate`, `Events`, `Analysis`, `Validation` |
| **Interactive Override Justification** | Mandatory (`>= 10` characters + canonical category) | Optional (still recorded cleanly in `.tgproj` and SHA-256 `-iN` fingerprint) |
| **Rules Governance Audit Block** | Mandatory and locked ON in all 6 rule formats | Optional toggle in the Rules panel |
| **IFRS 9 ECL Calculator** | Enabled (binary credit portfolios) | Automatically hidden / blocked (regulatory banking scope) |
| **Champion-Challenger Cross-Mode** | Flags an amber **mixed-governance warning** if compared against a `RESEARCH` tree | Flags an amber **mixed-governance warning** if compared against a `BANKING` tree |
| **Reproducibility & Anti-Leakage** | Full SHA-256 fingerprint, training-only imputation, read-only OOS/OOT lock | Identical SHA-256 fingerprint, training-only imputation, read-only OOS/OOT lock |

---

## 8. Interactive Node-Level Editing, Pruning & `.tgproj` Projects

TreeGov seamlessly unifies automated statistical induction with **interactive step-by-step tree construction and node-level refinement**, protected by mandatory MRM governance controls and reversible undo/redo history.

### Starting from a Root-Only Tree or Refining Any Trained Model

To construct a tree manually from scratch, set **`Max depth = 0`** in Advanced Options to obtain an audited root-only model (`Node 0`), or open any trained tree while the **Training** sample is active. All interactive editing actions are accessible both from the **Tree** top menu and by right-clicking any node card directly on the canvas.

### All 9 Interactive Structural Actions

| Structural Action | Scope | Statistical & Visual Behavior |
|---|---|---|
| **Grow Tree One Level** | Whole tree | Expands every eligible leaf by one optimal statistical split level under current stopping rules |
| **Remove Tree One Level** | Whole tree | Collapses the deepest split level of the tree back into leaves |
| **Grow Branch** | Selected leaf | Induces a full optimal subtree downward from the selected leaf node |
| **Remove Branch** | Selected internal node | Collapses all descendants of the selected node, converting it back into a terminal leaf |
| **Select Predictor** | Any selected node | Ranks every eligible predictor at that node by statistical score so you can apply an alternative business-intuitive split |
| **Select Surrogate** | Internal node (C&RT) | Promotes one of the node's persistent weighted surrogate splits ($\lambda_w$) to become the primary split |
| **Define Split** | Any selected node | Specifies exact continuous thresholds, contiguous ordinal group boundaries, or disjoint nominal category groups with live Training row-count previews |
| **Move Node Left** | Categorical / binned child | Swaps the selected branch with its left sibling visually without altering routing, probabilities, or predictions (blocked on fixed binary numeric `<=` / `>` threshold splits) |
| **Move Node Right** | Categorical / binned child | Swaps the selected branch with its right sibling visually without altering routing, probabilities, or predictions (blocked on fixed binary numeric `<=` / `>` threshold splits) |

### Additional Node Context-Menu Utilities

Right-clicking any node on the canvas also provides four immediate diagnostic utilities (available even when inspecting Testing or OOT cohorts, except pruning):
1. **Prune Branch:** Prompts for MRM justification (mandatory in `BANKING`) and collapses the selected internal node's subtree.
2. **Inspect Cases (Data Viewer):** Switches directly to the **Data Viewer** sub-tab filtered strictly to observations routed into the selected node(s).
3. **View Rules (Subtree):** Switches directly to the **Rules** sub-tab displaying production rules scoped to the selected subtree.
4. **Copy Node Summary:** Copies a structured TSV summary of the node's population, event rate, impurity, and split rule to the clipboard.

### Selecting an Alternative Predictor

The **Select Predictor** dialog evaluates every candidate predictor on the exact Training subset routed into the selected node, displaying predictor type, statistical test value ($\Delta I$, $\chi^2$, $G^2$, or QUEST Stage-1 statistic), adjusted $p$-value or impurity gain, resulting branch count, and split preview. Ineligible predictors (constant at node, insufficient child size, or no valid split) appear disabled with an explicit reason.

![Select Predictor Dialog — Ranked Candidate Predictors & MRM Justification Strip](../treegov/gui/resources/manual/en/11_dialog_select_predictor.png)

### Defining a Split Manually

The **Define Split** dialog adapts automatically to the selected predictor's measurement level and the active engine's split arity (strictly binary for `C&RT`/`QUEST`, multiway for `CHAID`/`Exhaustive CHAID`):
- **Continuous:** Clamped dot-decimal threshold spinboxes displaying the observed node range and deciles.
- **Ordinal:** Ordered category table with toggleable boundaries preserving contiguous ordinal ranges.
- **Nominal:** Multi-group category assignment panels enforcing complete, disjoint coverage of every category observed at the node.

Before you click **Apply**, the **Live Split Preview** table computes exact Training row counts per child branch and verifies all stopping constraints (`min_child_size`, `min_child_weight`, non-empty branches, strictly increasing thresholds).

> **Worked MRM Monotonicity Example (3 Steps):**
> 1. Suppose a CHAID branch exhibits a non-monotonic risk inversion across borrower age bands (e.g., middle-age risk dipping below an adjacent older band due to sparse tail observations).
> 2. Right-click the parent node, invoke **Define Split**, consolidate the inverted cut into a monotonic age boundary, select the ***Monotonicity*** canonical category in the MRM Justification Strip, and enter a brief technical rationale (at least 10 characters).
> 3. Click **Apply**: TreeGov commits the edit, appends `-i1` to the model's SHA-256 fingerprint in the Audit Trail, and marks prior OOS/OOT evaluations stale until re-evaluated (`Ctrl+Shift+E`).

![Define Split — Threshold Editor, Live Child Counts & MRM Justification](../treegov/gui/resources/manual/en/12_dialog_define_split.png)

### Cost-Complexity Pruning & 1-SE Auto-Prune

Open **Tree > Prune Tree** (`Ctrl+Shift+P`) to inspect the complete Cost-Complexity Pruning (CCP) sequence *(Breiman et al., 1984 §3.4.3)* — showing the unpruned base tree $T_0$ and each nested subtree's complexity parameter $\alpha$, terminal leaf count, and resubstitution risk $R(T)$:
- **Manual Subtree Pruning:** Highlight any row in the CCP sequence and click **Apply Pruning**, or click **Restore Unpruned Tree** to revert cleanly back to $T_0$.
- **Automated Breiman $m$-SE Pruning:** Choose the standard-error multiplier $m \in [0.00, 2.50]$ (default `1.00`) and click **Auto-Prune (m-SE)** — or invoke **Tree > Grow Tree and Prune (1-SE)** directly from the menu — to select the smallest subtree within $m$ standard errors of minimum holdout or cross-validated risk. Note that `holdout` (observation-level SE) and `cv_kfold` (out-of-fold SE across folds) use different evaluation bases whose standard errors are not interchangeable. Every pruning and unpruning operation integrates 1:1 with `Ctrl+Z` / `Ctrl+Y`.

![Prune Tree Dialog — Cost-Complexity Pruning Sequence & 1-SE Controls](../treegov/gui/resources/manual/en/13_dialog_prune_ccp.png)

### MRM Audit Controls, Undo/Redo & `.tgproj` Project Persistence

- **Mandatory MRM Justification in `BANKING`:** Every interactive structural edit embeds an **MRM Justification Strip** requiring one of **5 canonical override categories** (*Business Policy*, *Monotonicity*, *Regulatory Alignment*, *Low Sample Stability*, *Other*) plus a written technical rationale of **at least 10 non-whitespace characters** (with live character counter). In `RESEARCH` mode, notes are optional.
- **Deterministic Override Fingerprinting (`-iN`):** Each committed structural edit appends a 6-column ISO-8601 UTC entry to the session Audit Trail, advances the model's deterministic SHA-256 fingerprint by appending an override suffix (`-i1`, `-i2`, …) to the base fingerprint, and flags prior OOS/OOT evaluations as stale until re-evaluated. Note that this versioned `-iN` fingerprint identifies the parameter configuration and manual-override sequence recorded in the session and `.tgproj` file, rather than acting as an external tamper-proof cryptographic ledger against manual file modification.
- **Reversible Undo / Redo (`Ctrl+Z` / `Ctrl+Y`):** Every interactive structural edit, rename, and pruning action is backed by exact reversible snapshots synchronized with the Audit Trail.
- **Read-Only Sample Lock:** All structural editing actions and `Ctrl+Z` / `Ctrl+Y` are automatically locked whenever **Testing (OOS)** or **Out-of-Time (OOT)** is active.
- **`.tgproj` Multi-Tree Project Lifecycle:** Use **File > New Project** (`Ctrl+Shift+N`), **Open Project** (`Ctrl+Shift+O`), **Save Project** (`Ctrl+S`), **Save Project As** (`Ctrl+Shift+S`), **Revert to Saved**, and **Close Project** to manage reproducible JSON `.tgproj` archives (zero binary `pickle`).
  - Each `.tgproj` file stores every tree's full node hierarchy, split rules, pruned subtree, training-set imputation defaults, custom intervals, governance stamp, and manual-override audit trail — allowing analysts and validators to reopen saved projects and continue inspection, export, or interactive editing **without retraining from scratch**.

---

## 9. Analytical Sub-Views, MRM Stability Thresholds & Production Exports

Switch between the five central analytical sub-views using the bottom tabs or `Alt+1` through `Alt+5`.

### Sub-View 2: Summary (`Alt+2`)

Presents a structured four-section MRM model record designed for direct inclusion in model documentation packs and committee workpapers, where each section serves a distinct governance role:
1. **Model & Project:** Establishes exact model identity and scope — tree name, scope (`MULTIVARIATE` or `UNIVARIATE`), algorithm, splitting criterion, dataset reference, and row/column dimensions — so reviewers can trace every artifact back to its source cohort.
2. **Validation & Partition:** Documents experimental design and reproducibility — validation scheme (`Holdout`, `K-Fold CV`, or `Exploratory / Unvalidated`), training/test counts, random seed, stratification mode, and population/weight configuration — enabling independent replication of the exact sample split.
3. **Governance & Probability Regularization:** Certifies prudential compliance — active governance mode, full SHA-256 `params_fingerprint`, Jeffreys smoothing status, PD floor, active costs/priors flags, and manual override count — confirming whether the model adheres to `BANKING` invariants or carries manual interventions.
4. **Performance Metrics:** Consolidates live Training, Testing (OOS), Cross-Validation (CV), and Out-of-Time (OOT) discrimination and calibration diagnostics side by side so validators can immediately spot overfitting or temporal decay. Use the toolbar button to copy the complete Summary as TSV or Markdown.

![Sub-Tab 2 — Summary (4-Section MRM Model Record)](../treegov/gui/resources/manual/en/14_subtab_summary.png)

### Sub-View 3a: Gains Table (`Alt+3`)

Displays the executive **9-column Gains Table** with right-aligned dot-decimal numerics and formula-safe **Copy Table (TSV)**, providing a complete quantitative breakdown of risk concentration across terminal segments:
- **`Node`:** Terminal node identifier (matching the Tree Canvas and TreeMap).
- **`Node: n` & `Node: %`:** Number of observations (or weighted exposure) in the segment and its percentage share of the active sample.
- **`Bad: n` & `PD (%)`:** Event count inside the segment and the segment's estimated event rate / PD (with Jeffreys smoothing and prudential floor in `BANKING`, or raw empirical rate in `RESEARCH`).
- **`Gain: n` & `Gain (%)`:** Cumulative number of events captured from the top-ranked segment down to the current row, and the cumulative share of all portfolio events captured ($\text{TPR}$).
- **`Index (%)`:** Relative risk concentration (Lift $\times 100\%$), equal to the segment's event rate divided by the portfolio baseline rate $r_0$ (values above `100%` denote higher-than-average risk).
- **`Cum. Pop. (%)`:** Cumulative percentage of total ordered population covered from the highest-risk segment down to the current row.

Key operational controls:
- **7 Sort Orders:** Sort by Event Rate descending/ascending, Gain descending/ascending, Lift descending, Node Size descending, or Node ID ascending, with exact automatic cumulative recalculation.
- **Hold Training Order:** Locks the exact Training-sample segment ranking when switching to **Testing (OOS)** or **Out-of-Time (OOT)**. Because rows remain ordered by Training risk, any non-monotonic jump in `PD (%)` or `Index (%)` on Testing/OOT immediately exposes rank-order inversions across cohorts.
- **Format Active View (`View > Format Active View`):** Toggle between **Terminal Nodes** and **Percentile Buckets** (`1%`, `2%`, `5%`, `10%`, `20%`, `25%`) and control cumulative statistics display.
- **Worked Gains Row Reading Example:** On a portfolio with baseline rate $r_0 = 30\%$, a top-ranked Node 1 with `PD = 62%` yields `Index = 207%` ($2.07\times$ the portfolio average risk); if that segment captures `35%` of all defaults within just `17%` of the population, it signals strong risk concentration in the top tier.

![Sub-Tab 3a — Gains & Risks > Gains Table](../treegov/gui/resources/manual/en/15_subtab_gains_table.png)

### Sub-View 3b: MRM Diagnostic Charts (Lift · KS · ROC)

Combines a top executive KPI strip (**Gini**, **KS @ population %**, **ROC AUC**, **Max Lift**) with **five native synchronized MRM diagnostic charts**. Each chart answers a distinct validation question:
1. **Cumulative Gains Curve:** Plots **% of total ordered population** on the horizontal axis (X) against **cumulative % of events captured** ($\text{TPR}$) on the vertical axis (Y), ordered from highest-risk to lowest-risk segment. The diagonal represents random selection; the wedge above the diagonal measures net capture power and answers the operational question *"what share of defaults do I capture by reviewing the riskiest 20% of accounts?"*.
2. **Kolmogorov-Smirnov (KS) Curve** *(Massey, 1951)*: Plots **% of total ordered population** on the X axis against two cumulative curves on the Y axis — the **cumulative event distribution** ($\text{CDF}_{\text{event}}$) and the **cumulative non-event distribution** ($\text{CDF}_{\text{non-event}}$). The vertical gap between the two curves measures separation at every population cutoff, and the marker pinpoints the maximum separation cutoff $\text{KS} = \max \lvert \text{CDF}_{\text{event}} - \text{CDF}_{\text{non-event}} \rvert$.
3. **ROC Curve** *(Hanley & McNeil, 1982)*: Plots the **cumulative % of non-events** (False Positive Rate, $\text{FPR}$) on the X axis against the **cumulative % of events** (True Positive Rate, $\text{TPR}$) on the Y axis. Its area equals $\text{ROC AUC}$, yielding $\text{Gini} = 2 \cdot \text{AUC} - 1$.
4. **Response Rate by Segment:** Plots ranked terminal segments on the X axis against each segment's **event rate / PD (%)** as vertical bars on the Y axis, overlaid with a horizontal reference line at the portfolio baseline rate $r_0$. Validators read this chart to verify monotonic risk step-down from the highest-risk leaf to the safest leaf.
5. **Lift / Index Chart:** Plots ranked segments (or cumulative population %) on the X axis against **cumulative event rate divided by the portfolio baseline $r_0$** on the Y axis, with a horizontal `1.0x` (`100%`) random-selection baseline. Values above `1.0x` quantify how many times more concentrated defaults are in the top risk tiers compared to an unsegmented portfolio.

> **Cumulative Gains Curve vs. ROC Curve — Similarity & Key Difference:**
> - **Similarity:** Both curves order segments from highest to lowest predicted risk and plot the **cumulative capture rate of events** ($\text{TPR}$, sensitivity) on the vertical axis (Y).
> - **Key Difference:** **Cumulative Gains** places **% of total ordered population** (events + non-events combined) on the horizontal axis (X), directly answering operational capacity questions (*"how many defaults are captured in the riskiest 20% of accounts?"*, where a random model forms the 45-degree diagonal). **ROC** instead places **% of non-events ($\text{FPR}$, false positive rate)** on the horizontal axis (X), which makes its area equal to $\text{AUC}$ and $\text{Gini} = 2 \cdot \text{AUC} - 1$ — a pure discrimination measure that is **invariant to the portfolio base default rate $r_0$**.

Hover over any point or bar for exact leaf tooltips, click any point or Gains table row for **bidirectional Gains ↔ TreeMap ↔ TreeCanvas synchronization**, and click **Copy Charts (PNG)** to copy either the full five-chart executive dashboard or any single chart directly to the clipboard.

![Sub-Tab 3b — Gains & Risks > 5 Synchronized MRM Diagnostic Charts](../treegov/gui/resources/manual/en/16_subtab_gains_charts.png)

### Sub-View 3c: Risks & Misclassification Matrix

Renders the executive **Misclassification Matrix** displaying the model's exact configured class labels (e.g., `Non-Default` / `Default` for binary $2 \times 2$ models; full $K \times K$ matrix for multiclass models as in Figure 28), together with one-click TSV copy:
- **Rows vs. Columns:** Rows represent the **Actual (observed) class** and columns represent the **Predicted class** assigned by the terminal leaf (incorporating active priors and misclassification costs when configured).
- **Diagonal vs. Off-Diagonal Cells:** Diagonal entries count **correct classifications** (True Negatives and True Positives in binary models; exact class hits in $K \times K$ multiclass models). Off-diagonal entries isolate **classification errors** — in binary credit models, **False Positives** (good accounts predicted as default) and **False Negatives** (defaults missed by the model); in multiclass models, specific pairwise confusions between risk grades.
- **Summary Card Metrics:** Displays **Risk Estimate** (overall misclassification rate, or cost-weighted expected risk when custom costs are active), **Standard Error (SE)** (sampling uncertainty of the risk estimate), and **Overall Accuracy** (share of observations falling on the main diagonal).

![Sub-Tab 3c — Gains & Risks > Risks (Misclassification Matrix)](../treegov/gui/resources/manual/en/17_subtab_risks_matrix.png)

### Sub-View 3d: Validation & Stability (OOS, CV & OOT)

Consolidates **Out-of-Sample (OOS)**, **Cross-Validation (CV)**, and **Out-of-Time (OOT)** metrics into one scannable governance table:
- **Discrimination & Calibration:** `ROC AUC`, `Gini Coefficient`, `KS Statistic`, `PR-AUC` *(Davis & Goadrich, 2006)*, tie-preserving row-order-invariant **Hosmer-Lemeshow** ($\chi^2_{\text{HL}}$, degrees of freedom $\text{df} = G_{\text{eff}}$, $p$-value, effective groups; *Hosmer & Lemeshow, 1980; Hosmer, Lemeshow & Sturdivant, 2013*), **Brier Score**, **Brier Reference Score**, and **Brier Skill Score** *(Brier, 1950)*.
- **Out-of-Time (OOT) Ingestion & Drift Monitoring:** Load any Group 1 temporal cohort via **Validation & MRM > Load Out-of-Time Cohort (OOT)**. OOT loading strictly requires all referenced model columns (`spec`, target, and active time/weight/population columns), safely ignores unreferenced extra columns (logging `extra_cols_ignored`), and supports reloading newer OOT cohorts cleanly without losing prior state on error.
  - Evaluation enforces configurable `unseen_policy` (`"exclude"`, `"majority"`, `"error"`) and computes **Population Stability Index (`PSI`)**, **Characteristic Stability Index (`CSI`)**, **Gini Drop** degradation alerts, temporal verification status, and distinct **`Out-of-Time Observations (N)`** / **`Evaluated Observations (N)`** counts.

![Sub-Tab 3d — Gains & Risks > Validation & Stability (OOS + OOT)](../treegov/gui/resources/manual/en/18_subtab_validation_stability.png)

### MRM Stability Thresholds, Diagnostics & Unseen-Category Policy Reference

> **Industry Convention Notice (`PSI` / `CSI`):** The `< 0.10` / `[0.10, 0.25)` / `>= 0.25` bands below are **industry reference conventions *(Siddiqi, 2006)*** rather than universal statutory regulatory limits; institutions may calibrate tighter or product-specific internal thresholds in their MRM policies.

| Diagnostic Metric | Status Band | Threshold / Formula | MRM Action & Interpretation |
|---|---|---|---|
| **PSI** *(Leaf distribution drift, Siddiqi, 2006)* | **`STABLE`** | $\text{PSI} < 0.10$ | No significant population shift between Training and OOT |
| **PSI** | **`MODERATE`** | $0.10 \le \text{PSI} < 0.25$ | Moderate shift; investigate segment migration and origination mix |
| **PSI** | **`UNSTABLE`** | $\text{PSI} \ge 0.25$ | Major population shift; trigger MRM review or recalibration |
| **CSI** *(Per-predictor drift, Siddiqi, 2006)* | **`STABLE`** | $\text{CSI} < 0.10$ | Predictor distribution remains aligned with development sample |
| **CSI** | **`MODERATE`** | $0.10 \le \text{CSI} < 0.25$ | Moderate feature shift; inspect predictor quantiles and missingness |
| **CSI** | **`UNSTABLE`** | $\text{CSI} \ge 0.25$ | Severe predictor shift; primary driver of score instability |
| **Gini Drop** *(Relative degradation, $X \in \{\text{OOS}, \text{OOT}\}$)* | **`NONE`** / **`WARNING`** / **`CRITICAL`** / **`UNDETERMINED`** | $\text{Gini Drop}_X = \frac{\text{Gini}_{\text{train}} - \text{Gini}_{X}}{\text{Gini}_{\text{train}}}$ | `<= 0.20` -> `NONE`; `> 0.20` -> `WARNING`; `> 0.40` -> `CRITICAL`; returns `UNDETERMINED` (never `NONE`) when $\text{Gini}_{\text{train}} \le 0$ or either Gini is `NaN`/`None` |
| **Hosmer-Lemeshow $\chi^2_{\text{HL}}$** *(Hosmer & Lemeshow, 1980)* | Calibration test (binary) | Tie-preserving grouping, $\text{df} = G_{\text{eff}}$, numerical floor $\varepsilon = 10^{-6}$ | Row-order invariant; $p_{\text{HL}} < 0.05$ signals calibration departure on binary targets (not applicable to $K \ge 3$) |
| **Brier Score & Skill Score** *(Brier, 1950)* | Probability accuracy | $\text{BS} = \frac{1}{N}\sum (p_i - y_i)^2$, $\text{BSS} = 1 - \frac{\text{BS}}{\text{BS}_{\text{ref}}}$ | Lower $\text{BS}$ is better; $\text{BSS} > 0$ outperforms the constant portfolio baseline rate |

**Practical Guidance for `unseen_policy` (Categorical Values Never Observed in Training):**
- **`"exclude"` (Default — Recommended for MRM Validation):** Excludes rows containing unseen nominal/ordinal categories from OOS/OOT metrics (recording `unseen_excluded=<n>`) and marks them `EXCLUDED_UNSEEN` in Batch Scoring so unseen categories never silently contaminate performance estimates (for example, a newly opened branch code `BR_99` arriving in an OOT cohort that never existed in training).
- **`"majority"`:** Routes unseen categories down the parent node's largest training child branch (recorded as `MAJORITY_FALLBACK` in Batch Scoring), maximizing scoring coverage when operational pipelines cannot reject new codes.
- **`"error"`:** Immediately aborts evaluation or batch scoring with an explicit error naming the unseen category — ideal for strict production ETL validation gates.

### Sub-View 4: Production Rules (`Alt+4`)

Generates syntax-highlighted, production-ready deployment code across **6 governed formats**:
1. **`SQL (CASE WHEN)`** — Single ANSI SQL `SELECT` query assigning leaf ID, segment estimated PD, and predicted class.
2. **`SQL (Selecting Cases)`** — `WHERE` filter clauses targeting specific risk segments.
3. **`SQL (Assigning Values)`** — `UPDATE ... SET` / assignment logic for database scoring tables.
4. **`Python`** — Dependency-free pure-Python scoring function (`def score_row(...)`).
5. **`Decision (IF...THEN)`** — Human-readable credit-committee policy rules.
6. **`Markdown`** — Structured audit documentation table of terminal paths.

Every code format embeds training-fitted **`COALESCE` imputation defaults**, explicit **`unseen_policy`** headers, optional **persistent surrogate split cascades** (for C&RT), optional human-readable category labels, customizable SQL table names, and a **Governance Audit Block** (mandatory and locked in `BANKING`, optional in `RESEARCH`) carrying the SHA-256 `params_fingerprint`, governance mode, and UTC timestamp.

![Sub-Tab 4 — Rules (Governed ANSI SQL CASE WHEN Export)](../treegov/gui/resources/manual/en/19_subtab_rules_sql.png)

### Sub-View 5: Data Viewer (`Alt+5`)

Provides a virtualized, paginated case inspector (`200` rows per page by default) displaying original column order with compact role badges (`[Target]`, `[Weight]`, `[Pop]`, `[OOT]`), adaptive numeric precision on screen, and full dot-decimal precision on `Ctrl+C -> TSV`. The viewer **filters dynamically in real time** by both the active sample selector (`Training`, `Testing (OOS)`, `Out-of-Time (OOT)`) and whichever tree node(s) are currently selected on the Tree Canvas, TreeMap, or Gains Table — allowing analysts and validators to drill straight down to the exact underlying accounts that populate an anomalous leaf or high-risk segment. As shown below, switching to **Testing (OOS)** displays the purple **Read-only** lock banner and prevents accidental structural edits.

![Sub-Tab 5 — Data Viewer on Testing (OOS) with Read-Only Sample Lock Banner](../treegov/gui/resources/manual/en/20_subtab_data_viewer.png)

### All 7 `File > Export` Destinations

Every export writes atomically with UTF-8 encoding (no BOM) and LF line endings, and neutralizes spreadsheet formula prefixes (`=`, `+`, `-`, `@`) on CSV/TSV outputs:

| Menu Destination | Supported Extensions | Exported Content |
|---|---|---|
| **Model (XML/JSON)** | `.json`, `.xml` | Complete `<TreeGovModel>` XML or structured JSON model payload (nodes, split rules, imputations, fingerprint, governance stamp) |
| **Tree (HTML5)** | `.html` | Self-contained, script-free HTML5 executive report with vector tree visualization, Summary, Gains, and Misclassification Matrix |
| **Gains Table (CSV/TSV)** | `.csv`, `.tsv`, `.html` | Active 9-column Gains table preserving current sort order and `Hold Training Order` state |
| **Gains Chart (PNG/SVG)** | `.png`, `.svg` | High-resolution raster (PNG) or vector (SVG) export of the 5-chart MRM dashboard with governance footer |
| **Risk Table** | `.csv`, `.tsv`, `.html` | Misclassification Matrix and OOS / CV / OOT Stability & Drift diagnostics |
| **Rules (SQL/Python/Decision)** | `.sql`, `.py`, `.txt`, `.md` | Governed rules matching the selected format, `unseen_policy`, surrogate cascade, and Governance Audit Block |
| **Summary (Markdown/HTML)** | `.md`, `.html`, `.txt` | Complete 4-section MRM model record ready for validation workpapers |

---

## 10. Massive Univariate Screening Studio & Feature Export

Launch **Tree > Univariate Screening Study** immediately after loading any dataset — **no prior multivariate model is required**. The studio opens as a standalone, non-modal window engineered to evaluate **1,000+ candidate predictors** in parallel background execution with live status-bar progress and cooperative cancellation.

![Massive Univariate Screening Studio — Completed Screening & Bins/Leaves Inspector](../treegov/gui/resources/manual/en/21_studio_univariate_screening.png)

### Studio Layout & Interactive Screening Workflow

1. **Left 2-Tab Configuration Drawer (`Variables` / `Parameters`):**
   - **`Variables` tab:** Choose the target variable, event class of interest (with editable class labels and automatic amber MRM warning if the selected event exceeds `50%` or when evaluating multiclass targets), and filter/select candidate predictors using instant search plus **All** / **None** toggles.
   - **`Parameters` tab:** Choose any white-box engine (`CHAID`, `Exhaustive CHAID`, `C&RT`, `QUEST`), `Max depth` (default `3`), validation scheme (**Holdout** with configurable train %, **Stratified K-Fold CV** with leak-free per-fold imputation and configurable $K$, or **Exploratory / Unvalidated** with permanent warning), `Min child size`, random seed, and governance mode (`BANKING` or `RESEARCH`).
2. **Central Ranking Table & Filter Strip:**
   - Top summary strip reports **Evaluated**, **With splits ($\ge 2$)**, **Monotonic**, and **Best Gini**.
   - Filter instantaneously by search text, **`Leaves >= 2`** pill, **`Monotonic only`** pill, minimum **Gini** / **KS** / **AUC** threshold, and predictor measurement type (`All`, `Continuous`, `Ordinal`, `Nominal`), or bulk-check **Top N** variables in one click.
   - Sortable 9-column ranking table displays vector selection checkboxes, predictor name, measurement type, **Gini** (with proportional visual bar), **KS**, **AUC**, **Leaves**, **Monotonicity** (`Monotonic ↑`, `Monotonic ↓`, `Flat`, `Non-monotonic`, `Single Leaf`, `N/A`), and readable **Splits** summaries.
3. **Right 2-Tab Inspector (`Bins / Leaves` / `Rule Preview`):**
   - **`Bins / Leaves` tab:** Displays every terminal bin's Node ID, exact Split Rule, observation count $n$, population share `% Pop`, event count, smoothed/floored `PD (%)` (or raw `Event Rate (%)` in `RESEARCH`), and boundary-safe **Logit** value.
   - **`Rule Preview` tab:** Displays syntax-highlighted SQL, Python, Decision, or Markdown rules for the selected predictor with a toggle between clean body view and full MRM audit header.

### Segment-Estimated `pd` and `logit_pd` Features vs. `WOE` / `IV`

As detailed in Section 4.5, TreeGov deliberately excludes `WOE` and `IV` in favor of training-fitted segment-estimated probabilities (**prefix `pd`**) and boundary-safe log-odds (**prefix `logit_pd`**) — for example, for variable `age`, TreeGov exports `pd_age` and `logit_pd_age`:

$$\text{logit}(p) = \ln\left(\frac{p}{1 - p}\right), \qquad \text{WOE}_i = \text{logit}(p_i) - \text{logit}(p_0)$$

Under consistent binning, smoothing, and floor conventions, this identity preserves algebraic equivalence with `WOE` up to a constant intercept shift while avoiding zero-cell blowups and sample base-rate dependency. Because the exported `pd` and `logit_pd` columns are supervised transformations fitted on Training, downstream models built on these features must still be evaluated on independent OOS/OOT (or out-of-fold) data to control optimism.

### One-Click Workbench Promotion & Feature Export

From the bottom action bar of the studio, you can:
- **Copy Table (TSV)** or **Export Bins (CSV)** to save a consolidated multi-variable binning workbook.
- **Bulk Rules** to export a unified SQL, Python, Decision, or Markdown rule bundle across all checked predictors.
- **Open Selected Tree(s) in Workbench** to promote shortlisted univariate trees into independent tabs in the main workbench (tagged with `UNIVARIATE` scope provenance) for deep visual inspection or interactive editing.
- **Export Features** to generate leakage-free, training-fitted modeling datasets and unified ANSI SQL for downstream scorecards:

![Univariate Feature Export — Feature Columns, Row Scope, Parquet/CSV & Unified ANSI SQL](../treegov/gui/resources/manual/en/22_dialog_univariate_export.png)

Select any combination of **Segment PD (prefix `pd`)**, **Terminal Node ID (prefix `node`)**, **Segment Label (prefix `bin`)**, **PD Logit (prefix `logit_pd`)** with optional boundary clipping $\varepsilon \in [0.00001, 0.04999]$ (for example, for variable `age`, TreeGov generates `pd_age`, `node_age`, `bin_age`, and `logit_pd_age`), and the original target column across **Training**, **Testing (OOS)**, **Out-of-Time (OOT)**, or **All (with `partition_split`)**. Outputs write atomically to **CSV** or **Parquet** alongside an optional **unified ANSI SQL discretization script** verified for SQLite execution parity.

---

## 11. Validation & MRM Tools & Operational FAQ

All four institutional validation dialogs live under **Validation & MRM** (or **Analysis** in `RESEARCH` mode) and operate exclusively through the unified analytical session.

### Batch Scoring

Launch **Validation & MRM > Batch Scoring** to score external production or shadow portfolios without retraining or refitting imputation:

![Batch Scoring — Chunked Atomic Scoring & Summary Receipt](../treegov/gui/resources/manual/en/23_dialog_batch_scoring.png)

- **Inputs & Atomic Outputs:** Reads any of the **7 Group 1 input formats** in memory-safe streaming chunks (configurable `Chunk size`, default `50,000` rows) and writes atomically to **`.csv`** (formula-safe) or **`.parquet`**.
- **Safety Guards:** Strictly blocks overwriting the input file in place (`input != output`), blocks overwriting existing output files unless explicitly permitted in programmatic calls, and applies frozen training-set imputation and categorical normalization.
- **Unseen-Category Policy & Rule Paths:** Configure `unseen_policy` (`exclude`, `majority`, or `error`) and optionally include a human-readable `treegov_rule_path` per row.
- **Reserved Output Columns Appended to Every Row:**
  - `treegov_row_id` — 0-based sequential row identifier.
  - `treegov_model_fingerprint` — exact SHA-256 `params_fingerprint` of the scoring model.
  - `treegov_leaf_id` — assigned terminal node ID (blank / `NA` when excluded under `unseen_policy="exclude"`).
  - `treegov_pd` — smoothed/floored event-class probability (or empirical rate in `RESEARCH`).
  - `treegov_pd_vector` — JSON array of full class probabilities across all $K$ classes.
  - `treegov_rule_path` — human-readable root-to-leaf decision path (when enabled).
  - `treegov_route_status` — `SCORED`, `EXCLUDED_UNSEEN`, or `MAJORITY_FALLBACK`.
  - `treegov_imputed_columns` — JSON list of predictor column names imputed on that row.

### Champion-Challenger Comparison

Launch **Validation & MRM > Champion-Challenger Comparison** (non-modal window) to benchmark two models objectively over an evaluation dataset in any Group 1 format:

![Champion-Challenger Comparison — C&RT vs. CHAID Common-Population Comparison](../treegov/gui/resources/manual/en/24_dialog_champion_challenger.png)

- **Two Comparison Modes:** Compare **two trained trees** within the current project (e.g., `C&RT` Champion vs. `CHAID` Challenger) OR train an **on-the-fly inline challenger engine** (`CRT`, `CHAID`, `CHAID_EXHAUSTIVE`, `QUEST`) with custom key-value hyperparameters.
- **Exact Common Routed Population:** Evaluates both models strictly over the intersection of rows routed cleanly by both trees, displaying individual routing coverage percentages and the exact `Common routed` denominator (`n_common / n_total`).
- **Strict Sign Convention (`Delta (Challenger − Champion)`):** Positive $\Delta\text{AUC}$, $\Delta\text{Gini}$, $\Delta\text{KS}$, $\Delta\text{PR-AUC}$, and $\Delta\text{Brier Skill}$ favor the **Challenger**, whereas negative $\Delta\text{Brier}$ favors the **Challenger**.
- **Mixed-Governance Warning & Exports:** Comparing a `BANKING` model against a `RESEARCH` model automatically displays an amber mixed-governance warning banner. Copy results via **Copy Table (TSV)** or export via **Export Report** (`.csv` or `.md`).

### Simplified IFRS 9 Expected Credit Loss (`BANKING` Mode Only)

Launch **Validation & MRM > Expected Credit Loss (IFRS 9 / ECL)** to estimate single-period portfolio provisions under simplified deterministic IFRS 9 staging:

![IFRS 9 Expected Credit Loss — Single-Period Staged ECL with EIR Discounting](../treegov/gui/resources/manual/en/25_dialog_ecl_ifrs9.png)

- **Strict `BANKING` Governance Gate:** Accessible **only** for binary trees trained in `BANKING` mode; hidden/blocked for `RESEARCH` models.
- **Input Schema:** Accepts any Group 1 tabular portfolio file containing `exposure_id`, `ead`, `lgd`, `days_past_due`, `pd_initial`, a configurable current accounting PD column (default `pd_current`, consumed unfloored per IFRS 9 §5.5.17), and optional `pd_lifetime` and `is_default` columns.
- **Deterministic Staging & Formula:**
  - **Stage 1 (12-month ECL):** Performing exposures without Significant Increase in Credit Risk (SICR).
  - **Stage 2 (Lifetime ECL):** Exposures with `days_past_due > 30` or documented operational trigger `pd_current > 2 * pd_initial`.
  - **Stage 3 (Lifetime ECL, Credit-Impaired):** Exposures with `days_past_due > 90` or `is_default = 1`, enforcing mandatory $\text{PD}_{12\text{m}} = \text{PD}_{\text{lifetime}} = 1.0$.
  - **Calculation:** $\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD} \times d$, where optional effective interest rate discounting applies $d = \frac{1}{1 + \text{EIR}}$ for any finite $\text{EIR} \ge 0$.
- **Analytical Reference Scope:** Clearly stamped as a single-period, single-scenario analytical reference and sensitivity estimator designed to complement or feed — never replace — an institution's corporate Expected Credit Loss engine.

### Manual Override Audit Trail

Launch **Validation & MRM > View Audit Trail** (`Ctrl+Shift+M`) or click **View Audit Trail** in the Inspector HUD to open the non-modal **6-column Manual Override Audit Trail**:

![Manual Override Audit Trail — 6-Column Session Log & -i1 Fingerprint](../treegov/gui/resources/manual/en/26_dialog_audit_trail.png)

Displays the governance stamp header (`Mode`, current `-iN` SHA-256 fingerprint, total override count) above six auditable columns:
1. **Time:** ISO-8601 UTC timestamp.
2. **Node:** Target Node ID (`0` for root or specific edited node).
3. **Action:** Exact structural operation (`prune_branch`, `grow_one_level`, `grow_branch`, `select_predictor`, `select_surrogate`, `define_split`, `move_node_left`, `move_node_right`, `revert_override`, `redo_override`).
4. **Fingerprint Before:** Model SHA-256 fingerprint immediately prior to the edit.
5. **Fingerprint After:** Deterministic updated SHA-256 fingerprint carrying the override suffix (`-i1`, `-i2`, …) appended to the base fingerprint.
6. **Justification / Details:** Structured `[Category] Justification` rationale recorded by the analyst.

The dialog updates live whenever structural edits or `Ctrl+Z` / `Ctrl+Y` actions occur and supports one-click **Copy Table (TSV)**. As noted in Section 8, this versioned `-iN` fingerprint identifies the parameter configuration and manual-override sequence recorded in the session and `.tgproj` file, rather than providing an external tamper-proof cryptographic ledger against manual file modification.

### Operational FAQ & Troubleshooting

| Question / Real-World Scenario | Practical Solution in TreeGov |
|---|---|
| **How do I exclude an `id` or `account_number` column from modeling?** | Exclude it in **ModelWizard Step 3 (Predictors)** using **Custom** selection (or set its level to `Ignore` in **Define Variable**). Do **not** place an ID column in **Population Filter** — Population Filter removes *rows* whose status is indeterminate, not columns. |
| **My population filter column uses numeric codes (`1`, `2`, `1.0`). Will it match cleanly?** | Yes. TreeGov normalizes numeric population columns across integer and float representations (`1` matches `1.0`) while always excluding missing (`NaN`) rows before partitioning. |
| **My CSV file uses semicolons (`;`) or Latin-1 Spanish accents (`á`, `ñ`).** | Load it directly via **File > Open Dataset**. TreeGov automatically sniffs `,`, `;`, `\t`, and `\|` delimiters and transparently falls back from `UTF-8` to `Latin-1`. |
| **My Out-of-Time (OOT) file has extra columns, or I want to load a newer OOT quarter.** | Extra unreferenced columns (such as `id` or unused features) are ignored safely and logged as `extra_cols_ignored`. You can load sequential OOT cohorts directly on the same trained model — TreeGov validates the new file before committing, preserving prior state if an error occurs. |
| **Why are editing actions and Undo/Redo disabled right now?** | Check the **Global Sample Switcher** and top purple lock banner: you are viewing **Testing (OOS)** or **Out-of-Time (OOT)**. Switch back to **Training** to resume structural editing without data leakage. |
| **What does the `UNVALIDATED` badge mean, and can I still evaluate an external OOT file?** | `UNVALIDATED` indicates the model was trained on 100% of rows (`scheme="none"`), so internal OOS and 1-SE auto-pruning are intentionally blocked. You can still load and evaluate an external **Out-of-Time (OOT)** cohort for independent validation. |
| **How do I print or save this User Manual as a clean PDF?** | Click **Open in Browser** in the in-app User Manual toolbar (`Shift+F1`) to generate a standalone portable HTML5 manual with print-ready `@media print` styling, then press `Ctrl+P` in your browser and select **Save as PDF**. |

---

## 12. Complete Menu & Keyboard Shortcuts Reference

Every menu action and shortcut below corresponds directly to the live desktop registry (`treegov/gui/action_registry.py` and `treegov/gui/_shell_menus.py`).

### Menu 1: File

| Icon | Menu Item | Shortcut | Function |
|---|---|---|---|
| <img class="tg-icon" src="../treegov/gui/resources/icons/new-project.svg" width="16" height="16" alt=""/> | **New Project** | `Ctrl+Shift+N` | Start a clean empty multi-tree workspace |
| <img class="tg-icon" src="../treegov/gui/resources/icons/open-project.svg" width="16" height="16" alt=""/> | **Open Project** | `Ctrl+Shift+O` | Load an existing `.tgproj` project without retraining |
| <img class="tg-icon" src="../treegov/gui/resources/icons/save-project.svg" width="16" height="16" alt=""/> | **Save Project** | `Ctrl+S` | Save all trees, rules, imputations, and audit history to `.tgproj` |
| <img class="tg-icon" src="../treegov/gui/resources/icons/save-project.svg" width="16" height="16" alt=""/> | **Save Project As** | `Ctrl+Shift+S` | Save the active project to a new `.tgproj` file path |
| <img class="tg-icon" src="../treegov/gui/resources/icons/open-dataset.svg" width="16" height="16" alt=""/> | **Open Dataset** | `Ctrl+O` | Load any supported Group 1 tabular dataset |
| <img class="tg-icon" src="../treegov/gui/resources/icons/new-model.svg" width="16" height="16" alt=""/> | **New Tree** | `Ctrl+N` | Launch the 5-step wizard to train a new tree tab in the current project |
| <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **Export > Model (XML/JSON)** | — | Export complete `<TreeGovModel>` XML or structured JSON model artifact |
| <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **Export > Tree (HTML5)** | — | Export self-contained, script-free HTML5 model report |
| <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **Export > Gains Table (CSV/TSV)** | — | Export active 9-column Gains table |
| <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **Export > Gains Chart (PNG/SVG)** | — | Export 5-chart executive MRM diagnostic panel |
| <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **Export > Risk Table** | — | Export Misclassification Matrix and OOS/CV/OOT Stability diagnostics |
| <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **Export > Rules (SQL/Python/Decision)** | — | Export governed production rules in selected format |
| <img class="tg-icon" src="../treegov/gui/resources/icons/export.svg" width="16" height="16" alt=""/> | **Export > Summary (Markdown/HTML)** | — | Export 4-section MRM model record |
| — | **Revert to Saved** | — | Reload the last saved `.tgproj` state, discarding unsaved edits |
| — | **Close Project** | — | Close the active project, auxiliary windows, and reset the workspace |
| — | **Exit** | `Ctrl+Q` | Exit TreeGov safely |

### Menu 2: Edit

| Icon | Menu Item | Shortcut | Function |
|---|---|---|---|
| <img class="tg-icon" src="../treegov/gui/resources/icons/undo.svg" width="16" height="16" alt=""/> | **Undo** | `Ctrl+Z` | Revert the last structural edit, pruning step, or tree rename |
| <img class="tg-icon" src="../treegov/gui/resources/icons/redo.svg" width="16" height="16" alt=""/> | **Redo** | `Ctrl+Y` | Reapply the last undone structural edit, pruning step, or rename |
| <img class="tg-icon" src="../treegov/gui/resources/icons/copy-tsv.svg" width="16" height="16" alt=""/> | **Copy** | `Ctrl+C` | Copy focused table contents as formula-safe TSV |
| — | **Copy Tree Image** | `Ctrl+Shift+C` | Render and copy the active tree canvas as a PNG image |
| <img class="tg-icon" src="../treegov/gui/resources/icons/find-node.svg" width="16" height="16" alt=""/> | **Find Node** | `Ctrl+F` | Open the inline node-search bar on the tree canvas |
| <img class="tg-icon" src="../treegov/gui/resources/icons/select-terminals.svg" width="16" height="16" alt=""/> | **Select Terminal Nodes > All Terminal Nodes** | `Ctrl+Shift+T` | Select every terminal leaf in the active tree |
| — | **Select Terminal Nodes > Rule-Based / Top-N** | `Ctrl+Shift+R` | Filter terminal leaves by PD, population size, or predicted class |
| — | **Clear Selection** | `Esc` | Clear active node selection on canvas and Tree Map |

### Menu 3: View

| Icon | Menu Item | Shortcut | Function |
|---|---|---|---|
| <img class="tg-icon" src="../treegov/gui/resources/icons/node-both.svg" width="16" height="16" alt=""/> | **Node > Table Only / Chart Only / Table & Chart** | — | Switch node card layout between table only, bar chart only, or both |
| <img class="tg-icon" src="../treegov/gui/resources/icons/sample-train.svg" width="16" height="16" alt=""/> | **Sample > Training / Testing (OOS) / Out-of-Time (OOT)** | — | Switch evaluated cohort across all panels (Testing/OOT enable Read-only lock) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/orient-td.svg" width="16" height="16" alt=""/> | **Orientation > Top-Down / Left-to-Right / Right-to-Left** | — | Rotate tree layout direction on canvas and Tree Map |
| <img class="tg-icon" src="../treegov/gui/resources/icons/zoom-in.svg" width="16" height="16" alt=""/> | **Zoom > Zoom in** | `Ctrl++`, `Ctrl+=` | Step canvas magnification upward |
| <img class="tg-icon" src="../treegov/gui/resources/icons/zoom-out.svg" width="16" height="16" alt=""/> | **Zoom > Zoom out** | `Ctrl+-` | Step canvas magnification downward |
| <img class="tg-icon" src="../treegov/gui/resources/icons/zoom-fit.svg" width="16" height="16" alt=""/> | **Zoom > Fit** | `Ctrl+0` | Scale entire tree to fit the visible canvas viewport |
| — | **Zoom > 100%** | `Ctrl+1` | Reset canvas magnification to exact `100%` |
| <img class="tg-icon" src="../treegov/gui/resources/icons/dock-left.svg" width="16" height="16" alt=""/> | **Panels > Project & Map** | `F7` | Show or hide the left Project Explorer & Tree Map dock |
| <img class="tg-icon" src="../treegov/gui/resources/icons/dock-right.svg" width="16" height="16" alt=""/> | **Panels > Inspector & Governance HUD** | `F8` | Show or hide the right Inspector & Governance HUD dock |
| — | **Panels > Reset Layout** | — | Restore default dock sizes and workspace proportions |
| — | **Format Active View** | — | Configure Gains view (Nodes vs. Percentiles, `Hold Training Order`) |
| — | **Theme > Light / Dark** | — | Switch WCAG 2.1 AA visual theme live across all windows |
| — | **Language > English / Español** | — | Switch interface language instantaneously across all controls |

### Menu 4: Tree

| Icon | Menu Item | Shortcut | Function |
|---|---|---|---|
| <img class="tg-icon" src="../treegov/gui/resources/icons/new-model.svg" width="16" height="16" alt=""/> | **New Tree** | `Ctrl+N` | Create and train a new tree tab via the 5-step wizard |
| <img class="tg-icon" src="../treegov/gui/resources/icons/define-variable.svg" width="16" height="16" alt=""/> | **Define Variable** | `Ctrl+Shift+V` | Open multi-variable profiling, measurement level, and intervals editor |
| <img class="tg-icon" src="../treegov/gui/resources/icons/define-split.svg" width="16" height="16" alt=""/> | **Advanced Options** | `Ctrl+Shift+A` | Open dynamic engine options (stopping rules, parameters, pruning, priors, costs) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/train.svg" width="16" height="16" alt=""/> | **Train** | `F5` | Launch the 5-step modeling wizard for the active tree |
| <img class="tg-icon" src="../treegov/gui/resources/icons/evaluate-oos.svg" width="16" height="16" alt=""/> | **Univariate Screening Study** | — | Open the standalone Massive Univariate Screening Studio |
| <img class="tg-icon" src="../treegov/gui/resources/icons/prune.svg" width="16" height="16" alt=""/> | **Prune Tree** | `Ctrl+Shift+P` | Open CCP sequence, manual subtree pruning, 1-SE auto-prune, and $T_0$ restore |
| <img class="tg-icon" src="../treegov/gui/resources/icons/prune.svg" width="16" height="16" alt=""/> | **Grow Tree and Prune (1-SE)** | — | Run automated Breiman $m$-SE pruning directly on the active tree |
| — | **Grow Tree One Level / Remove Tree One Level** | — | Expand all eligible leaves by one level or collapse the deepest level |
| — | **Grow Branch / Remove Branch** | — | Grow an optimal subtree from a leaf or collapse an internal node |
| — | **Select Predictor / Select Surrogate** | — | Choose a ranked alternative predictor or promote a C&RT surrogate |
| — | **Define Split** | — | Manually define continuous, ordinal, or nominal split boundaries |
| <img class="tg-icon" src="../treegov/gui/resources/icons/move-one-left.svg" width="16" height="16" alt=""/> <img class="tg-icon" src="../treegov/gui/resources/icons/move-one-right.svg" width="16" height="16" alt=""/> | **Move Node Left / Move Node Right** | — | Visually reorder sibling categorical/binned branches (routing-invariant) |

### Menu 5: Validation & MRM *(labeled Analysis in `RESEARCH` mode)*

| Icon | Menu Item | Shortcut | Function |
|---|---|---|---|
| <img class="tg-icon" src="../treegov/gui/resources/icons/evaluate-oos.svg" width="16" height="16" alt=""/> | **Evaluate Out-of-Sample (OOS)** | `Ctrl+Shift+E` | Compute holdout or K-Fold CV discrimination and calibration diagnostics |
| — | **View Cross-Validation (CV)** | — | Open fold-level and aggregate K-Fold CV metrics in Validation & Stability |
| <img class="tg-icon" src="../treegov/gui/resources/icons/load-oot.svg" width="16" height="16" alt=""/> | **Load Out-of-Time Cohort (OOT)** *(`RESEARCH`: Out-of-Time Evaluation)* | — | Load a Group 1 temporal cohort and compute OOT performance, PSI, CSI, and Gini Drop |
| — | **Batch Scoring** *(`RESEARCH`: Batch Prediction)* | — | Open chunked atomic batch scoring to `.csv` or `.parquet` |
| — | **Champion-Challenger Comparison** *(`RESEARCH`: Model Comparison)* | — | Open non-modal Champion-Challenger benchmark ($\Delta = \text{Challenger} - \text{Champion}$) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/gov-banking.svg" width="16" height="16" alt=""/> | **Expected Credit Loss (IFRS 9 / ECL)** | — | Open single-period IFRS 9 ECL calculator (strictly gated to `BANKING` mode) |
| <img class="tg-icon" src="../treegov/gui/resources/icons/audit-shield.svg" width="16" height="16" alt=""/> | **View Audit Trail** *(`RESEARCH`: Edit History (Manual Edits))* | `Ctrl+Shift+M` | Open non-modal 6-column manual-override audit trail |

### Menu 6: Window

| Menu Item | Shortcut | Function |
|---|---|---|
| **Close This Tab** | `Ctrl+W` | Close the currently active tree tab |
| **Close All Except This** | — | Close all open tree tabs except the active one |
| **Close Only Univariate Trees [U]** | — | Close all promoted univariate tabs while keeping multivariate trees |
| **Close All Project Trees** | — | Close every tree tab while retaining the loaded dataset reference |
| **Next Tree** | `Ctrl+Tab` | Activate the next tree tab in the central workspace |
| **Previous Tree** | `Ctrl+Shift+Tab` | Activate the previous tree tab in the central workspace |
| **Reset Layout** | — | Restore default dock sizes and visibility |
| **`1. <Tree Name>` … `N. <Tree Name>`** | — | Dynamic direct switcher listing every open tree in the project |

### Menu 7: Help

| Menu Item | Shortcut | Function |
|---|---|---|
| **User Manual** | `Shift+F1` | Open this embedded offline bilingual User Manual viewer with live search, TOC sidebar, and portable HTML5 browser export |
| **Keyboard Shortcuts Reference** | `F1` | Display the complete grouped Keyboard Shortcuts Reference dialog |
| **Governance Modes Guide** | — | Display `BANKING` vs. `RESEARCH` governance, PD floor, and audit guide |
| **Node Colors Guide** | — | Display visual legend of `BANKING` relative-risk header bands ($r_0$) and `RESEARCH` neutral headers |
| **Academic & Regulatory References** | — | Searchable institutional bibliography (`26` peer-reviewed papers + `4` regulatory standards) with clickable links |
| **About TreeGov** | — | Display version, Apache 2.0 license, authorship, and repository details |

### Additional Workspace Navigation Shortcuts

| Shortcut | Action |
|---|---|
| `Alt+1` | Switch to **Tree** sub-view |
| `Alt+2` | Switch to **Summary** sub-view |
| `Alt+3` | Switch to **Gains & Risks** sub-view |
| `Alt+4` | Switch to **Rules** sub-view |
| `Alt+5` | Switch to **Data Viewer** sub-view |
| `F6` | Cycle keyboard focus across Project Explorer, Central Workspace, Inspector HUD, and Menu Bar |
| `F7` / `F8` | Toggle Left Dock (Project & Map) / Right Dock (Inspector & Governance HUD) |
| `F2` | Rename the highlighted tree inline inside the Project Explorer |

---

## 13. Local MCP Server (`treegov-mcp`, 45 Tools) & Institutional AI Governance

TreeGov bundles a headless local **Model Context Protocol (MCP)** server (`treegov-mcp`) exposing **45 synchronized analytical tools** over local `stdio` transport — zero GUI dependencies, zero telemetry, and zero outbound network traffic from the server process.

### Workspace Confinement & File-Integrity Guards

- **Directory Confinement (`TREEGOV_MCP_ROOT`):** Every file-reading and file-writing MCP tool (`load_dataset`, `load_oot`, `score_batch`, `calculate_ecl`, `compare_champion_challenger`, `export_univariate_features`, `export_model_json`, `export_model_xml`) strictly resolves and confines all paths inside **`TREEGOV_MCP_ROOT`** (defaulting to the server's current working directory). Path traversal outside `TREEGOV_MCP_ROOT`, symbolic escapes, and null bytes (`\x00`) are rejected immediately.
- **Authorized File Extensions:** Read tools strictly accept the **7 Group 1 tabular formats** (`.csv`, `.csv.gz`, `.tsv`, `.txt`, `.xlsx`, `.parquet`, `.feather`). Batch scoring outputs accept `.csv` or `.parquet`; univariate exports accept `.csv`, `.parquet`, and `.sql`; structured model exports accept `.json` or `.xml`. Unsupported extensions (`.xls`, `.py`, etc.) are rejected explicitly.
- **Atomic & Anti-Overwrite Writes:** File exports write via temporary staging files and refuse to overwrite existing target files or input files in place unless explicitly permitted.
- **Compact Payloads & Strict Schemas:** Session responses strip raw multi-megabyte index arrays (`train_idx`, `test_idx`, `cv_folds`) in favor of compact counts (`n_train`, `n_test`, `n_cv_folds`) so 500,000+ row portfolios fit cleanly inside AI context windows; integer arguments reject boolean coercion (`StrictInt`), and JSON responses enforce finite numbers (`allow_nan=False`).

### Configuration for Claude Desktop (`claude_desktop_config.json`)

Edit the Claude Desktop configuration file:
- **Windows:** `%APPDATA%\Claude\claude_desktop_config.json`
- **macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`

Add the `treegov` server entry inside `mcpServers`:

```json
{
  "mcpServers": {
    "treegov": {
      "command": "treegov-mcp",
      "args": [],
      "env": {
        "TREEGOV_MCP_ROOT": "/path/to/your/workspace",
        "PYTHONUTF8": "1"
      }
    }
  }
}
```

- **Windows Virtual Environment Note:** If `treegov` is installed inside a dedicated virtual environment rather than global `PATH`, point `"command"` to the full path of the `treegov-mcp` launcher inside your environment's `Scripts` folder (for example, `"C:\\path\\to\\venv\\Scripts\\treegov-mcp"`) and set `"TREEGOV_MCP_ROOT"` to your authorized data folder (e.g., `"C:\\path\\to\\workspace"`).
- **Restart Required:** Save `claude_desktop_config.json` and fully restart Claude Desktop so the 45 TreeGov tools appear in the connector list.

### Configuration for Claude Code (`claude mcp add`)

Register `treegov-mcp` directly from your terminal using the Claude Code CLI:

```bash
claude mcp add --transport stdio --env TREEGOV_MCP_ROOT=/path/to/your/workspace --env PYTHONUTF8=1 treegov -- treegov-mcp
```

On Windows PowerShell with a virtual environment:

```powershell
claude mcp add --transport stdio --env TREEGOV_MCP_ROOT=C:\path\to\workspace --env PYTHONUTF8=1 treegov -- C:\path\to\venv\Scripts\treegov-mcp
```

Verify that the local server is connected and healthy:

```bash
claude mcp list
```

### Configuration for Antigravity (`mcp_config.json`)

Add the following entry to your Antigravity `mcp_config.json` file (adjusting the workspace path and launcher path to your environment):

```json
{
  "mcpServers": {
    "treegov": {
      "command": "treegov-mcp",
      "args": [],
      "env": {
        "TREEGOV_MCP_ROOT": "/path/to/your/workspace",
        "PYTHONUTF8": "1"
      }
    }
  }
}
```

*(On Windows with a virtual environment, point `"command"` to the full path of the `treegov-mcp` launcher inside your environment's `Scripts` directory and set `"TREEGOV_MCP_ROOT"` to your data folder, such as `"C:\\path\\to\\workspace"`.)*

### Configuration for OpenCode (`opencode mcp add` / `opencode.json`)

Register `treegov-mcp` directly from the OpenCode CLI:

```bash
opencode mcp add treegov -- treegov-mcp
```

Or declare it explicitly in `opencode.json` with `TREEGOV_MCP_ROOT` locked to your working folder:

```json
{
  "mcp": {
    "treegov": {
      "type": "local",
      "command": ["treegov-mcp"],
      "environment": {
        "TREEGOV_MCP_ROOT": "/path/to/your/workspace",
        "PYTHONUTF8": "1"
      }
    }
  }
}
```

> **Warning — Institutional Technology & Information Security Policy Notice.**
>
> - While `treegov-mcp` runs **100% locally over `stdio`** with zero telemetry and confines all file access strictly inside `TREEGOV_MCP_ROOT`, **every JSON response returned to Claude Desktop, Claude Code, Antigravity, OpenCode, or any other MCP client enters the context window of the AI model configured in that client** — including column names, aggregate metrics, decision rules, and any rows returned by `get_data_preview` or `get_node_cases`.
> - Consequently, in regulated banking institutions, enabling MCP AI-agent integrations — and determining whether a corporately approved enterprise plan or a local/on-premise model is authorized for real portfolio data — **depends strictly on each institution's Technology and Information Security policies** and formal internal approval controls.
> - **Offline Guarantee:** Banking analysts who must keep all portfolio data strictly isolated from any AI model should use the **Desktop Workbench (`treegov-gui`)** or **Python `Session` API**, both of which execute **100% locally and offline** and never require an MCP client or AI model.

### Multi-Portfolio Workflows via `reset_session()`

A running `treegov-mcp` server holds one thread-safe analytical `Session` serialized by an `RLock`. Whenever you switch from one portfolio or dataset to another inside the same conversation, invoke **`reset_session()`** first to return cleanly to `FlowState.EMPTY` and clear all cached datasets, partitions, trained trees, OOT cohorts, overrides, and univariate studies before calling `load_dataset(...)` on the next dataset.

### Complete Catalog of All 45 MCP Tools (8 Categories)

#### 1. Discovery & Lifecycle (6 Tools)
| Tool | Purpose |
|---|---|
| `list_engines` | Return JSON descriptors, capabilities, and v1.0 session-supported target types for all registered white-box engines |
| `get_session_state` | Return current `FlowState`, governance summary, and compact partition counts (`n_train`, `n_test`, `n_cv_folds`) |
| `reset_session` | Reset session completely to `FlowState.EMPTY`, clearing the dataset and every modeling/validation cache |
| `reset_to_data_loaded` | Reset specification, partition, and trained model while keeping the current dataset cached in memory |
| `load_dataset` | Load a local Group 1 tabular dataset inside `TREEGOV_MCP_ROOT` |
| `get_data_preview` | Return a bounded JSON-native preview of rows and columns from the loaded dataset |

#### 2. Profiling & Setup (6 Tools)
| Tool | Purpose |
|---|---|
| `describe_dataset` | Profile column names and inferred measurement types for the loaded dataset |
| `describe_all_variables` | Return complete read-only profiling metadata (valid/missing counts, distinct values, min/max) for every column |
| `describe_target` | Inspect class distribution, cardinality, and default event class for a candidate target column |
| `describe_weight_column` | Validate a candidate sample-weight column for strict positivity and missing values |
| `describe_population_column` | Inspect unique values and counts for a candidate population-filter column |
| `fix_spec` | Lock target, event class, class labels, predictors, measurement levels, intervals, weights, and population filter |

#### 3. Partitioning, Training & Pruning (6 Tools)
| Tool | Purpose |
|---|---|
| `partition` | Create count- or weight-stratified Holdout, Stratified K-Fold CV, or Exploratory (`scheme="none"`) partition |
| `train` | Train a white-box tree (`CHAID`, `CHAID_EXHAUSTIVE`, `CRT`, `QUEST`) with governance, costs, priors, and stopping rules |
| `grow_and_prune` | Grow a maximal tree and automatically select the optimal subtree using Breiman's $m$-SE rule (1-SE default) |
| `get_prune_sequence` | Return the Cost-Complexity Pruning sequence ($\alpha$, terminal leaves, resubstitution risk) |
| `prune` | Apply cost-complexity pruning at a specified $\alpha$ threshold (or restore $T_0$) |
| `get_summary` | Return the structured 4-section MRM model summary record for the active session |

#### 4. Interactive Node Editing (5 Tools)
| Tool | Purpose |
|---|---|
| `list_node_candidates` | Rank eligible candidate predictors, observed node statistics, and persistent surrogates at a node |
| `grow_node` | Execute `grow_one_level`, `grow_branch`, `remove_branch`, or `remove_one_level` with MRM justification |
| `edit_node_split` | Apply `select_predictor`, `select_surrogate`, or manual `define_split` (continuous, ordinal, or nominal) |
| `reorder_node_children` | Swap a categorical or binned child node with its left or right sibling (routing-invariant) |
| `intervene_node` | Execute audited node intervention (`prune_branch`, `revert_override`, or `redo_override`) |

#### 5. Validation, Diagnostics & Cases (8 Tools)
| Tool | Purpose |
|---|---|
| `evaluate_oos` | Compute Holdout OOS or K-Fold CV discrimination and calibration metrics with configurable `unseen_policy` |
| `get_cv_report` | Return fold-level and aggregate K-Fold cross-validation metrics when CV was run |
| `load_oot` | Load a Group 1 Out-of-Time cohort (ignoring unreferenced extra columns, allowing sequential cohort reloads) |
| `evaluate_oot` | Compute OOT discrimination, calibration, PSI, CSI, and Gini Drop stability diagnostics |
| `get_oos_oot_report` | Return the combined flat OOS/OOT validation and stability report |
| `get_gains_table` | Return the Gains table by terminal leaf or percentile bucket with optional `hold_training_order` |
| `get_classification_matrix` | Return the $K \times K$ Misclassification Matrix, Risk Estimate, Standard Error, and Accuracy |
| `get_node_cases` | Return paginated raw dataset rows routed into one node or a set of disjoint nodes |

#### 6. Production Rules & Model Exports (6 Tools)
| Tool | Purpose |
|---|---|
| `get_rules` | Return governed decision rules in any of the 6 formats for the full tree or a selected subtree |
| `export_sql` | Export production ANSI SQL (`CASE WHEN`, `COALESCE` imputation, `unseen_policy`, Governance Audit Block) |
| `export_python` | Export dependency-free pure-Python scoring code with embedded imputation and governance metadata |
| `export_markdown` | Export human-readable Markdown rule documentation for validation packs |
| `export_model_json` | Export complete structured JSON model artifact (nodes, rules, imputations, governance stamp) |
| `export_model_xml` | Export complete `<TreeGovModel>` XML model artifact with governance metadata |

#### 7. Massive Univariate Screening (5 Tools)
| Tool | Purpose |
|---|---|
| `run_univariate_study` | Run an autonomous project-level univariate screening study directly from `FlowState.DATA_LOADED` |
| `get_univariate_trees` | Fit governed univariate trees across Holdout, leak-free K-Fold CV, or Exploratory schemes |
| `get_univariate_bins_table` | Return the consolidated per-leaf univariate bins table (`PD`, `logit`, counts, split rules) across selected predictors |
| `get_univariate_rules_bundle` | Return a consolidated multi-predictor rule bundle in SQL, Python, Decision, or Markdown format |
| `export_univariate_features` | Export training-fitted columns (prefixes `pd`, `node`, `bin`, `logit_pd`) to CSV/Parquet plus optional ANSI SQL |

#### 8. Scoring, Comparison & IFRS 9 ECL (3 Tools)
| Tool | Purpose |
|---|---|
| `score_batch` | Stream-score any Group 1 tabular file in chunks and write atomic `.csv` or `.parquet` output |
| `compare_champion_challenger` | Compare Champion vs. Challenger over a Group 1 evaluation file ($\Delta = \text{Challenger} - \text{Champion}$) |
| `calculate_ecl` | Calculate single-period IFRS 9 staged ECL on a Group 1 portfolio file (strictly `BANKING` mode only) |

---

## 14. Glossary of Acronyms

| Acronym | Full Term | Operational Meaning in TreeGov |
|---|---|---|
| **PD** | Probability of Default | Segment-level estimated event probability (smoothed and floored in `BANKING`; raw empirical rate in `RESEARCH`) |
| **LGD** | Loss Given Default | Percentage of exposure expected to be lost upon default (input to simplified IFRS 9 ECL) |
| **EAD** | Exposure at Default | Monetary exposure subject to credit loss at default (input to simplified IFRS 9 ECL) |
| **ECL** | Expected Credit Loss | Single-period IFRS 9 analytical reference provision ($\text{PD} \times \text{LGD} \times \text{EAD} \times d$) |
| **EIR** | Effective Interest Rate | Optional annual discount rate applied as $d = 1 / (1 + \text{EIR})$ in single-period ECL |
| **MRM** | Model Risk Management | Institutional governance discipline for model soundness, validation, monitoring, and auditability |
| **IRB** | Internal Ratings-Based | Basel credit-risk capital framework under which non-sovereign PD floors apply (CRE 32.4) |
| **TTC** | Through-the-Cycle | Long-run cycle-neutral PD calibration standard (maintained by the institution outside TreeGov) |
| **PIT** | Point-in-Time | Current-cycle accounting PD reflecting prevailing economic conditions (e.g., IFRS 9 `pd_current`) |
| **OOS** | Out-of-Sample | Held-out test partition used for independent discrimination and calibration evaluation |
| **OOT** | Out-of-Time | External temporal validation cohort used for forward performance and drift monitoring |
| **CV** | Cross-Validation | Stratified $K$-Fold out-of-fold validation with leak-free per-fold training imputation |
| **PSI** | Population Stability Index | Leaf-distribution shift metric between Training and OOT (industry conventions: `< 0.10` / `0.10–0.25` / `> 0.25`) |
| **CSI** | Characteristic Stability Index | Per-predictor distribution shift metric between Training and OOT |
| **ROC** | Receiver Operating Characteristic | Curve plotting True Positive Rate against False Positive Rate across descending score thresholds |
| **AUC** | Area Under the ROC Curve | Rank-ordering discrimination metric (Wilcoxon-Mann-Whitney for binary; Hand & Till pairwise OvO $M$ for $K > 2$) |
| **KS** | Kolmogorov-Smirnov Statistic | Maximum separation between cumulative event and non-event distributions (worst-case pairwise symmetrized for $K > 2$) |
| **Gini** | Gini Coefficient | Linear rescaling of AUC ($\text{Gini} = 2 \cdot \text{AUC} - 1$) widely used in credit-risk discrimination reporting |
| **PR-AUC** | Precision-Recall Area Under Curve | Stepped Average Precision (micro-average pooled across $N \cdot K$ pairs for $K > 2$) |
| **Brier** | Brier Score | Proper scoring rule measuring mean squared probability error (with factor $\frac{1}{2}$ for $K > 2$) |
| **HL** | Hosmer-Lemeshow Test | Binary-only external calibration goodness-of-fit $\chi^2$ test with tie-preserving groups (`None` for $K > 2$) |
| **WOE** | Weight of Evidence | Log-odds deviation from sample base rate; deliberately excluded in favor of segment-estimated `pd` / `logit_pd` features |
| **IV** | Information Value | Univariate separation sum derived from `WOE`; deliberately excluded in TreeGov |
| **CCP** | Cost-Complexity Pruning | Breiman nested weakest-link subtree sequence minimizing $R_\alpha(T) = R(T) + \alpha \lvert \tilde{T} \rvert$ |
| **1-SE** | One-Standard-Error Rule | Breiman parsimony rule choosing the smallest subtree within $1$ SE of minimum validation risk |
| **QDA** | Quadratic Discriminant Analysis | Stage-2 continuous split-point estimator used by QUEST for binary targets via Citardauq's formula |
| **MCP** | Model Context Protocol | Local `stdio` tool-calling protocol exposed by `treegov-mcp` (45 analytical tools) |

---

## 15. Academic Bibliography & Regulatory Framework (`26 + 4`)

Every statistical formula, numerical routine, validation diagnostic, and governance safeguard in TreeGov is traced directly to its primary peer-reviewed publication (`26` academic references) or prudential supervisory standard (`4` regulatory frameworks), matching `docs/methodology.md` and **Help > Academic & Regulatory References** inside the Desktop Workbench.

### Academic References (26 Peer-Reviewed Sources)

#### Tree Induction Algorithms — CHAID, Exhaustive CHAID & QUEST (10)
1. **Agresti, A. (2013).** *Categorical Data Analysis* (3rd ed.), §3.2.1. Wiley. [Wiley](https://www.wiley.com/en-us/Categorical+Data+Analysis%2C+3rd+Edition-p-9780470463635)
2. **Biggs, D., de Ville, B., & Suen, E. (1991).** *A Method of Choosing Multiway Partitions for Classification and Decision Trees*. Journal of Applied Statistics 18(1), 49–62. [doi:10.1080/02664769100000005](https://doi.org/10.1080/02664769100000005)
3. **Brown, M. B., & Forsythe, A. B. (1974).** *Robust Tests for the Equality of Variances*. Journal of the American Statistical Association 69(346), 364–367. [doi:10.1080/01621459.1974.10482955](https://doi.org/10.1080/01621459.1974.10482955)
4. **Cochran, W. G. (1954).** *Some Methods for Strengthening the Common Chi-2 Tests*. Biometrics 10(4), 417–451. [doi:10.2307/3001616](https://doi.org/10.2307/3001616)
5. **Fisher, R. A. (1925).** *Statistical Methods for Research Workers*. Oliver & Boyd, Edinburgh (1992 Springer reprint in *Breakthroughs in Statistics*, Vol. II). [doi:10.1007/978-1-4612-4380-9_6](https://doi.org/10.1007/978-1-4612-4380-9_6)
6. **Kass, G. V. (1980).** *An Exploratory Technique for Investigating Large Quantities of Categorical Data*. Journal of the Royal Statistical Society C (Applied Statistics) 29(2), 119–127. [doi:10.2307/2986296](https://doi.org/10.2307/2986296)
7. **Levene, H. (1960).** *Robust tests for equality of variances*. In *Contributions to Probability and Statistics*, Stanford University Press, 278–292. [Stanford University Press](https://www.sup.org/books/title/?id=2716)
8. **Loh, W.-Y., & Shih, Y.-S. (1997).** *Split Selection Methods for Classification Trees*. Statistica Sinica 7(4), 815–840. [Statistica Sinica](https://www.statistica.sinica.edu.tw/old/v7n4/loh7412.htm)
9. **Pearson, K. (1900).** *On the criterion that a given system of deviations from the probable in the case of a correlated system of variables is such that it can be reasonably supposed to have arisen from random sampling*. Philosophical Magazine Ser. 5, 50(302), 157–175. [doi:10.1080/14786440009463897](https://doi.org/10.1080/14786440009463897)
10. **Press, W. H., Teukolsky, S. A., Vetterling, W. T., & Flannery, B. P. (2007).** *Numerical Recipes: The Art of Scientific Computing* (3rd ed.), §5.6. Cambridge University Press. [Numerical Recipes](https://numerical.recipes/)

#### C&RT, Pruning, Surrogates & Numerical Variance Stability (2)
11. **Breiman, L., Friedman, J. H., Olshen, R. A., & Stone, C. J. (1984).** *Classification and Regression Trees*. Wadsworth / Chapman & Hall/CRC. [doi:10.1201/9781315139470](https://doi.org/10.1201/9781315139470)
12. **Chan, T. F., Golub, G. H., & LeVeque, R. J. (1983).** *Algorithms for Computing the Sample Variance: Analysis and Recommendations*. The American Statistician 37(3), 242–247. [doi:10.1080/00031305.1983.10483115](https://doi.org/10.1080/00031305.1983.10483115)

#### Calibration & Discrimination Metrics (9)
13. **Brier, G. W. (1950).** *Verification of forecasts expressed in terms of probability*. Monthly Weather Review 78(1), 1–3. [doi:10.1175/1520-0493(1950)078<0001:VOFEIT>2.0.CO;2](https://doi.org/10.1175/1520-0493(1950)078%3C0001:VOFEIT%3E2.0.CO;2)
14. **Davis, J., & Goadrich, M. (2006).** *The relationship between Precision-Recall and ROC curves*. Proceedings of the 23rd International Conference on Machine Learning (ICML), 233–240. [doi:10.1145/1143844.1143874](https://doi.org/10.1145/1143844.1143874)
15. **Fagerland, M. W., Hosmer, D. W., & Bofin, A. M. (2012).** *Multinomial goodness-of-fit tests for logistic regression models*. Statistics in Medicine 31(30), 4238–4253. [doi:10.1002/sim.5348](https://doi.org/10.1002/sim.5348)
16. **Hand, D. J., & Till, R. J. (2001).** *A simple generalisation of the area under the ROC curve for multiple class classification problems*. Machine Learning 45(2), 171–186. [doi:10.1023/A:1010920819831](https://doi.org/10.1023/A:1010920819831)
17. **Hanley, J. A., & McNeil, B. J. (1982).** *The meaning and use of the area under a receiver operating characteristic (ROC) curve*. Radiology 143(1), 29–36. [doi:10.1148/radiology.143.1.7063747](https://doi.org/10.1148/radiology.143.1.7063747)
18. **Hosmer, D. W., & Lemeshow, S. (1980).** *A goodness-of-fit test for the multiple logistic regression model*. Communications in Statistics — Theory and Methods 9(10), 1043–1069. [doi:10.1080/03610928008827941](https://doi.org/10.1080/03610928008827941)
19. **Hosmer, D. W., Lemeshow, S., & Sturdivant, R. X. (2013).** *Applied Logistic Regression* (3rd ed.). Wiley. [doi:10.1002/9781118548387](https://doi.org/10.1002/9781118548387)
20. **Jeffreys, H. (1946).** *An invariant form for the prior probability in estimation problems*. Proceedings of the Royal Society of London A 186(1007), 453–461. [doi:10.1098/rspa.1946.0056](https://doi.org/10.1098/rspa.1946.0056)
21. **Massey, F. J. (1951).** *The Kolmogorov-Smirnov Test for Goodness of Fit*. Journal of the American Statistical Association 46(253), 68–78. [doi:10.1080/01621459.1951.10500769](https://doi.org/10.1080/01621459.1951.10500769)

#### Stability, Cross-Validation, Stratification & Weighted Sampling (5)
22. **Graham, R. L. (1969).** *Bounds on Multiprocessing Timing Anomalies*. SIAM Journal on Applied Mathematics 17(2), 416–429. [doi:10.1137/0117039](https://doi.org/10.1137/0117039)
23. **Heeringa, S. G., West, B. T., & Berglund, P. A. (2010).** *Applied Survey Data Analysis*. Chapman & Hall/CRC. [doi:10.1201/9781420080674](https://doi.org/10.1201/9781420080674)
24. **Kish, L. (1965).** *Survey Sampling*. Wiley. [Wiley](https://www.wiley.com/en-us/Survey+Sampling-p-9780471109495)
25. **Kohavi, R. (1995).** *A study of cross-validation and bootstrap for accuracy estimation and model selection*. Proceedings of the 14th International Joint Conference on Artificial Intelligence (IJCAI), 1137–1143. [IJCAI](https://www.ijcai.org/Proceedings/95-2/Papers/016.pdf)
26. **Siddiqi, N. (2006).** *Credit Risk Scorecards: Developing and Implementing Intelligent Credit Scoring*. Wiley. [doi:10.1002/9781119201731](https://doi.org/10.1002/9781119201731)

### Regulatory Frameworks (4 Supervisory Standards)

1. **Federal Reserve SR 11-7 / OCC 2011-12** — *Supervisory Guidance on Model Risk Management* (Board of Governors of the Federal Reserve System / OCC, 2011). Supports conceptual soundness, white-box mathematical auditability, independent OOS/OOT outcomes analysis, ongoing stability monitoring, deterministic SHA-256 configuration fingerprinting, and manual-override audit trails. [Official Source](https://www.federalreserve.gov/supervisionreg/srletters/sr1107.htm)
2. **BCBS CRE 32.4** — *Basel Framework CRE32: IRB Approach — Risk Components* (Basel Committee on Banking Supervision, 2019). Anchors TreeGov's default non-sovereign prudential PD floor of $\ge 0.05\%$ (5 bps) for corporate, bank, and retail segments in `BANKING` mode. [Official Source](https://www.bis.org/basel_framework/chapter/CRE/32.htm)
3. **EBA/GL/2017/16** — *Guidelines on PD Estimation, LGD Estimation and the Treatment of Defaulted Exposures* (European Banking Authority, 2017). Anchors TreeGov's transparent calibration diagnostics, anti-leakage training imputation, and human-judgment override documentation. [Official Source](https://www.eba.europa.eu/regulation-and-policy/model-validation/guidelines-on-pd-lgd-estimation-and-treatment-of-defaulted-assets)
4. **IFRS 9** — *IFRS 9 Financial Instruments (§5.5 / Appendix A)* (IFRS Foundation / IASB, 2014). Anchors TreeGov's simplified single-period, single-scenario Expected Credit Loss analytical reference calculator ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$, deterministic Staging 1/2/3, EIR discounting, and Stage 3 $\text{PD} = 1.0$) strictly gated to `BANKING` mode and explicitly scoped to complement — never replace — institutional corporate ECL engines. [Official Source](https://www.ifrs.org/issued-standards/list-of-standards/ifrs-9-financial-instruments/)

---

*For complete white-box mathematical proofs and extended derivations, see [docs/methodology.md](methodology.md). For complete Python `Session` and MCP parameter signatures, see [docs/api.md](api.md).*
