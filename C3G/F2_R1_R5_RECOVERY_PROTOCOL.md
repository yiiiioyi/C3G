# F2-R1-R5 Deterministic Revalidation Recovery Protocol

## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: plan / validate
- Origin Date: 2026-07-15
- Verification Status: VERIFIED (protocol only; execution not yet run)
- Version Label: f2_r1_r5_locked_input_recovery_v1

Status: `F2_R1_T5_PROTOCOL_LOCKED_NOT_EXECUTED`

This recovery changes only the nonexistent transplant authority path from
`POSITION_TASK_TRANSPLANT_REPORT.json` to the exact audited
`POSITION_TASK_TRANSPLANT_AUDIT.json` (SHA256
`9456a2f0fda770bea3aed440ebc9e23e23e117ab1e1233b6571ab50fbcf1f5e9`).

The prior failure report, traceback log, and failed work directory remain a
`FAILED_PRE_EXECUTION_ARCHIVE`. The run must start in the fresh
`deterministic_revalidation_recovery_v1` output and may execute only two frozen cases,
three repeats each. Scientific parameters and termination semantics are unchanged.

R1-T6 is not authorized unless independent validation produces exactly
`F2_R1_T5_DETERMINISTIC_REVALIDATION_PASS`; even then this task records
`R1_T6_FULL_SCREEN_RESTART_AUTHORIZED` and stops without starting the 72-episode screen.
