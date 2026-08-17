# C3G Innovation 1 — Follow-up Experiment Program V2

**Plan date:** 2026-08-07  
**Status:** `SUPERSEDED_BY_V3_G3_A_TASK3_NEGATIVE_RECONCILED_G3_B_PASS_G3_C_V2_PASS`  
**Scope:** simulation-only, CPU-only, frozen provider, no world model, no online RL.

## Material Passport

- Origin Skill: `academic-research-suite / experiment-agent`
- Origin Mode: `plan`
- Origin Date: `2026-08-07T20:20:00+08:00`
- Verification Status: `UNVERIFIED_PLAN_BASED_ON_LOCAL_ARTIFACTS`
- Version Label: `code_plan_v2`

> 2026-08-07 update: this V2 plan captured the live Task3 V5 state before its
> terminal artifact. It is retained unchanged as historical planning evidence.
> The current executable route is [C3G_INNOVATION1_FOLLOWUP_EXPERIMENTS_V3.md](C3G_INNOVATION1_FOLLOWUP_EXPERIMENTS_V3.md):
> Task3 exhausted 30 parents with zero stable successes; Task4/Task5 source-only
> reconciliation and Task6/Task7 CONTACT_ORDER split passed; G3-C V2 passed
> outcome-blind audit; G3-D pilot preflight is next. No held-out outcome is read.

## 1. Current evidence lock

- BT1-S1 display-probe repair attempt 4 passed. It established one canonical
  simulator reset, 10 environment steps, one provider request, exact provider
  identity/fixed-probe hashes, and zero Candidate or target-outcome reads.
- G3-A Task3 Base collection V5 is still running from the fresh root
  `outputs/c3g_g3_source_library_expansion/task3_base_collection_v5`.
  The latest snapshot is 29/30 completed parent rows (58 Base branches),
  `stable_successes=0`, `stable_failures=29`, `candidate_executions=0`,
  `target_outcome_fields_read=0`, and `automatic_retry=false`.
- V1–V4 Task3 failures remain preserved. The current V5 root must not be reused,
  killed, or counted through its `.tmp` directory as a completed result.

## 2. Required correction before the scientific pilot

The current frozen source/held-out manifest does not support `CONTACT_ORDER` as
the first zero-shot class: it lists source support for Task4/Task5 but no explicit
held-out target with `CONTACT_ORDER`. The only class with multiple source tasks and
multiple in-support held-out candidates in the frozen manifest is:

`SOURCE_SUPPORT_CHANGE` — source candidates Task2/Task3/Task4/Task5; in-support
held-out candidates Task6 and Task7. `libero_goal_swap/task3` is an abstention
challenge because it also contains unsupported `SIDE_CONTACT`; Task8 is not an
in-support `SOURCE_SUPPORT_CHANGE` target.

Therefore `CONTACT_ORDER` remains the requested primary class, but the current
manifest cannot be used unchanged: it has no explicitly tagged held-out target for
that class. The next gate must be a new versioned, outcome-blind CONTACT_ORDER
split preflight and independent validation; this is not an authorization to edit
the already frozen G3 manifest in place. `SOURCE_SUPPORT_CHANGE` is retained only
as a contingency route if the CONTACT_ORDER preflight fails and a separate route is
explicitly selected.

## 3. Ordered experiments and gates

### G3-A1 — Finish Task3 Base-only source collection (already running)

Use the existing V5 command and authority exactly as registered. Continue in the
frozen order until either two stable successes or 30 rows are reached. Do not read
target outcomes, execute Candidate arms, modify thresholds/order, install packages,
or retry a failed parent.

Required artifacts:

- `G3_TASK3_BASE_COLLECTION_COMPLETION.json` or
  `G3_TASK3_BASE_COLLECTION_FAILURE.json`
- `screened_parents/*/parent_screen_record.json`
- `progress.json` (monitoring only, not a scientific result)

### G3-A2 — Independent source-support validation (outcome-blind)

After V5 exits, independently validate completion/failure, exact task/init hashes,
repeat stability, closure identity, provider identity, and the zero-Candidate/zero-
outcome boundary. Then validate the existing Task2/Task4/Task5 source records
without opening any target rollout outcome.

**Gate A:** at least two distinct source tasks with two exact repeat-stable Base
successes each. If Task3 exhausts 30 rows without two successes, close the current
G3 route as `SOURCE_SUPPORT_INSUFFICIENT`; preserve all rows and do not substitute
target evidence.

