# Fresh Lineage Collection Runbook

Status: infrastructure only. Real collection is blocked until a user-managed
frozen-policy HTTP service is registered and passes identity checks.

## Required sequence

1. Pre-register the policy service identity, checkpoint immutable hash,
   pre/postprocessor hashes, normalization ID, endpoint identity, protocol version,
   action space, chunk size, execution prefix, environment versions, collector
   commit, and collector config hash.
2. Query `/identity` and require an exact match before collecting a parent state.
3. Save snapshot and observation before requesting candidates.
4. Save raw and postprocessed action chunks returned by the same request.
5. Save the exact executed prefix from those postprocessed chunks.
6. Write all arrays under `bundles/.tmp-<parent_state_id>/`.
7. Write `bundle_manifest.json` last and atomically rename the directory.
8. Run the strict validator. Never patch missing fields after collection.

## CPU mock smoke

```bash
export CUDA_VISIBLE_DEVICES=""
export C3G_DEVICE=cpu
export OMP_NUM_THREADS=4
export MKL_NUM_THREADS=4

/home/yixiuhong/.conda/envs/pi0lerobot/bin/python \
  scripts/prepare_fresh_lineage_collection.py \
  --provider mock --max-parent-states 2 --candidates-per-state 4 \
  --seed 0 --output-dir outputs/fresh_lineage_mock --cpu-only

/home/yixiuhong/.conda/envs/pi0lerobot/bin/python \
  scripts/validate_fresh_lineage_bundle.py \
  --bundle outputs/fresh_lineage_mock --strict
```

Mock outputs must always carry `DEBUG_ONLY`, `NOT_FOR_PAPER`, and `MOCK_POLICY`.
They may test atomicity, resume, hashes, and schemas, but cannot enter any paper
table or satisfy real-data readiness.

## Resume and failure handling

- A completed parent directory with the same lineage ID is reused read-only.
- A completed directory with a different lineage ID is rejected.
- Stale temporary directories may be replaced before completion.
- Any hash mismatch, missing field, `UNKNOWN`, executed-prefix mismatch, duplicate
  parent, or mixed lineage causes strict validation failure.
