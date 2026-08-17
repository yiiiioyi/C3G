## Material Passport

- Origin Skill: experiment-agent
- Origin Mode: validate
- Origin Date: 2026-07-15T15:00:29.924729+00:00
- Verification Status: ANALYZED
- Version Label: f2_t5_failure_recoverability_v1

# F2-T5 Selected-Task Failure Recoverability Audit

Status: `PIPELINE_BLOCKED_INSUFFICIENT_FAILURE_EVIDENCE`

The locked task is `libero_spatial_swap/task5`. All six saved Base episodes and all 72 formal bundle hashes were verified. The selected task still has 2 successes and 4 `TIME_LIMIT` failures, with zero infrastructure failures.

No recoverability label is scientifically supportable from the saved evidence. The episode bundles contain state/observation/action hashes and coarse aggregate contact flags, but not the object-level numeric trajectory evidence required by the frozen protocol. Universally missing fields: eef_to_black_bowl_distance, gripper_to_bowl_contact, bowl_grasp_state, bowl_height_relative_to_ramekin, bowl_displacement_from_initial_pose, bowl_to_plate_distance, bowl_height_above_plate, bowl_stable_on_plate_evidence, drop_slip_event, collision_contact_signals, bowl_pose, eef_pose.

Accordingly, all four failure rows remain explicitly unclassified (`action_recoverable = null`); recoverable count and proportion are not computed. No task screen was rerun, no policy request was made, and no candidate, Opportunity, Selector, or Critic work was started.

Route: `PIPELINE_BLOCKED_INSUFFICIENT_FAILURE_EVIDENCE`. F2-T6 is not authorized.
