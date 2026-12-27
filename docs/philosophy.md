# TreeGov Philosophy

## The core sentence

> “Python gives you the engine. TreeGov gives you the engine, the brakes, the dashboard, the seatbelt, and the maintenance log. Which would you choose for a model that will be audited by the regulator?”

## Why does TreeGov exist?

Credit-risk analysts, econometricians, actuaries, and applied data scientists should be able to devote their time to **statistical analysis, economic interpretation, and model risk defense** — not to writing boilerplate infrastructure code and treating statistical modeling as a secondary task.

A generation of quantitative practitioners relied on classic visual decision-tree workstations to explore segments interactively and explain models clearly to risk committees, yet those tools were discontinued without replacement. General-purpose scripting libraries (`scikit-learn`, `statsmodels`, `R` packages) offer wide analytical flexibility, but they force analysts to assemble their own partitioning, diagnostics, and audit trails by hand and provide no native Model Risk Management (MRM) governance. TreeGov fills that void: it restores a visual, interactive, white-box analytical environment with native regulatory governance (**SR 11-7**, **BCBS CRE 32.4**, **EBA/GL/2017/16**, **IFRS 9**), while offering Python and local MCP interfaces for teams that also require headless automation.

## The differentiator

Governance is not an add-on bolted on after training. It is the starting point:

- Immutable model configuration and SHA-256 fingerprinting = verifiable, auditable evidence.
- Transactional audit logging = end-to-end regulatory traceability.
- White-box mathematics = explicit, citable, and hand-verifiable formulas.
- Interpreter-level blocking of black-box libraries = auditability by design.

## Technological Independence

TreeGov is a modern **Clean-Room** mathematical reimplementation derived exclusively from peer-reviewed academic literature (Kass, Biggs et al., Breiman et al., Loh & Shih) and documented classic visual tree-station methodology (circa 2001). All of its logic is white-box, guaranteeing algorithmic independence and maximum auditability: no third-party machine learning implementations, no opaque wrappers, and every formula explicit and traceable to its primary bibliographic source (see `docs/design_decisions.md` §0.5).

## Who it serves

- Credit-risk analysts and econometricians who want to spend their time on statistical analysis and risk segmentation, not programming infrastructure.
- MRM validation teams that need full mathematical transparency and reproducible audit evidence.
- Banking supervisors and regulators who demand explainability and auditability in PD and classification models.
- Actuaries, applied data scientists, and researchers across healthcare, biology, marketing, and social sciences who prefer focusing on model interpretation over plumbing code.

## Commitment

TreeGov competes on transparency, governance, and regulatory defensibility. Predictive accuracy remains important, but never at the expense of explainability and auditability. If a team needs raw black-box predictive power, they should use XGBoost. If they need a model that can be understood, challenged, and defended before a regulator, they choose TreeGov.

## Regulatory references

- **Basel (BCBS CRE 32.4):** prudential IRB PD floors ($\ge 0.05\%$ for non-sovereign exposures).
- **EBA/GL/2017/16:** specification, estimation, and validation of PD/LGD parameters.
- **IFRS 9 §5.5 / Appendix A:** deterministic staging and simplified single-period Expected Credit Loss ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$). **Methodological boundary:** in `BANKING` mode, TreeGov's leaf PD is a **generic, segment-level statistical probability of default** (empirical default rate per segment with Jeffreys Bayesian smoothing and the BCBS CRE 32.4 prudential floor for IRB rank-ordering and segmentation) — it is **not** a substitute for an institution's calibrated internal Through-the-Cycle (TTC) or unfloored Point-in-Time (PIT) PD models. Likewise, the simplified single-period ECL calculator serves strictly as an **analytical reference and sensitivity estimator** to gauge the economic impact of a segmentation scheme; it is designed to **complement or feed** an institution's governed corporate Expected Credit Loss engine (lifetime PD curves, macroeconomic scenario weighting, and internal LGD/CCF/EAD models) via auditable rules — **never to replace it**.
- **SR 11-7 / OCC 2011-12:** Supervisory Guidance on Model Risk Management.

## Bimodal Philosophy — Regulated Banking vs. Open Research

Governance modes in TreeGov are not cosmetic themes; they are explicit epistemological contracts enforced by the analytical engine and stamped onto every model, table, and export. The Desktop Workbench and 5-step modeling wizard expose strictly **two official governance modes (`BANKING` and `RESEARCH`)**, reinforced in programmatic workflows by an automatic fail-closed **`CUSTOM`** safeguard:

