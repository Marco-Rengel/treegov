# AGENTS.md — TreeGov

Self-contained contributor and AI-agent operating guide for this repository.

## Mandatory Reading Before Modifying Code

1. Read `README.md` in full.
2. Read `docs/methodology.md`, `docs/audit_log.md`, and the project philosophy (`docs/philosophy.md` / `docs/philosophy.es.md`).
3. Read this file (`AGENTS.md`) in full before planning or editing.

## Essential Commands (Windows PowerShell — External `treegov-311` Environment)

> **HARD RULE (since Phase 1 Repo Hygiene, 20/11/2026):** **FORBIDDEN** to recreate `.venv/` inside the repository or install packages with `pip` into global system Python. The repository stays lightweight (~6 MB) and uses exclusively the external clean virtual environment `$env:LOCALAPPDATA\venvs\treegov-311` (Python 3.11.9, verified **`952/952` tests PASSED** across `49` test files, `test_packaging.py` `8/8` exit `0`, **`45` MCP tools**, **`30` `treegov/core/` modules**, **`53` live `treegov/gui/` modules** + `__main__.py`, **`4` `treegov/mcp/` modules** + `entrypoint.py` + `__main__.py`, **`47` exact icon SVGs** + official transparent Light/Dark brand lockups & GitHub hero banners, **`EN=1,610 == ES=1,610`**, `workbench_shell.py = 540 L`, `_shell_workspace.py = 447 L`, `_shell_menus.py = 543 L`, `_shell_interactive_wiring.py = 439 L`, `treegov-gui` / `treegov_gui.py` launches the GUI `WorkbenchShell` by default, release candidate **`1.0.0rc10`**, contact `marcrengel@gmail.com` in `pyproject.toml`).

- **Activated form (short commands in a human terminal):**

    & "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\Activate.ps1"
    python -m pytest tests -q
    python -m pytest tests/test_tree_canvas.py -v
    python -m treegov
    python treegov_gui.py
    python treegov_mcp.py

- **Direct form (without activating):**

    & "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\python.exe" -m pytest tests -q
    & "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\python.exe" treegov_gui.py

    # Headless/CI GUI run with auto-quit
    $env:QT_QPA_PLATFORM="offscreen"; $env:TREEGOV_GUI_AUTOQUIT_MS="2000"; & "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\python.exe" treegov_gui.py

- **Installed console entry points (PyPI / editable install):**

    treegov          # -> treegov.cli:main
    treegov-gui      # -> treegov.gui.app:main
    treegov-mcp      # -> treegov.mcp.entrypoint:main

- **Antigravity IDE Sandbox Rule:** Inside the standard sandbox, `$env:LOCALAPPDATA\venvs\treegov-311` may raise `UnauthorizedAccessException` because it lives outside the workspace; use in-memory Python (`@' ... '@ | python -`) for `ast`/stdlib inspections, and run `pytest` or `treegov_gui.py` via `treegov-311` outside the sandbox with human approval or delegate execution to the user's PowerShell terminal.

## Essential Commands (WSL bash — Fallback)

    cd "<REPO_WSL_PATH>"
    # Use the equivalent external WSL environment (never recreate .venv_linux inside the repo)
    python -m pytest tests -q
    python -m treegov

## Architecture: Clean Room

