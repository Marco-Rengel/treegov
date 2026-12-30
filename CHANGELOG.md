# Changelog

All notable changes to **TreeGov — Risk Segmentation Workbench** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [1.0.0rc13] — 2026-12-30 (Independent Pre-v1.0.0 Audit Remediation `DEC-91A/B/C`: Mathematical Invariants, Security Hardening, Documentation Alignment & RAE Polish)

> Release candidate **`1.0.0rc13`** in `pyproject.toml` and `treegov/__init__.py` (`1,008/1,008` passing tests across `52` suites, `45 == 45` MCP tools, `47` exact icon SVGs, `EN=1,643 == ES=1,643`). Closes **24/25** findings from the Rectified Independent Pre-v1.0.0 Audit (`DEC-91A`, `DEC-91B`, `DEC-91C`), with `AUD-07` deferred to `v1.1` and `AUD-12` (part 1) & `AUD-19` (part 2) closed by accepted management response. Next milestone: PyPI `v1.0.0rc13` → `v1.0.0` Stable.

- **Mathematical, Statistical & Lifecycle Invariants (`DEC-91A` — `AUD-08..11`, `AUD-12` part 2, `AUD-13..21`):**
  - Enforced strict weight scale-invariance via Kish effective sample size $n_{\text{eff}}$ in weighted Jeffreys PD smoothing (`AUD-13`) and QUEST Stage 1 weighted nominal $\chi^2$ (`AUD-21`), exact iterative water-filling lower-bounded simplex projection for multiclass `pd_floor` with `pd_floor < 1/K` feasibility guard (`AUD-14`), and deterministic/consistent handling across core engines, pruning, stability, validation, and session lifecycles (`AUD-08..11`, `AUD-12` part 2, `AUD-15..20`).
  - Added dedicated regression suite `tests/test_pre_v1_audit_dec91.py` (17 tests, bringing total verification coverage to `1,008/1,008` across `52` suites).
- **Security & Export Hardening (`DEC-91B` — `AUD-01..06`):**
  - Hardened spreadsheet-bound CSV/TSV exports (`AUD-01`, `AUD-03`): neutralized formula payloads across column headers and cell values (including `CategoricalDtype` columns, strict negative-number validation rejecting `-1+cmd|...`, and leading-whitespace bypass protection) and escaped internal TSV delimiters (`\t`, `\r`, `\n`).
  - Sanitized control characters (`\x00`–`\x1f`, `\x7f`) in SQL and XML exporters (`AUD-02`), enforced defensive size caps `MAX_TGPROJ_BYTES` and `MAX_DECOMPRESSED_BYTES` in `.tgproj` and compressed tabular loaders (`AUD-04`), and hardened edge-case input validation (`AUD-05`, `AUD-06`).
- **Documentation Alignment, RAE Manual Polish & Release Prep (`DEC-91C` — `AUD-22..25`):**
  - Updated `docs/security_audit.md` (`AUD-22`) to `v1.0.0rc13`, replaced `_resolve_csv_path()` with `_resolve_tabular_path()`, documented all 7 Group 1 tabular input formats and `.csv`/`.parquet` batch outputs, and recorded the `DEC-91B` hardening controls.
  - Updated `docs/methodology.md` (`AUD-23`): replaced all remaining `backend_v3` references with `treegov.core` (`0` legacy references remaining) and clarified in `§6.4` and `§6.7` that TreeGov operates strictly in two official governance modes (`BANKING` and `RESEARCH`), while `"CUSTOM"` is an automatic non-regulatory audit label for intermediate API combinations.
  - Updated `docs/api.md` (`AUD-24`) to `v1.0.0rc13` and documented the 5 previously unlisted public `Session` members (`describe_target`, `describe_weight_column`, `describe_population_column`, `class_labels_dict`, `get_unpruned_tree_stats`).
  - Fixed all 18 RAE 2010 hyphenated single-word prefixes in `docs/user_manual.es.md` (`AUD-25`: `multiárbol`, `repartición`, `prepoda`, `antifugas`, `antifórmulas`, `anticiclos`, `multitramo`, `antisobrescritura`), bumped `docs/user_manual.md` and `docs/user_manual.es.md` to `v1.0.0rc13`, and synced packaged copies in `treegov/gui/resources/manual/`.
  - Replaced hardcoded `"1.0.0rc11"` version assertion in `tests/test_workbench_shell.py::test_hotfix_about_dialog_executive_card_en_es` with `treegov.__version__` and bumped package metadata, `README.md`, and `README.es.md` to `v1.0.0rc13` (`1,008/1,008` tests, `52` suites, `Dec 30, 2026` / `30 dic 2026`).

---

## [1.0.0rc12] — 2026-12-29 (PyPI Banner & Absolute Links Polish, `991/991` Test Badge Sync & Clean `setuptools` Manual Packaging)

> Release candidate **`1.0.0rc12`** in `pyproject.toml` and `treegov/__init__.py` (`991/991` passing tests, `45 == 45` MCP tools, `47` exact icon SVGs, `EN=1,643 == ES=1,643`). Next milestone: PyPI `v1.0.0rc12` → `v1.0.0` Stable.

- **Updated** `README.md` and `README.es.md` for clean PyPI project page rendering: replaced relative Light/Dark banner paths with absolute `raw.githubusercontent.com` URLs, converted all relative repository and documentation links (`LICENSE`, `README*.md`, `CHANGELOG.md`, `NOTICE.md`, `docs/...`) to absolute GitHub `blob/main` URLs (preserving same-page `#section` anchors), synced version badges and Mermaid status cards to `v1.0.0rc12`, `991/991` passing tests, `EN=1,643 == ES=1,643`, and `29 Dec 2026` / `29 dic 2026`.
- **Declared** `"treegov.gui.resources.manual"`, `"treegov.gui.resources.manual.en"`, and `"treegov.gui.resources.manual.es"` explicitly in `[tool.setuptools].packages` (`pyproject.toml`) and `tests/test_packaging.py::test_packages_declared` to eliminate the 3 `setuptools` package-discovery warnings during wheel/sdist builds.
- **Synced** version metadata to `1.0.0rc12` across `pyproject.toml`, `treegov/__init__.py`, `docs/user_manual.md`, `docs/user_manual.es.md`, and their packaged copies under `treegov/gui/resources/manual/`.

---

## [1.0.0rc11] — 2026-12-28 (Unified Tabular Reader `DEC-85`, Canonical `treegov/` Package `DEC-84`, Large-Scale Hardening `DEC-83`, MCP Audit Closure `DEC-82` & Institutional Polish)

> Release candidate **`1.0.0rc11`** in `pyproject.toml` and `treegov/__init__.py` (`989+` passing tests across `51` test files, `45 == 45` MCP tools, `47` exact icon SVGs, `EN=1,643 == ES=1,643`). Next milestone: PyPI `v1.0.0rc11` → `v1.0.0` Stable.

### Manual Viewer Polish (Active Close X, Smooth Code Boxes, Airy Synced TOC + HTML Scroll-Spy), Deep Section 9 Explanations & Clean Prefix Labels (`DEC-90`, 2026-12-29)

