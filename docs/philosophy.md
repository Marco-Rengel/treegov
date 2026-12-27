# TreeGov Philosophy

## The core sentence

> “Python gives you the engine. TreeGov gives you the engine, the brakes, the dashboard, the seatbelt, and the maintenance log. Which would you choose for a model that will be audited by the regulator?”

## Why does TreeGov exist?

There is a generation of risk analysts who need GUI tools to build auditable trees, and the tools that existed were discontinued without replacement. Statistical libraries and scripting environments offer analytical power, but not native governance. TreeGov fills that void.

## The differentiator

Governance is not an add-on. It is the starting point:

- Immutable configuration (*SplitConfig frozen*) = auditable evidence.
- Transactional *DEBUG logging* = regulatory traceability.
- White-box mathematics = citable and verifiable formulas.
- Black-box library blocking = auditability by design.

## Technological Independence

TreeGov is a modern mathematical reimplementation built exclusively from academic papers (Kass, Breiman, Loh & Shih) and the documented classic tree-station standard (circa 2001). All of its logic is white-box, guaranteeing algorithmic independence and maximum auditability: no third-party implementations, no black boxes, every formula explicit and traceable to its bibliographic source (see `docs/design_decisions.md` §0.5).

## Who it serves

- Credit risk analysts who want to spend time on analysis, not programming.
- MRM validation teams that need full traceability.
- Regulators who demand auditability of PD and classification models.
- Data scientists and business analysts who prefer to focus on model interpretation rather than writing infrastructure code.

## Commitment

TreeGov competes on transparency, governance, and regulatory defensibility. Predictive accuracy remains important, but never at the expense of explainability and auditability. If a team needs raw predictive power, they should use *XGBoost*. If they need a model that can be defended before a regulator, they use TreeGov.

## Regulatory references

- Basel (BCBS CRE 32.4): prudential PD floors (0.05% for non-sovereign exposures).
- EBA/GL/2017/16: PD/LGD parameter validation.
- IFRS 9: deterministic staging and simplified single-period ECL. **Methodological boundary:** in `BANKING` mode, TreeGov's leaf PD embeds Jeffreys smoothing and the BCBS CRE 32.4 prudential floor for IRB rank-ordering and segmentation; this prudential PD is explicitly distinct from unfloored Point-in-Time (PIT) accounting PD required under IFRS 9 §5.5 / Appendix A.
- SR 11-7 / OCC 2011-12: Model Risk Management.

## Bimodal Philosophy — Regulated Banking vs. Open Research

Governance modes in TreeGov are not cosmetic themes; they are explicit epistemological contracts enforced by `classify_governance_mode` and stamped onto every model, table, and export (`GovernanceStamp`). Under `DEC-78`, the desktop GUI and Model Wizard expose strictly **two official governance modes (`BANKING` and `RESEARCH`)**, reinforced in the programmatic layer by an automatic fail-closed **`CUSTOM`** safeguard:

- **`BANKING` (Prudential Default — Desktop GUI & Programmatic):** Requires Jeffreys smoothing (`apply_jeffreys=True`) and the BCBS CRE 32.4 non-sovereign PD floor (`pd_floor >= 0.0005`), enforces mandatory MRM category and justification (`>= 10` characters) on manual branch overrides, gates banking-specific workflows such as simplified IFRS 9 ECL (`ECL_REQUIRES_BANKING`), and applies relative-to-root risk coloring. Banking validators gain a structural guarantee that unfloored or unsmoothed trees cannot slip silently into regulated credit-risk governance.
- **`RESEARCH` (Pure Statistical Mode — Desktop GUI & Programmatic):** Emits raw empirical probabilities (`k/n`) with zero Bayesian smoothing and zero prudential floor, switches labels across the workbench to neutral statistical terminology (`tr_term`), hides credit-risk traffic lights, and renders uniform neutral node headers. Researchers and analysts in healthcare, biology, marketing, and social sciences work directly on unmodified empirical frequencies without fighting banking jargon or prudential adjustments.
- **`CUSTOM` (Programmatic Fail-Closed Safeguard):** Exposed strictly as an automatic classification safeguard inside `classify_governance_mode` for the Python and MCP layers (and for opened legacy projects), never as a desktop Wizard choice. Whenever a programmatic script explicitly relaxes prudential invariants (for example, supplying a `0.0003` sovereign floor or disabling smoothing while retaining a floor), TreeGov never silently labels the artifact as `BANKING`; it stamps the cryptographic SHA-256 fingerprint, workspace HUD, and every downstream export as `CUSTOM` so silent non-regulatory drift is impossible.