- `treegov/` — Canonical top-level package (`DEC-84`): `treegov/__init__.py` installs `import_guard`, owns `__version__ = "1.0.0rc10"`, and exports `Session`, `FlowState`, `PredictorType`, `TargetType`; `treegov/cli.py` + `treegov/__main__.py` expose the headless CLI (`treegov` / `python -m treegov`). Thin local repository launchers `treegov_gui.py` and `treegov_mcp.py` delegate directly to `treegov.gui.app:main` and `treegov.mcp.entrypoint:main`.
- `treegov/core/` — Pure white-box analytical layer (`30` modules: Facade `session_state.py` + `8` internal `_session_*.py` delegates including `_session_structure.py` and `_session_univariate.py` + `engine_registry.py` + `project_io.py` v2). Zero Qt/PySide6 or `treegov.gui` imports.
- `treegov/gui/` — Presentation layer (`53` live modules + `__main__.py` across Layers L0–L4 including `help_dialogs.py`, `_shell_interactive_wiring.py`, `mrm_justification_strip.py`, `select_predictor_dialog.py`, `select_surrogate_dialog.py`, `define_split_dialog.py`, `_define_split_editors.py`, and `_advanced_tabs.py`; `WorkbenchShell` launched by default via `treegov-gui` / `python -m treegov.gui` / `treegov_gui.py`; `47` exact icon SVGs in `resources/icons/` + official transparent Light/Dark brand lockups & tokenized 7-hollow-node `treegov_mark.svg` in `resources/brand/`). Zero analytical logic and zero `numpy`/`pandas`/`scipy` imports outside coordinator/mapper boundaries.
- `treegov/mcp/` — Headless local `stdio` MCP adapter (`4` core modules + `entrypoint.py` + `__main__.py`, `45` tools verified `45 == 45` via `validate_registry_sync`, `pydantic.StrictInt`, trained-model pre-guards, 100% English, zero Qt imports, zero shadowing of external `mcp` SDK, strictly confined under `TREEGOV_MCP_ROOT`; launched via `treegov-mcp` / `python -m treegov.mcp` / `treegov_mcp.py`).
- UI-to-backend communication happens exclusively via `treegov.gui.session_coordinator.SessionCoordinator` (Layer L4) over `treegov.core.session_state.Session`, enforced by `tests/test_packaging.py::test_treegov_gui_strict_l0_l4_isolation`.
- `SplitConfig` (`treegov/core/types.py`) is the common contract between engines; its immutability (`frozen=True` dataclass) is sacred and feeds the deterministic SHA-256 `params_fingerprint`.

## White-Box & MRM / IFRS 9 Governance Rules (Hard Restrictions)

- **Blocked black-box ML libraries:** Importing any of the **12 blocked roots** enforced at runtime by `treegov/core/import_guard.py` and statically via AST is strictly forbidden: `sklearn`, `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`, `tensorflow`, `keras`.
- **Allowed analytical stack:** Only `numpy`, `pandas`, and `scipy.stats` (plus `pyarrow`/`openpyxl` for I/O and `PySide6` strictly inside `treegov/gui/`). Every statistical formula must be written explicitly in auditable Python and traced to its primary bibliographic citation in the docstring.
- **Clean-Room provenance (`DEC-29`):** All code and public documentation derive exclusively from peer-reviewed academic papers (Kass, Biggs et al., Breiman et al., Loh & Shih, Cochran, Kish, Chan et al., Hosmer & Lemeshow) and public regulatory standards (SR 11-7 / OCC 2011-12, BCBS CRE 32.4, EBA/GL/2017/16, IFRS 9) — see `docs/design_decisions.md` §0.5. Never mention third-party proprietary software trademarks or predecessor project names in public documentation.
- **Bimodal governance (`BANKING` vs. `RESEARCH`):**
  - `BANKING` (default): enforces Jeffreys Bayesian smoothing and the BCBS CRE 32.4 non-sovereign PD floor (`>= 0.05%` / 5 bps; sovereign exceptions such as `0.03%` must be configured explicitly via `pd_floor=0.0003`), requires regulatory category + written justification (`>= 10` chars) on manual overrides, and gates simplified single-period IFRS 9 ECL.
  - `RESEARCH`: emits raw empirical probabilities (`k/n`) with zero Bayesian smoothing and zero prudential floor, using domain-neutral statistical terminology.
  - Governance mode is explicit and cryptographically stamped into `params_fingerprint`; a model trained under one governance mode must never be silently reused under another.
- **Anti-leakage imputation:** All imputation statistics (mean/median for continuous predictors; deterministic training-set mode for ordinal and nominal predictors) are fitted exclusively on the training fold via `TrainOnlyImputer`.
- **Auditability & test oracles:** Every run emits a transactional `DEBUG` log via `treegov/core/log_config.py`. Tests must include hand-verified mathematical reference values (never self-referential assertions), and test modules should remain runnable both with `pytest` and directly (`python tests/test_X.py`, with `QT_QPA_PLATFORM=offscreen` for GUI tests).
- **Protected zones (never touch without explicit user authorization):** `.venv/`, `data/`, `archive/`, and `logs/` (write access only via `treegov/core/log_config.py`).

