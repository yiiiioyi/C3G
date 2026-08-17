# F2-R1-T6 Full Position Base-only Screen Restart Protocol

## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: plan / run
- Origin Date: 2026-07-15
- Verification Status: VERIFIED (protocol only; screen not yet executed)
- Version Label: f2_r1_t6_position_base_screen_restart_v1

Status: `F2_T4_PROTOCOL_LOCKED_NOT_EXECUTED`

The protocol authorizes exactly 72 fresh Base-only episodes: two Position suites,
six task IDs per suite, and six init rows per task. Execution prefix 10, maximum 400
steps, policy seed 0, frozen environment-seed formula, qualification thresholds, and
tie-break order are unchanged.

The prior 6/72 screen remains a `FAILED_RUN_ARCHIVE / SCREEN_INCOMPLETE /
NOT_FOR_TASK_SELECTION / NOT_FOR_PAPER_RESULT`. No prior episode may be resumed,
copied, merged, or used for selection.

Formal reporting and route selection require 72/72 atomic bundles, exact manifests,
zero service drift, zero post-terminal steps/provider requests, and independent
validation. Candidate generation, Opportunity, Selector, Critic, legacy cache, and
local policy are forbidden. A successful route may authorize F2-T5 but must stop
without starting it.
