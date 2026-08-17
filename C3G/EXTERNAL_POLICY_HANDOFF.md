# External Frozen Policy Service Handoff

C3G contains a client only. It will never start the service or load local π0.5.

## Required user action

Start or provide one user-managed HTTP service reachable from the C3G host, then
replace `expected_identity: null` in `configs/external_policy_identity.json` with
the exact immutable identity returned by that deployment.

The service must implement:

- `GET /health` → `status` and `policy_protocol_version`;
- `GET /identity` → checkpoint revision/hash, pre/postprocessor hashes,
  normalization ID, action space, chunk size, server commit/config hash and
  protocol version;
- `POST /actions` → response bound to request ID, observation hash and the same
  immutable identity, with finite `[chunk_size, 7]` raw and postprocessed chunks.

The request contains base64 observation bytes, their SHA256, instruction,
deterministic seed and expected identity. The same bytes/instruction/seed are
sent three times with distinct request IDs; both raw and postprocessed action
hashes must be identical.

Run:

```bash
export CUDA_VISIBLE_DEVICES=""
export C3G_DEVICE=cpu
export OMP_NUM_THREADS=4
export MKL_NUM_THREADS=4

/home/yixiuhong/.conda/envs/pi0lerobot/bin/python \
  scripts/preflight_external_policy_service.py \
  --config configs/external_policy_identity.json \
  --output outputs/external_policy_preflight.json

/home/yixiuhong/.conda/envs/pi0lerobot/bin/python \
  scripts/check_policy_determinism.py \
  --config configs/external_policy_identity.json --repeats 3 --seed 0 \
  --output outputs/external_policy_determinism.json
```

Until both commands pass, real collection remains unauthorized. Connection
refusal is reported as `EXTERNAL_POLICY_SERVICE_REQUIRED`, not as a code failure.
