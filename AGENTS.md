# AGENTS.md — TreeGov

Operating instructions for AI agents working in this repository.

## Essential Commands (Windows PowerShell — External `treegov-311` Environment)

> **HARD RULE (since Phase 1 Repo Hygiene, 20/11/2026):** **FORBIDDEN** to recreate `.venv/` inside the repository or install packages with `pip` into global system Python. The repository stays lightweight (~6 MB) and uses exclusively the external clean virtual environment `$env:LOCALAPPDATA\venvs\treegov-311` (Python 3.11.9, verified **`947/947` tests PASSED** across `49` test files, `test_packaging.py` `8/8` exit `0`, **`45` MCP tools**, **`30` `backend_v3/` modules**, **`53` live `frontend_v3/` modules**, **`4` `mcp_v3/` modules**, **`47` exact icon SVGs** + official transparent Light/Dark brand lockups & GitHub hero banners, **`EN=1,610 == ES=1,610`**, `workbench_shell.py = 540 L`, `_shell_workspace.py = 447 L`, `_shell_menus.py = 543 L`, `_shell_interactive_wiring.py = 439 L`, `treegov_gui.py` launches the GUI v2 `WorkbenchShell` by default, release candidate **`1.0.0rc10`**, contact `marcrengel@gmail.com` in `pyproject.toml`).

- **Activated form (short commands in a human terminal):**

    & "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\Activate.ps1"
    python -m pytest tests -q
    python -m pytest tests/test_tree_canvas_v2.py -v
    python treegov.py
    python treegov_gui.py

- **Direct form (without activating):**

    & "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\python.exe" -m pytest tests -q
    & "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\python.exe" treegov_gui.py

    # Headless/CI GUI run with auto-quit
    $env:QT_QPA_PLATFORM="offscreen"; $env:TREEGOV_GUI_AUTOQUIT_MS="2000"; & "$env:LOCALAPPDATA\venvs\treegov-311\Scripts\python.exe" treegov_gui.py

- **Antigravity IDE Sandbox Rule:** Inside the standard sandbox, `$env:LOCALAPPDATA\venvs\treegov-311` may raise `UnauthorizedAccessException` because it lives outside the workspace; use in-memory Python (`@' ... '@ | python -`) for `ast`/stdlib inspections, and run `pytest` or `treegov_gui.py` via `treegov-311` outside the sandbox with human approval or delegate execution to the user's PowerShell terminal.

## Essential Commands (WSL bash — Fallback)

    cd "<REPO_WSL_PATH>"
    # Use the equivalent external WSL environment (never recreate .venv_linux inside the repo)
    python -m pytest tests -q
    python treegov.py

## Architecture: Clean Room

- `backend_v3/` — Pure white-box analytical layer (`30` modules: Facade `session_state.py` + `8` internal `_session_*.py` delegates including `_session_structure.py` and `_session_univariate.py` + `engine_registry.py` + `project_io.py` v2). Zero Qt/PySide6 imports.
- `frontend_v3/` — Presentation layer (`53` live modules across Layers L0–L4 including `help_dialogs.py`, `_shell_interactive_wiring.py`, `mrm_justification_strip.py`, `select_predictor_dialog.py`, `select_surrogate_dialog.py`, `define_split_dialog.py`, `_define_split_editors.py`, and `_advanced_tabs.py`; v2 GUI `WorkbenchShell` launched by default from `treegov_gui.py`; `47` exact icon SVGs in `resources/icons/` + official transparent Light/Dark brand lockups & tokenized 7-hollow-node `treegov_mark.svg` in `resources/brand/`). Zero analytical logic and zero `numpy`/`pandas`/`scipy` imports outside coordinator/mapper boundaries.
- `mcp_v3/` — Headless local `stdio` MCP adapter (`4` modules, `45` tools verified `45 == 45` via `validate_registry_sync`, `pydantic.StrictInt`, trained-model pre-guards, 100% English, zero Qt imports, strictly confined under `TREEGOV_MCP_ROOT`).
- UI-to-backend communication happens exclusively via `frontend_v3.session_coordinator.SessionCoordinator` (Layer L4) over `backend_v3.session_state.Session`, enforced by `tests/test_packaging.py::test_frontend_v3_strict_l0_l4_isolation`.

