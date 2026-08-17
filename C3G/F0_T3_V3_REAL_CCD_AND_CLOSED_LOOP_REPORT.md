# F0-T3 v3 Real CCD and Closed-loop Report

Status: `F0_T3_V3_REAL_CCD_AND_CLOSED_LOOP_PASS`

```text
rollout_mode = closed_loop_terminal
collector commit = 9eaba03cf1ed42ecd99ecb05eb37c32aa5b0c440
lineage ID = 590ede6f7d7cb059238cdc437638d0d225aadf59533e45f2b88a8c377868d508
policy protocol = c3g_frozen_policy_v3
service identity SHA256 = ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64
```

Real CCD:

```text
parents = 2
candidates = 8 total (4 per parent)
repeats per candidate = 3
repeat rows = 24
comparisons = 8
state/observation/action/outcome all exact = true
```

Closed-loop terminal continuation:

```text
parent = real-libero_spatial-t0-e0-s20260713
repeats = 3
terminal success = true
steps per repeat = 69
decisions per repeat = 4
provider calls total = 12
action sequence SHA256 = 3f0f268bb0f6497132e43576a96f4946a5d544d0ba8cdcb6d902f1bcde782812
terminal/step/decision/action/final-state/final-observation exact = true
```

Artifact hashes:

```text
F0_T3_REPORT.json = 909229e24c4bfc0112c91df63d9b7eccfab0b80afaeb906129e29f6fac4b2382
F0_T3_MANIFEST.json file = 16729c96e8ad2b81a3d1535a9bd83165a3f43e0877eca575836d2d6dd9e7c8e8
manifest recorded SHA256 = 6d2d33cb378f38f3b39d2670cb17485968e9921894118a30b6ebb435a0524598
result tree SHA256 = b2bc34d988c615bfe811e8854ffbba74d3649be233b7226721b73dddaebfc28d
execution log SHA256 = c780dd5e7ce29659a182572ee52cdffd7209fa5eb50c8845466d21255ce31f04
preflight artifact SHA256 = 68ccb691b38afbd226411da10f36a8230fcf1d88e990bed0cc601af9afa133fe
independent audit artifact SHA256 = 79ce40e464390effb84d5f53405a0a4405995faae9685045186db96e61846286
```

The Python collector completed and atomically published a valid result. The
outer `xvfb-run` command returned 1 only while trying to kill an already exited
Xvfb PID. An independent validate-only invocation and a separate artifact audit
both passed. No v2 response, legacy cache, original trajectory cache, local
policy, Critic, Opportunity, or candidate experiment was used.
