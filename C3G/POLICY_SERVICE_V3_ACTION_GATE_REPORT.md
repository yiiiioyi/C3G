# C3G Frozen Policy Service v3 Action Gate

Statuses:

```text
C3G_POLICY_SERVICE_V3_PREFLIGHT_PASS
F0_T4_FAILED_STATE_V3_REPLAY_PASS
```

The C3G client remained CPU-only and used the already running user-managed
service at `http://127.0.0.1:8765`. It did not start or load a local policy and
did not create or step a simulator. The live identity remained exactly pinned
to SHA256 `ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64`.

## Preserved standard observation

```text
observation SHA256 = f2561fa6940e8090ea160216aeffd596278389f2ecd6611186b84d3868cfe241
HTTP 200 repeats = 3 / 3
raw action hash = 1957db519941949af28b4a55bca92c22b8b73d536a888ea0a55a0cf50eefc03e
postprocessed action hash = f4b3f6b4280f1bd2bb8864411e4482805f8815f02466f3723137b304d154dae9
environment action hash = 0010da3cf3bf211956eecaafc8addc8e0390ea335fed2a8981ec2effc2ed1dee
pose clipped components = 0
artifact SHA256 = 63d6f53610377559cc578203af00562d253a30ec22857687c88e99ce4aede9d3
```

## Original F0-T4 failed observation

The exact decision-2 observation and source request metadata from the v2 422
diagnostic were reused; no replacement state was generated.

```text
observation SHA256 = 32f04f759d0f3a66d3ecf01a57e8cddd4c0292b6d9e816e0bfd8f0911172d640
source request metadata SHA256 = 9329a6fb8eb16acfba1db25616b1ffbd1e1c8c66acd82379db214197605c91c9
HTTP 200 repeats = 3 / 3
HTTP 422 repeats = 0 / 3
raw action hash = c5e7d9d1c8b6cce20fc54477b7e8b869b20b2397fb599ac78b340e0cce772c1b
postprocessed action hash = f0ace77a9a97bfebc5bd998e7715187d306b0ae1833f16ff68ebd66d083c44e2
environment action hash = 888ed18bafa8c85927d5d06000203bdf2a6ef1f11ba7cfe8bbc042b02abade9b
pose clipped components = 2
artifact SHA256 = 88b8c61c7debc17e982c996d5afe9d1e00bfe1107dff9e8bcd2a352bdcaf25f9
```

For every response, raw/postprocessed/environment arrays had shape `[50,7]`,
dtype `float64`, and finite values. Request ID and observation SHA echoes were
exact. Environment pose exactly equaled `clip(postprocessed pose, -1, 1)` and
environment gripper exactly equaled `sign(postprocessed gripper)`. Raw,
postprocessed, environment, byte-level, observation, and identity hashes were
exact across all three repeats.

No Fresh Lineage, CCD, Opportunity, candidate, or Critic experiment was run.