- **Polished** `treegov/gui/user_manual_dialog.py`, `treegov/gui/champion_challenger_dialog.py`, `treegov/gui/manual_override_dialog.py`, and `treegov/gui/resources/styles.qss`: added `Qt.WindowType.WindowSystemMenuHint` so native Windows title-bar Close (`X`) buttons stay active across all non-modal dialogs; removed the redundant toolbar `Close` button from `UserManualDialog`; wrapped in-app Qt code blocks in a smooth single-card `<table class="code-box">` derived from `PALETTES[theme]`; widened and padded the left TOC (`310px`, bold accent H2 chapters, collapsed H3 subsections by default, live Qt scroll synchronization); and added a single compact local offline `IntersectionObserver` Scroll-Spy `<script>` (zero network calls) with `.toc-active` highlighting to standalone browser HTML exports while keeping tree HTML5 portfolio reports strictly Zero-JS.
- **Expanded** Section 9 in `docs/user_manual.md`, `docs/user_manual.es.md`, and their packaged copies with in-depth explanations of all 4 Summary sections, all 9 Gains Table columns + Hold Training Order, all 5 MRM diagnostic charts (axes, reading guide, and a dedicated Cumulative Gains vs. ROC comparison), the Misclassification Matrix ($2 \times 2$ and $K \times K$), and dynamic Data Viewer filtering.
- **Replaced** all `<var>` / `<base_fp>` / `<predictor>` angle-bracket placeholders across `treegov/gui/i18n.py`, `docs/user_manual*.md` (+ packaged copies), `README*.md`, and `docs/philosophy*.md` with institutional prefix phrasing (`prefix pd_`, `prefix node_`, `prefix bin_`, `prefix logit_pd_` + concrete examples) and regenerated `22_dialog_univariate_export.png` (EN & ES).

### Portable Base64 Offline HTML Manual, Brier DOI Encoding & Code-Aligned MRM Editorial Precision (`DEC-89`, 2026-12-29)

- **Upgraded** `treegov/gui/user_manual_dialog.py` (zero inline hex colors, 100% `PALETTES[theme]`): standalone offline browser exports (`export_offline_browser_html` / `standalone=True`) now embed the TreeGov brand logo, all 28 PNG screenshots, and all inline icons as portable base64 data URIs (`data:image/png;base64,...`) with **zero `file:///` references and zero local filesystem paths**; percent-encoded `<`/`>` in link `href` attributes (fixing the Brier 1950 DOI URL across `user_manual_dialog.py`, `help_dialogs.py`, and manuals while preserving readable display text); refined edition hero badges, `.manual-brand-logo` CSS, clean HTML5 headings/tables, generous typographic rhythm (`max-width: 880px`, `line-height: 1.72`), and book-grade `@media print` pagination (`@page` A4, chapter breaks after Section 1, `break-after: avoid`, `break-inside: avoid`, `table-header-group`).
- **Aligned** `docs/user_manual.md`, `docs/user_manual.es.md`, and their packaged copies (`treegov/gui/resources/manual/`) 100% with `treegov/core/validation.py` on multiclass ($K > 2$) metrics (Hand & Till pairwise OvO $M$, worst-case pairwise symmetrized KS, factor-$\frac{1}{2}$ multiclass Brier + climatological reference, micro-average pooled PR-AUC, `roc_per_class`, binary-only Hosmer-Lemeshow), refined econometric & MRM audit wording (segment-level estimated PD vs. empirical calibration, regulatory support framing, transparent `<base_fp>-iN` scope, `holdout` vs. `cv_kfold` 1-SE bases, `PSI`/`CSI` industry conventions, `WOE`/`logit` optimism control), added a compact **Document Control** table, and added **Section 14 — Glossary of Acronyms** (`15 == 15` H2 parity with Bibliography as Section 15).

### Publication-Grade 14-Section Bilingual User Manual, Multiclass Figures, Claude MCP Docs & Visual Viewer Polish (`DEC-88`, 2026-12-29)

- **Upgraded** `treegov/gui/user_manual_dialog.py` (zero inline hex colors, 100% `PALETTES[theme]`): enabled window minimize/maximize chrome, eliminated horizontal scrollbars inside `QTextBrowser` via viewport-clamped image sizing with debounced resize reflow, added Light/Dark TreeGov brand logo hero banners, unified multi-paragraph color-coded callouts (info/warning/tip), semantic governance/status badges, and theme-aware toolbar & inline TreeGov SVG icons.
- **Fixed** `build_gains_risks_dto` (`treegov/gui/_coordinator_dto_mappers.py`) to read `confusion_matrix` for $K \ge 3$ multiclass models so `Gains & Risks > Risks` displays the complete $K \times K$ Misclassification Matrix with real class labels (preserving binary $2 \times 2$ behavior unchanged), and expanded `scripts/capture_manual_screenshots.py` to **`28` EN + `28` ES = `56` PNGs** adding multiclass Iris `RESEARCH` figures (`27_multiclass_research_tree.png` and `28_multiclass_confusion_matrix.png`).
- **Expanded** the bilingual User Manual (`docs/user_manual.md`, `docs/user_manual.es.md`, and exact packaged copies in `treegov/gui/resources/manual/`) to **14 publication-grade sections (`14 == 14` H2 parity)** with deep algorithmic rationale and inline citations, multiclass ($K \ge 3$) guide, `RESEARCH` walkthrough, MRM stability thresholds table, operational FAQ, **Claude Desktop** (`claude_desktop_config.json`), **Claude Code** (`claude mcp add`), **Antigravity**, and **OpenCode** MCP setup with explicit institutional Technology and Information Security guidance, and the complete self-contained **`26 + 4`** academic and regulatory bibliography (synced with `README.md` / `README.es.md`).

### Embedded Offline Bilingual User Manual Viewer & Zero-JS Browser Export (`DEC-87`, 2026-12-29)

- **Added** **`Help > User Manual...`** (`Ayuda > Manual de usuario...`, shortcut `Shift+F1`) backed by pure-Python offline module `treegov/gui/user_manual_dialog.py` (zero new dependencies, zero inline hex colors, strict Layer L2/L3 isolation):
  - Non-modal viewer (`UserManualDialog`) with navigable H2/H3 Table of Contents sidebar, live search bar (Previous / Next wrap-around and match count), live EN/ES synchronization (text + all 26 language-matched screenshots), Light/Dark theme sync derived strictly from `PALETTES[theme]`, and pure-Python zero-JS LaTeX-to-Unicode/HTML rendering (zero raw `$` or LaTeX command leakage outside code blocks).
  - **`Open in Browser`** (`Abrir en navegador`) button compiling the manual into a 100% offline, script-free (`0` `<script` tags, `0` `on*=` attributes) HTML5 document with responsive sticky TOC sidebar and `@media print` styling for clean `Ctrl+P` PDF printing, with graceful localized fallback showing the saved path when OS or corporate policy blocks browser launch.
- **Consolidated** all 52 bilingual screenshots (`26 EN + 26 ES`) into a single canonical packaged location (`treegov/gui/resources/manual/{en,es}/`, removing `docs/assets/manual/` so PNGs are never duplicated in Git), bundled `resources/manual/*.md` and `resources/manual/{en,es}/*.png` in `pyproject.toml`, updated `scripts/capture_manual_screenshots.py` and `docs/user_manual*.md`, and enforced exact packaged-manual parity in `tests/test_packaging.py`.

### UI Gray-Zone Remediation from Bilingual Manual Visual Audit (`DEC-86`, 2026-12-29)

