# F2-R1-T1 Exact Termination Replay Protocol

## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: run
- Origin Date: 2026-07-15
- Verification Status: UNVERIFIED
- Version Label: f2_r1_t1_protocol_v1

## Frozen replay

Only `libero_spatial_swap/task1/episode0` is run, with environment seed `20260815`,
execution prefix `10`, runner max steps `400`, and policy seed `0`. The diagnostic
uses the original Position init row, frozen v3 service, unchanged action contract,
and canonical CPU runtime. No other episode is authorized.

Before every environment action the journal records the environment timestep,
decision and prefix indices, state-closure/observation/action hashes, wrapper
elapsed steps, previous returned terminal flags and task success. Immediately
after every legal step it records the actual API arity, raw returned flags,
info keys, task success, internal robosuite done state, horizon state, and terminal
observation/closure hashes.

The legacy 4-tuple is parsed as a 4-tuple. Explicit `TimeLimit.truncated`-style
info is retained; it is not reinterpreted as an unobserved Gymnasium 5-tuple.
The first attempted post-terminal call and its exception are recorded once, then
the replay stops. Base runner and adapter code are not modified in R1-T1.

All outputs are `DIAGNOSTIC_ONLY / NOT_FOR_TASK_SELECTION / NOT_FOR_PAPER`.
R1-T2 may classify the root cause only after this replay is committed and exact
evidence is internally consistent.
