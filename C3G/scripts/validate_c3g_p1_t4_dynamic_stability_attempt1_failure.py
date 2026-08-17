#!/usr/bin/env python3
"""Independently validate the attempt-1 dynamic gate failure lock."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
RUN = P1 / "p1_t4_dynamic_stability_preflight_v1"
LOCK = P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_FAILURE_LOCK.json"
OUTPUT = P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_FAILURE_INDEPENDENT_VALIDATION.json"


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_ATTEMPT1_VALIDATION_NOT_FRESH")
    lock = json.loads(LOCK.read_text())
    summary_path = RUN / "parents/P1P-00/parent_summary.json"
    summary = json.loads(summary_path.read_text())
    raw_paths = sorted((RUN / "parents/P1P-00").glob("repeat-*/step_rows.jsonl"))
    rows = [jsonl(path) for path in raw_paths]
    classes = {
        tuple(sorted((pair["object_a"], pair["object_b"])))
        for repeat in rows
        for row in repeat
        for pair in row["unexpected_collision_pairs"]
    }
    checks = {
        "self_hash": sha256_json(
            {
                key: value
                for key, value in lock.items()
                if key != "failure_lock_sha256"
            }
        )
        == lock["failure_lock_sha256"],
        "raw_3x60": len(rows) == 3 and all(len(repeat) == 60 for repeat in rows),
        "raw_repeat_exact": len(
            {repeat["sequence_sha256"] for repeat in summary["repeat_summaries"]}
        )
        == 1,
        "raw_support_exact": all(
            row["bowl_ramekin_support_contact"] for repeat in rows for row in repeat
        ),
        "raw_no_terminal": all(
            not row["terminal"] and not row["task_success"]
            for repeat in rows
            for row in repeat
        ),
        "misclassified_support_exact": classes
        == {("other:cookies_1_g1", "plate")}
        and all(row["unexpected_collision_pairs"] for repeat in rows for row in repeat),
        "drift_below_threshold": lock["p1p00_descriptive_evidence"][
            "maximum_bowl_translation_m"
        ]
        < 0.005
        and lock["p1p00_descriptive_evidence"][
            "maximum_bowl_vertical_displacement_m"
        ]
        < 0.005,
        "formal_result_void": lock["scientific_disposition"][
            "attempt1_formal_result_void"
        ]
        and not lock["scientific_disposition"][
            "p1p00_dynamic_instability_established"
        ],
        "prefix_and_temp_exact": not (
            RUN / "P1_T4_DYNAMIC_STABILITY_PREFLIGHT_REPORT.json"
        ).exists()
        and (RUN / "parents/.P1P-01.tmp").is_dir()
        and not any((RUN / "parents/.P1P-01.tmp").iterdir()),
        "zero_policy_retry": lock["counters"]["provider_requests"] == 0
        and lock["counters"]["candidate_execution"] == 0
        and lock["counters"]["automatic_retries"] == 0,
        "source_hashes": all(
            sha256_file(
                {
                    "t0": P1 / "P1_T4_DYNAMIC_STABILITY_EXECUTION_T0.json",
                    "t0_validation": P1
                    / "P1_T4_DYNAMIC_STABILITY_EXECUTION_T0_INDEPENDENT_VALIDATION.json",
                    "runner": ROOT
                    / "scripts/run_c3g_p1_t4_dynamic_stability_preflight.py",
                    "parent_summary": summary_path,
                    "launch_log": P1 / "P1_T4_DYNAMIC_STABILITY_LAUNCH.log",
                    **{
                        f"repeat_{index}_rows": path
                        for index, path in enumerate(raw_paths)
                    },
                }[name]
            )
            == digest
            for name, digest in lock["source_sha256"].items()
        ),
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_p1_t4_dynamic_stability_attempt1_failure_validation_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D3-A1-V",
            "mode": "validate",
            "verification_status": "VERIFIED" if passed == len(checks) else "FAILED",
        },
        "status": "PASS" if passed == len(checks) else "FAIL",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_requests": 0,
        "candidate_execution": 0,
    }
    OUTPUT.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": value["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
