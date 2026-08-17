# F2-R1-T0 Failure Evidence Lock Protocol

## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: run
- Origin Date: 2026-07-15
- Verification Status: UNVERIFIED
- Version Label: f2_r1_t0_protocol_v1

## Scope

This protocol re-hashes and archives the failed F2-T4 run only. It does not alter
the six completed episode directories, resume the screen, select a task, request
policy inference, generate candidates, or authorize a paper result.

The archive labels are `FAILED_RUN_ARCHIVE`, `SCREEN_INCOMPLETE`,
`NOT_FOR_TASK_SELECTION`, and `NOT_FOR_PAPER_RESULT`. The live service is queried
only through `/health` and `/identity`; it is not started, restarted, or modified.

## Acceptance

- The four locked F2-T4 root inputs retain their exact SHA256 values.
- Exactly six atomic episode bundles exist and every file and manifest hash matches.
- The failed-run config/protocol snapshots equal their locked root inputs.
- Collector commit `62988fd9d3307d5b6f848f281dc9d3517829bb7b` exists.
- Service PID is `656874`, health is ready, and raw identity SHA256 is
  `ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64`.
- A new evidence manifest and a root-level archive marker are atomically published.

R1-T1 remains blocked until this evidence lock passes and is committed.
