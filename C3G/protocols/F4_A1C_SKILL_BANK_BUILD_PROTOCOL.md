# F4-A1c Object-Centric Skill Bank Build Protocol

Status: `FROZEN_NOT_AUTHORIZED_NOT_RUN`.

A1c is offline and gated on independent A1a and A1b passes. It uses only validated raw trajectories
and a frozen resolved-threshold manifest. It cannot use simulator, provider, failure-parent,
candidate/rescue outcome or Critic data.

The exact stages are `S0_MOVE_TO_PREGRASP` through `S6_HANDOFF_TO_PI05`; S6 means
`HANDOFF_CONTINUATION`. Boundaries come only from frozen A1b thresholds and raw events. A stage whose
completion condition is already true may be zero-duration but must remain explicitly present.

Repeat 0 can become `source_template_row0` or `source_template_row4` only after all three repeats are
exact under the A1a contract. Each template stores object-frame pregrasp/alignment/contact/lift poses,
gripper timing, stable-grasp interval, event-aligned path, durations and completion conditions. Initial
free motion is not a fixed replay; retargeting uses a bounded connector.

Only a 2/2 valid, complete, contact/grasp/lift-verified bank can pass. F4-A2 is merely
`AUTHORIZED_NOT_RUN` after that pass. The JSON is the canonical contract.