## Mandatory Documentation & Governance Workflow

Update `docs/audit_log.md` whenever code or structural documentation changes (format: date, status, touched artifacts, verified invariants/findings, test suite balance).

Mandatory post-task verification: `python -m pytest tests -q` and `git status`. Never rely on an agent's self-reported success without empirical verification.
Repository line endings are normalized via `.gitattributes` (commit `7040046`). Do not alter `.gitattributes` without documented rationale.

When a sub-phase closes (suite green), updating `docs/audit_log.md`, `docs/roadmap.md`, and the canonical public documentation happens **in the same work block**, never deferred to a separate session. Deferring documentation desynchronizes governance records from the live codebase. Exceptions: only AI provider 504/timeout (documented immediately upon recovery) or a trivial 1-line change consolidated into the block entry. See `docs/roadmap.md` ("Recorded architectural decisions: Phase closure documentation: never deferred").

**Sub-Phase Closure Synchronization Checklist (Public Canonical Documents):**
When closing a sub-phase, synchronize the canonical repository documents (plus `docs/philosophy.md`, `docs/philosophy.es.md`, `docs/security_audit.md`, and `docs/methodology.md` when applicable):
1. `docs/audit_log.md`: formal chronological closure entry (kept in Spanish for audit traceability).
2. `docs/roadmap.md`: phase status, narrative section, and any newly identified debt.
3. `README.md` / `README.es.md` and `CHANGELOG.md`: version, verified test count, capabilities, and chronological release history.
4. `docs/api.md`: public API surface, engine registry, session interface, and MCP inventory.
5. `docs/design_decisions.md`: new section whenever a default, numerical rule, or API/architectural contract changes.
6. `AGENTS.md`: updated metrics, active normative specs, and contributor rules when contracts change.

If any applicable canonical document diverges from the verified codebase, the sub-phase is **not** closed.

**Consumer Audit Before Changing Public Signatures:** Whenever a function gains mandatory parameters or alters its contract, locate and update every consumer (including test helpers and MCP adapters) in the **same work block**, never in a subsequent sub-phase.

**Immediate Debt Registration in `docs/roadmap.md`:** Any technical debt or deferred item detected during a session must be recorded in `docs/roadmap.md` (`Deferred` or `Pending decisions`) during that same session. `docs/roadmap.md` is the source of truth for technical debt; `docs/audit_log.md` is the chronological log.

### Language Conventions

- **Code, docstrings, identifiers, and module names:** English.
- **Technical and reference documentation:** English (`README.md`, `CHANGELOG.md`, `AGENTS.md`, `docs/methodology.md`, `docs/design_decisions.md`, `docs/api.md`, `docs/roadmap.md`, `docs/security_audit.md`).
- **Bilingual public documents:** `README.md` / `README.es.md` and `docs/philosophy.md` / `docs/philosophy.es.md` (must maintain structural parity).
- **Historical & phase design records:** `docs/audit_log.md` and design specs from Phase 3.10 onward remain in Spanish for continuous audit traceability.

### Mini-Closure Protocol (Post-Closure Fixes, Deferred Debt & Pure Documentation)

Any post-closure fix, deferred debt resolution, or pure documentation update (even with zero code changes) MUST be treated as a "mini-closure" and MUST generate its own entry in `docs/audit_log.md` recording:
- Date,
- Touched artifacts (exact relative paths),
- Findings (what changed, why, and supporting evidence),
- Verified test suite status (`N/N PASSED`),
- Cross-references to all synchronized documents.

**Observed Anti-Patterns (Never Repeat):**
1. **Skipping design audit:** Follow strictly *Design → Audit Design → Implement → Test → Document*. Never code before auditing the design specification.
2. **Assuming document state:** Never claim a section exists or is stale without reading or grepping it first.
3. **Reporting gaps without checking all canonical docs:** Verify across `docs/roadmap.md`, `docs/audit_log.md`, `docs/design_decisions.md`, `README.md`/`README.es.md`, and the phase design spec before declaring a documentation gap.
4. **One-way verification:** Empirical verification applies bidirectionally — both human and AI verify against the live working tree, `git log`, and test suite.
5. **Undocumented post-closure edits:** Every out-of-band fix or documentary sync generates a mini-closure entry in `docs/audit_log.md`.

