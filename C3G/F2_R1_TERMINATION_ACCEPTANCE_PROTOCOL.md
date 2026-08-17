# F2-R1-T4 Termination Acceptance

## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: validate
- Origin Date: 2026-07-15
- Verification Status: VERIFIED
- Version Label: f2_r1_t4_acceptance_v1

The 12-case acceptance matrix covers mid-prefix success, terminated failure,
truncated failure, simultaneous success/termination priority, mid-prefix horizon,
no remaining or later environment action, no new policy request, exact step
accounting, terminal observation/closure, TIME_LIMIT as a Base failure, atomic
episode publication, and explicit legacy 4-tuple/Gymnasium 5-tuple parsing.

All 12 cases passed. Scientific thresholds, policy identity, actions, and task
definitions were not changed.
