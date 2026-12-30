# TreeGov Philosophy

## The Core Sentence

> “Python gives you the engine. TreeGov gives you the engine, the brakes, the dashboard, the seatbelt, and the maintenance log. Which would you choose for a model that will be audited by the regulator?”

## Why TreeGov Exists

Credit-risk analysts, econometricians, actuaries, biostatisticians, applied statisticians, applied data scientists, researchers, and independent Model Risk Management (MRM) validators should devote their time to **statistical inference, risk segmentation, economic interpretation, and regulatory defense** — not to writing boilerplate infrastructure code and treating statistical modeling as a secondary task.

A generation of quantitative practitioners relied on classic visual decision-tree workstations to explore segments interactively and explain models clearly to risk committees and scientific peers, yet those tools were discontinued without replacement. Closed proprietary corporate suites restrict methodological transparency, while general-purpose statistical libraries (`scikit-learn`, `statsmodels`, R packages) force analysts to assemble their own partitioning, diagnostics, and audit trails by hand without native MRM governance. TreeGov fills that void: it restores a visual, interactive, white-box analytical environment with native regulatory governance (**SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, **EBA/GL/2017/16**, **IFRS 9**), alongside optional Python and local MCP interfaces for automated workflows.

## The Differentiator

TreeGov's defining value-add is that it does not stop at reimplementing classical peer-reviewed statistics (`26` primary academic references): it embeds `4` international regulatory standards (**SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, **EBA/GL/2017/16**, and **IFRS 9**) directly into the mathematical estimates, governance controls, and audit trail from design time, bridging the gap between academic white-box statistics and regulated banking and credit-bureau requirements. Governance is not an add-on bolted on after training — it is the starting point:

- **Immutable model specification and SHA-256 fingerprint:** verifiable, reproducible evidence across hyperparameters, population filters, governance mode, and manual overrides.
- **Transactional audit logging:** end-to-end traceability of every analytical step.
- **White-box mathematics with embedded regulatory standards:** explicit, peer-reviewed, and hand-verifiable formulas unified natively with prudential MRM controls.
- **Interpreter-level exclusion of black-box libraries:** mathematical transparency enforced by design.

## Technological Independence

TreeGov is a modern **Clean-Room** mathematical reimplementation derived exclusively from peer-reviewed academic literature (`26` primary references, including Kass, 1980; Biggs et al., 1991; Breiman et al., 1984; Loh & Shih, 1997) and the documented methodology of classic visual decision-tree workstations, enriched natively from design time with `4` international regulatory standards (**SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, **EBA/GL/2017/16**, and **IFRS 9**). All of its statistical logic is white-box, guaranteeing algorithmic independence and maximum auditability: no third-party machine learning wrappers, no opaque heuristics, and every formula and prudential control explicit and traceable to its primary academic or regulatory source (`docs/design_decisions.md` §0.5).

## Who It Serves & Applied Disciplines

**Conceived for Banking, Built for Multiple Disciplines.** Although TreeGov was conceived for regulated credit risk, it is **not exclusive to banking**. It serves credit-risk analysts, econometricians, actuaries, biostatisticians, applied statisticians, applied data scientists, researchers, and independent MRM validators across six applied disciplines:

1. **Banking, Credit Bureaus, Credit Risk & Insurance (`BANKING`):** credit scoring, bureau score development, origination, collections, risk-based pricing, actuarial loss and claims segmentation, fraud screening, and independent MRM validation.
2. **Health, Biostatistics & Epidemiology (`RESEARCH`):** clinical patient stratification, multiclass diagnosis, prognosis, epidemiological risk factors, and interpretable triage.
3. **Applied Economics, Social Sciences & Complex Surveys (`RESEARCH`):** socioeconomic studies, demography, public policy, and survey analysis with expansion weights (Kish / Heeringa).
4. **Marketing & Market Research (`RESEARCH`):** customer segmentation, purchase propensity, churn and retention modeling, and response profiling.
5. **Biology, Agronomy, Ecology & Industrial Quality Engineering (`RESEARCH`):** multiclass biological and taxonomic classification, experimental analysis, fault diagnostics, and statistical process control.
6. **Academia & Statistical Education (`RESEARCH`):** teaching classical decision-tree methodology (Kass, Breiman et al., Loh & Shih) with transparent, hand-verifiable formulas.

## Commitment

