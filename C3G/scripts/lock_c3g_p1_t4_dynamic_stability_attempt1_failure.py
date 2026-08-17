#!/usr/bin/env python3
"""Lock the interrupted attempt-1 gate-classification failure without retrying."""

from __future__ import annotations

import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
RUN = P1 / "p1_t4_dynamic_stability_preflight_v1"
LOCK = P1 / "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_FAILURE_LOCK.json"


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    if LOCK.exists():
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_ATTEMPT1_LOCK_NOT_FRESH")
    summary_path = RUN / "parents/P1P-00/parent_summary.json"
    summary = json.loads(summary_path.read_text())
    raw_paths = sorted((RUN / "parents/P1P-00").glob("repeat-*/step_rows.jsonl"))
    rows_by_repeat = [jsonl(path) for path in raw_paths]
    unexpected_classes = sorted(
        {
            tuple(sorted((pair["object_a"], pair["object_b"])))
            for rows in rows_by_repeat
            for row in rows
            for pair in row["unexpected_collision_pairs"]
        }
    )
    checks = {
        "exact_completed_prefix": len(raw_paths) == 3
        and all(len(rows) == 60 for rows in rows_by_repeat),
        "only_p1p00_published": sorted(
            path.parent.name
            for path in (RUN / "parents").glob("P1P-*/parent_summary.json")
        )
        == ["P1P-00"],
        "next_parent_empty_temp_preserved": (
            RUN / "parents/.P1P-01.tmp"
        ).is_dir()
        and not any((RUN / "parents/.P1P-01.tmp").iterdir()),
        "formal_report_absent": not (
            RUN / "P1_T4_DYNAMIC_STABILITY_PREFLIGHT_REPORT.json"
        ).exists(),
        "repeat_sequences_exact": summary["repeat_sequence_hashes_exact"],
        "kinematic_gates_pass": all(
            all(
                repeat["gate"]["checks"][name]
                for name in (
                    "maximum_bowl_translation",
                    "maximum_bowl_vertical_displacement",
                    "maximum_source_support_translation",
                    "maximum_goal_support_translation",
                    "support_contact_every_step",
                    "no_terminal_or_success",
                    "restore_exact",
                    "step_count_exact",
                )
            )
            for repeat in summary["repeat_summaries"]
        ),
        "only_collision_gate_fails": all(
            not repeat["gate"]["checks"]["no_non_support_collision"]
            for repeat in summary["repeat_summaries"]
        ),
        "misclassified_class_exact": unexpected_classes
        == [("other:cookies_1_g1", "plate")],
        "zero_policy_candidate": all(
            row["provider_requests"] == 0 and row["candidate_execution"] == 0
            for rows in rows_by_repeat
            for row in rows
        ),
    }
    if not all(checks.values()):
        raise SystemExit("P1_T4_DYNAMIC_STABILITY_ATTEMPT1_SCENE_DRIFT")
    value = {
        "schema_version": "c3g_p1_t4_dynamic_stability_attempt1_failure_lock_v1",
        "material_passport": {
            "experiment_id": "C3G-P1-T4-D3-A1",
            "mode": "run",
            "verification_status": "FAILURE_LOCKED_PENDING_INDEPENDENT_VALIDATION",
        },
        "status": "P1_T4_DYNAMIC_STABILITY_ATTEMPT1_IMPLEMENTATION_FAILURE_LOCKED",
        "failure_class": "BASELINE_SUPPORT_CONTACT_MISCLASSIFIED",
        "checks": checks,
        "completed_prefix": {
            "parents": 1,
            "parent_ids": ["P1P-00"],
            "repeats": 3,
            "recorded_env_steps": 180,
            "repeat_sequence_hashes_exact": True,
        },
        "p1p00_descriptive_evidence": {
            "maximum_bowl_translation_m": max(
                repeat["gate"]["maximum_bowl_translation_from_parent_m"]
                for repeat in summary["repeat_summaries"]
            ),
            "maximum_bowl_vertical_displacement_m": max(
                repeat["gate"]["maximum_bowl_vertical_displacement_from_parent_m"]
                for repeat in summary["repeat_summaries"]
            ),
            "support_contact_every_step": True,
            "terminal_or_success_steps": 0,
            "unexpected_semantic_contact_classes": [
                list(value) for value in unexpected_classes
            ],
            "formal_dynamic_status_valid": False,
        },
        "interruption": {
            "reason": (
                "Stopped after first complete parent when a pre-existing "
                "cookies-on-plate support relation was classified as a "
                "non-support collision."
            ),
            "automatic_retry": False,
            "next_parent_empty_temp_preserved": "parents/.P1P-01.tmp",
        },
        "scientific_disposition": {
            "attempt1_formal_result_void": True,
            "p1p00_dynamic_instability_established": False,
            "remaining_17_parents_evaluated": False,
            "repair_required": (
                "Freeze allowed contact semantics from the candidate-blind "
                "parent baseline, then obtain explicit retry authorization."
            ),
            "route": "P1_T4_DYNAMIC_STABILITY_GATE_IMPLEMENTATION_REPAIR_REQUIRED",
        },
        "counters": {
            "confirmed_completed_simulator_resets": 1,
            "second_reset_may_have_been_in_progress": True,
            "recorded_env_steps": 180,
            "provider_requests": 0,
            "candidate_execution": 0,
            "formal_k8_branches": 0,
            "automatic_retries": 0,
        },
        "source_sha256": {
            "t0": sha256_file(P1 / "P1_T4_DYNAMIC_STABILITY_EXECUTION_T0.json"),
            "t0_validation": sha256_file(
                P1 / "P1_T4_DYNAMIC_STABILITY_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
            ),
            "runner": sha256_file(
                ROOT / "scripts/run_c3g_p1_t4_dynamic_stability_preflight.py"
            ),
            "parent_summary": sha256_file(summary_path),
            "launch_log": sha256_file(P1 / "P1_T4_DYNAMIC_STABILITY_LAUNCH.log"),
            **{
                f"repeat_{index}_rows": sha256_file(path)
                for index, path in enumerate(raw_paths)
            },
        },
    }
    value["failure_lock_sha256"] = sha256_json(value)
    LOCK.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "status": value["status"],
                "recorded_env_steps": 180,
                "automatic_retry": False,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
