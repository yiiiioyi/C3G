# F2-T3 Position Policy Observation/Action Contract Protocol

Status: `F2_T3_PROTOCOL_LOCKED_NOT_EXECUTED`

The gate is frozen to official Position task `libero_spatial_swap/0`, F2-T2 parent episode 0 / seed 20260715, policy seed 0, prefix 10, maximum 400 steps, and three complete closed-loop repeats.

Every decision sends the current canonical observation to the already-running frozen v3 service. The gate independently verifies two 64×64 uint8 images, finite 8D state construction, official task-map instruction, exact live/checkpoint/normalization identity, `[50,7]` raw/postprocessed/environment arrays, pose clipping, gripper sign, finite/range checks, and request/observation echoes.

The three episodes must match exactly in initial closure/observation, terminal outcome, steps, decisions, provider calls, action sequence, final closure/observation, failure signals, pose clipping, and gripper sign counts. Failure stops before F2-T4. The collector may not start or restart the service, load a local policy, use candidates or legacy cache, or modify the action/restore contracts.
