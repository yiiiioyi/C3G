#!/usr/bin/env python3
"""Aggregate the frozen 330 + 19 + 275 M4 matrix without model training."""
from __future__ import annotations

import json
import os
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
ATTEMPT = M4 / "suffix_execution_after_service_recovery_v1"
SUFFIX_EXECUTION = ATTEMPT / "execution"
EXPECTED_IDENTITY = (
    "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
)

import sys

sys.path.insert(0, str(ROOT))
from c3g.utils.hashing import sha256_file, sha256_json


def load(path: Path):
    return json.loads(path.read_text())


def rows(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def coord(value):
    return (
        int(value["canonical_row"]),
        int(value["candidate_index"]),
        int(value["repeat"]),
    )


def atomic_bytes(path: Path, payload: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def atomic_json(path: Path, value):
    atomic_bytes(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def atomic_jsonl(path: Path, values):
    atomic_bytes(
        path,
        b"".join(
            (json.dumps(value, sort_keys=True) + "\n").encode()
            for value in values
        ),
    )


def branch_label(base_side: str, candidate: int, success: bool) -> str:
    if candidate == 0:
        return "BASE_ANCHOR_SUCCESS" if success else "BASE_ANCHOR_FAILURE"
    if base_side == "BASE_FAILURE":
        return "RESCUE" if success else "SAME_FAILURE"
    return "SAME_SUCCESS" if success else "HARM"


def main():
    completion = load(ATTEMPT / "M4_SUFFIX_EXECUTION_COMPLETION.json")
    plan = load(ATTEMPT / "M4_SUFFIX_EXECUTION_PLAN.json")
    if (
        completion["status"]
        != "M4_SUFFIX_EXECUTION_275_COMPLETE_PENDING_AGGREGATION"
        or completion["completed_suffix"] != 275
        or completion["infrastructure_failures"]
        or completion["action_rejections"]
        or completion["post_terminal_env_steps"]
        or completion["post_terminal_provider_requests"]
        or completion["automatic_retry"]
        or not (
            sha256_json(
                {
                    key: item
                    for key, item in completion.items()
                    if key != "completion_sha256"
                }
            )
            == completion["completion_sha256"]
        )
    ):
        raise RuntimeError("275 suffix completion is not canonical PASS")
    prohibited_outputs = [
        M4 / "C3G_Q2_R1_M4_DATASET.json",
        M4 / "C3G_Q2_R1_M4_BRANCH_ROWS.jsonl",
        M4 / "C3G_Q2_R1_M4_ARM_ROWS.jsonl",
        M4 / "C3G_Q2_R1_M4_PARENT_SUMMARY.json",
        M4 / "C3G_Q2_R1_M4_REPORT.json",
        M4 / "C3G_Q2_R1_M4_REPORT.md",
        M4 / "C3G_Q2_R1_M4_MANIFEST.json",
    ]
    if any(path.exists() for path in prohibited_outputs):
        raise RuntimeError("formal M4 aggregation output is not fresh")

    inventory = load(M4 / "C3G_Q2_R1_M4_PARENT_INVENTORY.json")
    parents = {int(item["canonical_row"]): item for item in inventory["rows"]}
    mapping = rows(M4 / "C3G_Q2_R1_M4_MAPPING.jsonl")
    mapping_by = {
        (int(item["canonical_row"]), int(item["candidate_index"])): item
        for item in mapping
    }
    reuse = load(M4 / "C3G_Q2_R1_M4_REUSE_AUDIT.json")
    reuse_by = {coord(item): item for item in reuse["accepted_rows"]}
    scene = load(M4 / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE.json")
    prefix_by = {coord(item): item for item in scene["prefix_rows"]}
    suffix_rows = rows(SUFFIX_EXECUTION / "M4_SUFFIX_BRANCH_ROWS.jsonl")
    suffix_by = {coord(item): item for item in suffix_rows}
    if (
        len(reuse_by) != 330
        or len(prefix_by) != 19
        or len(suffix_by) != 275
        or (set(reuse_by) & set(prefix_by))
        or (set(reuse_by) & set(suffix_by))
        or (set(prefix_by) & set(suffix_by))
    ):
        raise RuntimeError("formal provenance sets are not disjoint 330+19+275")

    formal = []
    source_counts = Counter()
    m1_cache = {}
    for coordinate in mapping:
        parent = int(coordinate["canonical_row"])
        candidate = int(coordinate["candidate_index"])
        for repeat in range(3):
            key = (parent, candidate, repeat)
            parent_row = parents[parent]
            if key in reuse_by:
                provenance = reuse_by[key]
                source_counts["reuse"] += 1
                if provenance["source_kind"] == "M1_FORMAL":
                    source_file = ROOT / provenance["source_formal_rows_file"]
                    if source_file not in m1_cache:
                        m1_cache[source_file] = rows(source_file)
                    row = dict(
                        m1_cache[source_file][
                            int(provenance["source_formal_row_index"])
                        ]
                    )
                else:
                    source_directory = ROOT / provenance["source_directory"]
                    base = load(source_directory / "branch_summary.json")
                    row = {
                        "schema_version": "c3g_q2_r1_m4_base_reuse_v1",
                        "status": "COMPLETE_READ_ONLY_BASE_REUSE",
                        "branch_id": (
                            f"oc-row-{parent:02d}-candidate-00-repeat-{repeat}"
                        ),
                        "family_id": "OBJECT_CENTRIC_GEOMETRY_K8",
                        "canonical_row": parent,
                        "candidate_index": 0,
                        "repeat": repeat,
                        "split": "discovery",
                        "base_side": parent_row["base_side"],
                        "terminal_success": bool(base["terminal_success"]),
                        "termination_reason": base["termination_reason"],
                        "final_environment_timestep": int(base["terminal_timestep"]),
                        "maximum_reached_stage": base["maximum_reached_stage"],
                        "parent_state_closure_sha256": parent_row[
                            "parent_state_closure_sha256"
                        ],
                        "parent_observation_sha256": parent_row[
                            "parent_observation_sha256"
                        ],
                        "mapping_coordinate_sha256": coordinate[
                            "m4_coordinate_sha256"
                        ],
                        "maximum_intervention_duration": 0,
                        "intervention_steps_executed": 0,
                        "simulator_reset_count": 0,
                        "simulator_step_count": 0,
                        "provider_request_count": 0,
                        "post_terminal_env_step_count": 0,
                        "post_terminal_provider_request_count": 0,
                        "service_identity_sha256": EXPECTED_IDENTITY,
                        "service_identity_drift": False,
                        "automatic_retry": False,
                        "infrastructure_failure": False,
                        "action_rejection": False,
                        "evidence_mode": "READ_ONLY_REUSE",
                        "action_sequence_hash": base["action_sequence_hash"],
                    }
                row.update(
                    {
                        "m4_schema_version": "c3g_q2_r1_m4_formal_branch_v1",
                        "m4_provenance": "EXACT_REUSE",
                        "m4_reuse_source_kind": provenance["source_kind"],
                        "m4_source_directory": provenance["source_directory"],
                        "m4_source_branch_summary_sha256": provenance[
                            "branch_summary_sha256"
                        ],
                        "m4_source_branch_manifest_sha256": provenance[
                            "branch_manifest_sha256"
                        ],
                        "quarter_checkpoint_status": provenance[
                            "quarter_checkpoint_status"
                        ],
                    }
                )
            elif key in prefix_by:
                source_counts["attempt1_prefix"] += 1
                provenance = prefix_by[key]
                source_directory = ROOT / provenance["directory"]
                row = load(source_directory / "branch_summary.json")
                row.update(
                    {
                        "m4_schema_version": "c3g_q2_r1_m4_formal_branch_v1",
                        "m4_provenance": "ATTEMPT1_COMPLETE_PREFIX",
                        "m4_source_directory": provenance["directory"],
                        "m4_source_branch_summary_sha256": provenance[
                            "files_sha256"
                        ]["branch_summary.json"],
                        "m4_source_branch_manifest_sha256": provenance[
                            "files_sha256"
                        ]["branch_manifest.json"],
                        "quarter_checkpoint_status": "AVAILABLE_025",
                    }
                )
            elif key in suffix_by:
                source_counts["suffix"] += 1
                row = dict(suffix_by[key])
                row.update(
                    {
                        "m4_schema_version": "c3g_q2_r1_m4_formal_branch_v1",
                        "m4_provenance": "SUFFIX_RECOVERY_NEW",
                        "quarter_checkpoint_status": "AVAILABLE_025",
                    }
                )
            else:
                raise RuntimeError(f"missing formal coordinate: {key}")
            row.update(
                {
                    "canonical_row": parent,
                    "candidate_index": candidate,
                    "repeat": repeat,
                    "split": "discovery",
                    "base_side": parent_row["base_side"],
                    "family_id": "OBJECT_CENTRIC_GEOMETRY_K8",
                    "formal_fraction": 0.5,
                    "m4_mapping_coordinate_sha256": coordinate[
                        "m4_coordinate_sha256"
                    ],
                    "service_identity_sha256": EXPECTED_IDENTITY,
                    "branch_label": branch_label(
                        parent_row["base_side"],
                        candidate,
                        bool(row["terminal_success"]),
                    ),
                }
            )
            formal.append(row)

    if len(formal) != 624 or source_counts != {
        "reuse": 330,
        "attempt1_prefix": 19,
        "suffix": 275,
    }:
        raise RuntimeError("formal branch aggregation count mismatch")
    groups = defaultdict(list)
    for row in formal:
        groups[(row["canonical_row"], row["candidate_index"])].append(row)
    arms = []
    for (parent, candidate), repeats in sorted(groups.items()):
        repeats = sorted(repeats, key=lambda row: row["repeat"])
        outcomes = [bool(row["terminal_success"]) for row in repeats]
        label_values = [row["branch_label"] for row in repeats]
        stable = (
            len(repeats) == 3
            and {row["repeat"] for row in repeats} == {0, 1, 2}
            and len(set(outcomes)) == 1
            and len(set(label_values)) == 1
        )
        label = "UNSTABLE" if not stable else label_values[0]
        arms.append(
            {
                "schema_version": "c3g_q2_r1_m4_arm_v1",
                "canonical_row": parent,
                "candidate_index": candidate,
                "family_id": "OBJECT_CENTRIC_GEOMETRY_K8",
                "base_side": parents[parent]["base_side"],
                "repeat_count": len(repeats),
                "repeat_outcomes": outcomes,
                "repeat_labels": label_values,
                "stable": stable,
                "stable_label": label,
                "terminal_success": outcomes[0] if stable else None,
                "branch_coordinates": [
                    {
                        "canonical_row": parent,
                        "candidate_index": candidate,
                        "repeat": row["repeat"],
                    }
                    for row in repeats
                ],
                "branch_action_sequence_hashes": [
                    row["action_sequence_hash"] for row in repeats
                ],
                "service_identity_sha256": EXPECTED_IDENTITY,
                "fraction": 0.5,
            }
        )

    arm_by = {
        (row["canonical_row"], row["candidate_index"]): row for row in arms
    }
    parent_summaries = []
    for parent in sorted(parents):
        base_side = parents[parent]["base_side"]
        candidate_arms = [arm_by[(parent, candidate)] for candidate in range(1, 8)]
        rescue = [
            arm["candidate_index"]
            for arm in candidate_arms
            if arm["stable_label"] == "RESCUE"
        ]
        harm = [
            arm["candidate_index"]
            for arm in candidate_arms
            if arm["stable_label"] == "HARM"
        ]
        same_success = [
            arm["candidate_index"]
            for arm in candidate_arms
            if arm["stable_label"] == "SAME_SUCCESS"
        ]
        same_failure = [
            arm["candidate_index"]
            for arm in candidate_arms
            if arm["stable_label"] == "SAME_FAILURE"
        ]
        unstable = [
            arm["candidate_index"]
            for arm in candidate_arms
            if arm["stable_label"] == "UNSTABLE"
        ]
        parent_summaries.append(
            {
                "canonical_row": parent,
                "base_side": base_side,
                "geometry_bin": parents[parent]["geometry_bin"],
                "geometry_fingerprint": parents[parent]["geometry_fingerprint"],
                "stable_rescue_candidates": rescue,
                "stable_rescue_candidate_count": len(rescue),
                "stable_harm_candidates": harm,
                "stable_harm_candidate_count": len(harm),
                "stable_same_success_candidates": same_success,
                "stable_same_success_candidate_count": len(same_success),
                "stable_same_failure_candidates": same_failure,
                "stable_same_failure_candidate_count": len(same_failure),
                "unstable_candidates": unstable,
                "opportunity_at_8": bool(rescue) if base_side == "BASE_FAILURE" else None,
                "oracle_at_8": bool(rescue) if base_side == "BASE_FAILURE" else None,
                "best_candidates": rescue if base_side == "BASE_FAILURE" else same_success,
                "best_family": (
                    "OBJECT_CENTRIC_GEOMETRY_K8"
                    if (rescue if base_side == "BASE_FAILURE" else same_success)
                    else None
                ),
                "candidate_1_label": arm_by[(parent, 1)]["stable_label"],
                "parent_specific_best_candidate": (
                    min(rescue) if base_side == "BASE_FAILURE" and rescue else None
                ),
                "all_candidate_failure": (
                    len(rescue) == 0 if base_side == "BASE_FAILURE" else None
                ),
                "forced_intervention_harm_rate": (
                    len(harm) / 7 if base_side == "BASE_SUCCESS" else None
                ),
                "keep_base_necessity": (
                    bool(harm) if base_side == "BASE_SUCCESS" else None
                ),
                "must_abstain": (
                    len(harm) == 7 if base_side == "BASE_SUCCESS" else None
                ),
                "all_candidates_safe": (
                    len(harm) == 0 if base_side == "BASE_SUCCESS" else None
                ),
            }
        )

    failure_parents = [
        row for row in parent_summaries if row["base_side"] == "BASE_FAILURE"
    ]
    success_parents = [
        row for row in parent_summaries if row["base_side"] == "BASE_SUCCESS"
    ]
    candidate_summary = {}
    for candidate in range(1, 8):
        rescued = [
            row["canonical_row"]
            for row in failure_parents
            if arm_by[(row["canonical_row"], candidate)]["stable_label"] == "RESCUE"
        ]
        harmed = [
            row["canonical_row"]
            for row in success_parents
            if arm_by[(row["canonical_row"], candidate)]["stable_label"] == "HARM"
        ]
        same_success = [
            row["canonical_row"]
            for row in success_parents
            if arm_by[(row["canonical_row"], candidate)]["stable_label"]
            == "SAME_SUCCESS"
        ]
        candidate_summary[str(candidate)] = {
            "stable_rescue_failure_parents": rescued,
            "stable_rescue_failure_parent_count": len(rescued),
            "stable_harm_success_parents": harmed,
            "stable_harm_success_parent_count": len(harmed),
            "stable_same_success_parents": same_success,
            "stable_same_success_parent_count": len(same_success),
        }
    strongest_candidate = max(
        range(1, 8),
        key=lambda candidate: (
            candidate_summary[str(candidate)]["stable_rescue_failure_parent_count"],
            -candidate_summary[str(candidate)]["stable_harm_success_parent_count"],
            -candidate,
        ),
    )
    for row in parent_summaries:
        row["strongest_fixed_candidate"] = strongest_candidate
        row["strongest_fixed_candidate_label"] = arm_by[
            (row["canonical_row"], strongest_candidate)
        ]["stable_label"]
        row["successful_nonbase_arm_count"] = (
            row["stable_rescue_candidate_count"]
            if row["base_side"] == "BASE_FAILURE"
            else row["stable_same_success_candidate_count"]
        )
    rescueable = [
        row["canonical_row"]
        for row in failure_parents
        if row["stable_rescue_candidate_count"] > 0
    ]
    parent_specific = [
        row["canonical_row"]
        for row in failure_parents
        if row["stable_rescue_candidate_count"] > 0
        and arm_by[(row["canonical_row"], strongest_candidate)]["stable_label"]
        != "RESCUE"
    ]
    candidate_dependent = [
        row["canonical_row"]
        for row in failure_parents
        if 0 < row["stable_rescue_candidate_count"] < 7
    ]
    universal_candidates = [
        candidate
        for candidate in range(1, 8)
        if candidate_summary[str(candidate)]["stable_rescue_failure_parent_count"]
        == 13
        and candidate_summary[str(candidate)]["stable_harm_success_parent_count"]
        == 0
    ]
    label_counts = Counter(
        row["stable_label"] for row in arms if row["candidate_index"] > 0
    )
    dataset = {
        "schema_version": "c3g_q2_r1_m4_dataset_v1",
        "status": "C3G_Q2_R1_M4_FORMAL_DISCOVERY_DATASET_READY_FOR_VALIDATION",
        "parent_count": 26,
        "arm_count": 208,
        "branch_count": 624,
        "provenance_counts": dict(source_counts),
        "stable_arm_count": sum(row["stable"] for row in arms),
        "unstable_arm_count": sum(not row["stable"] for row in arms),
        "nonbase_label_counts": dict(sorted(label_counts.items())),
        "generator": "GENERATOR_V1",
        "family_id": "OBJECT_CENTRIC_GEOMETRY_K8",
        "k": 8,
        "fraction": 0.5,
        "repeats": 3,
        "service_identity_sha256": EXPECTED_IDENTITY,
        "branch_rows_sha256": None,
        "arm_rows_sha256": None,
        "parent_summary_sha256": None,
    }
    branch_path = M4 / "C3G_Q2_R1_M4_BRANCH_ROWS.jsonl"
    arm_path = M4 / "C3G_Q2_R1_M4_ARM_ROWS.jsonl"
    parent_path = M4 / "C3G_Q2_R1_M4_PARENT_SUMMARY.json"
    atomic_jsonl(branch_path, formal)
    atomic_jsonl(arm_path, arms)
    parent_document = {
        "schema_version": "c3g_q2_r1_m4_parent_summary_v1",
        "status": "C3G_Q2_R1_M4_PARENT_SUMMARY_READY",
        "parents": parent_summaries,
        "candidate_summary": candidate_summary,
        "strongest_fixed_candidate": strongest_candidate,
    }
    parent_document["parent_summary_sha256"] = sha256_json(parent_document)
    atomic_json(parent_path, parent_document)
    dataset["branch_rows_sha256"] = sha256_file(branch_path)
    dataset["arm_rows_sha256"] = sha256_file(arm_path)
    dataset["parent_summary_sha256"] = sha256_file(parent_path)
    dataset["dataset_sha256"] = sha256_json(dataset)
    dataset_path = M4 / "C3G_Q2_R1_M4_DATASET.json"
    atomic_json(dataset_path, dataset)

    analysis = {
        "label_counts": dict(sorted(label_counts.items())),
        "stable_arms": dataset["stable_arm_count"],
        "unstable_arms": dataset["unstable_arm_count"],
        "base_failure_parents": 13,
        "base_success_parents": 13,
        "rescueable_failure_parents": rescueable,
        "rescueable_failure_parent_count": len(rescueable),
        "parent_specific_alternative_parents": parent_specific,
        "parent_specific_alternative_parent_count": len(parent_specific),
        "candidate_dependent_failure_parents": candidate_dependent,
        "candidate_dependent_failure_parent_count": len(candidate_dependent),
        "opportunity_at_8": len(rescueable) / 13,
        "oracle_at_8": len(rescueable) / 13,
        "oracle_gap_vs_strongest_fixed": (
            len(rescueable)
            - candidate_summary[str(strongest_candidate)][
                "stable_rescue_failure_parent_count"
            ]
        )
        / 13,
        "strongest_fixed_candidate": strongest_candidate,
        "strongest_fixed_candidate_metrics": candidate_summary[
            str(strongest_candidate)
        ],
        "universal_fixed_candidates": universal_candidates,
        "universal_fixed_rule_gate": bool(universal_candidates),
        "selector_supervision_classes_present": sorted(label_counts),
        "parent_grouped_training_units": 26,
        "formal_selector_trained": False,
    }
    report = {
        "schema_version": "c3g_q2_r1_m4_report_v1",
        "status": "C3G_Q2_R1_M4_REPORT_READY_PENDING_INDEPENDENT_VALIDATION",
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": dataset,
        "analysis": analysis,
        "parents": parent_summaries,
        "counters": {
            "m5": 0,
            "critic": 0,
            "selector": 0,
            "carq_training": 0,
            "calibration": 0,
            "locked": 0,
            "automatic_retry": 0,
            "generator_mutation": 0,
        },
    }
    report["report_sha256"] = sha256_json(report)
    report_path = M4 / "C3G_Q2_R1_M4_REPORT.json"
    atomic_json(report_path, report)
    report_md_path = M4 / "C3G_Q2_R1_M4_REPORT.md"
    atomic_bytes(
        report_md_path,
        f"""# C3G-Q2-R1 M4 Formal Discovery Dataset

- Branches: 624/624
- Parents: 26/26
- Arms: 208/208
- Provenance: 330 reuse + 19 attempt-1 prefix + 275 suffix
- Stable arms: {dataset["stable_arm_count"]}
- Unstable arms: {dataset["unstable_arm_count"]}
- Rescueable Base-failure parents: {len(rescueable)}/13
- Parent-specific alternatives: {len(parent_specific)}
- Candidate-dependent failure parents: {len(candidate_dependent)}
- Strongest fixed candidate: {strongest_candidate}
- Universal fixed candidates: {universal_candidates}
- Formal Selector/Critic/CARQ training: 0
- Calibration / Locked: 0 / 0

Scientific route is pending independent validation.
""".encode(),
    )
    manifest_paths = [
        dataset_path,
        branch_path,
        arm_path,
        parent_path,
        report_path,
        report_md_path,
    ]
    manifest = {
        "schema_version": "c3g_q2_r1_m4_manifest_v1",
        "status": "C3G_Q2_R1_M4_DATASET_MANIFEST_READY",
        "files": {
            path.name: {"bytes": path.stat().st_size, "sha256": sha256_file(path)}
            for path in manifest_paths
        },
        "source_sha256": {
            "suffix_completion": sha256_file(
                ATTEMPT / "M4_SUFFIX_EXECUTION_COMPLETION.json"
            ),
            "suffix_plan": sha256_file(
                ATTEMPT / "M4_SUFFIX_EXECUTION_PLAN.json"
            ),
            "suffix_rows": sha256_file(
                SUFFIX_EXECUTION / "M4_SUFFIX_BRANCH_ROWS.jsonl"
            ),
            "reuse_audit": sha256_file(M4 / "C3G_Q2_R1_M4_REUSE_AUDIT.json"),
            "attempt1_scene": sha256_file(
                M4 / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE.json"
            ),
        },
        "no_model_training": True,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    atomic_json(M4 / "C3G_Q2_R1_M4_MANIFEST.json", manifest)
    print(
        json.dumps(
            {
                "status": report["status"],
                "branches": 624,
                "arms": 208,
                "stable": dataset["stable_arm_count"],
                "unstable": dataset["unstable_arm_count"],
                "rescueable": len(rescueable),
                "strongest_fixed": strongest_candidate,
                "universal": universal_candidates,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
