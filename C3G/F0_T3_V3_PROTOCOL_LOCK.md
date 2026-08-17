# F0-T3 v3 Real CCD and Closed-loop Protocol Lock

Status: `PROTOCOL_READY_NOT_EXECUTED`

The v3 migration gate is isolated from the historical v2 result:

```text
input Fresh Lineage = outputs/real_fresh_lineage_smoke_v3
required lineage = 590ede6f7d7cb059238cdc437638d0d225aadf59533e45f2b88a8c377868d508
forbidden v2 lineage = 62d5c9df7d459feac2b33e0b904bf7b2299ec7a1cb84d245beb4223b0839d3c2
required protocol = c3g_frozen_policy_v3
required live identity = ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64
output = outputs/f0_t3_real_ccd_closed_loop_v3
```

Frozen workload:

```text
CCD = 2 parents x 4 candidates x 3 repeats
closed-loop = parent 0 x base provider x 3 terminal repeats
execution prefix = 20
maximum steps = 400
policy seed = 0
```

Every continuation decision must call the external user-managed v3 provider.
The output records raw, postprocessed, environment, and executed-prefix hashes,
and rejects service identity drift, a non-v3 response, a v2 lineage, or any
legacy/original trajectory cache. This lock does not execute simulation and
does not load a local policy.