In practice, this two-mode desktop contract paired with fail-closed `CUSTOM` detection prevents the two classic failure modes of dual-purpose analytical tools: a bank inadvertently deploying an unvalidated statistical prototype without prudential floors, or a researcher unknowingly reporting Bayesian-smoothed and floored rates as raw empirical frequencies.

## Univariate Screening as an Auditable Bridge & Future Algorithmic Extensibility

In institutional credit scoring, decision trees rarely operate in isolation: modeling teams routinely screen hundreds or thousands of candidate predictors to select monotonic, economically interpretable variables before fitting a regulatory logistic regression scorecard. TreeGov's **Massive Univariate Screening Studio** turns that pre-modeling stage into a governed, leakage-free bridge:

- **Partitioned, Leakage-Free Screening:** Every candidate predictor is evaluated strictly from Training data under `Holdout`, leak-free per-fold imputed `K-Fold CV`, or explicitly warned `In-Sample` (`scheme="none"`), with majority-class (`> 50%`) and modal-class MRM guards plus deterministic monotonicity flags.
- **Transparent Logistic-Regression Exports (Zero `WOE`/`IV`):** Shortlisted predictors export deterministic Training-fitted features — `pd_<var>`, `node_<var>`, `bin_<var>`, and boundary-safe `logit_pd_<var>` — alongside consolidated bin tables and unified ANSI SQL (`CASE WHEN` + Training `COALESCE`), avoiding opaque `WOE`/`IV` ratios that mask extreme-tail instability or unfloored zero-event bins.
- **One-Click Promotion with Provenance:** Any shortlisted univariate tree can be promoted into an independent Workbench tab carrying immutable `UNIVARIATE` scope provenance across Summary, Gains & Risks, Rules, and exports.

The same Clean-Room discipline — explicit peer-reviewed formulas, immutable `SplitConfig` contracts, declarative `EngineRegistry` descriptors, bidirectional AST isolation, and interpreter-level black-box blocking — prepares TreeGov for disciplined growth beyond stable `v1.0`. Through the declarative `EngineRegistry`, future extensible algorithm families can be onboarded cleanly while inheriting from day one the exact same validation, active costs/priors, automated `1-SE` pruning, interactive node-level editing (`Manual Override Audit Trail`), `.tgproj` v2 persistence, rule-export, MCP, and MRM audit guarantees, without ever compromising mathematical transparency.

## Work methodology

TreeGov is developed with AI assistance under a workflow with MRM discipline:

- Methodological rigor: Design, then audit the design, then implement, then test, then document. Code is never written without first auditing the design.
- Short bursts, verification at the end of the block. The prompts for a sub-phase are grouped; the test suite is run when closing each block, not between prompts. This preserves the AI provider's cache, reduces cost, and keeps verification as a clear control point.
- Empirical verification over blind obedience. The AI assistant may report success without having executed the task. Therefore, every commit requires a green `pytest`, a clean `git status`, and a coherent `git diff --stat` before accepting the change.
- No agent runs alone for hours or days. Every change affects structural invariants (for example, the K=2 binary parity since Phase 3.1, or the `TreeModel` invariants). The human audits every sub-phase. Long-running agents have their place in disposable or low-risk projects; not in a model auditable by a regulator.
- Mandatory closure documentation. Each sub-phase closes with the synchronized update of the status, context, and audit log documents. Nothing is deferred to the next session.

## MRM Discipline in Software Development

TreeGov is not just a tool that *implements* MRM; the software itself is *built* under the same MRM discipline. This means:
- **Design before Code**: Every phase or sub-phase requires a formal design audit before a single line of code is written. The design document is the source of truth.
- **Human-in-the-Loop**: No autonomous agent runs unchecked. Every architectural decision, every state transition, and every numerical default is explicitly reviewed, challenged, and approved by the human modeller.
- **Adversarial Verification**: We assume the AI assistant can hallucinate. The AI is used as a co-auditor to challenge the human, but empirical verification (pytest, git diff, isolated environment tests) is always the final arbiter.
- **Immutable Traceability**: Every release, every change to a default, and every bug fix is documented in the audit log with its rationale, numerical impact, and regulatory citation before the commit is accepted.

## Development vs end use: two different data regimes

TreeGov is currently developed with public datasets (German Credit, UCI) and synthetic data. During development, the privacy rule is strict: no real data is ever sent to third-party AI APIs. Only *open-source* code, public documentation, and synthetic data are shared.

When TreeGov is used in production, the scenario is different: the analyst loads their own *CSV* with real data on their desktop, and the model is trained and evaluated locally. The data never leaves the analyst's machine. TreeGov has no remote server, no remote authentication, no database, and no internet connection at runtime. Alongside the desktop GUI (including the standalone **Massive Univariate Screening Studio** for credit-scoring workflows across 1,000+ predictors), TreeGov also provides a local `stdio` MCP adapter (`mcp_v3`, **42 tools**) for LLM clients — strictly local with zero network traffic or telemetry, confined exclusively under `TREEGOV_MCP_ROOT` (default `CWD`) across CSV/Parquet/SQL/JSON/XML export and scoring workflows, and protected against overwriting existing output files.