TreeGov competes on statistical transparency, methodological rigor, and regulatory defensibility. Predictive accuracy remains important, but never at the expense of explainability and auditability. If a team needs raw black-box predictive power, it should use XGBoost or LightGBM. If it needs a decision-tree model that can be understood, challenged, reproduced, and defended before a risk committee, peer reviewer, or banking supervisor, it chooses TreeGov.

## Regulatory References

- **SR 11-7 / OCC 2011-12:** Supervisory Guidance on Model Risk Management (conceptual soundness, outcomes analysis, ongoing monitoring, and immutable governance documentation).
- **Basel (BCBS CRE 32.4):** Prudential IRB PD floors ($\ge 0.05\%$ for non-sovereign exposures).
- **EBA/GL/2017/16:** Guidelines on the specification, estimation, and validation of PD/LGD parameters.
- **IFRS 9 §5.5 / Appendix A:** Deterministic staging and a single-period reference ECL calculator ($\text{ECL} = \text{PD} \times \text{LGD} \times \text{EAD}$) in `BANKING` mode. TreeGov's segment-level statistical PD (Jeffreys-smoothed and BCBS-floored) is distinct from an institution's calibrated internal TTC or unfloored PIT accounting PD, and its simplified ECL calculator is strictly an analytical sensitivity reference meant to complement or feed — never replace — a governed corporate ECL engine.

## Bimodal Philosophy — Regulated Banking vs. Open Research

Governance modes in TreeGov are not cosmetic themes; they are explicit epistemological contracts enforced by the analytical engine and stamped cryptographically onto every model, table, and export across all six applied disciplines:

- **`BANKING` (Prudential Default — Banking, Credit Bureaus, Credit Risk & Insurance):** Enforces Jeffreys Bayesian smoothing and the BCBS CRE 32.4 non-sovereign PD floor ($\ge 0.05\%$), mandates a regulatory category and written justification ($\ge 10$ characters) for every manual branch override, enables banking-specific reference workflows such as single-period IFRS 9 ECL, and applies relative-to-root risk coloring. Validators gain a structural guarantee that unfloored or unsmoothed trees cannot slip silently into regulated credit-risk governance.
- **`RESEARCH` (Pure Statistical Mode — Health, Economics, Marketing, Biology, Engineering & Academia):** Emits raw empirical probabilities ($k/n$) with zero Bayesian smoothing and zero prudential floor, switches labels across the workbench to domain-neutral statistical terminology, hides credit-risk traffic lights, and renders uniform neutral node styling. Researchers work directly on unmodified empirical frequencies without fighting banking jargon or prudential adjustments.

This explicit two-mode contract prevents the two classic failure modes of dual-purpose analytical tools: a financial institution inadvertently deploying an unfloored statistical prototype, or a scientist unknowingly reporting Bayesian-smoothed and floored rates as raw empirical frequencies.

## Univariate Screening as an Auditable Bridge

In institutional credit scoring and applied econometrics, decision trees rarely operate in isolation: modeling teams routinely screen hundreds or thousands of candidate predictors to select monotonic, economically interpretable variables before fitting a regulatory logistic-regression scorecard or generalized linear model. TreeGov's **Massive Univariate Screening Studio** turns that pre-modeling stage into a governed, leakage-free bridge:

- **Partitioned, Leakage-Free Screening:** Every candidate predictor is evaluated strictly from training data under Holdout, leak-free per-fold imputed $K$-Fold cross-validation, or an explicitly warned exploratory unpartitioned mode (100% training), with majority-class ($> 50\%$) and modal-class MRM guards plus deterministic monotonicity flags.
- **Transparent Logistic-Regression Exports (Zero `WOE`/`IV`):** Shortlisted predictors export deterministic training-fitted features using standardized column prefixes — `pd`, `node`, `bin`, and boundary-safe $\text{logit}(p) = \ln\left(\frac{p}{1 - p}\right)$ with prefix `logit_pd` (for example, `pd_age`, `node_age`, `bin_age`, `logit_pd_age`) — alongside consolidated bin tables and unified ANSI SQL (`CASE WHEN` with training-set `COALESCE` defaults), avoiding opaque `WOE`/`IV` ratios that mask tail instability or unfloored zero-event bins.
- **One-Click Promotion with Provenance:** Any shortlisted univariate tree can be promoted into an independent workbench tab carrying immutable univariate provenance across summary diagnostics, gains tables, rules, and exports.