- **`BANKING` (Prudential Default — Desktop Workbench & Programmatic):** Enforces Jeffreys Bayesian smoothing and the BCBS CRE 32.4 non-sovereign PD floor ($\ge 0.05\%$), mandates a regulatory category and written justification ($\ge 10$ characters) for every manual branch override, gates banking-specific workflows such as simplified IFRS 9 ECL, and applies relative-to-root risk coloring. Banking validators gain a structural guarantee that unfloored or unsmoothed trees cannot slip silently into regulated credit-risk governance.
- **`RESEARCH` (Pure Statistical Mode — Desktop Workbench & Programmatic):** Emits raw empirical probabilities ($k/n$) with zero Bayesian smoothing and zero prudential floor, switches labels across the workbench to domain-neutral statistical terminology, hides credit-risk traffic lights, and renders uniform neutral node styling. Researchers in healthcare, biology, marketing, and social sciences work directly on unmodified empirical frequencies without fighting banking jargon or prudential adjustments.
- **`CUSTOM` (Programmatic Fail-Closed Safeguard):** Never presented as a desktop wizard choice; operates solely as an automatic classification safeguard for Python and MCP scripts (and opened legacy projects). Whenever a programmatic script explicitly relaxes prudential rules (for example, specifying a $0.03\%$ sovereign PD floor or disabling smoothing while retaining a floor), TreeGov never silently labels the artifact as `BANKING` — it stamps the model's SHA-256 fingerprint, workspace indicator, and every downstream export as `CUSTOM` so silent non-regulatory drift is impossible.

In practice, this two-mode desktop contract paired with fail-closed `CUSTOM` detection prevents the two classic failure modes of dual-purpose analytical tools: a bank inadvertently deploying an unvalidated statistical prototype without prudential floors, or a researcher unknowingly reporting Bayesian-smoothed and floored rates as raw empirical frequencies.

## Univariate Screening as an Auditable Bridge & Future Algorithmic Extensibility

In institutional credit scoring, decision trees rarely operate in isolation: modeling teams routinely screen hundreds or thousands of candidate predictors to select monotonic, economically interpretable variables before fitting a regulatory logistic-regression scorecard. TreeGov's **Massive Univariate Screening Studio** turns that pre-modeling stage into a governed, leakage-free bridge:

- **Partitioned, Leakage-Free Screening:** Every candidate predictor is evaluated strictly from training data under Holdout, leak-free per-fold imputed $K$-Fold cross-validation, or an explicitly warned exploratory unpartitioned mode (100% training), with majority-class ($> 50\%$) and modal-class MRM guards plus deterministic monotonicity flags.
- **Transparent Logistic-Regression Exports (Zero `WOE`/`IV`):** Shortlisted predictors export deterministic training-fitted features — `pd_<var>`, `node_<var>`, `bin_<var>`, and boundary-safe $\text{logit}(p) = \ln\!\left(\frac{p}{1 - p}\right)$ as `logit_pd_<var>` — alongside consolidated bin tables and unified ANSI SQL (`CASE WHEN` with training-set `COALESCE` defaults), avoiding opaque `WOE`/`IV` ratios that mask extreme-tail instability or unfloored zero-event bins.
- **One-Click Promotion with Provenance:** Any shortlisted univariate tree can be promoted into an independent workbench tab carrying immutable univariate scope provenance across summary diagnostics, gains and risk tables, rules, and exports.

The same Clean-Room discipline — explicit peer-reviewed formulas, immutable model specifications, a declarative white-box engine architecture, strict separation between analytical and presentation layers, and interpreter-level black-box blocking — prepares TreeGov for disciplined growth beyond stable `v1.0`. Future extensible algorithm families can be onboarded cleanly while inheriting from day one the exact same validation, active costs and class priors, automated `1-SE` pruning, interactive node-level editing with manual-override auditing, reproducible `.tgproj` project persistence, rule exports, local MCP integration, and MRM governance guarantees — without ever compromising mathematical transparency.

## Work methodology

TreeGov is developed with AI assistance under a workflow governed by MRM discipline:

- **Methodological rigor:** Design, audit the design, implement, verify empirically, and document. No code is written before the design is formally audited.
- **Short blocks with explicit verification gates:** Work is organized into coherent sub-phases, and the full verification suite is executed at the close of each block so empirical testing remains a clear, non-negotiable control point.
- **Empirical verification over blind trust:** An AI assistant can mistakenly report success without having verified every detail. Therefore, every accepted change requires a passing verification suite, a clean repository state, and a coherent diff inspection.
- **Human-supervised scope:** No autonomous agent runs unchecked for hours or days. Every change touches structural and statistical invariants (such as binary-to-multiclass parity or tree integrity constraints) and is audited by a human modeler. Long-running autonomous loops belong in low-risk prototypes, not in models that must stand up to regulatory scrutiny.
- **Mandatory closure documentation:** Every sub-phase closes with synchronized updates to status, methodology, and audit-log documentation — nothing is deferred.

## MRM Discipline in Software Development

TreeGov is not merely a tool that *implements* MRM; the software itself is *engineered* under the same MRM discipline:

- **Design before Code:** Every phase requires a formal design audit before a single line of code is written. The design specification is the source of truth.
- **Human-in-the-Loop:** No autonomous agent operates without human oversight. Every architectural decision, state transition, and numerical default is explicitly reviewed, challenged, and approved by the human modeler.
- **Adversarial Verification:** AI output is treated as fallible. AI serves as a co-auditor to challenge assumptions, while empirical verification (automated test suites, hand-calculated mathematical oracles, and isolated environment checks) is always the final arbiter.
- **Immutable Traceability:** Every release, change to a numerical default, and defect remediation is documented with its rationale, numerical impact, and regulatory citation before acceptance.