- **Fixed** all **10 UI gray zones** identified during the visual MRM audit of the 26 English and 26 Spanish manual screenshots strictly within `treegov/gui/` and `scripts/capture_manual_screenshots.py` (zero `treegov/core/` or `treegov/mcp/` changes):
  1. Updated `BatchScoringDialog` output column summary from stale `leaf_id, pd_1` to real reserved `score_batch` columns (`treegov_leaf_id, treegov_pd, treegov_pd_vector`).
  2. Aligned Batch Scoring, Champion-Challenger, and IFRS 9 ECL input/output labels and helper copy to multi-format Group 1 wording (`Input file`, `Output file`, `Evaluation file`, `Scored portfolio file`, tabular file guidance).
  3. Replaced obsolete `Target (binary 0/1):` / `Objetivo (binario 0/1):` across ModelWizard Steps 2 and 5 with `Target variable:` / `Variable objetivo:`.
  4. Localized `NodeItem` cards (`Node {id}` / `Nodo {id}`, `Category` / `Categoría`) with live `TreeCanvas.retranslate_ui()` refresh.
  5. Localized `AdvancedOptionsDialog` Spanish `Priors` tab to `Prob. a priori` and replaced raw `SHA-256 params_fingerprint` code tokens in Costs tab guidance with natural prose (`SHA-256 fingerprint` / `huella criptográfica SHA-256`).
  6. Localized core `"No split (1 leaf)"` strictly in the `UnivariateDialog` GUI display layer (`Sin corte (1 hoja)` in ES without changing core), removed Spanglish `Workbench` from Spanish buttons, localized the Spanish Holdout evaluation banner, and ensured the `Logit` column in `Bins / Leaves` has clean padding without digit clipping.
  7. Localized degradation alert values (`None`/`Ninguna`, `Warning`/`Advertencia`, `Critical`/`Crítica`) in `GainsRisksPanelV2`, localized `SummaryPanelV2` target class `(clase=...)`, validation scheme, and governance mode label (`BANKING — Validado MRM`), and unified Spanish IFRS 9 notice wording to `PD contables Point-in-Time (PIT) bajo IFRS 9` with plain-text rendering of `<var>` placeholders in `UnivariateExportDialog`.
  8. Updated `ChampionChallengerDialog` Delta header to explicit `Delta (Challenger − Champion)` / `Delta (Retador − Campeón)` with unclipped column width.
  9. Shortened the right-dock Governance HUD Audit Trail button to `View Audit Trail...` / `Ver bitácora de auditoría...` so it never clips horizontally at `1360px`.
  10. Aligned sample MRM justification text in `scripts/capture_manual_screenshots.py` (`11_dialog_select_predictor.png`) with the highlighted `savings_status` row and regenerated all 52 bilingual screenshots (`26 EN + 26 ES`).

### Unified Group 1 Tabular Reader, OOT Hardening & Sample Dropdown Fix (`DEC-85`, 2026-12-28)

- **Added** unified pure-core tabular ingestion module `treegov/core/_io_tabular.py` (`0` new dependencies in `pyproject.toml`; `0` Qt imports; `0` production asserts) supporting strictly the **7 Group 1 input formats** (`.csv`, `.csv.gz`, `.tsv`, `.txt`, `.xlsx`, `.parquet`, `.feather`) with safe delimiter sniffing (`,`, `;`, `\t`, `|`), `utf-8-sig` → `latin-1` fallback, `low_memory=False`, NaN-safe string coercion, and streaming chunk iteration (`pd.read_csv(..., chunksize=...)`, `pyarrow.parquet.ParquetFile.iter_batches`, and slice streaming for `.xlsx`/`.feather`) with guaranteed Windows file-handle cleanup.
- **Wired** `Session.load_dataset`, `Session.load_oot`, `Session.score_batch`, `Session.calculate_ecl`, and `Session.compare_champion_challenger` through `treegov/core/_io_tabular.py`; upgraded `score_batch_to_csv` (`treegov/core/scoring.py`) to write atomic `.csv` (with CSV formula-injection protection) AND streaming atomic `.parquet` (via `pyarrow.parquet.ParquetWriter`), and unified all core scoring error messages to English.
- **Hardened** Out-of-Time (OOT) cohort ingestion (`treegov/core/_session_validation.py`, `treegov/gui/_shell_mrm_wiring.py`): strictly enforces all required columns (`spec ∪ {target} ∪ {time_col?} ∪ {weight_col?} ∪ {population_col?}`), safely ignores extra unreferenced columns (`id`, excluded predictors) recording `extra_cols_ignored=<n>` in `event_log`, allows sequential OOT cohort reloading from `{TRAINED, OOT_LOADED, OOT_EVALUATED}` under strict validate-then-commit atomicity (clearing stale `oot_report=None` on commit), and displays a localized `QMessageBox.warning` on interactive GUI load failures alongside the status bar.
- **Upgraded** local MCP server path validation (`treegov/mcp/server.py`, `treegov/mcp/tools.py`, exact `45 == 45` tools) via `_resolve_tabular_path` (compound `.csv.gz` support) to accept all 7 Group 1 formats for read tools and `.csv`/`.parquet` for `score_batch` output while preserving `TREEGOV_MCP_ROOT` confinement, null-byte rejection, anti-overwrite protection, and strict rejection of `.xls`/`.py`/`.json`/`.exe`.
- **Aligned** desktop EN/ES file filters (`treegov/gui/i18n.py`, `EN=1,616 == ES=1,616`, `0` duplicates; removing unsupported `*.xls`) across dataset, OOT, batch scoring input, ECL, and Champion-Challenger pickers, and fixed `QComboBox#sampleToolbarCombo` / `QComboBox#zoomCombo` popup rendering (`treegov/gui/resources/styles.qss`, `treegov/gui/_shell_menus.py`) so all 3 sample items display cleanly without vertical clipping or scroll arrows in Light and Dark themes.

### Canonical `treegov` Package Architecture & PyPI Console Entry Points (`DEC-84`, 2026-12-28)

- **Refactored** repository package structure into the single canonical top-level package **`treegov/`**: `treegov/core/` (`30` pure analytical modules, zero Qt), `treegov/gui/` (`53` live PySide6 modules + `__main__.py`, zero analytical math), `treegov/mcp/` (`4` core MCP modules + `entrypoint.py` + `__main__.py`, zero external `mcp` SDK shadowing), and `treegov/cli.py` + `treegov/__main__.py`, exporting `Session`, `FlowState`, `PredictorType`, `TargetType`, and `__version__` directly from `treegov`.
- **Removed** legacy `_v3` package suffixes and transitional `_v2.py` file suffixes across `treegov/gui/` (`10` modules) and `tests/` (`6` test suites), while preserving thin root launchers (`treegov_gui.py`, `treegov_mcp.py`) for local clones.
- **Added** all three PyPI console scripts under `[project.scripts]` in `pyproject.toml`: `treegov`, `treegov-gui`, and `treegov-mcp`.

### Large-Scale Production Hardening (`DEC-83`, 30k–595k Live Portfolio Verification, 2026-12-28)

