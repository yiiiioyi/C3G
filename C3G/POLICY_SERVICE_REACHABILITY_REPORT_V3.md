# Frozen Policy Service v3 Reachability Report

Status: `SERVICE_REACHABLE`

This is a read-only C3G CPU-namespace reachability gate. C3G did not start,
restart, or load the policy service, and no action request or simulation was
executed.

```text
probe time = 2026-07-14T22:41:35+08:00
configured endpoint = http://127.0.0.1:8765
probed endpoint = http://127.0.0.1:8765
health HTTP = 200
identity HTTP = 200
health PID (runtime only) = 656874
policy loaded = true
service started by C3G = false
local policy loaded by C3G = false
```

Raw response evidence:

```text
health path = outputs/f0_r2_v3_migration/r2_t1_reachability/health_response.raw.json
health SHA256 = 1335df4be37d3392baccd063c680b47c78a0dabcbe118fef4fa6d75285f97064
identity path = outputs/f0_r2_v3_migration/r2_t1_reachability/identity_response.raw.json
identity SHA256 = ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64
authority path = /home/yixiuhong/c3g_policy_service/deployment/FROZEN_POLICY_DEPLOYMENT_IDENTITY_V3.json
authority SHA256 = d9940a95a40020d59d95653b4076eba6cb639f42a1894057d738eee674816dc1
```

The live identity exactly equals the authority `contract_identity`. The
protocol, checkpoint, preprocessor, postprocessor, normalization, service-code
commit, server config, response schema, and environment transform ID/hash all
match. No v2 response was observed.
