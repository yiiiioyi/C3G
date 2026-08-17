# F3-C Stage-conditioned K=8 Protocol

This protocol freezes a development-only, outcome-blind K=8 candidate family for the four
independently validated F3-B canonical parents. It does not authorize simulator execution.

## Scope

- Input parents are fixed to rows/decisions `1/2`, `2/3`, `3/2`, and `5/29`.
- Candidate index 0 is the exact saved Base environment action.
- Action shape is `[50, 7]`, execution prefix is 10, and action space is `eef_delta`.
- Candidate generation may read only the Base action, failure type, frozen parameters, and
  deterministic action-frame transforms.
- The development failure/stage label selects the family table. It is privileged and does not
  authorize a final deployment trigger claim.
- Safety is fail-closed. No clipping, family fallback, candidate outcome, policy request, simulator
  reset, or `env.step` is permitted.

## Frozen families

`NO_CONTACT`: base, two blind temporal candidates, two Base-direction-derived lateral candidates,
vertical-lower, slow timewarp, and retreat-then-reapproach.

`FAILED_GRASP`: base, two blind temporal candidates, close-early, close-late, finite close-hold,
pregrasp motion hold, and a Base-close-onset-proxy slow window.

All magnitudes, shifts, holds, timewarp settings, and the elementwise headroom-limited residual
construction are frozen in the JSON protocol before any candidate outcome exists. Headroom is part
of candidate construction, not post-safety clipping. The selection order is contract, safety,
identity difference, within-set uniqueness, then the smallest preregistered magnitude.

## Offline gate

Every parent must register eight slots, preserve Base exactly, retain at least five safety-valid and
five unique valid actions, and contain no unsupported dtype or NaN/Inf. Mean effective K must be at
least five. Passing authorizes—but does not execute—the separately frozen F3-D 96-branch pilot.