- **Hardened** MCP `SessionState` serialization (`OP-1`, `treegov/mcp/server.py`): added `_sanitize_session_state(...)` stripping potentially multi-megabyte raw `train_idx`, `test_idx`, and `cv_folds` index arrays from all `SessionState`-returning tools and replacing them with compact scalar counts (`n_train`, `n_test`, `n_cv_folds`).
- **Hardened** large-CSV (`> 100 MB`) loading and categorical normalization (`OP-2`, `treegov/core/`): enabled `low_memory=False` on full-file CSV reads, consistent `str` normalization for mixed-type `NOMINAL`/non-numeric `ORDINAL` predictors in `TrainOnlyImputer`, and string-safe chunked scoring in `scoring.py`.
- **Added** configurable `unseen_policy` (`"exclude"` default, `"majority"`, `"error"`) to `Session.evaluate_oos`, K-Fold CV, `Session.evaluate_oot`, and MCP tools `evaluate_oos` / `evaluate_oot` (`OP-3`), logging `unseen_excluded=<n>` on exclusions.
- **Added** end-to-end support for arbitrary non-null 2-class binary targets (e.g., `'No'`/`'Yes'`, `'no'`/`'yes'`, `1`/`2`) in `fix_spec`, `TreeBuilder`, validation, OOT, Champion-Challenger, and `.tgproj` rehydration while preserving bit-for-bit parity on `{0, 1}` targets (`OP-4`).
- **Added** `session_supported_target_types` to `list_engines()` / `descriptor_to_dict()` distinguishing mathematical capabilities from v1.0 session target support (`BINARY`/`CATEGORICAL`), and unified residual Spanish validation/event-log strings to English (`OP-5`).
- **Verified** live across four large-scale public portfolios spanning `30,000` to `595,212` observations (`119.6 MB`): Taiwan Credit Card Default (`30k`), Bank Marketing Full (`45k`), Give Me Some Credit (`150k`), and Porto Seguro Safe Driver (`595k`), advancing the automated suite to **`952 passed, 0 failed`**.

### Public Repository Hygiene, Descriptive Menu Labels & Institutional Documentation Polish (2026-12-28)

- **Cleaned** public repository hygiene (`chore/repo-cleanup-v1`): untracked local AI notes/configs into `.gitignore`, removed obsolete `scripts/fetch_icons.py`, and consolidated single-source contributor guidance in `AGENTS.md`.
- **Improved** `Validation & MRM` menu labels in `treegov/gui/i18n.py` (EN/ES parity) to descriptive institutional titles (`Evaluate Out-of-Sample (OOS)`, `View Cross-Validation (CV)`, `Load Out-of-Time Cohort (OOT)...`, `Batch Scoring...` / `Puntuación por lotes...`, `Champion-Challenger Comparison...`, `Expected Credit Loss (IFRS 9 / ECL)...`, `View Audit Trail (Overrides)...`) and clarified the `challenger - champion` delta sign convention in `treegov/mcp/server.py`, `treegov/mcp/tools.py`, and `docs/api.md`.
- **Polished** flagship public documentation (`README.md`, `README.es.md`, `docs/philosophy.md`, `docs/philosophy.es.md`): sober institutional MRM notice, explicit distinction between 100% offline Desktop/Python execution and MCP AI-agent LLM context governance, node header color semantics (`BANKING` relative-to-root $r_0$ vs. `RESEARCH` neutral), large-scale empirical validation table (`30k–595k`), PyPI Quick Start (`pip install --pre treegov`), and full `DEC-82`/`DEC-83`/`DEC-84` synchronization across `docs/security_audit.md` (100% English), `docs/api.md`, `docs/audit_log.md`, `docs/roadmap.md`, and `AGENTS.md`.
- **Fixed** GUI binary Misclassification Matrix labels (`treegov/gui/_coordinator_dto_mappers.py`, `session_coordinator.py`, `gains_risks_panel.py`, `export_utils.py`) to render real model `class_labels` in exact `((tn, fp), (fn, tp))` order with dynamic localized fallback (`Non-event`/`Event` ↔ `No evento`/`Evento`); replaced bare `OOS`/`CV`/`OOT` acronyms across stability scopes, sample controls, summary fields, Data Viewer, and export dialogs with descriptive bilingual EN/ES labels (`EN=1,614 == ES=1,614`, widening `#sampleToolbarCombo` to prevent clipping); distinguished OOT evaluated row counts from holdout test counts; and added live `Tree N` ↔ `Árbol N` auto-retranslation on language switch without touching custom user-renamed titles.
- **Added** reproducible bilingual offscreen screenshot generator `scripts/capture_manual_screenshots.py` producing **26 English PNGs (`docs/assets/manual/en/`) and 26 equivalent Spanish PNGs (`docs/assets/manual/es/`)** from the tracked German Credit UCI fixture (with temporary derived OOT/Batch/ECL cohorts cleaned automatically), and upgraded the complete 10-section bilingual User Manual (`docs/user_manual.md` and `docs/user_manual.es.md`, exact `10 == 10` H2 parity covering 100% of Group 1 formats, Desktop Workbench views, 5-step wizard, interactive node editing, exports, Univariate Screening Studio, MRM dialogs, all 7 menus/shortcuts, and all 45 MCP tools, linked in `README.md` and `README.es.md`).

---

## [1.0.0rc10] — 2026-12-26 (Phase 9.4: Interactive Tree Growth, `.tgproj` v2 & Institutional Polish; Post-Audit Hardening `DEC-82`)

> Release candidate **`1.0.0rc10`** in `pyproject.toml` and `frontend_v3/__init__.py` (stable `v1.0.0` + PyPI cutover follows post-audit `DEC-82` verification).

### Post-Audit MCP Hardening & Desktop XML/JSON Model Export Fix (`DEC-82`, 2026-12-27)

- **Fixed** desktop `File > Export > Model` (`frontend_v3/session_coordinator.py`, `frontend_v3/_shell_wiring.py`): added read-only `SessionCoordinator.export_model_json()` and `SessionCoordinator.export_model_xml()` and wired `act_export_model` to export real `<TreeGovModel>` XML for `.xml` targets and complete structured JSON model payloads (nodes, fingerprint, method, governance metadata) for `.json` targets instead of raw `ProjectManifestDTO` JSON.
- **Added** `Session.reset_session()` (`backend_v3/session_state.py`) clearing the dataset and every modeling/evaluation/override/univariate cache idempotently back to `FlowState.EMPTY` (audit event `"reset_session"`), enabling multi-dataset workflows in long-lived sessions.
- **Expanded** local MCP server (`mcp_v3/tools.py`, `mcp_v3/server.py`) from `42` to **`45` synchronized tools** (`45 == 45` via `validate_registry_sync`), adding `reset_session`, `export_model_json(output_path=None)`, and `export_model_xml(output_path=None)` with strict `TREEGOV_MCP_ROOT` confinement, suffix allowlists (`.json`/`.xml`), anti-overwrite protection, atomic UTF-8 without BOM writes, and JSON receipts.
- **Hardened** MCP protocol boundary (`mcp_v3/server.py`): added explicit trained-model pre-guards across all non-optional exporters and reporting queries (`export_sql`, `export_python`, `export_markdown`, `export_model_json`, `export_model_xml`, `get_oos_oot_report`, `get_gains_table`, `get_classification_matrix`) preventing raw Pydantic `input_value=None` errors; adopted `pydantic.StrictInt` across all integer tool parameters to reject boolean-to-integer coercion at the FastMCP boundary; clarified LLM-facing docstrings for `train`, `grow_and_prune`, and `intervene_node`; and unified all `mcp_v3/` comments and `[mcp]` error strings to 100% English.
- **Verified** full suite at **`947 passed, 0 failed`** across **`49` test files** (`test_packaging.py` `8/8` exit `0`, **`45` MCP tools** synced `45 == 45`, `47` exact icon SVGs, `EN=1,610 == ES=1,610`, version `1.0.0rc10` preserved).

### Phase 9.4 — Interactive Tree Growth, `.tgproj` v2 Persistence & Institutional Polish (`DEC-73..81`, 2026-12-26)

