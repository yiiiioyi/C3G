# C3G Frozen Policy Service v2 Deployment Evidence

```text
status = POLICY_SERVICE_READY_FOR_C3G_V2
endpoint = http://127.0.0.1:8765
service_pid = 3302281
tmux_session = c3g_pi05_service_8765
gpu_index = 2
policy_protocol_version = c3g_frozen_policy_v2
service_code_commit = 4520fe787178c47fa8797c76e95c90ce350f56e9
checkpoint_immutable_hash = 279e884fbdae0f3b5d26d42b50fd26531d3d2b3b5c4140444d680b9b135d087c
service_config_hash = bd8da6de58db23483939334dc9e06104e05f5a088cad4a317ea4a9bc5cf4f6b7
environment_action_transform_id = libero_panda_gripper_sign_v1
environment_action_transform_sha256 = 4e4252a6e99f822c5221f57c6ad9cfe42126e04033135556fa692f9f8801fabe
v2_identity_file_sha256 = 45ef75b50fa2a127b2c9942340f940075619572f722209fede9c3ad88f30a8b3
live_contract_identity_sha256 = 067ebcf7869a5a3a2af77a84fe182023bef61f090fe6072e117239f0f5ebc945
```

The v1 authority, deployment report, runtime config, live identity response, and
runtime record remain preserved at:

```text
/home/yixiuhong/c3g_policy_service/deployment/archive_v1/
```

The checkpoint and processor artifacts were fully re-hashed before the v2
identity was generated. The service returned HTTP 200 for `/health` and
`/identity`; the live contract identity exactly matched the frozen v2 authority.

One real LIBERO observation was requested three times with the same instruction
and deterministic seed. No environment action was executed. All three repeats
had exact hashes:

```text
raw_action_hash = c85746e9eca74df524b54e4a39421fc524c6d1c69dfe4ce1dae31ac382d56c49
postprocessed_action_hash = a0b0bf70fb1db13bca6ed71a1aca55ffda8a5a0304a98a6379762e36c5fd2f1c
environment_action_hash = ac832320905231d19e01028fcf8d9fb6aae1388f554e223e9b6d408a0a1e1747
```

The environment pose dimensions exactly equaled the postprocessed pose
dimensions, and the environment gripper dimension exactly equaled
`sign(postprocessed_gripper)`. Shape `[50,7]`, dtype `float64`, finite values,
valid environment range, transform identity, response identity, and three
independent action hashes all passed.

Authoritative service-side details and command log:

```text
/home/yixiuhong/c3g_policy_service/deployment/POLICY_SERVICE_DEPLOYMENT_REPORT.md
/home/yixiuhong/c3g_policy_service/deployment/V2_REAL_OBSERVATION_ACTION_VALIDATION.json
```

This deployment evidence does not register the identity into
`configs/external_policy_identity.json` and does not authorize Fresh Lineage or
any later experiment. S1-D1/S1-D2/S1-D3 remain separate client-side gates.