## Development vs end use: two different data regimes

TreeGov is developed exclusively with public datasets (German Credit, UCI) and synthetic data. During development, the privacy boundary is absolute: zero real data is ever sent to third-party AI APIs. Only open-source code, public documentation, and synthetic data are shared.

In end use, the regime is strictly local: the analyst loads their own portfolio data on their desktop, and every model is trained, validated, and scored locally. Data never leaves the analyst's machine. TreeGov has no remote server, no remote authentication, no external database, and zero internet traffic or telemetry at runtime. Alongside the Desktop Workbench (including the standalone **Massive Univariate Screening Studio** for credit-scoring workflows across 1,000+ predictors), TreeGov provides a local `stdio` MCP adapter (`mcp_v3`, **42 tools**) for LLM clients — strictly local, confined within `TREEGOV_MCP_ROOT` (defaults to the current working directory) across CSV, Parquet, SQL, JSON, and XML workflows, and protected against overwriting existing files.

This local regime carries practical obligations that the project addresses explicitly:

- `DEBUG` logs contain sensitive portfolio information (per-node PD estimates, leaf distributions, real column names, model fingerprints, and local file paths) and must be handled as confidential institutional material.
- Exported HTML reports contain sensitive model outputs (gains tables, classification matrices, segment counts, and leaf PDs); sharing a report shares part of the model.
- Sensitive-data handling is treated as first-class engineering work: TreeGov maintains a dedicated security and privacy audit (`docs/security_audit.md`) covering log retention and cleanup, workbench warnings, production rule exports (SQL, Python, Markdown), batch-scored CSV outputs, `.tgproj` project files, and clipboard copies (TSV tables and PNG diagnostic charts).

Operational summary: during development, zero real data in external AI APIs. In end use, data stays strictly on the analyst's machine, governed by institutional policies.

Note on population stability: while model training may apply strict population filters (for example, excluding indeterminate or no-performance observations), stability monitoring (`PSI`/`CSI`) can and should be evaluated across the full incoming population to capture genuine distribution drift.

## How this maps to the design

This philosophy is not abstract — it translates into concrete, auditable guarantees in the platform:

- **Clean-room architecture:** The analytical engine (`backend_v3/`) has zero GUI coupling, and the desktop interface (`frontend_v3/`) contains zero statistical logic — verified continuously by automated architectural checks.
- **White-box mathematics:** Every statistical formula is written explicitly and cited to its primary publication (Kass 1980, Breiman et al. 1984, Loh & Shih 1997, Cochran 1954, Kish 1965, Chan, Golub & LeVeque 1983, Hosmer, Lemeshow & Sturdivant 2013). An interpreter-level safeguard blocks `12` third-party black-box ML libraries (`sklearn`, `scikit-learn`, `scikit_learn`, `statsmodels`, `xgboost`, `lightgbm`, `catboost`, `torch`, `optbinning`, `scorecardpy`, `tensorflow`, `keras`) across every package and entry point.
- **Native governance:** Model configurations are immutable once sealed; a cryptographic SHA-256 fingerprint uniquely identifies every model; and transactional audit logging records each modeling step.
- **Declarative extensibility, active costs/priors & automated `1-SE` pruning:** A declarative white-box engine architecture prepares the platform for future extensible algorithm families, while active misclassification costs, class priors, and Breiman automated `1-SE` cost-complexity pruning run deterministically through the same auditable pipeline.
- **Interactive node-level editing & reproducible `.tgproj` project files:** Node-level growth, predictor and surrogate selection, manual split definition, and child reordering log every structural edit to an immutable manual-override audit trail, update the SHA-256 fingerprint deterministically with reversible undo/redo snapshots, and save full tree structures, rules, and imputations in `.tgproj` project files so analysts can reopen saved projects and continue interactive editing without retraining.
- **Strict governance modes & transparent SR 11-7 validation:** The Desktop Workbench and 5-step modeling wizard expose strictly two official governance modes (`BANKING` and `RESEARCH`), while programmatic Python and MCP workflows enforce automatic fail-closed `CUSTOM` detection whenever prudential rules (Jeffreys smoothing and the BCBS CRE 32.4 $\ge 0.05\%$ floor, separated from IFRS 9 PIT accounting PD) are relaxed. Both the main workbench and the Massive Univariate Screening Studio support Holdout, stratified $K$-Fold cross-validation, and an exploratory unpartitioned mode (100% training) with permanent, non-dismissible MRM warnings. Born in credit risk, TreeGov extends seamlessly to healthcare, biology, marketing, and social sciences without ever compromising MRM rigor where regulation applies.

**Current Status:** Phases 0–9.4 completed (`v1.0.0rc10`, `943/943` tests passing, `42` MCP tools).

---
*[Leer en español](philosophy.es.md)*
