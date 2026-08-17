#!/usr/bin/env python3
"""Run the fixed synthetic opportunity hand-check (never a formal audit)."""

from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
from pathlib import Path
from typing import Any

from c3g.metrics.opportunity import OpportunityPoolRecord, compute_opportunity_metrics
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_file, sha256_json


def build_handcheck_fixture() -> tuple[OpportunityPoolRecord, ...]:
    families = ("base", "temporal_noise", "structured_pose", "gripper_timing")
    return (
        OpportunityPoolRecord(
            "synthetic-rescue",
            (False, True, False, False),
            families,
            ("r-a", "r-b", "r-b", "r-d"),
            (True, True, True, True),
        ),
        OpportunityPoolRecord(
            "synthetic-base-only",
            (True, False, False, False),
            families,
            ("b-a", "b-b", "b-c", "b-d"),
            (True, True, False, True),
        ),
        OpportunityPoolRecord(
            "synthetic-all-fail",
            (False, False, False, False),
            families,
            ("f-a", "f-b", "f-c", "f-d"),
            (True, True, True, True),
        ),
        OpportunityPoolRecord(
            "synthetic-all-success",
            (True, True, True, True),
            families,
            ("s-a", "s-b", "s-c", "s-d"),
            (True, True, True, True),
        ),
    )


def _assert_equal(actual: Any, expected: Any, path: str = "metrics") -> None:
    if isinstance(expected, dict):
        if set(actual) != set(expected):
            raise RuntimeError(f"{path} keys differ from hand calculation")
        for key, value in expected.items():
            _assert_equal(actual[key], value, f"{path}.{key}")
    elif isinstance(expected, float):
        if not math.isclose(float(actual), expected, rel_tol=0.0, abs_tol=1e-12):
            raise RuntimeError(f"{path}: observed {actual!r}, expected {expected!r}")
    elif actual != expected:
        raise RuntimeError(f"{path}: observed {actual!r}, expected {expected!r}")


def _write_artifact(output_dir: Path, metrics: dict, labels: list[str], seed: int) -> dict:
    temporary = output_dir.parent / f".{output_dir.name}.tmp"
    if temporary.exists():
        shutil.rmtree(temporary)
    temporary.mkdir(parents=True)
    metrics_path = temporary / "mock_opportunity_metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    with (temporary / "mock_opportunity_metrics.csv").open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.writer(handle)
        writer.writerow(("metric", "value"))
        for key in (
            "pool_count",
            "candidate_budget_k",
            "base_success",
            "oracle_at_k",
            "opportunity_at_k",
            "opportunity_denominator",
            "successful_candidates_mean",
            "duplicate_ratio",
            "safety_rejection_rate",
        ):
            writer.writerow((key, metrics[key]))

    (temporary / "MOCK_OPPORTUNITY_HANDCHECK.md").write_text(
        "# Mock Opportunity Hand-check\n\n"
        "Status: PASS (synthetic fixture only; not for paper).\n\n"
        "| Metric | Hand calculation |\n|---|---:|\n"
        f"| Base Success | {metrics['base_success']:.4f} |\n"
        f"| Oracle@4 | {metrics['oracle_at_k']:.4f} |\n"
        f"| Opportunity@4 | {metrics['opportunity_at_k']:.4f} (n={metrics['opportunity_denominator']}) |\n"
        f"| Successful candidates mean | {metrics['successful_candidates_mean']:.4f} |\n"
        f"| Duplicate ratio | {metrics['duplicate_ratio']:.4f} |\n"
        f"| Safety rejection rate | {metrics['safety_rejection_rate']:.4f} |\n",
        encoding="utf-8",
    )
    files = {
        path.name: sha256_file(path)
        for path in sorted(temporary.iterdir())
        if path.is_file()
    }
    manifest = {
        "status": "PASS",
        "audit_scope": "synthetic_mock_handcheck_only",
        "formal_opportunity_audit": False,
        "seed": seed,
        "debug_labels": labels,
        "file_sha256": files,
        "metrics_sha256": sha256_json(metrics),
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    (temporary / "mock_opportunity_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary.replace(output_dir)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-parent-states", type=int, required=True)
    parser.add_argument("--max-branches", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    assert_cpu_only(config_device="cpu")
    config = json.loads(args.config.read_text(encoding="utf-8"))
    required = (
        config["max_parent_states"],
        config["max_branches"],
        config["fixture_seed"],
    )
    observed = (args.max_parent_states, args.max_branches, args.seed)
    if observed != required:
        raise RuntimeError(
            "mock hand-check requires the exact registered parent/branch/seed fixture"
        )

    metrics = compute_opportunity_metrics(build_handcheck_fixture(), k=args.max_branches).to_dict()
    _assert_equal(metrics, config["expected_metrics"])
    result = {
        "status": "PASS",
        "scope": "synthetic_mock_handcheck_only",
        "formal_opportunity_audit": False,
        "metrics": metrics,
        "debug_labels": config["artifact_labels"],
    }
    if args.dry_run:
        result["written"] = False
        print(json.dumps(result, sort_keys=True))
        return 0
    if args.output_dir.exists():
        if not args.resume:
            raise RuntimeError("output exists; pass --resume to validate it")
        manifest_path = args.output_dir / "mock_opportunity_manifest.json"
        metrics_path = args.output_dir / "mock_opportunity_metrics.json"
        if not manifest_path.is_file() or not metrics_path.is_file():
            raise RuntimeError("resume artifact is incomplete")
        stored_metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        _assert_equal(stored_metrics, config["expected_metrics"])
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("metrics_sha256") != sha256_json(stored_metrics):
            raise RuntimeError("resume metrics hash mismatch")
        result.update({"written": False, "manifest_sha256": manifest["manifest_sha256"]})
    else:
        manifest = _write_artifact(
            args.output_dir, metrics, list(config["artifact_labels"]), args.seed
        )
        result.update({"written": True, "manifest_sha256": manifest["manifest_sha256"]})
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
