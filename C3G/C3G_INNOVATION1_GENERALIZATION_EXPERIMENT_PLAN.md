# C3G Innovation 1 — Class-Conditional Generator Generalization Experiment Plan

**Plan date:** 2026-08-07  
**Status:** `G3_C_V2_PASS_G3_D_PREFLIGHT_NEXT`  
**Scope:** simulation-only, CPU-only, frozen π0.5 provider, no world model, no online RL.

## 1. Scientific claim to test

**Current execution addendum (2026-08-07):** G3-A Task3 is terminal negative after 30
parents/60 Base branches with zero stable successes; CONTACT_ORDER source reconciliation
(Task4/Task5) and held-out split (Task6/Task7) independently passed; G3-C V2 passed
outcome-blind compiler/runtime witness audit with `K=9 → K_eff=7` per task and no
Candidate/provider/target-outcome access. Use `C3G_INNOVATION1_FOLLOWUP_EXPERIMENTS_V3.md`
for the current G3-D/G3-E execution specification.

> A Generator compiled from a frozen source library transfers zero-shot to a fully
> held-out target task within one pre-registered, mechanism-defined task class.

The claim is deliberately narrower than “generalizes across LIBERO” or “learns a
universal recovery policy.” A class is defined before target outcomes are opened by
the shared mechanism/interface: contact topology, recovery mechanism, object-target
relation, action geometry, and observation/action interface.

Recommended first class: `CONTACT_ORDER` / object-centric pick-and-place with the
same contact-then-close control interface. `DEPTH_OFFSET`, `WRIST_ORIENTATION_OFFSET`,
`LATERAL_OFFSET`, and `SIDE_CONTACT` remain unsupported until a source library exists.

## 2. Current evidence and hard boundaries

- BT0: one source task only; generalized class count is zero.
- G2 registry: `CONTACT_ORDER`, `SOURCE_SUPPORT_CHANGE`, and `GOAL_SUPPORT_CHANGE`
  are provisional one-source classes; no class is generalized.
- BT1-S1 attempt 4: environment smoke passed; one simulator reset and one provider
  fixed probe passed; no target outcome was read.
- G3 source expansion protocol and independent validation are already complete;
  the next execution is Base-only source collection, not Candidate evaluation.
- B3 formal and OETA remain separately blocked/closed; they are not prerequisites
  for this Innovation-1 pilot and must not be started by this plan.

## 3. Ordered experiment stages

### G3-A — Source-library Base expansion

Run the already-frozen G3 Task3 Base-only protocol using its fresh V2 root.

- Maximum: 30 registered rows, two repeats per parent.
- Stop rule: stop after two stable successes, preserving all attempted rows.
- Read: Base trajectory, observation, closure/contact evidence, provider identity.
- Forbidden: Candidate execution, target outcome fields, automatic retry, protocol edits.

Then complete the frozen G3 Task4/Task5 source-support checks and independent
validation. This stage only establishes whether a second independent successful
source task exists.

**Gate G3:** at least two distinct successful source tasks with exact restore,
repeat-stable Base behavior, and valid source-only hashes. If it fails, close the
zero-shot semantic-generalization claim and report only the one-source engineering
library result.

### G3-B — Class and held-out split freeze

Before any target outcome is read:

1. Freeze one class definition and its inclusion/exclusion rules.
2. Freeze source task IDs and a disjoint held-out target task set.
3. Freeze candidate order, K=8 mapping, action/controller limits, repeat seeds,
   and all source/target manifests.
4. Validate that target trajectories and success labels are absent from the source
   library. Target demonstrations, if later used, create a separate k-shot condition.

**Gate Split:** source count ≥2, held-out target count ≥1, no ID/family/hash overlap,
and independent validator pass.

### G3-C — Outcome-blind executable Generator audit

For every source and held-out target task, compile the same Generator through the
role-based EQCRG V2 path and record:

- semantic token → value producer → controller consumer → runtime witness;
- nominal K and realized K_eff;
- action-prefix, state, contact/event hashes;
- unsupported fields and explicit abstention;
- exact duplicate quotient before formal registration.

No terminal outcome is used for compilation, filtering, ranking, or K expansion.

**Gate Compiler:** all registered operators have consumers and runtime witnesses;
no unsupported operator is silently retained; target compilation succeeds without
target outcome access.

### G3-D — Minimal zero-shot falsification pilot

Use the smallest balanced pilot compatible with the existing K=8 convention:

`3 tasks × 2 parents/task × 8 arms × 3 repeats = 144 branches`

The 3 tasks should be two source tasks plus one fully held-out target task. If more
than one target task is available, rotate the held-out task across preregistered
folds rather than changing the protocol after outcomes.

Compare, under equal branch budget:

1. Base frozen π0.5 continuation;
2. frozen source-template Generator;
3. geometry-only EQCRG control;
4. shuffled/blind source-library negative control;
5. abstain/fallback-to-Base policy;
6. Oracle@K upper bound (analysis-only, never a deployable method).

Selection is frozen before execution. Candidate outcomes are read only after the
selection map and branch order are locked.

Primary metrics are task-paired Rescue/Harm relative to Base, coverage/abstention,
realized K_eff, semantic witness rate, ranking stability, and exact paired tests.
Repeats are stability evidence, never independent samples.

### G3-E — Confirmatory held-out generalization (conditional)

Run only if the pilot passes the zero-shot gate and a power audit confirms the
planned target count. Expand to multiple held-out tasks and report task-level,
family-level, and worst-group results. Keep source library, Generator hash,
candidate order, thresholds, and analysis code frozen. Do not enlarge the workload
automatically after a negative result.

## 4. Falsification and route decisions

Declare `INNOVATION1_ZERO_SHOT_GENERALIZATION_SUPPORTED` only if all are true:

- source-template improves held-out target success over Base;
- source-template beats equal-budget geometry-only on the same held-out tasks;
- shuffled/blind control does not reproduce the gain;
- Harm is not materially increased and abstention is not near-total;
- the direction is consistent across at least two held-out tasks or preregistered
  held-out folds;
- realized K_eff and runtime witness rates satisfy the frozen contract.

Otherwise publish the negative route:

`INNOVATION1_SEMANTIC_TRANSFER_NOT_SUPPORTED`

and downgrade the contribution to `BOUNDED_GEOMETRY_BASED_BASIN_STEERING` if the
geometry-only control still helps. No fourth Selector/Generator search is allowed
on the same outcomes.

## 5. Immediate next small task

`G3_TASK3_BASE_COLLECTION_V2` is the next runnable task. It is already protocol-
validated and authorized once, but has not produced a completion artifact. Execute
it in its fresh V2 output root, then independently validate before touching G3 Task4,
Task5, split freezing, or any Candidate pilot.
