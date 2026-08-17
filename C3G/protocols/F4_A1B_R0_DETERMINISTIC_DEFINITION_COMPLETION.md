# F4_A1B_R0_DETERMINISTIC_DEFINITION_COMPLETION

Status: `F4_A1B_R0_DETERMINISTIC_DEFINITION_COMPLETION_PASS`

This is a definition-only protocol. It reads no A1a numerical trajectory rows and computes no calibration threshold.

## Authority and preservation

- Authority gaps: 16; resolved: 16; unresolved: 0.
- Translation action quantum: 0.05 m; rotation action quantum: 0.5 rad, both derived from the frozen OSC input/output ranges.
- V1 protocol and blocked evidence: `PRESERVED / NOT_EXECUTED_FOR_CALIBRATION / SUPERSEDED_AFTER_PROTOCOL_INCOMPLETE_GATE`.

## Resolved gaps

### F4-A1B-GAP-01 — handoff-eligible decision boundary

first policy decision boundary after the endpoint at which stable grasp, no bowl-ramekin contact, stable initial-lift, no drop/slip, and close/hold remain true for all 10 executed prefix steps

Formula: `min qualifying decision boundary after 10/10 true prefix steps`

### F4-A1B-GAP-02 — alignment_vertical_threshold

last open-gripper and no-bowl-contact timestep before first object-attributed bowl contact among the exact argmin of absolute bowl-frame vertical error

Formula: `max(source_vertical_error_m)+translation_action_quantum(0.05 m)`

### F4-A1B-GAP-03 — approach_axis_threshold

approach-axis S2 geodesic at the same alignment anchor

Formula: `max(source_axis_error_rad)+rotation_action_quantum(0.5 rad)`

### F4-A1B-GAP-04 — relative translation jitter

T_eef_bowl at the first stable-grasp timestep

Formula: `norm(t_current-t_reference)`

### F4-A1B-GAP-05 — relative rotation jitter

T_eef_bowl at the first stable-grasp timestep

Formula: `acos(clip((trace(R_reference.T @ R_current)-1)/2,-1,1))`

### F4-A1B-GAP-06 — stable grasp interval selection

earliest fifth consecutive executed step in the earliest maximal close+bilateral-contact+no-raw-drop run of length >=5

Formula: `earliest qualifying maximal run; landmark=run_start+4`

### F4-A1B-GAP-07 — stable initial-lift interval

closed interval from initial-lift onset to the unique A-E endpoint

Formula: `minimum candidate timestep; if tied use event_tie_break_contract.stable_lift_A_to_E_tie_break`

### F4-A1B-GAP-08 — minimum_lift_velocity_or_progress

minimum positive source lift progress with one-quantum safety subtraction

Formula: `min(source_lift_progress_m)-0.05`

### F4-A1B-GAP-09 — handoff_lift_clearance

bowl-relative-to-ramekin vertical clearance at endpoint

Formula: `min(source_handoff_clearance_m)-0.05`

### F4-A1B-GAP-10 — workspace_min_xyz/workspace_max_xyz

hard_workspace intersection expanded_successful_AABB when hard authority exists; otherwise expanded_successful_AABB

Formula: `intersection if hard workspace exists, else expanded source AABB`

### F4-A1B-GAP-11 — maximum connector velocity

separate translation and rotation connector increments

Formula: `translation=min(authority,max_demo_translation); rotation=min(authority,max_demo_SO3)`

### F4-A1B-GAP-12 — S0-through-S5 stage boundaries

exact S0-S5 boundaries in stage_boundary_contract

Formula: `each boundary is a frozen landmark; duration=max(0,end-start)`

### F4-A1B-GAP-13 — maximum per-stage duration

per named stage maximum across exactly two canonical sources

Formula: `max_duration[S_i]=max(source0_duration[S_i],source1_duration[S_i])`

### F4-A1B-GAP-14 — maximum corrective skill duration

A1c-independent corrective budget from connector and S1-S5 maxima

Formula: `connector_steps+sum(maximum_per_stage_duration[S1:S5])`

### F4-A1B-GAP-15 — maximum segment duration

segment identity is each named S0-S5 stage

Formula: `maximum_per_stage_duration[segment]+5`

### F4-A1B-GAP-16 — calibration self-contradiction evaluation

after provisional raw-event endpoint selection and tolerance calculation, replay the final calibrated drop/slip rule from first stable grasp through handoff without moving any landmark

Formula: `all canonical source intervals must remain non-triggering under final tolerances; no threshold or endpoint is recomputed`

## Dependency and runtime gate

The skill-budget dependency graph is acyclic; remaining horizon, failure-parent horizon, final skill budget, and A1c templates cannot feed back into event or stage boundaries.

All runtime counters are zero. Independent validation is a separate implementation and must pass before publication closure.

Next: `F4_A1B_CALIBRATION_ATTEMPT_2_AUTHORIZED_NOT_RUN`.
