# F0-R2 T6 v3 Reproducibility Protocol Lock

Status: `PROTOCOL_READY_NOT_EXECUTED`

```text
suite = libero_spatial
task = 0
episode = 0
environment seed = 20260720
execution prefix = 10
maximum steps = 400
policy seed = 0
repeats = 3
candidate generation = false
critic = false
required protocol = c3g_frozen_policy_v3
required identity SHA256 = ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64
output = outputs/f0_r2_episode_0_v3_reproducibility
```

Each decision must call the external user-managed v3 service. The gate records
the raw, postprocessed, environment, and executed-prefix action hashes; v3
transform ID/hash; pose-clip and gripper-sign counts; request/observation
hashes; and terminal evidence. Three runs must agree exactly on initial state
and observation, terminal outcome, step count, decision count, action sequence,
final state and observation, failure signals, and transform counts.

This protocol does not resume the v2 screen, use a trajectory cache, generate
candidates, or invoke a Critic.
