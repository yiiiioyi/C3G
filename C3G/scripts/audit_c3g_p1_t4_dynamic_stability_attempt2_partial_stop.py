#!/usr/bin/env python3
"""Audit the exact Attempt 2 prefix stopped at the first unstable parent."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
RUN = P1 / "p1_t4_dynamic_stability_preflight_attempt_2"
OUTPUT = P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_PARTIAL_STOP_AUDIT.json"
PARENTS = ("P1P-00", "P1P-01", "P1P-02")


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_ATTEMPT2_AUDIT_NOT_FRESH")
    summaries = {
        parent: json.loads(
            (RUN / f"parents/{parent}/parent_summary.json").read_text()
        )
        for parent in PARENTS
    }
    repeat_rows = {
        (parent, repeat): jsonl(
            RUN / f"parents/{parent}/repeat-{repeat}/step_rows.jsonl"
        )
        for parent in PARENTS
        for repeat in range(3)
    }
    repeat_summaries = {
        (parent, repeat): json.loads(
            (
                RUN
                / f"parents/{parent}/repeat-{repeat}/repeat_summary.json"
            ).read_text()
        )
        for parent in PARENTS
        for repeat in range(3)
    }
    next_temp = RUN / "parents/.P1P-03.attempt2.tmp"
    next_repeat_rows_path = next_temp / "repeat-0/step_rows.jsonl"
    next_repeat_summary_path = next_temp / "repeat-0/repeat_summary.json"
    next_repeat_rows = jsonl(next_repeat_rows_path)
    next_repeat_summary = json.loads(next_repeat_summary_path.read_text())
    if not all(len(rows) == 60 for rows in repeat_rows.values()):
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_ATTEMPT2_PREFIX_INCOMPLETE")

    p2_events = []
    for repeat in range(3):
        rows = repeat_rows[("P1P-02", repeat)]
        summary = repeat_summaries[("P1P-02", repeat)]
        parent_z = float(summary["parent_poses"]["black_bowl"]["position_xyz_m"][2])
        p2_events.append(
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
                        - parent_z
                    )
                    > 0.005
                ),
                "first_new_contact_step": next(
                    row["passive_step"] for row in rows if row["new_contact_classes"]
                ),
                "new_contact_classes": sorted(
                    {
                        tuple(value)
                        for row in rows
                        for value in row["new_contact_classes"]
                    }
                ),
                "maximum_bowl_translation_m": summary["gate"][
                    "maximum_bowl_translation_from_parent_m"
                ],
                "maximum_bowl_vertical_displacement_m": summary["gate"][
                    "maximum_bowl_vertical_displacement_from_parent_m"
                ],
            }
        )
    checks = {
        "exact_three_parent_prefix": sorted(
            path.parent.name
            for path in (RUN / "parents").glob("P1P-*/parent_summary.json")
        )
        == list(PARENTS),
        "nine_complete_repeats": len(repeat_rows) == 9
        and all(len(rows) == 60 for rows in repeat_rows.values()),
        "next_parent_one_unpublished_repeat": next_temp.is_dir()
        and len(next_repeat_rows) == 60
        and next_repeat_summary["pilot_parent_id"] == "P1P-03"
        and next_repeat_summary["repeat"] == 0
        and not (next_temp / "parent_summary.json").exists()
        and not (next_temp / "repeat-1").exists(),
        "full_report_absent": not (
            RUN / "P1_T4_DYNAMIC_STABILITY_PREFLIGHT_REPORT.json"
        ).exists(),
        "repeat_sequences_exact": all(
            summaries[parent]["repeat_sequence_hashes_exact"]
            for parent in PARENTS
        ),
        "first_two_stable": summaries["P1P-00"]["pass"]
        and summaries["P1P-01"]["pass"],
        "p1p02_unstable": not summaries["P1P-02"]["pass"],
        "p1p02_events_exact": all(
            event["first_support_loss_step"] == 25
            and event["first_abs_vertical_displacement_gt_5mm_step"] == 27
            and event["first_new_contact_step"] == 28
            and event["new_contact_classes"]
            == [("black_bowl", "other:table_collision")]
            for event in p2_events
        ),
        "zero_policy_candidate": all(
            row["provider_requests"] == 0 and row["candidate_execution"] == 0
            for rows in repeat_rows.values()
            for row in rows
        ),
    }
    if not all(checks.values()):
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_ATTEMPT2_AUDIT_SCENE_DRIFT")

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
        "P1P-03_repeat_0_rows": next_repeat_rows_path,
        "P1P-03_repeat_0_summary": next_repeat_summary_path,
    }
    value = {
        "schema_version": (
            "c3g_p1_t4_dynamic_stability_attempt2_partial_stop_audit_v1"
        ),
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D3-A2-R1",
            "mode": "validate",
            "verification_status": "ANALYZED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": "P1_T4_DYNAMIC_STABILITY_ATTEMPT2_PAUSED_FIRST_UNSTABLE_PARENT",
        "checks": checks,
        "completed_prefix": {
            "parents": 3,
            "parent_ids": list(PARENTS),
            "repeats": 9,
            "recorded_env_steps": 540,
            "stable_parents": ["P1P-00", "P1P-01"],
            "unstable_parents": ["P1P-02"],
            "unpublished_next_parent_repeats": 1,
            "unpublished_next_parent_recorded_env_steps": 60,
        },
        "parent_metrics": {
            parent: {
                "status": summaries[parent]["status"],
                "pass": summaries[parent]["pass"],
                "repeat_sequence_hashes_exact": summaries[parent][
                    "repeat_sequence_hashes_exact"
                ],
                "maximum_bowl_translation_m": max(
                    repeat["gate"]["maximum_bowl_translation_from_parent_m"]
                    for repeat in summaries[parent]["repeat_summaries"]
                ),
                "maximum_bowl_vertical_displacement_m": max(
                    repeat["gate"][
                        "maximum_bowl_vertical_displacement_from_parent_m"
                    ]
                    for repeat in summaries[parent]["repeat_summaries"]
                ),
            }
            for parent in PARENTS
        },
        "p1p02_repeat_events": p2_events,
        "scientific_disposition": {
            "dynamic_instability_established_for_p1p02": True,
            "candidate_or_policy_causation": False,
            "attempt2_full_18_parent_result_available": False,
            "remaining_15_parents_evaluated": False,
            "formal_k8_resume_allowed": False,
            "route": "P1_PERTURBATION_IMPLEMENTATION_REPAIR_REQUIRED",
            "interpretation": (
                "The object-only medium negative parent loses source support, "
                "exceeds the preregistered drift tolerance, and introduces a "
                "new bowl-table contact under passive action in three exact "
                "repeats. It is not a valid parent for Generator/Selector claims."
            ),
        },
        "stop": {
            "trigger": "first dynamically unstable complete parent",
            "automatic_retry": False,
            "next_parent_partial_temp": "parents/.P1P-03.attempt2.tmp",
            "next_parent_partial_repeat": {
                "pilot_parent_id": "P1P-03",
                "repeat": 0,
                "pass": next_repeat_summary["pass"],
                "formal_parent_status_available": False,
            },
        },
        "counters": {
            "confirmed_simulator_resets": 4,
            "completed_parent_env_steps": 540,
            "unpublished_partial_parent_env_steps": 60,
            "total_recorded_env_steps": 600,
            "provider_requests": 0,
            "candidate_execution": 0,
            "formal_k8_branches": 0,
            "automatic_retries": 0,
        },
        "source_sha256": {
            name: sha256_file(path) for name, path in source_paths.items()
        },
    }
    value["audit_sha256"] = sha256_json(value)
    OUTPUT.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "status": value["status"],
                "stable": "2/3",
                "route": value["scientific_disposition"]["route"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
