# Phase 3 failed

Terminal signal: `phase_3_failed`

The Phase 3 gauntlet ended after three abandoned candidate cycles. The reports below are ordered chronologically: archived `attempt_1`, archived `attempt_2`, then the final/current attempt. No candidate advances to Phase 4.

## Attempt 1 (`attempt_1/phase3_critique/phase3_critique_output.json`)

**Verdict:** `abandon`

**verdict_rationale (verbatim):**

> Hard floor: gap_closure_reject_check.entries[0].reject_lessons_evaluated[0] matches the quoted confirmatory-diagnostic failure, and entries[0].reject_lessons_evaluated[2] shows that stage localization is circularly defined by E/D/W rather than identified; recipe_application_check.entries[0].verdict is bypassed. Independently, entries[1].reject_lessons_evaluated[4] shows the 20-parent CS cannot ever certify q<0.10, while paper_pointed_threat.subsumption_argument finds only an abstract-level incremental distinction and the collision/full-text failures cannot support novelty. The strongest-fixed tie rule avoids expanded-outcome selection leakage but does not create a unique strongest arm, reuse of held-out Y for sequential stopping compromises the claimed held-out role, the 1440-branch campaign requires new authorization, and the negative control does not falsify the proposed stage mechanism; no reviewer-defensible primary method contribution remains without redesign.

### Triggering checks

- `gap_closure_reject_check`: **triggered** for both gap entries.
  - Gap 1 matches the confirmatory-diagnostic Reject lesson: the pilot already contains the near-zero virtual-best/strongest-fixed oracle gap, while the E/D/W ledger mostly renames its conjuncts and predicts the same result.
  - Gap 1 also matches the circular-definition Reject lesson: the claimed first-breakpoint localization is defined by the ordered E/D/W predicates rather than causally identified; D additionally depends on a development-derived DTW threshold.
  - Gap 1 matches the small-sample/scope and engineering-assembly Reject lesson: three tasks with 20 parents each do not support the broad frozen-library framing, and the 1,440-branch campaign is an unapproved expansion without a specified isolating contrast.
  - Gap 2 again matches the confirmatory-diagnostic Reject lesson: adding a Bernoulli confidence sequence to the observed oracle gap is standard uncertainty quantification, not a new controlled diagnostic.
  - Gap 2 matches the small-sample/scope Reject lesson on its own arithmetic: even with 0 successes in 20 parents, the stated upper confidence bound is approximately 0.265, so it cannot certify `q < 0.10`; approximately 65 all-zero parents are required.
- `recipe_application_check`: **bypassed** for both gap entries. Neither independently varies nor blocks one named confound. The first categorizes observations through E/D/W; the second varies sample size and adds an underpowered confidence sequence.
- `paper_pointed_threat`: `arxiv:2407.17515` is the most specific threat. At the available evidence level it already establishes that superficially diverse bounded QD archives can contain redundant policies and generalize poorly. The candidate's E/D/W ledger and virtual-best marginal-win event remain only an abstract-level incremental distinction; unavailable full text and an empty collision result from only three of four connectors further weaken novelty support.
- `falsification_structure_check`: **deficient**. The unpaired-product control uses held-out `Y`, but `Y = max_c E_tpc D_tpc W_tpc` is analytically defined from `W`; worse Brier loss tests checkpoint dependence or calibration, not the proposed stage mechanism. One held-out split also cannot test interval coverage.
- Additional rationale-level blockers: the strongest-fixed tie rule does not identify a unique strongest arm; reusing held-out `Y` for sequential stopping compromises the held-out role; the 1,440-branch workload needs new authorization.

There were no supplied coherence blocking findings to disposition in this attempt.

## Attempt 2 (`attempt_2/phase3_critique/phase3_critique_output.json`)

**Verdict:** `abandon`

**verdict_rationale (verbatim):**

> Although gap_closure_reject_check is clear, recipe_application_check.entries[0].verdict is applied, and falsification_structure_check is sound, all three executed blocking findings are upheld: the targeted-twin producer is missing, the sham swept-volume dependency is circular or undefined, and a_pc has no deterministic producer. The workload arithmetic itself is correct for the written single-pass design—120 parents × 2 targeted/sham × 3 tasks × 8 candidates × 2 twin members = 11,520, plus 2,880 one-per-parent-candidate nominal executions = 14,400—but those counts do not make the workload generatable; three twin repeats would require 34,560 twin-member executions, for 37,440 total if the 2,880 nominal affinity runs are reused, or 43,200 total if nominal runs are also repeated three times. Repairing the three producer defects would redesign what the mechanism is, so the blocking-obstacle rule requires abandon rather than a tactical revision; novelty confidence is additionally degraded because collision_hits is empty and lit_table contains only six papers.

