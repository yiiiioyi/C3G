# C3G-Sim Cache Provenance Research Hard Stop

Date: 2026-07-13

Status: `RESEARCH HARD STOP`

## Decision

```text
rollout_mode = short_horizon_only
closed_loop_terminal = BLOCKED
short_horizon_factual = BLOCKED_NO_VALID_CACHE
valid_for_formal_c3g_ccd = 0
```

P2 and later experiment work is not authorized from the currently audited legacy data.
No simulation, local pi0.5, external provider, candidate generation, training, or paper
experiment was run to reach this decision.

## Evidence

- P1-T4 audited 2,604 candidate rows across 651 parent states.
- Status counts: 0 VALID, 2,072 QUARANTINED, 532 INVALID, 0 UNKNOWN.
- Clean legacy actions can be traced to a checkpoint config and postprocessor
  config/state hash and are already postprocessed environment actions, but their
  records do not contain a trustworthy same-parent repaired snapshot.
- The v2.9 repair set contains repaired snapshots, but its selected rows do not
  record the policy checkpoint, normalization identity, or execution prefix.
- These two artifact sets have different provenance and must not be joined by
  task/seed similarity or assumed lineage.
- No external policy service is available for obtaining fresh pi0.5 actions after
  an arbitrary branch. Original-trajectory actions are not a closed-loop policy.

Canonical manifest SHA256:

```text
6aa14ce08a4fdb14cadc8ba1ac9db965e2cb948bab7d6e18b636027dbbcef3c3
```

## Why Work Stops Here

The continuous-mode instructions define these as research hard stops:

1. action space or normalization cannot be confirmed;
2. cache and snapshot cannot be matched reliably.

Both conditions apply to the formal data intersection. Continuing into candidate
generation or opportunity experiments would create results that cannot be traced
to a trustworthy parent state and frozen policy transformation.

## Conditions to Resume

Any future data source must provide, for the same parent state and candidate set:

- exact policy checkpoint identity;
- exact pre/postprocessor and normalization hashes;
- postprocessed action file hash and explicit action space;
- task, seed, decision step, execution prefix, and observation hash;
- repaired same-parent snapshot with a verified restore schema;
- either a configured external frozen-policy service for arbitrary branch
  continuation or an explicit short-horizon-only study design.

After those fields exist, rerun P1-T4 and require at least one fully VALID smoke
parent set before reopening P2 or any factual pilot.
