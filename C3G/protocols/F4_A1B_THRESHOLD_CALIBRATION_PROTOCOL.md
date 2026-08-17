# F4-A1b Offline Threshold Calibration Protocol

Status: `FROZEN_ALGORITHM_NOT_RUN`.

A1b is offline and accepts only independently validated A1a rows 0 and 4. Failure-parent, candidate,
rescue, provider, simulator and Critic inputs are forbidden. Privileged state is labeled
`DEVELOPMENT_TEACHER_CALIBRATION`, never a deployable or Critic feature.

Matrices are the identity authority. `T_A_B` maps frame-B points to frame A and
`T_bowl_eef = inverse(T_world_bowl) @ T_world_eef`. Matrices are right-handed, metre/radian,
row-major 4x4 transforms. Auxiliary canonical quaternions are active `xyzw`, Hamilton-composed,
normalized, and sign-continuous. Raw EEF `xyzw` and MuJoCo object `wxyz` values are both preserved.
All numeric validity tolerances are frozen in the JSON.

Contact uses object-attributed contact pairs, not distance. Close onset uses only executed gripper
commands. Stable grasp uses close direction, bilateral contact, relative-transform stability and no
raw slip for a preregistered 0.25 seconds. Initial lift requires stable grasp, support-contact loss and
positive vertical motion. Lift height, relative jitter, drop/slip, pregrasp, alignment, workspace and
continuity values are calculated by deterministic rules with preregistered quantiles and margins.

The complete constants, algorithms, authority paths and failure routes are canonical in the JSON.