- **Added** behavior-preserving `TreeBuilder` seam (`prepare`, `grow_from`, `GrowSeed`, `BuildContext`, `route_rows` in `backend_v3/tree_builder.py`), per-engine `score_split(...)` hooks (`chaid_engine.py`, `crt_engine.py`, `quest_engine.py`), and new backend delegate `backend_v3/_session_structure.py` (`30` `backend_v3/` modules, `0` Qt) delivering interactive node-level operations: `grow_one_level`, `grow_branch`, `remove_branch`, `remove_one_level`, `move_node_sibling` (routing-invariant on categorical/binned parents, fail-fast rejected on fixed binary threshold splits), `list_node_candidates`, `select_predictor`, `select_surrogate`, `preview_split`, and `define_split` (continuous thresholds, contiguous ordinal groups `REM-08`, and disjoint nominal partitions `REM-09`) (`DEC-73`, `DEC-74`, `DEC-75`).
- **Added** reversible snapshot intervention history (`Session.undo_last_intervention`, `Session.redo_last_intervention`, `can_undo_intervention`, `can_redo_intervention`, plus `revert_override`/`redo_override` via `intervene_node`) synchronized 1:1 with `WorkbenchShell.undo_stack` (`Ctrl+Z`/`Ctrl+Y`), appending immutable 6-tuple audit rows with canonical `<base_fp>-iN` fingerprint progression (`DEC-73`, `DEC-78`).
- **Expanded** headless local MCP server (`mcp_v3/`, `4` modules, `0` Qt) from `38` to **`42` synchronized tools** (`42 == 42` via `validate_registry_sync`), adding `list_node_candidates`, `grow_node`, `edit_node_split`, and `reorder_node_children` with strict JSON (`allow_nan=False`), `RLock` concurrency protection, and mandatory `BANKING` audit enforcement (`DEC-76`).
- **Added** interactive Layer L2/L3 editing UI (`mrm_justification_strip.py`, `select_predictor_dialog.py`, `select_surrogate_dialog.py`, `define_split_dialog.py`, `_define_split_editors.py`, `_shell_interactive_wiring.py`) with 3-level `Testing`/`OOT` sample lock (`ActionPolicy`, `NodeContextMenu`, `SessionCoordinator`), live `preview_split` child counts, live MRM character counter, and `29` frozen L1 DTOs (`DEC-77`, `DEC-81`).
- **Changed** `TrainOnlyImputer` (`backend_v3/imputation.py`) to apply deterministic **training-set mode imputation for all `ORDINAL` predictors** (preventing fractional synthetic categories), aligned desktop GUI & Model Wizard Step 5 strictly to **2 official modes (`BANKING` and `RESEARCH`)** while retaining automatic backend/MCP fail-closed **`CUSTOM`** detection (`classify_governance_mode`) with a working Workbench `View details` banner, and upgraded **`.tgproj` to schema v2** (`backend_v3/project_io.py`, `Session.restore_persisted_tree`, `Session.rehydrate_live_training_cache`) for zero-pickle JSON-safe full tree persistence (`dataset_n_rows`, `tree_snapshot`, `pruned_tree_snapshot`, `manual_overrides`, `imputer_spec`) with non-destructive live training-cache rehydration (`DEC-78`, `DEC-79`, `DEC-80`).
- **Added** root-only interactive mode **`max_depth=0`** (`TreeBuilder`, `Session`, MCP `train`/`grow_and_prune`), exact per-node `Testing`/`OOT` sample breakdowns (`Session.get_node_sample_breakdown`, synchronized in `NodeItem` and `PropertiesHudWidget`), cross-engine `engine_params` isolation in univariate studies, and atomic `_CanvasLabelItem` split annotations (`DEC-79`, `DEC-80`).
- **Upgraded** institutional finish and analytics (`DEC-81`): **5 executive MRM diagnostic charts** (`Cumulative Gains` net-gain wedge, `KS Curve`, `ROC / AUC & Gini`, `Response Rate`, `Lift`) with Dark-Mode contrast tuning, individual/composite PNG copy, and bidirectional `Gains ↔ TreeMap ↔ TreeCanvas` sync; scalable **2-column Master-Detail Algorithm Catalog** in Step 1 (`EngineDescriptorDTO`, no engine pre-selected by default); institutional **`Help` menu suite** (`frontend_v3/help_dialogs.py`: Keyboard Shortcuts `F1`, Governance Guide, and searchable Academic & Regulatory References with all `26+4` clickable DOI/official links); calm **2-tab Univariate Screening Studio** (`Variables | Parameters`, inline Holdout % & CV folds, `Bins / Leaves | Rule Preview`); official transparent Light/Dark brand lockups, tokenized 7-hollow-node `treegov_mark.svg`, and GitHub hero banners (`docs/assets/treegov_banner_light.jpg`, `docs/assets/treegov_banner_dark.jpg`); and retirement of the sparse `Split Side-by-Side` placeholder.
- **Verified** test suite at **`943 passed, 0 failed`** across **`49` test files** (`test_packaging.py` `8/8` exit `0`, `tests/test_exporters.py` 100% untouched), **`42` MCP tools** (`42 == 42`), **`30` `backend_v3/` modules**, **`53` live `frontend_v3/` modules** (`workbench_shell.py = 540 L`, `_shell_workspace.py = 447 L`, `_shell_menus.py = 543 L`), **`4` `mcp_v3/` modules**, **`47` exact icon SVGs**, and exact bilingual i18n parity **`EN=1,610 == ES=1,610`** (`0` duplicates).

---

## [1.0.0rc9] — 2026-12-16 (Phases 8.0–9.3 Development Milestones)

### Phase 9.3 — Extensible Engine Registry, Algorithmic Completeness, Active Cost/Prior Sensitivity, Automated 1-SE Pruning & Live MRM Hardening (`DEC-66..72`, 2026-12-16)