### Triggering checks and upheld blockers

- `blocking_findings_disposition`: **all three upheld**.
  - **Targeted-twin producer missing:** the three existing C3G tasks are not shown to admit an outcome-blind producer for A/B-mutually-exclusive affordance twins. Steps 3–4 provide no executable availability predicate, bidirectional edit operator, or candidate-independent nominal-failure certificate, so 120 accepted pairs per task have no written producer and require new task-specific artifacts.
  - **Sham swept-volume dependency circular or undefined:** the sham-pair rule consumes “all task-relevant swept volumes” before any producer defines them. Under the candidate-trace reading, Step 5 precedes the 2,880 Step-6 nominal traces and is circular/candidate-aware; under the task-envelope reading, no step produces the envelope.
  - **No deterministic producer for `a_pc`:** raster resolution, A/B region representation, use threshold, precedence, and tie handling are absent. A legal equal-overlap trace can map to `+1`, `-1`, or `0`; defining those choices changes the conditioned estimand population and requires a new classifier.
- The stated single-pass workload arithmetic is internally correct but does not establish that the workload can be generated. Three twin repeats would require 34,560 twin-member executions and 37,440 total executions if nominal affinity runs are reused, or 43,200 if nominal runs are also repeated.
- Novelty confidence is degraded because `collision_hits` is empty and the literature table contains only six papers, even though `paper_pointed_threat` reports `no_threat_found`.

The Reject-lesson check was clear, the C01 recipe was applied, the anti-pattern check found no matching composition, and the falsification structure was sound; the three upheld executed blockers independently force redesign and abandonment.

## Final/current attempt (`phase3_critique/phase3_critique_output.json`)

**Verdict:** `abandon`

**verdict_rationale (verbatim):**

> Although recipe_application_check.entries[0].verdict is applied and the C02 Reject lessons are clear, every supplied executed blocking finding is upheld. In particular, C3G-IFACE shows that the required eight-policy proposal field has no producer, C3G-GRIPPER and RHO-ZERO invalidate the signed intervention geometry, and RECONSTRUCTION plus PRODUCER contradict claimed existing artifacts; these require redesigning what the mechanism is, so the blocking-obstacle rule mandates abandon rather than revision.

### Triggering checks and upheld blockers

- `blocking_findings_disposition`: **all eight supplied findings upheld**.
  - **C3G-IFACE:** the actual `K=8` B2 arms are not eight interchangeable frozen candidates with a uniform no-`env.step` proposal interface. The required eight-policy residual proposal field is undefined.
  - **C3G-GRIPPER:** componentwise median plus shared-scalar residual reversal leaves the registered discrete gripper-action image. The executed legal input yields gripper values `+0.1875` and `-0.1875`, outside `{-1, 0, +1}`.
  - **RHO-ZERO:** a legal bounded proposal can force the largest symmetric feasible scalar to `rho=0`, making `P=Z=N` and erasing the load-bearing signed directional contrast.
  - **RECONSTRUCTION:** existing `trajectory.npz` is insufficient to reconstruct the executed proposal formula. Its logged state is post-action and it omits the pre-action observations and policy state required by Step 7.
  - **CLOSED-LOOP-ESTIMAND:** because P/Z/N query their own diverged states, they implement different closed-loop policies rather than reversing one common candidate residual direction at equal feasible magnitude. This is an estimand mismatch.
  - **BUDGET:** 6,912 counts only terminal rollouts. Required per-step Base-provider queries add `10,368H` calls across online execution and reconstruction, with no throughput basis showing compatibility with the locked 30-GPU-day budget.
  - **PRODUCER:** the claimed existing parent generator cannot materialize 24 fresh parents for each of three tasks. The actual producer hard-gates six parents, and the formal runner hard-gates the corresponding 144-coordinate workload.
  - **POWER:** 24 parents per task has no prospective power review for the parent-cluster lower-bound-above-zero kill switch: no MDE, parent-level variance assumption, or power target is supplied, and within-parent repetitions cannot repair the missing cluster-level justification.

The Reject-lesson check was clear, the C02 recipe was applied, the anti-pattern check found no matching composition, no paper-pointed threat was retrieved, and the falsification structure was sound. The eight upheld executed blockers nevertheless require mechanism-level redesign and force abandonment.

## User-side options

This direction has reached the Phase 3 terminal state. Choose one of the supported next actions:

1. **Drop direction** — stop work on this research direction.
2. **Change framing** — reformulate the bottleneck or contribution framing before generating another candidate.
3. **Re-run with a different direction** — start a new IdeaSpark run from a materially different research direction.

No fourth candidate is proposed in this terminal report.
