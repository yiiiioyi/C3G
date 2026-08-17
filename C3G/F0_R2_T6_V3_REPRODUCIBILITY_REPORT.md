# F0-R2 T6 v3 Reproducibility Report

Status: `F0_T4_EPISODE_0_V3_REPRODUCIBLE`

```text
collector commit = 18bf2501c35193381ebd5d4bddb4ad510fa4e547
policy protocol = c3g_frozen_policy_v3
service identity SHA256 = ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64
suite/task/episode = libero_spatial / 0 / 0
environment seed = 20260720
execution prefix = 10
maximum steps = 400
policy seed = 0
```

All three complete runs produced:

```text
terminal success = true
step count = 69
decision count = 7
action sequence SHA256 = 635a802085c93d19e328ad7c7850474ea7103304668592f72491ad51592f8df5
pose clipped components = 3 per repeat
gripper sign components = 350 per repeat
HTTP 422 count = 0
provider calls = 21 total
```

Initial state/observation, terminal outcome, termination reason, step and
decision counts, action sequence, final state/observation, failure signals,
and transform counts were exact across all three runs. Every decision carried
the frozen v3 transform ID/hash and the same service identity.

Artifact hashes:

```text
R2_T6_REPORT.json = fcab7cc7b8b06b8643843cda5c29434ccb3187ddcf0c9fc7ca85e8b1c72e6459
R2_T6_MANIFEST.json file = a27c59dece6ba72c5106a6bdc7d96deb7abe16378cb290f5f3681c1095b7c188
manifest recorded SHA256 = eec3bd8377089c0b88458acb38307783e64de367eaae547991d6d486f5132c07
result tree SHA256 = 1c3f34e3eb955be667f14a56118ba5103dd7e684a59ad6c6723428a0fd156be2
execution log SHA256 = 3ef5ddf1bbba65a959a73c8f3de2303f089102f34e7cafca062798a70e576419
preflight SHA256 = 7e147a268089eae76a7db81a095c76b3d2e6af07adf7b7276b9649a9ef001578
independent audit SHA256 = 9745e781e3b899f577d94545287e77b33e602b35ac5560ba41384700641448bd
```

The Python runner completed and published atomically. The external Xvfb wrapper
returned 1 only during cleanup of an already exited PID; independent validation
and a separate semantic/hash audit passed. No candidate generation, Critic,
local policy, or legacy cache was used.
