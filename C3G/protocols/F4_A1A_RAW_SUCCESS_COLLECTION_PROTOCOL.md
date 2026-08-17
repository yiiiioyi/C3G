# F4-A1a Raw Success Collection Protocol

Status: `FROZEN_PENDING_R0_INDEPENDENT_VALIDATION_NOT_RUN`.

A1a collects six raw Base-success trajectories in the exact order row 0 repeats 0/1/2, then row 4
repeats 0/1/2. Policy seed is 0, execution prefix is 10, horizon is 400, expected control frequency is
20 Hz, and automatic retry is false. The accepted task5 identity and row-specific environment seeds
are frozen in the JSON contract. The accepted Base-screen manifest/report/per-episode hashes, row 0/4
init-state identities, initial closure/observation hashes and frozen v3 service identity are also
registered, so future collection cannot replace these rows based on A1a outcomes.

Every actual environment step records EEF, black bowl, ramekin and plate poses; canonical matrices;
gripper state and executed action; object-attributed contacts; raw grasp, support-contact, height,
displacement, drop/slip and terminal signals. Every policy boundary records the 203-field closure,
observation tree and bytes, provider context, all three action identities/hashes and remaining horizon.

The 23 registered repeat-exact fields are compared byte-exactly. Any mismatch is
`F4_A1A_REPEAT_NONDETERMINISM`; the protocol cannot relax to a tolerance automatically.

A1a does not segment skills, calculate thresholds, build retargeted motion, run failure parents, or
use candidate outcomes. Privileged fields are development-teacher-only and have empty intersections
with provider inputs and future Critic features. The canonical JSON is authoritative.