- **Added** declarative white-box Engine Descriptor Registry in `backend_v3/engine_registry.py` (`EngineDescriptor`, `EngineParameterSpec`, `EngineRegistry`, `list_engine_descriptors`, `get_engine_descriptor`, `register_engine`, `unregister_engine`, `validate_engine_params`, `instantiate_engine`) powering `CHAID`, `Exhaustive CHAID`, `C&RT`, `QUEST`, and custom post-v1.0 white-box plugins without hardcoded dispatch (`DEC-66`).
- **Added** white-box statistical completeness across stopping rules and splitting criteria: native `min_parent_size` (`leaf_reason="min_parent"`), CHAID Likelihood Ratio $G^2$ (`statistics.likelihood_ratio_g2`, Agresti 2013 §3.2.1), CHAID re-splitting of merged compound groups (`allow_split_merged`, Kass 1980 §3.4), configurable CHAID `bonferroni_adjust` with MRM warning when disabled, and C&RT `Twoing` and `Ordered Twoing` (Breiman et al. 1984 §4.3.2–§4.3.3) honoring natural ascending domain class order (`DEC-67`).
- **Activated** asymmetric `cost_matrix`, class `priors` (`"training"`, `"equal"`, custom vector), and Breiman altered priors (`adjust_priors_by_costs`, Breiman et al. 1984 §4.4) across minimum-expected-cost terminal assignment (strictly preserving calibrated `pd_final` and the Basel III CRE 32.4 PD floor), Generalized Gini / prior-weighted C&RT growth, cost-optimal QUEST QDA log-prior shift, cost-weighted `Pruner` risk, and **mandatory SHA-256 `params_fingerprint` inclusion** while keeping default hashes bit-for-bit identical (`DEC-68`).
- **Added** automated `m-SE` (`1-SE`) cost-complexity pruning (`Pruner.select_by_se_rule`, `Pruner.evaluate_holdout_sequence`, `Session.auto_prune`, `Session.grow_and_prune`, Breiman et al. 1984 §3.4.3 & §11.5) over Holdout and leak-free K-Fold CV (fail-fast blocked on `scheme="none"` and non-prunable engines), plus explicit idempotent `Session.unprune()` with exact `Ctrl+Z` undo, base $T_0$ row, `-0.0` clamping under large weights, and imbalanced-portfolio CCP diagnostic in `PruneDialog` (`DEC-69`, `DEC-72`).
- **Upgraded** sample-weighting fidelity: scale-invariant weighted C&RT surrogate agreement $\lambda_w$ (`DEC-70`, Breiman et al. 1984 §5.3) and opt-in deterministic LPT weighted mass stratification (`stratify_by="weight"`, Graham 1969) in `splitting.py` with `weight_balance` drift diagnostics (`DEC-70`).
- **Added** dynamic descriptor-driven `AdvancedOptionsDialog` (`frontend_v3/_advanced_tabs.py` with `GenericEngineTab`, single-click `QLocale.c()` spinbox editors for `CostsTab`/`PriorsTab`, `24` frozen DTOs, `46` live `frontend_v3/` modules) and expanded `mcp_v3` from `36` to **`38` synchronized tools** (`list_engines`, `grow_and_prune`) (`DEC-71`).
- **Hardened** live MRM workbench ergonomics: Summary Section 4 OOS/CV/OOT hydration and automatic OOS/CV rehydration after auto-prune, ghost-free `New Tree... (Ctrl+N)`, synchronized algorithm identity across `ProjectExplorer`/`PropertiesHUD`/`TreeCanvas`, predicted-class row shading in `NodeItem`, compact `#projectToolBar` with persistent global sample selector (`workbench_shell.py = 549 L`, `_shell_workspace.py = 497 L`, `_shell_menus.py = 542 L`), and executive 2-column `AboutTreeGovDialog` (`DEC-72`).
- **Verified** test suite at **`823 passed, 0 failed`** across `47` test files (`+45` tests over Phase 9.2), `tests/test_exporters.py` 100% untouched, `38` MCP tools (`38 == 38`), `46` live `frontend_v3/` modules, `29` `backend_v3/` modules, `47` exact icon SVGs, and exact bilingual i18n parity **`EN=1328 == ES=1328`**.

### Phase 9.2 — Standalone Univariate Screening Studio, Bulk Credit-Scoring Export, Tonal Visual Hierarchy, RESEARCH Parity & Official Brand Identity (`DEC-56..65`, 2026-12-13)

- **Added** dedicated backend delegate `backend_v3/_session_univariate.py` (`UnivariateCancelledError`, `get_univariate_trees`, `run_univariate_study`, `get_univariate_model`, `create_univariate_child_session`, `export_univariate_features`, `export_univariate_sql`, `get_univariate_bins_table`, `export_univariate_bins_csv`, `get_univariate_rules_bundle`) wired through the backward-compatible `Session` Facade (`DEC-56..59`).
- **Added** multi-scheme univariate tree generation (`holdout` OOS, leak-free per-fold imputed K-Fold `cv` closing `MAY-02`, and `none` with mandatory `UNVALIDATED — In-Sample` warnings), persistent in-session univariate model catalog, readable continuous/categorical `split_summary` (zero `bin_N` labels), deterministic `monotonicity_flag`, and multiclass ($K \ge 3$) One-vs-Rest evaluation (`DEC-56`, `DEC-64`).
- **Added** standalone non-modal `UnivariateDialog(QMainWindow)` (`UnivariateStudioWindow`) launched from `Tree > Univariate Screening Study...` starting at `FlowState.DATA_LOADED`, featuring a collapsible configuration dock (`#dockUniConfig`) with explicit target selection, binary majority (`> 50%`) and multiclass modal MRM warnings, full-width candidate predictor search scalable to 1,000+ variables, collapsible `More parameters` (`train_frac`, `cv_k`, `seed`, `min_child_size`), non-blocking `QThread` execution with live progress and cooperative cancellation, two-row KPI/filter chrome, live `Bins / Leaves` + rule inspector, and one-click promotion of shortlisted univariate trees into independent `WorkbenchShell` tabs with automatic focus (`DEC-57`, `DEC-59`, `DEC-61`, `DEC-63`, `DEC-64`).
- **Added** `frontend_v3/univariate_export_dialog.py` (`UnivariateExportDialog`) and leakage-free Training-fitted feature export (`pd_<var>`, `node_<var>`, `bin_<var>`, boundary-safe `logit_pd_<var>` — strictly zero `WOE`/`IV`) across `Training`, `Testing`, `OOT`, or `All (with partition_split)` to formula-safe CSV, Parquet (with governance schema metadata), consolidated Bins CSV, bulk multi-predictor Rules bundles, and unified ANSI SQL (`CASE WHEN` + Training `COALESCE` + `GovernanceStamp` + SQLite execution parity) (`DEC-58`, `DEC-59`).
- **Added** immutable `SessionState.model_scope` (`"MULTIVARIATE"` | `"UNIVARIATE"`) and `SessionState.univariate_predictor` provenance stamped across `SummaryPanelV2`, `GainsRisksPanelV2`, `RulesPanelV2`, `PropertiesHudWidget`, and JSON/XML/rule export headers (`DEC-60`).
- **Expanded** MCP server (`mcp_v3`) from `32` to **`36` active tools** (`36 == 36` via `validate_registry_sync`), adding `export_univariate_features`, `run_univariate_study`, `get_univariate_bins_table`, and `get_univariate_rules_bundle` with strict `TREEGOV_MCP_ROOT` confinement for `.csv`, `.parquet`, and `.sql` outputs (`DEC-58`, `DEC-59`).
- **Added** official TreeGov brand identity (`frontend_v3/resources/brand/treegov_mark.svg`, `frontend_v3/resources/brand/treegov_logo.png`, `docs/assets/treegov_logo.png`) and pure Layer L0 helpers `load_brand_icon` and `load_brand_pixmap` in `frontend_v3/icons.py` across four controlled touchpoints: global/window icons (`app.py`, `WorkbenchShell`, `UnivariateDialog`, `ModelWizard`), workspace empty-state cards (`#emptyStateMark`), Step 1 Welcome Brand Rail (`#wizardBrandRail`), and `Help > About TreeGov` (`AboutTreeGovDialog`) while keeping the `47` SVG icon inventory intact (`DEC-65`).
- **Changed** visual hierarchy and domain neutrality: domain-neutral default class labels (`str(raw_value)`), subtle tonal panel hierarchy (`$SURFACE_SUBTLE` docks vs. `$SURFACE_ELEVATED` canvas, `2px` hairline separators, `$FG_SECONDARY` `1.4px` orthogonal tree connectors), relative-to-root ($0.7 r_0 / 1.3 r_0$) node header coloring in `BANKING`/`CUSTOM` vs. uniform neutral headers in `RESEARCH`, centered split annotations (`_add_split_block`), clean right-margin clearance for `[-]`/`[+]` collapse buttons on `NodeItem`, live theme synchronization between `WorkbenchShell` and `UnivariateDialog`, and strict `RESEARCH` terminology parity via `tr_term` (`DEC-62`, `DEC-64`).
- **Verified** test suite at **`778 passed, 0 failed`** across `45` test files (`+47` tests over Phase 9.1), `45` live `frontend_v3/` modules, `47` exact SVGs, and exact bilingual i18n parity **`EN=1231 == ES=1231`**.

