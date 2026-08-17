# F4_A1B_CALIBRATION_ATTEMPT_3_PROTOCOL

Status: `F4_A1B_CALIBRATION_ATTEMPT_3_AUTHORIZED_NOT_RUN`

This revision replaces fixed-lookback/open-command pregrasp eligibility with an event-driven geometric anchor, separates geometry and gripper channels, and registers three mutually exclusive close/contact modes.

- Search end: `min(first_close_onset,first_contact)-1 environment step`
- Modes: OPEN_CONTACT_THEN_CLOSE, PRECLOSE_THEN_CONTACT, SIMULTANEOUS_CLOSE_CONTACT
- Dependency DAG acyclic: `True`
- Attempt-2 evidence is preserved; no A1a numerical row or threshold is read/calculated.
- Next: `F4_A1B_CALIBRATION_ATTEMPT_3_AUTHORIZED_NOT_RUN` (not executed).
