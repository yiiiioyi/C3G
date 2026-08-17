#!/usr/bin/env python3
"""Independent C0 validator; does not import the C0 runner."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from c3g.utils.logging import atomic_write_json


def ahash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    args = parser.parse_args()
    root = args.input.resolve()
    report = json.loads((root / "C0_SIGNAL_ACCESS_REPORT.json").read_text())
    raw = np.load(root / "raw_action_chunks.npy", allow_pickle=False)
    post = np.load(root / "postprocessed_action_chunks.npy", allow_pickle=False)
    env = np.load(root / "environment_action_chunks.npy", allow_pickle=False)
    checks = {
        "shapes_exact": raw.shape == post.shape == env.shape == (7, 50, 7),
        "finite": bool(np.isfinite(raw).all() and np.isfinite(post).all() and np.isfinite(env).all()),
        "fixed_seed_exact": all(ahash(env[i]) == ahash(env[0]) for i in (1, 2)),
        "unique_seed_recomputed": len({ahash(env[i]) for i in range(3, 7)}) == report["distinct_environment_chunks_across_seeds_1_to_4"],
        "no_simulator": report["simulator_reset"] == report["env_step"] == 0,
        "no_candidate_outcome": report["candidate_execution"] == report["outcome_read"] == 0,
        "no_retry": report["automatic_retry"] is False,
        "request_count": report["provider_action_inference_requests"] == 7
        and report["http_health_requests"] == 3
        and report["http_identity_requests"] == 10
        and report["http_action_requests"] == 7
        and report["http_total_requests"] == 20
        and report["formal_provider_inference"] == 7,
    }
    passed = all(checks.values())
    validation = {
        "schema_version": "c3g_post_d1_c0_independent_validation_v1",
        "status": "C0_INDEPENDENT_VALIDATION_PASS" if passed else "C0_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
    }
    atomic_write_json(root / "C0_INDEPENDENT_VALIDATION.json", validation)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