**Grey-Zone Handling During Bursts:** If an agent encounters an ambiguity during an uninterrupted implementation burst, it must take the most conservative choice (preserving binary parity, Clean Room isolation, and immutability), mark `# TODO(zona_gris): <description>`, and continue so the human reviewer resolves it in the next turn.

**PyPI Release Protocol:** PyPI freezes the README upon upload. To prevent version inflation:
- **Material changes** (code, defaults, contracts, regulatory citations): cut a new release once approved by the human owner.
- **Cosmetic/documentary changes** (dates, narrative refactors, status tables): do NOT publish a new version immediately; preserve the current version (`1.0.0rc10`) and defer PyPI refresh to the next material release cutover, recording the deliberate sync delay in `docs/roadmap.md` (`Deferred`).

**Strict Burst Workflow:** Each sub-phase executes as one atomic unit: (1) design → implementation → tests, (2) human-controlled commit, (3) single consolidated documentation closure block, (4) human-controlled push. Intermediate micro-commits that fragment traceability are avoided.

## Pre-Release Wheel Verification (Mandatory Before `twine upload`)

Before any `twine upload`, verify that the built wheel contains the canonical `treegov` package entry modules (`treegov/__init__.py`, `treegov/cli.py`, `treegov/gui/app.py`, `treegov/mcp/entrypoint.py`), all **`47` SVGs** in `treegov/gui/resources/icons/` (`test_svg_icons_inventory_47`), and the official brand assets in `treegov/gui/resources/brand/` (`treegov_mark.svg`, `treegov_logo.png`, `treegov_logo_dark.png`; `test_brand_assets_packaged_and_tokenized`):

    python -c "import zipfile, glob; z = zipfile.ZipFile(glob.glob('dist/*.whl')[0]); names = z.namelist(); [print(('OK   ' if r in names else 'MISS ') + r) for r in ('treegov/__init__.py', 'treegov/cli.py', 'treegov/gui/app.py', 'treegov/mcp/entrypoint.py', 'treegov/gui/resources/styles.qss', 'treegov/gui/resources/brand/treegov_mark.svg', 'treegov/gui/resources/brand/treegov_logo.png', 'treegov/gui/resources/brand/treegov_logo_dark.png')]"

Every entry must print `OK`. Any `MISS` blocks the upload.

## Environment

- **Primary platform:** Native Windows.
- **Development & test Python:** 3.11.9 (verified `28/12/2026`, `treegov 1.0.0rc10`, **Phase 9.4 (`DEC-73..81`) + Amendments `DEC-82`, `DEC-83` & `DEC-84` Completed**: **`952/952` tests PASSED** across `49` test files, `test_packaging.py` `8/8` exit `0`, **`45` MCP tools** synced `45 == 45`, **`30` `treegov/core/` modules**, **`53` live `treegov/gui/` modules** + `__main__.py`, **`4` `treegov/mcp/` modules** + `entrypoint.py` + `__main__.py`, **`47` exact icon SVGs** + official transparent Light/Dark brand lockups & GitHub banners, **`EN=1,610 == ES=1,610`**, `workbench_shell.py = 540 L`, `_shell_workspace.py = 447 L`, `_shell_menus.py = 543 L`, `_shell_interactive_wiring.py = 439 L`, `treegov-gui` / `treegov_gui.py` launching `WorkbenchShell` by default).
- **Declared compatibility:** Python 3.11+ (see `pyproject.toml`).
- **External clean virtual environment:** `$env:LOCALAPPDATA\venvs\treegov-311` (created outside the repository in Phase 1 Repo Hygiene). **FORBIDDEN** to recreate `.venv/` inside the repo or run `pip install` in global system Python.
- **Fallback:** WSL2 (Ubuntu) with Python 3.14.4 outside the repository tree.
- **CLI tools via `pipx` only:** Developer CLIs (`build`, `twine`, linters) must be installed via `pipx` outside `treegov-311` to avoid mutating pinned scientific packages.
- **UTF-8 Verification in PowerShell:** `git diff` on Windows PowerShell consoles may display mojibake for valid UTF-8 characters (`—`, `§`, `≥`). Verify files using in-memory Python (`open(..., encoding="utf-8")`) or `git --no-pager diff --output=diff_utf8.txt`.