The same Clean-Room discipline — explicit peer-reviewed formulas, immutable model specifications, and interpreter-level black-box blocking — ensures that any future white-box algorithm families added beyond `v1.0` inherit identical validation, active cost/prior modeling, Breiman 1-SE pruning, interactive node-level editing, and MRM governance guarantees.

## MRM Discipline in Building TreeGov

Software engineering in TreeGov is secondary to statistical reliability, yet the platform itself is built under the same MRM discipline expected of regulated quantitative models:

- **Design before Code:** Every phase requires a formal methodological and structural design audit before implementation; the specification is the source of truth.
- **Human-in-the-Loop:** No autonomous agent operates unchecked. Every statistical assumption, numerical default, and invariant is reviewed, challenged, and approved by the human modeler.
- **Empirical & Adversarial Verification:** AI assistance is treated as fallible. Every accepted change requires passing the full verification suite against hand-calculated mathematical oracles and clean diff inspection.
- **Immutable Traceability:** Every release, numerical default change, and defect remediation is documented with its rationale, numerical impact, and bibliographic or regulatory citation before acceptance.

## Development vs. End Use: Two Data Regimes

TreeGov is developed exclusively with public datasets (such as UCI benchmarks) and synthetic data; during development, zero real portfolio or patient data ever enters external AI services.

In end use, the analytical regime is strictly local, with a clear boundary between offline execution and optional MCP AI-agent integration:

- **Desktop Workbench (`treegov-gui`) and Python API (`from treegov import Session`):** 100% local, offline execution with zero telemetry and zero external network traffic — data never leaves the analyst's workstation.
- **Optional Local MCP Server (`treegov-mcp`, 45 tools):** The server runs locally without outbound network access, confined to the configured workspace directory (`TREEGOV_MCP_ROOT`), with anti-overwrite protection. However, tool responses returned to an MCP client (column names, metrics, rules, or sample rows) enter the context of the LLM configured in that client. In regulated institutions, enabling AI assistants and choosing local versus authorized corporate models is governed strictly by Technology and Information Security policy.

Practical confidentiality obligations remain explicit: `DEBUG` logs, exported HTML reports, `.tgproj` project files, rule exports, clipboard copies, and batch-scored CSV or Parquet files produced from live portfolios contain sensitive model and segment information and must be handled as confidential institutional material. Technical privacy and security controls are audited in `docs/security_audit.md`.

*Note on population stability:* while model training may apply strict population filters (for example, excluding indeterminate or no-performance observations), stability monitoring (`PSI`/`CSI`) can and should be evaluated across the full incoming population to capture genuine distribution drift.

## How This Is Reflected in the Design

These principles translate into four concrete, verifiable guarantees:

- **Strict separation of calculation and interface:** Mathematical computation is completely isolated from the visual workbench and programmatic adapters, guaranteeing identical numerical outputs in the Desktop Workbench, Python, and local MCP workflows.
- **Verified white-box mathematics with native regulatory alignment:** Every statistical routine is cited to its primary publication (`26` academic references, including Kass 1980, Breiman et al. 1984, Loh & Shih 1997, Cochran 1954, Kish 1965, Chan, Golub & LeVeque 1983, Hosmer, Lemeshow & Sturdivant 2013) and coupled directly with `4` international regulatory standards (**SR 11-7 / OCC 2011-12**, **BCBS CRE 32.4**, **EBA/GL/2017/16**, and **IFRS 9**) inside the estimates, governance controls, and audit trail, while an interpreter-level safeguard blocks `12` black-box machine learning libraries across the platform.
- **End-to-end governance & reproducibility:** Immutable specifications, SHA-256 fingerprints, training-only imputation, active costs and class priors, automated Breiman 1-SE pruning, reversible node-level editing with manual-override audit trails, and `.tgproj` project persistence preserve full reproducibility without retraining.
- **Explicit bimodal validation:** Strict `BANKING` vs. `RESEARCH` contracts, Holdout and $K$-Fold cross-validation, and non-dismissible MRM warnings on unpartitioned exploratory runs ensure rigorous inference across banking, health, economics, marketing, biology, engineering, and academia.

**Current Status:** Phases 0–9.4 completed (`v1.0.0rc12`, `991/991` verification tests across `51` suites, `45` MCP tools, embedded 15-section bilingual User Manual).

---
*[Leer en español](philosophy.es.md)*
