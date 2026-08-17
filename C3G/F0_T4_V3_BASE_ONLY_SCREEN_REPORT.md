# F0-T4 v3 Base-only Screen Report

Status: `F0_T4_V3_NO_ELIGIBLE_TASK`

The complete frozen screen finished from scratch:

```text
collector commit = 66501670777082de2de40b7dee5f22d567025fd2
policy protocol = c3g_frozen_policy_v3
service identity SHA256 = ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64
tasks = 6
episodes = 48
atomic episode manifests = 48
provider requests = 582
action rejections = 0
infrastructure failures = 0
mean steps = 117.52083333333333
mean decisions = 12.125
pose-clipped components = 73
episodes with pose clipping = 22
```

Per-task base outcomes:

| task | success | failure | rate | mean steps | mean decisions | pose clips | clipped episodes | eligible |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0 | 8 | 0 | 1.000 | 73.250 | 7.625 | 15 | 6 | no |
| 1 | 8 | 0 | 1.000 | 102.000 | 10.625 | 11 | 4 | no |
| 2 | 8 | 0 | 1.000 | 99.750 | 10.250 | 0 | 0 | no |
| 3 | 8 | 0 | 1.000 | 83.250 | 8.875 | 0 | 0 | no |
| 4 | 8 | 0 | 1.000 | 137.750 | 14.125 | 21 | 5 | no |
| 5 | 5 | 3 | 0.625 | 209.125 | 21.250 | 26 | 7 | no |

Task 5 satisfies the registered success-rate interval but has only three base
failures; the frozen rule requires at least four. It is not promoted or rounded
up. Tasks 0–4 are outside the success-rate interval and have no base failures.

Artifact hashes:

```text
F0_T4_REPORT.json = f401cf08563ecc1c57ea0018b358e6a01ad10fc4243b76104920815cbf9aa315
F0_T4_MANIFEST.json file = 02573cb81ee2d928bd177172066f57e60442dff76d6f4e77a63de863c27e2466
manifest recorded SHA256 = a69409c0f475dcc345b3ebdb7789e8380c883d0e39563465d87ede76785c2f83
result tree SHA256 = b55f722db21797b76ccea850be841eaab6df76d6001c7eecace2927b9f63beab
execution log SHA256 = ab85ba9ab88fed424e2a7a65e5702dd822395797b8b6730b45cf7492fc52c687
preflight SHA256 = 4f847fde10b2cfc13f6f92fd7e53a1f3cc0e38892c00429f9c3c6a3332bb4972
independent audit SHA256 = 7eab561bf15b0ff365f7e4aa3c83b919694fb7688d07641616fa9b74fa12f130
```

All 48 episode directories were published atomically before the aggregate
manifest was created. The external Xvfb wrapper returned 1 only during cleanup
of an already exited PID; the Python runner completed, and independent
validation passed. No candidate generation, Critic, legacy cache, or v2 response
was used.
