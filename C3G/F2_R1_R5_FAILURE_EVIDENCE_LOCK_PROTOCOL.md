# F2-R1-R5-T0 Failure Evidence Lock

## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: run
- Origin Date: 2026-07-15
- Verification Status: UNVERIFIED
- Version Label: f2_r1_r5_t0_protocol_v1

This protocol re-hashes the prior R1-T5 failure report, traceback, and complete
failed-work tree before any path correction. The original files are immutable.
Only a separate archive marker and new evidence-lock directory may be created.
The pre-recovery HEAD `790426b` must remain an ancestor of the committed protocol
execution HEAD; both identities are recorded.

The archive is explicitly `FAILED_PRE_EXECUTION_ARCHIVE`,
`NOT_FOR_TASK_SELECTION`, and `NOT_FOR_PAPER_RESULT`. Service access is read-only
health and identity verification; no inference is authorized in R5-T0.
