# TreeGov — Design Decisions

**Purpose.** This document records the *implementation decisions* that
shape TreeGov's behaviour but are not derivable from the mathematical
methodology alone. It is the missing link between `docs/methodology.md`
(what the formulas are) and the actual code (what the code does). For
every decision: context, alternatives considered, what was chosen, why,
and consequences.

**Audience.** MRM auditors, project maintainers, future contributors, and
the author six months from now. It is written so that a reader who only
reads the docs — never the code — can reconstruct why the model behaves
as it does.

**Companion documents.**
- `docs/methodology.md` — mathematical formulas with citations.
- `docs/api.md` — public API surface.
- `docs/audit_log.md` — chronological log of changes.
- `docs/roadmap.md` — phase plan.

**Status.** Living document. Any decision that changes the numerical
result, the API contract, or the architectural boundaries must add or
update an entry here. Cross-reference: `.treegovrules` (governance),
`CONVENTIONS.md` (operational conventions).

---

## §0. Domain, scope and target users

TreeGov was born as a credit-risk segmentation workbench. Its internal
vocabulary, defaults, and regulatory anchors come from banking
(Basel, IFRS 9, SR 11-7). Over time, it became clear that the analytical
core is domain-agnostic — CHAID, C&RT, QUEST do not care whether the
target is "default" or "diagnosis" — but the *presentation* is
credit-specific.

This section documents the coverage of two distinct user profiles, so
that the project is honest about what it does and does not cover today.

### 0.1 Credit-risk econometrician

**Profile.** A modeller in a bank or bureau who builds segmentation
models on default/attrition/prepayment, subject to MRM review.

**Needs and current coverage (table opened at v1.0.0a1; statuses updated at
the close of Phase 7.0):**

| Need | Covered? | Where |
|---|---|---|
| Decision-tree engines (CHAID / C&RT / QUEST) | ✅ | `backend_v3/*_engine.py` |
| White-box math with citations | ✅ | `docs/methodology.md` |
| MRM governance (Basel PD floors, SR 11-7) | ✅ | `GovernanceMode.BANKING` |
| OOS evaluation (Gini, KS, HL, Brier, ROC, PR-AUC) | ✅ | `backend_v3/validation.py` |
| OOT monitoring (PSI, CSI, Gini Drop) | ✅ | `backend_v3/stability.py` |
| Gains table + classification matrix | ✅ | `backend_v3/reporting.py` |
| HTML export of reports | ✅ | `frontend_v3/reports_panel.py` |
| **Sample weighting** (biased samples from bureaus) | ✅ | Phase 3.2 |
| **Indet / Insufficient / No Perf categories** | ✅ | Phase 3.3 |
| **Multiclass targets** (low/medium/high risk) | ✅ | Phase 3.1/3.4 |
| **Cost-optimal threshold** (`docs/methodology.md` §8.6) | 🟡 | Formula documented, not implemented |
| **Monotonicity constraints** (age, income) | ❌ | Expert idea; not scheduled |
| **Champion-challenger** | ✅ | `backend_v3/scoring.py`, `Session.compare_champion_challenger` (Phase 6) |
| **Batch scoring** (apply to full portfolio) | ✅ | `backend_v3/scoring.py`, `Session.score_batch` (Phase 6) |
| **Export to production** (SQL, pure Python) | ✅ | Phase 4.0 |

**Verdict.** A credit-risk econometrician **can use TreeGov today** for
exploratory modelling, metrics validation, report generation, production
export (SQL / Python / Markdown, Phase 4.0), batch scoring (Phase 6) and a
simplified IFRS 9 / ECL calculation (Phase 7). The weighting, population
filter, multiclass and export gaps listed above were closed by Phases 3.1,
3.2, 3.3, 3.4 and 4.0, so the earlier "not yet production-ready" caveat no
longer applies to those items. What remains open for a banking deployment
is the **cost-optimal threshold** (documented only, 🟡) and
**monotonicity constraints** (not scheduled).

### 0.2 Biologist / social scientist

**Profile.** A researcher in ecology, health, or social sciences who
builds classification or regression trees on domain data. No regulatory
constraints; needs a clear, honest tool.

**Needs and current coverage:**

| Need | Covered? | Where |
|---|---|---|
| Decision-tree engines | ✅ | Same as above |
| **RESEARCH mode** (no Jeffreys, no PD floor) | ✅ | `GovernanceMode.RESEARCH` |
| **Multiclass targets** (species, diagnoses) | ✅ | Phase 3.1/3.4 |
| **Continuous targets** (regression trees) | ❌ | `TargetType.CONTINUOUS` exists but blocked by `TreeBuilder.build()` |
| **Class-imbalanced samples** | ✅ | Phase 3.2 (weighting) |
| **Regression metrics** (RMSE, MAE) | ❌ | Only binary metrics implemented |
| **Neutral vocabulary** (no "PD", "default", "bad/good") | ✅ | Phase 3.6.e |
| **Non-credit examples and datasets** | ❌ | Phase 3.6 |
| **Domain-agnostic documentation** | ❌ | This section is the first step |

**Verdict.** A biologist or social scientist **can use TreeGov for
classification in RESEARCH mode**, including multiclass targets, sample
weighting and neutral vocabulary in the surfaces covered by Phase 3.6.e.
The remaining limitations are continuous targets and regression metrics,
plus domain-specific examples and documentation beyond the public-dataset
validation. Multiclass is no longer blocked by the builder and vocabulary
is no longer uniformly credit-specific.

**Honesty rule.** The README's regulatory notice says "not fit for
banking production". We should add an equivalent note for non-credit
domains: "not yet validated outside credit risk; see §0.2 for gaps".

### 0.3 MRM as an explicit choice, not an imposition

**Decision.** Governance is an opt-in mode, not a hidden default that
silently alters the mathematics.

**Alternatives considered.**
- **(a)** Always apply MRM (Jeffreys + floor). Rejected: hostile to
  non-banking users, violates the "no silent bias" principle.
- **(b)** Never apply MRM. Rejected: hostile to banking users, no
  regulatory anchor.
- **(c)** Two explicit modes, chosen by the user, labelled in the
  fingerprint. **Chosen.**

**Consequences.**
- `GovernanceMode.BANKING` (default): Jeffreys estimator + PD floor.
  Fingerprint suffix: `BANKING`.
- `GovernanceMode.RESEARCH`: raw empirical PD `k/n`, no smoothing, no
  floor. Fingerprint suffix: `RESEARCH`.
- Custom combinations reachable through the API: fingerprint suffix
  `CUSTOM`.
- Two trees trained on the same data with different modes **never share
  the same fingerprint**. This is the MRM evidence that the choice was
  explicit.

**Note on terminology.** The Python Enum class is `GovernanceMode.BANKING`
(kept for historical fingerprint compatibility and backward compatibility).
However, in business and GUI documentation, this is referred to as
"Regulatory mode" (Modo Regulatorio) because it applies to banks, credit
bureaus, and any regulated MRM environment. The fingerprint stores the
string `BANKING`.

### 0.4 Vocabulary policy

**Decision.** Internal identifiers (class fields, function names,
parameter names) keep the credit-specific terminology for historical
and backward-compatibility reasons. External surfaces (GUI labels, doc
strings, report headers, user-facing messages) will use **neutral
vocabulary** when the user selects a non-credit domain. This policy is
implemented progressively; Phase 3.6.e is the first concrete step.

**Rationale.** Renaming internal fields (e.g., `pd_final` → `score`)
would break the public API (`docs/api.md`), invalidate cached
fingerprints, and touch every test. The cost/benefit is negative. But
presenting a biologist with a GUI label that says "PD (final)" is also
unacceptable. Hence the split: internal stays, external translates.

**Neutral-vocabulary map (draft, to be finalised in 3.6.e):**

| Internal (credit) | External (neutral) |
|---|---|
| `pd_final` | Probability |
| `bad_rate` | Event rate |
| `n_bad` | Events |
| `n_good` | Non-events |
| "gains table" | Lift table |
| "default" (example target) | Outcome |
| "PD" (display) | Probability |

**Update (09/10/2026, Fase 3.1.c).** With the introduction of
mandatory `class_labels` (see §5.7), the analyst now provides
human-readable labels for every target class. These labels are
user input; TreeGov does not impose "Malo"/"Bueno" or any other
credit-specific default. The split is thus refined: internal
identifiers stay credit-specific (backward compat, fingerprints,
tests), while external *labels* — including the labels shown in
the target-class combo, reports, and the fingerprint — become
explicit user choices. This is the first concrete step toward the
full neutral-vocabulary mode planned for Phase 3.6.e.

### 0.5 Clean-Room Development and Academic Provenance

**Declaration.** TreeGov is a *Clean Room* development: every line of
its analytical logic derives exclusively from public academic
literature (Kass 1980; Biggs, de Ville & Suen 1991; Breiman et al.
1984; Loh & Shih 1997; Cochran 1954; and the other sources listed in
the README's Academic references) and from the documented classic
tree-station standard (circa 2001, transcribed in
`docs/3.11_classic_tree_ui_reference.md`). No third-party
implementation was read, copied, ported, or decompiled: all algorithms
are explicit, auditable mathematics, each one traceable to its
bibliographic source (see `docs/methodology.md` and the per-engine
docstrings).

**Consequences.**
- There are no black-box dependencies and no third-party algorithmic
  implementations: black-box libraries are blocked at the interpreter
  level by `backend_v3/import_guard.py` (hard rule in
  `.treegovrules`).
- Every formula carries its citation in the docstring; a formula
  without a citable source does not enter the codebase.
- Any logic that cannot be traced to an explicit, auditable
  mathematical formula is forbidden (governance rule replicated in
  `.treegovrules` and `AGENTS.md`).

> **Excepción reconocida (31/10/2026):** el widget `frontend_v3/tree_map.py`
> fue sustituido por una reescritura desde cero (Fase 3.11.e) al
> detectarse un port del prototipo previo del autor. Ninguna versión
> actual del código reutiliza código del prototipo.

---

## §1. Type and contract decisions

### 1.1 `SplitConfig` has no `cut_kind` field

**Context.** A split can be geometric (threshold) or categorical
(groups of labels). It would be natural to store this as a field.

**Decision.** `cut_kind` is a **derived property** (`CutKind.THRESHOLD`
if `threshold is not None`, else `CutKind.CATEGORY_GROUPS`), not a
stored field.

**Rationale.** Storing it would allow the field to disagree with the
actual shape of the split (threshold present but `cut_kind =
CATEGORY_GROUPS`). Deriving it enforces consistency by construction.
`SplitConfig` is frozen; adding a redundant field would also make the
freeze less useful.

**Consequences.** Callers read `cfg.cut_kind` (a property, not an
attribute). No change to the invariants in `__post_init__`.

### 1.2 `SplitConfig` has no reference to its node

**Context.** A `SplitConfig` is emitted from a node during tree
construction. It would be natural to store `node_id` inside the config.

**Decision.** `SplitConfig` does **not** know which node it belongs to.

**Rationale.** The same split configuration (same predictor, threshold,
child sizes, statistic) could appear at two different nodes with
identical characteristics. Making it node-agnostic keeps the config
as a pure "candidate partition" object; the *tree* holds the topology.

**Consequences.** Iterating over a `TreeModel` returns
`(node, split)` pairs. `SplitConfig` alone never locates itself.

### 1.3 `SplitConfig` invariants validated in `__post_init__`

**Context.** A malformed split (e.g., threshold and branches both
defined, negative degrees of freedom, `child_ns` sum exceeding
`parent_n`) would poison the tree downstream.

**Decision.** Every invariant is validated **at construction**, not
later.

**Rationale.** Fail-fast is a governance rule of the project. A
`SplitConfig` that exists is a `SplitConfig` that satisfies every
contract. Any downstream code can assume the invariants hold without
re-checking.

**Consequences.** Construction is slightly slower (negligible for the
volumes involved). Any buggy engine that tries to emit an invalid split
crashes immediately, with a message that pinpoints the cause. This is
documented in the class docstring.

### 1.4 Frozen dataclasses everywhere

**Context.** `SplitConfig`, `TestResult`, `TreeNode`, `TreeModel`,
`OOSMetrics`, `PSIReport`, `CSIReport`, `GiniDropReport`, `OOTReport`,
`GainsRow`, `GainsTableResult`, `ClassificationMatrix`, `PruneStep`,
`MergeStep`, `MergeDiagnostics`, `QuestSelection`, `SurrogateSplit`,
`ImputationSpec` — all frozen.

**Decision.** Immutability is a project-wide rule.

**Rationale.** (a) Hashability is required for `params_fingerprint`
construction. (b) Determinism requires that two trees built with the
same inputs be equal (`==`) by structural comparison. (c) MRM
traceability: an artefact, once emitted, cannot be silently mutated by
downstream code.

**Consequences.** Every update produces a new object (`dataclasses.replace`).
This is the reason `SessionState` transitions use `replace` (see
`session_state.py`).

---

## §2. Engine decisions — CHAID

### 2.1 Pair p-value computed on the 2×K pair sub-table

**Context.** During iterative merging, at each step we need a p-value
for each *pair* of current groups. Two natural choices:
- **(a)** Compute the p-value on the full (r × K) table, collapsing
  the other groups somehow.
- **(b)** Compute the p-value on the **2×K sub-table of the two groups
  being considered**, ignoring the other groups.

**Decision.** **(b)** — pair p-value on the 2×K sub-table.

**Rationale.** This is the Kass (1980) convention and it is replicated
by classic CHAID implementations. It isolates the association between
the two candidate groups, free from interference by the rest of the
table. Using (a) would require deciding what to do with the other
groups (average them? keep them? exclude them?), each with a different
interpretation.

**Consequences.** The merge step is well-defined and deterministic.
Documented in `chaid_engine.py` module docstring. Reference: Kass
(1980), *Applied Statistics* 29(2):119-127.

### 2.2 Cochran forced merges counted in c → r

**Context.** Cochran's rule (1954) triggers *forced merges* to satisfy
the expected-frequency condition of χ². Question: do forced merges
count for the Bonferroni multiplier `M(c, r)` computed **after** the
merging process ends?

**Decision.** **Yes** — forced merges count.

**Rationale.** The Bonferroni multiplier corrects for the number of
ways the original `c` categories could have ended up in `r` groups. A
forced merge is still a merge: the final `r` reflects the total number
of groups, regardless of *why* each merge happened. Excluding forced
merges would undercorrect the FWER.

**Consequences.** The final `p_value_adjusted` correctly reflects the
full search space. Documented in `chaid_engine.py`; no change to
`methodology.md` yet (this is one of the items to add in Phase 3.0.c).
Reference: Cochran (1954), *Biometrics* 10(4):417-451.

### 2.3 Exhaustive CHAID includes step 0

**Context.** Exhaustive CHAID merges pairs until only 2 groups remain,
recording a history of every intermediate state. The question is
whether the *unmerged* state (step 0) participates in the final
selection.

**Decision.** **Yes** — step 0 participates, with `M = 1` (no merges,
no correction).

**Rationale.** If the unmerged partition has the smallest adjusted
p-value, it means the predictor is *already* maximally associated with
the target without any merging. Excluding step 0 would force at least
one merge, distorting the result. This is the correct reading of
Biggs, de Ville & Suen (1991).

**Consequences.** A predictor can win with `n_merges = 0`. The
`bonferroni_multiplier` for that case is 1. Documented in
`chaid_engine.py`. Reference: Biggs, de Ville & Suen (1991), *Journal
of Applied Statistics* 18(1):49-62.

---

## §3. Engine decisions — C&RT

### 3.1 `min_impurity_decrease` default = 1e-9

**Context.** Impurity gain `ΔI` must exceed a threshold to justify a
split. The default is `1e-9`.

**Alternatives considered.**
- **(a)** `0` — accept any positive gain. Rejected: floating-point
  noise could accept a split with `ΔI = 1e-17` that has no analytical
  meaning.
- **(b)** A "sensible" threshold like `1e-6` or `1e-3`. Rejected: any
  choice would be arbitrary and domain-specific; users with different
  needs would have to override it anyway.
- **(c)** `1e-9` — near-zero but well above floating-point noise.
  **Chosen.**

**Rationale.** The parameter must exist for users to tune, but the
default should be "any mathematically meaningful gain is accepted".
`1e-9` is the smallest round value comfortably above the noise floor
for the sums-of-squares operations C&RT performs on typical credit
data sizes.

**Consequences.** Documented in `crt_engine.py` constructor and
docstring. Not added to `methodology.md` yet (item for Phase 3.0.c).

### 3.2 Surrogate agreement — quadrant identity

**Context.** A surrogate split on predictor `B` replicates the primary
split on predictor `A`. The agreement is the fraction of rows where
both assignments match (or both flip). Computing this requires counting
four quadrants: `(primary L/R) × (candidate L/R)`.

**Decision.** The four quadrants are computed explicitly and must
satisfy the identity:

    q_ll + q_lr + q_rl + q_rr = n_used

where `q_ab = |P_<a> ∩ C_<b>|` (P = primary, C = candidate).

**Rationale.** This is the source of a **critical bug** found in an
audit during Phase 1.2: a confusion of `q_lr` and `q_rl` inflated
agreement on asymmetric 2×2 tables. The fix rewrote the computation
with explicit quadrants. Making the identity an invariant in the code
prevents regression.

**Consequences.** The identity is documented in `crt_engine.py`. Test
suite includes explicit asymmetric fixtures that would fail if the
quadrants were confused again. See `docs/audit_log.md` entry of the
Phase 1.2 audit.

### 3.3 Surrogate retention rule

**Context.** Not every candidate that "sort of agrees" with the primary
should be kept as a surrogate. Keeping weak surrogates pollutes the
model.

**Alternatives considered.**
- **(a)** Keep any candidate with `agreement > 0.5`. Rejected: 0.5 is
  the trivial benchmark (predict all rows to the majority side of the
  primary); anything below has no information.
- **(b)** Keep any candidate with `agreement > majority_to_beat`,
  where `majority_to_beat = max(n_L, n_R) / n_used` of the primary.
  **Chosen.**

**Rationale.** The "majority rule" is the trivial baseline: always
predict the child that has more rows. A surrogate is only useful if it
*beats* this trivial rule. This is Breiman et al. (1984), §5.3.

**Consequences.** On highly asymmetric primaries (e.g., 90/10 split),
`majority_to_beat` is 0.9 — a hard threshold. On balanced primaries,
the threshold is close to 0.5. Documented in `crt_engine.py`.
Reference: Breiman et al. (1984), *Classification and Regression
Trees*, §5.3.

---

## §4. Engine decisions — QUEST

### 4.1 Bonferroni family M = 2J (vs canonical J) — CONFIGURABLE

**Context.** QUEST (Loh & Shih 1997) selects a variable via a
family-wise correction: `α / J`, where `J` is the number of predictors.
TreeGov's implementation runs **two** families of tests:
1. Tests on means/association (F or χ²).
2. Robust tie-breaker tests on variances (Brown-Forsythe).

**Alternatives considered.**
- **(a)** Canonical Loh & Shih: `M = J` (one family). Rejected as the
  default: would not correct for the second family.
- **(b)** TreeGov: `M = 2J` (two families, conservative). **Chosen as
  default.**

**Decision.** Default `M = 2J`. **This decision is now on the list
for Phase 3.0.g**, which will expose it as a parameter
`bonferroni_family: int = 2` (canonical: 1). Users needing the strict
Loh & Shih behaviour will set `bonferroni_family = 1`.

**Consequences.** TreeGov's QUEST is currently **more conservative**
than the canonical algorithm. It requires a stronger signal to select
a variable. Documented in `quest_engine.py`. This is one of the four
"canonical vs TreeGov" decisions identified in the Phase 3.0 audit.

### 4.2 Nominal high-cardinality — rate-based heuristic (vs dummies+LDA) — CONFIGURABLE

**Context.** For a nominal predictor with K > 10 categories, enumerating
all `2^(K-1) - 1` binary partitions is computationally infeasible.
Loh & Shih (1997) propose a different route (dummies + LDA).

**Alternatives considered.**
- **(a)** Canonical: dummies + LDA. Rejected: inconsistent with the
  rest of the codebase (C&RT already uses the rate-based heuristic);
  also adds a new statistical dependency (LDA) that would need its own
  documentation and audit.
- **(b)** Heuristic by class rate, sorted descending, cuts between
  adjacent positions. **Chosen.**

**Decision.** Rate-based heuristic. **Exposed in Phase 3.0.g** as
`nominal_high_card: str = "rate"` (canonical value `"dummies_lda"` is
reserved in the signature and raises `NotImplementedError` in v1; only
`"rate"` is implemented).

**Consequences.** The result for K > 10 differs from canonical QUEST.
Documented as a fidelity note in `quest_engine.py`. This is one of the
four "canonical vs TreeGov" decisions.

### 4.3 QDA root restricted to inter-means interval — CONFIGURABLE

**Context.** The QDA cutpoint is the root of a quadratic equation.
When both roots exist, the code accepts only roots in
`[min(m0, m1), max(m0, m1)]` — the interval between the two class
means.

**Alternatives considered.**
- **(a)** Canonical (Loh & Shih 1997): accept any real root.
- **(b)** Restrict to the inter-means interval. **Chosen.**

**Rationale.** A root far outside the inter-means interval produces a
cutpoint that does not respect the natural ordering suggested by the
data — practically, it would generate extreme cuts like "90% of the
data goes left". The restriction is a defensive choice, operational
rather than optimal.

**Consequences.** Some valid canonical roots are discarded; the code
falls back to the weighted midpoint in those cases. **On the list for
Phase 3.0.g** as `qda_root_restriction: bool = True` (canonical:
`False`). This is one of the four "canonical vs TreeGov" decisions.

### 4.4 Empirical priors π_k = n_k / N

**Context.** The QDA cut uses class priors. Two natural choices:
uniform (`π_k = 1/K`) or empirical (`π_k = n_k / N`).

**Decision.** Empirical priors.

**Rationale.** In credit scoring, the class proportions carry real
information (event rate is a business quantity). Using uniform priors
would ignore this. This is the natural reading of Loh & Shih (1997),
which assumes the sample reflects the population. The same reasoning
applies outside credit: the sample proportions are informative unless
there is an explicit reason to believe otherwise.

**Consequences.** The QDA boundary shifts toward the majority class,
consistent with the empirical prior. Documented in `quest_engine.py`.

### 4.5 QUEST multiclass extension — Stage 1 (K-group F) and Stage 2 (Gini sweep)

**Context.** QUEST (Loh & Shih 1997) is strictly binary in its
canonical formulation: Stage 1 uses a two-group ANOVA F (continuous
predictors) or a c×2 Pearson χ² (nominal), and Stage 2 uses a
univariate QDA cut. Phase 3.4.b opens QUEST to K ≥ 3 classes. Both
stages require an extension.

**Alternatives considered.**

- *Stage 1, one-vs-rest F*: K separate binary F-tests, take the minimum
  p-value. Rejected: multiplies the multiple-testing surface and breaks
  the Bonferroni correction logic in `_mk_selection`.
- *Stage 1, χ² for all predictors*: reject continuity, treat every
  predictor as nominal. Rejected: discards the ordinal/continuous
  structure of the predictor.
- *Stage 1, K-group F*: natural generalisation of the ANOVA F to K
  groups. Adopted.
- *Stage 2, multivariate QDA*: K×K covariance matrices. Rejected:
  introduces new mathematics not covered by `methodology.md`, breaks
  the univariate-split promise of QUEST.
- *Stage 2, one-vs-rest QDA*: K binary cuts per node. Rejected:
  breaks the single-cut-per-node promise.
- *Stage 2, Gini reduction sweep*: find the best binary cut for K
  classes, identical to what C&RT does. Adopted.
- *Tie-breaker, one-vs-rest Brown-Forsythe*: rejected, same
  multiplicity problem as one-vs-rest F.
- *Tie-breaker, K-group Brown-Forsythe*: natural generalisation of
  Levene's test. Adopted.

**Decision.** Two documented extensions, both preserving the K=2 parity
invariant.

- **Stage 1**. Replace the two-group F-test with the K-group F-test
  `F = (SSB / (K − 1)) / (SSW / (N − K))`. For K = 2 this reduces
  exactly to the current binary F. The nominal χ² is unchanged in
  form: it already operates on a c × K table.
- **Stage 1 tie-breaker**. Replace two-group Brown-Forsythe with the
  K-group version (Levene's z-scores, K-group ANOVA).
- **Stage 2**. Bifurcate by K:
  - K = 2 → existing QDA path (parity invariant).
  - K > 2 → Gini reduction sweep over the selected predictor.
    Continuous/ordinal: midpoints between consecutive distinct values.
    Nominal with k_cats ≤ 10: exhaustive over 2^(k_cats−1)−1 binary
    partitions (same kernel as C&RT). Nominal with k_cats > 10:
    rate-based heuristic on the modal class of the node (same
    convention as `crt_engine._rates_cls`).
- **New method `QuestEngine._gini_sweep_numeric`** duplicates ~12 lines
  of the sweep kernel in `CrtEngine._sweep_values`. Deliberate:
  deferred debt (extract to `backend_v3/tree_kernels.py` only if a
  third engine needs the same kernel).
- **No new fingerprint field**. The multiclass behaviour is a property
  of the model, not a configuration toggle. Already captured by
  `class_labels` / `n_classes` (Phase 3.1).

**Rationale.** K-group F is the natural generalisation preserving the
"predictor discriminates between classes" reading without new machinery.
The Gini sweep makes Stage 2 "find the best binary cut for K classes",
identical to C&RT; coherent with the tree builder's binary-split-per-node
contract.

**Fidelity note.** Documented deviation from canonical Loh & Shih (1997),
which is strictly binary. Mirrors the existing fidelity notes in §4.1
(Bonferroni family), §4.2 (nominal high-card), §4.3 (QDA restriction).

**Consequences.**

- QUEST produces valid K>2 trees through the same Session pipeline as
  CHAID and C&RT.
- `Session.train` no longer blocks any engine on class count.
- Downstream metrics (`validation.py`, `reporting.py`, `stability.py`)
  continue to block K>2 until Phase 3.5.
- K=2 parity verified by `test_quest_binary_parity_after_3_4`.
- `_prepare` relabels classes locally within each sub-node, avoiding
  empty columns that `pearson_chi2` rejects.

**References.**

- Loh, W.-Y. & Shih, Y.-S. (1997). *Statistica Sinica* 7(4), 815-840.
- Breiman, L. et al. (1984). *Classification and Regression Trees*.
- `docs/methodology.md` §3.8.
- `docs/3.4_design_multiclass_crt_quest.md` §3.1–§3.3.
- `docs/audit_log.md` 12/10/2026 (3.4.b).

---

## §5. Tree builder decisions

### 5.1 `min_child_size` as absolute floor per branch

**Context.** A split is only accepted if every child branch has at
least `min_child_size` rows. Alternatives:
- **(a)** Reject the split if any branch is too small (absolute floor).
- **(b)** Merge small branches with their siblings and retry.

**Decision.** **(a) Absolute floor.** If any child is too small, the
split is rejected entirely, and the node becomes a leaf.

**Rationale.** Merging small branches would produce "phantom" splits
that no longer respect the engine's mathematical criterion (the merged
partition was not what the engine proposed). Silent post-processing
would corrupt the audit trail: the code would report a split, but the
split as implemented would not match the split as computed.

**Consequences.** Trees are more conservative in their lower levels
(some potential splits are simply not taken). This is documented in
`tree_builder.py` and is one of the items to add to `methodology.md` in
Phase 3.0.c.

**Note on weighting.** Today, `min_child_size` counts rows. When
sample weighting is added in Phase 3.2, the question "does
`min_child_size` measure row count or weight mass?" will need an
explicit answer. Working hypothesis: row count (physical minimum for
statistical validity), with a possible future `min_child_weight`
parameter for weighted minima.

### 5.2 `TreeNode.pd_final` is a tuple (was scalar)

**Context.** `pd_final` is the operational probability vector for a
leaf. Before 3.1 it was typed `float` and restricted TreeGov to
binary targets.

**Decision (post 3.1).** `pd_final` is typed `tuple[float, ...]`,
one component per target class, in canonical order (index 0 =
`target_class`). The same applies to `pd_jeffreys` and `n_events`.

**Historical rationale (Phases 0/1).** Phase 0/1 was designed for
binary credit-risk modelling, where scalar PD dominates. Multiclass
was deferred: the engines supported it (CHAID uses χ² with K
classes; C&RT uses Gini impurity with K classes) but the container
(`TreeBuilder`, `TreeNode`) did not.

**Rationale for the change (Phase 3.1.a).** The biggest obstacle to
multiclass support — and, by extension, to non-credit use — was the
scalar `pd_final`. Phase 3.1.a converted it to a tuple, added a new
field `TreeNode.class_labels` (human-readable label per class), and
adapted every downstream consumer (`validation`, `reporting`,
`stability`, `tree_view`). The invariant `sum(pd_final) == 1` is
enforced at construction (`TreeModel.__post_init__`).

**Backward compatibility (K = 2).** For a binary target with
`target_class=1`, the tuple is `(pd_0, pd_1)` and `pd_final[0]` is
numerically identical to the pre-3.1 scalar. Consumers that read
`pd_final[0]` see no change.

**Consequences.** Non-binary targets are now reachable through the
tree-building pipeline (subject to engine restrictions; see §5.3).
Non-credit use (biology, social sciences) is unblocked at the
container level. Consumer code that read `pd_final` as a scalar must
read `pd_final[0]`.

### 5.3 `target_type` allows BINARY `{0,1}` or CATEGORICAL K≥3

**Context.** `TargetType` (see `types.py`) has three values: BINARY,
CATEGORICAL, CONTINUOUS. The engines handle all three. Before 3.1,
`TreeBuilder.build()` raised `ValueError` if `set(y) != {0, 1}`.

**Decision (post 3.1).** `TreeBuilder.build()` accepts:
- **BINARY** with strict encoding `{0, 1}` (K = 2).
- **CATEGORICAL** with any encoding, K ≥ 3 (multiclass).

It rejects:
- K < 2 (constant target, no split value).
- NaN in the target.
- BINARY with encoding different from `{0, 1}` (e.g., `{1, 2}` or
  `{-1, 1}`), for the same reason documented in §10.1 (the K=2
  binary parity invariant).

`TargetType.CONTINUOUS` remains blocked at the builder level
(regression trees deferred to a future phase).

**Rationale.** The non-negotiable invariant of Phase 3.1 (§10.1 of
`docs/3.1_design_multiclass.md`) is that a binary model with
`target_class=1` be **numerically identical** to the pre-3.1 model.
That invariant is guaranteed only if the binary encoding stays
strictly `{0, 1}`. For K ≥ 3, there is no pre-3.1 behaviour to
preserve, so any encoding is accepted.

**Reconciliation note (09/10/2026).** The original 3.1 design said
the binary validation would be "relaxed to K ≥ 2". During
implementation (Pasos 4.1-4.6) it was decided to **keep binary
strict at `{0, 1}`** and to **open multiclass only for K ≥ 3**. This
is stricter than the original design, not more permissive. The
K ≥ 3 case is genuinely new; the K = 2 case is deliberately
unchanged.

**Consequences.** A binary target that is not encoded as `{0, 1}`
must be recoded before `fix_spec`. This is documented in the error
message raised by `fix_spec`. A multiclass target with any encoding
is accepted.

**Deferred to a future phase.** Continuous regression targets
(`target_type=CONTINUOUS`), pending a decision on which metric to
attach to a leaf's "prediction" (mean? median? quantile?).

### 5.4 `grow_full` mode (`max_depth=None`)

**Context.** A tree needs a stopping rule. `max_depth` is one.
Alternative: grow until `min_child_size` blocks further splitting.

**Decision.** Both. `max_depth = None` triggers `grow_full`, which
grows until `min_child_size` stops the process. `max_depth` with a
positive integer triggers pre-pruning.

**Rationale.** `grow_full` exists to **feed the cost-complexity
pruning** (`pruning.py`): a pruned tree only makes sense if the
original tree is deep. Without `grow_full`, users cannot use pruning
effectively.

**Consequences.** This mode was promised in the docstring since Phase
1.2 but was broken: `TreeBuilder.__init__` called `int(max_depth)`
unconditionally, so `None` raised `TypeError`. The bug was found and
fixed in Phase 2.1 (see `audit_log.md`). Test
`test_grow_full_max_depth_none` covers it.

### 5.5 BFS growth with FIFO queue

**Context.** Tree construction can be depth-first (DFS, stack) or
breadth-first (BFS, queue).

**Decision.** BFS with a FIFO queue. `node_id` is assigned level by
level, in the order nodes are expanded.

**Rationale.** BFS yields a **deterministic, level-contiguous numbering**
convention: node 0 is the root, nodes 1..k are depth-1, and so on. This
makes the tree easy to inspect, easy to serialize, and easy to compare
between runs. DFS would produce a numbering that depends on child
ordering, less natural for auditing.

**Consequences.** Deep trees allocate more memory before producing
leaves (BFS holds all frontier nodes). For the sizes TreeGov handles
(thousands to hundreds of thousands of nodes), memory is negligible.
Documented in `tree_builder.py`.

### 5.6 Fingerprint includes `engine_params` and `governance_mode`

**Context.** The `params_fingerprint` is a 16-hex sha256 digest
identifying a model. Question: what exactly is hashed?

**Decision.** The fingerprint payload includes:
- method (CHAID, CRT, etc.);
- `engine_params` (all non-underscore, non-callable attributes of the
  engine instance);
- the spec (`{name: PredictorType.name}`);
- `max_depth`, `min_child_size`;
- `governance_mode` (effective: BANKING / RESEARCH / CUSTOM);
- `apply_jeffreys`, `pd_floor`;
- `seed`.

**Rationale.** Two trees with different hyperparameters, specs, or
governance modes are **different models**, even if trained on the same
data. The fingerprint must reflect this. Otherwise, an auditor could
mistake two substantively different models for the same one.

**Consequences.**
- Adding a new parameter to any engine automatically changes the
  fingerprint of future models.
- Changing governance mode changes the fingerprint even with identical
  data and parameters. This is intentional (see §0.3).
- The fingerprint is 16 hex (64 bits), not the full sha256 digest. This
  is documented in §10.1.

**Reference.** See `tree_builder.py::_fingerprint`.

### 5.7 `class_labels` is mandatory in `TreeBuilder` and `Session.fix_spec`

**Context.** When a tree is trained on a multiclass target, the
reports (gains table, confusion matrix), the GUI, and the fingerprint
all need a human-readable label for each class. A generic default
("Class 0", "Class 1") would be neutral but unhelpful. A silent
default drawn from the data ("0", "1") would be even worse: it hides
the analyst's semantic intent.

**Alternatives considered.**
- **(a)** No labels; derive them as `str(class_value)`. Rejected:
  unhelpful and hides intent.
- **(b)** Generic default `"Class {i}"`. Rejected: same problem.
- **(c)** Mandatory explicit labels from the analyst. **Chosen.**

**Decision.** `class_labels` is a mandatory keyword-only parameter in
both `TreeBuilder.__init__` and `Session.fix_spec`. It is a mapping
from every observed class value to a non-empty string. Missing keys,
extra keys, or non-string/empty labels raise `ValueError`. Duplicate
labels are allowed but produce a `WARNING` in the log.

**Rationale.** Making `class_labels` mandatory forces the analyst to
think about the semantics of each class at configuration time. This
mirrors the decision made for `target_class` (§5.6 and the parallel
reasoning in `docs/3.1_design_multiclass.md` §1bis). The labels are
domain-neutral: TreeGov does not impose credit-specific or
domain-specific values.

**Fingerprint.** The `class_labels` enter the `params_fingerprint`
payload (as a tuple of strings, in canonical order). Two trees with
the same data and hyperparameters but different labels produce
different fingerprints. Rationale: labels appear in reports and are
part of the model artefact identity.

**Consequences.**
- `Session.fix_spec` calls without `class_labels` fail with
  `TypeError` (missing required argument).
- The wizard (Phase 3.1.e) offers the observed classes with editable
  labels and row counts; the analyst confirms the mapping before
  training.
- Downstream consumers (`reporting`, `tree_view`) read
  `TreeNode.class_labels[c]` and `TreeModel.class_labels[c]` to
  display human-readable labels.
- Fingerprints computed before 3.1.c will not match those computed
  after, on the same data. Acceptable at v1.0.0a1 (alpha; no
  production models).

**Reference.** `docs/3.1_design_multiclass.md` §1bis.1 (target_class
mandatory), §1bis.2 (class_labels mandatory), §7.1 (fingerprint
changes).

---

## §6. Splitting and imputation

### 6.1 Hamilton-Hare largest remainder for stratification

**Context.** Splitting a dataset into train/test while preserving the
target distribution exactly (up to integer rounding) requires an
algorithm. Alternatives:
- **(a)** Random split with `train_test_split`. Rejected: introduces
  rounding noise in class proportions.
- **(b)** Round each class proportion. Rejected: independent rounding
  can over- or under-allocate the total.
- **(c)** Hamilton-Hare largest remainder. **Chosen.**

**Decision.** Hamilton-Hare per stratum: floor each ideal quota, then
distribute the remainder to the strata with the largest fractional
part (ties by ascending class code → deterministic).

**Rationale.** This is the exact-stratification convention used in
electoral apportionment. In credit scoring, the event rate in train
must match the population — it is a regulatory expectation (SR 11-7).
Random splits or naive rounding introduce drift that would be visible
in the audit trail.

**Consequences.** `stratified_split` returns positional indices
covering `0..N-1`; the train event rate matches the population rate
exactly when the allocation is feasible. Documented in
`backend_v3/splitting.py`. Deterministic given the seed.

### 6.2 Train-only imputation (anti-leakage)

**Context.** Missing values must be imputed with *something*. The
question is: which fold's statistics should feed the imputation?

**Alternatives considered.**
- **(a)** Compute means/modes over the full dataset. Rejected: data
  leakage. The model would "see" test-set information before
  evaluation.
- **(b)** Compute means/modes only on the training fold, apply the
  same values to test/OOS/OOT. **Chosen.**

**Rationale.** Anti-leakage is a hard rule in ML pipelines and a
regulatory requirement (SR 11-7). Computing statistics on data that
will later evaluate the model is a silent inflation of performance.

**Consequences.**
- `TrainOnlyImputer.fit` is called only on `X_train`.
- `transform` applies the fitted rules to any fold without
  recalculating.
- The imputer instance is retained in the `Session` cache so that
  `load_oot` can reuse it.
- Documented in `imputation.py` docstring and in `methodology.md` §5.

### 6.3 Mode tie-breaking — orderable → smallest, otherwise first-seen

**Context.** When the mode is tied between two or more labels, the
choice must be deterministic. Alternatives:
- **(a)** Use pandas' internal order. Rejected: not contractual;
  changes between pandas versions.
- **(b)** Sort labels and pick the first. Works only if labels are
  comparable.
- **(c)** Fall back to first-seen order when labels are not
  comparable. **Chosen.**

**Decision.** If labels are orderable (e.g., strings, numbers), pick
the smallest. If not (e.g., mixed types), pick the first one in the
order of appearance in the series.

**Rationale.** The fallback preserves determinism without imposing a
comparison that may raise `TypeError`. The "order of appearance" is
stable and reproducible.

**Consequences.** Documented in `imputation.py::_mode`. The behavior
is stable across pandas versions.

---

## §7. Validation and stability

### 7.1 Gini = 2·AUC − 1 convention

**Context.** Three different "Gini" conventions coexist in the credit
industry:
1. `Gini = 2·AUC − 1` (range −1 to 1).
2. `Gini = AUC − 0.5` (range −0.5 to 0.5).
3. The economic Gini coefficient (income inequality).

**Decision.** Convention 1 — `Gini = 2·AUC − 1`.

**Rationale.** This is the standard convention in credit scoring and
banking MRM (Siddiqi 2006). Using a different one would confuse
auditors and produce numbers that do not match industry reports.

**Consequences.** All internal Gini values follow this convention.
Documented explicitly in `methodology.md` §8.1 and in
`validation.py`. Confusion between the three conventions is common in
the industry; documenting the choice is an MRM traceability
requirement.

### 7.2 Hosmer-Lemeshow: `pi_g` clipped to [1e-15, 1-1e-15]

**Context.** Hosmer-Lemeshow divides the sample into G groups and
computes, per group, `π_g = mean(p_i)` and the χ²-like statistic:

    H = Σ_g (O_g − N_g π_g)² / [N_g π_g (1 − π_g)]

If `π_g` is exactly 0 or 1, the denominator is zero.

**Alternatives considered.**
- **(a)** Skip the group. Rejected: loses information, changes G.
- **(b)** Clip `π_g` to `[1e-15, 1−1e-15]`. **Chosen.**

**Rationale.** A model that predicts π = 0 or π = 1 for a group is
itself suspect; clipping keeps the statistic computable without
silently discarding the group. `1e-15` is above floating-point epsilon
but below any analytically meaningful probability.

**Consequences.** The HL statistic is always finite. Documented in
`validation.py` (constant `_HL_EPS`). Item to add to
`methodology.md` §8.3 in Phase 3.0.c.

> **Actualización (20/11/2026, Bloque 2F — ver §32):** `_HL_EPS` se
> ajusta de `1e-15` a `1e-6` (con `WARNING` al recortar y contribución
> exacta `0.0` cuando el grupo está perfectamente calibrado en los
> extremos `pi_g == 0, O_g == 0` o `pi_g == 1, O_g == N_g`), la
> agrupación preserva bloques de empates (invariante al orden de filas)
> y los grados de libertad fuera de muestra pasan a `hl_df = G_eff`
> (Hosmer, Lemeshow & Sturdivant 2013, *Applied Logistic Regression*,
> 3.ª ed., §5.2.2). Ver `§32`.

### 7.3 PR-AUC as step-wise Average Precision

**Context.** Precision-Recall AUC admits multiple definitions
(trapezoidal, step-wise, interpolated).

**Decision.** Step-wise Average Precision, without trapezoidal
interpolation:

    AP = Σ_i (R_i − R_{i−1}) · P_i

**Rationale.** Davis & Goadrich (2006) show that linear interpolation
between operating points of a PR curve is incorrect (the interpolated
points are not achievable by any threshold). The step-wise sum is the
correct estimator for the expected precision under the empirical
distribution.

**Consequences.** TreeGov's `pr_auc` matches the standard definition
used by `sklearn.metrics.average_precision_score`, though the two
implementations are independent. Documented in `validation.py` and in
`methodology.md` §8.x (item to add in Phase 3.0.c). Reference: Davis
& Goadrich (2006), ICML.

### 7.4 PSI clip ε=1e-4 without renormalization — CONFIGURABLE

**Context.** The PSI (Population Stability Index) formula:

    PSI = Σ_k (p_act,k − p_exp,k) · ln(p_act,k / p_exp,k)

has a logarithm. When `p_act` or `p_exp` is 0 (e.g., a bin present in
train but not in OOT, or vice versa), the log is undefined.

**Alternatives considered.**
- **(a)** Clip and renormalize the probabilities to sum to 1.
  Rejected: hides the fact that a bin vanished, which is itself
  information (potential drift).
- **(b)** Clip without renormalizing. **Chosen.**

**Decision.** Clip ε = 1e-4, no renormalization.

**Rationale.** If a bin present in train disappears in OOT, the
correct signal is "this bin's probability dropped to ~0", not "the
distribution is unchanged except slightly renormalized". Renormalizing
would dilute the drift signal, which is precisely what PSI is meant to
detect.

**Consequences.** The overall PSI is slightly larger than under a
renormalized definition when bins vanish. The scale error is
negligible compared to the 0.10 / 0.25 thresholds when bins are
non-empty. **On the list for Phase 3.0.g** as
`psi_renormalize: bool = False` (canonical: `True`). Documented in
`stability.py`. Reference: Siddiqi (2006).

### 7.5 CSI deciles learned on train; open first/last bins

**Context.** CSI (Characteristic Stability Index) is PSI computed per
covariate. Continuous covariates must be binned. Question: how many
bins, and where are the cut points learned?

**Decision.**
- Cut points are the **deciles learned on the training partition**.
- The first and last bins are open (`−inf` and `+inf`) so that
  out-of-range OOT values land in the extreme bins instead of being
  silently dropped.
- For nominal covariates, categories observed in train define the bins;
  unseen OOT categories go into `<OTHER>` with `p_expected = ε`.

**Rationale.** Learning the bins on train is the anti-leakage rule
(see §6.2). Open extreme bins are a policy decision: an OOT value
outside the train range is genuine drift and should contribute to the
CSI, not vanish.

**Consequences.** CSI is always well-defined for continuous
predictors, and the extremes of the OOT distribution are captured.
Documented in `stability.py`.

### 7.6 `unseen_policy` default = 'error' in `predict_pd`

**Context.** During scoring, some rows may not route through the tree
(NaN residual, unseen category). Three policies:
- `"error"`: raise `ValueError`.
- `"majority"`: route to the most-populated leaf.
- `"exclude"`: mark as −1 (caller decides).

**Decision.** `predict_pd` default is `"error"`.

**Rationale.** A silent default (`"majority"` or `"exclude"`) would
hide a real problem: the model cannot score some rows. In a
production scoring pipeline, that is a critical issue that must
surface. The caller may override with `"exclude"` when transparency
("n_excluded" reported) is preferable.

**Consequences.**
- `Session.evaluate_oos` uses the default (`"error"`) — OOS assumes
  data compatible with training.
- `Session.evaluate_oot` uses `"exclude"` — OOT explicitly expects
  novel categories and reports them in `n_excluded`.
- Documented in `validation.py` and `session_state.py`. Item for
  `methodology.md` in Phase 3.0.c.

### 7.7 Symmetrized pairwise KS in multiclass (resolved in Phase 3.7.b)

**Context.** For K > 2, `compute_oos_metrics` reports per-pair KS values (`ks_pairs`) and their minimum as the aggregate `ks` (Phase 3.5, decision D4). Originally, the pairwise KS was computed unidirectionally (evaluating only `p_i` for `i < j`), which made it sensitive to the indexing order of secondary classes and asymmetric with respect to Hand & Till's AUC.

**Decision.** As of Phase 3.7.b, the pairwise KS is symmetrized by averaging both directions:
`KS_ij = 0.5 * (KS(p_i) + KS(p_j))`.
This aligns the KS with the Hand & Till AUC symmetrization logic.

**Consequences.** Reported `ks_pairs` and the worst-case `ks` for K > 2 are now direction-independent. For K = 2 the two directions coincide exactly (`p_1 = 1 - p_0`), so the binary KS is unaffected. This resolves the limitation previously scheduled for Phase 3.7.

---

## §8. Pruning

### 8.1 `r(t)` in count form (Breiman scale-invariant)

**Context.** Breiman's cost-complexity pruning defines `g(t)` as:

    g(t) = (R(t) − R(T_t)) / (|T_t| − 1)

where `R` can be expressed in two forms:
- **(a)** `R(t) = p(t) · r(t)` (probability-weighted).
- **(b)** `R(t) = r(t)` (raw counts).

**Decision.** **(b)** — raw counts.

**Rationale.** The two forms differ by a positive constant factor `p(t)`
common to the whole tree. The **sequence** of alphas (the order in
which nodes are pruned) is identical; only the units of alpha change
(errors per node, not errors per unit probability). Since the public
API is "prune at alpha X", not "prune at cost X", the choice of units
is a documented convention.

**Consequences.** The alpha values are on a different scale from a
naïve reading of Breiman's book. Documented in `pruning.py` and to be
added to `methodology.md` §7 in Phase 3.0.c.

### 8.2 Simultaneous tie pruning

**Context.** Multiple nodes may have the same minimal `g(t)`. Question:
prune them one at a time (recompute g after each) or all at once?

**Decision.** **All at once** — all nodes with `g(t) = min(g)` are
pruned in the same step.

**Rationale.** This is the standard Breiman (1984) convention for ties.
Pruning one at a time would change the sequence, and the order within
the tie would be arbitrary.

**Consequences.** The sequence of `PruneStep`s reflects simultaneous
prunings. Documented in `pruning.py`.

### 8.3 `prune(alpha)` idempotent, always from original

**Context.** Calling `prune(alpha)` twice — does the second call prune
from the already-pruned tree, or re-prune from the original?

**Decision.** Always from the **original** tree.

**Rationale.** The pruning sequence is a property of the original
tree. If `prune` accepted a pruned tree as input, the sequence would
depend on history, which is confusing and error-prone. Idempotence:
`prune(alpha)` returns the same tree regardless of how many times it
is called.

**Consequences.** `prune` never mutates the input `TreeModel` (which
is frozen anyway). The returned tree is a new object with re-indexed
nodes. Documented in `pruning.py`.

### 8.4 BFS re-indexing + `leaf_reason="podado"`

**Context.** After pruning, the node IDs of the surviving nodes are
non-contiguous. Question: keep the original IDs or renumber?

**Decision.** Renumber by BFS from the root: `0..m−1`, contiguous.

**Rationale.** `TreeModel.__post_init__` requires `node_id == index in
nodes tuple` (contiguity is part of the `TreeModel` contract). Breaking
it would violate a core invariant. BFS ordering is consistent with the
growth order (`TreeBuilder`).

**Consequences.** The reindexed tree is a valid `TreeModel`. Leaves
created by pruning receive `leaf_reason="podado"` (in Spanish,
consistent with the other leaf reasons). Documented in `pruning.py`.

### 8.5 Weighted pruning (`r_w(t)`) over physical counts

**Context.** The cost-complexity pruning originally used `r(t) = n - max(n_events)`. With the introduction of sample weights (Phase 3.2), the tree grows with weighted Gini, but the pruning still used physical counts. This created a statistical incoherence.

**Decision.** If `TreeNode.w_events` is populated, the Pruner uses `r_w(t) = sum(w_events) - max(w_events)`. If `w_events` is empty, it uses the original `r(t)`.

**Consequences.**
- Trees built with `weights=None` retain exact parity with the pre-3.9 behavior.
- Trees built with non-trivial weights now produce a pruning sequence coherent with their growth.
- The `Pruner.sequence()` API does not change; only the internal calculation of `g(t)` is adjusted.

**Nota sobre tipos (20/10/2026).** La anotación de `PruneStep.r_subtree` pasó de `int` a `float` para acomodar la masa ponderada. En árboles sin pesos, el valor sigue siendo numéricamente idéntico (paridad), aunque viaje como `float` (ej. `1.0` en lugar de `1`).

**Status (20/10/2026).** Implemented in `backend_v3/pruning.py` and verified by `tests/test_pruning.py`.

### 8.6 `Session.get_prune_sequence()` — exposing the analyst's discretion

**Context.** Classic interactive tree tools of the CART tradition allowed the analyst to see the cost-complexity sequence and decide where to stop. TreeGov's GUI had no such mechanism.

**Decision.** `Session` gains a read-only method `get_prune_sequence()` that returns a list of dicts (a flat DTO) representing `Pruner.sequence(model)`. This exposes `alpha`, `n_leaves`, and `r_subtree` to the frontend without breaking the clean-room architecture.

**Consequences.**
- The GUI can display a table of alphas.
- The analyst retains the discretion to choose the optimal tree size for their business case, complying with MRM human-in-the-loop principles.
- Fingerprints of pruned trees are derived from the original tree's fingerprint plus the alpha.

### 8.7 Interactive Pruning Dialog (GUI)

**Context.** The user needs a way to visualize the pruning sequence and apply an alpha.

**Decision.** The GUI implements a modal dialog `PruneDialog` accessible from the Model menu. The dialog presents a `QTableWidget` with the output of `Session.get_prune_sequence()`.
- When the user selects a row and confirms, the GUI calls `Session.prune(alpha)`.
- The tree viewer and metrics panel are refreshed.
- A button allows the user to revert to the original tree (if a pruned tree exists).

**Consequences.**
- The GUI reflects the backend's mathematical rigor while giving the analyst interactive control.
- No new analytical logic is introduced in `frontend_v3/`; it only consumes the DTO.

**Implementation Note (20/10/2026).** Al vincular el árbol podado al visor, se descubrió que `TreePanel.refresh()` solo re-renderiza el modelo existente. Para reflejar el nuevo `TreeModel` podado, el handler `_on_prune` del `MainWindow` debe llamar a `TreePanel.set_model(st.pruned_tree, mode)` en lugar de `refresh()`. Esta desviación está documentada en el docstring del handler y en el test E2E.

---

## §9. Reporting

### 9.1 Gains table by leaf — ascending PD (bureau convention)

**Context.** When building a gains table (one row per leaf), the
ordering of rows is a design choice.

**Alternatives considered.**
- **(a)** Descending PD (worst first). Common in some academic
  presentations.
- **(b)** Ascending PD (best first). **Chosen.**

**Rationale.** Bureau convention (Equifax, Experian, TransUnion) and
credit-scoring practice: the "best" segments appear first so that
cumulative statistics read top-down as "what happens if we approve
the top N% of applicants". Reversing the order would invert the
reading of `bad_rate_cum`, `lift_cum`, and the intercept of the
cumulative curve with the diagonal.

**Consequences.** `GainsTableResult.rows[0]` is the lowest-PD leaf.
`lift_cum` starts below 1 and rises; a well-behaved model crosses 1 at
the high-risk end. Documented in `reporting.py`.

### 9.2 Bucket tie-breaking — preserve (deterministic) vs random (needs seed)

**Context.** When bucketing rows by PD (`by="bucket"`), ties in PD
must be resolved. Alternatives:
- **(a)** Break ties randomly at every call.
- **(b)** Preserve all tied rows in the same bucket (may produce
  fewer than `n_buckets`).
- **(c)** Random with an explicit seed.

**Decision.** **(b) as default**; (c) available with `tie="random"`
requiring an explicit `seed`. (a) is never allowed.

**Rationale.** MRM requires determinism: two runs on the same data
with the same parameters must produce identical reports. Random
tie-breaking without a seed violates this. Preserving ties is
deterministic and reflects the natural structure of the data
(identical PDs from a tree come from the same leaf or cluster). The
"random with seed" mode exists for users who want exactly N buckets
and accept reproducible randomness.

**Consequences.** With `tie="preserve"`, the number of buckets can be
less than `n_buckets` if PDs are heavily tied. This is documented in
the `GainsTableResult` docstring and in the `build_gains_table`
docstring. Calling with `tie="random"` and no seed raises
`ValueError` (fail-fast).

### 9.3 Classification matrix threshold default = 0.5

**Context.** A classification matrix classifies each row as predicted
"bad" if its PD exceeds a threshold. Which default?

**Alternatives considered.**
- **(a)** `0.5` — the "natural" midpoint. **Chosen.**
- **(b)** The event rate of the training sample.
- **(c)** No default; force the user to choose.

**Rationale.** `0.5` is neutral: it is the boundary where predicted
"bad" becomes more likely than not. It is also the default in almost
every textbook and library, so it does not surprise a reader. Users
who need a business-optimal threshold (business decision threshold, §8.6 of
`methodology.md` — not an IFRS 9 requirement) set it explicitly through the API.

**Consequences.** The default matrix reflects a symmetric 50/50
decision boundary. This is rarely the operational threshold in credit
scoring, but it is the right *default* to compute and then discuss.
Documented in `reporting.py`.

### 9.4 HTML export self-contained (no external assets)

**Context.** The `ReportsPanel` can export a report as HTML. Two
choices:
- **(a)** Reference external CSS/JS/images from CDNs or relative paths.
- **(b)** Embed all CSS inline, no external assets. **Chosen.**

**Decision.** Self-contained HTML.

**Rationale.** A report is meant to be archived, emailed, or attached
to a submission dossier. External references break when the recipient
opens the file offline, or when the referenced asset changes upstream.
Self-contained HTML is a stable artefact: what was reviewed is what is
preserved.

**Consequences.** The HTML file is larger (no shared CSS), and the CSS
must be maintained inside the Python string. This is acceptable
because the report CSS is small (~1 KB) and stable. Documented in
`reports_panel.py::_build_report_html`.

---

## §10. Governance and traceability

### 10.1 Fingerprint = sha256 truncated to 16 hex

**Context.** `params_fingerprint` is a digest of the model's
configuration. The full sha256 is 64 hex characters. Question: use the
full digest, or a truncation?

**Alternatives considered.**
- **(a)** Full 64-character digest.
- **(b)** Truncated to 16 characters. **Chosen.**

**Rationale.** The fingerprint is a human-readable identifier shown in
the GUI status bar, in the audit log, and in the `TreeNode` docstrings.
16 hex characters give 64 bits of entropy — enough to avoid collisions
for the realistic number of models a single user builds (millions of
models would still have < 1% collision probability). A longer digest
would be noisier to read with no practical benefit.

**Consequences.** The fingerprint is **not cryptographically secure**
against deliberate collision attacks. This is acceptable: the
fingerprint exists for human traceability, not for adversarial
integrity. Documented in `tree_builder.py::_fingerprint`.

### 10.2 BANKING/RESEARCH/CUSTOM distinction in fingerprint

**Context.** A tree trained under `GovernanceMode.BANKING` differs
numerically from one trained under `RESEARCH` (Jeffreys + floor vs raw
PD). Two trees with the same data and hyperparameters but different
modes must be distinguishable.

**Decision.** The fingerprint payload includes a `governance_mode`
field with values:
- `"BANKING"` — Jeffreys estimator with PD floor.
- `"RESEARCH"` — raw empirical PD, no floor.
- `"CUSTOM"` — any other combination (e.g., Jeffreys without a floor).

**Rationale.** Two models that look identical in the GUI (same data,
same engine) but produce different PDs would be a governance trap.
Making the mode part of the fingerprint ensures they never collide.

**Consequences.** Changing governance mode produces a new fingerprint
without changing anything else. This is intentional: the fingerprint
identifies the *model*, not the dataset. Documented in
`tree_builder.py::_governance_label`.

**Note on terminology.** The Python Enum class is `GovernanceMode.BANKING`
(kept for historical fingerprint compatibility and backward compatibility).
However, in business and GUI documentation, this is referred to as
"Regulatory mode" (Modo Regulatorio) because it applies to banks, credit
bureaus, and any regulated MRM environment. The fingerprint stores the
string `BANKING`.

### 10.3 Event log — append-only, no timestamps in memory

**Context.** `SessionState.event_log` records the sequence of state
transitions. Two design questions:
- Where do timestamps live?
- Can entries be removed?

**Decision.**
- **No timestamps** in the in-memory `event_log`.
- **Append-only** by construction (`tuple` concatenation).
- The **file logger** (via `log_config`) carries the ISO 8601
  timestamps.

**Rationale.** Timestamps in the in-memory log would break
determinism: two sessions with the same operations but different
wall-clock moments would have different `event_log` values, so
`SessionState` comparisons in tests would fail. Keeping the in-memory
log time-free makes it a **structural** trace; the time-stamped
version lives in the file log.

**Consequences.** `SessionState.event_log` is deterministic and
hashable. The audit trail in the file log carries timestamps. This
split is documented in `session_state.py` module docstring.

### 10.4 Default PD floor value and the sovereign exception (Phase 3.8)

**Context.** The Basel Framework (CRE 32.4) sets a hard PD floor of
0.05% (5 bps) for corporate, bank, and retail exposures. Sovereign
exposures are exempt or subject to a 0.03% floor depending on the
jurisdiction.

**Decision.** TreeGov's default `pd_floor` in Banking mode is **0.0005**
(0.05%), applying to all non-sovereign exposures. The sovereign
exception is deliberately **not modelled** as an automatic branch.

**Rationale.** TreeGov is designed for banking and credit bureau use
cases where corporate/retail exposures dominate. Hard-coding a
sovereign branch would add API complexity for a niche case. Analysts
with sovereign exposure must pass `pd_floor=0.0003` explicitly.

**Consequences.**
- Default fingerprints changed in Phase 3.8 (expected, as `pd_floor`
  is part of the payload).
- Analysts must be aware of the sovereign exception (documented in
  `methodology.md` §6.3 and in the wizard's `step4_govmode_banking_desc`).

---

## §11. Decisions to expose as parameters (Phase 3.0.g scope)

The audit in Phase 3.0 identified four decisions where the TreeGov
implementation deviates from the canonical literature. In each case,
the deviation is documented and deliberate — but a user might
legitimately want the canonical behaviour. Phase 3.0.g will expose each
as a parameter, keeping the current behaviour as the default so that
existing models remain reproducible.

| # | Decision | Current default (TreeGov) | Canonical alternative | Parameter (implemented) |
|---|---|---|---|---|
| 1 | QUEST Bonferroni family (§4.1) | `M = 2J` | `M = J` | `bonferroni_family: int = 2` |
| 2 | QUEST nominal high-cardinality (§4.2) | rate-based heuristic | dummies + LDA *(reserved; `NotImplementedError` in v1)* | `nominal_high_card: str = "rate"` |
| 3 | QUEST QDA root restriction (§4.3) | restricted to `[min, max]` | unrestricted | `qda_root_restriction: bool = True` |
| 4 | PSI renormalization after clip (§7.4) | not renormalized | renormalized | `psi_renormalize: bool = False` |

**Design principles.**

1. **Defaults preserve current behaviour.** A user who does not touch
   the parameter gets the same model as before. No silent change.
2. **Canonical mode is one parameter away.** `bonferroni_family = 1`,
   `qda_root_restriction = False`, `psi_renormalize = True`. Note:
   `nominal_high_card = "dummies_lda"` is reserved in the constructor
   signature for future work and currently raises `NotImplementedError`
   in v1 (only `"rate"` is implemented).
3. **Fingerprint reflects the choice.** All four parameters enter
   `engine_params` (for QUEST) or the stability configuration, so two
   models with different choices get different fingerprints.
4. **Documentation follows the code.** `docs/methodology.md` gains a
   subsection per parameter ("TreeGov default vs canonical
   behaviour"), and the parameter is highlighted in `docs/api.md`.
5. **Tests cover both modes.** For each parameter, at least one test
   exercises the canonical setting and asserts that the output
   matches the alternative expectation.

**Scheduling.** Phase 3.0.g follows the documentation closure
(3.0.b-3.0.e). It is small (~1 session) and unblocks the QUEST
multiclass work in Phase 3.4 by removing the risk of silently
diverging from canonical QUEST behaviour when that phase opens up the
engine to more target types.

**Status (04/10/2026).** All four parameters are implemented as of
Phase 3.0.g. Defaults preserve the pre-3.0.g behaviour; canonical mode
is one parameter away; fingerprints (for QUEST) reflect the choice.
See `docs/audit_log.md` entry of 04/10/2026 for the implementation log.

---

## §12. GUI presentation decisions

### 12.1 Clear-content pattern in repaintable panels (`setParent(None)` + `deleteLater()`)

**Context.** `MetricsPanel` and `ReportsPanel` rebuild their entire
content on every `refresh()` by emptying their layout. In Qt,
`takeAt()` detaches a widget from the layout but NOT from the widget
parent tree: the widget remains a child of the panel, and
`findChildren` still returns it, until the event loop processes the
pending `deleteLater()`. In headless environments with
`QT_QPA_PLATFORM=offscreen` and no explicit `processEvents()` calls,
that interval can be arbitrarily long and produces false positives in
tests that inspect the panel (for example, `_badges()` in
`tests/test_e2e_mainwindow.py` found a badge that should already have
been removed). This surfaced in Phase 3.1.f.2, when the negative-Gini
badge of `MetricsPanel` — legitimately painted, then cleared by a
session reset — kept appearing to `findChildren` and broke
`test_e2e_new_wizard_resets_panel`.

**Alternatives considered.**

- (a) Call `app.processEvents()` in every test after a `refresh()`:
  discarded. It couples the tests to event-loop details and does not
  remove the problem in production.
- (b) Call `widget.hide()` before `deleteLater()`: discarded.
  `findChildren` would still find the widget (hidden but present).
- (c) `widget.setParent(None)` + `widget.deleteLater()`: chosen.
  Detaches the widget from the parent tree immediately and delegates
  the actual destruction to the event loop — the standard Qt pattern.

**Decision.** Option (c). Applied in `MetricsPanel._clear_content`
(sub-step 3.1.f.2).

**Consequences.**

- The widget becomes orphaned immediately. Any code holding a
  reference to a widget after `refresh()` must tolerate its `parent()`
  being `None` (expected behaviour).
- `findChildren` over the panel no longer finds deleted widgets.
  Tests may assume a clean state right after `refresh()`.
- The pattern MUST be replicated in any future panel that uses the
  same clear + rebuild mechanism (for example, if `ReportsPanel`
  follows the same scheme).

**Cross-reference.** This decision was not in the original 3.1.f plan
and was applied during implementation; it is recorded here per the
project's "no grey zones" policy (Phase 3.0) and follows the usual
context / alternatives / decision / consequences structure.

---

## §13. Sample weighting decisions (Phase 3.2)

### 13.1 Weighted median — interpolation at exact half-mass

**Context.** `_weighted_median` in `backend_v3/statistics.py` returns
the weighted median of a group. When the cumulative weight of the
sorted observations reaches exactly half of the total weight, a
convention is needed to decide which value to return.

**Alternatives considered.**

- (a) Return the observation where the cumulative weight crosses the
  half (the first one whose cumulative weight is greater than or equal
  to the half), without interpolating. The classic survey-analysis
  convention (Heeringa, West & Berglund 2010, §5.3). This was the definition written in the original 3.2.a
  plan.
- (b) Average that observation with the next one. The NumPy
  convention (linear percentile). It coincides exactly with
  `numpy.median` when all weights are equal, including even-length
  groups.

**Decision.** Option (b) — interpolation. Implemented in
`_weighted_median`.

**Rationale.** With uniform weights, `numpy.median` of an even-length
group averages the two central values. If `_weighted_median` with
uniform weights returned only the first one, `brown_forsythe` with
uniform weights would produce a result slightly different from
`brown_forsythe` without weights, breaking the C1 parity invariant
(`weights=None` must be bit-identical to pre-3.2 behaviour, and
all-ones weights must match the unweighted path). Interpolation
preserves parity.

**Consequences.**

- `brown_forsythe(g1, g2, weights=(ones, ones))` numerically matches
  `brown_forsythe(g1, g2)`.
- The convention is documented in the `_weighted_median` docstring
  and covered by the test
  `test_weighted_median_equal_weights_even_length`.
- Users expecting the alternative first-crossing convention can obtain it with their
  own implementation; it is not offered as a parameter because parity
  is more important than compatibility with other conventions.

**Cross-reference.** `backend_v3/statistics.py::_weighted_median`;
`docs/audit_log.md` entry of 10/10/2026 (Fase 3.2.a).

### 13.2 Pearson χ² on weighted tables — scale sensitivity

**Context.** With non-trivial sample weights, the Pearson χ² statistic
computed over a contingency table whose cells are weight sums scales
linearly with the total weight mass: if all weights are multiplied by
k, the χ² is multiplied by k. The F statistic, by contrast, is a ratio
and is scale-invariant. Consequence: in CHAID with a binary target,
two analysts with the same sample but rescaled weights would obtain
different χ² values and different p-values.

**Alternatives considered.**

- (a) Automatically normalize the weights so they sum to n (the number
  of physical rows) before any computation. Rejected: it hides a
  decision from the analyst and breaks the parity invariant when the
  analyst has already normalized on their own.
- (b) Keep the standard behaviour and document it: the scale is the
  analyst's responsibility. Adopted.
- (c) Add a `normalize_weights` parameter in `Session.fix_spec`.
  Rejected for now: it enlarges the API surface without a clear need.
  If real usage demands it, it will be added in a later sub-phase.

**Decision.** Option (b). Standard complex-survey behaviour (Heeringa,
West & Berglund 2010, §5.4). TreeGov reports; it does not decide
silently.

**Consequences.**

- Documented in `docs/methodology.md` §1.9bis.
- The analyst may normalize their weights before uploading the CSV if
  they want χ² to behave as if the effective sample size were n.
- This behaviour also applies to QUEST with nominal predictors (same
  Pearson χ²); it will be documented again in 3.2.d.
- C&RT is unaffected: it uses weighted Gini proportions and weighted
  variance, both scale-invariant.

**Cross-reference.** `backend_v3/chaid_engine.py`;
`docs/methodology.md` §1.9bis; `docs/audit_log.md` entry of 10/10/2026
(Fase 3.2.b).

### 13.3 C&RT surrogates — agreement is not weighted

**Context.** In C&RT, surrogates are secondary splits that replicate
the left/right assignment of the primary split. Phase 3.2 introduces
sample weights. The question is whether the agreement computation
(proportion of coincidences between the primary's assignment and the
candidate's) should be weighted.

**Alternatives considered.**

- (a) Weight the agreement using the same weights as the gain.
  Rejected: agreement counts binary label coincidences (each row goes
  left or right in both splits; coincidence is yes or no). There is no
  statistical quantity to accumulate per row; weighting it would
  produce a number with no clear interpretation.
- (b) Do not weight the agreement. The embedded `SplitConfig` does
  evaluate the genuine gain with weights. Adopted.

**Decision.** Option (b). `_best_agreement` and `_agreement_nominal`
are untouched. `_embedded_split` does compute the weighted gain,
because that gain is an impurity and impurities are weighted.

**Rationale.** The general principle of 3.2: what gets weighted is
the mass contributing to a statistical quantity (impurities, χ², F,
proportions). What stays untouched is structure (branch orientation,
label coincidence, number of merges in CHAID). This separation is
consistent with the CHAID decision to weight the cells but not the
Kass multiplier.

**Consequences.**

- The surrogate ranking by agreement is identical without weights and
  with uniform weights.
- With non-trivial weights, the ranking may differ from the unweighted
  ranking only through the set of accepted surrogates, never through
  the agreement values themselves: both the agreement and the
  `majority_to_beat` threshold are computed on physical row counts
  (label coincidences), so neither is weighted. The retention
  criterion (`agreement > majority_to_beat`) is therefore entirely
  weight-free; weights only affect the embedded split's gain.
- Covered by the tests
  `test_weighted_crt_surrogate_parity_with_uniform_weights` and
  `test_weighted_crt_surrogate_embedded_child_ns_physical`.

**Cross-reference.** `backend_v3/crt_engine.py`; `docs/audit_log.md`
entry of 10/10/2026 (Fase 3.2.c).

---

### 13.4 Weighted variance divisor — W − 1 vs W

**Context.** In sample weighting, the variance of a group admits two
standard definitions:

- Weighted sample variance: `sum(w_i * (x_i - m)^2) / (W - 1)`,
  where `W = sum(w_i)`. "Weights as frequencies" convention.
- Weighted population variance: `sum(w_i * (x_i - m)^2) / W`.
  "Weights as mass" convention.

The choice affects the QUEST QDA formula (Stage 2), because the
variances enter the coefficients of the quadratic equation.

**Alternatives considered.**

- (a) Divisor `W - 1` (weighted Bessel). The standard convention
  when weights are frequencies in complex survey analysis
  (Heeringa, West & Berglund 2010, §5.3). It is NOT weight-scale
  invariant: if the weights are multiplied by `k`, the denominator
  goes from `W - 1` to `k·W - 1`, which is not `k·(W - 1)`.
- (b) Divisor `W` (mass). It is weight-scale invariant: the ratio
  `(k · S) / (k · W)` = `S / W`. But it underestimates the variance
  in small samples (no Bessel bias correction).

**Decision.** Option (a) — divisor `W − 1`. It is the standard
convention for weights as frequencies and gives unbiased variance
estimates.

**Rationale.** The Bessel correction exists so that the sample
variance is an unbiased estimator of the population variance. The
same reasoning applies when weights are frequencies. The `W`
alternative is mathematically cleaner regarding scale invariance,
but introduces bias. We prefer unbiasedness over strict invariance.

**Consequences.**

- The QUEST QDA threshold is not weight-scale invariant. Documented
  as a mathematical finding in the audit_log entry of 10/10/2026
  (Phase 3.2.d) and in the `_qda_cutpoint` docstring.
- Covered by the test `test_weighted_quest_qda_variance_uses_w_minus_one`.
- This behaviour coexists with other already documented scale
  sensitivities: χ² scales linearly (§13.2), F is invariant
  (SSB/SSW ratio). The analyst is responsible for choosing the
  weight scale; TreeGov reports but does not decide silently.

**Cross-reference.** `backend_v3/quest_engine.py::_qda_cutpoint`;
`docs/design_decisions.md` §13.2; `docs/audit_log.md` entry of
10/10/2026 (Phase 3.2.d).

> **Actualización (Bloque 2E, 20/11/2026 — ver `§31`):** El divisor `W - 1`
> adoptado originalmente en Fase 3.2.d ha sido **sustituido** por el divisor
> insesgado de pesos de confiabilidad de Kish,
> $W_k - \sum_{i \in k} w_i^2 / W_k$ (Kish 1965, *Survey Sampling*; Heeringa,
> West & Berglund 2010), para remediar `CRIT-09` (`ZeroDivisionError` cuando
> $W_k = 1$ y varianzas negativas cuando $W_k < 1$ con pesos normalizados).
> Este estimador conserva paridad exacta con `n - 1` bajo pesos uniformes, es
> estrictamente positivo para todo $n_k \ge 2$ y hace al umbral QDA
> **estrictamente invariante a la escala de pesos** ($w \mapsto c \cdot w$).
> El test de verificación pasa a `test_weighted_quest_qda_variance_uses_kish_reliability`.

---

### 13.5 TreeNode.w_events — informative field with empty default

**Context.** Sample weighting (Phase 3.2) introduces the weighted
mass per class in each tree node. A decision is needed on how to
expose that mass in `TreeNode` without breaking the ~30 tests that
build `TreeNode` by hand (pruning, reporting, validation,
tree_view, etc.).

**Alternatives considered.**

- (a) Add `w_events: tuple[float, ...]` as a mandatory field.
  Rejected: breaks manual `TreeNode` construction in all existing
  tests and forces updating ~30 fixtures.
- (b) Add `w_events: tuple[float, ...] = ()` with an empty default.
  Adopted. Tests that build `TreeNode` by hand keep working
  unchanged. Nodes produced by `TreeBuilder` always populate it.
  `TreeModel.__post_init__` validates consistency only when the
  field is non-empty.
- (c) Derive `w_events` from `n_events` when not specified.
  Rejected: there is not enough information to distinguish "node
  without weights" from "node with all-ones weights" without
  consulting the builder's mode, which is not available in the
  `TreeModel`.

**Decision.** Option (b).

**Rationale.** The golden rule of Phase 3.2 is "no weights, exact
parity". Adding a mandatory field would force touching every test
and would increase the risk of introducing subtle changes in the
unweighted path. The empty default is Python's standard mechanism
for backward-compatible extensions.

**Consequences.**

- `TreeNode.w_events` is `()` in hand-built nodes without declared
  weights; it is a populated tuple in nodes produced by
  `TreeBuilder`.
- Length validation (`== K`) and non-negativity apply only to nodes
  with non-empty `w_events`.
- `w_events` is purely informative: it does not alter routing, does
  not alter pruning (`pruning.py` does not read it), does not alter
  downstream metrics.
- Documented in `docs/audit_log.md` entry of 10/10/2026 (Phase
  3.2.e).

**Cross-reference.** `backend_v3/tree_builder.py::TreeNode`;
`docs/design_decisions.md` §5.2 (pd_final tuple); `docs/audit_log.md`
entry of 10/10/2026 (Phase 3.2.e).

**Update (18/10/2026, Fase 3.7.c).** `min_child_weight`, introducido en
la Fase 3.2.e como parámetro interno de `TreeBuilder`, se expone ahora
en la firma pública de `Session.train` y en el asistente gráfico
(paso 4, "Gobierno y parámetros"). Sigue siendo opcional y su default
(`None`) preserva la paridad bit a bit con el comportamiento pre-3.2:
solo tiene efecto numérico cuando la sesión es ponderada
(`weight_col` declarado en `fix_spec`). En el wizard, el valor 0.0
equivale a "desactivado" (el acceso `GovernancePage.min_child_weight()`
devuelve `None` en ese caso), y la descripción emergente explica que
la opción solo aplica con una columna de pesos declarada en el paso 2.

---

### 13.6 Session-level weighting decisions

#### 13.6.1 Check B2 (≥2 rows per class per side) is conditional on weights

**Context.** The original Phase 3.2 design introduced a "B2" check:
after partitioning, verify that each observed class has at least 2
physical rows in train and in test. The intent was to defend against
extreme weights that concentrate all the mass in a few rows and
leave a class with 0 rows in some partition. Design v2 §1bis.2
stated that B2 applied "always, with and without weights".

**Alternatives considered.**

- (a) Unconditional B2. Breaks `test_largest_remainder` (fixture
  with a class of only 3 rows, 1 in test) and violates the C1
  invariant of Phase 3.2 ("no weights, behaviour identical to
  pre-3.2").
- (b) B2 only when `weights is not None`. Adopted. The weight-free
  behaviour is preserved intact; the weighted mode gains the
  specific defense.
- (c) B2 as a warning instead of an error. Rejected: a warning goes
  unnoticed in noisy logs; explicit failure is preferable in
  weighted mode.

**Decision.** Option (b).

**Rationale.** C1 is the priority invariant. B2 is a defense specific
to the weighted mode, not a general behaviour. With Hamilton-Hare
over row counts, a class with `n_k >= 2` cannot end up with 0 rows
in any partition; B2 is only necessary when weights can make a
class's mass collapse into very few rows.

**Consequences.**

- `test_largest_remainder` (historical fixture with a small class)
  keeps passing unchanged.
- Degenerate fixtures in existing tests do not need to be enlarged.
- Test enshrining the invariant:
  `test_weighted_splitting_check_b2_not_applied_without_weights`.

**Cross-reference.** `backend_v3/splitting.py::stratified_split`;
`docs/audit_log.md` entry of 10/10/2026 (Phase 3.2.f).

#### 13.6.2 Stratification with weights: row counts, not weighted quotas

**Context.** Design v2 §1bis.2 stated "stratify by accumulated weight
of each class (Hamilton-Hare over W_k instead of n_k)". The literal
implementation of that sentence leads to a bug: the quota
`Q_k = W_k * train_frac` is WEIGHT, not rows, and translating it
directly into rows produces `floor(Q_k) > n_k` when weights are
extreme.

**Alternatives considered.**

- (a) Translate the weighted quota into rows with
  `n_k_target = round(n_k * train_frac)`. It is the correct
  translation of "stratify by weight" into "stratify in rows":
  weight does not change the proportion of rows going to train;
  weights travel with each row and affect the model, not the
  partition.
- (b) Normalize weights to sum = n before stratification. Rejected:
  introduces a silent engine decision the analyst did not ask for.
- (c) Stratify over the weight vector as if they were frequencies
  (without translating to rows). This is the implementation that
  failed; see context.

**Decision.** Option (a) — classic Hamilton-Hare over `n_k * train_frac`.

**Rationale.** Stratification exists so that train and test have
class proportions similar to the population. With row counts, that
proportion is preserved exactly. The weighted mass is not a property
of the partition: it is a property of the rows composing each
partition, and it travels with them. Introducing weight into the
partition formula doubles its effect (once in stratification, once
in training) and produces degenerate failures.

**Consequences.**

- The split (idx_train, idx_test) is numerically identical with
  weights and without weights, given the same seed.
- Weights are separated as sub-vectors after the split
  (`_w_train`, `_w_test`, `_w_oot`) and travel with each row to the
  `TreeBuilder`.
- Test enshrining the invariant:
  `test_weighted_splitting_split_unchanged_by_weights`.
- Corrects the statement in design v2 §1bis.2; the split does not
  depend on the weights.

**Cross-reference.** `backend_v3/splitting.py::stratified_split`;
`docs/audit_log.md` entry of 10/10/2026 (Phase 3.2.f).

---

### 13.7 Resolved (20/10/2026): KS / AUC / Gini of the gains table are weighted

**Context.** `build_gains_table` in `backend_v3/reporting.py` returns
`ks`, `auc` and `gini` computed over per-row PD of the routable
rows. In 3.2.g, weighted `w_*` columns were added to the table
rows, but the three aggregate statistics remained unweighted. The
reason is that `_discrimination_metrics` is a local reimplementation
of formulas already present (and already weighted) in
`backend_v3/validation.py`.

**Alternatives considered.**

- (a) Weight `_discrimination_metrics` in 3.2.g. Rejected: would
  duplicate the weighted logic of `validation.compute_oos_metrics`
  in a different module, with divergence risk.
- (b) Replace `_discrimination_metrics` with a call to
  `validation.compute_oos_metrics`. Rejected in 3.2.g: would change
  the design of `reporting.py` (currently self-contained) and would
  affect a module not planned in the phase.
- (c) Defer the weighting of KS/AUC/Gini to a future sub-phase.
  Adopted.

**Decision.** Option (c). In 3.2.g the aggregate statistics of the
`GainsTableResult` are still computed unweighted. The `w_*` columns
of the table rows ARE weighted; the aggregate summary
(KS/AUC/Gini) is not.

**Consequences.**

- With `weights=None`: behaviour identical to pre-3.2. Parity is
  preserved.
- With non-trivial weights: the `w_bad_rate_cum`, `w_lift_cum`,
  etc. columns reflect the weighted mass, but the result's
  `ks`/`auc`/`gini` remain those of row counts.
- Documented as an explicit deferred decision: the future sub-phase
  that addresses full weighted reports (probably within Phase 3.5,
  multiclass + weighted reports) must decide whether to reuse
  `validation.compute_oos_metrics` or reimplement the weighting
  locally.

**Cross-reference.** `backend_v3/reporting.py::_discrimination_metrics`;
`docs/audit_log.md` entry of 10/10/2026 (Phase 3.2.g).

**Update (20/10/2026, saneamiento documental).** La decisión diferida D13 sigue pendiente de implementación en código para el path binario: con pesos no triviales, los campos `ks`, `auc` y `gini` de `GainsTableResult` continúan calculándose sin ponderar, mientras que las columnas `w_*` por fila sí reflejan la masa ponderada. Esa asimetría es la que el panel OOS/OOT y los Reports/HTML exponen como contradicción numérica para la misma partición. La nota de "Deferred" del 10/10/2026 se mantiene en lo esencial.

Lo que se aclara aquí es que la Fase 3.5.b (15/10/2026) **sí resolvió la asimetría para el path multiclase**: `build_gains_table` con K > 2 delega en `validation.compute_oos_metrics`, que sí pondera, cerrando el diferido para ese path. La asimetría restante es, por tanto, exclusiva del path binario (K = 2) y no se extiende al multiclase. La Fase 3.5.b no reabre D13: la acota. El diseño de D13 y su test de paridad deben formularse sobre el path binario, no sobre el multiclase.

**Referencia cruzada.** `docs/3.5_design_multiclass_weighted_reports.md` §1.2 ("D13 closes the deferred §13.7 for the multiclass path only"), `docs/audit_log.md` entrada del 15/10/2026 (3.5.b), y `docs/estado_proyecto.md` §10 ("Deudas post-rc1").

**Update (20/10/2026, cierre D13).** La deuda D13 queda resuelta. El path binario de `build_gains_table` ya no usa la implementación local `_discrimination_metrics`, sino que delega en `_pair_auc_ks` (de `validation.py`), que soporta ponderación de forma nativa. De este modo, las métricas de cabecera (KS, AUC, Gini) respetan los pesos de muestra en ambos paths (binario y multiclase), eliminando la contradicción numérica con el panel OOS/OOT. Se ha eliminado la duplicación de lógica de AUC/KS.

---

### 13.8 Hosmer-Lemeshow scales linearly with total weight mass

**Context.** The HL formula is
`H = Σ_g (O_g − N_g π_g)² / [N_g π_g (1 − π_g)]`. With weights, the
three per-group aggregates (`O_g`, `N_g`, `π_g`) become weighted
sums. Under a uniform rescaling of the weights (multiplying all by
k), both the numerator and the denominator scale linearly with k,
so H scales linearly with k. It is the same behaviour as the
weighted Pearson χ² documented in §13.2.

**Alternatives considered.**

- (a) Normalize weights so that Σw = n before HL. Rejected for
  consistency with §13.2: the general decision of Phase 3.2 is not
  to normalize silently.
- (b) Document the scaling and leave the decision to the analyst.
  Adopted.

**Decision.** Option (b). HL is not scale-invariant; it scales
linearly with the total weight mass. Test
`test_weighted_validation_scale_invariance` (3.2.g) enshrines the
scaling, not the invariance.

**Rationale.** It is mathematically inevitable behaviour when weights
enter as mass (weighted sums) and not as counts. The alternative
(normalizing) would hide an analyst decision.

**Consequences.**

- With uniform weights (all 1) and without weights: identical HL
  (C1 parity).
- With non-trivial weights: HL can grow large if Σw is large. The
  test's p-value drops artificially. The analyst must know that HL
  weighs mass, not rows.
- Also documented in `docs/methodology.md` §8.9bis.

**Cross-reference.** `backend_v3/validation.py::compute_oos_metrics`;
`docs/design_decisions.md` §13.2 (χ² scaling); `docs/audit_log.md`
entry of 10/10/2026 (Phase 3.2.g).

---

### 13.9 evaluate_oot parameter is `weight_oot`, not `use_train_weights`

**Context.** Design v2 §5.3 proposed the name `use_train_weights`
for the `Session.evaluate_oot` parameter that controls the weighting
mode of the OOT cohort. During the implementation of 3.2.h it was
detected that the name is ambiguous: it suggests "apply the train
weights to the OOT", which makes no operational sense because train
and OOT have different sizes and different rows.

**Alternatives considered.**

- (a) Keep `use_train_weights`. Rejected: ambiguous.
- (b) Rename to `weight_oot: bool = True`. Adopted. Semantics:
  True = the OOT uses its own weights; False = the OOT uses uniform
  weights.

**Decision.** Option (b).

**Rationale.** The name describes the real operational question
("does the OOT weight with its own weights?"), not an impossible
propagation mechanism.

**Consequences.**

- `Session.evaluate_oot(*, n_groups=10, weight_oot=True)`.
- The `_commit` event records `weight_oot=false` when applicable.
- Also documented in the method's docstring.

**Cross-reference.** `backend_v3/session_state.py::evaluate_oot`;
`docs/audit_log.md` entry of 10/10/2026 (Phase 3.2.h).

---

### 13.10 PSI / CSI weighting: each cohort carries its own weights

**Context.** OOT monitoring (`stability.py`) compares the
distribution of tree leaves and of each covariate between train
(reference) and the OOT cohort. Under sample weighting, the
question is which weights to use in each cohort.

**Alternatives considered.**

- (a) Use the train weights for both cohorts. Measures only model
  drift, ignoring the OOT population change. Available via
  `weight_oot=False`.
- (b) Use each cohort's own weights: train with train weights, OOT
  with OOT weights. Measures both changes: the population one and
  the model one. Adopted as default.

**Decision.** Option (b). Default `weight_oot=True`.

**Rationale.** Design v2 §5.3 B4 option 1 approved this convention.
The intent is for PSI/CSI to capture the full drift, not only the
part concerning the model. Option (a) remains available for the
analyst who wants to isolate model drift.

**Consequences.**

- If train and OOT have the same population composition, the
  weights match and PSI reflects only the change in the model's
  distribution.
- If they differ (real population drift), PSI captures both
  changes.
- `weight_oot=False` forces uniform weights in OOT (equivalent to
  ignoring the OOT cohort's bias).
- Test `test_weighted_stability_parity_uniform_weights` enshrines
  parity with uniform weights.

**Cross-reference.** `backend_v3/stability.py::StabilityMonitor.report`;
`docs/design_decisions.md` §13.9; `docs/audit_log.md` entry of
10/10/2026 (Phase 3.2.h).

---

## §14. Population category decisions (Phase 3.3)

### 14.1 The population filter is opt-in, mirroring sample weighting

**Context.** Phase 3.3 introduces a population-category filter: an
optional auxiliary CSV column whose values determine which rows
participate in training and evaluation. The question is whether the
filter is mandatory (the analyst must always declare a population
column) or opt-in (the analyst declares it only if the dataset has
one).

**Decision.** Opt-in. With `population_col=None`, the session behaves
identically to the pre-3.3 pipeline. Invariant C1 is preserved.

**Rationale.** Mirrors the sample-weighting decision of Phase 3.2:
both features are auxiliary metadata that only apply when the analyst's
data has the corresponding column. Forcing the declaration would break
existing datasets and tests for no benefit.

**Consequences.** Every consumer of the population filter must handle
`population_col is None` explicitly. The `Session` caches
`_pop_col`/`_pop_ok_values` are `None` in the opt-out case. The
`fix_spec` signature gains two keyword-only parameters with defaults, so
existing callers continue to work unchanged.

### 14.2 Whitelist semantics: everything not declared OK is an exclusion

**Context.** A population column can contain many values (`OK`,
`INDET`, `INSUFFICIENT`, `NO_PERF`, plus values the analyst has never
seen). The question is how to interpret values not in the declared
whitelist.

**Alternatives considered.**

- (a) Blacklist: exclude the declared values, include everything else.
  Rejected: silently includes new values introduced by a data refresh,
  which is the exact opposite of fail-fast MRM.
- (b) Whitelist: include only the declared values, exclude everything
  else. Chosen.

**Decision.** Whitelist. Any value not in `population_ok_values` is an
exclusion reason, and its value appears verbatim in the
`population_breakdown`.

**Rationale.** Two intentional consequences: (1) a new value in the CSV
is never silently included; the analyst sees it in the breakdown and
decides; (2) a typo in the whitelist is visible: if the analyst
declares `("OKk",)` instead of `("OK",)`, every row is excluded and
`fix_spec` fails on the `K_ok >= 2` check. This is the fail-fast
principle of `docs/design_decisions.md` §0.3 applied to the population.

**Consequences.** The breakdown is a complete partition of the excluded
set, ordered deterministically by descending count and then ascending
value. No row is counted twice, no row is missed.

### 14.3 `train_idx` / `test_idx` remain relative to the original `_df`

**Context.** When the population filter is active, only a subset of the
CSV participates in the partition. The question is whether
`train_idx`/`test_idx` are positions relative to the original `_df` or
to the filtered view.

**Decision.** Relative to the original `_df`. The filter is applied
upstream of `stratified_split`; the split returns positions relative to
the filtered view, and they are mapped back via
`ok_indices[idx_rel]`.

**Rationale.** Auditability: any external reference to "row 42 of the
CSV" remains valid across the session lifecycle. A row excluded by the
population filter is still uniquely identified by its CSV index. If the
indices were relative to a filtered view, an auditor reconstructing
the pipeline from the audit trail would need the exact filtering rule
to interpret them.

**Documented semantic change.** Before 3.3, `train_idx ∪ test_idx`
always covered all rows of the CSV. After 3.3, it covers only the OK
rows when the filter is declared. This is a documented breaking change
on the meaning of the union, not on the type.

**Consequences.** Tests that assert
`len(train_idx) + len(test_idx) == N` must adapt to
`len(train_idx) + len(test_idx) + n_excluded_population == N` when the
filter is declared, or add `population_col=None` to the fixture.

### 14.4 The OOT flat DTO renames `n_excluded` to `n_excluded_routing`

**Context.** Before 3.3, the OOT flat DTO exposed a key `n_excluded`
that meant "rows that could not be routed through the tree". With 3.3,
a second, distinct exclusion exists: rows excluded by the population
filter. The two must not be confused.

**Decision.** Rename the existing flat key to `n_excluded_routing`. Add
`n_excluded_population` and `population_breakdown`. The inner
`OOTReport` dataclass keeps its field name `n_excluded`; only the flat
DTO representation changes.

**Rationale.** The flat DTO is what the frontend and any external
consumer sees. An ambiguous key would be silently misinterpreted. The
rename forces the consumer to choose. The inner dataclass stays stable
to avoid breaking the Python-level API.

**Consequences.** Documented breaking change on the flat DTO only,
mirroring how Phase 3.1 broke the flat DTO by changing `pd_final`
shape. Tests that read `dto["oot"]["n_excluded"]` are updated to read
`n_excluded_routing`.

### 14.5 Mirror rule extended to a triad: target / weight / population

**Context.** Before 3.3, the wizard had a binary mirror rule: the target
column is not available as a predictor. Phase 3.2 added a second
auxiliary column (`weight_col`) with the same rule. Phase 3.3 adds a
third (`population_col`).

**Decision.** Generalize the rule to a triad: target, weight column,
and population column are all excluded from the predictor list. Any two
of them cannot be the same column, and none can be a declared
predictor.

**Rationale.** Each auxiliary column plays a specific role that is
orthogonal to prediction. Using any of them as a predictor would leak
information into the tree (the weight, the exclusion rule, or the
target itself).

**Consequences.** `PredictorsPage._on_target_change` and
`_on_weight_change` and `_on_population_change` must each exclude the
other two. The `fix_spec` validation in `Session` rejects any
combination where `population_col` equals `target` or is a declared
predictor.

---

## §15. UI Presentation Decisions (Phase 3.10.a)

### 15.1 3-level Palette Hierarchy in Dark Theme (H8)
**Contexto:** El tema oscuro original tenía solo dos niveles (BG y SURFACE), lo que resultaba en una falta de jerarquía visual (los paneles no se distinguían del fondo).
**Decisión:** Se introdujo un tercer nivel (`SURFACE_ELEVATED`) inspirado en VS Code Dark+. Las reglas QSS aplican este nivel a los paneles laterales, menús flotantes y tooltips.
**Consecuencia:** Mayor claridad visual sin salir de la paleta oscura. Los tests de contraste se mantienen.

### 15.2 Enriched Tree Nodes with HTML (H4)
**Contexto:** Los nodos del árbol eran cajas de texto plano. El prototipo previo del autor sugería un diseño más denso en información.
**Decisión:** Se migró `NodeItem` de `setPlainText` a `setHtml`. El HTML permite renderizar cabeceras de color, mini-barras de proporción y métricas adicionales (Gini, p-valor) dentro del nodo sin añadir lógica analítica en el frontend (los datos siguen viniendo precalculados del backend en el `TreeNode`).
**Consecuencia:** Los nodos miden 180x100 (antes 150x64). El auto-fit del zoom se ajustó para respetar el `ZOOM_MIN` con la nueva geometría.

---

## §16. CHAID continuous predictors — binning (Phase 3.10.b)

### 16.1 Bins as ORDINAL
Los predictores continuos binned se tratan internamente como variables ORDINAL. Esto permite la fusión de categorías adyacentes (convención de Kass 1980) y evita que el motor trate los intervalos numéricos como categorías sin orden.

### 16.2 Binning without weights
El cálculo de los cortes (deciles) usa `np.quantile` sin ponderar, incluso si la sesión es ponderada. Las métricas de asociación (χ²/F) y las matrices de contingencia sí usan los pesos. Se documenta como deuda técnica: en futuras iteraciones, si el sesgo muestral es extremo, se podría implementar un binning ponderado.

### 16.3 Routing: bins to consolidated branches
El `TreeBuilder` no crea un nodo hijo por cada bin individual (lo que resultaría en 11 hijos fijos). En su lugar, mapea cada bin a la rama consolidada que el motor CHAID determinó tras el proceso de fusión. Esto garantiza que el árbol construido refleje la estructura final y mantenga la integridad de `child_ns`.

### 16.4 Exportación de árboles con bins fusionados (CHAID)
**Contexto:** Los exportadores asumían que un nodo continuo tenía siempre N+1 ramas (una por bin). En CHAID, los bins se fusionan.
**Decisión:** Los exportadores leen `split.branches` para derivar condiciones por rama consolidada (`<= edges[max_bin]`), enviando la última rama al `ELSE` residual. La función `_merged_bin_branches` valida que la partición sea contigua y exhaustiva antes de exportar.

---

## §17. Layout and Theme Decisions (Phase 3.11.a)

### 17.1 Google Colab Theme
**Contexto:** El tema oscuro previo (VS Code Dark+ con jerarquía de 3 niveles, §15.1) y el claro no compartían una paleta coherente, y los diálogos nativos (wizard, QMessageBox) ignoraban parcialmente el QSS bajo el estilo nativo de Windows.
**Decisión:** Se eligió la paleta de Google Colab (Dark/Light) por su familiaridad para los analistas (similar a VS Code/Colab) y se forzó el estilo `Fusion` (`app.py`) para que los QDialog respeten el QSS. Las paletas viven en `frontend_v3/theme.py` (`PALETTES`) y se aplican por sustitución de tokens `$TOKEN` sobre `resources/styles.qss`, con fail-fast si queda algún token sin resolver.
**Consecuencia:** Un único template QSS sirve a ambos temas; los `QGraphicsItem` (que ignoran el QSS) se recolorean explícitamente desde la paleta activa en cada render.

### 17.2 Excel-like Tabs
**Contexto:** El área central usaba un `QSplitter` vertical con el canvas del árbol arriba y las pestañas (Ganancias/Riesgos/Reglas/Resumen) ancladas en una franja inferior de 100-200 px, demasiado estrecha para trabajar los reportes.
**Decisión:** Se sustituyó el `QSplitter` vertical por un `QTabWidget` principal. Motivo: maximizar el espacio del árbol y evitar que el usuario tenga que redimensionar manualmente los paneles. Cada pestaña (Árbol, Ganancias, Riesgos, Reglas, Resumen) ocupa TODO el área central, como una hoja de Excel; la pestaña 0 hospeda el canvas real del árbol.
**Consecuencia:** Los reportes y métricas ganan toda la altura de la ventana; el canvas deja de competir por píxeles con la barra de pestañas. El cambio de pestaña programático (`setCurrentWidget`) sigue llevando al analista a "Riesgos" tras evaluar OOS/OOT.

### 17.3 Bounded Properties Panel
**Contexto:** El panel derecho de propiedades (HUD) podía expandirse sin límite arrastrando el handle del splitter, llegando a sobredimensionarse frente al área de trabajo.
**Decisión:** El panel derecho se acotó a un máximo de 400px (mínimo 200px) y se conectó al menú Ver para poder ocultarlo (`_act_toggle_hud` → `setVisible`), priorizando el espacio del canvas. Tamaños iniciales del splitter principal: 250/800/300 (izquierda/centro/derecha).
**Consecuencia:** El canvas central siempre conserva la mayor parte del ancho de la ventana; el HUD sigue accesible pero no puede dominar el layout.

---

## §18. GUI Presentation Decisions (Phase 3.11.a.1)

### 18.1 QPainter nodes (no HTML)
**Contexto:** Los nodos HTML de la 3.11.a (`QGraphicsTextItem.setHtml()`) dependían del auto-ajuste del motor de rich text: la caja se medía DESPUÉS de renderizar el contenido, lo que dejaba huecos muertos dentro de la tarjeta, rompía la geometría fija del layout y obligaba a sondar `QTextDocument` para conocer el tamaño real. Además, cada cambio de zoom re-renderizaba HTML en todos los nodos.
**Decisión:** `NodeItem` se reescribió pintándose ENTERAMENTE con `QPainter` (sin HTML), con geometría fija `NODE_W × NODE_H` (220×126 px): cabecera de 26 px (banda semáforo/`ACCENT`, texto blanco bold elidido), filas por clase, fila Total (N), barra apilada de 10 px y footer de 20 px, todas ancladas a coordenadas exactas dentro del bounding rect. El cuerpo es blanco puro en ambos temas (metáfora de "hoja de auditoría": el nodo es un documento, no un widget tematizado).
**Consecuencia:** El layout (`_layout_tree`) usa las constantes del módulo directamente — cero medición de contenido, cero espacio vacío; el render es más barato (primitivas de pintura en lugar de documentos HTML) y cada banda tiene posición exacta y auditable. Verificado con tests pixel-level y de geometría en `tests/test_tree_view.py`.

### 18.2 QPalette forzada en ventanas nativas
**Contexto:** Bajo el estilo nativo de Windows, el chrome de `QWizard`/`QDialog` (cabecera, marcos de botones, texto deshabilitado) heredaba el modo claro/oscuro DEL SISTEMA OPERATIVO, no el tema de la aplicación: el wizard mostraba cabecera oscura en tema claro y texto ilegible en tema oscuro.
**Decisión:** Además del QSS por tokens (§17.1), se fuerza una `QPalette` construida desde la paleta activa (`theme.apply_palette()`, roles Window/WindowText/Base/AlternateBase/Text/Button/ButtonText/Highlight/HighlightedText + grupo Disabled), aplicada en el arranque y en cada cambio de tema. El wizard se ancla además al estilo `Fusion` (`QStyleFactory.create("Fusion")` con referencia viva) y a `QWizard.WizardStyle.ClassicStyle`, porque `AeroStyle` delega la cabecera y la botonera al tema del SO.
**Consecuencia:** Diálogos y asistente siguen el tema de la app en ambos modos, independientemente del modo de Windows. Misma política fail-fast que `render_stylesheet`: tema desconocido → `ValueError`.

### 18.3 Copia TSV al portapapeles en tablas de datos
**Contexto:** Las tablas de la GUI (tabla de ganancias, secuencia de poda) mostraban datos de auditoría que el analista necesitaba trasladar a Excel/Word; no existía vía de exportación rápida distinta del reporte HTML.
**Decisión:** Toda tabla de datos soporta Ctrl+C vía `QShortcut(QKeySequence.StandardKey.Copy, tabla, context=WidgetWithChildrenShortcut)`, copiando la selección (o la tabla completa si no hay selección) como TSV: cabeceras en la primera línea, celdas separadas por `\t`, filas por `\n` (REGLA CRÍTICA 4.1.1 de `docs/3.11_gui_design_system.md`). El contexto acotado es obligatorio para no secuestrar Ctrl+C de otros widgets de la ventana.
**Consecuencia:** Pegado directo en Excel/Word sin exportar archivo. Implementación de referencia genérica en `ReportsPanel._copy_selection_to_clipboard` (acepta cualquier `QTableWidget`; desde el 25/10/2026 es `@staticmethod` para compartirla sin acoplar instancias, y su fallback "sin selección → toda la tabla" itera las celdas directamente porque `selectAll()` es no-op en `SelectionMode.SingleSelection`). Cobertura actual: tabla de ganancias ✅ (con test), `PruneDialog` ✅ (25/10/2026, con test), matriz 2×2 exenta (`NoSelection`).

### 18.4 Layout clásico con pestañas inferiores (sobre el "Excel puro")
**Contexto:** La 3.11.a (§17.2) llevó las pestañas a página completa con la barra ARRIBA (posición por defecto de `QTabWidget`). La reescritura del diseño 3.11 al estándar clásico de estaciones de árboles (circa 2001) exigía la ergonomía operativa completa: barra de menús clásica, panel izquierdo de tres bloques y la barra de pestañas anclada ABAJO.
**Decisión:** Se adoptó el layout clásico: barra de 8 menús (File, Edit, View, Format, Analysis, Tree, Window, Help — los cuatro últimos con placeholders deshabilitados asignados a 3.11.c/d), toolbar compacta `IconOnly` 16×16 con tooltips obligatorios, panel izquierdo `QSplitter` vertical con 3 `QGroupBox` apilados (Project Explorer / Tree Map / Data Viewer) y `QTabWidget` principal con `TabPosition.South` (pestañas inferiores, metáfora de hojas de Excel conservada pero ancladas abajo).
**Consecuencia:** La disposición coincide con la referencia visual del estándar clásico (`docs/3.11_classic_tree_ui_reference.md`) y con el diseño 3.11 reescrito (§2); las pestañas siguen ocupando toda el área central (la ganancia de espacio de §17.2 se conserva) y la barra inferior deja la franja superior para menús y toolbar, como en la estación clásica.

### 18.5 Cabecera de nodo: "Node <id>" / "Nodo <id>" vía tr()
**Contexto:** El brief visual pedía el literal fijo `"Nodo {id} — "` en la cabecera del nodo, lo que habría bloqueado la retraducción en caliente (el prefijo quedaría siempre en español).
**Decisión:** La cabecera se compone vía `tr("tree_prop_node")` ("Node"/"Nodo"): en un nodo terminal es estrictamente `Node <id>` / `Nodo <id>`; en un nodo interno se añade ` — <predictor>`. Terminología obligatoria del Estándar Clásico de Estaciones de Árboles (circa 2001): "Nodo" / "Nodo terminal"; queda prohibido "Hoja/Leaf" en los textos visibles de la GUI.
**Consecuencia:** La cabecera se retraduce en caliente con el resto de la escena (mismo `refresh()`); en ES produce exactamente el literal del brief.

### 18.6 Footer de nodo terminal: solo Gini (sin KS)
**Contexto:** El brief visual pedía "Gini + KS" en el footer de los nodos terminales, pero `TreeNode` no expone KS y calcularlo en el frontend violaría la sala limpia (capa analítica pura en `backend_v3/`).
**Decisión:** El footer de un nodo terminal muestra solo el Gini del nodo (derivado de `pd_final`, presentación sin pandas); los nodos internos muestran p-valor ajustado + estadístico del split (precomputados por el backend). Añadir KS requeriría un campo nuevo en `TreeNode` (cambio de contrato de backend; no hay fase que lo exija).
**Consecuencia:** Cero cálculo analítico en `frontend_v3/tree_view.py`; el footer es auditable campo a campo contra el backend.

### 18.7 Empty dict vs RuntimeError en get_data_preview (Phase 3.11.b.1)
**Contexto:** La familia de lecturas puras `describe_*` de `Session` (`describe_dataset`, `describe_target`, `describe_weight_column`, `describe_population_column`) lanza `RuntimeError` cuando no hay dataset cargado (`session_state.py`: guardas al inicio de cada método). Para el Data Viewer (decisión D3 del diseño auditado `docs/3.11.b_design_treemap_dataviewer.md`, corrección O3), el frontend necesita pintar un estado vacío simple (tabla sin datos) sin capturar excepciones en el flujo normal de arranque de la ventana.
**Decisión:** `Session.get_data_preview(n_rows=50)` devuelve el dict vacío `{"columns": [], "rows": [], "n_total": 0, "truncated": False}` cuando `self._df is None`, en lugar de lanzar `RuntimeError`. Además, toda celda se serializa a tipo nativo de Python (`int`/`float`/`str`/`bool`) y los valores ausentes del CSV (`pd.isna`) como `None`: cero escalares numpy/pandas en el retorno, dict JSON-serializable (requisito O3 de la auditoría del diseño).
**Consecuencia:** El frontend (3.11.b.2) distingue "sin dataset" con una sola comprobación (`n_total == 0`), sin `try/except`; el contrato es testeable sin Qt y queda listo para serialización JSON en la futura capa MCP (Fase 5). La divergencia queda acotada a este método: la familia `describe_*` mantiene su semántica fail-fast sin cambios.

### 18.8 Matriz de costos en SessionState sin fingerprint (Phase 3.11.c.3)
**Contexto:** La Fase 3.11.c introduce una matriz de costos de clasificación errónea N×N (asimétrica; filas = clase real, columnas = clase predicha) editada en el wizard (pestaña "Costs" del `AdvancedOptionsDialog`) y almacenada en `SessionState.cost_matrix` como tupla de tuplas inmutable. La regla general de gobernanza dice "un modelo con parámetros distintos es un modelo distinto" (params_fingerprint único), lo que sugeriría incluir la matriz en el fingerprint.
**Decisión:** La matriz se almacena en `SessionState` para trazabilidad y se expone en los reportes, pero NO entra en el `params_fingerprint` del TreeBuilder en esta fase, porque el motor de crecimiento actual no la utiliza: no altera la topología del árbol ni las PD por hoja, así que dos modelos con costos distintos son numéricamente idénticos bit a bit. Incluirla en el fingerprint sería una diferencia ficticia (mismo modelo, huella distinta). La matriz se incluirá en el fingerprint cuando el TreeBuilder implemente poda o crecimiento basado en costos (Fase 3.11.d o 4.0). Además, la tupla vacía `()` equivale a "sin costos" y no se valida (el endurecimiento de `fix_spec` —cuadrada N = nº de clases, diagonal fija a 0, valores finitos ≥ 0— solo aplica a matrices no vacías).
**Consecuencia:** El contrato de `fix_spec` gana el parámetro keyword-only `cost_matrix=None` (ver `docs/api.md`); la topología y las métricas del modelo son independientes de la matriz en esta fase; los umbrales de clasificación óptimos basados en costos quedan como uso futuro documentado (diseño `docs/3.11.c_design_univariate_cost_matrix.md` §3.2).

### 18.9 Intervención manual: nuevo TreeModel con re-indexado BFS (Phase 3.11.d)

**Contexto:** La Fase 3.11.d introduce la intervención manual del analista sobre el árbol entrenado (menú contextual del canvas; `prune_branch` implementado, Grow/Select/Define diferidos). `TreeModel` es frozen y su `__post_init__` exige alcanzabilidad total desde la raíz, lo que prohíbe tanto mutar el modelo como construir intermedios con nodos huérfanos (la estrategia de "modelo temporal" del diseño original no era construible; zona gris resuelta en `audit_log.md`, entrada del 25/10/2026).

**Decisión:** Toda intervención manual genera un `TreeModel` NUEVO (el original nunca se muta): se modifica la lista de nodos en memoria y se re-indexa en BFS completo (`Session._reindex_tree`, lógica simplificada de `pruning.py::_rebuild` sin depender del `Pruner`), preservando la invariante `node_id == index` y garantizando que no quedan nodos huérfanos. El fingerprint hereda el del modelo original con un sufijo de intervención manual incremental (`-iN`, N = contador de overrides de la sesión; renombrado de `-pN` en el saneamiento post-auditoría del 25/10/2026 para eliminar la colisión con el sufijo de poda `-p{alpha}` de `pruning.py` — ver `docs/audit_log.md`, mini-cierre del 25/10/2026, ZG-1). Cada acción se registra en el log inmutable `SessionState.manual_overrides` —tupla `(timestamp, node_id, action, params_str, fp_before, fp_after)`—, consultable desde el botón "Ver Auditoría" del HUD (`ManualOverrideDialog`). En modo BANKING la GUI exige confirmación explícita (`QMessageBox`) antes de llamar a `Session.intervene_node`; en modo RESEARCH se aplica directamente (y queda igualmente registrada).

**Consecuencia:** La paridad K=2 de los modelos entrenados normalmente no se ve afectada (la intervención es una acción posterior al entrenamiento); el fingerprint sufijado deja traza inequívoca de que el modelo fue intervenido manualmente; el contrato público gana `Session.intervene_node(node_id, action, payload=None)` (ver `docs/api.md`). Las acciones Grow Tree / Select Predictor / Define Split quedan diferidas a una fase posterior (requieren crecimiento interactivo nodo a nodo del `TreeBuilder`).

### 18.10 Terminología dinámica por modo de gobernanza (Phase 3.6.e)

**Contexto:** El backend es agnóstico del dominio, pero la GUI hardcodeaba vocabulario bancario ("PD", "Bad rate", "Malo/Bueno") incluso en modo RESEARCH, donde el analista no trabaja con riesgo de crédito. La Fase 3.6.e separa la semántica de la presentación sin tocar los DTOs del backend (que siguen emitiendo `pd`, `bad_rate`, `n_bad`, …).

**Decisión:** La terminología visible queda atada al `GovernanceMode` con el que se entrenó el modelo (congelado en el `params_fingerprint`); NO hay toggle en caliente (el modo tiene efectos numéricos reales —Jeffreys + PD floor— y un toggle cosmético presentaría una PD con floor BCBS CRE 32.4 como "probabilidad" neutra: riesgo de interpretación regulatoria incorrecta). El resolvedor `tr_term(concept, mode)` (`frontend_v3/i18n.py`) mapea conceptos a claves `term_banking_*` / `term_research_*` con paridad EN/ES; los paneles (`ReportsPanel`, `MetricsPanel`, `TreePanel`) exponen `set_governance_mode(mode)`, cableado en `MainWindow._on_wizard_finished`. En modo BANKING las etiquetas visibles se conservan bit a bit idénticas (los resolvedores devuelven `tr(key)` clásico; la invariante §5 del diseño); el mapeo neutro solo aplica en RESEARCH. El backend no cambia (cero impacto numérico; la paridad K=2 y la suite existente quedan intactas).

**Consecuencia:** Un mismo número renderiza con dos cadenas (una por modo) a partir del mismo DTO; jamás se computa dos veces ni con fórmulas distintas. La cobertura RESEARCH de la Fase 3.6.e abarca: cabeceras de la gains table y del export HTML, resumen y matriz del export HTML, matriz de clasificación en pantalla y tooltips de los nodos. Deuda registrada en `docs/roadmap.md` (Deferred): término neutro propio para `reports_matrix_bad_capture_rate` y dataset real Wholesale Customers (validación multi-dominio extensiva, ZG-3 del diseño). Diseño aprobado: `docs/3.6.e_design_non_banking.md`; cierre: `docs/audit_log.md` entrada del 25/10/2026.

### 18.11 UI Granularity and Bidirectional Selection (Hotfix 25/10/2026)

**Contexto:** El Menú Ver ofrecía un único toggle global para todo el panel izquierdo (`_act_toggle_left` → `_left_panel.setVisible`): ocultar un bloque implicaba ocultarlos todos. Además, el Tree Map (decisión D2 del diseño 3.11.b) era estrictamente pasivo: el clic sobre un rectángulo hacía `centerOn` en el canvas principal sin tocar la selección, lo que obligaba al analista a re-localizar el nodo en el canvas para ver su detalle en el HUD.

**Decisión:** (a) El Menú Ver gana un submenú granular ("Toggle Left Panel") con tres acciones checkable —Project Explorer, Tree Map, Data Viewer— que ocultan/muestran los `QGroupBox` individuales del panel izquierdo (`_left_gb_explorer` / `_left_gb_treemap` / `_left_gb_dataviewer`); la acción global se conserva como atributo (compatibilidad con los smoke tests) pero sale del menú. (b) El Tree Map propaga la selección al canvas principal: el clic sobre un rectángulo hace `centerOn` y además `select_node(node_id)`, actualizando el HUD (mapa bidireccional); la dirección inversa (canvas → mapa) sigue siendo el resaltado pasivo de D2.

**Consecuencia:** El analista puede ocultar bloques concretos del panel izquierdo sin perder los demás, y navegar/seleccionar directamente desde el minimapa. El invariante D2 se relaja solo en la dirección mapa → canvas (selección); el mapa sigue sin selección ni foco propios. Corrección asociada del mismo hotfix: el hit-test del minimapa barre todos los ítems del punto (la etiqueta del `node_id` queda visualmente sobre el rectángulo y no debe tragarse el clic). Cierre: `docs/audit_log.md` entrada del 25/10/2026.

**Actualización (25/10/2026, mini-cierre #3):** Los conectores del minimapa ahora replican la geometría del canvas principal (`QGraphicsPathItem` con tres segmentos ortogonales y `mid_y = (y0b + y1t)/2.0`, pluma del token `BORDER` de la paleta activa) en lugar del `QGraphicsLineItem` diagonal de un solo tramo con color fijo. Las etiquetas de `node_id` usan `ItemIgnoresTransformations` para mantener tamaño de pantalla constante bajo el `fitInView` del minimapa (el factor de encaje típico de un árbol de ~15 hojas es ~0.05-0.10, insuficiente para texto normal), color `FG` del tema y `z=1.0` para quedar por encima de los rectángulos. Tests: `tests/test_tree_map.py::test_tree_map_orthogonal_connectors_and_numbered_labels`. Cierre: `docs/audit_log.md` entrada del 25/10/2026 (mini-cierre #3).

> **Actualización (31/10/2026, A2):** el TreeMap previo contenía un
> port del prototipo previo del autor; se reescribió desde cero por Clean
> Room. Ver `docs/3.11.e_design_treemap_rewrite.md`. Esta §18.11 queda
> como registro histórico de la iteración #4-#8; el estado as-built vive
> en 3.11.e.

---

## §19. Exporters (Phase 4.0)

### 19.1 Session wrappers for the production exporters (Phase 4.0.c)

**Context.** Phase 4.0.a/b delivered `backend_v3/exporters.py` with
three pure functions (`export_to_sql`, `export_to_python`,
`export_to_markdown`), each requiring only the frozen `TreeModel`
(Markdown) or `TreeModel` + `ImputationSpec` (SQL and Python, which
bake training-time imputation into the emitted code). The GUI needed
to call these from the File menu without breaking the clean-room
rule (`frontend_v3/` does not import analytical modules). The
obvious alternatives — exposing `Session._imputer` as a public
property, or adding export methods that reach across the boundary —
were rejected because they would either expose an internal cache
(anti-pattern with respect to the rest of the API) or require the
frontend to know the `ImputationSpec` contract.

**Decision.** Three public wrapper methods on `Session`:

    Session.export_to_sql() -> str | None
    Session.export_to_python() -> str | None
    Session.export_to_markdown() -> str | None

Each returns the exporter's string output, or `None` when
`SessionState.tree is None` (parity with `get_gains_table` and
`get_classification_matrix`, which also return `None` on empty
state). The SQL and Python wrappers raise `RuntimeError` if the
model exists but `_imputer` is `None` — a broken invariant after
`train()`, never reachable in normal use, but surfaced loudly to
avoid silently exporting a model without its training-time
imputation constants. The Markdown wrapper does not consult
`_imputer`: the Markdown artefact is descriptive only, and
requiring an imputer would conflate two contracts (scoring vs.
documentation).

**Rationale.** This mirrors the pattern already used by
`get_gains_table`, `get_classification_matrix`, `get_oos_oot_report`,
`get_univariate_trees` and `get_prune_sequence`: every read-only
analytical operation is a method on `Session` that returns a plain
Python type to the frontend. Adding three more follows the project's
architectural contract without inventing a new pattern for what is,
essentially, another read-only accessor. The `None | str` return
type preserves the parity invariant: the frontend can render the
same "not trained yet" state for exports as it already does for
gains tables and confusion matrices.

**Consequences.**

- The GUI never imports `backend_v3.exporters`; only `Session` does
  (via `from .exporters import ...` inside `session_state.py`).
- `_imputer` stays a private attribute, no public property added.
- Exports are non-mutating: `SessionState`, `params_fingerprint` and
  `event_log` are unchanged by any export call (the wrapper only
  reads `tree` and `_imputer`).
- The three wrappers are covered by `tests/test_session_exporters.py`
  (7 tests: `None` before train, content markers after train, shared
  fingerprint across formats).
- Four headless E2E tests (`tests/test_e2e_exporters_gui.py`) verify
  that the menu actions toggle `enabled` correctly and that
  `MainWindow._export_payload` returns a well-formed
  `(content, file_filter, default_name)` without ever opening a
  `QFileDialog`.

**Cross-reference.** `docs/4.0_design_exports.md` §1 (D1–D5,
especially D1 "new module `backend_v3/exporters.py`" and D5
"fingerprint as header"); `docs/audit_log.md` entries of 31/10/2026
(4.0.a), 01/11/2026 (4.0.b) and 01/11/2026 (4.0.c); `docs/api.md`
(§backend_v3.exporters and the three `Session.export_to_*` entries).

### 19.2 Python imputation parity with SQL COALESCE (resolved 01/11/2026)

**Context.** `exporters._python_imputation` opens with a `TODO(zona_gris)` about the brief specifying a single `row.get(col, default)` line: that line covers an absent key but not a key present with a `None` value, while `COALESCE` in the SQL exporter covers both. A `None` reaching the comparison would raise `TypeError` and break the prediction-parity invariant (§3 of `docs/4.0_design_exports.md`).

**Decision.** The specified `row.get(col, default)` line is emitted unchanged and a two-line guard is appended immediately after it:

- `if {variable} is None:`
- `    {variable} = {default}`

The two lines together produce SQL-equivalent behavior for both "absent key" and "present with `None`" cases. This is the conservative resolution: it preserves the brief's `row.get` shape (auditable in the generated code) while closing the parity gap against `COALESCE`.

**Consequence.** The two exporters treat missing values identically. The `TODO(zona_gris)` comment that documented the open question will be removed from `backend_v3/exporters.py` in the first code-touching block of the 4.0.1 categorical-exporters fix, together with the corresponding tests. No change to the numerical output of either exporter is implied by this note; it is a formal closure of the question, not a code change.

**Reference.** `backend_v3/exporters.py::_python_imputation`; `docs/4.0_design_exports.md` §3 (prediction parity); `docs/audit_log.md` entry of 01/11/2026 (this mini-cierre).

### 19.3 Exporters unseen_policy (Phase 4.0.1.a)

**Context.** Los exportadores SQL y Python divergían en el tratamiento de categorías no vistas (SQL devolvía `NULL`, Python caía a la última rama). Esto violaba el invariante de paridad de predicción de la Fase 4.0.

**Decision.** Se introduce `unseen_policy` como keyword-only en los tres exportadores (SQL, Python, MD) y en sus wrappers. El default es `"exclude"`, que mantiene el comportamiento de SQL (`NULL`/`None`). Los modos `"error"` y `"majority"` se aceptan en la firma pero lanzan `NotImplementedError` hasta la sub-fase 4.0.1.b. Se añade la guarda D4 (validación de cardinalidad estricta en `branches`) para fallar rápido ante modelos malformados.

**Reference.** `docs/4.0.1_design_categorical_exporters.md`; `backend_v3/exporters.py`.

### 19.4 Unseen policy in exporters: `"error"` and `"majority"` (Phase 4.0.1.b)

**Context.** Phase 4.0.1.a established the three-value vocabulary but gated
`"error"` and `"majority"` with `NotImplementedError`. Production consumers
needed an opt-in strict failure mode and parity with the backend's majority
routing, while the default `"exclude"` artefacts had to remain byte-identical.

**Alternatives considered.**

- Keep the gate: rejected because the public vocabulary would advertise
  behavior that no exporter could produce.
- Alias both modes to `"exclude"`: rejected because it would silently hide
  unseen-category drift and would not replicate backend routing.
- Route SQL errors to an arbitrary child or use weighted counts for majority:
  rejected because both break prediction parity and auditability.

**Decision.** `_ensure_unseen_policy` now validates the complete vocabulary
without gating any admitted mode. In SQL, the categorical catch-all uses
`ELSE 1/0` in `"error"` mode; `threshold` and non-merged `bin_edges` keep
their defensive fallback, and a merged CHAID top branch keeps its real
`ELSE <child>`. Every emitted division-by-zero fallback carries an adjacent
warning, and the header records the strict-versus-permissive database
portability contract. This per-branch warning is the auditable evidence that
the limitation was exported with the rule, not left implicit.

Python raises `ValueError` with predictor and value in `"error"` mode. The
new `_majority_leaf_pd(model)` helper replicates
`validation.predict_leaf_assignment`: maximum physical `n` (not weighted
`n`), minimum `node_id` as tie-break, and `pd_final[0]` as the class-of-interest
PD. SQL and Python freeze that value in their majority fallback. Markdown
changes its header and residual bullet by mode without altering numeric
bullets. Generated Python signatures are `float | None` only for `"exclude"`;
they are `float` for `"error"` and `"majority"`.

**Consequences.**

- All three wrappers forward all three policies; `"exclude"` remains the
  default and preserves the Phase 4.0.1.a artefacts byte for byte.
- PostgreSQL, SQL Server and Oracle abort on `ELSE 1/0`; MySQL and SQLite
  return `NULL` with a warning, so permissive-database consumers must filter.
- Tests cover SQL warnings and fallbacks, Python exceptions and majority
  routing, Markdown bullets, headers, and wrapper forwarding. The existing
  GUI E2E exporter tests require no change.
- This is a material API/artefact change. Publishing `1.0.0rc5` requires
  explicit reviewer approval; until then `1.0.0rc4` remains the PyPI release.

**Cross-reference.** `docs/4.0.1_design_categorical_exporters.md` §5 (A1–A6);
`docs/api.md` §`backend_v3.exporters`; `docs/audit_log.md`, 02/11/2026;
`backend_v3/exporters.py`; `backend_v3/validation.py::predict_leaf_assignment`.

---

## §20. MCP Layer (Phase 5.0)

### 20.1 SDK MCP v1 fijado y adaptación de tipos (Phase 5.0.b)

**Contexto:** El SDK oficial de MCP saltó a la versión 2.0 durante el
desarrollo, renombrando `FastMCP` a `MCPServer` (cita textual del propio
error del SDK 2.3.0 en el .venv: "This is mcp 2.x, where FastMCP was
renamed to MCPServer"; ver `docs/audit_log.md` entrada del 01/11/2026,
Fase 5.0.b).
**Decisión:** Fijar `mcp>=1.0.0,<2.0.0` en `pyproject.toml` (instalada
la 1.30.0 en el .venv). La migración a la v2 se difiere a una fase
futura.
**Consecuencias:** `mcp_v3/dto.py` gana una rama para `enum.Enum` que
usa `.name` (cumple I-3). `evaluate_oos` en el servidor usa un
`n_groups` adaptativo para no romper con datasets de prueba pequeños.

## §21. Batch Scoring y Champion-Challenger (Phase 6)

### 21.1 Escritura batch por chunks, atómica y sin overwrite

**Contexto.** La Fase 4 exportaba el modelo, pero no existía una operación
in-band que puntuara un CSV completo conservando filas, PDs, reglas y
trazabilidad. Cargar toda la cartera y permitir reemplazar un artefacto previo
habría creado riesgos de memoria y pérdida accidental de evidencia.

**Decisión.** `backend_v3/scoring.py::score_batch_to_csv` procesa el CSV en
chunks configurables (default 50 000), aplica la imputación congelada a una copia
de trabajo y conserva los valores crudos en la salida. Cada fila recibe un ID
posicional continuo, fingerprint, hoja, PD, vector JSON, regla, estado de ruta e
imputaciones. El resultado se escribe en un temporal de la carpeta destino y se
publica con `os.replace` únicamente al completar. Cualquier error elimina el
temporal. Si el destino ya existe, se lanza `FileExistsError` antes de crearlo;
input y output deben ser rutas diferentes.

**Consecuencias.** La memoria del batch depende del chunk, no de la cartera
completa; no hay salida final parcial ni sobrescritura por defecto.
`Session.score_batch` devuelve solo un dict-resumen y MCP nunca transporta el
CSV completo in-band.

### 21.2 `ScoringBundle` como contexto mínimo de scoring

**Contexto.** Un `TreeModel` aislado no contiene las medias/modas de train, el
spec completo de predictores ni el dominio original del target. Inferir esos
datos desde el CSV nuevo rompería la reproducibilidad y la regla anti-leakage.

**Decisión.** `ScoringBundle` es un dataclass frozen que reúne `model`,
`imputation`, `predictor_spec`, `target_classes` y `target_class`. El batch y la
comparación consumen ese contexto sin llamar a `fit` ni reajustar reglas. En
Champion-Challenger cada bundle aplica su propia imputación. El retador creado
por `Session.compare_champion_challenger` usa una instancia nueva del motor,
datos y pesos de train existentes y parámetros clonados con overrides explícitos.

**Consecuencias.** El campeón, su fingerprint, imputador, caches y estado de
sesión permanecen inmutables. No se introduce persistencia de modelos ni una
promoción automática; esas capacidades quedan fuera del contrato de Fase 6.

### 21.3 Población común y tabla descriptiva de métricas

**Contexto.** Si cada modelo excluye filas distintas, calcular sus métricas en
sus respectivas poblaciones produciría una comparación sesgada de desempeño.

**Decisión.** `compare_champion_challenger` valida target, dominio de clases y
clase de interés, y calcula `valid_mask = (asign_champ >= 0) &
(asign_chall >= 0)`. Las métricas primarias se evalúan solo sobre esa
intersección; las coberturas se reportan por separado sobre toda la cohorte. En
`error`, una fila no enrutable aborta; en `majority`, los fallbacks quedan
contados. La tabla devuelve AUC, Gini, KS, PR-AUC, Brier y Brier Skill con
`delta = challenger − champion`; si una métrica es `None`, el delta también lo
es. No se declara ganador ni significancia estadística.

**Consecuencias.** La comparación es descriptiva y poblacionalmente pareada, no
una regla de despliegue. GUI y MCP son simples adaptadores: la GUI pinta el DTO
con Ctrl+C → TSV y MCP expone las dos tools (26 en total) con JSON estricto.

**Cross-reference.** `docs/6.0_design_batch_scoring.md` §6;
`docs/api.md` §`backend_v3.scoring` y §`backend_v3.session_state`;
`backend_v3/scoring.py`; `backend_v3/session_state.py`;
`docs/security_audit.md` §6; `docs/audit_log.md`, cierre de Fase 6 del
02/11/2026.

---

## §22. IFRS 9 / ECL (Phase 7)

### 22.1 Escenario único y horizonte simplificado

**Contexto.** Una medición IFRS 9 completa puede requerir escenarios
prospectivos ponderados, perfiles temporales y descuento multi periodo. La
primera entrega necesitaba un contrato reproducible sin presentar esas
capacidades ausentes como implementadas.

**Decisión.** `backend_v3/ecl.py` trabaja con **un único escenario**, sin
ponderaciones macroeconómicas. Calcula ECL a 12 meses y de vida mediante
PD × LGD × EAD. La columna `pd_lifetime` es opcional; si falta, reutiliza la PD
a 12 meses y emite un `UserWarning` explícito. El EIR opcional aplica la
simplificación de un periodo `1 / (1 + eir)`; sin EIR no hay descuento.

**Consecuencias.** El resultado es determinista y acotado, pero no incorpora
curvas multi periodo ni escenarios prospectivos. No se declara certificación de
cumplimiento IFRS 9; la referencia conceptual es IFRS 9, Sección 5.5.

### 22.2 Separación entre PD contable y PD regulatoria

**Contexto.** El árbol puede aplicar un piso regulatorio de Basilea, mientras
que la PD contable usada para ECL debe ser una estimación explícita y no heredar
ese piso silenciosamente.

**Decisión.** La PD contable se recibe mediante la columna indicada por
`pd_column` y el módulo ECL no le aplica ningún piso adicional. Los campos y el
comportamiento regulatorio del árbol permanecen intactos. La calibración
externa, la definición de default y la adecuación *point-in-time* de esa PD son
responsabilidad del usuario.

**Consecuencias.** La PD regulatoria y la contable pueden coexistir como vistas
separadas sin contaminación implícita. Eliminar el piso no equivale a certificar
que la PD esté calibrada para IFRS 9.

### 22.3 Staging determinista con mora y ratio de PD

**Contexto.** La asignación de etapas debía ser explicable, incluir evidencia de
deterioro y evaluar SICR respecto al reconocimiento inicial, sin ocultar reglas
en GUI o MCP.

**Decisión.** La precedencia es: **Etapa 3** si `days_past_due > 90` o
`is_default` es verdadero; en caso contrario, **Etapa 2** si
`days_past_due > 30` o `pd_current > 2 * pd_initial`; en cualquier otro caso,
**Etapa 1**. Los operadores son estrictamente `>`. Si `is_default` no existe, se
considera falso. Toda la lógica reside en backend y las superficies consumen el
mismo resumen.

**Consecuencias.** El staging combina backstops de mora con un ratio de PD
corriente/inicial, es reproducible y conserva conteos por etapa. Estos umbrales
son convenciones operativas de TreeGov, no valores universales prescritos por
IFRS 9.

**Cross-reference.** `docs/7.0_design_ifrs9.md` §5 Q2–Q5 y §6;
`backend_v3/ecl.py`; `backend_v3/session_state.py::Session.calculate_ecl`;
`docs/api.md` §`backend_v3.ecl`; `docs/audit_log.md`, cierre de Fase 7 del
02/11/2026.

---

## §23. Cross-Validation k-fold (Phase 2.1.b)

Decisión de pipeline: esquema CV alternativo al holdout. Cinco
decisiones aprobadas el 03/11/2026.

| ID | Decisión | Consecuencia |
|---|---|---|
| D1 | CV es un modo alternativo; el holdout sigue siendo el default | Cero breaking change: todo el código existente usa `scheme="holdout"` sin cambios |
| D2 | k-fold estratificado (misma proporción de clase por fold) | Reutiliza la lógica de permutación por clase de `stratified_split` |
| D3 | Se reporta media ± desviación estándar sobre los k folds | `evaluate_oos` en modo CV devuelve `metrics_mean` + `metrics_std` + `metrics_per_fold` |
| D4 | El modelo final se entrena con el 100% de los datos | CV solo estima desempeño; no hay k modelos finales. `_X_train` = todos, `_X_test` = None en modo CV |
| D5 | `validation_scheme` y `cv_k` entran en `params_fingerprint` SOLO si difieren del default | Los fingerprints holdout existentes (14 UCI + internos) no cambian. Los modelos CV tienen fingerprint distinto |

Referencia: `docs/audit_log.md` entrada del 03/11/2026 (B2a).

## §24. SVG Icon Infrastructure (Phase 2.1.b, deuda B1)

Decisión de presentación: sustituir los `QStyle.StandardPixmap` nativos
por iconos SVG propios.

**Contexto.** La toolbar y el wizard usaban pixmaps nativos de Qt
(`QStyle.StandardPixmap.SP_*`). Son fijos, no coloreables por tema, y
visualmente distintos entre plataformas. El diseño 3.11 §1 ya preveía
iconos SVG propios; la Fase 3.11.a los difirió.

**Decisión.** Set de 22 iconos SVG de Bootstrap Icons v1.11.3 (MIT),
descargados vía `scripts/fetch_icons.py` (idempotente), guardados en
`frontend_v3/resources/icons/` con nombres semánticos. Helper
`frontend_v3.icons.load_icon(name, theme)` sustituye `currentColor` por
`$FG` de la paleta activa al cargar y devuelve un `QIcon` coloreado por
tema. Reemplazo completo de `QStyle.StandardPixmap` en `main_window.py`
(9 iconos de toolbar) y `wizard.py` (13 iconos: 4 motores, 3 tipos de
predictor, 4 botones de mover, 2 de gobernanza).

**Alternativas rechazadas.** (a) Material Symbols: sus SVG usan fill hex
baked-in, complicando la sustitución por tema. (b) Iconos propios
diseñados: fuera de alcance, requiere diseñador. (c) Mantener
QStyle.StandardPixmap: no son coloreables por tema ni consistentes
entre plataformas.

**Consecuencias.** 22 SVG versionados en el repo (~30 KB). Toolbar
recoloca sus 9 iconos al cambiar de tema. Wizard usa SVG para motores,
tipos, movimiento y gobernanza. Cero ocurrencias de
`QStyle.StandardPixmap` en `frontend_v3/` (verificado). El icono para
RESEARCH es Bootstrap `search`: v1.11.3 no incluye `flask.svg` y
`search` es la metáfora más cercana.

Referencia: `docs/audit_log.md` entrada del 03/11/2026 (B1).

---

## §25. Packaging: py-modules en pyproject.toml (Phase 1.0.0rc6)

**Contexto.** Hasta `1.0.0rc5`, `pyproject.toml` declaraba
`packages = ["backend_v3", "frontend_v3", "frontend_v3.resources", "mcp_v3"]`
pero no declaraba los tres archivos `.py` sueltos en la raíz
(`treegov.py`, `treegov_gui.py`, `treegov_mcp.py`). Consecuencia: el wheel
publicado en PyPI contenía las carpetas pero no esos tres archivos, y
`pip install treegov` producía un paquete donde el entry point
`treegov-mcp` (declarado en `[project.scripts]`) fallaba con
`ModuleNotFoundError: No module named 'treegov_mcp'`. El fallo pasó
inadvertido en `rc1`–`rc5` porque nadie ejecutó `pip install` en un
entorno limpio seguido de los comandos documentados en el README.

**Alternativas consideradas.**
- (a) Mover `treegov_mcp.py` a `mcp_v3/__main__.py` y cambiar el entry
  point. Rechazado: rompe la convención `python treegov_mcp.py`
  documentada y requiere mover también los otros dos archivos por simetría.
- (b) Declarar `py-modules` con los tres archivos. Adoptado.
- (c) Usar `include-package-data` con `MANIFEST.in`. Rechazado: más
  complejo y sigue requiriendo declarar los archivos explícitamente.

**Decisión.** Añadir `py-modules = ["treegov", "treegov_gui", "treegov_mcp"]`
a `[tool.setuptools]`. Complementar con `tests/test_packaging.py`
(4 tests) para prevenir la regresión antes de cada publicación.

**Consecuencias.**
- El wheel incluye los 3 archivos raíz y los entry points funcionan.
- Cualquier nuevo `.py` en la raíz debe añadirse a `py-modules` o fallará
  `test_py_modules_declared`.
- La verificación manual del wheel (`python -c` con `zipfile`) sigue
  siendo la comprobación definitiva antes de cada upload (ver `AGENTS.md`
  sección "Verificación del wheel antes de release").

**Nota: `scripts/` NO se empaqueta en el wheel.** El directorio `scripts/`
(`fetch_datasets.py`, `fetch_icons.py`, `update_readme_date.py`,
`validate_uci.py`) contiene herramientas operativas del repositorio, no
parte del paquete instalable: no se declara en `packages` ni en
`py-modules`, de modo que el wheel no las incluye y `pip install treegov`
no expone esos comandos al usuario final. Motivo: dependen del layout del
repo (rutas relativas a `docs/`, fixtures de tests y datasets descargados)
y no forman parte de la API pública documentada en `docs/api.md`. Si
alguna de esas herramientas pasa a ser de uso público, debe moverse a un
módulo instalable y declararse en `pyproject.toml` — no basta con dejarla
en `scripts/`.

**Referencias.** `docs/audit_log.md` entrada del 08/11/2026 (mini-cierre
del bug); `AGENTS.md` sección "Verificación del wheel antes de release";
`tests/test_packaging.py`.

## §26. Consulta del modelo: reglas, acta y casos por nodo (Phase 3.12)

**Contexto.** Rules y Summary eran placeholders, el Data Viewer solo mostraba
el CSV completo y Gains no dibujaba las series ya presentes en su DTO. La
solución debía exponer consultas sin trasladar routing, conteos ni composición
del acta al frontend y sin alterar el modelo entrenado.

**Decisiones.**

1. **Filtro de exportadores aditivo.** `export_to_sql`, `export_to_python` y
   `export_to_markdown` aceptan `node_id: int | None = None` keyword-only.
   `None` preserva la salida anterior; un id exporta ese nodo y sus
   descendientes como nueva raíz, sin la ruta desde la raíz original. Un id
   inexistente produce `KeyError`. `unseen_policy` permanece global.
2. **Acta como DTO nativo.** `Session.get_summary()` devuelve `None` sin
   modelo o un dict con siete bloques: modelo, dataset, partición,
   gobernanza, validación, intervenciones y bitácora. Reutiliza los DTO
   OOS/OOT/CV, no dataclasses ni escalares numpy/pandas. La gobernanza es la
   efectiva (`BANKING`, `RESEARCH` o `CUSTOM`), no una etiqueta forzada. En
   CV, `n_train` cuenta las filas OK de población y `n_test = 0`.
3. **Filas crudas, enrutado imputado.** `Session.get_node_cases()` devuelve
   el mismo DTO que `get_data_preview`, pero limitado al nodo y su subárbol.
   Las celdas mostradas provienen del CSV crudo (`None` para ausentes); la
   asignación de hojas usa `_X_train`/`_X_test`/`_X_oot` imputadas para no
   perder filas por NaN. Train enruta con `"error"`; oos/oot/all con
   `"exclude"`. `"all"` usa el frame crudo completo. La caché `_df_oot`
   conserva las filas OOT crudas post-filtro de población, alineadas con
   `_X_oot`; reset la invalida. Particiones no materializadas devuelven el
   DTO vacío, nunca una excepción de routing.
4. **Presentación nativa y acotada.** Rules, Summary y Data Viewer consumen
   esos contratos sin analítica propia. `GainsCharts` solo calcula ratios de
   presentación ya definidos por el DTO (`n_cum/n_total`,
   `n_bad_cum/n_bad_total`, `bad_rate`, `lift_cum`) y dibuja tres curvas con
   QPainter/QGraphicsView. Beneficio y ROI quedan diferidos: requieren una
   pantalla de ingresos/gastos por clase inexistente.

**Consecuencias.** No cambian crecimiento, scoring, métricas, estado
transaccional ni `params_fingerprint`. La API pública solo gana métodos de
lectura y un parámetro opcional; los consumidores anteriores conservan su
comportamiento. La suite final es 660/660.

**Referencias.** `docs/3.12_design_analysis_workspace.md` §2–§5;
`docs/api.md` (`backend_v3.exporters`, `backend_v3.session_state`);
`docs/audit_log.md`, cierre de la Fase 3.12 del 14/11/2026.

### 26.5 Resolución de zonas grises pre-release (14/11/2026)
- **Visor de casos**: El selector de partición exige un nodo seleccionado. Al deseleccionar, vuelve al preview del CSV.
- **Curvas de ganancias**: Si no hay eventos (`n_bad <= 0`), se ocultan las curvas y se muestra el estado vacío.
- **UI Resiliente**: `RulesPanel` y `SummaryPanel` atrapan excepciones del backend y muestran estado vacío sin colapsar.
- **Nulos en "All"**: `get_node_cases("all")` alinea por índice y omite filas no enrutables, sin `RuntimeError`.
- **Resumen seguro**: `get_summary()` devuelve `governance_mode="CUSTOM"` y params `None` si falta `_last_train_params`.

---

## §27. Remediación Bloque 2A: paridad predictiva, hoja mayoritaria y exportadores productivos (20/11/2026)

**Contexto.** La auditoría integral MRM (`audit_reports/F1_Informe_Ejecutivo_Final.md`) confirmó tres defectos críticos de paridad en inferencia y exportación productiva:
1. `CRIT-01`: `validation.predict_leaf_assignment` y `exporters._majority_leaf_pd` usaban `max(hojas, key=lambda h: (-h.n, h.node_id))`, invirtiendo exactamente el contrato de `unseen_policy="majority"` y asignando la hoja **menos** poblada.
2. `CRIT-04`: `backend_v3/exporters.py` rompía paridad para categorías/modas numéricas (convertidas a texto), omitía `float('nan')` en Python (solo verificaba `is None`), absorbía `NULL` en el `ELSE` del bin superior en CHAID SQL fusionado, emitía identificadores SQL sin delimitadores ANSI `"..."`, no validaba finitud (`NaN`/`±inf`/`bool`) ni ciclos, usaba un f-string vulnerable a `{}`/`"` en `unseen_policy="error"`, y truncaba modelos multiclase (`K > 2`) sin advertencia explícita.
3. Propagación incompleta en `scoring.compare_champion_challenger`: las llamadas a `predict_pd` omitían `unseen_policy=req.unseen_policy`, abortando con `ValueError` cuando `unseen_policy="majority"` enrutaba categorías no vistas.

**Decisiones.**

1. **Fuente única de verdad para hoja mayoritaria (`select_majority_leaf`).** Se expone `backend_v3.validation.select_majority_leaf(model) -> TreeNode`, que selecciona `min(hojas, key=lambda h: (-h.n, h.node_id))` (máximo `n` físico, desempate determinista por menor `node_id`; `ValueError` si el modelo carece de hojas). Tanto `predict_leaf_assignment` como `exporters._majority_leaf_pd` delegan exclusivamente en ella, eliminando la duplicación.
2. **Identificadores ANSI SQL y saneamiento de cabeceras.** Toda columna emitida en SQL se entrecomilla siempre con comillas dobles ANSI (`_sql_ident`: `"` escapado como `""`), habilitando palabras reservadas (`order`, `default`), espacios y comillas. Los textos insertados en comentarios de cabecera (`params_fingerprint`, etiquetas) se sanean sustituyendo `\r`/`\n` por espacio (`_sanitize_comment`).
3. **Paridad de tipos en categorías y modas.** `_is_numeric_scalar` (vía `numbers.Real`, excluyendo `bool`, sin importar `numpy`) distingue escalares numéricos de texto. En SQL (`_sql_value`) y Python (`_python_literal`), los enteros no-bool se emiten como literales enteros, los reales no-bool pasan por el validador de finitud (`_sql_literal`/`_python_number`) y solo los no numéricos se citan como cadenas.
4. **Manejo de `None`/`NaN` sin imports externos y eliminación de f-string.** En Python exportado (cero dependencias y cero imports), tanto la imputación (`_python_imputation`) como las guardas previas en splits numéricos (`threshold` y `bin_edges`) comprueban `val is None or val != val`, cubriendo `None`, `float('nan')` y `np.nan` sobre cualquier tipo. Bajo `unseen_policy="error"`, el mensaje de `ValueError` se construye por concatenación segura de literales `repr(...)` sin f-string, haciéndolo inmune a `{`, `}`, `"` y `\n` en nombres de columna.
5. **Cláusula explícita `WHEN >` + `ELSE <unseen_policy>` en CHAID SQL fusionado.** En `_sql_node` se elimina el atajo que sustituía la rama superior fusionada por `ELSE`. Todas las ramas emiten predicados explícitos (`<= edge[hi]` y `> edge[lo - 1]` con guarda `lo == 0`), cerrando siempre el bloque `CASE` con `ELSE` gobernado por `unseen_policy` (`ELSE NULL` / `ELSE <majority_pd>` / `ELSE 1/0`) para que un `NULL` sin imputación nunca caiga al bin superior.
6. **Validación fail-fast de finitud y ciclos.** `_validate_finite_float` rechaza `bool` y valores no finitos (`NaN`/`±inf`) en literales numéricos, medias de imputación, umbrales y probabilidades de hojas. Todos los recorridos de exportación (`_sql_node`, `_python_node`, `_python_predictors`, `_md_node`) rastrean nodos visitados y lanzan `ValueError` ante ciclos en `child_ids`.
7. **Transparencia explícita multiclase (`K > 2`).** El contrato escalar y el formato de salida para modelos binarios (`K == 2`) permanecen inalterados byte-por-byte. Cuando `len(model.class_labels) > 2`, SQL y Python añaden un comentario explícito tras `policy_header` indicando que se exporta la clase de interés (índice 0) y se omiten `1..K-1`, mientras Markdown añade nota en cabecera y renderiza el vector completo de probabilidades en cada hoja.
8. **Propagación de `unseen_policy` en Champion-Challenger.** `scoring.compare_champion_challenger()` reenvía `unseen_policy=req.unseen_policy` a ambas invocaciones de `predict_pd`.

**Consecuencias.** Se restablece la paridad exacta (`SQL ejecutado en SQLite == Python puro == backend_v3.validation.predict_pd`) en todos los tipos de split, valores faltantes/`NaN`, categorías enteras y nombres de columna complejos. Los fingerprints de modelos existentes y el flujo de entrenamiento no se alteran.

**Referencias.** `audit_reports/F1_Informe_Ejecutivo_Final.md` (`CRIT-01`, `CRIT-04`, `CRIT-12`); `docs/api.md` (`backend_v3.validation`, `backend_v3.exporters`); `docs/audit_log.md` (cierre del Bloque 2A, 20/11/2026).

---

## §28. Remediación Bloque 2B: integridad de sesión, gobernanza Basilea III, poda activa e intervenciones manuales (20/11/2026)

**Contexto.** La auditoría integral MRM (`audit_reports/F1_Informe_Ejecutivo_Final.md`) identificó cuatro defectos críticos en el flujo transaccional de sesión, gobernanza y operaciones post-entrenamiento:
1. `CRIT-03`: `TreeBuilder._governance_label()` y `Session.get_summary()` duplicaban la clasificación de modo de gobernanza y etiquetaban cualquier `pd_floor` no nulo (incluso `0.0` o el antiguo `0.0003` de Basilea II) como `"BANKING"`; además, `TreeBuilder.__init__` admitía `pd_floor >= 0.5` o no finito, y `Session.train()` / `_evaluate_oos_cv()` / `compare_champion_challenger()` omitían `population_col` y `population_ok_values` al invocar `TreeBuilder`, impidiendo que el filtro de población entrara en `params_fingerprint`.
2. `CRIT-05`: `Session.fix_spec()` no excluía `weight_col` ni `population_col` del `spec` cuando `predictors=None`, no rechazaba `+inf` en `weight_col` (ni lo contabilizaba en `describe_weight_column`), y mutaba `self._w_col`/`_pop_col`/`_pop_ok_values` antes de concluir todas las validaciones; de igual forma, `Session.train()` mutaba `_last_train_params` antes de `build()`, y `Session.load_oot()` mutaba `_X_oot`/`_y_oot`/`_df_oot`/`_w_oot` antes de validar pesos y separación temporal, además de tolerar silenciosamente `NaT` en `time_col`.
3. `CRIT-06`: `Session.prune(alpha)` almacenaba `pruned_tree` en `SessionState`, pero todos los consumidores analíticos aguas abajo (tablas de ganancias, matrices de clasificación, `evaluate_oos`, `evaluate_oot`, `get_summary`, `get_node_cases`, `score_batch`, `compare_champion_challenger`, exportadores y `get_rules`) seguían leyendo `state.tree`, dejando la poda desconectada y conservando métricas OOS/OOT obsoletas del árbol sin podar.
4. `CRIT-07`: `Session._reindex_tree()` no remapeaba `parent_id` al compactar nodos tras `intervene_node(..., "prune_branch")`, provocando `ValueError: parent_id incoherente` en árboles de profundidad ≥ 3 cuando se intervenía un nodo interno no raíz; además, `intervene_node()` no rechazaba `bool` en `node_id` ni invalidaba `pruned_tree`/`oos_metrics`/`oot_report`/`_cv_report`.

**Decisiones.**

1. **Fuente única de gobernanza BCBS CRE 32.4 (`BASEL_PD_FLOOR_MIN` y `classify_governance_mode`).** `backend_v3.tree_builder` exporta `BASEL_PD_FLOOR_MIN = 0.0005` y `classify_governance_mode(apply_jeffreys, pd_floor) -> str`: `"BANKING"` exige `apply_jeffreys is True` y `pd_floor >= 0.0005`; `"RESEARCH"` exige `apply_jeffreys is False` y `pd_floor is None`; cualquier otra combinación (incluidos `pd_floor == 0.0` o `0.0003`) se clasifica como `"CUSTOM"`. Tanto `TreeBuilder._governance_label()` como `Session.get_summary()` delegan en esta función.
2. **Cota superior estricta y finitud en `pd_floor`.** `TreeBuilder.__init__` rechaza `bool`, valores no finitos (`NaN`/`±inf`) y valores fuera de `[0.0, 0.5)`, evitando pisos imposibles que inviertan la cota simétrica binaria `pd_floor <= PD <= 1 - pd_floor`.
3. **Propiedad `Session.active_tree` y poda conectada aguas abajo con idempotencia.** Se expone `Session.active_tree` (`pruned_tree` si existe, en caso contrario `tree`). `prune(alpha)` y `get_prune_sequence()` siguen partiendo de `state.tree` (preservando la idempotencia de poda sin apilamiento), mientras todos los consumidores analíticos y de exportación leen `self.active_tree`. Al confirmar `prune()`, se invalidan `self._cv_report = None`, `oos_metrics=None` y `oot_report=None`. La fórmula matemática de `backend_v3/pruning.py` no se modifica en este bloque.
4. **Remapeo completo de `parent_id` e invalidación en `intervene_node`.** `_reindex_tree()` remapea `parent_id` junto a `node_id` y `child_ids` (`None if nd.parent_id is None else mapa[nd.parent_id]`). `intervene_node()` opera sobre `self.active_tree`, rechaza `bool` en `node_id`, e invalida `pruned_tree=None`, `prune_alpha=None`, `oos_metrics=None`, `oot_report=None` y `self._cv_report = None` al confirmar el nuevo árbol.
5. **Exclusión de metadatos, atomicidad transaccional y rechazo de `NaT`.**
   - `describe_weight_column()` contabiliza valores no finitos (`±inf`) dentro de `n_nonpositive`.
   - `fix_spec()` rechaza `weight_col == population_col`, rechaza no finitos en `weight_col`, elimina automáticamente `weight_col`/`population_col` cuando el `spec` se infiere (`spec is None, predictors is None`), falla explícitamente si el llamador los incluyó en un `spec` explícito, y solo actualiza `_w_col`/`_pop_col`/`_pop_ok_values` tras superar todas las validaciones (incluida `cost_matrix`).
   - `train()` solo persiste `_last_train_params` tras completarse `builder.build(...)`, y junto con `_evaluate_oos_cv()` y `compare_champion_challenger()` propaga `population_col` y `population_ok_values` a `TreeBuilder` para que el filtro de población integre `params_fingerprint`.
   - `load_oot()` rechaza cohortes vacías tras el filtro de población, exige ausencia de `NaT` en `time_col` tanto en desarrollo como en OOT antes de comprobar `t_oot.min() > t_dev.max()`, y solo asigna `_X_oot`/`_y_oot`/`_df_oot`/`_w_oot` al final; como defensa en profundidad, `_routed_partition()` y `_node_cases_source()` exigen estado `OOT_LOADED` o `OOT_EVALUATED` para servir datos OOT.
6. **Sincronización de presentación en `MainWindow` (Sala Limpia).** `frontend_v3/main_window.py` incorpora `_active_model()` delegando en `Session.active_tree`, refresca `_lbl_explorer_model`, `_hud_reset()`, `_metrics_panel.set_report(self._session.get_oos_oot_report())`, `_refresh_reports_panel()` y `_data_viewer.refresh_cases(None)` tras `_on_prune()` y `_execute_prune_branch()`.

**Consecuencias.** Los árboles podados o intervenidos se reflejan coherentemente en evaluación OOS/OOT, tablas de ganancias, matrices de clasificación, exportación SQL/Python/Markdown, reglas, scoring batch, Champion-Challenger y GUI, sin métricas obsoletas ni fugas de columnas auxiliares/OOT fallidas. Los fingerprints de sesiones con filtro de población cambian ahora al distinguir `population_col` y `population_ok_values` (trazabilidad MRM).

**Referencias.** `audit_reports/F1_Informe_Ejecutivo_Final.md` (`CRIT-03`, `CRIT-05`, `CRIT-06`, `CRIT-07`); `docs/api.md` (`backend_v3.tree_builder`, `backend_v3.session_state`); `docs/audit_log.md` (cierre del Bloque 2B, 20/11/2026).

---

## §29. Remediación Bloque 2C: provisión IFRS 9 / ECL y endurecimiento de seguridad MCP (20/11/2026)

**Contexto.** La auditoría integral MRM (`audit_reports/F1_Informe_Ejecutivo_Final.md`) confirmó dos hallazgos críticos restantes de la Ola 1:
1. `CRIT-02` (IFRS 9 / ECL): `frontend_v3/ecl_dialog.py` solicitaba la tasa `EIR (%)` en escala porcentual pero la enviaba sin dividir entre 100 a `Session.calculate_ecl` (error de factor 100× que colapsaba la ECL con tasas como `12`), `ECLConfig` permitía tasas negativas hasta `-1` (generando factores de descuento `> 1` por encima de la EAD), `backend_v3/ecl.py` no imponía `PD = 1.0` para exposiciones en Etapa 3 (default / deterioro crediticio conforme a IFRS 9 §5.5 y Apéndice A), no calculaba la provisión contable combinada por etapa (`total_ecl_staged` = Etapa 1 a 12 meses + Etapas 2 y 3 a vida completa), ni rechazaba booleanos, DataFrames vacíos, `pd_lifetime < pd_12m` o colisiones de `pd_column`.
2. `CRIT-15` (seguridad y validación del servidor MCP): `mcp_v3/server.py` aceptaba rutas arbitrarias sin confinamiento ni restricción de extensión `.csv` (exponiendo path traversal y sobrescritura de archivos en `score_batch`), degradaba silenciosamente errores tipográficos en `governance_mode` y `target_type` dentro de `train()` (duplicando el literal `0.0005`), casteaba ingenuamente claves en `fix_spec()` (`int(k)` / `str.isdigit()` susceptible a fallos con dígitos Unicode `"²"`, enteros negativos `"-1"` y claves texto con ceros a la izquierda `"01"`), omitía cotas numéricas (`NaN`/`Inf`/`bool`) y bloqueo reentrante de la sesión compartida, dejaba 5 herramientas de lectura sin `_jsonable` ni normalización de claves numpy/enum en `mcp_v3/dto.py`, y `treegov_mcp.py` no instalaba la guardia de Caja Blanca (`install_import_guard()`) antes de importar el servidor.

**Decisiones.**

1. **Unidades UI `% -> decimal` y dominio no negativo de `EIR`.** `ECLDialog` mantiene la entrada visible en porcentaje (`EIR (%)`, rango `[0.0, 200.0]`, 4 decimales), exige `pd_column` no vacío y convierte `eir = self._eir_spin.value() / 100.0` al despachar `ECLWorker` (conversión pura de presentación, preservando Sala Limpia). `ECLConfig.__post_init__` rechaza booleanos, valores no finitos y tasas `< 0.0`. Se conserva documentado que el factor `1 / (1 + eir)` es la simplificación de descuento de un periodo de v1.
2. **Regla obligatoria Etapa 3 (`PD = 1.0`) y provisión combinada por etapa (IFRS 9 §5.5).** En `backend_v3/ecl.py`, toda exposición clasificada en Etapa 3 (`is_default` o `days_past_due > 90`) fuerza automáticamente `pd_12m = 1.0` y `pd_lifetime = 1.0`. `ECLRow` añade el campo `ecl_applicable` (`ecl_12m` en Etapa 1; `ecl_lifetime` en Etapas 2 y 3) y `ECLSummary` añade `total_ecl_staged = math.fsum(row.ecl_applicable for row in rows)`. Además se rechazan DataFrames vacíos, `pd_column` vacío o en colisión con columnas reservadas (`_REQUIRED_COLUMNS` + `"is_default"`), columnas booleanas (nativas u `object`) y `pd_lifetime + 1e-12 < pd_12m`. `ECLDialog` renderiza las 6 métricas ordenadas con `ecl_total_staged` en primera fila (paridad i18n EN/ES).
3. **Confinamiento de rutas `TREEGOV_MCP_ROOT`, extensión `.csv` y bloqueo de sobrescritura.** `mcp_v3/server.py` introduce `_get_allowed_root()` (`TREEGOV_MCP_ROOT` validado como directorio existente, o `Path.cwd().resolve()` por defecto) y `_resolve_csv_path()` exigiendo `relative_to(allowed_root)` (captura `..` y symlinks fuera de raíz), rechazo de bytes nulos y extensión estricta `.csv` en las 5 herramientas de archivos (`load_dataset`, `load_oot`, `compare_champion_challenger`, `calculate_ecl`, `score_batch`). En `score_batch`, se bloquea explícitamente `output_path == csv_path` y cualquier sobrescritura de un archivo existente (`forbid_existing=True`).
4. **Validación fail-fast en `train()` y coerción segura por clases observadas en `fix_spec()`.** `train()` importa `BASEL_PD_FLOOR_MIN` desde `backend_v3.tree_builder` y exige valores estrictos (`target_type` en `{"binary", "categorical"}`, `governance_mode` en `{"banking", "research"}`). `fix_spec()` rechaza `population_ok_values=[]`, coacciona claves contra las clases realmente observadas en `describe_target(target)` (soportando `"-1"`, preservando `"01"` cuando el target es texto, evitando fallos con `"²"` y rechazando booleanos y colisiones de claves tras normalización).
5. **Cotas numéricas, `RLock`, `_jsonable` completo y Caja Blanca en `treegov_mcp.py`.** Helpers `_validate_int`/`_validate_float` rechazan `bool`, `NaN`/`±Inf` y valores fuera de rango en todos los parámetros numéricos expuestos; `_session_lock = threading.RLock()` serializa el acceso a `_session`; `_jsonable` normaliza claves `dict` numpy/enum en `mcp_v3/dto.py` y envuelve todos los retornos dict/list de las 27 herramientas (contrato exacto de 27 herramientas preservado); `treegov_mcp.py` ejecuta `install_import_guard()` antes de importar `mcp_v3.server`.

**Consecuencias.** Se elimina el error de factor 100× en el diálogo ECL, la provisión reportada refleja la contabilidad combinada por etapa de IFRS 9 §5.5 con `PD = 1.0` en incumplimiento, y la superficie MCP queda confinada a un directorio autorizado, protegida frente a sobrescrituras, errores silenciosos de gobernanza y entradas malformadas sin romper el contrato de 27 herramientas ni la paridad I-3.

**Referencias.** `audit_reports/F1_Informe_Ejecutivo_Final.md` (`CRIT-02`, `CRIT-15`); `docs/api.md` (`backend_v3.ecl`, `mcp_v3`); `docs/audit_log.md` (cierre del Bloque 2C, 20/11/2026).

---

## §30. Remediación Bloque 2D: soporte multiclase extremo a extremo y endurecimiento del asistente (20/11/2026)

**Contexto.** La auditoría integral MRM (`audit_reports/F1_Informe_Ejecutivo_Final.md`) confirmó dos defectos críticos que abrían la Ola 2 de remediación:
1. `CRIT-08` (soporte multiclase $K \ge 3$ incompleto extremo a extremo): `Session` ejecutaba seis llamadas forzadas a `.astype(int)` sobre la columna target (`partition`, `_partition_cv`, `_evaluate_oos_cv` y `load_oot`), impidiendo targets multiclase de texto (ej. `"Low"/"Mid"/"High"`, `"01"/"02"/"A3"`); `Session.get_gains_table()` omitía la traducción canónica `_translate_y_to_internal(y)` en $K > 2$ (contando la clase original `0` como evento en lugar de `target_class`); `Session.train()` fijaba por defecto `target_type=TargetType.BINARY`, provocando fallo en GUI/asistente al entrenar $K \ge 3$ porque `ModelWizard` y `MainWindow` no propagaban `target_type`; y `ReportsPanel` renderizaba solo una tabla fija `2 × 2` (UI y HTML) sin propagar ni mostrar las etiquetas reales de clase $K \times K$.
2. `CRIT-16` (corrupción silenciosa de validación y matriz de costos en `ModelWizard`): la opción `"No validar"` (`_rb_none`) seguía habilitada pero `ModelWizard.current_config()` la colapsaba silenciosamente a `"holdout"`, contraviniendo SR 11-7 y ocultando el esquema real; `GovernancePage._refresh_summary()` mostraba `train_frac` incluso bajo Validación Cruzada (`cv`) e interpolaba `engine`/`target` sin escape HTML; `AdvancedOptionsDialog.get_cost_matrix()` clampeaba silenciosamente entradas inválidas (`"abc"`, negativos, `inf`/`nan`) a `0.0` e inyectaba una matriz fantasma todo-ceros `((0.0, 0.0), (0.0, 0.0))` al editar solo hiperparámetros; y cambiar de target en `PredictorsPage` conservaba una `_cost_matrix` obsoleta de dimensión incompatible.

**Decisiones.**

1. **Coerción condicional del target y atomicidad en `load_oot` (`backend_v3/session_state.py`).** Se introduce `_coerce_target_series(series)`: preserva `series.astype(int)` cuando `len(target_classes) == 2` (paridad exacta `{0, 1}`) y mantiene el `dtype` y valores originales cuando $K > 2$, reemplazando las 6 conversiones forzadas en `partition()`, `_partition_cv()`, `_evaluate_oos_cv()` y `load_oot()`. En `load_oot()`, se valida atómicamente antes de mutar cachés que el target carezca de `NaN` y que todos sus valores observados pertenezcan a `set(st.target_classes)` (`ValueError` descriptivo ante clases no vistas).
2. **Traducción canónica en `get_gains_table`, propagación de `class_labels` y resolución segura de `target_type`.**
   - `Session.get_gains_table()` traduce `y` vía `_translate_y_to_internal(y)` cuando `len(tree.class_labels) > 2`, garantizando que `n_bad` e índice `0` correspondan exactamente a `target_class` (paridad intacta para $K = 2$).
   - `ClassificationMatrix` añade el campo aditivo `class_labels: tuple[str, ...] = ()` (vacío en $K = 2$); `build_classification_matrix_multiclass(..., class_labels=())` valida `len(class_labels) == K` cuando se proporciona y `Session.get_classification_matrix()` propaga `tree.class_labels`.
   - `Session.train(..., target_type: TargetType | str | None = None)` resuelve `None` automáticamente desde `len(st.target_classes)` (`BINARY` si $K = 2$, `CATEGORICAL` si $K > 2$), acepta estrictamente `"binary"`/`"categorical"` como `str` (rechazando cualquier otro valor con `ValueError`), preserva el pass-through fail-fast de `TargetType` hacia `TreeBuilder` y persiste siempre el `TargetType` resuelto en `_last_train_params["target_type"]`.
3. **Cableado Sala Limpia y matriz $K \times K$ en presentación.** `ModelWizard.current_config()` expone `"target_type": "CATEGORICAL" if n_classes() > 2 else "BINARY"` (string plano sin importar `backend_v3.types`), reenviado por `MainWindow._train_pipeline()` a `Session.train()`. `ReportsPanel._repaint_matrix()` y `_build_report_html()` renderizan dinámicamente la matriz completa $K \times K$ con etiquetas reales (`Pred: <label>` / `Actual:`|`Real: <label>`, scroll automático si $K > 4$) cuando `confusion_matrix` no está vacía, preservando bit a bit el formato binario `2 × 2` (`BANKING` y `RESEARCH`) y delegando las cabeceras de `retranslate_ui()` a `_repaint_matrix()`.
4. **Validación obligatoria SR 11-7 y resumen fiel en `ModelWizard`.** `ValidationPage._rb_none` permanece visible pero deshabilitado (`setEnabled(False)`) con aviso/tooltip SR 11-7 (`step3_none_notice`); `ValidationPage.isComplete()` devuelve `not self._rb_none.isChecked()` con señal `completeChanged` en `_sync_scheme_controls()`; y `ModelWizard.current_config()` lanza `ValueError` si `validation_scheme == "NONE"`. `GovernancePage._refresh_summary()` muestra el esquema CV real (`k=<cv_k>`) cuando corresponde y escapa `engine`/`target` con `html.escape(..., quote=True)`.
5. **Validación estricta de costos, eliminación de matriz fantasma y limpieza al cambiar target.** `AdvancedOptionsDialog._parse_and_validate_cost_matrix()` fija la diagonal en `0.0`, exige floats finitos `>= 0.0` fuera de la diagonal (rechazando vacío, texto, negativos, `NaN`, `±inf`) y devuelve `()` cuando todas las celdas fuera de diagonal son `0.0`. `AdvancedOptionsDialog.accept()` valida antes de cerrar (guardando `_last_cost_error` y avisando con `QMessageBox.warning` fuera de `offscreen`). `PredictorsPage.target_changed` se conecta a `GovernancePage.reset_cost_matrix()`, reforzado con chequeo de dimensión en `initializePage()` y `_open_advanced_options()`.

**Consecuencias.** Los flujos multiclase $K \ge 3$ (enteros y texto) operan de extremo a extremo en `Session`, CV, OOT, `ModelWizard`, `MainWindow`, `ReportsPanel` y exportación HTML sin romper la paridad binaria $K = 2$, y el asistente impide desactivar silenciosamente la validación o contaminar el modelo con matrices de costos fantasma o desalineadas.

**Referencias.** `audit_reports/F1_Informe_Ejecutivo_Final.md` (`CRIT-08`, `CRIT-16`); `docs/api.md` (`backend_v3.session_state`, `backend_v3.reporting`); `docs/audit_log.md` (cierre del Bloque 2D, 20/11/2026).

---

## §31. Remediación Bloque 2E: estabilidad matemática y numérica de motores (QUEST, CHAID, C&RT, statistics e imputation) (20/11/2026)

**Contexto.** La auditoría integral MRM (`audit_reports/F1_Informe_Ejecutivo_Final.md`) identificó dos hallazgos críticos de cálculo numérico y control en los motores analíticos:
1. `CRIT-09` (`backend_v3/quest_engine.py`): el divisor `W_k - 1` de la varianza ponderada QDA provocaba `ZeroDivisionError` cuando $W_k = 1$ y varianzas negativas cuando $W_k < 1$ (pesos normalizados $\sum w_i = 1$); la fórmula escolar de la cuadrática sufría cancelación catastrófica cuando $v_0 \approx v_1$; la rama lineal LDA y el QDA canónico podían producir cortes fuera de $[\min(x), \max(x))$ dejando una rama vacía; faltaban guardas para multiclase con $n \le K$ (`ValueError: N <= k` en `f_oneway`) y para `_numeric_cut` devolviendo `(None, None)` (`TypeError`); y un predictor degenerado con separación perfecta ($F = \infty$) secuestraba la Etapa 1 bloqueando a otros predictores válidos con $F$ finito.
2. `CRIT-10` (`backend_v3/statistics.py`, `backend_v3/imputation.py`, `backend_v3/crt_engine.py`, `backend_v3/chaid_engine.py`): `bonferroni_adjust(p, m)` lanzaba `OverflowError` cuando $m > 1.8 \times 10^{308}$ (multiplicadores de Kass en alta cardinalidad); `_weighted_median` usaba igualdad flotante exacta `cum_w[idx] == half` sin clamping de índice; `TrainOnlyImputer` aceptaba `±inf` (pudiendo aprender `mean = NaN` ante `[+inf, -inf]`); en C&RT, `_gini_dI` elevaba conteos antes de normalizar (`inf/inf = NaN` o `0/0 = NaN` bajo pesos $\gtrsim 10^{154}$ / $\lesssim 10^{-155}$), los acumulados derechos por resta `total - left` sufrían cancelación bajo ratios de peso $\ge 10^{16}$, y la varianza en regresión sufría cancelación catastrófica ante offsets grandes ($|\mu| \gg \sigma$); y en CHAID, un predictor `CONTINUOUS` constante con `exhaustive=True` fallaba tras `_premerge_empty_bins`, faltaba rechazo de `±inf` y centrado en target continuo, y Exhaustive CHAID podía retroceder a una partición que violaba la regla de Cochran existiendo particiones Cochran-válidas (además de registrar literalmente `(r=2)` en el aviso final).

**Decisiones.**

1. **Varianza ponderada de confiabilidad de Kish, Citardauq y guardas de dominio/control en `QuestEngine` (`backend_v3/quest_engine.py`).**
   - Se sustituye `W_k - 1` en `_qda_cutpoint` por el estimador insesgado de pesos de confiabilidad de Kish (Kish 1965, *Survey Sampling*; Heeringa, West & Berglund 2010):
     $$v_k = \frac{\sum_{i \in k} w_i (x_i - m_k)^2}{W_k - \frac{\sum_{i \in k} w_i^2}{W_k}}$$
     invariante a escala ($w \mapsto c \cdot w$), estrictamente positivo para todo $n_k \ge 2$ y exactamente igual a $n_k - 1$ con pesos uniformes (con fallback seguro a `x_bar` si el denominador degenera por precisión).
   - Se adopta la fórmula de Citardauq (Press et al., *Numerical Recipes* §5.6) para la cuadrática QDA (`q = -0.5 * (b + sign(b)*sqrt(disc))`, `r1 = q/a`, `r2 = c/q`), evitando cancelación cuando $v_0 \approx v_1$.
   - `_qda_cutpoint` devuelve `None` si `xv` es constante; en la rama LDA aplica la restricción inter-medias cuando `qda_root_restriction=True`; y toda salida de `_qda_cutpoint` pasa por una guarda final de dominio que asegura un umbral finito en $[\min(x), \max(x))$ (fallback escalonado `x_bar` $\to$ punto medio $\to$ `xmin`).
   - En `_prepare` se añade `if n <= K: return None`; en `evaluate` se comprueba `if threshold is None and branches is None: return None`; en Etapa 1 (medias y Brown-Forsythe) se priorizan los candidatos con `math.isfinite(statistic)` que superen `< umbral`, conservando el `WARNING` `"no representable"` y retorno `None` únicamente si no existe ningún candidato finito significativo; y en `_gini_sweep_numeric` / `_subset_cut` se emplea suma acumulada inversa / complemento directo y saneamiento de no finitos antes de `argmax`.
2. **Estabilidad de `bonferroni_adjust`, `_weighted_median` y `TrainOnlyImputer` (`backend_v3/statistics.py`, `backend_v3/imputation.py`).**
   - `bonferroni_adjust(p, m)` trata `p == 0.0` retornando `0.0` y evalúa `log_prod = math.log(p) + math.log(m)` (aritmética entera de precisión arbitraria soportada por `math.log(int)` en Python 3), retornando `1.0` si `log_prod >= 0.0`, `min(1.0, math.exp(log_prod))` si `m.bit_length() > 1020`, y `min(1.0, p * float(m))` en el caso ordinario (paridad bit a bit).
   - `_weighted_median(a, w)` aplica clamping `min(searchsorted(...), a.size - 1)` y tolerancia flotante `math.isclose(..., rel_tol=1e-12, abs_tol=1e-15)` (con simetría de orden para empates afectados por redondeo binario en `half`).
   - `TrainOnlyImputer.fit()` y `transform()` rechazan con `ValueError` cualquier valor no finito (`±inf`) en columnas numéricas imputadas por media.
3. **Kernels a prueba de overflow, cancelación y `±inf` en `CrtEngine` (`backend_v3/crt_engine.py`).**
   - `_gini_dI` normaliza probabilidades antes de elevar al cuadrado, usa la identidad sin cancelación $1 - \sum p_k^2 = q(2 - q) - \sum_{k \ne m} p_k^2$ (con $q = \sum_{k \ne m} p_k$) y marca cortes degenerados (`n_l <= 0` o `n_r <= 0`) como `-np.inf`.
   - `_sweep_values` y `_subset_por_tasa` calculan los acumulados derechos mediante suma acumulada inversa (`cumsum(arr[::-1])[::-1]`); `_subset_exhaustivo` calcula el lado izquierdo por producto matricial directo `(~masks).astype(float) @ counts`; y todo `argmax` sanea previamente los valores no finitos a `-np.inf`.
   - En regresión (`evaluate` y `_embedded_split`), se centra `y_c = y - media_global` (Chan, Golub & LeVeque 1983, *The American Statistician* 37(3):242–247) antes de acumular suficientes; `_var_dI` protege divisiones y lados vacíos devolviendo `-np.inf`; y `surrogate_splits` valida finitud en el primario numérico y en los candidatos numéricos.
4. **Centrado de varianza, guardas y elegibilidad de Cochran en `ChaidEngine` (`backend_v3/chaid_engine.py`).**
   - `_reduce_continuous_predictor` rechaza `±inf` en `x` (y en `y` si `target_continuo`) y devuelve `None` si `x` es constante; `_reduce_continuous` rechaza `±inf` en `y`; ambos centran `y_c = y - y_mean` (Chan, Golub & LeVeque 1983) preservando la invariancia de `SSB` y `SSW`.
   - En `evaluate()`, tras `_premerge_empty_bins(counts)` se añade la guarda `if len(groups) < 2: return self._finish_none(...)` antes de registrar el paso 0 de Exhaustive CHAID.
   - En modo `exhaustive=True` se registra paralelamente `step_cochran_ok` y la selección del mínimo `p_adj` se restringe a los estados Cochran-válidos (conservando el historial completo en `diagnostics.exhaustive_steps` y recurriendo a todos los estados solo si la violación es irreductible). El aviso de Cochran final informa el `(r=%d)` real.

**Consecuencias.** Los tres motores, el núcleo estadístico y el imputador conservan paridad exacta con las fórmulas clásicas sin pesos sobre datos limpios, y quedan blindados frente a overflow/underflow de pesos y multiplicadores de Kass, cancelación catastrófica, infinitos, nodos degenerados y violaciones de Cochran en Exhaustive CHAID.

**Referencias.** `audit_reports/F1_Informe_Ejecutivo_Final.md` (`CRIT-09`, `CRIT-10`); Kish (1965), *Survey Sampling*; Heeringa, West & Berglund (2010), *Applied Survey Data Analysis*; Press et al., *Numerical Recipes* §5.6; Chan, Golub & LeVeque (1983), *The American Statistician* 37(3):242–247; `docs/design_decisions.md` §13.4; `docs/api.md`; `docs/audit_log.md` (cierre del Bloque 2E, 20/11/2026).

---

## §32. Remediación Bloque 2F: guardas anti-NaN, Hosmer-Lemeshow OOS invariante al orden, w_accuracy binario y estabilidad PSI/CSI (20/11/2026)

**Contexto.** La auditoría integral MRM (`audit_reports/F1_Informe_Ejecutivo_Final.md`) cerró dos hallazgos críticos adicionales en la Ola 2 de remediación:
1. `CRIT-11` (corrupción silenciosa por `NaN`/entradas inválidas y omisión de `w_accuracy` binario): `TreeBuilder._partition()` permitía que un `NaN` residual en un split numérico (`threshold` o `bin_edges`) pasara a la rama derecha o al último bin; `stratified_split()` y `stratified_kfold()` no rechazaban `NaN` en `y`; `validation.compute_oos_metrics()` y `reporting._validated_routed()` convertían `y` (y `leaf_assignment`) con `np.asarray(..., dtype=int)` antes de validar, truncando silenciosamente `NaN` a enteros negativos (contando filas corruptas como `n_excluded` o rompiendo etiquetas); `compute_oos_metrics()` no validaba finitud ni dominio `[0, 1]` de `p` ni `{0, 1}` en modo binario 1D; `build_classification_matrix()` y `build_classification_matrix_multiclass()` no validaban finitud/`[0, 1]` en `pd_per_leaf` (clasificando `NaN` como `"good"` o ganando `argmax`); y `build_classification_matrix()` dejaba `w_accuracy=None` en el camino binario.
2. `CRIT-12` (Hosmer-Lemeshow OOS, `StabilityMonitor` y `Session.evaluate_oot`): en `validation._binary_metrics()`, cortar por posiciones físicas sin respetar empates hacía el estadístico HL dependiente del orden de filas de `X_test`, reportaba `hl_df = G - 2` (fórmula in-sample) en lugar de `gl = G` en validación externa OOS/OOT (Hosmer, Lemeshow & Sturdivant 2013 §5.2.2) y el clip `_HL_EPS = 1e-15` provocaba explosiones artificiales de `~1e15` cuando una hoja en modo `RESEARCH` emitía `PD = 0.0` con un evento OOS; en `stability.py`, `StabilityMonitor.eps` era código muerto no conectado a `psi_index()`, `leaf_psi()` usaba `max(total_act, 1)` rompiendo la invarianza a escala cuando $\sum w_{\text{oot}} < 1$, `covariate_csi()` devolvía 0 bins / `CSI = 0` falso en variables continuas constantes, usaba `right=False` en contradicción con los intervalos `(a, b]` de `methodology.md`, enviaba `NaN` al último decil o perdía masa en nominales y aceptaba `±inf`; y en `session_state.py`, `Session.evaluate_oot()` crasheaba con `TypeError` bajo `scheme="cv"` (`_X_test is None`) e invertía el signo del `Gini Drop` cuando `gini_train < 0`.

**Decisiones.**

1. **Guardas fail-fast contra `NaN`, no finitos y etiquetas inválidas (`tree_builder.py`, `splitting.py`, `validation.py`, `reporting.py`).**
   - `TreeBuilder._partition()` exige `np.all(np.isfinite(vals))` tanto en splits por `bin_edges` como por `threshold`.
   - `stratified_split()` y `stratified_kfold()` validan `pd.Series(y).isna().any()` antes de estratificar.
   - `validation._validate_int_labels()` valida `y` (y, reutilizado por `reporting._validated_routed()`, también `leaf_assignment`) ANTES de castear a `int`, rechazando `NaN`, `None`, `pd.NA`, `±inf`, booleanos, cadenas y floats fraccionarios (`0.5`). `compute_oos_metrics()` valida además `pv.ndim in (1, 2)`, no vacío, finito, en `[0, 1]` y, en modo 1D, `np.isin(yv, (0, 1)).all()`.
   - `reporting.build_classification_matrix()` valida que cada probabilidad usada en `pd_per_leaf` sea finita en `[0, 1]` y puebla `w_accuracy = (w_tp + w_tn) / w_total` (garantizando paridad `w_accuracy == accuracy` con `weights=None`); `build_classification_matrix_multiclass()` valida todos los componentes de `pd_per_leaf[lid]` en `[0, 1]` finitos.
2. **Hosmer-Lemeshow OOS invariante al orden, `gl = G_eff` y `_HL_EPS = 1e-6` (`validation.py`).**
   - Los cortes del score ordenado avanzan hasta el final de cada bloque de empates (misma convención que `reporting.build_gains_table(tie="preserve")`), garantizando invarianza exacta frente a permutaciones de filas de `X_test`.
   - Siguiendo a Hosmer, Lemeshow & Sturdivant (2013, *Applied Logistic Regression*, 3.ª ed., §5.2.2), en validación externa (OOS/OOT) los parámetros no se estiman sobre la muestra de evaluación, por lo que `hl_groups = g_eff`, `hl_df = g_eff` y `hl_p = chi2.sf(hl_stat, g_eff)` (manteniendo las guardas de llamada `n_groups >= 3` y `n_groups * 5 <= n`).
   - `_HL_EPS` pasa a `1e-6`: los grupos exactamente calibrados en los extremos (`pi_g == 0, O_g == 0` o `pi_g == 1, O_g == N_g`) aportan `0.0` exacto sin aviso; en otro caso, si `pi_g` cae fuera de `[_HL_EPS, 1 - _HL_EPS]`, se recorta con `WARNING` explícito.
3. **Saneamiento integral de `StabilityMonitor` y `psi_index` (`stability.py`).**
   - `psi_index(..., eps=1e-4, renormalize=False)` y `StabilityMonitor(..., eps=1e-4)` validan `eps` (numérico finito en `(0, 0.5)`, sin booleanos) y conectan `self.eps` en todas las llamadas desde `leaf_psi()` y `covariate_csi()`.
   - `leaf_psi()` rechaza cohortes OOT (o train) vacías o sin masa y divide estrictamente por `total_act` (eliminando `max(total_act, 1)`), preservando invarianza a escala para pesos normalizados ($\sum w < 1$).
   - `covariate_csi()` en continuas/ordinales numéricas rechaza `±inf`, separa `NaN` en el bin explícito `"<MISSING>"` (conservando $\sum p_{\text{exp}} = \sum p_{\text{act}} = 1$), maneja variables 100 % `NaN` (`["<MISSING>"]` / `["<MISSING>", "<OTHER>"]`) y continuas constantes en train (`==v0` + `"<OTHER>"`), y calcula deciles exclusivamente sobre los no-NaN de train con `np.digitize(..., interior, right=True)` (intervalos `(a, b]` coherentes con `methodology.md` y `ChaidEngine`). En nominales/simbólicas, separa `NaN` en `"<MISSING>"` (sin mandarlos a `"<OTHER>"` ni perder masa).
4. **Resiliencia CV y signo de `Gini Drop` en `Session.evaluate_oot()` (`session_state.py`).**
   - Si `st.oos_metrics is None`: cuando existe holdout (`_X_test`/`_y_test`), evalúa `gini_oos` sobre las filas enrutables (`unseen_policy="exclude"`); cuando no existe holdout (`scheme="cv"` sin evaluación previa o tras `prune()`), fija `gini_oos = None` (`alert_oos = "UNDETERMINED"`) con log informativo en lugar de fallar con `TypeError`.
   - En `_drop(g)`, la guarda pasa de `gini_train == 0` a `gini_train <= 0.0`, devolviendo `None` (`"UNDETERMINED"`) con `WARNING` cuando el modelo carece de poder discriminante positivo en entrenamiento.

**Consecuencias.** Quedan eliminadas las rutas de corrupción silenciosa por `NaN`, las inconsistencias de `w_accuracy`, la dependencia del orden de filas en Hosmer-Lemeshow, la subestimación de grados de libertad en HL externo, el código muerto de `eps` y las patologías de `leaf_psi`/`covariate_csi`, y el fallo de `evaluate_oot()` en modo CV o con `gini_train < 0`.

**Referencias.** `audit_reports/F1_Informe_Ejecutivo_Final.md` (`CRIT-11`, `CRIT-12`); Hosmer, Lemeshow & Sturdivant (2013), *Applied Logistic Regression*, 3.ª ed., §5.2.2; Siddiqi (2006), *Credit Risk Scorecards*; `docs/design_decisions.md` §7.2 y §7.4; `docs/api.md`; `docs/audit_log.md` (cierre del Bloque 2F, 20/11/2026).

---

## §33. Remediación Bloque 2G: coherencia metodológica SR 11-7, Sala Limpia estricta, defensa de Caja Blanca y oráculo manual (20/11/2026)

**Contexto.** La auditoría integral MRM (`audit_reports/F1_Informe_Ejecutivo_Final.md`) cerró los dos últimos hallazgos críticos (`CRIT-13` y `CRIT-14`, completando 16/16):
1. `CRIT-13` (brechas documentales frente al código real bajo SR 11-7): `docs/methodology.md`, `docs/3.10.b_design_chaid_binning.md` y `docs/design_decisions.md` presentaban divergencias respecto a la implementación vigente — binning CHAID de 11 bins (`1/11..10/11`, `right=True`, sin pesos, `bin_edges` fuera de `params_fingerprint` global), alcance real de `surrogate_splits`, `nominal_high_card="dummies_lda"` (`NotImplementedError` en v1) y `TargetType.CONTINUOUS`, varianza de Kish y Citardauq en QUEST (sustituyendo la nota heredada de `W - 1`), ausencia de Política de Atípicos (`§5.4`), fórmula y sensibilidad a escala de Jeffreys ponderado + clasificación estricta `BANKING`/`RESEARCH`/`CUSTOM`, fórmula de cuota Hamilton-Hare (`Q_j = N_j * train_frac`) y `check B2`, enlace roto a `methodology.md §8.9bis`, Hosmer-Lemeshow OOS (`gl = G_eff`, tie-preserving, `_HL_EPS = 1e-6`), PSI/CSI del Bloque 2F (`eps`, `<MISSING>`, `(a, b]`, continuas constantes, `Gini_train <= 0`), e IFRS 9 / ECL del Bloque 2C (`eir >= 0`, Etapa 3 `PD = 1.0`, `total_ecl_staged`, conversión `% -> decimal` en `ECLDialog`).
2. `CRIT-14` (Sala Limpia, colisión terminológica de Gini, defensa de Caja Blanca y oráculo manual): `frontend_v3/tree_view.py` calculaba `1.0 - sum(p**2 for p in node.pd_final)` en la capa visual y lo etiquetaba `"Gini:"` (colisionando con el Gini discriminante $2 \cdot \text{AUC} - 1$ y mezclando suavizado Jeffreys/piso en la impureza empírica); `frontend_v3/gains_charts.py` y `frontend_v3/metrics_panel.py` realizaban ratios y agregación `max(...)` de CSI sobre el DTO; `backend_v3/import_guard.py` no bloqueaba `torch`/`optbinning`/`scorecardpy`/`tensorflow`/`keras` ni se auto-instalaba en `backend_v3/__init__.py`, `mcp_v3/__init__.py` y `scripts/validate_uci.py`; `tests/test_statistics.py` dependía de `scipy.stats.chi2_contingency`/`f_oneway`/`levene` en lugar de un oráculo matemático puro; y `tests/test_gui_smoke.py` solo auditaba el sentido unidireccional de Sala Limpia.

**Decisiones.**

1. **Impureza empírica en backend y eliminación de colisión terminológica.** `TreeNode` expone `@property def gini_impurity(self) -> float` usando conteos empíricos $I_G(t) = 1 - \sum_{k=0}^{K-1} (n_k / n)^2$ (Breiman et al. 1984 §4.3; `0.0` si `n <= 0`). `frontend_v3/tree_view.py` lee `node.gini_impurity` directamente y muestra `"Impurity (I_G): {node.gini_impurity:.3f}"`, eliminando toda colisión con el Gini discriminante (`§7.1`).
2. **Agregaciones de presentación movidas al backend.** `GainsRow` incorpora los campos aditivos `pop_cum_pct: float = 0.0` y `bad_cum_pct: float = 0.0` poblados en `build_gains_table()`, y `build_oos_oot_report(st)` precalcula `oot["csi_worst_flag"]` (`None` si `csi` vacío, `"UNDETERMINED"` si algún `csi` es no finito, o el `.flag` del mayor `csi`). `GainsCharts` y `MetricsPanel` leen primero esos campos precalculados (conservando fallback seguro únicamente para fixtures sintéticos antiguos de tests).
3. **Defensa en profundidad de Caja Blanca y guardrail AST bidireccional.** `_BANNED_ROOTS` en `backend_v3/import_guard.py` se amplía con `"torch"`, `"optbinning"`, `"scorecardpy"`, `"tensorflow"` y `"keras"`. `install_import_guard()` se auto-instala al importar `backend_v3`, `mcp_v3` y al inicio de `scripts/validate_uci.py`. `tests/test_gui_smoke.py` endurece `test_frontend_clean_room()` (ampliando `_BANNED` y restringiendo los imports de `backend_v3` únicamente a `session_state`, `log_config`, `import_guard` y `tree_builder`) y añade el guardrail inverso `test_backend_clean_room()` (cero imports de Qt/`frontend_v3`/`_BANNED_ROOTS` en `backend_v3/`).
4. **Oráculo independiente puro en `tests/test_statistics.py`.** Se eliminan `chi2_contingency`, `f_oneway` y `levene` de `scipy.stats`, conservando únicamente `.sf()` de `chi2` y `f`, y verificando todos los casos (incluido el heterocedástico de Brown-Forsythe) mediante derivación matemática manual desde primeros principios.
5. **Sincronización documental SR 11-7.** `docs/methodology.md` (incluyendo nueva `§5.4` de Política de Atípicos y `§8.9bis` que repara la referencia de `§13.8`), `docs/3.10.b_design_chaid_binning.md`, `docs/design_decisions.md` y `docs/api.md` reflejan al 100 % la matemática y contratos implementados.

**Consecuencias.** Quedan cerrados 16/16 hallazgos críticos del informe `F1`. La Sala Limpia queda protegida en ambas direcciones por AST, la Caja Blanca se activa automáticamente en todos los puntos de entrada del paquete y la documentación metodológica coincide exactamente con el código auditado.

**Referencias.** `audit_reports/F1_Informe_Ejecutivo_Final.md` (`CRIT-13`, `CRIT-14`); Breiman et al. (1984, §4.3); `docs/methodology.md`; `docs/3.10.b_design_chaid_binning.md`; `docs/api.md`; `docs/audit_log.md` (cierre del Bloque 2G, 20/11/2026).

---

## §34. Phase 8.0 — Wave 1 (Ola 1): `Session` Facade, Tier A Extensions (`EXT-01..11`), 31 MCP Tools, and Decoupled UI Boundary (29/11/2026)

**Context.** Under the Phase 8.0 v2 architecture specification (`docs/8.0_gui_design_system_v2.md` and `docs/8.0.f_design_contracts_decomposition_and_backlog.md`), Wave 1 (`1A + 1B + 1C` on branch `feat/phase8-ola1`) establishes the backend contracts, modular `Session` facade, full MCP parity, reproducible `.tgproj` persistence, and decoupled UI coordinator/DTO boundary required before migrating visual panels in Waves 2–4, while keeping all `752` legacy tests green without breaking any existing 1.x public contract or touching `docs/3.11_gui_design_system.md` or `tests/test_exporters.py`.

**Decisions.**

1. **Backward-compatible Facade decomposition of `backend_v3/session_state.py` (`BR-06`, `DEC-39`, partial `MAY-01`/`MAY-02`).**
   - `backend_v3/session_state.py` is reduced from `2,601 L` to **`442 L`** by delegating domain logic to six cohesive internal helper modules under `backend_v3/`:
     - `_session_data.py` (`482 L`): dataset loading, profiling, preview, `fix_spec`, and custom CHAID intervals validation.
     - `_session_modeling.py` (`549 L`): `partition`, `train` (including opt-in `engine_params`), and `get_univariate_trees`.
     - `_session_validation.py` (`521 L`): `evaluate_oos`, CV fold evaluation, `get_cv_report`, `load_oot`, `evaluate_oot`, and `get_oos_oot_report`.
     - `_session_reporting.py` (`602 L`): `get_gains_table`, `get_classification_matrix`, `get_summary`, `get_tree_sample_stats`, and `get_node_cases`.
     - `_session_interventions.py` (`241 L`): `prune`, `get_prune_sequence`, `_reindex_tree`, and `intervene_node` (including `strict_audit` and `revert_override`).
     - `_session_scoring.py` (`413 L`): `score_batch`, `calculate_ecl`, `compare_champion_challenger`, exporters, and `get_rules`.
   - **Strict structural invariants:** AST-verified `46/46` method parity on all pre-existing `Session` methods (plus `3` additive Tier A methods = `49` total); exact `33` fields preserved in `SessionState` (zero silent schema drift); *validate-then-commit* atomicity across state transitions so failed operations never leave partial mutations; defensive `copy.deepcopy` in `get_cv_report()` (`MAY-02`) to prevent caller mutation of cached CV reports; **`0` `assert`** statements across production code; **`0` Qt imports** in `backend_v3/`.

2. **100% opt-in additive Tier A extensions (`EXT-01..11`).**
   - **`EXT-01` (`Session.get_tree_sample_stats`):** on-demand per-node statistics across `"train"`, `"oos"`, or `"oot"` partitions returned as a plain `dict[int, dict[str, object]]`, allowing multi-sample UI overlays without mutating `TreeModel`.
   - **`EXT-02` (`engine_params` in `Session.train`):** opt-in `engine_params: Mapping[str, object] | None = None` validated before commit and forwarded safely to engine construction/configuration.
   - **`EXT-03` (`intervals` in `Session.fix_spec` & `ChaidEngine`):** opt-in `intervals: Mapping[str, Sequence[float]] | None = None` backed by `validate_custom_intervals` and `MAX_INTERVALS = 100` in `backend_v3/chaid_engine.py`, enforcing non-empty strictly increasing finite float cut points defining `2..100` intervals per continuous predictor.
   - **`EXT-04` (paginated/multi-node `Session.get_node_cases`):** additive `offset: int = 0` and `node_ids: Sequence[int] | None = None` (with `node_id: int | None = None`) supporting paginated reads and disjoint multi-node case retrieval while keeping legacy single-node calls byte-identical.
   - **`EXT-05` (`export_model_json` / `export_model_xml` & `governance_context=None`):** adds JSON and XML model serialization in `backend_v3/exporters.py` (with corresponding `Session.export_model_json` and `Session.export_model_xml` wrappers) and additive keyword-only `governance_context: Mapping[str, object] | None = None` across all exporters and `Session.get_rules`. When `governance_context is None`, legacy SQL/Python/Markdown output remains byte-for-byte unchanged (`tests/test_exporters.py` 100% untouched).
   - **`EXT-06` (`P-1` MCP `train` parity):** `mcp_v3/server.py::train` accepts opt-in `governance_mode`, `pd_floor`, and `apply_jeffreys` with fail-fast validation matching `Session.train`.
   - **`EXT-07` (`P-2` `ECL_REQUIRES_BANKING` guard):** both `Session.calculate_ecl` and MCP `calculate_ecl` verify the active governance mode and raise `ValueError` carrying the `ECL_REQUIRES_BANKING` diagnostic whenever the model is not in `BANKING` mode.
   - **`EXT-08` (`P-3` intervention audit hardening):** `intervene_node` records deterministic ISO-8601 UTC timestamps (`%Y-%m-%dT%H:%M:%SZ`, `timezone.utc`), supports opt-in `strict_audit: bool = False` (both in `Session` and MCP), and adds `action="revert_override"` to roll back an override while preserving an immutable audit trail.
   - **`EXT-09` (`P-4` Champion-Challenger governance transparency):** `ChampionChallengerResult` adds default-empty fields `champion_governance_mode: str = ""` and `challenger_governance_mode: str = ""`, populated by `Session.compare_champion_challenger`.
   - **`EXT-10` (`P-5` + `MAY-05` MCP parity & registry sync):** `mcp_v3/server.py::partition` adds `scheme: str = "holdout"` and `k: int = 5`; four read-only MCP tools (`get_rules`, `get_summary`, `get_node_cases`, `get_cv_report`) expand the active MCP tool surface from `27` to **`31` tools**; `mcp_v3/tools.py::validate_registry_sync(registered_names)` enforces exact `31 == 31` 1:1 parity between `TOOLS` and registered FastMCP server tools.
   - **`EXT-11` (`DEC-43` reproducible `.tgproj` persistence):** new headless module `backend_v3/project_io.py` (`458 L`, `0` Qt, re-exported via `backend_v3/session_state.py`) provides `validate_project_manifest`, `save_project`, and `load_project` with atomic `os.replace` writes, strict JSON (`allow_nan=False`), UTF-8 without BOM, ISO-8601 UTC timestamp validation, and SHA-256 integrity checks.

3. **Decoupled UI boundary (`frontend_v3/view_models.py`, `_coordinator_dto_mappers.py`, `session_coordinator.py`).**
   - `frontend_v3/view_models.py` (`481 L`): defines **`18` frozen, slotted dataclasses** (`GovernanceStamp`, `ActionContext`, `ProjectTreeSummaryDTO`, `NodeViewDTO`, `TreeViewSnapshot`, `DataPageDTO`, `GainsRisksSnapshotDTO`, `SummaryDTO`, `RulesViewDTO`, `OverrideRowDTO`, `TaskProgressDTO`, `DialogBannerDTO`, `ECLSummaryDTO`, `BatchScoreSummaryDTO`, `ChampionChallengerDTO`, `OOTReportDTO`, `InterventionResultDTO`, `ProjectManifestDTO`) with **`0` Qt imports** and **`0` `backend_v3` imports**.
   - `frontend_v3/_coordinator_dto_mappers.py` (`464 L`): isolates pure-Python payload-to-DTO translation (`0` Qt imports, `0` `backend_v3` imports) to keep the coordinator focused on lifecycle and concurrency.
   - `frontend_v3/session_coordinator.py` (`842 L`): establishes the single authorized Qt-to-backend bridge for v2 panels, managing multi-tree sessions via `_sessions: dict[str, Session]`, exposing **`12` typed Qt `Signal`s** (`session_changed`, `active_tree_changed`, `tree_snapshot_ready`, `data_page_ready`, `gains_risks_ready`, `summary_ready`, `rules_ready`, `overrides_updated`, `task_started`, `task_progress`, `task_finished`, `error_occurred`), and executing background jobs through `CoordinatorTaskWorker` serialized with `threading.RLock` and cooperative cancellation (`threading.Event`).

**Consequences.** The full Wave 1 contract layer is verified at **`781/781 PASSED`** (`+29` new tests across 5 test files; all `752` legacy tests untouched except `27 → 31` registry assertions in `test_mcp_server.py` and `test_mcp_tools.py`), with `0` `# TODO(zona_gris)`, `0` `assert` statements in Wave 1 production modules, `0` Qt imports in `backend_v3/`/`mcp_v3/`/`view_models.py`/`_coordinator_dto_mappers.py`, and `docs/3.11_gui_design_system.md` preserved as the active v1 *as-built* contract until Wave 4 closure.

**References.** `docs/8.0_gui_design_system_v2.md`; `docs/8.0.f_design_contracts_decomposition_and_backlog.md` (`BR-06`, `DEC-39`, `DEC-43`, `EXT-01..11`); `docs/api.md`; `docs/audit_log.md` (Wave 1 closure, 29/11/2026).

---

## §35. Phase 8.0 — Wave 2 (Ola 2): Visual System v2 (35 WCAG AA Tokens, 40 SVGs), Tri-State i18n, Clipboard TSV, and Multi-Tree WorkbenchShell (03/12/2026)

**Context.** Building on the Wave 1 decoupled backend/coordinator boundary (`§34`), Wave 2 (`2A + 2B + 2C + 2D` on branch `feat/phase8-ola2`) delivers the v2 visual token system, HiDPI SVG icon inventory, strict tri-state governance localization, formula-safe TSV clipboard utilities, and the parallel multi-tree `WorkbenchShell` (`--v2` / `TREEGOV_UI_V2=1`), while leaving v1 `main_window.py`, `wizard.py`, `tree_view.py`, `backend_v3/`, `mcp_v3/`, `docs/3.11_gui_design_system.md`, and `pyproject.toml` (`1.0.0rc9`) completely untouched.

**Decisions.**

1. **Visual System v2 (`frontend_v3/theme.py`, `frontend_v3/resources/styles.qss`, `frontend_v3/icons.py`).**
   - `frontend_v3/theme.py` (`325 L`): expands `PALETTES` to **`35` semantic tokens** (`SEMANTIC_TOKENS_V2`) across `"light"` and `"dark"` themes while preserving all v1 keys, and adds pure-Python WCAG 2.1 AA contrast helpers (`relative_luminance`, `contrast_ratio`). Three semantic background tokens were mathematically adjusted to guarantee `>= 4.5:1` AA contrast against their paired foreground tokens: `light.STATUS_OK_BG = "#EAF6ED"`, `light.STATUS_CRIT_BG = "#FFF7F6"`, and `dark.STATUS_CRIT_BG = "#2D1414"`.
   - `frontend_v3/resources/styles.qss` (`646 L`): normalized to strict UTF-8 without BOM and LF (`MEN-02`), cleaned of duplicate selectors and stale `TODO` markers (`MEN-04`), and extended with v2 shell/dock/HUD/banner/pill/zoomCombo selectors with zero residual unreplaced tokens.
   - `frontend_v3/icons.py` (`182 L`): upgrades SVG rendering to HiDPI pixmap generation with theme/token caching and expands `ALL_ICON_NAMES` from `22` to **`40` `currentColor` SVGs** (`+18` new icons under `frontend_v3/resources/icons/`), protected by `tests/test_packaging.py::test_svg_icons_inventory_40`.

2. **Strict Tri-State i18n and Formula-Safe TSV Clipboard (`frontend_v3/i18n.py`, `frontend_v3/clipboard_utils.py`).**
   - `frontend_v3/i18n.py` (`1,722 L`): implements strict tri-state `tr_term(concept, mode)` (`DEC-33`, `MAY-04`) accepting `"BANKING"`, `"RESEARCH"`, and `"CUSTOM"` (raising `ValueError` on invalid modes and `KeyError` on unknown concepts, preserving `BANKING` strings bit-for-bit), achieves exact **`655/655` EN=ES key parity** with zero duplicate AST keys (`MEN-07`), and adds idempotent `disconnect_language_bus(slot)` (`MAY-04`) to prevent signal leaks on widget teardown.
   - `frontend_v3/clipboard_utils.py` (`190 L`, `DEC-08`, `REM-02`, `MEN-06`): centralizes locale-independent `Ctrl+C → TSV` table copying (`sanitize_spreadsheet_cell`, `format_table_to_tsv`, `copy_table_to_tsv`, `install_table_copy_shortcut`) with spreadsheet formula-injection defense (`=`, `+`, `-`, `@`, `\t`, `\r`, preserving negative numbers, `MAY-01`).

3. **Parallel Multi-Tree `WorkbenchShell` and Declarative Chrome (`BR-04`, `REM-01/03/06/13/15`, `CB-S2-04..08`).**
   - Implemented in six flat Layer L3 modules with **`0` `backend_v3`/`numpy`/`pandas`/`scipy` imports**, **`0` inline hex colors**, **`0` production `assert` statements**, and **`0` `# TODO(zona_gris)`**:
     - `frontend_v3/workbench_shell.py` (`549 L <= 550 L`): lean `QMainWindow` orchestrator and `ConfirmDestructiveDialog` (`Cancel` default/escape, `REM-06`), layout persistence (`QSettings` schema v2), and `language_bus` cleanup.
     - `frontend_v3/_shell_menus.py` (`499 L <= 500 L`): `ShellMenuController` managing the `7` live top-level menus, dynamic `Window` `1..N` tree switcher, `30px` `mainToolbar`, and bidirectional `QComboBox#zoomCombo`.
     - `frontend_v3/_shell_workspace.py` (`500 L <= 500 L`): `ShellWorkspace` managing multi-tree tabs, side-by-side split pane, `5` South analytical sub-tabs (`Alt+1..5`) with clean `Page 0` empty states (zero phantom tables), `CUSTOM`/sample-lock banners, and `5`-slot `StatusBar`.
     - `frontend_v3/action_registry.py` (`654 L`): fail-fast `ActionRegistry` (`QKeySequence` collision check per `ShortcutContext`, `Ctrl+S` exclusivity `REM-01`, `audit()` zero-orphan check `REM-13`) and declarative `ActionPolicy` (`REM-15`, `DEC-12`, `DEC-31`). Menu texts escape literal `& → &&` while tooltips preserve clean single `&`.
     - `frontend_v3/project_explorer.py` (`590 L`): `ProjectExplorerWidget` with inline `TreeNameValidatorDelegate` (`REM-03`) and tri-state badges (`B` / `R` / `C⚠`).
     - `frontend_v3/properties_hud.py` (`661 L`): `PropertiesHudWidget` displaying logical filename only, node metrics, governance stamp, and reconciled `Audit Trail` / `Edit History` button (`DEC-31`).
   - `frontend_v3/app.py` (`105 L`): adds opt-in `--v2` CLI flag and `TREEGOV_UI_V2=1` environment selector routing to `WorkbenchShell`, while preserving `MainWindow` v1 as default.
   - **Human Visual Gate resolutions (`CB-S2-07`, `2C/2D`):** in initial `EMPTY` state (no active governance mode or trained model), governance pills and the right HUD dock stay hidden, `Menu 5` renders neutrally (`Analysis`), and `act_toggle_dock_hud` (`F8`) is disabled (`setEnabled(False)`) until governance becomes active (`BANKING`/`RESEARCH`/`CUSTOM` or `TRAINED`/`OOT_READY`); `QDockWidget` titles use single `&` so both docked and floating native title bars render cleanly without `&&`.

**Consequences.** The full Wave 2 suite is verified at **`834/834 PASSED`** (`+53` new tests across `4` new test files + `test_svg_icons_inventory_40` in `tests/test_packaging.py`) in `treegov-311` (`offscreen`), with the Human Visual Gate passed on real screen and `docs/3.11_gui_design_system.md` preserved as the active v1 *as-built* contract until Wave 4 closure.

**References.** `docs/8.0_gui_design_system_v2.md`; `docs/8.0.a`–`8.0.f`; `docs/api.md`; `docs/audit_log.md` (Wave 2 closure, 03/12/2026).

---

## §36. Phase 8.0 — Wave 3 (Ola 3): 5-Step ModelWizard, Interactive TreeCanvas/TreeMap, Executive Analytical Panels & Exports (06/12/2026)

**Context.** Building on Wave 1's decoupled `SessionCoordinator` / DTO boundary (`§34`) and Wave 2's Visual System v2 + multi-tree `WorkbenchShell` (`§35`), Wave 3 (branch `feat/phase8-ola3`) delivers the complete Layer L2 interactive analytical workbench in flat `frontend_v3/` modules under Amendments `8.0-A1`, `8.0-A2`, and `8.0-A3` (`DEC-44`..`DEC-51`), while keeping `backend_v3/`, `mcp_v3/`, legacy v1 `main_window.py`/`wizard.py`/`tree_view.py`, `docs/3.11_gui_design_system.md`, `tests/test_exporters.py`, and package version `1.0.0rc9` intact.

**Decisions.**

1. **Modular 5-Step `ModelWizard` (`9` flat Layer L2 modules, `BR-05`, `DEC-47`).**
   - Replaces the monolithic v1 wizard architecture with nine focused, theme-aware L2 modules (zero `backend_v3` imports, zero inline hex colors, `QLocale.c()` `.` decimal spinboxes):
     - `frontend_v3/model_wizard.py` (`315 L`): lightweight 5-step `QWizard` orchestrator emitting a clean configuration dictionary for `SessionCoordinator`.
     - `frontend_v3/algorithm_step.py` (`128 L`): Step 1 engine selection (`CHAID`, `Exhaustive CHAID`, `C&RT`, `QUEST`) with duotone engine icons.
     - `frontend_v3/data_variables_step.py` (`766 L`): Step 2 dataset profiling (`n_unique`, `n_missing`, `min`/`max`, `is_integer`, `REM-16` low-cardinality integer advisory), `Target` pinned at row 1, minority-class default with strict-majority warning, `CONTINUOUS` / `> 20` class guard, and `Weight` / `Population` mirror rules with `<NaN>` warning.
     - `frontend_v3/predictors_step.py` (`586 L`): Step 3 predictor selection (`Custom` default vs. `All others`), dual-list `ExtendedSelection` with double-click transfer, `validate_algorithm_target` (`DEC-02`), and CHAID custom `Intervals...` trigger.
     - `frontend_v3/validation_step.py` (`320 L`): Step 4 mandatory validation (`Holdout 50%–90%` or `K-Fold CV` `k ∈ [2, 20]` with minority count `>= k`, `CB-S3-06` / `DEC-32`).
     - `frontend_v3/governance_step.py` (`526 L`): Step 5 fail-closed tri-state governance (`BANKING` / `RESEARCH` / explicit auditable `CUSTOM`), prominent `Advanced Options...` button (`EXT-02`), and live configuration summary card.
     - Three dedicated reusable dialogs: `frontend_v3/define_variable_dialog.py` (`270 L`, zero phantom hidden controls `DEC-02`), `frontend_v3/intervals_dialog.py` (`480 L`, `validate_cutpoints`, `[2, MAX_INTERVALS]` real quantile intervals), and `frontend_v3/advanced_options_dialog.py` (`346 L`, strict zero-simulation 1-to-1 engine parameter passthrough `DEC-20`).
   - **Strict visual disabling of inactive branches:** across all mutually exclusive selectors (`Custom` vs. `All others` in `PredictorsStep`, `Holdout` vs. `K-Fold CV` in `ValidationStep`, and standard `BANKING`/`RESEARCH` vs. `CUSTOM` plus locked fail-closed `BANKING` controls in `GovernanceStep`), inactive containers and child widgets are explicitly disabled (`setEnabled(False)`) and rendered via the explicit QSS `QPushButton:disabled` / disabled-palette styling (`DEC-44`).

2. **Interactive `TreeCanvas`, `NodeItem`, `SelectionController`, `NodeContextMenu`, and `TreeMapV2Widget` (`DEC-45`, `DEC-46`, `DEC-49`, `DEC-51`).**
   - `frontend_v3/node_item.py` (`584 L`): pure `QPainter` white audit-sheet node (`NODE_W = 220`, `NODE_H = 110`, `HEADER_H = 22`, `BAR_H = 7`), supporting three interactive display modes (`NODE_DISPLAY_MODES = ("both", "table", "chart")`), visual collapse/expand toggle `[-]`/`[+]` on internal nodes, centered `Node N` header (with `[P]`/`⚠` badges and no inline `Impurity (I_G)` cell — moved to `PropertiesHudWidget` and `node_tooltip_text`), `Category | % | n` class rows with color swatches, `Total (pct) n` row, and compact stacked bar.
   - `frontend_v3/tree_canvas.py` (`921 L`): `TreeCanvas` + `_TreeGraphicsView` + deterministic `layout_snapshot`, supporting live tree orientations **`TD` (Top-Down)**, **`LR` (Left-to-Right)**, and **`RL` (Right-to-Left)** without altering `node_id` or logical child order, centered exterior `target (Class) — Sample` root banner and split feature/statistic annotations with opaque `pal["BG"]` mask (`REM-10`), `10%–500%` zoom, `Find Node` (`Ctrl+F`), and scoped 5-group `#treeCanvasToolbar` inside the `Tree` sub-tab (`DEC-45`, `DEC-49`).
   - `frontend_v3/selection_controller.py` (`207 L`): symmetric disjoint multi-node selection (`is_ancestor(a, b) or is_ancestor(b, a)`, `REM-14`), terminal-node selection, and rule-based selection sync.
   - `frontend_v3/node_context_menu.py` (`303 L`): `NodeContextMenu` + `PruneBranchReasonDialog` (mandatory MRM category and `>= 10`-character justification in `BANKING`, `DEC-31`) + `format_node_summary_tsv`, respecting read-only `$SAMPLE_LOCK_*` in `Testing` and `OOT`.
   - `frontend_v3/tree_map_v2.py` (`543 L`): `TreeMapV2Widget` rebuilt on `QGraphicsView` consuming pure L1 `TreeViewSnapshot` (`44×26` node boxes, orthogonal connectors, `8 pt` centered `node_id` labels with `ItemIgnoresTransformations`, `TD`/`LR`/`RL` orientation and collapse sync), removing any blocking translucent blue viewport overlay so direct clicks navigate cleanly to `TreeCanvas` (`DEC-49`, `DEC-51`).

3. **Four Executive Analytical Panels, 7 Safe Export Flows, Terminal Rule Dialog, and Decoupled Wiring (`DEC-48`, `DEC-50`, `DEC-51`).**
   - `frontend_v3/data_viewer_v2.py` (`326 L`): virtualized `QTableView` + `DataTableModel(QAbstractTableModel)` preserving original column order (`REM-12`), compact role badges (`Target`/`Weight`/`Freq`/`Pop`/`OOT`), paginated/multi-node inspection via `DataPageDTO`, and full-precision locale-independent `Ctrl+C → TSV` (`clipboard_utils`).
   - `frontend_v3/summary_panel_v2.py` (`703 L`): tri-state (`BANKING` / `RESEARCH` / `CUSTOM`) executive record rendered in read-only `QTextBrowser#summaryReportView` (`setOpenExternalLinks(False)`, `html.escape(..., quote=True)` `REM-10`, `PALETTES[theme]` styling, four structured blocks: *Model & Project*, *Validation & Partition*, *Governance & Calibration*, *Performance Metrics*) with `Copy Report` copying clean plain/Markdown text (`format_summary_report` / `format_summary_markdown`) preserving `params_fingerprint` and zero fabricated sections (`DEC-26`, `DEC-51`).
   - `frontend_v3/gains_risks_panel_v2.py` (`1,581 L`) + `frontend_v3/gains_charts.py` (`620 L`):
     - Unified 4-subview panel (`Gains Table` | `Charts` | `Risks & Classification` | `OOS / OOT Stability`) with deterministic OOS/OOT auto-navigation (`DEC-25`).
     - **Executive Gains Table (`DEC-51`):** strictly **9 readable executive columns** (`Node`, `Node: n`, `Node: %`, `Resp: n`, `Resp: %`, `Gain: n`, `Gain (%)`, `Index (%)`, `Cum. Pop (%)`) with `ResizeToContents` + horizontal scroll, right-aligned monospace `.` decimals (`DEC-10`), **7 sort modes** (`GAINS_SORT_OPTIONS`: `rate_desc`, `rate_asc`, `gain_desc`, `gain_asc`, `lift_desc`, `size_desc`, `node_asc`) recalculating cumulative columns cleanly, and `Copy Table (TSV)` with spreadsheet formula-injection sanitization.
     - **Contextual `Format...` visibility:** `#btnGainsFormat` (`GainsFormatDialog`, `DEC-02`) is shown only on sub-views `0` (`Gains Table`) and `1` (`Charts`), and hidden on sub-views `2` and `3`.
     - **Interactive executive `GainsCharts` (`620 L`):** soft `4×4` grid (`0/25/50/75/100%`), proportional auto-scaling on the Response Rate Y-axis with clean percentage ticks, explicit reference labels (`Random`, `Avg. XX.X%`, `1.0x`), synchronized vertical dotted crosshair + circular halo on hover across all 3 charts with click-to-pin selection, and `Copy Charts (PNG)` (`#btnCopyChartsImage`) to clipboard.
     - **`Risks & Classification` & `OOS / OOT / K-Fold CV Stability`:** executive `Misclassification Matrix` header (`Risk Estimate`, `SE of Risk Estimate`, `Accuracy`), localized EN/ES metric names (zero raw `snake_case`), pure integer formatting without `.0000`, integrated **K-Fold CV summary table** (`dto.cv_folds_summary`), and per-table TSV copy.
   - `frontend_v3/rules_panel_v2.py` (`642 L`): active tri-state `_mode` (`BR-03`), compact executive header band (`#rulesHeaderBand`), custom `_RulesSyntaxHighlighter` for SQL/Python/Markdown, `RulesExportPackager` stamping `GovernanceStamp` without altering `backend_v3/exporters.py` (`tests/test_exporters.py` 100% untouched), and real `unseen_policy` / selection scope controls.
   - `frontend_v3/export_utils_v2.py` (`419 L`): implements all **7 safe export flows** (`export_model_artifact`, `export_tree_html5`, `export_gains_table`, `export_gains_chart`, `export_risk_table`, `export_rules_file`, `export_summary_file`) with atomic writes (`os.replace`), UTF-8 without BOM (`REM-04`), `.` decimal + ISO-8601 UTC (`REM-05`/`DEC-10`), `html.escape(..., quote=True)` (`REM-10`), and tri-state `GovernanceStamp`.
   - `frontend_v3/terminal_rule_dialog.py` (`185 L`) & `frontend_v3/_shell_wiring.py` (`452 L`): rule-based terminal node selection (`n >= min_n`, `rate_min..rate_max`, `DEC-50`) and decoupled wiring of all L2 panels, wizard, post-training `Define Variable...`/`Advanced Options...` (`ConfirmDestructiveDialog`, `REM-06`), and 7 export destinations into `WorkbenchShell` (`550 L`), keeping `WorkbenchShell` lean and `ProjectExplorerWidget` single-column clean with `PropertiesHudWidget` parsing `p-value` cleanly (`DEC-50`).

4. **Duotone Semantic Icon System (`47` SVGs, `DEC-48`) and Localization Parity (`EN=933 == ES=933`).**
   - `frontend_v3/icons.py` (`265 L`): upgrades icon rendering to theme-tokenized duotone / semantic colors resolved against `PALETTES[theme]` (5 semantic color groups, zero hardcoded theme-less hex, `currentColor` fallback preserved) and expands the packaged inventory from `40` to **`47` exact SVGs** (`+7`: `node-both.svg`, `node-chart.svg`, `node-table.svg`, `orient-lr.svg`, `orient-rl.svg`, `orient-td.svg`, `select-terminals.svg`), verified by `tests/test_packaging.py::test_svg_icons_inventory_47`.
   - `frontend_v3/i18n.py` (`2,400 L`): expands bilingual coverage to **`EN=933 == ES=933`** exact key parity with zero AST duplicate keys and strict tri-state `tr_term`.

**Consequences.** The complete Wave 3 analytical workbench is verified at **`869 passed, 0 failed`** (`+35` new tests: `12` in `test_model_wizard_v2.py`, `8` in `test_tree_canvas_v2.py`, `12` in `test_panels_and_workbench_v2.py`, and `+3` in `test_workbench_shell_v2.py`), with `47` packaged SVGs, `EN=933 == ES=933`, `workbench_shell.py = 550 L`, `0` Clean Room violations (`DEC-29`), and `docs/3.11_gui_design_system.md` preserved as the active v1 *as-built* contract until Wave 4 closure.

**References.** `docs/8.0_gui_design_system_v2.md`; `docs/8.0.b`–`8.0.d`; `docs/8.0_design_session_ledger.md` (`DEC-44`..`DEC-51`); `docs/api.md`; `docs/audit_log.md` (Wave 3 closure, 06/12/2026).

---

## §37. Phase 8.0 — Wave 4 (Ola 4): MRM Dialogs in L2, v2 Default Promotion, Legacy v1 Retirement & Audited Test Sanitization

**Date:** 07/12/2026 (`feat/phase8-ola4`, version preserved at `1.0.0rc9` per PyPI Rule #6b).

**Context.** After Waves 1–3 established the decoupled `SessionCoordinator` boundary (`§34`), the Visual System v2 and multi-tree `WorkbenchShell` (`§35`), and the 5-step `ModelWizard`, interactive `TreeCanvas`/`TreeMapV2Widget`, and four executive analytical panels (`§36`), Wave 4 completes Phase 8.0 by migrating all seven MRM dialogs and workflows to pure Layer L2, promoting the v2 GUI (`WorkbenchShell`) as the default desktop entry point, retiring the 14 orphan legacy v1 modules in `frontend_v3/`, performing an audited sanitization of obsolete v1 GUI tests, archiving `docs/3.11_gui_design_system.md` to `archive/legacy_docs/`, and promoting `docs/8.0_gui_design_system_v2.md` to `AS-BUILT VIGENTE`.

**Decision.**

1. **Seven Pure Layer L2 MRM Dialogs & Workflows (`DEC-31`, `DEC-34`, `0` `backend_v3`/scientific imports in L0–L3).**
   - `frontend_v3/prune_dialog_v2.py` (`352 L`): cost-complexity pruning (`PruneDialog`) consuming `SessionCoordinator.get_prune_sequence()` and `prune_tree(...)`, showing alpha / leaf preview with `QLocale.c()` numeric formatting and `Copy Table (TSV)`, and applying pruning reversibly via `_PruneTreeCommand` on `QUndoStack` with automatic tree/panel/HUD refresh and `is_stale_eval` marking.
   - `frontend_v3/univariate_dialog_v2.py` (`339 L`): per-predictor univariate tree screening (`UnivariateDialog`) via `SessionCoordinator.get_univariate_trees(...)`, with numeric table sorting, clean integer counts (no `.0000`), 4-decimal real metrics using `.` (`DEC-10`), and `Copy Table (TSV)`.
   - **Load OOT workflow (`frontend_v3/_shell_mrm_wiring.py` `282 L`):** CSV/Excel/Parquet file selection, `SessionCoordinator.load_oot(...)` execution, tree/HUD/panel refresh, and deterministic auto-navigation to `Gains & Risks > OOS / OOT Stability` (`DEC-25`).
   - `frontend_v3/batch_scoring_dialog.py` (`421 L`): batch scoring (`BatchScoringDialog`) via `SessionCoordinator.score_batch(...)` with `input != output` safeguard, CSV/Parquet output selection, summary metrics (scored records, PD/segment columns), and `Copy Table (TSV)`.
   - `frontend_v3/champion_challenger_dialog.py` (`689 L`, `DEC-34`): compares two trained project trees via `SessionCoordinator.compare_project_trees(...)` (with on-the-fly challenger fallback), presenting comparative metrics, TSV export, and an explicit amber warning banner (`#ccMixedGovBanner`, `mixed_governance_warning`) whenever compared trees have heterogeneous `governance_mode` values (e.g., `BANKING` vs. `RESEARCH` or `CUSTOM`).
   - `frontend_v3/ecl_dialog_v2.py` (`484 L`, `DEC-34`): **strictly `BANKING`-only** (`ECLDialog`, disabled with regulatory tooltip in `RESEARCH`/`CUSTOM` plus internal defense-in-depth mode guard), rendering `GovernanceStamp`, an explicit Prudential vs. IFRS 9 Point-in-Time (PIT) separation notice, LGD/EAD/EIR (`% -> decimal`) inputs, and per-segment ECL summary with `Copy Table (TSV)`.
   - `frontend_v3/manual_override_dialog_v2.py` (`304 L`, `DEC-31`): manual intervention audit trail (`ManualOverrideDialog`) displaying all **6 regulatory columns** — including the 6th column `Justification / Details` — wired from both the Properties HUD and `Validation & MRM` menu with `Copy Table (TSV)`.
   - `frontend_v3/_shell_mrm_wiring.py` (`282 L`) & `frontend_v3/session_coordinator.py` (`936 L`): decouple all seven MRM dialog launchers from `WorkbenchShell` (keeping `frontend_v3/workbench_shell.py` at `550 L <= 550 L`) and expose `dataset_path`, `get_governance_stamp`, `is_stale_eval`, `get_prune_alpha`, `load_oot`, and `compare_project_trees` through `SessionCoordinator`, while expanding `frontend_v3/i18n.py` (`2,634 L`) to exact **`EN=986 == ES=986`** key parity. All six L2 dialogs enforce `0` inline hex colors, `0` production `assert` statements, `retranslate_ui()`, `retheme()`, and idempotent `_detach_bus()` teardown (`MAY-04`).

2. **Promotion of v2 GUI (`WorkbenchShell`) as Default Entry Point & Legacy v1 Retirement.**
   - `treegov_gui.py` and `frontend_v3/app.py` (`102 L`) launch `WorkbenchShell` (v2 GUI) directly by default (accepting `--v2` benignly for backward CLI compatibility; v1 `MainWindow` is retired).
   - AST reachability analysis from `treegov_gui.py`, `frontend_v3/app.py`, and `frontend_v3/workbench_shell.py` verified **14** legacy v1 modules in `frontend_v3/` as 100% orphan (`0` live callers) and retired them cleanly: `data_viewer.py`, `ecl_dialog.py`, `main_window.py`, `manual_override_dialog.py`, `metrics_panel.py`, `prune_dialog.py`, `reports_panel.py`, `rules_panel.py`, `scoring_dialogs.py`, `summary_panel.py`, `tree_map.py`, `tree_view.py`, `univariate_dialog.py`, and `wizard.py`. Exactly **44** live modules remain in `frontend_v3/`.
   - Strict per-file L0–L4 AST isolation is enforced in both `tests/test_packaging.py` (`test_treegov_gui_launches_workbench_shell_by_default`, `test_frontend_v3_strict_l0_l4_isolation`) and `tests/test_gui_smoke.py` (`22` tests migrated to v2): `backend_v3` imports are permitted only in `frontend_v3/__init__.py` (`import_guard`), `frontend_v3/app.py` (`log_config`), and `frontend_v3/session_coordinator.py` (`session_state`, `tree_builder`); `0` `numpy`/`pandas`/`scipy` imports and `0` production `assert` statements exist anywhere in `frontend_v3/`.

3. **Audited Sanitization of Obsolete Legacy v1 GUI Tests (`.treegovrules` Rule #5).**
   - Every legacy GUI test file importing the retired v1 modules was audited for unique MRM, packaging, AST, or E2E invariants before removal. Unique invariants were preserved or migrated into v2 suites (`tests/test_gui_smoke.py` `22` tests migrated to v2; `tests/test_mrm_dialogs_v2.py` gained `test_workbench_e2e_weighted_population_cv_and_multiclass`, empty-PD guard, and retranslation checks; `tests/test_packaging.py` expanded from `5` to `7` tests).
   - Seventeen obsolete v1-only GUI test files (`166` collected test cases) whose assertions were 100% superseded by v2 suites were removed (full mapping documented in `docs/audit_log.md`, 07/12/2026), yielding an audited balance of `877 - 166 + 3 = 714 passed, 0 failed` across `41` test files.

**Consequences.** Phase 8.0 (Waves 1–4) is fully closed: TreeGov (`1.0.0rc9`) launches the decoupled multi-tree v2 GUI (`WorkbenchShell`) by default with `44` live `frontend_v3/` modules, `47` exact duotone SVGs, `EN=986 == ES=986` i18n parity, `31` MCP tools, **`714 passed, 0 failed`**, `0` Clean Room violations (`DEC-29`), `archive/legacy_docs/3.11_gui_design_system.md` archived with an explicit historical banner, and `docs/8.0_gui_design_system_v2.md` promoted to `AS-BUILT VIGENTE`.

**References.** `docs/8.0_gui_design_system_v2.md`; `docs/8.0.c` §5; `docs/8.0.e` §5; `docs/8.0.f` §3; `docs/8.0_design_session_ledger.md` (`DEC-01`..`DEC-51`); `docs/api.md`; `docs/audit_log.md` (Phase 8.0 Wave 4 & full Phase 8.0 closure, 07/12/2026).

---

## §38. Phase 9.1: Multi-Variable Define Variable, Extended Rules & Surrogates, Training-Locked Gains Order & Unvalidated Full-Dataset Scheme (DEC-52..55)

**Date:** 07/12/2026 (`feat/phase9-1-ux-rules-validation`, official name **TreeGov**, version **`1.0.0rc9`** preserved per PyPI Rule #6b).

**Context.** Following full closure of Phase 8.0 (Waves 1–4, `§34`–`§37`), Phase 9.1 initiates the Phase 9.0 MRM & Interactive Decision Tree Workbench roadmap (`docs/9.0_design_phase9_mrm_and_interactive_workbench.md`) by closing four high-value usability, rule-export, validation-stability, and full-dataset modeling contracts (`DEC-52`–`DEC-55`, promoting Tier B items `ALG-04`, `ALG-05`, and `ALG-07` under Zero Simulation `DEC-40`) while preserving `tests/test_exporters.py` 100% untouched and zero `params_fingerprint` drift on existing `holdout`/`cv` models.

**Decision.**

1. **`DEC-52` — Multi-Variable Profiling, MCP Tool #32, and Master-Detail `DefineVariableDialog` with Integrated `Intervals...`:**
   - Added read-only `Session.describe_all_variables(*, max_categories=200, promote_target=False) -> list[dict[str, object]]` in `backend_v3/_session_data.py` (exposed on `backend_v3/session_state.py` Facade), profiling every column with native Python scalars/tuples (`name` intact per `REM-04`, `role`, `inferred_type`, `current_level`, `n_total`, `n_valid`, `n_missing`, `n_unique`, `is_integer`, `min_val`/`max_val`, deterministic `valid_values` sorted by `(-count, value_str)`, `values_truncated`, and zero state mutation).
   - Registered MCP tool #32 `describe_all_variables(max_categories=200, promote_target=False)` in `mcp_v3/tools.py` and `mcp_v3/server.py` (`min_state=FlowState.DATA_LOADED`, `allow_nan=False`), advancing exact 1:1 registry parity to **`32 == 32`** (`validate_registry_sync`).
   - Added frozen `VariableProfileDTO` (and literal aliases `VariableRoleLiteral`, `InferredTypeLiteral`, `MeasurementLevelLiteral`) in `frontend_v3/view_models.py` (`19` total DTOs) plus `SessionCoordinator.get_variable_profiles(...)` in `frontend_v3/session_coordinator.py` and `build_variable_profiles(...)` in `frontend_v3/_coordinator_dto_mappers.py`.
   - Upgraded `frontend_v3/define_variable_dialog.py` (`DefineVariableDialog`) to a multi-variable master-detail modal dialog (`#listDefineVariables`, target promoted to Row 1 when launched from the main menu, `Valid`/`Missing` panels for categorical/ordinal vs. observed range + missing for continuous, inline `REM-16` low-cardinality integer alert, backward-compatible single-column mapping support for `DataVariablesStep`, staged `edited_levels()`/`edited_intervals()`/`has_changes()`, and integrated `#btnDefineIntervals` launching `IntervalsDialog` strictly when `engine in {"CHAID", "CHAID_EXHAUSTIVE"}` and `selected_level == "CONTINUOUS"` for non-metadata predictors).
   - Wired `frontend_v3/_shell_wiring.py::open_define_variable_dialog` directly to `DefineVariableDialog` (removing the legacy `QInputDialog.getItem` picker) with mandatory `ConfirmDestructiveDialog` (`REM-06`, default `Cancel`) whenever editing a trained/OOT tree.

2. **`DEC-53` — Persistent `SurrogateRule`, 6 Governed Rule Formats, `use_labels`, `include_surrogates`, and Aligned `unseen_policy` Vocabulary:**
   - Introduced immutable `SurrogateRule(split, agreement, majority_agreement, n_used, invert)` in `backend_v3/types.py` (re-exported by `backend_v3/tree_builder.py`), added defaulted `TreeNode.surrogates: tuple[SurrogateRule, ...] = ()` and read-only `TreeModel.has_surrogates -> bool`, and populated surrogates during `TreeBuilder.build(...)` whenever the active engine provides `surrogate_splits` with `max_surrogates > 0` (C&RT per Breiman et al. 1984 §5.3). Storing surrogate metadata never alters split selection, child routing, or `TreeModel.params_fingerprint`.
   - Expanded `backend_v3/exporters.py` with `export_to_sql_select`, `export_to_sql_assign`, and `export_to_decision`, bringing governed rule formats to **6** (`sql`, `sql_select`, `sql_assign`, `python`, `decision`, `markdown`). All 6 exporters accept keyword-only `include_surrogates: bool = False`, embed training-fitted `COALESCE` imputation constants, sanitize ANSI double-quoted identifiers (`table_name`, `score_col`, `node_col`), and fail loudly with `ValueError` when `include_surrogates=True` is requested on a model where `has_surrogates is False` (`DEC-40`). `export_to_decision` supports `use_labels: bool = True` and multi-node `node_ids`. Default calls to `export_to_sql`, `export_to_python`, and `export_to_markdown` remain byte-for-byte identical (`tests/test_exporters.py` 100% untouched).
   - Extended `Session.get_rules`, `Session.export_to_{sql,python,markdown}`, `mcp_v3/server.py`, and `SessionCoordinator.get_rules` with `include_surrogates`, `table_name`, `use_labels`, and `node_ids`.
   - Aligned `UnseenPolicyLiteral` and `UNSEEN_POLICIES` strictly to **`("exclude", "majority", "error")`** across `view_models.py`, `rules_panel_v2.py`, `session_coordinator.py`, and `mcp_v3/server.py` (remediating the legacy `"root"` mismatch). Updated `RulesPanelV2` (`#chkRulesSurrogates` gated by `dto.has_surrogates`, contextual `#edtRulesTableName` and `#chkRulesUseLabels`, `_RulesSyntaxHighlighter`, and `RulesExportPackager` tri-state `GovernanceStamp` per `BR-03`).

3. **`DEC-54` — Training-Locked Gains Sort Order (`fixed_label_order` / `hold_training_order`) & `#lblGainsOrderLocked`:**
   - Added additive keyword-only `fixed_label_order: Sequence[str] | None = None` to `backend_v3/reporting.py::build_gains_table` and `hold_training_order: bool = False` to `Session.get_gains_table` and `mcp_v3/server.py::get_gains_table`.
   - When `hold_training_order=True` on `partition != "train"`, segments are emitted strictly in the Training-derived `training_label_order` (returning additive `hold_training_order` and `training_label_order` keys in the DTO). Zero-count leaves in `Testing`/`OOT` emit safe rows (`n=0`, `bad_rate=math.nan`, serialized as `null` under `allow_nan=False`) while carrying cumulative counts/percentages/lift monotonically without division-by-zero; global header metrics (`ks`, `auc`, `gini`) remain invariant to display sorting.
   - Extended `GainsRisksSnapshotDTO`, `GainsFormatDialog` (`#chkGainsHoldTrainingOrder`), and `GainsRisksPanelV2` to persist `hold_training_order` across sample switches (`Training` ↔ `Testing` ↔ `OOT`), lock both the 9-column executive table and the 3 synchronized `GainsCharts` curves to Training order on `Testing`/`OOT`, disable ad-hoc `#comboGainsSort` re-ranking while locked, and surface the localized chip **`#lblGainsOrderLocked`** (*"Order locked to Training Data"*).

4. **`DEC-55` — Unvalidated Full-Dataset Validation Scheme (`scheme="none"`) with Mandatory MRM Guardrails & Active OOT Path:**
   - Promoted `scheme="none"` (`ALG-07`) in `backend_v3/_session_modeling.py::partition` (`_partition_none`) and `mcp_v3/server.py::partition`: applies the active `population_col`/`population_ok_values` whitelist, assigns 100% of eligible rows to Training (`train_frac=1.0`, `n_test=0`, `test_idx=()`, `_X_test=None`), fits `TrainOnlyImputer` strictly on Training, records `"validation_scheme": "none"` in `TreeModel.params_fingerprint` (preventing hash collisions with `holdout`/`cv`), and preserves `scheme="none"` across `.tgproj` save/load round-trips.
   - Added read-only `Session.get_validation_status() -> dict[str, Any]` (`scheme`, `has_oos`, `has_cv`, `has_oot`, `n_train`, `n_test`, `n_oot`, `is_unvalidated`, `validation_warning`) and mirrored `has_oos`, `has_cv`, `is_unvalidated`, and `validation_warning="UNVALIDATED — 100% Training"` in `Session.get_summary()["partition"]`.
   - Enforced fail-fast `ValueError` in `Session.evaluate_oos()` (and `RuntimeError` in `_routed_partition(..., "oos")` / `ValueError` in `get_univariate_trees()`) when `validation_scheme == "none"`, while keeping **`Session.load_oot()` and `Session.evaluate_oot()` 100% operational** for external OOT validation.
   - Extended `ActionContext`, `ProjectTreeSummaryDTO`, `SummaryDTO`, and `GainsRisksSnapshotDTO` with `validation_scheme: ValidationSchemeLiteral = "holdout"`, disabled `act_evaluate_oos` and `act_sample_test` in `ActionPolicy` (preserving `act_load_oot` enabled), and enforced non-dismissible **`UNVALIDATED — 100% Training`** MRM alerts across all four required UI surfaces: Step 4 `ValidationStep` (`#rbSchemeNone`, disabled Holdout/CV boxes per `DEC-47`, `#unvalidatedSchemeWarning`), `SummaryPanelV2` (`#summaryUnvalidatedBanner` + report/export text), `PropertiesHudWidget` (`#hudUnvalidatedBadge`), and `GainsRisksPanelV2` `OOS / OOT Stability` (`#stabilityUnvalidatedBanner`).
   - Replaced `2` legacy production `assert` statements in `backend_v3/crt_engine.py` (nominal surrogate split candidate check) and `backend_v3/validation.py` (internal node `SplitConfig` check) with explicit fail-fast `RuntimeError` guards.

**Consequences.** Phase 9.1 closes with **`731 passed, 0 failed`** (`43` test files: `714` baseline `+ 11` in `tests/test_phase9_1_backend_mcp.py` `+ 6` in `tests/test_phase9_1_frontend.py`), `tests/test_exporters.py` 100% untouched, **`32` MCP tools** synced `32 == 32`, **`44` live `frontend_v3/` modules**, **`47` exact duotone SVGs**, exact **`EN=1034 == ES=1034`** i18n parity, `workbench_shell.py = 550 L`, `0` Clean Room violations (`DEC-29`), and version **`1.0.0rc9`** preserved. Next stage is Phase 9.2 (Massive Univariate Tree Suite for Credit Scoring & Logistic Regression).

**References.** `docs/9.0_design_phase9_mrm_and_interactive_workbench.md` (`DEC-52..55`); `docs/api.md`; `docs/roadmap.md`; `docs/audit_log.md` (Phase 9.1 closure, 07/12/2026).

---

## §39. Phase 9.2: Standalone Master-Detail Univariate Screening Studio, Bulk Credit-Scoring Export, Tonal Visual Hierarchy, RESEARCH Parity & Official Brand Identity (DEC-56..65)

**Date:** 13/12/2026 (`feat/phase9-2-univariate-suite`, official name **TreeGov**, version **`1.0.0rc9`** preserved per PyPI Rule #6b).

**Context.** Building on Phase 9.1 (`§38`, `DEC-52..55`), Phase 9.2 delivers a full credit-scoring and research **Univariate Screening Studio** scalable to 1,000+ candidate predictors directly from `FlowState.DATA_LOADED`, closes the residual `MAY-02` K-Fold CV univariate gap, enforces explicit `UNIVARIATE` scope provenance across all analytical and export surfaces, refines desktop tonal hierarchy and `TreeCanvas`/`NodeItem` ergonomics, enforces strict `RESEARCH` vs. `BANKING` terminology parity, and integrates the official TreeGov brand identity across four controlled desktop touchpoints while keeping `tests/test_exporters.py` 100% untouched and preserving the exact `47`-file SVG icon inventory.

**Decision.**

1. **`DEC-56` & `DEC-59` — Dedicated `backend_v3/_session_univariate.py`, Closure of `MAY-02`, and Project-Level Autonomous Screening (`36` MCP Tools):**
   - Extracted all univariate screening, child-session materialization, consolidated bins, bulk rules, and credit-scoring feature export logic into `backend_v3/_session_univariate.py` (`0` Qt imports, `0` black-box ML libraries) delegated through the backward-compatible `backend_v3/session_state.py` `Session` Facade.
   - **Closure of `MAY-02`:** `get_univariate_trees` and `run_univariate_study` execute across all three validation schemes: `holdout` (`eval_basis="oos"`), leak-free per-fold imputed K-Fold `cv` (`eval_basis="cv_kfold"`, fitting an isolated `TrainOnlyImputer` and `TreeBuilder` per fold before persisting the canonical full-Training model), and `none` (`eval_basis="in_sample"` with non-dismissible `"UNVALIDATED — In-Sample"` warning). Supports binary and multiclass ($K \ge 3$) One-vs-Rest evaluation, continuous/categorical `split_summary` (zero `bin_N` labels), deterministic `monotonicity_flag`, and persistent in-session `univariate_models` caching with atomic invalidation on spec/partition/train/reset.
   - Added `Session.run_univariate_study(...)`, `Session.get_univariate_bins_table(...)`, `Session.export_univariate_bins_csv(...)`, and `Session.get_univariate_rules_bundle(...)`, runnable directly from `FlowState.DATA_LOADED` inside an isolated study `Session` without mutating any existing multivariate tree.
   - Expanded `mcp_v3` from `32` to **`36` active tools** (`36 == 36` verified by `validate_registry_sync`), adding `export_univariate_features`, `run_univariate_study`, `get_univariate_bins_table`, and `get_univariate_rules_bundle` with strict `TREEGOV_MCP_ROOT` confinement for `.csv`, `.parquet`, and `.sql` outputs and `allow_nan=False` serialization.

2. **`DEC-57`, `DEC-58` & `DEC-60` — Workbench Tab Promotion, Leakage-Free Logistic Regression Export (Zero `WOE`/`IV`) & Immutable `UNIVARIATE` Provenance:**
   - Added `Session.create_univariate_child_session(predictor, max_depth=...)` and `SessionCoordinator.promote_project_univariate_trees(...)` / `promote_univariate_trees(...)` so shortlisted univariate trees open as full independent tabs (`Univ - <predictor> [B|R|C⚠]`) in `WorkbenchShell` with bit-identical `params_fingerprint`, zero parent mutation, automatic navigation to the `Tree` sub-tab, and shell restore/focus (`showNormal()`, `raise_()`, `activateWindow()`).
   - Added `Session.export_univariate_features(...)`, `Session.export_univariate_sql(...)`, and pure Layer L2 `frontend_v3/univariate_export_dialog.py` (`UnivariateExportDialog`, expanding live `frontend_v3/` to **`45` modules**): exports strictly Training-fitted `pd_<var>`, `node_<var>`, `bin_<var>`, and boundary-safe `logit_pd_<var>` (strictly **zero `WOE`/`IV`** per `DEC-02`/`DEC-40`/`BR-07`/`BR-08`; `logit(p)` is mathematically equivalent to `WOE` up to portfolio intercept shift) across `Training`, `Testing`, `OOT`, or `All (with partition_split)` to formula-injection-safe CSV, Parquet with governance metadata, and portable ANSI SQL (`CASE WHEN` + Training `COALESCE` + precomputed finite literals verified bit-for-bit in `sqlite3`).
   - Extended `SessionState` (`33 → 35` fields) with immutable `model_scope: Literal["MULTIVARIATE", "UNIVARIATE"] = "MULTIVARIATE"` and `univariate_predictor: str | None = None`, stamped across `GovernanceStamp`, `SummaryPanelV2`, `GainsRisksPanelV2`, `RulesPanelV2`, `PropertiesHudWidget`, JSON/XML exports, and univariate rule headers while leaving multivariate exporter output byte-identical (`tests/test_exporters.py` 100% untouched).

3. **`DEC-61` & `DEC-63` — Standalone Non-Modal `UnivariateDialog(QMainWindow)`, Safe `QThread` Worker & Explicit MRM Parameters:**
   - Promoted `UnivariateDialog` (`UnivariateStudioWindow`) to an independent non-modal `QMainWindow` (`Tree > Univariate Screening Study...`, single-instance managed by `_shell_mrm_wiring.py`), featuring a collapsible left configuration dock (`#dockUniConfig`), full-width candidate search (`#uniCandSearch`) scalable to 1,000+ predictors, explicit collapsible `More parameters` (`train_frac`, `cv_k`, `seed`, `min_child_size` with `DEC-47` inactive-branch disabling), and live `Bins / Leaves` + rule inspector (`Clean rule` / `MRM header` toggle).
   - Introduced cooperative `progress_callback` and `cancel_check` in `_session_univariate.py` raising controlled `UnivariateCancelledError(RuntimeError)` on cancellation without partial commits. `UnivariateDialog` executes screening on a dedicated background `QThread` worker streaming live status-bar progress (`#uniStatusProgress`), enabling `#btnCancelUnivariate`, and executing clean cooperative cancel + `thread.quit()` + `thread.wait()` in `closeEvent` for leak-free desktop and offscreen teardown.

4. **`DEC-62` & `DEC-64` — Domain-Neutral Class Labels, Tonal Hierarchy, Centered Split Blocks, `[-]`/`[+]` Clearance, Live Theme Sync & `RESEARCH` Parity:**
   - **Domain-Neutral Defaults & Target Guards:** Newly loaded datasets retain raw observed class values `str(raw_value)` without automatic `BAD`/`GOOD` injection; `UnivariateDialog` starts on an explicit `-- Select target --` placeholder from `DATA_LOADED` and raises `#univariateMajorityWarning` on binary majority (`> 50%`) or multiclass modal classes.
   - **Tonal Hierarchy & Canvas Precision:** Side docks and empty-state backdrops render on `$SURFACE_SUBTLE` against elevated `$SURFACE_ELEVATED` workspaces with `2px` hairline separators (`:hover` `$ACCENT`) and crisp `1.4px` `$FG_SECONDARY` orthogonal tree connectors. `NodeItem` headers color relative to root event rate $r_0$ (`< 0.7 r_0` `$STATUS_OK`, `[0.7 r_0, 1.3 r_0]` `$STATUS_WARN`, `> 1.3 r_0` `$STATUS_CRIT`) in `BANKING`/`CUSTOM` and uniform neutral `$MODE_RESEARCH_FG` in `RESEARCH`.
   - **`_add_split_block` Centering & `NodeItem` `[-]`/`[+]` Separation:** `tree_canvas.py::_add_split_block` applies `QTextOption(Qt.AlignmentFlag.AlignHCenter)` and `setTextWidth(s_bounds.width())` so multi-line feature/statistic annotations center cleanly above child forks; `node_item.py` reserves `collapse_reserve = 18.0` px on the right of the stacked bar whenever `has_collapse_button` is active so the bar never overlaps `[-]`/`[+]`.
   - **Live Theme Sync & `RESEARCH` Parity:** `WorkbenchShell.set_theme(...)` synchronizes theme and window icons immediately into any open `UnivariateDialog` (`uni.set_theme(theme)`); `SessionCoordinator.get_default_univariate_study_config()` inherits active Workbench governance (`BANKING` vs. `RESEARCH`) and `UnivariateDialog` / `UnivariateExportDialog` render `Rate (%)` / `Event Rate (raw)` via `tr_term(...)` in `RESEARCH` with zero banking terminology leakage.

5. **`DEC-65` — Official TreeGov Brand Identity (`frontend_v3/resources/brand/`, `docs/assets/treegov_logo.png`):**
   - Placed official brand assets in dedicated `frontend_v3/resources/brand/` (`treegov_mark.svg` tokenized with `currentColor` + `$STATUS_OK` and `0` hardcoded hex; `treegov_logo.png` mirrored in `docs/assets/treegov_logo.png`) and declared `frontend_v3.resources.brand` / `"resources/brand/*"` in `pyproject.toml`, preserving the exact **`47`** SVG inventory in `frontend_v3/resources/icons/`.
   - Added pure Layer L0 helpers `load_brand_icon(theme)` and `load_brand_pixmap(kind, size, theme, *, dpr=2.0)` in `frontend_v3/icons.py` wired across four controlled touchpoints: (1) global/window icons (`app.py`, `WorkbenchShell`, `UnivariateDialog`, `ModelWizard` refreshing on `retheme`), (2) `#emptyStateMark` (`56px`) across all five empty-state cards in `_shell_workspace.py` (`496 L`), (3) exclusive Step 1 `#wizardBrandRail` (`175px`) in `algorithm_step.py`, and (4) `Help > About TreeGov` (`AboutTreeGovDialog` in `_shell_wiring.py` / `_shell_menus.py` `544 L`).

**Consequences.** Phase 9.2 closes with **`778 passed, 0 failed`** across **`45` test files** (`+47` tests over Phase 9.1), `tests/test_exporters.py` 100% untouched, **`36` MCP tools** (`36 == 36`), **`45` live `frontend_v3/` modules** (`workbench_shell.py = 548 L`, `_shell_workspace.py = 496 L`, `_shell_menus.py = 544 L`), **`47` exact duotone SVGs** + `frontend_v3/resources/brand/`, **`21` frozen DTOs**, exact **`EN=1231 == ES=1231`** i18n parity, `MAY-02` closed, `0` Clean Room violations (`DEC-29`), and version **`1.0.0rc9`** preserved. Next stage is Phase 9.3 (Algorithmic Completeness & Extensible Engine Descriptor Architecture).

**References.** `docs/9.0_design_phase9_mrm_and_interactive_workbench.md` (`DEC-56..65`); `docs/api.md`; `docs/roadmap.md`; `docs/audit_log.md` (Phase 9.2 closure, 13/12/2026); `CHANGELOG.md`.

---

## §40. Phase 9.3: Extensible Engine Registry, Algorithmic Completeness, Active Cost/Prior Sensitivity, Automated 1-SE Pruning & Live MRM Hardening (`DEC-66` – `DEC-72`)

**Date:** 16/12/2026 (`feat/phase9-3-algorithmic-completeness`, official name **TreeGov**, version **`1.0.0rc9`** preserved per PyPI Rule #6b).

**Context.** Building on Phase 9.2 (`§39`, `DEC-56..65`), Phase 9.3 closes the white-box algorithmic completeness backlog (`ALG-02` / `BR-08`, `ALG-06`, and prior Phase 3.2/3.11 deferrals in `§13.3`, `§13.6.2`, and `§18.8`) while eliminating hardcoded engine dispatch across `backend_v3/`, `mcp_v3/`, and `frontend_v3/` via a declarative extensible Engine Descriptor Registry, and hardening live MRM workbench ergonomics (`DEC-72`) while keeping `tests/test_exporters.py` 100% untouched and preserving bit-for-bit `params_fingerprint` compatibility on all default configurations.

**Decision.**

1. **`DEC-66` — Declarative Extensible Engine Descriptor Registry (`backend_v3/engine_registry.py`):**
   - Added pure white-box module `backend_v3/engine_registry.py` (`0` Qt, `0` black-box ML imports; `backend_v3/` now `29` modules) defining frozen, hashable `EngineParameterSpec` and `EngineDescriptor`, `EngineRegistry`, and public helpers `get_engine_descriptor`, `list_engine_descriptors`, `register_engine`, `unregister_engine`, `validate_engine_params`, `instantiate_engine`, and `descriptor_to_dict`.
   - Declares real capabilities (`supports_pruning`, `supports_surrogates`, `supports_costs`, `supports_cost_sensitive_growth`, `supports_priors`, `supports_intervals`, `supports_interactive_split`, `supports_multiclass`, `supports_sample_weights`, `advanced_tabs`, typed `parameters`, and public-literature `citations`) for all four built-in engines (`CHAID`, `CHAID_EXHAUSTIVE`, `CRT`, `QUEST`) and allows post-v1.0 white-box engines to plug into `Session`, `TreeBuilder`, `exporters.py`, `mcp_v3`, `SessionCoordinator`, and `AdvancedOptionsDialog` (`GenericEngineTab`) without modifying core dispatch.
   - Exposed `Session.list_engines()` and `Session.get_engine_descriptor(engine_id)` on `backend_v3/session_state.py` (available from `FlowState.EMPTY`).

2. **`DEC-67` — Stopping Rules (`min_parent_size`), CHAID ($G^2$ / Kass Re-Split / Configurable Bonferroni) & C&RT (`Twoing` / `Ordered Twoing`):**
   - Added `min_parent_size: int | None = None` (`>= 2`, physical rows, `leaf_reason="min_parent"`) across `TreeBuilder`, `Session.train`, `Session.grow_and_prune`, `Session.run_univariate_study`, CV fold builders, and `Session.get_summary()["governance"]["min_parent_size"]`.
   - Added `likelihood_ratio_g2(table)` (`G² = 2 Σ O ln(O/E)`, Agresti 2013 §3.2.1) in `backend_v3/statistics.py` and extended `ChaidEngine` with `chi2_method ∈ {"pearson", "likelihood_ratio"}` (`statistic_name="g2"`), `allow_split_merged: bool = False` (Kass 1980 §3.4 re-splitting of merged compound groups with cycle guard and fail-fast rejection on `CHAID_EXHAUSTIVE`), and `bonferroni_adjust: bool = True` (setting `M=1` with structured MRM warning log and `mrm_warnings` entry in `get_summary()` when disabled).
   - Extended `CrtEngine` with `criterion ∈ {"gini", "twoing", "ordered_twoing"}` (`twoing_gain`, `ordered_twoing_gain`, Breiman et al. 1984 §4.3.2–§4.3.3), passing domain `class_order` from `TreeBuilder` so `ordered_twoing` evaluates cumulative cuts strictly along natural class order even when `target_class` is canonically index `0`.

3. **`DEC-68` — Active `cost_matrix`, Class `priors`, Altered Priors & Mandatory SHA-256 `params_fingerprint` Inclusion (Superseding `§18.8`):**
   - Extended `SessionState` (`35 → 39` fields, adding `priors_mode`, `priors_vector`, `adjust_priors_by_costs`, and `stratify_by`) and `Session.fix_spec` with `priors` (`"training"`, `"equal"`, or custom positive vector summing to `1.0 ± 1e-9`) and `adjust_priors_by_costs: bool = False` (Breiman et al. 1984 §4.4 altered priors $\pi'(j) = C(j)\pi(j) / \sum_k C(k)\pi(k)$), rejecting non-`"training"` priors fail-fast on engines with `supports_priors=False`.
   - Activated minimum-expected-cost terminal class assignment (`predict_node_class`, `TreeNode.predicted_class_index`, preserving calibrated `TreeNode.pd_final` and Basel PD floor intact) across all four engines, Generalized Gini / prior-weighted growth in `CrtEngine`, Bayes cost-optimal log-prior shift in `QuestEngine._qda_cutpoint`, and cost/prior-weighted node risk in `Pruner`.
   - Formulated mandatory canonical SHA-256 `params_fingerprint` inclusion for non-uniform `cost_matrix`, non-`"training"` `priors`, `adjust_priors_by_costs=True`, `min_parent_size`, `stratify_by="weight"`, and non-default engine options, while guaranteeing **bit-for-bit identical hashes** on all defaults.

4. **`DEC-69` — Automated `1-SE` Cost-Complexity Pruning (`Pruner`, `Session.auto_prune`, `Session.grow_and_prune`):**
   - Added frozen `PruneRiskStep` and `AutoPruneResult` plus pure `Pruner.select_by_se_rule` and `Pruner.evaluate_holdout_sequence` in `backend_v3/pruning.py` implementing Breiman et al. (1984 §3.4.3 & §11.5) $R(T) \le R_{\min} + m_{\text{SE}} \cdot SE(R_{\min})$ (`se_multiplier ∈ [0.0, 2.5]`, weight-scale-invariant SE, exact binomial parity for unweighted 0-1 loss) across Holdout and leak-free K-Fold CV ($\beta_m = \sqrt{\alpha_m \alpha_{m+1}}$), fail-fast blocked on `scheme="none"` and non-prunable engines.
   - Added atomic `Session.auto_prune(se_multiplier=1.0)` and `Session.grow_and_prune(...)` preserving maximal $T_{\max}$ in `st.tree` while committing $T_{\text{selected}}$ in `st.pruned_tree`.

5. **`DEC-70` — Weighted C&RT Surrogate Agreement & Opt-In Weighted Mass Stratification (Superseding `§13.3` & Closing `§13.6.2`):**
   - Updated `CrtEngine.surrogate_splits` (`_best_agreement`, `_agreement_nominal`) to compute scale-invariant weighted quadrant masses ($W_{LL}, W_{LR}, W_{RL}, W_{RR}$) with reverse cumulative sums for numerical stability and exact bit-for-bit parity when `weights is None` (Breiman et al. 1984 §5.3).
   - Added opt-in `stratify_by: Literal["count", "weight"] = "count"` to `backend_v3/splitting.py` (`stratified_split`, `stratified_kfold`) and `Session.partition` using deterministic scale-invariant Longest-Processing-Time (LPT, Graham 1969) assignment preserving Check B2 and exposing `weight_balance` (`max_abs_mass_drift`, 5 pp drift warning) in `get_summary()["partition"]` and `get_validation_status()`.

6. **`DEC-71` — Dynamic Descriptor-Driven `AdvancedOptionsDialog` (`_advanced_tabs.py`), L1 DTOs & `38` MCP Tools:**
   - Added frozen L1 DTOs `EngineParameterSpecDTO`, `EngineDescriptorDTO`, and `AutoPruneSummaryDTO` in `frontend_v3/view_models.py` (`21 → 24` DTOs) and `SessionCoordinator.list_engine_descriptors()` / `get_engine_descriptor()` / `auto_prune()` / `grow_and_prune()`.
   - Split reusable L2 option tabs into `frontend_v3/_advanced_tabs.py` (`StoppingTab`, `ChaidTab`, `CrtTab`, `QuestTab`, `GenericEngineTab`, `PruningTab`, `PriorsTab`, `CostsTab`), advancing live `frontend_v3/` to **`46` modules** (`0` `backend_v3` imports in L0–L3, `0` inline hex colors, `QLocale.c()`).
   - Expanded `mcp_v3` from `36` to **`38` synchronized tools** (`38 == 38` via `validate_registry_sync`), adding `list_engines` and `grow_and_prune` plus backward-compatible opt-in parameters on `fix_spec`, `partition`, and `train`.

7. **`DEC-72` — Live MRM Audit Hardening, Explicit `Session.unprune()`, Summary Hydration & Executive UX Polish:**
   - Clamped IEEE 754 negative-zero noise (`-0.0 → +0.0`) in `Pruner._paso()` / `Pruner.sequence()` under large sample weights, added explicit idempotent `Session.unprune()` (and `SessionCoordinator.is_pruned` / `unprune_tree`) enabling exact `Ctrl+Z` undo and base $T_0$ restoration in `PruneDialog` plus an imbalanced-portfolio diagnostic banner when CCP collapses directly to 1 leaf at $\alpha \le 10^{-12}$.
   - Hydrated `SummaryDTO.validation_info` and `SummaryPanelV2` Section 4 with live Holdout/CV/OOT metrics (and automatic OOS/CV rehydration after auto-prune), enabled ghost-free `New Tree... (Ctrl+N)`, synchronized algorithm identity across `ProjectExplorer` / `PropertiesHUD` / `TreeCanvas`, moved global `sample_combo` to compact `#projectToolBar` while preserving shell budgets (`workbench_shell.py = 549/550 L`, `_shell_workspace.py = 497/500 L`, `_shell_menus.py = 542/545 L`), added predicted-class row highlight in `NodeItem`, upgraded `CostsTab`/`PriorsTab` to single-click framed `NoButtons` spinbox editors, and refined `AboutTreeGovDialog` into an executive 2-column institutional card (`marcrengel@gmail.com`).

**Consequences.** Phase 9.3 closes with **`823 passed, 0 failed`** across **`47` test files** (`+45` tests over Phase 9.2), `tests/test_exporters.py` 100% untouched, **`38` MCP tools** (`38 == 38`), **`46` live `frontend_v3/` modules**, **`29` `backend_v3/` modules**, **`24` frozen DTOs**, **`39` `SessionState` fields**, **`47` exact icon SVGs** + `frontend_v3/resources/brand/`, exact **`EN=1328 == ES=1328`** i18n parity (`0` AST duplicates), `0` Clean Room (`DEC-29`) / hex / `assert` / `WOE` violations, and version **`1.0.0rc9`** preserved. Sole remaining milestone before `v1.0.0` Stable is Phase 9.4 (Interactive Tree Growth & Node-Level Editing).

**References.** `docs/9.0_design_phase9_mrm_and_interactive_workbench.md` (`DEC-66..72`); `docs/methodology.md`; `docs/api.md`; `docs/roadmap.md`; `docs/audit_log.md` (Phase 9.3 closure, 16/12/2026); `CHANGELOG.md`.

## Maintenance

This document is authoritative for any decision that affects:

- **Numerical results** of a trained model (any change here requires a
  new entry or an update to an existing one).
- **API contract** (function signatures, dataclass fields, defaults).
- **Architectural boundaries** (clean room, fingerprint contents,
  governance modes).
- **Domain scope** (which target types, class counts, and user
  profiles are supported).

Whenever a decision is revisited, the corresponding entry here must
be updated **in the same commit** that touches the code, together with
a note in `docs/audit_log.md`.

**Cross-references:**
- Mathematical formulas and citations: `docs/methodology.md`.
- Public API surface: `docs/api.md`.
- Chronological log: `docs/audit_log.md`.
- Phase plan: `docs/roadmap.md`.
- Governance rules for AI agents: `.treegovrules` and `AGENTS.md`.

**Version.** This document was created on 04/10/2026 as part of Phase
3.0, closing the "grey zone" of undocumented design decisions
accumulated during Phases 0 through 2.4. (Updated on 20/10/2026 to add
§10.4 — Phase 3.8; on 24/10/2026 to add §17 — Phase 3.11.a — and §18 —
Phase 3.11.a.1; on 25/10/2026 to add §0.5 — Clean-Room Development and
Academic Provenance — and §18.5–§18.6 — mini-cierre de zonas grises de
presentación; on 25/10/2026 to add §18.7 — Phase 3.11.b.1, empty dict
vs RuntimeError in `get_data_preview`; on 25/10/2026 to add §18.8 —
Phase 3.11.c.3, cost matrix in `SessionState` without fingerprint;
on 25/10/2026 to add §18.9 — Phase 3.11.d, manual intervention
rebuilds the TreeModel with BFS reindex and logs overrides in
`SessionState.manual_overrides`; on 25/10/2026 to add §18.10 — Phase
3.6.e, dynamic terminology bound to the governance mode frozen in the
fingerprint, BANKING labels bit-identical, on 25/10/2026 to add §18.11
— Hotfix Visual post-3.6.e (granular View menu toggles per left-panel
block; bidirectional Tree Map selection map->canvas; scoped relaxation
of D2); on 14/11/2026 to add §26 — Phase 3.12, native read-only model
inspection contracts and three gains charts; on 20/11/2026 to add §27 —
Block 2A remediation: `select_majority_leaf`, exporter SQL/Python parity,
ANSI quoting, `NaN` handling, cycle/finiteness guards, and multiclass export
transparency; on 20/11/2026 to add §28 — Block 2B remediation: strict Basel
III CRE 32.4 governance classification, `pd_floor < 0.5` guard,
`Session.active_tree` downstream wiring with metric invalidation,
`_reindex_tree` `parent_id` remapping, `fix_spec`/`train`/`load_oot` atomicity and `NaT` rejection, and
`population_col` fingerprint propagation; on 20/11/2026 to add §29 — Block 2C
remediation: IFRS 9 staged ECL/EIR unit parity, Stage 3 `PD = 1.0`,
`TREEGOV_MCP_ROOT` confinement, fail-fast MCP validation, `RLock`, and
`treegov_mcp` white-box import guard; on 20/11/2026 to add §30 — Block 2D
remediation: end-to-end multiclass K≥3 support (string targets, `get_gains_table`
translation, `ClassificationMatrix.class_labels`, `Session.train` safe
`target_type` resolution, K×K `ReportsPanel`/HTML) and `ModelWizard` SR 11-7
validation/cost-matrix hardening; on 20/11/2026 to add §31 and update §13.4 —
Block 2E remediation: QUEST Kish scale-invariant weighted variance, Citardauq
QDA root stability, domain/control guards and non-hijacking under `F = inf`,
overflow-free `bonferroni_adjust`, tolerance-aware `_weighted_median`,
`TrainOnlyImputer` `±inf` rejection, C&RT normalized Gini/reverse-cumsum/centered
regression variance, and CHAID centered continuous target, constant-continuous
guard and Cochran-eligible Exhaustive selection; on 20/11/2026 to add §32 and
update §7.2 — Block 2F remediation: anti-NaN/non-finite guards in
`tree_builder`/`splitting`/`validation`/`reporting`, binary `w_accuracy`
population, order-invariant tie-preserving OOS Hosmer-Lemeshow (`hl_df = G_eff`
per Hosmer, Lemeshow & Sturdivant 2013 §5.2.2, `_HL_EPS = 1e-6`), wired/validated
`StabilityMonitor.eps`, scale-invariant `leaf_psi`, `<MISSING>`/constant/`(a, b]`
`covariate_csi`, and CV/non-positive `gini_train` resilience in
`Session.evaluate_oot`; on 20/11/2026 to add §33 and clarify §4.2/§11 —
Block 2G remediation: full SR 11-7 methodology alignment (`docs/methodology.md`,
`docs/3.10.b_design_chaid_binning.md`, `docs/api.md`), empirical
`TreeNode.gini_impurity` with `Impurity (I_G)` UI label, backend-precomputed
`GainsRow.pop_cum_pct`/`bad_cum_pct` and `oot["csi_worst_flag"]`, expanded
white-box `import_guard` with package auto-install, bidirectional clean-room
AST guardrails, and pure manual mathematical oracle in `tests/test_statistics.py`;
on 29/11/2026 to add §34 — Phase 8.0 Wave 1 (`feat/phase8-ola1`): backward-compatible
`Session` Facade (`2,601 L → 442 L` + 6 internal `_session_*.py` modules, `46/46`
pre-existing method parity, `33` `SessionState` fields, `deepcopy` in `get_cv_report()`),
opt-in Tier A extensions `EXT-01..11` (incl. `MAX_INTERVALS=100`, JSON/XML exporters +
`governance_context`, `ECL_REQUIRES_BANKING`, ISO-8601 UTC + `strict_audit`/`revert_override`,
`31` active MCP tools with `validate_registry_sync`, and atomic `.tgproj` persistence in
`backend_v3/project_io.py`), and decoupled UI boundary `frontend_v3/view_models.py` (18 DTOs),
`_coordinator_dto_mappers.py`, and `session_coordinator.py` (`_sessions`, 12 signals,
`CoordinatorTaskWorker` with `RLock`); on 03/12/2026 to add §35 — Phase 8.0 Wave 2
(`feat/phase8-ola2`): Visual System v2 (`35` WCAG AA tokens with `light.STATUS_OK_BG=#EAF6ED`,
`light.STATUS_CRIT_BG=#FFF7F6`, `dark.STATUS_CRIT_BG=#2D1414`, `styles.qss` LF, `40` HiDPI
`currentColor` SVGs), strict tri-state `i18n.tr_term` (`655/655` EN=ES, `disconnect_language_bus`),
formula-safe `clipboard_utils.py`, and parallel multi-tree `WorkbenchShell` (`--v2` /
`TREEGOV_UI_V2=1`, `ActionRegistry`/`ActionPolicy`, `ProjectExplorerWidget`,
`PropertiesHudWidget`, declarative HUD/pill visibility in `EMPTY` with `act_toggle_dock_hud`
disabled, and clean `&` handling across menus, docks, and tooltips); on 06/12/2026 to add §36 —
Phase 8.0 Wave 3 (`feat/phase8-ola3`): 5-step `ModelWizard` (`9` flat L2 modules with strict visual
disabling of inactive branches), interactive `TreeCanvas` (`TD`/`LR`/`RL`), `NodeItem` (`220×110`,
`both`/`table`/`chart`, `[-]`/`[+]`), `SelectionController`, `NodeContextMenu`, `TreeMapV2Widget`
(clean `QGraphicsView` without blocking overlay), four executive analytical panels (`DataViewerV2`,
`SummaryPanelV2` with `QTextBrowser` + `Copy Report`, `GainsRisksPanelV2` with 9 executive columns +
7 sort modes + contextual `Format...` on sub-views `0`/`1` + interactive synchronized `GainsCharts` +
`Copy Charts (PNG)` + K-Fold CV stability table, `RulesPanelV2` with executive header band + syntax
highlighting + `RulesExportPackager`), 7 safe export flows (`export_utils_v2.py`),
`TerminalRuleSelectionDialog`, `_shell_wiring.py`, duotone semantic iconography (`47` exact SVGs,
`DEC-48`), Amendments `8.0-A1..A3` (`DEC-44..51`), `EN=933 == ES=933`, and `869/869 PASSED`;
on 07/12/2026 to add §37 — Phase 8.0 Wave 4 & full Phase 8.0 closure (`feat/phase8-ola4`):
seven pure L2 MRM dialogs/workflows (`prune_dialog_v2.py` with reversible `QUndoStack` pruning,
`univariate_dialog_v2.py`, `batch_scoring_dialog.py`, `champion_challenger_dialog.py` with amber
`mixed_governance_warning` `DEC-34`, `ecl_dialog_v2.py` `BANKING`-only with Prudential vs. IFRS 9
PIT notice `DEC-34`, `manual_override_dialog_v2.py` with 6 regulatory columns `DEC-31`, `Load OOT`
auto-navigation, `_shell_mrm_wiring.py`), default promotion of `WorkbenchShell` (v2 GUI) in
`treegov_gui.py`/`app.py`, retirement of `14` orphan legacy v1 modules (`44` live `frontend_v3/`
modules), audited sanitization of `17` legacy v1 test files (`166` cases retired, `22` tests in
`test_gui_smoke.py` migrated to v2, `+3` new v2/packaging tests, final balance **`714 passed, 0 failed`**),
`47` exact SVGs, `EN=986 == ES=986`, archival of `docs/3.11_gui_design_system.md` to
`archive/legacy_docs/`, and promotion of `docs/8.0_gui_design_system_v2.md` to `AS-BUILT VIGENTE`;
on 07/12/2026 to add §38 — Phase 9.1 (`feat/phase9-1-ux-rules-validation`, `DEC-52..55`):
`Session.describe_all_variables` + MCP tool #32 (`32 == 32` synced) + `VariableProfileDTO` +
master-detail `DefineVariableDialog` with integrated CHAID `Intervals...` (`DEC-52`), persistent
`SurrogateRule` on `TreeNode.surrogates` without `params_fingerprint` drift + 6 governed rule formats
(`sql`, `sql_select`, `sql_assign`, `python`, `decision`, `markdown`) + `use_labels`/`include_surrogates`
+ aligned `unseen_policy` `("exclude", "majority", "error")` (`DEC-53`), Training-locked gains order
(`fixed_label_order`/`hold_training_order`, `#lblGainsOrderLocked`, `DEC-54`), unvalidated full-dataset
`scheme="none"` with `Session.get_validation_status()`, fail-fast `evaluate_oos()`, active `Load OOT`,
and mandatory `UNVALIDATED — 100% Training` MRM alerts across Step 4/Summary/HUD/Stability (`DEC-55`),
replacement of 2 legacy `assert` statements in `crt_engine.py`/`validation.py`, **`731 passed, 0 failed`**
(`43` test files), `44` live `frontend_v3/` modules, `47` exact SVGs, `EN=1034 == ES=1034`, and
`workbench_shell.py = 550 L`; on 13/12/2026 to add §39 — Phase 9.2 (`feat/phase9-2-univariate-suite`,
`DEC-56..65`): dedicated `backend_v3/_session_univariate.py` (`UnivariateCancelledError`, multi-scheme
`holdout`/`cv`/`none` closing `MAY-02`, project-level autonomous study, child-session promotion,
consolidated bins CSV, bulk rules, and leakage-free CSV/Parquet/ANSI SQL export with zero `WOE`/`IV`),
`SessionState` `model_scope`/`univariate_predictor` (`35` fields), **`36` MCP tools** (`36 == 36`),
standalone non-modal `UnivariateDialog(QMainWindow)` with safe `QThread` progress/cancellation and
live theme sync, `frontend_v3/univariate_export_dialog.py` (`45` live `frontend_v3/` modules),
`21` frozen DTOs, domain-neutral class labels, tonal hierarchy, centered `_add_split_block`,
`NodeItem` `[-]`/`[+]` separation, relative-to-root risk coloring, strict `RESEARCH` parity, official
brand identity (`frontend_v3/resources/brand/`, `docs/assets/treegov_logo.png`, `load_brand_icon`/
`load_brand_pixmap` preserving `47` exact SVGs), **`EN=1231 == ES=1231`**, `workbench_shell.py = 548 L`,
`_shell_workspace.py = 496 L`, `_shell_menus.py = 544 L`, and **`778 passed, 0 failed`** across `45`
test files; on 16/12/2026 to add §40 — Phase 9.3 (`feat/phase9-3-algorithmic-completeness`,
`DEC-66..72`): declarative `backend_v3/engine_registry.py` (`EngineDescriptor`, `EngineParameterSpec`,
`EngineRegistry`, `29` `backend_v3/` modules), `min_parent_size`, CHAID $G^2$ (Agresti 2013) /
`allow_split_merged` (Kass 1980 §3.4) / configurable `bonferroni_adjust`, C&RT `Twoing` &
`Ordered Twoing` (Breiman et al. 1984 §4.3.2–§4.3.3), active `cost_matrix` + class `priors` +
altered priors (§4.4) with mandatory SHA-256 `params_fingerprint` inclusion (superseding §18.8),
automated `1-SE` pruning (`auto_prune`, `grow_and_prune`, §3.4.3) + exact `Session.unprune()`,
weighted C&RT surrogate agreement (superseding §13.3) + opt-in LPT weighted mass stratification
(`stratify_by="weight"`, Graham 1969, closing §13.6.2), dynamic `AdvancedOptionsDialog`
(`frontend_v3/_advanced_tabs.py` with `GenericEngineTab`, `46` live `frontend_v3/` modules, `24`
frozen DTOs, `39` `SessionState` fields), **`38` MCP tools** (`38 == 38`: `list_engines`,
`grow_and_prune`), live MRM hardening (`DEC-72`: `-0.0` CCP clamp, Summary Section 4 hydration,
ghost-free `New Tree...`, synchronized algorithm identity, persistent `sample_combo`, predicted-class
node shading, single-click cost/prior editors, executive `AboutTreeGovDialog`), **`EN=1328 == ES=1328`**,
`47` exact icon SVGs, `workbench_shell.py = 549 L`, `_shell_workspace.py = 497 L`,
`_shell_menus.py = 542 L`, and **`823 passed, 0 failed`** across `47` test files.)

---

## §41. Phase 9.4: Interactive Tree Growth, `.tgproj` v2 Persistence & Institutional Polish (`DEC-73` – `DEC-81`)

**Date:** 26/12/2026 (`feat/phase9-4-interactive-tree`, official name **TreeGov**, release-candidate cutover **`1.0.0rc10`**).

**Context.** Building on Phase 9.3 (`§40`, `DEC-66..72`), Phase 9.4 delivers the final pre-`v1.0.0` functional milestone — activating the sanitized *Dormant Spec* (`docs/8.0.c` §5.3, closing `ALG-03` / `BR-09`) for interactive node-level tree growth and split editing — followed by four disciplined rounds of live MRM quality assurance (`DEC-78` through `DEC-81`) that harden ordinal imputation, `.tgproj` v2 persistence with live training-cache rehydration, 2-mode desktop governance, diagnostic charts, and institutional brand and help ergonomics while keeping `tests/test_exporters.py` 100% untouched and preserving the exact `47`-file icon SVG inventory.

**Decisions.**

1. **`DEC-73` — Interactive Structural Growth, Branch Removal, Sibling Reordering & Reversible Snapshot History (`backend_v3/_session_structure.py`, `tree_builder.py`, `_session_interventions.py`):**
   - Extracted behavior-preserving `TreeBuilder.prepare(X, y, spec) -> BuildContext`, `TreeBuilder.grow_from(ctx, X, spec, *, seeds, depth_limit, first_node_id) -> tuple[TreeNode, ...]`, `GrowSeed`, and module-level `route_rows(X, idx, cfg)` in `backend_v3/tree_builder.py` so interactive growth and forced splits share the exact calibration, cost/prior context, and stopping rules of batch training with zero hash drift on existing models.
   - Added 30th backend module `backend_v3/_session_structure.py` (`598 L`, `0` Qt) providing `grow_one_level`, `grow_branch`, `remove_branch` (delegating directly to `prune_branch`), `remove_one_level`, and `move_node_sibling` (routing-invariant lock-step swap of `branches`, `child_ns`, and `child_ids` on categorical and CHAID binned parents with surrogate `invert` flip on binary categorical splits, and fail-fast `ValueError` on fixed binary `<=`/`>` threshold parents).
   - Added snapshot-based reversible intervention undo/redo (`Session.undo_last_intervention`, `Session.redo_last_intervention`, `can_undo_intervention`, `can_redo_intervention`, plus `revert_override`/`redo_override` via `intervene_node`) wired 1:1 to `WorkbenchShell.undo_stack` (`Ctrl+Z`/`Ctrl+Y`), appending immutable 6-tuple audit rows and invalidating stale OOS/OOT/CV/prune caches on every structural transition.

2. **`DEC-74` — Ranked Node Candidate Inspection & Surrogate Promotion (`list_node_candidates`, `select_predictor`, `select_surrogate`):**
   - Added read-only `Session.list_node_candidates(node_id)` evaluating every predictor in `SessionState.spec` on the exact routed training rows of `node_id` using the active engine's native kernels, ranking eligible candidates identically to `best_split`, emitting observed range/decile or canonical category summaries, and exposing capability-driven weighted surrogates ($\lambda_w$, `DEC-70`) strictly on engines with `supports_surrogates=True` (Zero Simulation, `DEC-40`).
   - Added `Session.select_predictor` and `Session.select_surrogate` rebuilding and re-growing descendants through `TreeBuilder.grow_from(..., forced_split=cfg)` under full MRM audit provenance.

3. **`DEC-75` — Manual Split Definition (`define_split` & `preview_split`) & Per-Engine `score_split` Hooks:**
   - Added pure `score_split(...)` hooks to `ChaidEngine`, `CrtEngine`, and `QuestEngine` to compute genuine engine statistics for analyst-supplied partitions without searching.
   - Added `Session.define_split(node_id, predictor, split_spec, *, category, reason)` and read-only `Session.preview_split(...)` supporting strictly increasing finite continuous thresholds (`{"thresholds": [...]}`), contiguous ascending ordinal category runs (`REM-08`), and exact disjoint nominal partitions (`REM-09`), enforcing engine arity (binary vs. multiway) and `min_child_size`/`min_child_weight` floors fail-fast before any state mutation while producing standard `SplitConfig` shapes compatible with all 6 production rule exporters.

4. **`DEC-76` — Headless MCP Server Parity (`38 → 42` Synchronized Tools):**
   - Expanded `mcp_v3/tools.py` and `mcp_v3/server.py` (`4` modules, `0` Qt) to **`42` tools** verified `42 == 42` via `validate_registry_sync`, adding `list_node_candidates`, `grow_node`, `edit_node_split`, and `reorder_node_children` backed by thin `Session` entry points (`grow_node`, `edit_node_split`, `move_node_sibling`), returning compact JSON-safe (`allow_nan=False`) structural receipts under `threading.RLock` and enforcing mandatory `BANKING` audit rules server-side. Undo/redo remain accessible via `intervene_node` (`revert_override`/`redo_override`) without adding a 43rd tool.

5. **`DEC-77` — Frontend L1–L4 Interactive Editing UX & Tri-Level Sample Lock:**
   - Added `5` frozen L1 DTOs (`24 → 29` total in `frontend_v3/view_models.py`: `NodeCandidateDTO`, `SurrogateCandidateDTO`, `NodeCandidatesSnapshotDTO`, `SplitPreviewDTO`, `NodeEditCapabilitiesDTO`) and L2/L3 interactive modules (`mrm_justification_strip.py`, `select_predictor_dialog.py`, `select_surrogate_dialog.py`, `define_split_dialog.py`, `_define_split_editors.py`, `_shell_interactive_wiring.py`).
   - Enforced the `Testing`/`OOT` read-only sample lock across three independent boundaries (`ActionPolicy._SAMPLE_LOCKED_ACTIONS`, `NodeContextMenu`, and `SessionCoordinator`), keeping `workbench_shell.py = 540/550 L`, `_shell_workspace.py = 447/500 L`, `_shell_menus.py = 543/545 L`, and `_shell_interactive_wiring.py = 439/450 L`.

6. **`DEC-78` — Two-Mode GUI Alignment (`BANKING`/`RESEARCH`) vs. Fail-Closed `CUSTOM`, `ORDINAL` Mode Imputation, Canonical `<base_fp>-iN` Fingerprints & `.tgproj` v2 Persistence:**
   - **Desktop 2-Mode Alignment:** Model Wizard Step 5 and the desktop GUI expose strictly **2 official governance modes: `BANKING` (default MRM / IFRS 9, Jeffreys + `pd_floor >= 0.0005`) and `RESEARCH` (raw empirical `k/n`)**; the `CUSTOM` accordion is removed from Step 5 so analysts cannot accidentally create hybrid non-regulatory models in the GUI, while `backend_v3.tree_builder.classify_governance_mode` retains automatic **fail-closed `CUSTOM` classification** for Python/MCP scripts or opened legacy projects, paired with a working Workbench `View details` banner dialog.
   - **`ORDINAL` Mode Imputation:** `TrainOnlyImputer.fit()` (`backend_v3/imputation.py`) imputes **all `PredictorType.ORDINAL` predictors** (numeric-coded and symbolic) with their deterministic **training-set mode** instead of arithmetic mean, preventing synthetic fractional categories while preserving strict train-only anti-leakage and `±inf` rejection.
   - **Canonical `<base_fp>-iN` Fingerprint Progression:** `_base_override_fingerprint()` in `backend_v3/_session_interventions.py` strips trailing `-i\d+` chains before appending `-i{N}` (preserving any `-p` CCP suffix), keeping fingerprints compact and strictly distinct across edits, undos, and redos.
   - **CHAID Continuous Preview Merging & `.tgproj` Schema v2:** merged contiguous `bin_k` runs into clean half-open intervals in `_preview_str`; upgraded `backend_v3/project_io.py` (`PROJECT_SCHEMA_VERSION = "2.0"`, backward-compatible with `"1.0"`) with pure zero-pickle JSON serialization/deserialization (`serialize_tree_model`, `deserialize_tree_model`, `serialize_imputation_spec`, `deserialize_imputation_spec`) and `Session.restore_persisted_tree(...)`.

7. **`DEC-79` — Root-Only Interactive Mode (`max_depth=0`), Exact Per-Node `Testing`/`OOT` Breakdowns & MRM Lifecycle Hygiene:**
   - Enabled `max_depth=0` across `TreeBuilder`, `Session.train`, `Session.grow_and_prune`, MCP (`train`/`grow_and_prune`), and Wizard Step 5 (`0..20`), producing a valid calibrated root leaf (`Node 0`) ready for interactive step-by-step growth without altering any `max_depth >= 1` tree or fingerprint.
   - Added `dataset_n_rows` persistence in `.tgproj` v2 and read-only `Session.get_node_sample_breakdown(sample)` aggregating exact conservation-verified per-node `Testing`/`OOT` class counts and rates for `NodeItem` and `PropertiesHudWidget`.
   - Added workspace lifecycle hygiene (`File > Close Project`, `Close All Univariate Trees [U]`, `Close All Trees`, automatic auxiliary window teardown, full HUD reset on empty workspace, and modal population-filter category selection).

8. **`DEC-80` — Cross-Engine Univariate Isolation, Non-Destructive `.tgproj` v2 Live Rehydration & Atomic Canvas Labels:**
   - Hardened `backend_v3/_session_univariate.py` so univariate studies never inherit foreign `engine_params` when switching engines (`resolved_method != cached_method`).
   - Added `Session.rehydrate_live_training_cache(df, ...)` enabling `.tgproj` v2 reopened `MULTIVARIATE` projects to resume interactive growth and split editing seamlessly when the source dataset is present and compatible — **without mutating, retraining, or altering the persisted `TreeModel`, `params_fingerprint`, or `manual_overrides`** — while falling back gracefully to read-only inspection mode when unavailable.
   - Introduced atomic `_CanvasLabelItem` in `tree_canvas.py` (eliminating disappearing split labels on canvas click), sample-synchronized `PropertiesHudWidget` metrics, and standardized `C&RT` display typography.

9. **`DEC-81` — Official Brand Identity, 2-Column Master-Detail Algorithm Catalog, Institutional Help Suite, 5 MRM Diagnostic Charts, 2-Tab Univariate Studio & Pre-Release Cleanup:**
   - Integrated official transparent Light/Dark RGBA brand lockups (`treegov_logo.png`, `treegov_logo_dark.png`), tokenized 7-hollow-node `treegov_mark.svg` (`0` hardcoded hex), GitHub hero banners (`docs/assets/treegov_banner_light.jpg`, `docs/assets/treegov_banner_dark.jpg`), circular vector radio buttons (`radio_dot_white.svg`), crisp vector spinbox chevrons, and single-layer QSS table spinboxes while keeping the **`47` exact icon SVGs** in `frontend_v3/resources/icons/` untouched.
   - Upgraded Wizard Step 1 to a scalable **2-column Master-Detail Algorithm Catalog** driven by `EngineDescriptorDTO` (starting with no engine pre-selected to enforce explicit MRM choice and ready for future extensible algorithm families).
   - Added pure Layer L2/L3 `frontend_v3/help_dialogs.py` (`KeyboardShortcutsDialog` `F1`, `GovernanceGuideDialog`, and searchable `AcademicReferencesDialog` listing all `26` academic + `4` regulatory references with clickable DOI/official URLs) plus localized `QMessageBox`/`QDialogButtonBox` helpers.
   - Expanded `GainsCharts` to **5 executive MRM diagnostic charts** (`Cumulative Gains` with exact net-gain wedge shading, `KS Curve`, `ROC / AUC & Gini`, `Response Rate`, and `Lift`) with Dark-Mode luminous contrast, individual and composite PNG clipboard copy, and bidirectional `Gains ↔ TreeMap ↔ TreeCanvas` synchronization.
   - Streamlined `UnivariateDialogV2` into a calm **2-tab configuration drawer (`Variables | Parameters`, inline Holdout % & CV folds)** and **2-tab right inspector (`Bins / Leaves | Rule Preview`)** with `UnivariateExportDialog` layout polish, retired the sparse `Split Side-by-Side` placeholder (`act_window_split` / `#splitComparePane`, keeping `split-view.svg` for `ChampionChallengerDialog`), and purged superseded temporary brand scripts/SVGs.

**Consequences.** Phase 9.4 closes with release-candidate cutover **`v1.0.0rc10`** (`pyproject.toml`, `frontend_v3/__init__.py`), **`943 passed, 0 failed`** across **`49` test files** (`test_packaging.py` `8/8` exit `0`, `tests/test_exporters.py` 100% untouched), **`42` MCP tools** (`42 == 42`), **`30` `backend_v3/` modules** (`0` Qt), **`53` live `frontend_v3/` modules** (`29` frozen DTOs, `39` `SessionState` fields), **`4` `mcp_v3/` modules** (`0` Qt), **`47` exact icon SVGs**, **`EN=1,610 == ES=1,610`** (`0` duplicates), `0` Clean Room (`DEC-29`) violations, and `0` production `assert` statements. Next milestone is the live `42`-tool MCP audit followed by `v1.0.0` Stable & PyPI release.

**References.** `docs/9.0_design_phase9_mrm_and_interactive_workbench.md` (§6, `DEC-73..81`); `docs/api.md`; `docs/roadmap.md`; `docs/audit_log.md` (Phase 9.4 & `v1.0.0rc10` closure, 26/12/2026); `CHANGELOG.md`.

*(Updated on 26/12/2026 to add §41 — Phase 9.4 (`feat/phase9-4-interactive-tree`, `DEC-73..81`, `v1.0.0rc10`, `943/943 PASSED`, `42` MCP tools, `30` backend / `53` frontend / `4` MCP modules, `EN=1,610 == ES=1,610`, `47` icon SVGs).)*

---

## §42. Amendment `DEC-82` — Post-Audit MCP Hardening & Desktop XML/JSON Model Export Fix

**Date:** 27/12/2026 (`fix/mcp-audit-hardening-dec82`, version **`1.0.0rc10`** preserved pending `v1.0.0` Stable cutover).

**Context.** A live guided audit of the `42`-tool MCP server and desktop export workflows on `v1.0.0rc10` uncovered five concrete issues: (1) desktop `File > Export > Model` serialized `ProjectManifestDTO` as JSON even when `.xml` was chosen instead of calling `Session.export_model_json()` / `Session.export_model_xml()`; (2) long-lived MCP sessions lacked a full reset to `FlowState.EMPTY` (`reset_session`) as well as `export_model_json` / `export_model_xml` tools; (3) calling trained-model exporters or non-optional reporting getters before training leaked `None` into FastMCP's Pydantic output validator; (4) standard `int` annotations allowed FastMCP/Pydantic to coerce JSON booleans (`true`/`false`) to `1`/`0` before `_validate_int` ran, and several LLM docstrings omitted valid enum values or actions; and (5) legacy Spanish comments and `[mcp]` error messages remained in `mcp_v3/server.py`.

**Decisions (`DEC-82`).**

1. **Desktop XML/JSON Model Export Fix (`frontend_v3/session_coordinator.py`, `frontend_v3/_shell_wiring.py`):**
   - Added read-only `SessionCoordinator.export_model_json(tree_id=None) -> str` and `SessionCoordinator.export_model_xml(tree_id=None) -> str`, raising `ValueError("[coordinator] no trained model available to export")` when no active trained tree is available.
   - Updated `_shell_wiring.export_destination(..., "act_export_model")` to dispatch `.xml` to `coord.export_model_xml(tid)` (producing valid `<TreeGovModel>` XML with `<Nodes>`, splits, PDs, and `<Governance>`) and `.json` to `coord.export_model_json(tid)` (producing full structured model JSON with nodes, method, fingerprint, and governance metadata), written atomically via `export_model_artifact`.

2. **Full Session Reset & Structured Model Export Parity (`backend_v3/session_state.py`, `mcp_v3/tools.py`, `mcp_v3/server.py`, `42 → 45` MCP Tools):**
   - Added `Session.reset_session() -> SessionState` clearing `_df` and every modeling/evaluation/override/univariate cache idempotently from any `FlowState` (including `EMPTY`), committing to `FlowState.EMPTY` with audit event `"reset_session"`, so a subsequent `load_dataset(new_csv)` succeeds immediately.
   - Registered and implemented `reset_session`, `export_model_json`, and `export_model_xml` in `mcp_v3/tools.py` and `mcp_v3/server.py` (exact total: **`45` tools**, verified `45 == 45` via `validate_registry_sync` with Invariant I-4 1:1 `Session` method parity).
   - `export_model_json(output_path=None)` and `export_model_xml(output_path=None)` return the serialized model payload directly when `output_path is None`, or validate strict `TREEGOV_MCP_ROOT` confinement (`allowed_suffixes=(".json",)` / `(".xml",)`, `forbid_existing=True`), write atomically UTF-8 without BOM via temp file + `os.replace`, and return a strict JSON receipt string containing `written_path`, `bytes`, `format`, and `fingerprint`.

3. **Trained-Model Pre-Guards Across Non-Optional MCP Endpoints (`mcp_v3/server.py`):**
   - Guarded `export_sql`, `export_python`, `export_markdown`, `export_model_json`, `export_model_xml`, `get_oos_oot_report`, `get_gains_table`, and `get_classification_matrix` with explicit `if session.active_tree is None: raise ValueError("[mcp] <tool_name> requires a trained model")` checks prior to invoking backend methods, preventing raw Pydantic `input_value=None` output-validation crashes while keeping backend `Session` semantics unchanged.

4. **Strict Boolean-Safe Integer Schemas & Clarified LLM Docstrings (`mcp_v3/server.py`):**
   - Annotated integer tool parameters across `mcp_v3/server.py` with `pydantic.StrictInt` (and `list[StrictInt]` where applicable) so FastMCP strictly rejects JSON `true`/`false` at the schema boundary while keeping `_validate_int` intact as defense-in-depth.
   - Clarified `train` and `grow_and_prune` docstrings (`list_engines()` for engine IDs `CHAID`/`CHAID_EXHAUSTIVE`/`CRT`/`QUEST` and `engine_params`; `target_type` `'binary'`/`'categorical'`; `governance_mode` `'banking'`/`'research'`, removing stale `'custom'` wording from `train`'s public docstring) and updated `intervene_node` docstring to list all actions (`prune_branch`, `revert_override`, `redo_override`).

5. **100% English Consistency in `mcp_v3/` (`mcp_v3/server.py`, `mcp_v3/tools.py`):**
   - Translated all remaining Spanish comments and `[mcp]` error messages in `mcp_v3/server.py` and `mcp_v3/tools.py` to consistent English and synchronized matching test assertions.

**Consequences.** Desktop `File > Export > Model` now produces valid `<TreeGovModel>` XML and complete JSON model artifacts; MCP expands cleanly from **`42 → 45`** synchronized tools (`45 == 45`) with clean session recycling, structured model export, strict `StrictInt` input typing, zero Pydantic `None`-return crashes, and 100% English code/errors; version remains `1.0.0rc10` ready for final `v1.0.0` Stable & PyPI cutover.

**References.** `docs/9.0_design_phase9_mrm_and_interactive_workbench.md` (§6.12, `DEC-82`); `docs/api.md`; `docs/security_audit.md`; `docs/audit_log.md`; `CHANGELOG.md`.

*(Updated on 27/12/2026 to add §42 — Amendment `DEC-82` (`fix/mcp-audit-hardening-dec82`, `45` MCP tools, desktop XML/JSON model export fix, `reset_session`, `StrictInt`, trained-model guards, 100% English `mcp_v3/`).)*

---

## §43. Amendment `DEC-83` — Large-Scale Production Hardening (Live 30k–595k Portfolio Audit)

**Date:** 28/12/2026 (`fix/large-scale-audit-dec83`, version **`1.0.0rc10`** preserved pending `v1.0.0` Stable cutover).

**Context.** A live production stress audit on `v1.0.0rc10` across real-world 30,000-row to 595,212-row (`119.6 MB`) credit and insurance portfolios surfaced five operational defects: (`OP-1`) MCP tools returning `SessionState` dumped raw integer index arrays (`train_idx`, `test_idx`, `cv_folds` — ~5 MB of JSON on 595k rows), overflowing LLM context windows; (`OP-2`) `pd.read_csv` with default `low_memory=True` inferred mixed Python `int`/`str` types across chunks on > 100 MB CSVs, splitting identical numeric-coded categories (`6` vs `'6'`) into separate leaves; (`OP-3`) `evaluate_oos` and K-Fold CV failed hard on rare unseen categories in test folds instead of defaulting to `unseen_policy="exclude"` like `evaluate_oot`/`score_batch`/`exporters`; (`OP-4`) `fix_spec` rejected valid 2-class text or non-0/1 binary targets (`'No'/'Yes'`, `'no'/'yes'`, `1/2`); and (`OP-5`) `list_engines` omitted session-level v1.0 target-type scoping (`BINARY`/`CATEGORICAL`), while residual Spanish routing/event-log tokens remained.

**Decisions (`DEC-83`).**

1. **`OP-1` — Canonical MCP `SessionState` Sanitization (`mcp_v3/server.py`):**
   - Added `_sanitize_session_state(state: SessionState) -> dict` converting `state` via `_jsonable(state)`, injecting compact counts `n_train`, `n_test`, and `n_cv_folds`, and unconditionally stripping `train_idx`, `test_idx`, and `cv_folds`.
   - Routed every `SessionState`-returning MCP endpoint (`get_session_state`, `reset_session`, `load_dataset`, `fix_spec`, `partition`, `reset_to_data_loaded`, `train`, `grow_and_prune`, `evaluate_oos` when returning `SessionState`, `prune`, `intervene_node`, `load_oot`, `evaluate_oot`) through `_sanitize_session_state(...)`.

2. **`OP-2` — Deterministic Large-CSV Loading & Categorical Type Normalization (`backend_v3/`):**
   - Passed `low_memory=False` to all full-file `pd.read_csv(...)` calls in `backend_v3/` (`_session_data.py`, `_session_validation.py`, `_session_scoring.py`).
   - Hardened `TrainOnlyImputer.fit` and `TrainOnlyImputer.transform` (`backend_v3/imputation.py`) to coerce non-null values of `NOMINAL` and non-numeric `ORDINAL` columns with `object`/string or mixed scalar types consistently to `str` (keeping pure numeric `ORDINAL` and `NOMINAL` columns untouched for exact numeric ordering and bit-identical fingerprints).
   - Updated `backend_v3/scoring.py` (`score_batch_to_csv`, `compare_champion_challenger`) to read string-mode columns with `dtype=str` in chunked `pd.read_csv` and execute frozen transforms via `TrainOnlyImputer.from_spec(spec).transform(...)`.

3. **`OP-3` — Configurable `unseen_policy` on Holdout OOS, K-Fold CV & OOT (`backend_v3/_session_validation.py`, `session_state.py`, `mcp_v3/server.py`):**
   - Added validated `unseen_policy: str = "exclude"` (`"exclude" | "majority" | "error"`) to `Session.evaluate_oos`, `_evaluate_oos_cv`, `Session.evaluate_oot`, and MCP tools `evaluate_oos` / `evaluate_oot`.
   - Under `"exclude"`, unroutable rows are excluded with a warning, `n_valid >= 15` is enforced, `g_eff` adapts safely when exclusions reduce sample size, and `unseen_excluded=<n>` is logged in the audit trail when `n_unseen > 0`.

4. **`OP-4` — Arbitrary 2-Class Non-Null Binary Targets (`backend_v3/_session_data.py`, `tree_builder.py`, `_session_modeling.py`, `_session_validation.py`, `_session_interventions.py`, `_session_univariate.py`, `_session_scoring.py`, `session_state.py`):**
   - Enabled non-boolean, non-null 2-class binary targets (e.g., `'No'/'Yes'`, `'no'/'yes'`, `1/2`) in `fix_spec` while preserving **bit-for-bit parity** for `{0, 1}` targets.
   - Stored original observed `target_classes` and `target_class` in `SessionState` and `TreeModel` (preserving `class_labels[0]` as event label, `pd_final[0]` as event PD, and raw-label validation in `load_oot`, `compare_champion_challenger`, and `.tgproj` rehydration), while deterministically encoding `target_class -> 1` and non-event `-> 0` internally via `_coerce_target_series` and `TreeBuilder(..., binary_target_encoded=True)`.

5. **`OP-5` — Engine Descriptor Session Target Scoping & English Hygiene (`backend_v3/engine_registry.py`, `backend_v3/validation.py`, `_session_data.py`, `_session_modeling.py`, `mcp_v3/server.py`):**
   - Added `"session_supported_target_types": ["BINARY", "CATEGORICAL"]` (filtered to session-supported v1.0 target types) alongside mathematical `supported_target_types` in `descriptor_to_dict(...)` and clarified `mcp_v3/server.py::list_engines`.
   - Converted `[validation]` unrouted-rows error and residual Spanish event-log labels (`filas=`, `predictores=`, `nodos=`) to crisp English (`rows=`, `predictors=`, `nodes=`).

**Consequences.** TreeGov handles 30k–595k real-world portfolios cleanly over both Python API and the `45`-tool MCP server without LLM context overflow, mixed `int`/`str` category corruption, unseen-category OOS crashes, or non-0/1 binary target rejections, while maintaining bit-for-bit parity on all existing `{0, 1}` and numeric-ordinal models and preserving version `1.0.0rc10`.

**References.** `docs/9.0_design_phase9_mrm_and_interactive_workbench.md` (§6.13, `DEC-83`); `docs/design_decisions.md` (§42, `DEC-82`).

*(Updated on 28/12/2026 to add §43 — Amendment `DEC-83` (`fix/large-scale-audit-dec83`, large-scale 30k–595k production hardening: OP-1..OP-5, `45` MCP tools preserved, `1.0.0rc10` preserved).)*

---

## §44. Amendment `DEC-84` — Canonical `treegov` Package Namespace & PyPI Console Entry Points

**Date:** 28/12/2026 (`refactor/treegov-package-dec84`, version **`1.0.0rc10`** preserved pending the `1.0.0rc11` cutover).

**Context.** Historically, TreeGov lived in three unnamespaced top-level folders (`backend_v3/`, `frontend_v3/`, `mcp_v3/`) plus three root `py-modules` (`treegov.py`, `treegov_gui.py`, `treegov_mcp.py`) and ten transitional `_v2.py` GUI files left over from the Phase 8.0 v1→v2 migration. Shipping `backend_v3` / `frontend_v3` / `mcp_v3` and loose root scripts into `site-packages` pollutes user environments, prevents clean `import treegov` ergonomics (because root `treegov.py` shadowed a `treegov/` package), and only exposed `treegov-mcp` as a PyPI console script.

**Decisions (`DEC-84`).**

1. **Single Canonical Top-Level Package (`treegov/`):**
   - `treegov/__init__.py` installs the white-box `import_guard`, owns the single code `__version__ = "1.0.0rc10"`, and re-exports the high-level public API (`Session`, `FlowState`, `PredictorType`, `TargetType`, `__version__`).
   - `treegov/__main__.py` delegates to `treegov.cli:main` (`python -m treegov`).
   - `treegov.py` moves to `treegov/cli.py` and is removed from the repository root so it never shadows the `treegov` package.
   - `backend_v3/` → `treegov/core/` (`30` analytical modules, zero Qt/GUI imports, zero black-box ML).
   - `frontend_v3/` → `treegov/gui/` (`53` GUI modules + `resources/` + `__main__.py`), re-exporting `__version__` from `treegov` and exposing `treegov.gui.app:main` (installing `install_import_guard()` prior to PySide6/GUI imports).
   - `mcp_v3/` → `treegov/mcp/` (`4` MCP modules + `entrypoint.py` + `__main__.py`, `45` tools synced `45 == 45`, zero Qt imports); nesting under `treegov.mcp` guarantees zero shadowing of the external `mcp` SDK (`from mcp.server.fastmcp import FastMCP`).

2. **Removal of Transitional `_v2.py` File Suffixes:**
   - Renamed the 10 remaining `_v2.py` modules in `treegov/gui/` (`data_viewer`, `ecl_dialog`, `export_utils`, `gains_risks_panel`, `manual_override_dialog`, `prune_dialog`, `rules_panel`, `summary_panel`, `tree_map`, `univariate_dialog`) and the 6 `_v2.py` test files in `tests/` (`test_model_wizard`, `test_mrm_dialogs`, `test_panels_and_workbench`, `test_tree_canvas`, `test_visual_system`, `test_workbench_shell`).

3. **Official PyPI Console Scripts & Thin Local Launchers:**
   - `pyproject.toml` declares all three console entry points under `[project.scripts]` (`treegov = "treegov.cli:main"`, `treegov-gui = "treegov.gui.app:main"`, `treegov-mcp = "treegov.mcp.entrypoint:main"`), removes `py-modules`, and packages solely `treegov`, `treegov.core`, `treegov.gui`, `treegov.gui.resources`, `treegov.gui.resources.icons`, `treegov.gui.resources.brand`, and `treegov.mcp` with explicit `package-data` for `treegov.gui`.
   - Thin root scripts `treegov_gui.py` and `treegov_mcp.py` remain in the repository root delegating to `treegov.gui.app:main` and `treegov.mcp.entrypoint:main` (installing `install_import_guard()` first) so local clones and existing MCP client configs work with zero disruption.

**Consequences.** Consumers gain clean `from treegov import Session` imports and three first-class console commands (`treegov`, `treegov-gui`, `treegov-mcp`) with zero `site-packages` pollution, zero shadowing of external `mcp`, and 100% mathematical, functional, i18n, SVG, and AST clean-room parity (`952/952` passing tests, `45 == 45` MCP tools, `47` exact SVGs, `EN=1,610 == ES=1,610`, version `1.0.0rc10`). Historical design specifications (`docs/3.*` through `docs/8.*`) remain untouched as immutable MRM audit records.

**References.** `docs/9.0_design_phase9_mrm_and_interactive_workbench.md` (§6.14, `DEC-84`); `pyproject.toml`; `tests/test_packaging.py`; `AGENTS.md`.

*(Updated on 28/12/2026 to add §44 — Amendment `DEC-84` (`refactor/treegov-package-dec84`, canonical `treegov` package namespace `treegov.core`/`treegov.gui`/`treegov.mcp`, `_v2.py` suffix removal, `treegov`/`treegov-gui`/`treegov-mcp` console scripts, `1.0.0rc10` preserved).)*

---

## §45. Amendment `DEC-85` — Unified Group 1 Tabular Reader, OOT Hardening & Sample Dropdown Fix

**Date:** 28/12/2026 (`release/v1.0.0rc11`, version **`1.0.0rc11`**, **zero new dependencies** in `pyproject.toml`).

**Context.** Live validation of `v1.0.0rc11` surfaced four practical gaps: (1) although `pyarrow` and `openpyxl` were already core dependencies, `load_dataset`, `load_oot`, `score_batch`, `calculate_ecl`, `compare_champion_challenger`, and MCP path guards still hardcoded `pd.read_csv` / `.csv`-only checks while GUI OOT filters advertised unsupported `*.xls`; (2) `Session.load_oot()` rejected real-world OOT extracts containing harmless extra columns (e.g., `id` or predictors excluded in Wizard Step 3) and blocked reloading a second OOT cohort after `FlowState.OOT_EVALUATED`; (3) interactive GUI OOT load errors only wrote to the transient status bar, making failures easy to miss; and (4) on Windows, the compact `18px` toolbar `QComboBox#sampleToolbarCombo` clipped its dropdown popup to 2 rows with vertical scroll arrows for 3 sample items.

**Decisions (`DEC-85`).**

1. **Unified Group 1 Tabular Ingestion (`treegov/core/_io_tabular.py`):**
   - Created a pure-core, zero-Qt module supporting strictly the 7 Group 1 input formats (`SUPPORTED_TABULAR_SUFFIXES = (".csv", ".csv.gz", ".tsv", ".txt", ".xlsx", ".parquet", ".feather")`) and 2 batch output formats (`SUPPORTED_BATCH_OUTPUT_SUFFIXES = (".csv", ".parquet")`) using already-installed `pandas`, `pyarrow`, and `openpyxl` (zero new dependencies; `.xls`, `.sav`, `.dta`, `.sas7bdat` explicitly excluded).
   - Implemented `detect_tabular_format` (handling compound `.csv.gz` first), `read_tabular_file` (safe delimiter sniffing over `,`, `;`, `\t`, `|` with `,` fallback, `utf-8-sig` → `latin-1` fallback, `low_memory=False`, and NaN-safe string coercion), and `iter_tabular_chunks` (chunked CSV/delimited streaming, `pyarrow.parquet.ParquetFile.iter_batches`, and deterministic slicing for `.xlsx`/`.feather` with guaranteed Windows handle cleanup).
   - Wired `load_dataset`, `load_oot`, `score_batch` (with atomic `.csv` and `.parquet` streaming output + 100% English error strings), `calculate_ecl`, and `compare_champion_challenger` to `_io_tabular.py`.

2. **OOT Hardening & Interactive Alerting (`treegov/core/_session_validation.py`, `treegov/gui/_shell_mrm_wiring.py`):**
   - Kept required OOT columns (`spec ∪ {target} ∪ {time_col?} ∪ {weight_col?} ∪ {population_col?}`) strictly enforced, while safely ignoring extra unreferenced columns, projecting deterministically to required columns, and recording `extra_cols_ignored=<n>` in `event_log`.
   - Permitted `Session.load_oot()` from `{FlowState.TRAINED, FlowState.OOT_LOADED, FlowState.OOT_EVALUATED}` under strict validate-then-commit atomicity (preserving prior OOT caches and state on validation failure, and clearing `oot_report=None` on commit to `OOT_LOADED`).
   - Added a localized `QMessageBox.warning` in `open_load_oot_dialog` when invoked interactively (`path is None`) alongside the status bar message, while keeping programmatic/headless calls non-blocking.

3. **MCP Multi-Format Confinement (`treegov/mcp/server.py`, `treegov/mcp/tools.py`):**
   - Generalized tabular path validation to allow all 7 Group 1 extensions for read endpoints and `.csv`/`.parquet` for `score_batch` output while maintaining `TREEGOV_MCP_ROOT` confinement, null-byte rejection, anti-overwrite protection, strict rejection of disallowed extensions (`.py`, `.json`, `.exe`, `.xls`, `.pkl`), and exact `45 == 45` tool sync.

4. **Aligned GUI Filters & Toolbar Combobox Popup Fix (`treegov/gui/i18n.py`, `treegov/gui/resources/styles.qss`, `treegov/gui/_shell_menus.py`):**
   - Synchronized EN/ES input file filters across dataset, OOT, batch input, ECL, and Champion-Challenger dialogs to the exact 7 Group 1 extensions (removing `*.xls`) and kept batch output on `CSV / Parquet (*.csv *.parquet)`.
   - Styled `QComboBox QAbstractItemView` and configured explicit popup item capacity on toolbar comboboxes (`#sampleToolbarCombo`, `#zoomCombo`) so all 3 sample options (`Training`, `Testing (OOS)`, `Out-of-Time (OOT)`) render cleanly without 2-row truncation or scroll arrows in Light and Dark themes.

**Consequences.** Analysts and MCP agents can ingest `.csv`, `.csv.gz`, `.tsv`, `.txt`, `.xlsx`, `.parquet`, and `.feather` seamlessly with zero added dependencies, evaluate sequential OOT cohorts containing extra ID/unused columns without friction or silent errors, write batch scores atomically to `.csv` or `.parquet`, and switch samples cleanly from an unclipped toolbar dropdown.

**Addendum (`DEC-85` surgical hotfix — 28/12/2026):**
- *Numeric-coded `population_col` matching (`treegov/core/_session_data.py`, `_session_modeling.py`, `_session_validation.py`, `session_state.py`):* Added `_population_ok_mask(series, ok_values)` to match non-null values against the canonical `str(v)` representation emitted by `describe_population_column` plus finite integer/float equivalence (`1` ↔ `1.0`) for numeric columns across `fix_spec`, `_population_ok_indices`, `partition` / `_partition_cv` / `_partition_none`, `load_oot`, and `.tgproj` rehydration, while strictly preserving `False` for `NaN`/`pd.NA` and exact string matching for non-numeric columns.
- *Visible interactive wizard training failure dialog (`treegov/gui/_shell_wiring.py`, `treegov/gui/i18n.py`):* Added `interactive: bool = False` to `apply_wizard_spec(...)` (set `interactive=True` from `launch_model_wizard`) so caught `(KeyError, ValueError, RuntimeError, TypeError)` failures surface a localized `QMessageBox.warning` (`wizard_train_error_title` / `wizard_train_error_body`) in addition to the status bar while keeping programmatic/headless calls non-blocking.
- *Unclipped `#zoomCombo` width (`treegov/gui/_shell_menus.py`):* Widened `#zoomCombo` from `70 px` to `84 px` (0 extra lines) so `100%`–`300%` render without right-edge clipping on Windows.

**References.** `docs/9.0_design_phase9_mrm_and_interactive_workbench.md` (§6.15, `DEC-85`); `docs/api.md`; `docs/audit_log.md`; `CHANGELOG.md`.

*(Updated on 28/12/2026 to add §45 — Amendment `DEC-85` (`release/v1.0.0rc11`, unified Group 1 tabular reader `_io_tabular.py`, OOT extra-column tolerance & reloadability, visible OOT warning dialog, `.csv`/`.parquet` batch scoring output, MCP multi-format support, toolbar combobox popup fix, and surgical hotfix for numeric population filter, visible wizard error dialog, and `#zoomCombo` width).)*

---

## §46. Amendment `DEC-86` — UI Gray-Zone Remediation (Manual Visual Audit) & Bilingual Screenshot Refresh

**Date:** 29/12/2026 (`release/v1.0.0rc11`, version **`1.0.0rc11`**, **zero core mathematical or MCP contract changes**).

**Context.** A visual MRM audit of the 26 English and 26 Spanish screenshots generated for the bilingual User Manual surfaced 10 concrete UI gray zones across desktop dialogs, panels, tree node cards, and the capture script: stale pre-`DEC-83`/`DEC-85` labels (`leaf_id, pd_1`, CSV-only field labels, `Target (binary 0/1)`), untranslated English fragments in the Spanish UI (`Node 0`/`Category` on tree cards, `Priors` tab, `No split (1 leaf)` in Univariate Screening Studio, `OOS Holdout`, `NONE` degradation alert, `target (class=1)`, `holdout`, `BANKING — MRM Validated`, `Workbench`, `PDs ... NIIF 9`, raw `params_fingerprint` code token), ambiguous `Delta` header in `ChampionChallengerDialog`, right-dock Audit Trail button horizontal clipping, tight `Logit` column width in the Univariate Bins/Leaves inspector, and a mismatched sample justification in screenshot `11_dialog_select_predictor.png`.

**Decisions (`DEC-86`).** All 10 remediations are isolated strictly to Layer L2/L3 GUI presentation, `treegov/gui/i18n.py` (preserving exact `EN == ES` key parity and `0` duplicates), and `scripts/capture_manual_screenshots.py` — leaving `treegov/core/` and `treegov/mcp/` (`45 == 45`) bit-for-bit untouched:

1. **Batch Scoring Output Column Summary (`batch_scoring_dialog.py`, `i18n.py`):** Replace stale `leaf_id, pd_1` with the actual reserved `score_batch` output columns `treegov_leaf_id, treegov_pd, treegov_pd_vector`.
2. **Multi-Format Group 1 Input/Output Labels (`i18n.py`, `batch_scoring_dialog.py`, `champion_challenger_dialog.py`, `ecl_dialog.py`):** Replace CSV-only labels and helper text with format-neutral Group 1 wording (`Input file:` / `Archivo de entrada:`, `Output file:` / `Archivo de salida:`, `Evaluation file:` / `Archivo de evaluación:`, `Scored portfolio file:` / `Archivo de cartera puntuada:`, and tabular-file guidance in `ECLDialog`).
3. **Target Variable Label (`i18n.py`):** Update `step2_target_label` from `Target (binary 0/1):` / `Objetivo (binario 0/1):` to `Target variable:` / `Variable objetivo:` across ModelWizard Step 2 and Step 5.
4. **Localized Tree Node Cards (`node_item.py`, `i18n.py`):** Replace hardcoded `Node {id}` and `Category` in `NodeItem` with localized `tr(...)` keys (`Node {id}` / `Nodo {id}`, `Category` / `Categoría`), preserving live language switching via `TreeCanvas.retranslate_ui()`.
5. **`AdvancedOptionsDialog` Spanish Tab & Prose (`i18n.py`):** Localize the Spanish `Priors` tab to `Prob. a priori` and replace the raw code identifier `SHA-256 params_fingerprint` in Costs tab guidance with natural prose (`SHA-256 fingerprint` / `huella criptográfica SHA-256`).
6. **Univariate Screening Studio Polish & Inspector Width (`univariate_dialog.py`, `i18n.py`):** Translate core `"No split (1 leaf)"` strictly in the GUI display layer (`uni_no_split_1_leaf` → `"Sin corte (1 hoja)"` in ES) without altering `treegov/core/`, localize the Spanish promote button (`Abrir árbol(es) seleccionado(s) en la estación`) and Holdout evaluation banner (`Base de evaluación: Prueba fuera de muestra (Holdout)...`), and give the inspector `Logit` column sufficient width/padding so digits never clip.
7. **Summary, Validation & Stability, and Univariate Export Localization (`gains_risks_panel.py`, `summary_panel.py`, `univariate_export_dialog.py`, `i18n.py`):** Localize degradation alert values (`NONE` → `None`/`Ninguna`, `WARNING` → `Warning`/`Advertencia`, `CRITICAL` → `Critical`/`Crítica`), localize `SummaryPanelV2` target class `(class=...)`/`(clase=...)`, validation scheme (`Holdout`, `Cross-Validation (CV)`/`Validación cruzada (CV)`, `No validation`/`Sin validación`), and governance mode status (`BANKING — Validado MRM` in ES), and unify Spanish IFRS 9 notice wording to `PD contables Point-in-Time (PIT) bajo IFRS 9` with literal plain-text rendering of `<var>` placeholders.
8. **Explicit Sign Convention in `ChampionChallengerDialog` (`champion_challenger_dialog.py`, `i18n.py`):** Update `cc_col_delta` to `Delta (Challenger − Champion)` / `Delta (Retador − Campeón)` with clean column width sizing to prevent header truncation.
9. **Unclipped Right-Dock Audit Trail Button (`i18n.py`, `properties_hud.py`):** Shorten `term_banking_act_audit_trail` to `View Audit Trail...` / `Ver bitácora de auditoría...` so the right-dock Governance HUD button fits cleanly on standard `1360px` screens.
10. **Consistent Sample Justification in Manual Screenshot (`scripts/capture_manual_screenshots.py`):** Align the sample MRM justification in `11_dialog_select_predictor.png` with the highlighted `savings_status` row in both EN and ES.

**Consequences.** All 26 English and 26 Spanish manual screenshots and the live desktop Workbench reflect Group 1 multi-format capabilities, real batch scoring columns, clean bilingual Spanish/English terminology, and unclipped layout with zero analytical or MCP regressions.

**References.** `docs/design_decisions.md` (§45, `DEC-85`); `docs/user_manual.md`; `docs/user_manual.es.md`; `docs/audit_log.md`; `CHANGELOG.md`.

*(Updated on 29/12/2026 to add §46 — Amendment `DEC-86` (`release/v1.0.0rc11`, 10 UI gray-zone remediations from the bilingual manual visual audit and 52-figure EN/ES screenshot refresh).)*

---

## §47. Amendment `DEC-87` — Embedded Offline Bilingual User Manual Viewer, Zero-JS Browser Export & Single-Copy Manual Assets

**Date:** 29/12/2026 (`release/v1.0.0rc11`, version **`1.0.0rc11`**, **zero new dependencies** in `pyproject.toml`, **zero changes to `treegov/core/` or `treegov/mcp/`**).

**Context.** TreeGov ships a comprehensive 10-section bilingual User Manual (`docs/user_manual.md` and `docs/user_manual.es.md`) illustrated with 52 reproducible screenshots (`26 EN + 26 ES`), yet desktop users working inside air-gapped or regulated banking workstations had no offline in-app access to the manual from the `Help` menu, and packaging a second copy of the 52 PNG figures under `treegov/gui/resources/` would needlessly duplicate 4 MB of binary assets in Git.

**Decisions (`DEC-87`).** Adopt a hybrid **Option 1 + Option 2** offline architecture with single-copy asset packaging:

1. **Single-Copy Manual Asset Layout (`treegov/gui/resources/manual/` + `pyproject.toml`):**
   - Relocate all 52 bilingual screenshots once from `docs/assets/manual/{en,es}/` into `treegov/gui/resources/manual/{en,es}/` and remove `docs/assets/manual/` completely so PNG assets are never duplicated in Git while remaining 100% bundled inside installed wheels via `[tool.setuptools.package-data]` (`resources/manual/*.md`, `resources/manual/en/*.png`, `resources/manual/es/*.png`).
   - Update `scripts/capture_manual_screenshots.py` (`OUTPUT_DIR = REPO_ROOT / "treegov" / "gui" / "resources" / "manual"`), point `docs/user_manual.md` and `docs/user_manual.es.md` natively to `../treegov/gui/resources/manual/{en,es}/NN_*.png` for GitHub rendering, and store packaged Markdown copies (`treegov/gui/resources/manual/user_manual*.md`) using local `en/` / `es/` links with automated content-parity enforcement in `tests/test_packaging.py`.
2. **Pure-Python Offline Markdown + Zero-JS Math Renderer & Non-Modal Viewer (`treegov/gui/user_manual_dialog.py`):**
   - Pure Layer L2/L3 module with zero `treegov.core` / scientific stack imports, zero production `assert`, and zero inline hex literals (all CSS/HTML colors derived strictly from `PALETTES[theme]` in `treegov/gui/theme.py`).
   - Compiles the bilingual Markdown manual into clean HTML with deterministic `sec-*` anchor identifiers, styled tables, fenced code blocks, nested lists, blockquotes, viewport-scaled local screenshots, and a pure-Python zero-JS LaTeX-to-Unicode/HTML converter (`_convert_latex_to_html`) leaving zero raw `$` math delimiters or raw LaTeX commands outside code spans.
   - Hosts a non-modal `UserManualDialog` (`1180×780`, min `860×560`) with a navigable H2/H3 Table of Contents sidebar (`QTreeWidget#manualTocTree`), live search bar (`QLineEdit#manualSearchEdit` with Previous/Next wrap-around and match counter), live EN/ES synchronization via `language_bus`, and live Light/Dark retheming via `retheme(theme)`.
3. **Standalone Zero-JS Offline HTML5 Browser Export (`Open in Browser`):**
   - `export_offline_browser_html(...)` writes a 100% offline, script-free (`0` `<script` tags, `0` `on*=` attributes) HTML5 document with responsive sticky TOC sidebar, `file:///` image URIs, and Light-palette `@media print` CSS (for one-click `Ctrl+P` PDF printing) into a deterministic per-user temp folder (`tempfile.gettempdir() / "treegov_manual"`), launching it via `QDesktopServices.openUrl` with a localized fallback notice showing the saved file path if OS/corporate policy blocks browser launch.
4. **Help Menu Integration (`Help > User Manual...`, `Shift+F1`):**
   - Registered `act_user_manual` (`Shift+F1`, always enabled) in `action_registry.py`, wired singleton non-modal launcher `open_user_manual_dialog` in `_shell_wiring.py`, placed `act_user_manual` at the top of `Help` in `_shell_menus.py` (`544 <= 545` lines), registered cleanup in `_shell_mrm_wiring.py`, and synchronized live theme updates in `workbench_shell.py` (`542 <= 550` lines).

**Consequences.** Analysts in air-gapped environments gain instant offline bilingual documentation inside TreeGov and one-click print-ready HTML5/PDF browser export with zero external dependencies, zero JavaScript attack surface, and zero binary image duplication in Git.

**References.** `treegov/gui/user_manual_dialog.py`; `pyproject.toml`; `docs/user_manual.md`; `docs/user_manual.es.md`; `tests/test_packaging.py`; `docs/audit_log.md`; `CHANGELOG.md`.

*(Updated on 29/12/2026 to add §47 — Amendment `DEC-87` (`release/v1.0.0rc11`, embedded offline bilingual User Manual viewer, zero-JS HTML5 browser export, and single-copy packaged manual assets).)*

---

## §48. Amendment `DEC-88` — Publication-Grade 14-Section Bilingual User Manual, Multiclass Figures, Claude MCP Docs & Visual Viewer Polish

**Date:** 29/12/2026 (`release/v1.0.0rc11`, version **`1.0.0rc11`**, **zero new dependencies** in `pyproject.toml`, **zero changes to `treegov/core/` or `treegov/mcp/`**).

**Context.** Following `DEC-87`, the embedded offline viewer needed window maximize/minimize controls, strict zero-horizontal-scrollbar viewport fitting on large PNG figures, Light/Dark TreeGov brand hero banners, unified multi-paragraph color-coded callouts, semantic governance/status badges, and theme-aware embedded TreeGov SVG icons. In parallel, the bilingual User Manual was expanded from 10 to 14 textbook-grade sections covering deep algorithmic rationale for all 4 engines, multiclass ($K \ge 3$) modeling illustrated with two new UCI Iris screenshots (`27` and `28`), an end-to-end `RESEARCH` walkthrough, MRM stability thresholds, an operational FAQ, Claude Desktop / Claude Code / Antigravity / OpenCode MCP setup with institutional Information Security guidance, and the complete self-contained `26 + 4` academic and regulatory bibliography.

**Decisions (`DEC-88`).**

1. **In-App Viewer Visual & UX Polish (`treegov/gui/user_manual_dialog.py`, zero inline hex):**
   - Enable standard window minimize, maximize, and close chrome (`WindowMinMaxButtonsHint | WindowCloseButtonHint`).
   - Fit screenshots strictly to viewport width via explicit `content_width_px` (clamped against natural PNG IHDR dimensions to avoid blurry upscaling) with a `75 ms` debounced `resizeEvent` / splitter reflow that preserves scroll ratio, eliminating horizontal scrollbars in `QTextBrowser` at standard `1180×780` dimensions while preserving responsive CSS `max-width: 100%` for standalone browser HTML5 exports.
   - Render the theme-matched TreeGov brand logo (`treegov_logo.png` / `treegov_logo_dark.png`) inside a styled hero banner in both in-app and browser HTML, embed theme-aware toolbar icons (`move-one-left`, `move-one-right`, `export`) and inline Markdown `<img class="tg-icon" ...>` SVGs rendered via `load_icon(..., theme=theme)` as crisp HiDPI PNG data URIs, render unified multi-paragraph/bulleted callout boxes with semantic info/warning/tip palette tokens (`PALETTES[theme]`), and style `BANKING`/`RESEARCH`/`UNVALIDATED` and traffic-light status badges cleanly.
2. **Multiclass ($K = 3$) Figures & GUI Confusion Matrix Mapping Fix (`scripts/capture_manual_screenshots.py`, `treegov/gui/_coordinator_dto_mappers.py`):**
   - Fixed `build_gains_risks_dto` in `treegov/gui/_coordinator_dto_mappers.py` to read `cm_raw.get("matrix") or cm_raw.get("confusion_matrix")` so $K \ge 3$ multiclass confusion matrices render their full $K \times K$ grid and real class labels in `Gains & Risks > Risks` (preserving binary $2 \times 2$ mapping bit-for-bit).
   - Extended `scripts/capture_manual_screenshots.py` to generate `27_multiclass_research_tree.png` and `28_multiclass_confusion_matrix.png` (EN & ES, **`56` total PNGs**) from `tests/fixtures/uci/iris/iris.csv` using `C&RT` Twoing in `RESEARCH` mode.
3. **14-Section Bilingual Manual Expansion & MCP Addendum (`docs/user_manual*.md`, `treegov/gui/resources/manual/user_manual*.md`, `README*.md`):**
   - Expanded both manuals to exact **`14 == 14` H2 parity** with analyst-friendly TOC headings (zero raw Python dialog class names in headings), 97 embedded real TreeGov SVG icons per manual, deep mathematical rationale and citations across all 4 engines, multiclass ($K \ge 3$) guide, `RESEARCH` walkthrough, MRM thresholds table, operational FAQ, Claude Desktop (`claude_desktop_config.json`) + Claude Code (`claude mcp add`) + Antigravity + OpenCode setup with explicit institutional Technology and Information Security policy callout, and the verbatim `26 + 4` bibliography.
   - Synchronized packaged copies identically (normalizing `manual/`, `icons/`, and `brand/` relative prefixes) and updated `README.md` / `README.es.md` MCP client lists and documentation map.

**References.** `treegov/gui/user_manual_dialog.py`; `treegov/gui/_coordinator_dto_mappers.py`; `scripts/capture_manual_screenshots.py`; `docs/user_manual.md`; `docs/user_manual.es.md`; `tests/test_packaging.py`; `tests/test_help_dialogs.py`; `docs/audit_log.md`; `CHANGELOG.md`.

*(Updated on 29/12/2026 to add §48 — Amendment `DEC-88` (`release/v1.0.0rc11`, publication-grade 14-section bilingual User Manual, 56 EN/ES screenshots including multiclass Iris, Claude Desktop/Code MCP docs, multiclass GUI confusion matrix mapping fix, and visual viewer polish).)*

---

## §49. Amendment `DEC-89` — Portable Base64 Offline HTML Manual, Brier DOI Encoding, Code-Aligned MRM Editorial Precision & Print/PDF Polish

**Date:** 29/12/2026 (`release/v1.0.0rc11`, version **`1.0.0rc11`**, **zero new dependencies** in `pyproject.toml`, **zero changes to `treegov/core/` or `treegov/mcp/`**).

**Context.** An independent external MRM audit of the exported HTML manual against `treegov/core/validation.py`, `treegov/core/pruning.py`, `treegov/core/_session_validation.py`, and `treegov/gui/user_manual_dialog.py` confirmed zero defects in core statistical algorithms, while identifying two HTML exporter / DOI encoding defects (local `file:///` image URIs breaking portability when sharing the exported `.html`, and raw `<...>` angle brackets in the Brier 1950 DOI URL), one factual discrepancy on multiclass ($K > 2$) AUC/KS/Brier/PR-AUC documentation, and six MRM editorial precision and readability improvements.

**Decisions (`DEC-89`).**

1. **100% Portable Standalone HTML5 Export & Safe DOI Encoding (`treegov/gui/user_manual_dialog.py`, `treegov/gui/help_dialogs.py`):**
   - In `standalone=True` mode (`export_offline_browser_html`), embed the TreeGov brand logo, all 28 PNG screenshots, and all inline icons as base64 data URIs (`data:image/png;base64,...`), eliminating 100% of `file:///` references and local filesystem paths (`C:/`, `C:\`, `/Users/`) while keeping fast local `file:///` URIs strictly for the in-process `QTextBrowser` viewer (`standalone=False`).
   - Percent-encode `<` / `>` (`%3C` / `%3E`) inside `_sanitize_href` and update the Brier (1950) DOI URL in `docs/user_manual*.md` and `treegov/gui/help_dialogs.py` to `%3C0001:VOFEIT%3E` while keeping readable HTML-escaped display text intact.
   - Update edition hero badges (`English Edition · Bilingual EN/ES UI` / `Edición en Español · Interfaz bilingüe EN/ES`), define `.manual-brand-logo` explicitly in both stylesheets, emit clean HTML5 `id="{anchor}"` headings and CSS-sized tables in standalone mode, and upgrade typographic rhythm and book-grade `@media print` pagination (`@page { size: A4; margin: 18mm 16mm 18mm 16mm; }`, chapter breaks after Section 1, `break-after: avoid`, `break-inside: avoid`, `thead { display: table-header-group; }`, printed figure height clamping).
2. **Code-Aligned Multiclass Metrics & MRM Editorial Precision (`docs/user_manual*.md`, `treegov/gui/resources/manual/user_manual*.md`):**
   - Align Section 6 100% with `treegov/core/validation.py`: Hand & Till (2001) exact pairwise OvO mean $M$ across $\binom{K}{2}$ pairs, worst-case pairwise symmetrized KS (Massey, 1951), multiclass Brier with factor $\frac{1}{2}$ and climatological reference, micro-average pooled PR-AUC, per-class OvR `roc_per_class`, and binary-only Hosmer-Lemeshow (`None` for $K > 2$).
   - Distinguish Bayesian regularization / smoothing + BCBS CRE 32.4 prudential floor ("generic, segment-level estimated PD") from empirical predictive calibration (Hosmer-Lemeshow / Brier Score); replace absolute regulatory/immutability claims with audit-grade evidence language; add a compact Document Control table; clarify `holdout` vs. `cv_kfold` 1-SE pruning bases, `PSI`/`CSI` industry conventions (Siddiqi, 2006), and `WOE`/`logit` optimism control; and add **Section 14 — Glossary of Acronyms** (`15 == 15` H2 parity with Bibliography as Section 15).

**References.** `treegov/gui/user_manual_dialog.py`; `treegov/gui/help_dialogs.py`; `docs/user_manual.md`; `docs/user_manual.es.md`; `treegov/gui/resources/manual/user_manual.md`; `treegov/gui/resources/manual/user_manual.es.md`; `tests/test_help_dialogs.py`; `tests/test_packaging.py`; `docs/audit_log.md`; `CHANGELOG.md`.

*(Updated on 29/12/2026 to add §49 — Amendment `DEC-89` (`release/v1.0.0rc11`, portable base64 offline HTML manual, Brier DOI encoding, code-aligned MRM editorial precision, 15-section Glossary parity, and print/PDF pagination polish).)*

---

## §50. Amendment `DEC-90` — Manual Viewer Polish (Active Close X, Smooth Code Boxes, Airy Synced TOC + HTML Scroll-Spy), Deep Component Explanations & Removal of `<var>` Placeholders

**Date:** 29/12/2026 (`release/v1.0.0rc11`, version **`1.0.0rc11`**, **zero new dependencies** in `pyproject.toml`, **zero changes to `treegov/core/` or `treegov/mcp/`**).

**Context.** Live desktop review of the embedded User Manual viewer and standalone HTML export identified six UX and editorial polish opportunities: enabling the native Windows title-bar Close (`X`) button across non-modal dialogs (`UserManualDialog`, `ChampionChallengerDialog`, `ManualOverrideDialog`), replacing Qt's per-line striped `<pre>` rendering with a uniform single-card code box, making the left Table of Contents airy and auto-synchronized with reading progress (both in-app Qt and standalone browser HTML), expanding terse analytical sub-view descriptions in Section 9 (including a dedicated Cumulative Gains vs. ROC comparison), and replacing programming-style angle-bracket placeholders (`<var>`, `<base_fp>`, `<predictor>`) across GUI labels, screenshots, and public documentation with institutional banking phrasing.

**Decisions (`DEC-90`).**

1. **Active Native Close `X` Chrome & Non-Modal Dialog Audit (`treegov/gui/user_manual_dialog.py`, `champion_challenger_dialog.py`, `manual_override_dialog.py`):**
   - Explicitly combine `Qt.WindowType.WindowSystemMenuHint` with `WindowMinMaxButtonsHint | WindowCloseButtonHint` (and clear `WindowContextHelpButtonHint`) so Windows enables the native title-bar `X` button on all non-modal auxiliary windows.
   - Remove the redundant `Close` (`Cerrar`) button from `UserManualDialog`'s top toolbar.
2. **Smooth Single-Card Code Blocks in Qt `QTextBrowser` (`treegov/gui/user_manual_dialog.py`):**
   - When `standalone=False`, render fenced code blocks inside a 1-cell `<table class="code-box" width="99%"><tr><td class="code-box-cell"><pre>...</pre></td></tr></table>` styled strictly from `PALETTES[theme]` (`SURFACE` fill, `BORDER` frame, transparent `<pre>`), while keeping clean semantic `<pre><code>...</code></pre>` in standalone browser HTML.
3. **Airy, Auto-Synchronized TOC (Qt + Offline Browser HTML Scroll-Spy) (`user_manual_dialog.py`, `styles.qss`):**
   - Give `QTreeWidget#manualTocTree` a comfortable `310px` initial splitter width, generous vertical padding (`padding: 5px 6px;` in QSS), word wrap, bold accent H2 chapter styling, softer H3 styling, and **collapsed H3 subsections by default** so all 15 chapters display cleanly at a glance.
   - Connect `QTextBrowser.verticalScrollBar().valueChanged` (with a throttled timer and TOC-click feedback guard) to track the active visible section anchor, expand its chapter, highlight it, and scroll it into view in the TOC.
   - In standalone browser HTML (`standalone=True`), polish `.toc-sidebar` typography and `.toc-active` accent styling and embed strictly **one** compact (~30-line) local offline `IntersectionObserver` Scroll-Spy `<script>` (with scroll fallback, zero network calls, zero `fetch`/`XMLHttpRequest`, zero external URLs). Tree HTML5 portfolio reports (`treegov/gui/export_utils.py::export_tree_html5`) remain strictly **Zero-JS**.
4. **Deep Section 9 Explanations (`docs/user_manual*.md`, packaged copies):**
   - Expand Sub-Views 2 (`Summary`), 3a (`Gains Table` — all 9 columns + `Hold Training Order`), 3b (`5 Executive MRM Diagnostic Charts` — explicit X/Y axes, reading guide, and dedicated **Cumulative Gains vs. ROC** similarity/difference callout), 3c (`Misclassification Matrix` — Actual rows vs. Predicted columns, diagonal hits vs. FP/FN, Risk Estimate, SE, Accuracy for $2 \times 2$ and $K \times K$), and 5 (`Data Viewer` dynamic sample/node filtering).
5. **Institutional Phrasing & Zero Angle-Bracket Placeholders (`treegov/gui/i18n.py`, `22_dialog_univariate_export.png`, public docs):**
   - Replace `<var>`, `<base_fp>`, and `<predictor>` tokens across `i18n.py` (EN & ES), `docs/user_manual*.md` (+ packaged copies), `README*.md`, and `docs/philosophy*.md` with natural prefix phrasing (`prefix pd`, `prefix node`, `prefix bin`, `prefix logit_pd` + concrete examples `pd_age`/`pd_edad` and override suffix `-i1`, `-i2`), and regenerate `22_dialog_univariate_export.png` (EN & ES).
6. **Addendum (`DEC-90` micro-polish):**
   - Auto-scroll `UnivariateDialog.select_top_n(...)` back to top (`scrollToTop()` + `scrollToItem(..., EnsureVisible)`) so newly checked Top-N rows are immediately visible, and strip trailing underscores from prefix labels (`prefix pd`, `prefix p`, `prefix node`, `prefix bin`, `prefix logit_pd`, `prefix logit`) across `i18n.py`, public docs, and screenshot `22` (EN & ES).

**References.** `treegov/gui/user_manual_dialog.py`; `treegov/gui/champion_challenger_dialog.py`; `treegov/gui/manual_override_dialog.py`; `treegov/gui/resources/styles.qss`; `treegov/gui/i18n.py`; `docs/user_manual.md`; `docs/user_manual.es.md`; `README.md`; `README.es.md`; `docs/philosophy.md`; `docs/philosophy.es.md`; `tests/test_help_dialogs.py`; `tests/test_packaging.py`; `docs/audit_log.md`; `CHANGELOG.md`.

*(Updated on 29/12/2026 to add §50 — Amendment `DEC-90` (`release/v1.0.0rc11`, manual viewer polish with active Close X, smooth Qt code boxes, airy synced TOC + local HTML Scroll-Spy, deep Section 9 explanations, and removal of `<var>` placeholders).)*

---

## §51. Amendment `DEC-91` — Block A (`DEC-91A`): Mathematical, Statistical & MRM Audit Remediation

**Date:** 30/12/2026 (`fix/pre-v1-audit-dec91`, **zero new dependencies**, **100% backward-compatible** for unweighted datasets `weights=None` or uniform weights $w_i \equiv c$).

**Context.** An independent Pre-v1.0.0 quantitative and MRM audit identified 13 verified findings across `treegov/core/` spanning weight scale-invariance, multiclass simplex projection, small-weight calibration, direct-API cost/prior consistency, numerical stability, defensive validation, and cross-validated root-tree pruning.

**Decisions (`DEC-91A`).** Remediate all 13 verified findings while preserving bit-for-bit or machine-precision parity on unweighted and uniform-weight datasets:

1. **`AUD-13` (HIGH — Scale-Invariant Jeffreys Smoothing with Kish $n_{\text{eff}}$, `tree_builder.py`):**
   - When `apply_jeffreys=True` and `weights=None`, retain exact `(counts + 0.5) / (n + 0.5 * K)`.
   - When `weights is not None`, compute weighted empirical proportions `p_w = w_counts / w_sum` and Kish effective sample size $n_{\text{eff}} = W^2 / \sum_{i \in t} w_i^2$, then set `pd_jeffreys[c] = (n_eff * p_w[c] + 0.5) / (n_eff + 0.5 * K)`.
   - Guarantees strict invariance under positive weight rescaling $w \mapsto c \cdot w$ and exact reduction to `(counts + 0.5) / (n + 0.5 * K)` under uniform weights $w_i \equiv c$.
2. **`AUD-14` (MEDIUM — Exact Multiclass `pd_floor` Lower-Bounded Proportional / KL I-Projection + `pd_floor < 1/K` Guard, `tree_builder.py`):**
   - Validate `pd_floor < 1.0 / K` once $K$ is known in `TreeBuilder.prepare`, raising `ValueError` when infeasible (`pd_floor >= 1.0 / K`).
   - For $K \ge 3$ with `pd_floor is not None`, replace naive clip-and-renormalize with iterative lower-bounded proportional (KL / I-projection) rescaling onto the lower-bounded simplex $\{\,p \in \Delta^{K-1} : p_c \ge \text{pd\_floor}\,\}$: pin components $\le \text{pd\_floor}$ to `pd_floor` and proportionally rescale only free components to sum to $1 - n_{\text{pinned}} \cdot \text{pd\_floor}$ (preserving exact relative odds among free classes), converging in at most $K$ iterations with $\min(p) \ge \text{pd\_floor}$ and $|\sum p - 1| \le 10^{-12}$. *(Clarified under `DEC-92A` / `OC1-02`.)*
3. **`AUD-17` (MEDIUM — Weighted Hosmer-Lemeshow with Small Group Weights `< 1e-6`, `validation.py`):**
   - Use true group weight mass `n_g_w = float(sub_w.sum())` (skipping a group only if `n_g_w <= 0.0`) instead of `max(float(sub_w.sum()), _HL_EPS)`. Reserve `_HL_EPS = 1e-6` strictly for clipping $\pi_g$ into `[1e-6, 1 - 1e-6]`.
4. **`AUD-21` (MEDIUM — Scale-Invariant Nominal $\chi^2$ in QUEST Stage 1 via Kish $n_{\text{eff}}$, `quest_engine.py`):**
   - When `weights is not None` in QUEST Stage 1 nominal $\chi^2$, rescale node weights via $w_{\text{scaled}} = w_{\text{node}} \cdot (n_{\text{eff}} / W)$ where $n_{\text{eff}} = W^2 / \sum w_i^2$ before forming the contingency table. This restores strict scale invariance ($w \mapsto c \cdot w$) consistent with Stage 1 ANOVA $F$ / Brown-Forsythe and Stage 2 Kish variance, reducing identically to unweighted $\chi^2$ under uniform weights.
5. **`AUD-09` & `AUD-10` (MEDIUM — QUEST Stage 2 Cost Matrix & Class Range Guard, `quest_engine.py`):**
   - `AUD-10`: Validate `0 <= int(classes[idx_p]) < k_global` when mapping global class IDs in `QuestEngine.evaluate`, raising a clear `ValueError` on out-of-range integer class IDs rather than silent negative indexing or `IndexError`.
   - `AUD-09`: In `QuestEngine._qda_cutpoint`, when `cost_matrix is not None`, `adjust_priors_by_costs=True`, and `effective_priors is None`, compute altered priors consistently with `CrtEngine.evaluate` and `_resolve_stage2_gini_context` without double-multiplying class mass by `root_class_weights`.
6. **7 Verified LOW-Severity Quantitative & Defensive Remediations:**
   - **`AUD-11` (`chaid_engine.py`):** Center `yv - y_mean` in `ChaidEngine.score_split` for continuous targets to prevent catastrophic cancellation on large-offset targets.
   - **`AUD-12` (part 2, `quest_engine.py`):** Use `_gini_impurity_from_probs(p)` for `i_parent` in QUEST Stage 2 (`_gini_sweep_numeric` and `_subset_cut`), preserving CHAID multiclass `df = K - 1`.
   - **`AUD-15` (`pruning.py`):** In `Pruner.compute_validation_losses`, when an explicit `cost_matrix` differs from `model.cost_matrix`, recompute Bayes-optimal leaf predictions via `predict_node_class(nd.pd_final, eff_cm)` rather than reusing stale `nd.predicted_class_index`.
   - **`AUD-16` (`imputation.py`, `tree_builder.py`):** Handle numeric `pd.CategoricalDtype` columns safely in `TrainOnlyImputer.transform` (adding missing fill value to categories or casting safely before `fillna`), and require `math.isfinite(min_child_weight)` in `TreeBuilder.__init__`.
   - **`AUD-18` (`validation.py`):** Reject non-finite (`±inf`) numeric values in `predict_leaf_assignment` with a clear `ValueError` (matching `route_rows`).
   - **`AUD-19` (part 1, `stability.py`):** Validate in `psi_index` that `expected` and `actual` contain only finite values `>= 0` (raising `ValueError` on `NaN`, `±inf`, or negative entries), while keeping `compare_champion_challenger` 0-event rejection intact.
   - **`AUD-20` (`_session_interventions.py`):** In `grow_and_prune(..., scheme="cv")`, evaluate the final candidate (collapsed root tree, $\beta_{\max} = +\infty$ per Breiman et al. 1984 §3.4.2) directly on the collapsed root of each fold rather than pruning with a finite scaled `alphas_seq[-1]`.

**Consequences.** Weighted Jeffreys smoothing, multiclass `pd_floor` simplex projection, small-weight Hosmer-Lemeshow calibration, QUEST Stage 1 nominal selection, QUEST direct-API cost/prior handling, and CV root-tree evaluation are mathematically coherent and scale-invariant, with zero regression on unweighted datasets.

**References.** `docs/methodology.md` (§3.7bis, §6.7, §8.9); `treegov/core/tree_builder.py`; `treegov/core/quest_engine.py`; `treegov/core/validation.py`; `treegov/core/chaid_engine.py`; `treegov/core/pruning.py`; `treegov/core/imputation.py`; `treegov/core/stability.py`; `treegov/core/_session_interventions.py`; `tests/test_pre_v1_audit_dec91.py`.

*(Updated on 30/12/2026 to add §51 — Amendment `DEC-91` (`fix/pre-v1-audit-dec91`, Block A mathematical, statistical, and MRM audit remediation closing all 13 verified quantitative findings).)*

### 51.2 Block B (`DEC-91B`): Security, Sanitization, Packaging Dependencies & Verified Dead-Code Cleanup

**Date:** 30/12/2026 (`fix/pre-v1-audit-dec91`, closing 7 verified findings: `AUD-01`, `AUD-02`, `AUD-03`, `AUD-04`, `AUD-05`, `AUD-06`, `AUD-08`).

**Context.** Following Block A (`DEC-91A`), Block B closes the remaining verified security, export sanitization, defensive I/O sizing, packaging dependency, and dead-code findings from the Rectified Independent Pre-v1.0.0 Audit Report without altering any mathematical results or documented public APIs (`SplitConfig.cut_kind` and `SessionCoordinator.export_project_univariate_sql` are explicitly retained).

**Decisions (`DEC-91B`).**

1. **`AUD-01` (MEDIUM — CSV Formula Injection Hardening in `score_batch_to_csv`, `treegov/core/scoring.py`):**
   - Sanitize column headers (`safe.columns`) using the same formula-neutralization helper used for cell values, aligning `scoring.py` with `_session_univariate.py`, `export_utils.py`, and `clipboard_utils.py`.
   - Extend `_sanitize_csv_chunk` to cover `pd.CategoricalDtype` columns (e.g., from Parquet/Feather inputs) in addition to `object` and `string` columns.
   - Tighten `_sanitize_csv_formula_cell` so arbitrary `float()`-parseable strings such as `"+123"`, `"+inf"`, or `"-inf"` are NOT exempted: exempt only finite pure negative numeric literals (`^-?\d+(\.\d+)?([eE][+-]?\d+)?$` with leading `-` and `math.isfinite(float(s))`) and inspect `value.lstrip(" \t\r\n")` so leading whitespace/newlines before `=`, `+`, `-`, `@`, `\t`, `\r` are neutralized.
2. **`AUD-02` (MEDIUM — Control Characters in SQL & XML Exports, `treegov/core/exporters.py`):**
   - In `_sql_ident` and `_sql_string`, reject NUL bytes (`\x00`) with a clear `ValueError` and replace ASCII control characters (`\x01-\x1f`, including `\r`, `\n`, `\t`) with single spaces so generated ANSI SQL never breaks deployment parsers.
   - In `export_model_xml`, sanitize XML 1.0 illegal control characters (`[\x00-\x08\x0b\x0c\x0e-\x1f]`) across all element text and attribute values so `export_model_xml()` always emits well-formed XML 1.0 parseable by `xml.etree.ElementTree.fromstring()`.
3. **`AUD-03` (LOW — Leading Whitespace/Newlines & Internal `\t`/`\n` in CSV/TSV Export, `treegov/gui/clipboard_utils.py`, `treegov/core/_session_univariate.py`):**
   - Inspect `value.lstrip(" \t\r\n")` when detecting leading formula triggers (`=`, `+`, `-`, `@`, `\t`, `\r`) while still preserving genuine finite negative numeric strings (e.g., `"-12.5"`).
   - In `format_table_to_tsv`, replace internal `\t`, `\r`, and `\n` inside cell and header strings with spaces so pasted TSV never shifts columns or splits rows.
4. **`AUD-04` (LOW — Defensive Size Caps on `.tgproj`, `.xlsx`, and `.csv.gz`, `treegov/core/project_io.py`, `treegov/core/_io_tabular.py`):**
   - In `load_project`, enforce `MAX_TGPROJ_BYTES = 100 * 1024 * 1024` (100 MB) via `target.stat().st_size` before `read_bytes()`, raising `ValueError` if exceeded.
   - In `_io_tabular.py`, enforce a generous `MAX_DECOMPRESSED_BYTES = 2 * 1024 * 1024 * 1024` (2 GB) defensive guard for `.xlsx` (summing `ZipInfo.file_size` via `zipfile.ZipFile` before `openpyxl` reads it) and `.csv.gz` (checking compressed file size and bounding decompressed stream reads) to prevent zip/gzip-bomb OOMs without blocking legitimate 500k–1M row credit portfolios.
5. **`AUD-05` & `AUD-08` (LOW — Explicit Packaging Dependencies, `pyproject.toml`):**
   - Pin `[build-system] requires = ["setuptools>=84.1.0", "wheel"]` (`AUD-08`).
   - Declare explicit `pydantic>=2.0` alongside `mcp>=1.0.0,<2.0.0` in `[project.optional-dependencies] mcp` (`AUD-05`).
6. **`AUD-06` (LOW — Verified Dead-Code Cleanup ONLY):**
   - Remove 5 verified unused imports (`np` in `treegov/cli.py`, `pd` in `treegov/core/_session_scoring.py`, `logging` in `treegov/core/validation.py`, `tr_term` in `treegov/gui/workbench_shell.py`, `QGridLayout` in `treegov/gui/gains_risks_panel.py`).
   - Remove 2 verified unused local variables (`r` in `treegov/core/chaid_engine.py`, `n` in `treegov/core/crt_engine.py`).
   - Remove 5 verified zero-reference dead methods/helpers (`ChaidEngine._group_sizes`, `_resolve_csv_path` in `treegov/mcp/server.py`, `PropertiesHudWidget.set_tree_summary`, `CostsTab.set_cost_matrix`, `UnivariateDialog._apply_study_config_to_controls`).
   - Explicitly retain `SplitConfig.cut_kind` (`treegov/core/types.py`) and `SessionCoordinator.export_project_univariate_sql` (`treegov/gui/session_coordinator.py`) as documented public APIs.

**Consequences.** Exported CSV/TSV, ANSI SQL, and XML 1.0 artifacts are resilient against formula injection, control-character breakage, and column shifting; `.tgproj`, `.xlsx`, and `.csv.gz` loaders are bounded against archive-bomb OOMs; build and MCP optional dependencies are explicit; and verified dead code is removed with zero public API breakage.

**References.** `treegov/core/scoring.py`; `treegov/core/exporters.py`; `treegov/core/_session_univariate.py`; `treegov/gui/clipboard_utils.py`; `treegov/core/project_io.py`; `treegov/core/_io_tabular.py`; `pyproject.toml`; `tests/test_pre_v1_audit_dec91.py`.

*(Updated on 30/12/2026 to add §51.2 — Block B `DEC-91B`: security, export sanitization, defensive size guards, packaging dependencies, and verified dead-code cleanup.)*

---

## §52. Amendment `DEC-92` — Block A (`DEC-92A`): OpenCode Second-Opinion Audit & `NodeColorsGuideDialog`

**Date:** 30/12/2026 (`fix/opencode-audit-dec92`, **zero new dependencies**, **100% backward-compatible** on valid inputs).

**Context.** A second-opinion static and behavioral audit (OpenCode) identified 20 verified code findings across `treegov/core/` (`OC1-01..09`) and `treegov/gui/` (`OC2-01..11`) covering array-safe pruning cost evaluation with non-training priors, exact mathematical terminology for multiclass `pd_floor` rescaling, subnormal stability in weighted Hosmer-Lemeshow, CSV header collision safety, XML 1.0 / JSON UTF-8 surrogate & SQL comment sanitization, early univariate multiclass `pd_floor` validation, `.tgproj` save size cap symmetry, transactional project/dataset loading, GUI governance/state/undo-stack isolation, worker error/thread hygiene, and offline manual link/docstring accuracy. In addition, an institutional bilingual, theme-aware **`Help > Node Colors Guide`** dialog (`NodeColorsGuideDialog`) is introduced to document `BANKING` relative-risk node header traffic lights and `RESEARCH` neutral headers directly inside the Workbench.

**Decisions (`DEC-92A`).**

### 52.1 Core Engine & Security Remediations (`OC1-01` .. `OC1-09`)

1. **`OC1-01` (`treegov/core/pruning.py`):** In `Pruner.compute_validation_losses`, replace truthiness `bool(eff_cm)` with array-safe `eff_cm is not None and np.asarray(eff_cm, dtype=float).size > 0`. When `explicit_cm_differs` is `True` and `model.priors_mode != "training"` (with `model.priors` present), recompute the Bayes-optimal class per leaf using prior-adjusted class probabilities (matching `tree_builder.py`'s Bayes rule with `model.priors` and root class proportions) rather than raw `nd.pd_final` alone; keep `nd.pd_final` untouched for `"training"` priors.
2. **`OC1-02` (`treegov/core/tree_builder.py`, `docs/design_decisions.md §51.1 AUD-14`, `docs/methodology.md §6.7`):** Approved Option B (Proportional / KL I-Projection): retain iterative pinning + proportional rescaling (preserving exact relative odds among free classes) and update inline comments and methodology documentation to specify **"iterative lower-bounded proportional (KL / I-projection) rescaling"** instead of Euclidean L2 water-filling.
3. **`OC1-03` (`treegov/core/validation.py`):** Rewrite per-group weighted Hosmer-Lemeshow term to avoid quadratic underflow / `ZeroDivisionError` on subnormal weights (`~1e-323`): compute `y_bar_g = float((sub_w * sub_y).sum() / n_g_w)`, `denom = pi_g * (1.0 - pi_g)`, and accumulate `n_g_w * (y_bar_g - pi_g) ** 2 / denom` when `denom > 0.0`.
4. **`OC1-04` (`treegov/core/scoring.py`):** In `_sanitize_csv_chunk`, iterate and assign columns by positional index (`iloc[:, idx]`) so sanitized header collisions or duplicate column names never produce a `DataFrame` from `safe[col]`.
5. **`OC1-05` (`treegov/core/exporters.py`):** Extend `_XML10_ILLEGAL_RE` to strip `\ufffe`, `\uffff`, and lone UTF-16 surrogates `[\ud800-\udfff]` per W3C XML 1.0 §2.2; strip lone surrogates from string values in `_json_safe_value` so `export_model_json` always emits valid UTF-8.
6. **`OC1-06` (`treegov/core/exporters.py`):** Harden `_sanitize_comment` to replace `\x00` and all ASCII control characters (`[\x00-\x1f\x7f]`, including `\x0b` VT and `\x0c` FF) with spaces.
7. **`OC1-07` (`treegov/core/quest_engine.py`):** Update `QuestEngine.evaluate` docstring to reflect `AUD-21` (Pearson $\chi^2$ contingency table scaled by max-normalized Kish $n_{\text{eff}}$, scale-invariant under $w \mapsto c \cdot w$).
8. **`OC1-08` (`treegov/core/_session_univariate.py`):** Validate `pd_floor < 1.0 / K` early when target cardinality $K$ is known in univariate governance validation, retaining `[0.0, 0.5)` when $K$ is not yet resolved.
9. **`OC1-09` (`treegov/core/project_io.py`):** Enforce `len(payload_text.encode("utf-8")) <= MAX_TGPROJ_BYTES` before writing the temporary file in `save_project`, raising `ValueError` if exceeded for symmetry with `load_project`.

### 52.2 GUI, State Integrity & Persistence Remediations (`OC2-01` .. `OC2-11`)

10. **`OC2-01` (`session_coordinator.py`, `workbench_shell.py`):** Make `open_project` transactional: build and restore all staged sessions, locks, names, flags, and configs in local dicts before mutating live coordinator state; do not close auxiliary windows in `open_project_from` until validation/load succeeds.
11. **`OC2-02` (`session_coordinator.py`, `_shell_wiring.py`, `workbench_shell.py`):** Make `open_dataset` transactional: validate and load into a staging/target session before mutating `_dataset_path`, clearing the project univariate study, or emitting a new tree tab, preventing orphan `EMPTY` trees on load failure.
12. **`OC2-03` (`governance_step.py`, `model_wizard.py`):** In `GovernanceStep.set_engine_context`, reset `_cost_matrix`, `_priors_vector`, `_priors_mode` (when `"custom"`), and `_adjust_priors_by_costs` whenever `new_labels != self._class_labels` (including same-$K$ label reorders).
13. **`OC2-04` (`univariate_dialog.py`):** Prioritize loaded study governance metadata in `_active_governance_mode()` and synchronize `_combo_governance` in `set_data()` regardless of whether `_coordinator` is `None` or set.
14. **`OC2-05` (`univariate_export_dialog.py`, `champion_challenger_dialog.py`, `ecl_dialog.py`):** Eliminate silent `BANKING` / `has_oos=True` fallbacks when coordinator context is missing; derive display governance from DTO/model stamps in `ChampionChallengerDialog`, and fail closed with disabled controls and explicit inline status in `UnivariateExportDialog` and `ECLDialog`.
15. **`OC2-06` (`workbench_shell.py`, `_shell_interactive_wiring.py`, `_shell_mrm_wiring.py`):** Isolate `QUndoStack` per tree (`dict[str, QUndoStack]`, cleared on tree deletion and project open/new/close) with a backward-compatible `_undo_stack` property; disable `can_undo`/`can_redo` outside `"Training"` or for missing trees, and wrap undo/redo commands with defensive error handling while preserving `_tree_dirty` and `_tree_stale_eval` MRM invalidation.
16. **`OC2-07` (`session_coordinator.py`):** In `load_and_evaluate_oot`, clear `_tree_stale_eval[tid] = False` after successful OOT evaluation when `validation_scheme == "none"` or `oos_metrics is not None`.
17. **`OC2-08` (`univariate_dialog.py`):** Preserve previously loaded rows on `_on_worker_failed` instead of clearing with `set_data(())`, and check `thread.wait(2000)` in `_on_worker_finished` before `deleteLater()` (deferring cleanup via `thread.finished.connect(thread.deleteLater)` if still running).
18. **`OC2-09` (`data_variables_step.py`):** Normalize population `counts` keys to `str` before lookup in `_on_population_change`, and guard `_population_provider` / `_target_provider` calls with `try / except Exception`.
19. **`OC2-10` (`model_wizard.py`):** Surface `validate_selection()` errors visibly on the active page (or jump to `page_predictors`) so Finish never fails silently on `page_governance`.
20. **`OC2-11` (`user_manual_dialog.py`):** Update obsolete `"zero-JS"` docstrings to accurately document `DEC-90 §50.3`, and rewrite relative repository `.md` doc links to absolute GitHub URLs in `standalone=True` exports.

### 52.3 Institutional Dialog: `Help > Node Colors Guide` (`NodeColorsGuideDialog`)

21. **`NodeColorsGuideDialog(_HelpDialog)` (`help_dialogs.py`, `action_registry.py`, `_shell_menus.py`, `_shell_wiring.py`, `i18n.py`):** Add a read-only, bilingual (`EN`/`ES`), Light/Dark theme-aware dialog using `PALETTES[theme]` tokens (zero inline hex colors) illustrating `BANKING` relative-risk node header colors (Blue root $r_0$, Green $r < 0.7 \cdot r_0$, Amber $0.7 \cdot r_0 \le r \le 1.3 \cdot r_0$, Red $r > 1.3 \cdot r_0$ with corporate $1.5\%$ and retail $30.0\%$ examples) and `RESEARCH` uniform neutral headers. Wire as `act_node_colors_guide` directly below `Governance Modes Guide` in the `Help` menu while respecting all shell line budgets (`workbench_shell.py <= 550`, `_shell_workspace.py <= 500`, `_shell_menus.py <= 545`).

### 52.4 Block B — Documentation Closure, Figure 29, Worked Examples, RAE 2010 Audit & `v1.0.0rc14` Prep (`DEC-92B`)

22. **Technical Documentation (`T1`–`T5`):** Update `docs/api.md` with live `EN=1,668 == ES=1,668` i18n parity (`T1`), `13` `SessionCoordinator` Qt signals and `NodeColorsGuideDialog` (`T2`), and unified `treegov.core` count `30 modules (31 .py files including __init__.py)` (`T3`). Update `docs/security_audit.md` (`v1.0.0rc14`) with exact `relative_to(allowed_root)` confinement wording (`T4`) and real runtime log paths `logs/gui_<timestamp>.log` and `logs/opencode_debug_<timestamp>.log` (`T5`).
23. **Figure 29 & Manual Enhancements:** Extend `scripts/capture_manual_screenshots.py` (`28 -> 29` PNGs per language, `58` total) to capture `29_node_colors_guide.png` (EN & ES) from `NodeColorsGuideDialog(theme="light")`; update `tests/test_packaging.py` and `tests/test_help_dialogs.py` assertions (`28 -> 29`). Embed Figure 29 and `Help > Node Colors Guide` in Section 3 and Menu 7 of both manuals, and add 4 concise worked examples ($K \times K$ asymmetric costs, Breiman 1-SE pruning, 3-step MRM monotonicity intervention, and Gains row reading + `EXCLUDED_UNSEEN`).
24. **RAE 2010 & Spelling Audit (`O1`–`O3`) + `v1.0.0rc14` Sync:** Eliminate all spaced em-dashes in Spanish prose (`O1`), hyphenated RAE prefixes (`O2`: `antifugas`, `repartición`, `antifórmulas`, `antisobrescritura`, `multiperiodo`), and `Uno-contra-Uno`/`Uno-contra-Resto` (`O3` -> `uno contra uno (OvO)` / `uno contra el resto`), restore opening `¿` / closing `?` on Spanish interrogatives, sync packaged manuals under `treegov/gui/resources/manual/`, and bump release metadata (`pyproject.toml`, `treegov/__init__.py`, `README*.md`, `CHANGELOG.md`, `docs/audit_log.md`) to **`1.0.0rc14`** (`1,029` tests across `53` suites).

**References.** `docs/methodology.md` (§6.7, §8.9bis); `docs/api.md`; `docs/security_audit.md`; `docs/user_manual*.md`; `treegov/core/`; `treegov/gui/`; `scripts/capture_manual_screenshots.py`; `tests/test_opencode_audit_dec92.py`; `tests/test_packaging.py`; `tests/test_help_dialogs.py`.

*(Updated on 30/12/2026 to add §52 — Amendment `DEC-92` (`fix/opencode-audit-dec92`, Blocks A & B: OpenCode second-opinion audit remediation of 28 verified findings `OC1-01..09`, `OC2-01..11`, `T1..T5`, `O1..O3`, `NodeColorsGuideDialog`, Figure 29, worked examples, full RAE 2010 audit, and `v1.0.0rc14` preparation).)*

---

## §53. Amendment `DEC-93` — Block A (`DEC-93A`): Kimi 30-Topic Pre-v1.0.0 Core Mathematical, MRM Governance, Validation/Stability & MCP Hardening

**Date:** 31/12/2026 (`fix/pre-v1-final-dec93`, **zero new dependencies**, **zero Qt in `treegov/core/` or `treegov/mcp/`**, **`45 == 45` MCP tools**, **100% backward-compatible** on standard `{0, 1}` with `target_class=1`, unweighted/uniform-cost models).

**Context.** A 30-topic independent pre-v1.0.0 audit (Kimi) verified 10 core mathematical, MRM governance, validation/stability, and MCP boundary findings across `treegov/core/`, `treegov/mcp/`, and the ECL GUI guard, plus two stale test assertions left over from `DEC-91`/`AUD-13` and English log standardization. Block A (`DEC-93A`) closes all verified findings deterministically and returns the core/MCP suite to 100% green.

**Decisions (`DEC-93A`).**

1. **`T3-02` / `T16-02` (CRITICAL — Canonical Binary Event Indicator when `target_class=0` on `{0, 1}` Targets, `_session_validation.py`, `_session_reporting.py`):**
   - In `evaluate_oos`, `_evaluate_oos_cv`, `evaluate_oot`, `get_gains_table`, and `get_classification_matrix`, always map binary targets through `(session._translate_y_to_internal(np.asarray(y)) == 0).astype(int)` so `y_event == 1` unconditionally represents `target_class` (`pd_final[0]`), even when `target_class=0` on raw `{0, 1}` data.
   - Guarantees consistent sign and positive-class orientation across `Gini`, `AUC`, `KS`, `Brier`, `GainsTable`, and `ClassificationMatrix`.

2. **`T3-01` / `T16-04` (HIGH — Bayes-Optimal Binary Classification Matrix under Asymmetric Costs or Non-Training Priors, `_session_reporting.py`, `reporting.py`):**
   - Extend `build_classification_matrix` with an optional `predicted_class_per_leaf: Mapping[int, int] | None = None` parameter (mirroring `build_classification_matrix_multiclass`) and accept `threshold: float | None = 0.5` in `get_classification_matrix` (defaulting to Bayes-optimal leaf predictions when `threshold is None` or when the caller uses the default threshold on a model with active non-uniform `cost_matrix` or `priors_mode != "training"`).
   - Derive binary predicted event from `nd.predicted_class_index == 0` when `predicted_class_per_leaf` is supplied, reconciling the $2 \times 2$ matrix with Bayes-optimal leaf predictions and 1-SE pruning losses while preserving exact backward compatibility when an explicit custom `threshold` is passed on uniform-cost training-prior models.

3. **`T15-01` / `T15-03` (CRITICAL — Mandatory Non-Bypassable `BANKING` Audit Enforcement, `_session_interventions.py`, `mcp/server.py`):**
   - Remove the `strict_audit=False` opt-out in `BANKING` mode: `_validate_strict_audit` always enforces a non-empty trimmed `category` (`1..64` chars) AND a `reason`/`justification` containing at least `10` **non-whitespace** characters (`sum(1 for ch in reason if not ch.isspace()) >= 10`) in `BANKING` mode regardless of `strict_audit`.
   - Enforce this unified rule across `intervene_node` (including `prune_branch`), `intervene_prune_branch`, and all structural edit operations (`grow_one_level`, `grow_branch`, `define_split`, `select_predictor`, `select_surrogate`, `remove_branch`, `remove_one_level`, `move_node_sibling`).

4. **`T12-01` / `T12-03` / `T12-05` (HIGH/MEDIUM — QUEST Constant-Float Cancellation & Centered QDA, `statistics.py`, `quest_engine.py`):**
   - In `_anova_summaries`, center each group at `x_ref = float(arrays[0][0])` (`dev = a - x_ref`) before computing group means, `SSB`, and `SSW` so constant floating-point inputs (`0.1`, `3.14`) yield exact `SSB == SSW == 0.0` (`F == 0.0`, `p == 1.0`).
   - Add defense-in-depth in `QuestEngine._prepare`: when `float(xv.min()) == float(xv.max())`, return `TestResult(0.0, (K - 1, n - K), 1.0)` directly without calling `f_oneway`.
   - In `QuestEngine._qda_cutpoint`, shift `xv` by `x_ref = float(xv[0])` (`xc = xv - x_ref`) prior to computing class means, Kish variances, and quadratic coefficients; rewrite `a_coef = (v1 - v0) / (v0 * v1)` and `-math.log1p((v1 - v0) / v0)` to prevent catastrophic cancellation; add `x_ref` back to candidate thresholds before `_bound_cut`.

5. **`T11-01` (HIGH — Log-Survival Ranking for Exhaustive CHAID Underflow at `p == 0.0`, `statistics.py`, `chaid_engine.py`):**
   - Add white-box `chi2_logsf(stat: float, df: int) -> float` in `statistics.py` using `scipy.stats.chi2.logsf` where finite and a continued-fraction / asymptotic regularized upper incomplete gamma expansion $\log Q(k/2, x/2)$ when `scipy` underflows to `-inf`.
   - In `ChaidEngine`, rank Exhaustive CHAID merge pairs and select the optimal merge step by `log_p_adj = min(0.0, log_p + log_M)` (keeping `p_value` / `p_value_adjusted` in `[0.0, 1.0]` on `SplitConfig` and `MergeStep`), eliminating false ties at `p == 0.0` that previously collapsed high-signal Exhaustive trees to $r = 2$.

6. **`T14-01` / `T14-02` (HIGH/MEDIUM — Raw Pre-Imputation CSI `<MISSING>` & Multiclass Empty-Class Guards, `_session_validation.py`, `validation.py`):**
   - In `evaluate_oot`, pass raw pre-imputation training (`session._df` filtered to train indices) and OOT (`session._df_oot`) matrices to `StabilityMonitor.report` for covariate CSI computation while keeping imputed matrices for `leaf_psi` / tree routing, enabling `<MISSING>` bins to detect OOT missingness drift.
   - In `validation.py`, add early empty-array guards in `_pair_auc_ks`, `_roc_curve`, and `_pr_auc`, and skip empty class-pair masks in multiclass `compute_oos_metrics` so $\ge 2$ absent classes never raise `IndexError`.

7. **`T23-01` (HIGH — Explicit Ordering & MRM Warning for `ordered_twoing` on Plain String Targets, `tree_builder.py`, `crt_engine.py`, `_session_reporting.py`):**
   - When `criterion == "ordered_twoing"` is used on non-numeric string targets that are not `pd.Categorical(ordered=True)` and have no explicit `class_order`, respect the explicit order of `class_labels` when provided, and otherwise log an explicit `WARNING` and record an MRM warning in `governance.mrm_warnings` stating the exact class order applied.

8. **`T6-01` (HIGH — Block IFRS 9 `ECL` on Multiclass $K \ge 3$ Models, `_session_scoring.py`, `mcp/server.py`, `session_coordinator.py`, `action_registry.py`):**
   - Enforce `len(target_classes) == 2` with `ValueError` containing `"ECL_REQUIRES_BINARY"` in `Session.calculate_ecl`, MCP `calculate_ecl`, and `SessionCoordinator.calculate_ecl`, and disable `act_ecl` in `ActionPolicy` when `ctx.target_type == "multiclass"`.

9. **`T19-02` / `T19-05` / `T3-03` / `T3-04` (HIGH/MEDIUM/LOW — Fingerprint Completeness, Scale-Invariant CCP Ties & `np.ndarray` Costs, `tree_builder.py`, `_session_modeling.py`, `_session_data.py`, `pruning.py`):**
   - Include `"train_frac"` in `TreeBuilder._fingerprint` when `validation_scheme == "holdout"` and `train_frac is not None`; canonicalize `"population_ok_values"` via `sorted(...)`.
   - Replace truthiness checks on `cost_matrix` in `tree_builder.py` and `_session_data.py` with array-safe `cost_matrix is None or np.asarray(cost_matrix, dtype=float).size == 0`.
   - In `Pruner._paso` and `Pruner.prune`, normalize node masses relative to root mass before tie-grouping `g(t)` with relative tolerance (`math.isclose(..., rel_tol=1e-12, abs_tol=1e-15)`), ensuring strict scale invariance under $w \mapsto c \cdot w$.

10. **`T6-02` / `T7-01` / `T7-03` (MEDIUM — Champion-Challenger 0-Event Intersection & MCP Boundary Hardening, `scoring.py`, `mcp/dto.py`, `mcp/server.py`):**
    - In `compare_models`, require at least 2 distinct classes in the common routed intersection `y_valid` (raising `ValueError` cleanly on 0-event intersections) and convert non-finite metric values (`NaN`/`inf`) to `None` before computing `delta`.
    - Reject lone UTF-16 surrogates (`[\ud800-\udfff]`) on MCP user string inputs (`class_labels`, `reason`, `category`) before mutating `Session` and strip lone surrogates in `_jsonable` / `_jsonable_key`.
    - Validate `challenger_params` keys in MCP `compare_champion_challenger` against the explicit allowlist (`target_type`, `max_depth`, `min_parent_size`, `min_child_size`, `min_child_weight`, `pd_floor`, `apply_jeffreys`, `engine_params`), raising `ValueError` on unknown keys.

11. **Baseline Test Alignments (`T14-08`, `T15-04`):**
    - Update `tests/test_validation.py` (`"recortado"` -> `"clipped to"`) to match the standardized English warning in `validation.py`.
    - Update `tests/test_phase9_4_backend_mcp.py` weighted `define_split` oracle to the normative `DEC-91`/`AUD-13` Kish $n_{\text{eff}}$ Jeffreys values (`47/64 = 0.734375`, `17/64 = 0.265625`).

**References.** `treegov/core/_session_validation.py`; `treegov/core/_session_reporting.py`; `treegov/core/reporting.py`; `treegov/core/_session_interventions.py`; `treegov/core/statistics.py`; `treegov/core/quest_engine.py`; `treegov/core/chaid_engine.py`; `treegov/core/validation.py`; `treegov/core/tree_builder.py`; `treegov/core/_session_modeling.py`; `treegov/core/_session_data.py`; `treegov/core/_session_scoring.py`; `treegov/core/pruning.py`; `treegov/core/scoring.py`; `treegov/mcp/dto.py`; `treegov/mcp/server.py`; `treegov/gui/session_coordinator.py`; `treegov/gui/action_registry.py`; `tests/test_pre_v1_final_dec93a.py`.

*(Updated on 31/12/2026 to add §53 — Amendment `DEC-93` Block A (`DEC-93A`, `fix/pre-v1-final-dec93`: closure of verified core mathematical, MRM governance, validation/stability, and MCP boundary findings from the 30-topic Kimi audit plus baseline test alignment).)*

### 53.2 Block B (`DEC-93B`): Verified Persistence (`.tgproj` SHA-256), `FlowState` Post-OOT Transitions, Exporter Parity/Sanitization & Tabular/Project Defensive Hardening

**Date:** 31/12/2026 (`fix/pre-v1-final-dec93`, **zero new dependencies**, **zero Qt in `treegov/core/` or `treegov/mcp/`**, **`45 == 45` MCP tools**, **100% backward-compatible** on valid inputs).

**Context.** Block B (`DEC-93B`) closes the remaining verified findings from the 30-topic pre-v1.0.0 Kimi audit across `.tgproj` persistence integrity, `restore_persisted_tree` atomicity, post-OOT `FlowState` transitions, SQL/Python/Decision exporter parity & injection hardening, streaming tabular IO edge cases, `.tgproj` DoS limits, and imputation symmetry/privacy.

**Decisions (`DEC-93B`).**

1. **`T2-01` / `T19-01` (CRITICAL/HIGH — Real Streaming `dataset_sha256` in `.tgproj`, `treegov/gui/session_coordinator.py`):**
   - In `build_project_manifest`, compute the streaming SHA-256 hex digest of `self._dataset_path` when the file exists on disk and persist it in `dataset_sha256` (instead of hardcoding `None`).
   - In `open_project`, when a manifest carries a non-null `dataset_sha256`, compute the SHA-256 digest of `new_dataset_path` before loading `shared_df`: on mismatch (or read error), fail closed to inspection mode (`shared_df = None`) and log an explicit MRM warning.

2. **`T2-02` / `T2-03` / `T26-02` (MEDIUM — `restore_persisted_tree` Atomicity, `target_classes` & Conservative `stale_eval`, `treegov/core/session_state.py`, `treegov/gui/session_coordinator.py`):**
   - Enforce strict validate-then-commit in `restore_persisted_tree`: validate and parse `tree`, `pruned_tree`, `model_scope`, `manual_overrides`, `spec`, `imputer_spec`, `class_labels`, `train_params`, `dataset_n_rows`, and partition fields into local variables **before** mutating any `self._*` attribute so any validation error leaves the prior session 100% intact.
   - On commit, clear stale OOT caches (`_X_oot`, `_y_oot`, `_w_oot`, `_df_oot`), `_custom_intervals`, and the univariate catalog (`_clear_univariate_catalog()`), resetting OOT/OOS metadata (`n_oot=None`, `temporal_verified=None`, `oot_source=None`, `oos_metrics=None`, `oot_report=None`, `n_excluded_population_oot=0`, `population_breakdown_oot=()`).
   - Populate `target_classes` unconditionally from `class_labels` / `tree_obj.class_labels` even when `df is None` or live cache rehydration fails (inspection mode), enabling `load_oot` / `evaluate_oot` in inspection mode.
   - In `SessionCoordinator.open_project`, initialize `staged_stale[tid_s]` conservatively to `True` when a restored trained tree has `validation_scheme in ("holdout", "cv")` and `oos_metrics is None` (unless an explicit manifest flag overrides it).

3. **`T26-01` / `T26-03` (HIGH/MEDIUM — Clean `FlowState` Transitions after OOT, `treegov/core/_session_interventions.py`, `treegov/core/_session_validation.py`):**
   - Whenever `_commit_structural_edit`, `undo_last_intervention`, `redo_last_intervention`, `unprune`, `prune`, or `auto_prune` invalidates `oot_report=None` while in `FlowState.OOT_EVALUATED`, transition cleanly to `FlowState.OOT_LOADED` when `_X_oot`/`_y_oot` caches remain present (or `FlowState.TRAINED` otherwise) so `OOT_EVALUATED` never coexists with `oot_report=None`.
   - Allow `prune`, `auto_prune`, `get_prune_sequence`, and `evaluate_oos` from `{FlowState.TRAINED, FlowState.OOT_LOADED, FlowState.OOT_EVALUATED}` (matching `unprune` and manual interventions).

4. **`T1-01` / `T22-01` / `T22-02` (HIGH — Boolean & `DEC-83` Normalized `int`/`str` Parity in SQL/Python, `treegov/core/exporters.py`):**
   - Handle native `bool` and `numpy.bool_` explicitly in `_sql_value` (`TRUE`/`FALSE`, matching ANSI SQL and SQLite `1`/`0` boolean evaluation) and `_python_literal` (`True`/`False`) rather than serializing them as `'True'`/`'False'`.
   - For categorical predictors whose imputation mode is `str` or whose split branches are string-typed under `DEC-83 OP-2`, coerce non-null values via `val = str(val)` in `export_to_python` (for both imputed and raw surrogate variables) and `COALESCE(CAST("col" AS TEXT), ...)` / `CAST("col" AS TEXT)` in SQL so `1` (`int`) and `"1"` (`str`) route identically across internal scoring, Python, and SQLite.

5. **`T24-01` / `T1-02` / `T1-03` (HIGH/MEDIUM — Subtree `sql_assign` `WHERE` Guard & `sql_select` Exact Parity, `treegov/core/exporters.py`):**
   - In `export_to_sql_assign`, when `node_id` specifies a non-root subtree or leaf, append an explicit `WHERE <root_to_node_path>` clause (using `_path_from_root` / `_sql_step_predicate`) so `UPDATE` modifies only rows routed to that subtree and never overwrites unrelated rows.
   - In `export_to_sql_select`, achieve exact parity with `export_to_sql_assign` (including `unseen_policy="majority"` for numeric `NULL`s and surrogate unseen-category fallthroughs) by expressing selection via the exact leaf-assignment `CASE` predicate (`WHERE (<node_case>) IN (...)` / `= <lid>`) when `unseen_policy == "majority"` or surrogates are active.

6. **`T1-04` / `T24-05` / `T24-06` (MEDIUM — `export_to_decision` Bayes Class & Full IEEE-754 Precision, `treegov/core/exporters.py`):**
   - Derive `THEN Predicted = ...` in `export_to_decision` from `leaf.predicted_class_index` (when not `None`, falling back to `predict_node_class(leaf.pd_final, model.cost_matrix)` and then `argmax`).
   - Replace `:g` 6-significant-digit formatting in `_format_rule_condition` and the `Imputation (train-fitted)` header with exact `repr(float(val))` for full IEEE-754 round-trip precision.

7. **`T9-01` / `T9-02` / `T9-03` (MEDIUM/LOW — Comment/CSV Newline Injection & SQL UTF-8 Surrogates, `treegov/gui/rules_panel.py`, `treegov/gui/export_utils.py`, `treegov/core/exporters.py`):**
   - In `RulesExportPackager._audit_lines`, sanitize ASCII control characters `[\x00-\x1f\x7f]` (including `\r`, `\n`) to spaces before prefixing `-- ` / `# ` / `// `, preventing uncommented injected lines in exported `.sql`/`.py`/`.txt` files.
   - In `export_utils._render_delimited`, sanitize `\r`/`\n` in the `# Governance:` header line so it stays strictly one physical line, and escape internal `\t`/`\r`/`\n` in `.tsv` cells using `_escape_tsv_delimiters`.
   - In `exporters.py` (`_sanitize_comment`, `_sql_string`, `_sql_ident`), strip lone UTF-16 surrogates `[\ud800-\udfff]` so all SQL outputs encode cleanly in strict UTF-8.

8. **`T6-03` / `T6-04` (MEDIUM — Streaming Latin-1 Fallback & 0-Row `.xlsx`/`.feather` Schema, `treegov/core/_io_tabular.py`):**
   - In `iter_tabular_chunks`, wrap `pd.read_csv(..., chunksize=...)` construction inside the UTF-8 -> `latin-1` retry block and pre-verify UTF-8 decodability before yielding chunks so `latin-1` files with non-UTF-8 bytes past 64 KB stream cleanly without `UnicodeDecodeError`.
   - When `.xlsx` or `.feather` has `0` rows, yield 1 empty chunk `full_df.iloc[0:0].copy()` preserving column schema so `score_batch_to_csv` writes a valid header/schema instead of a 0-byte CSV / 0-column Parquet.

9. **`T20-04` / `T20-10` (HIGH/LOW — `.tgproj` Tree-Count Cap & Deep JSON `RecursionError`, `treegov/core/project_io.py`):**
   - Enforce `MAX_TGPROJ_TREES = 200` in `validate_project_manifest` (raising `ValueError` if exceeded) and catch `(json.JSONDecodeError, RecursionError)` in `load_project` converting both to `ValueError`.

10. **`T22-05` / `T20-08` (MEDIUM — `±inf` Symmetry in `TrainOnlyImputer.fit` & PII-Safe `DEBUG` Logging, `treegov/core/imputation.py`):**
    - Reject `±inf` in `TrainOnlyImputer.fit` for **all** numeric-dtype columns (including `PredictorType.NOMINAL`), matching `transform()`.
    - Remove the literal category value `%r` from the `DEBUG` log line in `transform()` (logging only column name and imputed count).

**References.** `treegov/gui/session_coordinator.py`; `treegov/core/session_state.py`; `treegov/core/_session_interventions.py`; `treegov/core/_session_validation.py`; `treegov/core/exporters.py`; `treegov/gui/rules_panel.py`; `treegov/gui/export_utils.py`; `treegov/core/_io_tabular.py`; `treegov/core/project_io.py`; `treegov/core/imputation.py`; `tests/test_pre_v1_final_dec93b.py`.

*(Updated on 31/12/2026 to add §53.2 — Amendment `DEC-93` Block B (`DEC-93B`, `fix/pre-v1-final-dec93`: closure of verified persistence SHA-256, `FlowState` post-OOT transitions, exporter parity & sanitization, tabular IO, `.tgproj` DoS caps, and imputation symmetry/privacy findings).)*

### 53.3 Block C (`DEC-93C`): GUI Correctness, `GainsCharts` OOS/Multiclass Parity, WCAG 2.1 AA Contrast, Multi-Tree Isolation, `QThread` Shutdown Safety, `i18n` Alignment & Hermetic Test Isolation

**Date:** 31/12/2026 (`fix/pre-v1-final-dec93`, **zero new dependencies**, **zero `numpy`/`pandas`/`scipy` in GUI L0/L2/L3**, **zero `treegov.core` outside `gui/__init__.py`, `gui/app.py`, `gui/session_coordinator.py`**, **shell line budgets preserved**, **exact `EN == ES` i18n parity**, **47 SVG icons**, **0 production `assert`**).

**Context.** Block C (`DEC-93C`) closes the remaining verified GUI, accessibility, concurrency, localization, and test-isolation findings from the 30-topic pre-v1.0.0 Kimi audit across analytical views, interactive dialogs, multi-tree workspace management, `QThread` lifecycle, WCAG 2.1 AA contrast, `i18n` column-prefix parity, and hermetic `pytest` execution.

**Decisions (`DEC-93C`).**

1. **`T16-01` / `T16-03` (CRITICAL/HIGH — `GainsCharts` Model-PD Ordering & Multiclass KPI Parity, `treegov/gui/gains_risks_panel.py`, `treegov/gui/gains_charts.py`):**
   - In `_dto_to_charts_payload`, sort segments for discrimination curves (`cumulative`, `ks`, `roc`) by model-predicted `pd` descending (with deterministic `node_id` tie-break) rather than observed `bad_rate`, eliminating outcome-sorted hindsight bias on Testing/OOT partitions.
   - When authoritative backend metrics (`gini`, `auc`, `ks`) are supplied on the DTO (including weighted binary and multiclass Hand & Till $K \ge 3$), display those exact authoritative values on the `GainsCharts` KPI strip so `GainsCharts`, `Validation & Stability`, and `SummaryPanel` match 1:1.

2. **`T17-01` / `T25-01` (CRITICAL/HIGH — Atomic Selection Replacement for `Ctrl+Shift+R` `TerminalRuleDialog`, `treegov/gui/selection_controller.py`, `treegov/gui/_shell_wiring.py`):**
   - Add atomic `SelectionController.set_selection(node_ids: Sequence[int]) -> tuple[int, ...]` that clears and replaces the selection in a single step, emitting `selection_changed` at most once.
   - Update `open_select_terminal_rule_dialog` to call `tc.selection.set_selection(matched_ids)` instead of the non-existent `clear_selection()` method.

3. **`T17-03` / `T25-04` (HIGH — Preserve `node_ids` Filter on `DataViewer` Pagination, `treegov/gui/_shell_wiring.py`, `treegov/gui/data_viewer.py`):**
   - In `_on_data_page`, read the active `node_ids` and `active_sample` from `ws.data_viewer` and forward them to `coord.get_data_page(node_ids=..., sample=..., offset=offset, limit=limit)` so navigating to page 2+ preserves the inspected node filter.

4. **`T17-02` / `T17-04` (HIGH/MEDIUM — Transactional `AdvancedOptionsDialog` & Strict Costs/Priors Validation, `treegov/gui/session_coordinator.py`, `treegov/gui/_shell_wiring.py`, `treegov/gui/_advanced_tabs.py`):**
   - Stage reconfiguration/retraining in `run_wizard_pipeline` (snapshotting and restoring the prior `Session` on failure) so a backend `ValueError` never destroys an existing `TRAINED` model.
   - Return `bool` (`True` on success, `False` on error) from `apply_wizard_spec` and propagate it in `open_advanced_options_dialog`.
   - Tighten `PriorsTab.is_valid()` sum tolerance to `1e-9` (matching `fix_spec`) and require at least one strictly positive off-diagonal cost (`> 0`) in `CostsTab.is_valid()`.

5. **`T8-01` / `T8-02` / `T8-03` / `T15-02` (HIGH/MEDIUM — Multi-Tree Isolation for `ManualOverrideDialog`, Per-Tree `QUndoStack` & Sample Fallback, `treegov/gui/manual_override_dialog.py`, `treegov/gui/_shell_mrm_wiring.py`, `treegov/gui/_shell_interactive_wiring.py`, `treegov/gui/workbench_shell.py`, `treegov/gui/session_coordinator.py`):**
   - Add `ManualOverrideDialog.set_tree_context(tree_id: str | None)` to atomically refresh `_tree_id`, `_stamp`, window title, and rows; sync an existing dialog to active `tid` in `open_manual_override_dialog`, and refresh it in `refresh_after_edit` only when `open_dlg._tree_id == tid`.
   - Push structural edits and tree renames onto `shell._stack_for_tree(tid)` rather than the active tree's stack, and clear the target tree's `QUndoStack` when retrained via `run_wizard_pipeline`.
   - In `SessionCoordinator.select_active_tree`, automatically fall back `_active_sample` to `"Training"` if the newly selected tree lacks `has_oos` (when `"Testing"`) or lacks `has_oot` (when `"OOT"`).

6. **`T20-01` / `T20-07` / `T20-09` (HIGH/MEDIUM — `UnivariateDialog` `QThread` Shutdown Safety, Fail-Closed Stamps & OOS Error Logging, `treegov/gui/univariate_dialog.py`, `treegov/gui/manual_override_dialog.py`, `treegov/gui/batch_scoring_dialog.py`, `treegov/gui/_shell_wiring.py`):**
   - In `UnivariateDialog._stop_screening_worker`, inspect the boolean return of `thread.wait(timeout_ms)`: call `thread.deleteLater()` immediately only if `True`; otherwise detach parent (`thread.setParent(None)`) and connect `thread.finished.connect(thread.deleteLater)` to prevent native Qt `0xC0000409` termination on close.
   - In `ManualOverrideDialog` and `BatchScoringDialog`, set `_context_unresolved = True` and disable execution actions when `get_governance_stamp` fails instead of fabricating a `BANKING` stamp with an empty fingerprint.
   - In `apply_wizard_spec`, log `logger.warning(..., exc_info=True)` and show a status-bar warning instead of `pass` if `evaluate_oos` raises.

7. **`T28-01` / `T28-02` / `T28-03` / `T28-04` (CRITICAL/HIGH — WCAG 2.1 AA Contrast & Focus Visibility, `treegov/gui/node_item.py`, `treegov/gui/resources/styles.qss`, `treegov/gui/validation_step.py`):**
   - Select node-header foreground ink dynamically via `theme.contrast_ratio` (choosing `"#FFFFFF"` vs. `"#0F1722"` / `"#182230"` — whichever maximizes contrast against the resolved header fill) so every `BANKING` (Blue/Green/Amber/Red) and `RESEARCH` header achieves `>= 4.5:1` in both Light and Dark themes.
   - Add explicit `QTableView::item:selected:hover, QTableWidget::item:selected:hover` rules and visible `2px solid $FOCUS_RING` focus border on `QPushButton[subTab="true"]:focus` in `styles.qss`.
   - Set `self._bar_split.setTextVisible(False)` in `ValidationStep` where `_lbl_pct` already displays the split percentage adjacent to the bar.

8. **`T27-01` / `T27-02` (HIGH/MEDIUM — `i18n` Exported Column Prefixes & Tri-State 2×2 Labels, `treegov/gui/i18n.py`, `treegov/gui/gains_risks_panel.py`, `treegov/gui/export_utils.py`):**
   - Align `term_research_uni_exp_col_pd`, `term_custom_uni_exp_col_pd`, `term_research_uni_exp_col_logit`, and `term_custom_uni_exp_col_logit` (EN & ES) with the actual exported column prefixes `pd` and `logit_pd` while keeping neutral non-banking wording.
   - Replace hardcoded `tr("term_research_no_event")` / `tr("term_research_event")` in `gains_risks_panel.py` and `export_utils.py` with `tr_term("no_event", mode)` / `tr_term("event", mode)`.

9. **`T29-01` / `T29-02` / `T29-09` (CRITICAL/HIGH — Hermetic Test Isolation, `treegov/gui/app.py`, `tests/conftest.py`):**
   - Support optional `TREEGOV_LOG_DIR` environment variable in `treegov/gui/app.py` (defaulting to `"logs"`).
   - Add `tests/conftest.py` with an `autouse=True` fixture that redirects `TREEGOV_LOG_DIR` to `tmp_path / "logs"`, isolates `QSettings` to `IniFormat` under `tmp_path / "settings.ini"` (preventing any read/write to `HKCU\Software\TreeGov\TreeGovV2`), and saves/restores `treegov.gui.i18n.get_language()` around every test.

**References.** `treegov/gui/gains_risks_panel.py`; `treegov/gui/gains_charts.py`; `treegov/gui/selection_controller.py`; `treegov/gui/_shell_wiring.py`; `treegov/gui/session_coordinator.py`; `treegov/gui/_advanced_tabs.py`; `treegov/gui/manual_override_dialog.py`; `treegov/gui/_shell_mrm_wiring.py`; `treegov/gui/_shell_interactive_wiring.py`; `treegov/gui/workbench_shell.py`; `treegov/gui/univariate_dialog.py`; `treegov/gui/batch_scoring_dialog.py`; `treegov/gui/node_item.py`; `treegov/gui/resources/styles.qss`; `treegov/gui/validation_step.py`; `treegov/gui/i18n.py`; `treegov/gui/export_utils.py`; `treegov/gui/app.py`; `tests/conftest.py`; `tests/test_pre_v1_final_dec93c.py`.

*(Updated on 31/12/2026 to add §53.3 — Amendment `DEC-93` Block C (`DEC-93C`, `fix/pre-v1-final-dec93`: closure of verified GUI correctness, `GainsCharts` OOS/multiclass parity, WCAG 2.1 AA contrast, multi-tree isolation, `QThread` shutdown safety, `i18n` column-prefix alignment, and hermetic test isolation).)*

### 53.4 Block D (`DEC-93D`): Release `v1.0.0rc15` Preparation, Legal & Packaging Sign-Off, Bilingual User Manual Consistency & Full Suite Verification

**Date:** 31/12/2026 (`fix/pre-v1-final-dec93`, release candidate target **`1.0.0rc15`** with `Development Status :: 4 - Beta` preserved; **zero new dependencies**, **zero `.exe`/PyInstaller mentions**, **zero unbuilt future algorithm names**, **strict RAE 2010** in Spanish docs, **UTF-8 without BOM & LF-only**).

**Context.** Block D (`DEC-93D`) completes the final release-preparation, legal/packaging sign-off, bilingual user-manual consistency (DeepSeek Session 1), technical documentation sync, and full-suite verification tasks for `v1.0.0rc15` (`T30-01`, `T30-02`, `T30-04`, `T30-05`).

**Decisions (`DEC-93D`).**

1. **`T30-01` / `T30-02` (Legal & Packaging Sign-Off — `NOTICE.md`, `pyproject.toml`, `treegov/__init__.py`, `tests/test_packaging.py`):**
   - Rewrite `NOTICE.md` cleanly with explicit `Copyright 2026 Marco Rengel` and Apache License, Version 2.0 notice; remove the pre-release production prohibition and paused-contributions notice; align the institutional governance clause with `README.md` (white-box analytical workbench designed to align with SR 11-7 / OCC 2011-12, BCBS CRE 32.4, EBA/GL/2017/16, and IFRS 9, with regulated production deployment governed by each institution's independent MRM validation framework); and explicitly attest that all 47 duotone SVG icons and brand assets are original works authored for TreeGov under Apache-2.0 with zero third-party icon-pack dependency.
   - Set `version = "1.0.0rc15"` in `pyproject.toml` and `__version__ = "1.0.0rc15"` in `treegov/__init__.py`, keeping `Development Status :: 4 - Beta`.
   - Set `license-files = ["LICENSE", "NOTICE.md"]` in `pyproject.toml` so Apache-2.0 §4(d) `NOTICE.md` is bundled inside `*.dist-info/licenses/`, and add a regression assertion in `tests/test_packaging.py`.

2. **Bilingual User Manual Consistency (DeepSeek Session 1 — `docs/user_manual.md`, `docs/user_manual.es.md`, and synced `treegov/gui/resources/manual/user_manual*.md`):**
   - Align every menu item and `File > Export` submenu label in §12 and body prose against `treegov/gui/i18n.py` (EN & ES).
   - Document `RESEARCH`-mode dynamic menu/button labels (`Batch Scoring` -> `Batch Prediction`, `Champion-Challenger Comparison` -> `Model Comparison`, `View Audit Trail` -> `Edit History (Manual Edits)`) and the automatic non-regulatory `CUSTOM` audit label emitted when custom parameters are supplied via the Python API or external artifacts.
   - Standardize stability thresholds across both manuals: PSI/CSI `< 0.10` (`STABLE`), `0.10 <= PSI < 0.25` (`MODERATE`), `>= 0.25` (`UNSTABLE`); Gini Drop formula for $X \in \{\text{OOS}, \text{OOT}\}$, thresholds `> 0.20` (`WARNING`), `> 0.40` (`CRITICAL`), and `UNDETERMINED`.
   - Cite `Heeringa, West & Berglund (2010)` (weighted/Kish variance) and `Chan, Golub & LeVeque (1983)` (numerically stable variance) in the manual body; clarify the Fisher (1925) DOI as the 1992 Springer reprint (*Breakthroughs in Statistics*); add a concise Hamilton–Hare largest-remainder apportionment attribution where integer rounding is discussed; and verify the `Agresti (2013)` section reference.
   - Clarify interval binning (`2` to `100` intervals/bins, up to `99` cuts, default `10` bins) and bump version metadata to `v1.0.0rc15` (`Release Candidate — v1.0.0rc15`) while preserving exact `15 == 15` H2 parity and strict RAE 2010 orthotypography.

3. **`T30-04` / `T30-05` (Documentation & Release Metadata Sync — `docs/api.md`, `docs/security_audit.md`, `README.md`, `README.es.md`, `AGENTS.md`, `CHANGELOG.md`, `docs/audit_log.md`):**
   - Update `docs/api.md` to `v1.0.0rc15` and `DEC-82..93`, fix the malformed parenthetical near line 887, translate the Spanish paragraph near lines 837–848 to clean English, and replace the stale Bootstrap Icons v1.11.3 claim with original Apache-2.0 duotone SVGs.
   - Update `docs/security_audit.md` to `v1.0.0rc15` and document `DEC-93` security hardening (`.tgproj` SHA-256 verification with fail-closed inspection fallback, `MAX_TGPROJ_TREES = 200`, `RecursionError` guard, `challenger_params` allowlist, lone UTF-16 surrogate rejection, and TSV/SQL control-character sanitization).
   - Sync `README.md`, `README.es.md`, `AGENTS.md`, `CHANGELOG.md`, and `docs/audit_log.md` to `v1.0.0rc15` and the exact live passed test count (`1,073/1,073` across `56` suites), keeping 100% absolute GitHub/raw URLs (`0` relative links) and passing `scripts/update_readme_date.py --check`.
   - Complete `T19-02` consumer propagation by forwarding `train_frac` (and partition metadata) to `TreeBuilder` inside `_session_scoring.py` (`compare_champion_challenger`) and `_session_univariate.py` (`_build_univariate_builder`), and align deterministic baseline test oracles (`test_uci_integration.py`, `test_mcp_tier_a.py`, `test_tier_a_extensions.py`, `test_phase9_2_frontend.py`, `test_phase9_4_frontend.py`) with `DEC-93A/C` contracts.

**References.** `NOTICE.md`; `pyproject.toml`; `treegov/__init__.py`; `tests/test_packaging.py`; `docs/user_manual.md`; `docs/user_manual.es.md`; `treegov/gui/resources/manual/user_manual.md`; `treegov/gui/resources/manual/user_manual.es.md`; `docs/api.md`; `docs/security_audit.md`; `README.md`; `README.es.md`; `AGENTS.md`; `CHANGELOG.md`; `docs/audit_log.md`.

*(Updated on 31/12/2026 to add §53.4 — Amendment `DEC-93` Block D (`DEC-93D`, `fix/pre-v1-final-dec93`: release `v1.0.0rc15` preparation, legal/packaging sign-off, bilingual user manual consistency, technical docs sync, and full suite verification).)*