## White-Box Rules

Importing any of the **12 blocked roots** enforced by `backend_v3/import_guard.py` is strictly forbidden: `sklearn`, `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`, `tensorflow`, `keras`. Every statistical formula must be written explicitly and traced to its bibliographic citation.

## Mandatory Documentation & Governance Rules

Update `docs/audit_log.md` whenever code or structural documentation changes (format: date, status, touched artifacts, verified invariants/findings, test suite balance).

Mandatory post-task verification: `python -m pytest tests -q` and `git status`. Never rely on an agent's self-reported success without empirical verification.
Repository line endings are normalized via `.gitattributes` (commit `7040046`). Do not alter `.gitattributes` without documented rationale.

When a sub-phase closes (suite green), updating `docs/audit_log.md`, `docs/roadmap.md`, `docs/estado_proyecto.md`, and the session context documents happens **in the same work block**, never deferred to a separate session. Deferring documentation desynchronizes context files from the live codebase and forces expensive reconstruction in new chats. Exceptions: only AI provider 504/timeout (documented immediately upon recovery) or a trivial 1-line change consolidated into the block entry. See `docs/roadmap.md` ("Recorded architectural decisions: Phase closure documentation: never deferred").

**Expanded Sub-Phase Closure Checklist (8 core documents; 12+ on full release or executive documentation sync):**
When closing a sub-phase, synchronization requires the 8 core documents (plus `CHANGELOG.md`, `docs/philosophy.md`, `docs/philosophy.es.md`, `docs/security_audit.md`, and `docs/methodology.md` when applicable):
1. `docs/audit_log.md`: formal closure entry.
2. `docs/roadmap.md`: phase status, narrative section, and any newly identified debt.
3. `docs/estado_proyecto.md`: exact verified test count and phase narrative block.
4. `docs/contexto_para_nueva_sesion.md`: updated metrics and next stage.
5. `docs/prompt_para_asistente.md`: active tool and current state.
6. `README.md` / `README.es.md` (and `CHANGELOG.md` for chronological history): version, test count, and current capabilities.
7. `docs/api.md`: public API surface and internal layer inventory.
8. `docs/design_decisions.md`: new section whenever a default, numerical rule, or API/architectural contract changes.

If any of these documents diverges from the verified codebase, the sub-phase is **not** closed.

