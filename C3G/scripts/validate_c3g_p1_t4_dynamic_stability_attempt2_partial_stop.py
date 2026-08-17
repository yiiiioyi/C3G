#!/usr/bin/env python3
"""Independently validate the stopped Attempt 2 three-parent prefix."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
RUN = P1 / "p1_t4_dynamic_stability_preflight_attempt_2"
AUDIT = P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_PARTIAL_STOP_AUDIT.json"
OUTPUT = (
    P1
    / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_PARTIAL_STOP_INDEPENDENT_VALIDATION_V2.json"
)
PARENTS = ("P1P-00", "P1P-01", "P1P-02")


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit(
            "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_PARTIAL_VALIDATION_NOT_FRESH"
        )
    audit = json.loads(AUDIT.read_text())
    source_paths = {
        "repair_protocol": P1
        / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_PROTOCOL_V1.json",
        "repair_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_GATE_REPAIR_INDEPENDENT_VALIDATION.json",
        "attempt2_t0": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0.json",
        "attempt2_t0_validation": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_EXECUTION_T0_INDEPENDENT_VALIDATION.json",
        "attempt2_runner": ROOT
        / "scripts/run_c3g_p1_t4_dynamic_stability_preflight_attempt2.py",
        "recovery_launch_log": P1
        / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_RECOVERY_LAUNCH.log",
        **{
            f"{parent}_summary": RUN / f"parents/{parent}/parent_summary.json"
            for parent in PARENTS
        },
        **{
            f"{parent}_repeat_{repeat}_rows": (
                RUN / f"parents/{parent}/repeat-{repeat}/step_rows.jsonl"
            )
            for parent in PARENTS
            for repeat in range(3)
        },
        "P1P-03_repeat_0_rows": (
            RUN
            / "parents/.P1P-03.attempt2.tmp/repeat-0/step_rows.jsonl"
        ),
        "P1P-03_repeat_0_summary": (
            RUN
            / "parents/.P1P-03.attempt2.tmp/repeat-0/repeat_summary.json"
        ),
    }
    raw_events = []
    all_rows = []
    sequence_exact = True
    statuses = {}
    for parent in PARENTS:
        parent_summary = json.loads(
            (RUN / f"parents/{parent}/parent_summary.json").read_text()
        )
        statuses[parent] = parent_summary["pass"]
        sequence_exact &= len(
            {
                repeat["sequence_sha256"]
                for repeat in parent_summary["repeat_summaries"]
            }
        ) == 1
        for repeat in range(3):
            path = RUN / f"parents/{parent}/repeat-{repeat}/step_rows.jsonl"
            rows = jsonl(path)
            all_rows.extend(rows)
            if parent != "P1P-02":
                continue
            summary = json.loads(
                (
                    RUN
                    / f"parents/{parent}/repeat-{repeat}/repeat_summary.json"
                ).read_text()
            )
            origin = np.asarray(
                summary["parent_poses"]["black_bowl"]["position_xyz_m"],
                dtype=np.float64,
            )
            raw_events.append(
                {
                    "repeat": repeat,
                    "first_support_loss_step": next(
                        row["passive_step"]
                        for row in rows
                        if not row["bowl_ramekin_support_contact"]
                    ),
                    "first_abs_vertical_displacement_gt_5mm_step": next(
                        row["passive_step"]
                        for row in rows
                        if abs(
                            float(
                                row["poses"]["black_bowl"]["position_xyz_m"][2]
                            )
                            - origin[2]
                        )
                        > 0.005
                    ),
                    "first_new_contact_step": next(
                        row["passive_step"]
                        for row in rows
                        if row["new_contact_classes"]
                    ),
                    "new_contact_classes": [
                        list(value)
                        for value in sorted(
                            {
                                tuple(value)
                                for row in rows
                                for value in row["new_contact_classes"]
                            }
                        )
                    ],
                    "maximum_bowl_translation_m": summary["gate"][
                        "maximum_bowl_translation_from_parent_m"
                    ],
                    "maximum_bowl_vertical_displacement_m": summary["gate"][
                        "maximum_bowl_vertical_displacement_from_parent_m"
                    ],
                }
            )
    checks = {
        "audit_self_hash": sha256_json(
            {key: value for key, value in audit.items() if key != "audit_sha256"}
        )
        == audit["audit_sha256"],
        "source_hashes": audit["source_sha256"]
        == {name: sha256_file(path) for name, path in source_paths.items()},
        "three_parent_prefix": audit["completed_prefix"]["parent_ids"]
        == list(PARENTS)
        and audit["completed_prefix"]["recorded_env_steps"] == 540,
        "raw_9x60": len(all_rows) == 540,
        "statuses_recomputed": statuses
        == {"P1P-00": True, "P1P-01": True, "P1P-02": False},
        "repeat_sequences_exact": sequence_exact,
        "p1p02_events_recomputed": raw_events
        == audit["p1p02_repeat_events"],
        "zero_policy_candidate": all(
            row["provider_requests"] == 0 and row["candidate_execution"] == 0
            for row in all_rows
        ),
        "partial_not_full": not (
            RUN / "P1_T4_DYNAMIC_STABILITY_PREFLIGHT_REPORT.json"
        ).exists()
        and not audit["scientific_disposition"][
            "attempt2_full_18_parent_result_available"
        ],
        "next_temp_preserved": (
            RUN
            / "parents/.P1P-03.attempt2.tmp/repeat-0/step_rows.jsonl"
        ).is_file()
        and len(
            jsonl(
                RUN
                / "parents/.P1P-03.attempt2.tmp/repeat-0/step_rows.jsonl"
            )
        )
        == 60
        and not (
            RUN / "parents/.P1P-03.attempt2.tmp/parent_summary.json"
        ).exists()
        and not (
            RUN / "parents/.P1P-03.attempt2.tmp/repeat-1"
        ).exists(),
        "total_recorded_steps_exact": audit["counters"][
            "total_recorded_env_steps"
        ]
        == 600
        and audit["completed_prefix"]["unpublished_next_parent_repeats"] == 1,
        "fail_closed_route": audit["scientific_disposition"]["route"]
        == "P1_PERTURBATION_IMPLEMENTATION_REPAIR_REQUIRED"
        and not audit["scientific_disposition"]["formal_k8_resume_allowed"],
    }
    passed = sum(checks.values())
    report = {
        "schema_version": (
            "c3g_p1_t4_dynamic_stability_attempt2_partial_validation_v2"
        ),
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D3-A2-R1-V",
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
    OUTPUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "checks": f"{passed}/{len(checks)}"}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
