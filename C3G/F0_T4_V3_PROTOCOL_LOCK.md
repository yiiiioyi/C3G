# F0-T4 v3 Base-only Screen Protocol Lock

Status: `PROTOCOL_READY_NOT_EXECUTED`

```text
tasks = 0..5
episodes = 0..7
environment seed = 20260720 + 100 * task_id + episode_index
execution prefix = 10
maximum steps = 400
policy seed = 0
candidate generation = false
critic = false
required protocol = c3g_frozen_policy_v3
required identity SHA256 = ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64
output = outputs/f0_t4_base_only_task_screen_v3
```

The run starts from scratch and refuses either an existing final output or an
existing work directory. Each episode is written atomically inside the work
directory. A final report and manifest are created only after all 48 episodes
complete, and only then is the work directory atomically published.

The report includes per-task success/failure counts, clipping statistics,
action rejection and infrastructure failure counts, mean steps and decisions,
provider requests, and the complete per-episode raw table. Episodes with v3
pose clipping remain in the denominator. Primary-gate task selection uses the
unchanged preregistered base-only rule.