This distinction has consequences that the project explicitly assumes:

- *DEBUG logs* contain sensitive information. When training on real data, the log records PD per node, leaf distributions, real *CSV* column names, model fingerprint, and file paths. The analyst must treat them as confidential material.
- Exported *HTML* reports contain sensitive information. Gains table, classification matrix, segment counts, PD per leaf. Sharing a report is sharing part of the model.
- The sensitive data policy is treated as explicit work. TreeGov implemented the security and privacy audit block in Phase 3.7.a (`docs/security_audit.md`): log retention and cleanup, *GUI* warnings, and a document dedicated to the threat model. The audit was later extended (§0, §1.1, and §8) to cover production exports (SQL / Python / Markdown), Batch Scoring scored CSV files, `.tgproj` v2 project artifacts, and clipboard copies (TSV tables and PNG diagnostic charts).

Operational summary: during development, zero real data in AI APIs. In end use, the data remains on the analyst's desktop, under their responsibility and their institution's policies.

Note on population stability: while model training applies strict filters (e.g., excluding Indet/No Perf categories), stability monitoring (PSI/CSI) can and should be evaluated on the entire incoming population to capture true drift.

## How this maps to the design

The philosophy is not abstract: it translates into concrete design
decisions that are auditable in the source code.

- Clean-room architecture → `backend_v3/` has zero GUI imports;
  `frontend_v3/` has zero analytical logic. Enforced by bidirectional
  AST-based guardrails (`test_frontend_clean_room` and
  `test_backend_clean_room`).
- White-box mathematics → Every statistical formula is written
  explicitly, with bibliographic citations (Kass 1980, Breiman 1984,
  Loh & Shih 1997, Cochran 1954, Kish 1965, Chan, Golub & LeVeque 1983,
  Hosmer, Lemeshow & Sturdivant 2013). Expanded black-box library
  blocking (`sklearn`, `scikit-learn`, `statsmodels`, `xgboost`,
  `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`,
  `tensorflow`, `keras`) is enforced at the interpreter level by
  `backend_v3/import_guard.py` and auto-installed across `backend_v3`,
  `frontend_v3`, `mcp_v3`, and all entry points (`treegov.py`,
  `treegov_gui.py`, `treegov_mcp.py`, `scripts/validate_uci.py`).
- Native governance → `SplitConfig` is a *frozen dataclass* (immutable
  auditable evidence); `params_fingerprint` identifies every model
  uniquely; the DEBUG transactional logger records each decision.
- Declarative extensibility, active costs/priors & automated `1-SE`
  pruning → `EngineRegistry` centralizes white-box engine metadata and
  capabilities for future extensible algorithm families, while active
  misclassification costs, class priors, and Breiman automated `1-SE`
  pruning operate deterministically through the same auditable pipeline.
- Interactive node-level editing & `.tgproj` v2 persistence →
  node-level growth, split selection, manual split definition, and
  sibling reordering write every intervention to the immutable
  `Manual Override Audit Trail`, stamp canonical `<base_fp>-iN`
  fingerprints with reversible undo/redo snapshots, and persist full
  serialized trees in `.tgproj` v2 project files with live training-cache
  rehydration.
- Strict governance modes & transparent SR 11-7 validation → under
  `DEC-78`, the desktop GUI and `ModelWizard` expose strictly two
  official governance modes (`BANKING` and `RESEARCH`), while
  `classify_governance_mode` retains automatic fail-closed `CUSTOM`
  classification for Python/MCP scripts that explicitly relax prudential
  invariants (requiring `apply_jeffreys=True` and `pd_floor >= 0.0005`
  under BCBS CRE 32.4 for `BANKING`, explicitly separated from IFRS 9
  PIT accounting PDs). Both `ModelWizard` and the Massive Univariate
  Screening Studio support Holdout, stratified K-Fold CV, and exploratory
  full-dataset `scheme="none"` with non-dismissible MRM warnings
  (`UNVALIDATED — 100% Training`, `Evaluate OOS` blocked, external
  `Load OOT` available). Although born in credit risk, TreeGov opens
  seamlessly to non-banking domains (healthcare, biology, marketing, and
  social sciences) without sacrificing MRM rigor where it matters.

**Current Status:** Phases 0–9.4 completed (`v1.0.0rc10`, `943/943` tests passing, `42` MCP tools).

---
*[Leer en español](philosophy.es.md)*