## Active Tooling & Repository Hygiene

- **Active workflow:** Human-supervised AI-assisted sessions in **Antigravity + Antigravity IDE** (release candidate **`treegov 1.0.0rc10`**, **Phase 9.4 (`DEC-73..81`, `§41`) + Amendments `DEC-82` (`§42`), `DEC-83` (`§43`) & `DEC-84` (`§44`) Completed**, **`952/952` tests**, **`45` MCP tools**, **`30` `treegov/core/` modules**, **`53` live `treegov/gui/` modules** + `__main__.py`, **`4` `treegov/mcp/` modules** + `entrypoint.py` + `__main__.py`, **`47` exact icon SVGs** + official transparent Light/Dark brand lockups & GitHub banners, **`EN=1,610 == ES=1,610`**, `marcrengel@gmail.com` in `pyproject.toml`; next immediate milestone: **`1.0.0rc11` Docs Sync & `v1.0.0` Stable PyPI Release**).
- **Sandbox & test execution:** Run `ast`, UTF-8/LF, and Clean Room checks in memory via `@' ... '@ | python -` inside the sandbox; execute `pytest` or `treegov_gui.py` via `$env:LOCALAPPDATA\venvs\treegov-311` outside the sandbox with human approval or in the user's terminal.
- **Human Git control:** Agents must never run `git add`, `git commit`, `git push`, `git tag`, or `twine upload` without explicit user authorization.
- **Clean Room Documentation (`DEC-29`):** Active documentation (`README*.md`, `CHANGELOG.md`, `docs/8.0*.md`, `docs/9.0_*.md`, `docs/philosophy*.md`, `AGENTS.md`, etc.) must remain 100% self-contained, portable (relative repo paths only), UTF-8 without BOM, LF line endings, and free of third-party proprietary software references or personal local paths.
- **Historical tooling traceability:** Full records of earlier development tooling eras (Phases 0–7 / 2A–2I) are preserved in `docs/audit_log.md` and `docs/roadmap.md`.

## Active Normative Specifications

**Active Normative Specifications (Updated 28/12/2026 — Phase 9.4 + Amendments `DEC-82`, `DEC-83` & `DEC-84` Completed, `v1.0.0rc10`):**
- **`docs/8.0_gui_design_system_v2.md`** (plus flat modules `docs/8.0.a`–`8.0.f` and `docs/8.0_design_session_ledger.md`): **`AS-BUILT VIGENTE — PHASE 8.0 COMPLETED (WAVES 1–4)`** (`DEC-01..51`, `WorkbenchShell` default GUI; includes CRITICAL RULE 4.1.1: `Ctrl+C` → TSV copy in every data table).
- **`docs/9.0_design_phase9_mrm_and_interactive_workbench.md`**: **`AS-BUILT — PHASE 9.1 COMPLETED (DEC-52..55) · PHASE 9.2 COMPLETED (DEC-56..65) · PHASE 9.3 COMPLETED (DEC-66..72) · PHASE 9.4 COMPLETED (DEC-73..81) · AMENDMENTS DEC-82, DEC-83 & DEC-84 COMPLETED (v1.0.0rc10)`** (`952/952` passing tests across `49` test files, `45` MCP tools, `30` `treegov/core/` / `53` live `treegov/gui/` / `4` `treegov/mcp/` modules, `workbench_shell.py = 540 L`, `_shell_workspace.py = 447 L`, `_shell_menus.py = 543 L`, `_shell_interactive_wiring.py = 439 L`, `47` exact icon SVGs + official transparent Light/Dark brand lockups & GitHub banners, `EN=1,610 == ES=1,610`, release candidate **`1.0.0rc10`**; next step: **`1.0.0rc11` Docs Sync & `v1.0.0` Stable PyPI Release**).
- **`CHANGELOG.md`**: chronological Keep-a-Changelog record from Phase 0 through Phase 9.4 (`v1.0.0rc10`).
- **`archive/legacy_docs/3.11_gui_design_system.md`**: retired legacy v1 GUI contract preserved locally as a historical audit record.