### Phase 9.1 — Multi-Variable Define Variable, Extended Rules & Surrogates, Training-Locked Gains Order & Unvalidated Full-Dataset Scheme (`DEC-52..55`, 2026-12-07)

- **Added** `Session.describe_all_variables`, MCP tool #32 (`32 == 32` synced), `VariableProfileDTO`, and multi-variable master-detail `DefineVariableDialog` with target row promotion, `Valid`/`Missing` panels, integrated CHAID `Intervals...`, `REM-16` low-cardinality advisory, and `REM-06` impact confirmation (`DEC-52`).
- **Added** persistent `SurrogateRule` on `TreeNode.surrogates` (`TreeModel.has_surrogates`, zero `params_fingerprint` drift), **6 governed rule formats** (`sql`, `sql_select`, `sql_assign`, `python`, `decision`, `markdown`) with `include_surrogates`, `use_labels`, `table_name`, `node_ids`, training-fitted `COALESCE`, and aligned `unseen_policy` vocabulary `("exclude", "majority", "error")` (`tests/test_exporters.py` 100% untouched) (`DEC-53`).
- **Added** Training-locked Gains sort order (`fixed_label_order` / `hold_training_order`) across backend, MCP, `GainsFormatDialog`, `GainsRisksPanelV2`, and synchronized `GainsCharts` with `#lblGainsOrderLocked` chip (`DEC-54`).
- **Added** full-dataset validation `scheme="none"` (`100%` Training, `n_test = 0`, `Session.get_validation_status()`, fail-fast `evaluate_oos()`, active `Load OOT`) with mandatory non-dismissible `UNVALIDATED — 100% Training` MRM alerts across Step 4, Summary, Properties HUD, and OOS/OOT Stability (`DEC-55`).
- **Hardened** production code by replacing `2` legacy `assert` statements in `backend_v3/crt_engine.py` and `backend_v3/validation.py` with explicit `RuntimeError` guards.
- **Verified** test suite at `731 passed, 0 failed` (`43` test files, `32` MCP tools, `EN=1034 == ES=1034`).

### Phase 8.0 (Waves 1–4) — GUI v2 Architecture, Multi-Tree WorkbenchShell, Bimodal MRM Governance & Legacy v1 Retirement (`DEC-01..51`, 2026-11-29 to 2026-12-07)

- **Wave 1 (`EXT-01..11`, `§34`):** Refactored `backend_v3/session_state.py` into a backward-compatible Facade over six internal `_session_*.py` delegates; added `.tgproj` reproducible project persistence (`backend_v3/project_io.py`), JSON/XML model exporters with `governance_context`, custom CHAID `intervals` (`MAX_INTERVALS=100`), paginated/multi-node `get_node_cases`, `ECL_REQUIRES_BANKING`, ISO-8601 UTC `manual_overrides` with `strict_audit`/`revert_override`, `31` MCP tools with `validate_registry_sync`, and the decoupled `view_models.py` / `_coordinator_dto_mappers.py` / `SessionCoordinator` boundary.
- **Wave 2 (`§35`):** Delivered Visual System v2 (`35` WCAG 2.1 AA semantic tokens in `theme.py`, normalized LF `styles.qss`, HiDPI SVG rendering), strict tri-state `i18n.tr_term` (`BANKING`/`RESEARCH`/`CUSTOM`), formula-injection-safe `clipboard_utils.py`, and multi-tree `WorkbenchShell` with `ActionRegistry`/`ActionPolicy`, `ProjectExplorerWidget`, and `PropertiesHudWidget`.
- **Wave 3 (`DEC-44..51`, `§36`):** Delivered modular 5-step `ModelWizard` (`9` L2 modules), interactive `TreeCanvas` (`TD`/`LR`/`RL`, `220×110` `NodeItem`, `both`/`table`/`chart`, `[-]`/`[+]`) + clean `TreeMapV2Widget`, four executive analytical panels (`DataViewerV2`, `SummaryPanelV2`, `GainsRisksPanelV2` with 9 executive columns, 7 sort modes, synchronized interactive `GainsCharts`, and K-Fold CV stability table, `RulesPanelV2` with syntax highlighting and `RulesExportPackager`), `7` atomic safe export flows (`export_utils_v2.py`), and `47` duotone semantic SVGs (`DEC-48`).
- **Wave 4 (`§37`):** Migrated all `7` MRM dialogs/workflows to Layer L2 (`PruneDialog` with reversible `QUndoStack`, `UnivariateDialog`, `BatchScoringDialog`, `ChampionChallengerDialog` with `mixed_governance_warning`, `BANKING`-only `ECLDialog`, 6-column `ManualOverrideDialog`, `Load OOT`), promoted `WorkbenchShell` as the default GUI entry point, retired `14` orphan legacy v1 modules (`44` live modules) and `17` superseded v1 GUI test files (`166` cases audited), archived `docs/3.11_gui_design_system.md`, and promoted `docs/8.0_gui_design_system_v2.md` to `AS-BUILT VIGENTE` (`714 passed, 0 failed`).

---

## [1.0.0rc9] — 2026-11-20

### MRM Audit Remediation (Blocks `2A`–`2I`, `16/16 CRIT` + `MEN-05`) & Repository Hygiene (Phase 1)

- **Repository Hygiene (Phase 1):** Reduced repository disk footprint from `3.49 GB` to `~6 MB` by moving the virtual environment outside the repository, hardened `.gitignore`/`.aiderignore`, untracked `archive/legacy_docs/`, and sanitized local paths.
- **Exporters & Majority Leaf (`2A`, `§27`):** Unified `validation.select_majority_leaf`, achieved exact `SQL (SQLite) == Python == predict_pd` scoring parity, ANSI double-quoted identifiers, dependency-free `None`/`NaN` handling, cycle/finiteness guards, and multiclass export transparency.
- **Basel III Governance & Active Pruning (`2B`, `§28`):** Enforced strict `classify_governance_mode` (`BANKING` requires `apply_jeffreys=True` and `pd_floor >= 0.0005`), connected `Session.active_tree` (`pruned_tree`) across all downstream consumers with stale metric invalidation, fixed `_reindex_tree` `parent_id` remapping, hardened `fix_spec`/`train`/`load_oot` atomicity, and propagated `population_col` into `params_fingerprint`.
- **IFRS 9 ECL & MCP Security (`2C`, `§29`):** Enforced `% -> decimal` EIR conversion, `eir >= 0`, mandatory Stage 3 `PD = 1.0`, combined staged provision (`total_ecl_staged` / `ecl_applicable`), `TREEGOV_MCP_ROOT` path confinement, anti-overwrite in `score_batch`, fail-fast MCP validation, `threading.RLock`, and white-box `import_guard` in `treegov_mcp.py`.
- **Multiclass $K \ge 3$ & Wizard Hardening (`2D`, `§30`):** Enabled end-to-end string/non-integer multiclass targets, canonical translation in `get_gains_table`, `ClassificationMatrix.class_labels`, dynamic $K \times K$ GUI/HTML matrices, and hardened Wizard cost-matrix validation.
- **Numerical Stability (`2E`–`2F`, `§31`–`§32`):** Adopted Kish reliability-weighted variance and Citardauq quadratic roots in QUEST, log-space overflow-free `bonferroni_adjust`, centered variance (Chan, Golub & LeVeque 1983), Cochran-eligible Exhaustive CHAID selection, anti-`NaN`/`±inf` guards, tie-preserving row-order-invariant OOS Hosmer-Lemeshow (`df = G_eff`, `_HL_EPS = 1e-6`), binary `w_accuracy`, hardened PSI/CSI (`eps`, `(a, b]`, `<MISSING>`, constant continuous drift), and CV-compatible `evaluate_oot`.
- **SR 11-7 Alignment, Clean Room & Bibliographic Parity (`2G`–`2I`, `§33`):** Added `TreeNode.gini_impurity`, expanded `import_guard` to `12` blocked ML roots auto-installed across all entry points, added bidirectional Clean-Room AST guardrails, pure manual mathematical oracles in `test_statistics.py`, and achieved exact `24`-reference academic + `4`-standard regulatory bibliographic parity (`MEN-05`, `752/752 passed`).

