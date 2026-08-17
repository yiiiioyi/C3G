# Real Fresh Lineage v3 Report

Status: `REAL_FRESH_LINEAGE_V3_PASS`

```text
suite/task = libero_spatial / 0
parent count = 2
candidate count = 8
policy protocol = c3g_frozen_policy_v3
schema = c3g_real_fresh_lineage_v3
lineage ID = 590ede6f7d7cb059238cdc437638d0d225aadf59533e45f2b88a8c377868d508
forbidden v2 lineage ID = 62d5c9df7d459feac2b33e0b904bf7b2299ec7a1cb84d245beb4223b0839d3c2
single lineage = true
mock/debug/not-for-paper = false/false/false
UNKNOWN JSON fields = 0
half bundle = false
```

Both parents contain the independent raw, postprocessed, and executable v3
environment action layers, the frozen transform ID/hash, parent snapshot
closure, exact observation/request provenance, candidate transform parameters,
before/after-safety hashes, and executed-prefix hashes. Candidate order is:

```text
base
temporal_residual
structured_probe
gripper_timing
```

Artifact evidence:

```text
config SHA256 = bc64b835f064aacbaa8ee8685d67beeb562655571067a2c839ca0ee5cabe939a
retry readiness SHA256 = 9e8e43cd155e9c5409e2eb24fd7234abf930e037b50c0b85527eb482e04a6efa
collection report SHA256 = ab40a2a74c43118dfcdd381745c6685b16a9367099c77d81dcdb7f6231864f9d
collection tree SHA256 = 055bfd8e425a06e4dc21bf671cdad2d77493a3c23bda70c3be25c3ff3acde8d8
parent 0 bundle manifest SHA256 = 0531e80bb6a25aa531e8626d24028dfd977d890aca7e5c9a0bdb4988ccf46879
parent 1 bundle manifest SHA256 = ba132eae04bd21182351af2a2f2d1bc29b58fad662725dc383e808e6ec83bc4c
```

The initial collector attempt failed before the first parent because DISPLAY
was missing. It left no output or half bundle and is preserved in
`C3G_PROGRESS.md`. The one authorized retry used the previously validated
software-GLX Xvfb wrapper. The collector atomically published and internally
validated the complete collection. `xvfb-run` then returned 1 only while
cleaning an already-exited Xvfb PID; an independent strict validator re-read
all 19 files and passed.

No v2 bundle or action cache was reused. No CCD, Opportunity, or Critic task was
run.