**Consumer Audit Before Changing Public Signatures (Rule #5 of `.treegovrules`):** Whenever a function gains mandatory parameters or alters its contract, locate and update every consumer in the **same work block**, never in a subsequent sub-phase.

**Immediate Debt Registration in `docs/roadmap.md` (Rule #7 of `.treegovrules`):** Any technical debt or deferred item detected during a session must be recorded in `docs/roadmap.md` (`Deferred` or `Pending decisions`) during that same session. `docs/roadmap.md` is the source of truth for technical debt; `docs/audit_log.md` is the chronological log.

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
3. **Reporting gaps without checking all canonical docs:** Verify across `roadmap.md`, `estado_proyecto.md`, `contexto_para_nueva_sesion.md`, `prompt_para_asistente.md`, `audit_log.md`, and the phase design spec before declaring a documentation gap.
4. **One-way verification:** Empirical verification applies bidirectionally — both human and AI verify against the live working tree, `git log`, and test suite.
5. **Undocumented post-closure edits:** Every out-of-band fix or documentary sync generates a mini-closure entry in `docs/audit_log.md`.

**Grey-Zone Handling During Bursts:** If an agent encounters an ambiguity during an uninterrupted implementation burst, it must take the most conservative choice (preserving binary parity, Clean Room isolation, and immutability), mark `# TODO(zona_gris): <description>`, and continue so the orchestrator resolves it in the next turn.

**PyPI Release Protocol (Rule #6b):** PyPI freezes the README upon upload. To prevent version inflation:
- **Material changes** (code, defaults, contracts, regulatory citations): cut a new release once approved by the human owner.
- **Cosmetic/documentary changes** (dates, narrative refactors, status tables): do NOT publish a new version immediately; preserve the current version (`1.0.0rc10`) and defer PyPI refresh to the next material release cutover.

**Strict Burst Workflow:** Each sub-phase executes as one atomic unit: (1) design → implementation → tests, (2) human-controlled commit, (3) single consolidated documentation closure block, (4) human-controlled push. See `docs/playbook.md`.

## Pre-Release Wheel Verification (Mandatory Before `twine upload`)

Before any `twine upload`, verify that the built wheel contains the three root entry modules (`treegov.py`, `treegov_gui.py`, `treegov_mcp.py`), all **`47` SVGs** in `frontend_v3/resources/icons/` (`test_svg_icons_inventory_47`), and the official brand assets in `frontend_v3/resources/brand/` (`treegov_mark.svg`, `treegov_logo.png`, `treegov_logo_dark.png`; `test_brand_assets_packaged_and_tokenized`):

    python -c "import zipfile, glob; z = zipfile.ZipFile(glob.glob('dist/*.whl')[0]); names = z.namelist(); [print(('OK   ' if r in names else 'MISS ') + r) for r in ('treegov.py', 'treegov_gui.py', 'treegov_mcp.py', 'frontend_v3/resources/brand/treegov_mark.svg', 'frontend_v3/resources/brand/treegov_logo.png', 'frontend_v3/resources/brand/treegov_logo_dark.png')]"

Every entry must print `OK`. Any `MISS` blocks the upload.

## Environment

- **Primary platform:** Native Windows.
- **Development & test Python:** 3.11.9 (verified `27/12/2026` on `fix/mcp-audit-hardening-dec82`, `treegov 1.0.0rc10`, **Phase 9.4 (`DEC-73..81`) + Amendment `DEC-82` Completed**: **`947/947` tests PASSED** across `49` test files, `test_packaging.py` `8/8` exit `0`, **`45` MCP tools** synced `45 == 45`, **`30` `backend_v3/` modules**, **`53` live `frontend_v3/` modules**, **`4` `mcp_v3/` modules**, **`47` exact icon SVGs** + official transparent Light/Dark brand lockups & GitHub banners, **`EN=1,610 == ES=1,610`**, `workbench_shell.py = 540 L`, `_shell_workspace.py = 447 L`, `_shell_menus.py = 543 L`, `_shell_interactive_wiring.py = 439 L`, `treegov_gui.py` launching v2 GUI `WorkbenchShell` by default).
- **Declared compatibility:** Python 3.11+ (see `pyproject.toml`).
- **External clean virtual environment:** `$env:LOCALAPPDATA\venvs\treegov-311` (created outside the repository in Phase 1 Repo Hygiene). **FORBIDDEN** to recreate `.venv/` inside the repo or run `pip install` in global system Python.
- **Fallback:** WSL2 (Ubuntu) with Python 3.14.4 outside the repository tree.
- **CLI tools via `pipx` only:** Developer CLIs (`build`, `twine`, `aider`, linters) must be installed via `pipx` outside `treegov-311` to avoid mutating pinned scientific packages.
- **UTF-8 Verification in PowerShell:** `git diff` on Windows PowerShell consoles may display mojibake for valid UTF-8 characters (`—`, `§`, `≥`). Verify files using in-memory Python (`open(..., encoding="utf-8")`) or `git --no-pager diff --output=diff_utf8.txt`.

## Active Tooling: Antigravity + Antigravity IDE (Since 28/11/2026)

- **Active workflow:** **Orchestrator + clean per-session/wave chats** in **Antigravity + Antigravity IDE** on `fix/mcp-audit-hardening-dec82` (release candidate **`treegov 1.0.0rc10`**, **Phase 9.4 (`DEC-73..81`, `§41`) + Amendment `DEC-82` (`§42`) Completed**, **`947/947` tests**, **`45` MCP tools**, **`30` `backend_v3/` modules**, **`53` live `frontend_v3/` modules**, **`4` `mcp_v3/` modules**, **`47` exact icon SVGs** + official transparent Light/Dark brand lockups & GitHub banners, **`EN=1,610 == ES=1,610`**, `workbench_shell.py = 540 L`, `_shell_workspace.py = 447 L`, `_shell_menus.py = 543 L`, `_shell_interactive_wiring.py = 439 L`, `marcrengel@gmail.com` in `pyproject.toml`; next immediate step: **Merge to `main` → `v1.0.0` Stable & PyPI Release**).
- **Sandbox & test execution:** Run `ast`, UTF-8/LF, and Clean Room checks in memory via `@' ... '@ | python -` inside the sandbox; execute `pytest` or `treegov_gui.py` via `$env:LOCALAPPDATA\venvs\treegov-311` outside the sandbox with human approval or in the user's terminal.
- **Human Git control:** Agents must never run `git add`, `git commit`, or `git push` without explicit user authorization.
- **Clean Room Documentation (`DEC-29`):** Active documentation (`README*.md`, `CHANGELOG.md`, `docs/8.0*.md`, `docs/9.0_*.md`, `docs/philosophy*.md`, `AGENTS.md`, etc.) must remain 100% self-contained, portable (relative repo paths only), UTF-8 without BOM, LF line endings, and free of third-party proprietary software references or personal local paths.

## Historical Tooling Record (Phases 0–7 / 2A–2I — Preserved for MRM Traceability)

- **OpenCode v2.2.5 (Historical):** Formerly used with `opencode.json` (`deepseek-v4-flash-free`, rotation `qwen3.6-plus-free` / `nemotron-3-ultra-free`, paid fallback `moonshotai/kimi-k3` via Moonshot AI direct). Legacy `.opencode/` folder was removed on 10/10/2026 (broken plugins) and must not be recreated.
- **Aider 0.86.2 (Historical Backup):** Installed globally via `pipx` (Python 3.11.9) with `.aider.conf.example.yml` template (`auto-commits: false`). Historical incident records (Moonshot model-name typo `moonshot` vs. `moonshotai`, `use_temperature: false`, and cache prefix discipline) are preserved in `docs/audit_log.md` and `docs/roadmap.md`.

## Governance & Active Normative Contracts

See `.treegovrules` for full white-box and MRM principles (`SplitConfig` frozen, deterministic `params_fingerprint`, Clean Room `DEC-29` derived exclusively from academic papers and public standards — `docs/design_decisions.md` §0.5).

**Active Normative Specifications (Updated 27/12/2026 — Phase 9.4 + Amendment `DEC-82` Completed, `v1.0.0rc10`):**
- **`docs/8.0_gui_design_system_v2.md`** (plus flat modules `docs/8.0.a`–`8.0.f` and `docs/8.0_design_session_ledger.md`): **`AS-BUILT VIGENTE — PHASE 8.0 COMPLETED (WAVES 1–4)`** (`DEC-01..51`, `WorkbenchShell` default GUI).
- **`docs/9.0_design_phase9_mrm_and_interactive_workbench.md`**: **`AS-BUILT — PHASE 9.1 COMPLETED (DEC-52..55) · PHASE 9.2 COMPLETED (DEC-56..65) · PHASE 9.3 COMPLETED (DEC-66..72) · PHASE 9.4 COMPLETED (DEC-73..81) · AMENDMENT DEC-82 COMPLETED (v1.0.0rc10)`** (`947/947` passing tests across `49` test files, `45` MCP tools, `30` `backend_v3/` / `53` live `frontend_v3/` / `4` `mcp_v3/` modules, `workbench_shell.py = 540 L`, `_shell_workspace.py = 447 L`, `_shell_menus.py = 543 L`, `_shell_interactive_wiring.py = 439 L`, `47` exact icon SVGs + official transparent Light/Dark brand lockups & GitHub banners, `EN=1,610 == ES=1,610`, release candidate **`1.0.0rc10`**; next step: **Merge to `main` → `v1.0.0` Stable & PyPI**).
- **`CHANGELOG.md`**: chronological Keep-a-Changelog record from Phase 0 through Phase 9.4 (`v1.0.0rc10`).
- **`archive/legacy_docs/3.11_gui_design_system.md`**: retired legacy v1 GUI contract preserved as a historical audit record.