> *Historical note:* `v1.0.0rc8` (2026-11-20) was tagged on GitHub at Block `2H` closure without PyPI upload and superseded immediately by `v1.0.0rc9` after Block `2I` bibliographic parity.

---

## [1.0.0rc7] — 2026-11-14

### Phase 3.12 — Model Inspection Workspace

- **Added** read-only inspection contracts `Session.get_rules`, `Session.get_summary`, and `Session.get_node_cases` (routing with imputed matrices, raw CSV cells, train/OOS/OOT/all partitions).
- **Added** native Rules and Summary inspection tabs, node-scoped Data Viewer, and three QPainter Gains charts (Cumulative Gains, Response Rate, Lift) (`660/660 passed`).

---

## [1.0.0rc6] — 2026-11-08

### Phase 2.1.b & Post-Phase 7 Backlog

- **Added** stratified K-Fold Cross-Validation (`stratified_kfold`, `Session.partition(scheme="cv", k=...)`, `Session.get_cv_report`), runtime GUI `import_guard`, custom SVG icon set, `py-modules` wheel packaging verification (`tests/test_packaging.py`), and closure of `52` post-Phase 7 backlog items (`607/607 passed`).

---

## [1.0.0rc5] — 2026-11-02

### Phases 4.0.1, 6.0 & 7.0 — Categorical Unseen Policy, Batch Scoring, Champion-Challenger & IFRS 9 ECL

- **Phase 4.0.1:** Implemented `"error"`, `"exclude"`, and `"majority"` `unseen_policy` parity across SQL, Python, and Markdown exporters (`537/537 passed`).
- **Phase 6.0 (`backend_v3/scoring.py`):** Added chunked atomic `score_batch` (anti-overwrite) and isolated `compare_champion_challenger` on common routed populations with GUI and MCP parity (`553/553 passed`).
- **Phase 7.0 (`backend_v3/ecl.py`):** Added simplified single-period IFRS 9 ECL (`PD × LGD × EAD`, deterministic Staging 1/2/3, optional `1/(1+EIR)` discounting) across backend, GUI, and MCP (`561/561 passed`).

---

## [1.0.0rc4] — 2026-10-20 to 2026-11-01

### Phases 3.9–3.11, 4.0 & 5.0 — Pruning, Interactive Topology, Production Exporters & MCP Layer

- **Phase 3.9:** Interactive weighted cost-complexity pruning (`Pruner`, `Session.get_prune_sequence()`, GUI pruning dialog; `438/438 passed`). *(Note: `1.0.0rc3` was published on PyPI on 2026-10-21 with D13 binary gains weighting; `1.0.0rc4` published Phase 3.9.)*
- **Phase 3.10:** UX/UI dark-theme hierarchy and CHAID automatic quantile continuous binning (`10` cuts, up to `11` `(a, b]` bins, `SplitConfig.bin_edges`).
- **Phase 3.11 (a–e):** Classic tree-station desktop layout, `QPainter` audit-sheet nodes with `pct_global`, `DataViewer`, Clean-Room Reingold-Tilford `TreeMap`, `ProjectExplorer`, initial batch univariate trees, `SessionState.cost_matrix`, and manual node intervention (`Session.intervene_node`, `-iN` fingerprint, `manual_overrides` audit trail).
- **Phase 4.0:** Production code exporters (`export_to_sql`, `export_to_python`, `export_to_markdown`) with `COALESCE` training imputation (`532/532 passed`).
- **Phase 5.0:** Headless local `stdio` MCP layer (`mcp_v3/dto.py`, `mcp_v3/tools.py`, `mcp_v3/server.py`, `treegov-mcp`) with strict JSON (`allow_nan=False`) and E2E parity (`532/532 passed`).

---

## [1.0.0rc2] — 2026-10-19

### Phase 3.8 — Regulatory Attribution Alignment (`BCBS CRE 32.4`)

- **Changed** default `BANKING` `pd_floor` from `0.0003` to **`0.0005`** (5 bps) aligned to **BCBS CRE 32.4** (non-sovereign exposures), and re-attributed PSI/CSI thresholds to Siddiqi (2006) (`434/434 passed`).

---

## [1.0.0rc1] — 2026-10-18

### Phases 3.0–3.7 — Multiclass, Sample Weighting, Population Filters, UCI Validation & Non-Banking Mode

- **Phase 3.0:** Established `docs/design_decisions.md`, closed mathematical documentation gaps, and exposed canonical QUEST/PSI parameters (`bonferroni_family`, `nominal_high_card`, `qda_root_restriction`, `psi_renormalize`).
- **Phases 3.1–3.5:** Extended `TreeNode`/`TreeModel`, `Session`, all 4 engines (`CHAID`, `Exhaustive CHAID`, `C&RT`, `QUEST`), OOS/OOT metrics, gains tables, classification matrices, and stability monitoring to multiclass ($K \ge 2$), sample weighting (`Heeringa et al. 2010`), and opt-in population category filtering (`Indet`/`No Perf`).
- **Phases 3.6–3.7:** Added reproducible validation across 6 public UCI datasets (`German Credit`, `Car Evaluation`, `Balance Scale`, `Breast Cancer WDBC`, `Iris`, `Blood Transfusion`), dynamic non-banking terminology (`tr_term`, Phase 3.6.e), security/privacy threat model (`docs/security_audit.md`), and `min_child_weight` exposure (`431/431 passed`).

---

## [1.0.0a1] — 2026-10-03

### Phases 0–2.4 — White-Box Core, Transactional Session, Validation & Initial Desktop GUI

- **Phase 0:** Built the white-box analytical core (`CHAID`, `Exhaustive CHAID`, `C&RT`, `QUEST`, `statistics.py`, `TrainOnlyImputer`, `SplitConfig`, `import_guard.py`, `log_config.py`).
- **Phases 1.0–1.3:** Added Hamilton-Hare stratified splitting, predictor profiling, BFS `TreeBuilder` + SHA-256 `params_fingerprint`, `Session` state machine (`EMPTY` → `TRAINED` → `OOT_EVALUATED`), OOS metrics (`Gini`, `KS`, `Hosmer-Lemeshow`, `Brier`, `ROC/AUC`, `PR-AUC`), Breiman cost-complexity pruning, and OOT stability monitoring (`PSI`/`CSI`/`Gini Drop`).
- **Phases 2.0–2.4:** Launched the PySide6 desktop GUI with bilingual EN/ES i18n, Light/Dark themes, transactional Wizard with opt-out `GovernanceMode` (`BANKING`/`RESEARCH`), interactive tree viewer, OOS/OOT metrics panel, Gains/Classification reports, and self-contained HTML export (`199/199 passed`).
