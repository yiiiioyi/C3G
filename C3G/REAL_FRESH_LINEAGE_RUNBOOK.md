# Real Fresh Lineage Runbook

This runbook is intentionally blocked until a user-managed frozen policy
service is available. C3G never starts or loads the policy locally.

1. Start the external CPU/GPU service outside Codex and expose the registered
   `/health`, `/identity`, and `/actions` contract.
2. Replace `expected_identity: null` in
   `configs/external_policy_identity.json` with the exact immutable identity
   returned by that service. Do not use `UNKNOWN` values.
3. Under the CPU-only C3G environment, rerun both service checks:

```bash
export CUDA_VISIBLE_DEVICES="" C3G_DEVICE=cpu OMP_NUM_THREADS=4 MKL_NUM_THREADS=4
python scripts/preflight_external_policy_service.py \
  --config configs/external_policy_identity.json \
  --output outputs/external_policy_preflight.json
python scripts/check_policy_determinism.py \
  --config configs/external_policy_identity.json --repeats 3 --seed 0 \
  --output outputs/external_policy_determinism.json
```

4. Commit the exact config and code so the worktree is clean. Recheck without
   creating a simulator or bundle:

```bash
python scripts/recheck_real_collection_readiness.py \
  --config configs/real_fresh_lineage_smoke.json \
  --output outputs/real_collection_readiness.json
```

5. Only if status is `REAL_COLLECTION_READY`, run the registered foreground
   CPU software-rendered collection:

```bash
MUJOCO_GL=glx PYOPENGL_PLATFORM=glx LIBGL_ALWAYS_SOFTWARE=1 \
MESA_LOADER_DRIVER_OVERRIDE=llvmpipe \
xvfb-run -a -s '-screen 0 1024x768x24' \
python scripts/collect_real_fresh_lineage_smoke.py \
  --config configs/real_fresh_lineage_smoke.json
```

The collector creates a sibling temporary directory and renames it only after
strict validation returns `REAL_FRESH_LINEAGE_PASS`. Any exception removes the
temporary directory. It does not run Opportunity Audit, train a critic, or
enter P5/P6/P7.