### G3-B — Audit the frozen split; version a CONTACT_ORDER split only if authorized

Do not edit `G3_SOURCE_HELDOUT_SPLIT_AND_POWER_PREFLIGHT_V2.json`. First audit the
existing split against its declared class. Because `CONTACT_ORDER` has no explicit
held-out target there, the existing route must fail closed for that claim. If the
user authorization covers a new versioned preflight, materialize a target set before
any target outcome is read. The static inclusion rule must require object-centric
pick-and-place, the same eef-delta/gripper action interface, an explicit
open/contact/close ordering contract, the same observation/controller schema, and
no SIDE_CONTACT or drawer-opening mechanism:

- class: `CONTACT_ORDER`;
- source: at least two independently validated source tasks with this interface
  (current candidates: Task4 and Task5; Task3 is not counted unless its static
  mechanism identity passes the class rule);
- pilot targets: fully held-out tasks passing the same static interface audit
  (current candidates: Task6 and Task7; final roles must be frozen before outcomes);
- challenge: any pre-registered task failing the class rule, with abstention required;
- freeze BDDL/init hashes, source trajectory hashes, arm order, `K=8`, repeats,
  seeds, thresholds, and analysis code.

**Gate B:** source count ≥2, in-support target count ≥2, no ID/family/hash overlap,
and independent validator pass. If the new preflight is not authorized or cannot
satisfy these conditions, stop the semantic-transfer route. No target outcome may
be used to justify the new split.

### G3-C — Outcome-blind executable Generator audit

Compile Base, source-template, geometry-only, shuffled/blind, abstain, and Oracle@K
maps without target outcomes. For every candidate record producer → consumer →
runtime witness, nominal `K`, realized `K_eff`, action/state/contact hashes,
duplicate quotient, and explicit unsupported fields. Any candidate without a
consumer and runtime witness is removed or marked abstain before execution.

**Gate C:** source and both held-out target tasks compile under one frozen Generator
hash; no target outcome field is accessed during compilation, filtering, ranking,
or candidate-budget expansion.

### G3-D — Pre-registered zero-shot pilot

Run the existing bounded pilot for one held-out target at a time:

`2 source tasks + 1 held-out target × 2 parents/task × 8 arms × 3 repeats = 144 branches`.

Compare under equal branch budget:

1. Base frozen provider;
2. frozen source-template Generator;
3. geometry-only EQCRG;
4. shuffled/blind source-library control;
5. abstain/fallback-to-Base;
6. Oracle@K (analysis-only upper bound).

Lock branch order and selection maps before opening outcomes. Report task-paired
Rescue/Harm, coverage/abstention, `K_eff`, witness rate, ranking stability, exact
paired tests, and all failures. The second held-out target is a preregistered
additive fold, not a post-hoc replacement of the first target.

### G3-E — Conditional two-target confirmation

Only if G3-D passes its frozen go/no-go criteria, run the additive 144-branch fold
on the second in-support target. Confirmatory support requires improvement over Base
and geometry-only on both target tasks, no material Harm increase, non-trivial
coverage, and no gain reproduced by the shuffled/blind control. The SIDE_CONTACT
challenge is reported as abstention/safety evidence, never as positive transfer.

If source-template fails to beat geometry-only, publish the bounded claim
`BOUNDED_GEOMETRY_BASED_BASIN_STEERING`; if it does not beat Base, publish
`INNOVATION1_SEMANTIC_TRANSFER_NOT_SUPPORTED`. Do not start another Selector or
Generator search on the same outcomes.

## 4. Immediate execution order

1. Monitor and finish the already-running V5 process.
2. Independently validate its completion/failure artifact and source support.
3. If Gate A passes, audit the frozen split. If the user authorization covers it,
   independently validate the new versioned `CONTACT_ORDER` split before any target
   rollout. If that preflight fails, stop the CONTACT_ORDER claim; do not silently
   switch to `SOURCE_SUPPORT_CHANGE`.
4. Prepare and validate the outcome-blind Generator witness audit.
5. Execute the first 144-branch held-out pilot only after a new bounded
   authorization; then execute the second fold only under the preregistered
   confirmatory gate.
6. Keep B3, OETA formal, and new Selector work closed throughout this route.
