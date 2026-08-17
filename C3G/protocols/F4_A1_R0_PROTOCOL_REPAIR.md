# F4-A1-R0 Protocol Repair

Status: `FROZEN_PENDING_INDEPENDENT_VALIDATION`.

This versioned repair preserves the prior `F4_A1_BLOCKED_PROTOCOL_INCOMPLETE` and
`F4_A1_BLOCKED_INPUT_OR_PROTOCOL_DRIFT` facts. The legacy JSON remains byte-identical at SHA256
`8c8af455...b8edd` and is marked here as `SUPERSEDED_AFTER_BLOCKED_PREFLIGHT`, `NOT_EXECUTED`, and
`PRESERVED`; it is not replaced in place.

The repaired pipeline is strictly ordered:

1. `F4-A1a_RAW_SUCCESS_TRAJECTORY_COLLECTION`
2. `F4-A1b_OFFLINE_THRESHOLD_CALIBRATION`
3. `F4-A1c_OBJECT_CENTRIC_SKILL_BANK_BUILD`

Each transition requires the preceding stage and its independent validation to pass. Only an A1c
pass may authorize F4-A2.

The unique seven-stage enum ends in `S6_HANDOFF_TO_PI05`; its semantic role is
`HANDOFF_CONTINUATION`. It begins at the first policy decision boundary after stable initial lift.
The corrective skill emits no further action; frozen pi0.5 resumes from the real observation.

This repair runs zero simulator resets, environment steps, provider requests, rollouts, candidates,
F4-A2 branches, or Critic training. Its successful route is `F4_A1_R0_PROTOCOL_REPAIR_PASS`, followed
only by `F4_A1A_RAW_SUCCESS_COLLECTION_AUTHORIZED_NOT_RUN`.

The JSON file is the canonical machine-readable contract.
