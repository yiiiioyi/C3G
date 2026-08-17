#!/usr/bin/env python3
"""Independent M4 scientific validator; imports neither collector nor aggregator."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
ATTEMPT = M4 / "suffix_execution_after_service_recovery_v1"
EXPECTED_IDENTITY = (
    "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical(value) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()


def json_hash(value) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def self_hash(value, field) -> bool:
    return json_hash(
        {key: item for key, item in value.items() if key != field}
    ) == value[field]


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


def label(base_side: str, candidate: int, success: bool) -> str:
    if candidate == 0:
        return "BASE_ANCHOR_SUCCESS" if success else "BASE_ANCHOR_FAILURE"
    if base_side == "BASE_FAILURE":
        return "RESCUE" if success else "SAME_FAILURE"
    return "SAME_SUCCESS" if success else "HARM"


def main():
    output_paths = [
        M4 / "C3G_Q2_R1_M4_INDEPENDENT_VALIDATION.json",
        M4 / "C3G_Q2_R1_M4_INDEPENDENT_VALIDATION.md",
        M4 / "C3G_Q2_R1_M4_INDEPENDENT_VALIDATION.log",
    ]
    if any(path.exists() for path in output_paths):
        raise RuntimeError("independent validation output is not fresh")

    dataset_path = M4 / "C3G_Q2_R1_M4_DATASET.json"
    branch_path = M4 / "C3G_Q2_R1_M4_BRANCH_ROWS.jsonl"
    arm_path = M4 / "C3G_Q2_R1_M4_ARM_ROWS.jsonl"
    parent_path = M4 / "C3G_Q2_R1_M4_PARENT_SUMMARY.json"
    report_path = M4 / "C3G_Q2_R1_M4_REPORT.json"
    report_md_path = M4 / "C3G_Q2_R1_M4_REPORT.md"
    manifest_path = M4 / "C3G_Q2_R1_M4_MANIFEST.json"
    dataset = load(dataset_path)
    branches = rows(branch_path)
    published_arms = rows(arm_path)
    parent_document = load(parent_path)
    report = load(report_path)
    manifest = load(manifest_path)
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
    suffix = rows(ATTEMPT / "execution/M4_SUFFIX_BRANCH_ROWS.jsonl")
    suffix_by = {coord(item): item for item in suffix}
    completion = load(ATTEMPT / "M4_SUFFIX_EXECUTION_COMPLETION.json")

    branch_by = {coord(item): item for item in branches}
    expected_coordinates = {
        (int(item["canonical_row"]), int(item["candidate_index"]), repeat)
        for item in mapping
        for repeat in range(3)
    }
    groups = defaultdict(list)
    for branch in branches:
        groups[
            (int(branch["canonical_row"]), int(branch["candidate_index"]))
        ].append(branch)
    recomputed_arms = []
    for (parent, candidate), repeats in sorted(groups.items()):
        repeats = sorted(repeats, key=lambda item: int(item["repeat"]))
        outcomes = [bool(item["terminal_success"]) for item in repeats]
        labels = [
            label(parents[parent]["base_side"], candidate, outcome)
            for outcome in outcomes
        ]
        stable = (
            len(repeats) == 3
            and {int(item["repeat"]) for item in repeats} == {0, 1, 2}
            and len(set(outcomes)) == 1
            and len(set(labels)) == 1
        )
        recomputed_arms.append(
            {
                "canonical_row": parent,
                "candidate_index": candidate,
                "stable": stable,
                "stable_label": labels[0] if stable else "UNSTABLE",
                "terminal_success": outcomes[0] if stable else None,
                "repeat_outcomes": outcomes,
                "repeat_labels": labels,
            }
        )
    arm_by = {
        (item["canonical_row"], item["candidate_index"]): item
        for item in recomputed_arms
    }

    provenance_file_checks = []
    provenance_label_checks = []
    mapping_checks = []
    identity_checks = []
    terminal_checks = []
    post_terminal_checks = []
    source_counts = Counter()
    for coordinate, branch in branch_by.items():
        parent, candidate, repeat = coordinate
        source_counts[branch["m4_provenance"]] += 1
        mapping_checks.append(
            branch["m4_mapping_coordinate_sha256"]
            == mapping_by[(parent, candidate)]["m4_coordinate_sha256"]
            and branch["parent_state_closure_sha256"]
            == parents[parent]["parent_state_closure_sha256"]
            and branch["parent_observation_sha256"]
            == parents[parent]["parent_observation_sha256"]
        )
        identity_checks.append(
            branch["service_identity_sha256"] == EXPECTED_IDENTITY
            and branch.get("service_identity_drift", False) is False
            and branch["family_id"] == "OBJECT_CENTRIC_GEOMETRY_K8"
            and branch["formal_fraction"] == 0.5
        )
        terminal_checks.append(
            isinstance(branch["terminal_success"], bool)
            and branch["termination_reason"] in {"SUCCESS", "TIME_LIMIT"}
            and branch["branch_label"]
            == label(
                parents[parent]["base_side"],
                candidate,
                bool(branch["terminal_success"]),
            )
        )
        post_terminal_checks.append(
            int(branch["post_terminal_env_step_count"]) == 0
            and int(branch["post_terminal_provider_request_count"]) == 0
            and branch.get("automatic_retry", False) is False
            and branch.get("infrastructure_failure", False) is False
            and branch.get("action_rejection", False) is False
        )
        if branch["m4_provenance"] == "EXACT_REUSE":
            source = reuse_by[coordinate]
            directory = ROOT / source["source_directory"]
            provenance_file_checks.append(
                sha256(directory / "branch_summary.json")
                == source["branch_summary_sha256"]
                and sha256(directory / "branch_manifest.json")
                == source["branch_manifest_sha256"]
                and branch["m4_source_branch_summary_sha256"]
                == source["branch_summary_sha256"]
                and branch["m4_source_branch_manifest_sha256"]
                == source["branch_manifest_sha256"]
            )
        elif branch["m4_provenance"] == "ATTEMPT1_COMPLETE_PREFIX":
            source = prefix_by[coordinate]
            directory = ROOT / source["directory"]
            provenance_file_checks.append(
                all(
                    sha256(directory / name) == expected
                    for name, expected in source["files_sha256"].items()
                )
                and branch["m4_source_branch_summary_sha256"]
                == source["files_sha256"]["branch_summary.json"]
                and branch["m4_source_branch_manifest_sha256"]
                == source["files_sha256"]["branch_manifest.json"]
            )
        elif branch["m4_provenance"] == "SUFFIX_RECOVERY_NEW":
            source = suffix_by[coordinate]
            directory = ROOT / source["m4_suffix_source_directory"]
            branch_manifest = load(directory / "branch_manifest.json")
            provenance_file_checks.append(
                sha256(directory / "branch_summary.json")
                == source["m4_suffix_branch_summary_sha256"]
                and sha256(directory / "branch_manifest.json")
                == source["m4_suffix_branch_manifest_sha256"]
                and self_hash(branch_manifest, "manifest_sha256")
                and all(
                    sha256(directory / name) == expected
                    for name, expected in branch_manifest["files_sha256"].items()
                )
                and source["quarter_checkpoint_captured"] is True
                and source["handoff_snapshot_captured"] is True
                and source["same_parent_restore_closure_exact"] is True
            )
        else:
            provenance_file_checks.append(False)
        provenance_label_checks.append(
            branch["m4_provenance"]
            in {"EXACT_REUSE", "ATTEMPT1_COMPLETE_PREFIX", "SUFFIX_RECOVERY_NEW"}
        )

    published_arm_by = {
        (int(item["canonical_row"]), int(item["candidate_index"])): item
        for item in published_arms
    }
    arm_publication_checks = [
        key in published_arm_by
        and published_arm_by[key]["stable"] == item["stable"]
        and published_arm_by[key]["stable_label"] == item["stable_label"]
        and published_arm_by[key]["terminal_success"] == item["terminal_success"]
        and published_arm_by[key]["repeat_outcomes"] == item["repeat_outcomes"]
        and published_arm_by[key]["repeat_labels"] == item["repeat_labels"]
        for key, item in arm_by.items()
    ]
    recomputed_label_counts = Counter(
        item["stable_label"]
        for item in recomputed_arms
        if item["candidate_index"] > 0
    )
    parent_summaries = {
        int(item["canonical_row"]): item for item in parent_document["parents"]
    }
    parent_checks = []
    for parent in sorted(parents):
        base_side = parents[parent]["base_side"]
        candidate_arms = [arm_by[(parent, candidate)] for candidate in range(1, 8)]
        rescue = [
            item["candidate_index"]
            for item in candidate_arms
            if item["stable_label"] == "RESCUE"
        ]
        harm = [
            item["candidate_index"]
            for item in candidate_arms
            if item["stable_label"] == "HARM"
        ]
        same_success = [
            item["candidate_index"]
            for item in candidate_arms
            if item["stable_label"] == "SAME_SUCCESS"
        ]
        same_failure = [
            item["candidate_index"]
            for item in candidate_arms
            if item["stable_label"] == "SAME_FAILURE"
        ]
        published = parent_summaries[parent]
        parent_checks.append(
            published["base_side"] == base_side
            and published["stable_rescue_candidates"] == rescue
            and published["stable_harm_candidates"] == harm
            and published["stable_same_success_candidates"] == same_success
            and published["stable_same_failure_candidates"] == same_failure
        )

    manifest_file_checks = [
        sha256(M4 / name) == item["sha256"]
        and (M4 / name).stat().st_size == item["bytes"]
        for name, item in manifest["files"].items()
    ]
    checks = {
        "suffix_completion_275_exact": (
            completion["completed_suffix"] == 275
            and self_hash(completion, "completion_sha256")
            and completion["infrastructure_failures"] == 0
            and completion["action_rejections"] == 0
            and completion["post_terminal_env_steps"] == 0
            and completion["post_terminal_provider_requests"] == 0
        ),
        "branch_inventory_624": len(branches) == len(branch_by) == 624,
        "matrix_26x8x3": (
            len(parents) == 26
            and len(mapping) == 208
            and set(branch_by) == expected_coordinates
            and len(groups) == 208
            and all(
                len(items) == 3
                and {int(item["repeat"]) for item in items} == {0, 1, 2}
                for items in groups.values()
            )
        ),
        "provenance_330_19_275": source_counts
        == {"EXACT_REUSE": 330, "ATTEMPT1_COMPLETE_PREFIX": 19, "SUFFIX_RECOVERY_NEW": 275},
        "provenance_files_exact": all(provenance_file_checks),
        "provenance_labels_exact": all(provenance_label_checks),
        "mapping_and_parent_identity_exact": all(mapping_checks),
        "policy_service_family_fraction_exact": all(identity_checks),
        "terminal_labels_exact": all(terminal_checks),
        "post_terminal_and_retry_zero": all(post_terminal_checks),
        "arm_inventory_208": len(recomputed_arms) == len(published_arms) == 208,
        "arm_repeat_stability_recomputed": all(arm_publication_checks),
        "dataset_counts_exact": (
            dataset["parent_count"] == 26
            and dataset["arm_count"] == 208
            and dataset["branch_count"] == 624
            and dataset["stable_arm_count"]
            == sum(item["stable"] for item in recomputed_arms)
            and dataset["unstable_arm_count"]
            == sum(not item["stable"] for item in recomputed_arms)
        ),
        "label_arithmetic_exact": dataset["nonbase_label_counts"]
        == dict(sorted(recomputed_label_counts.items())),
        "parent_arithmetic_exact": all(parent_checks),
        "dataset_file_hashes_exact": (
            dataset["branch_rows_sha256"] == sha256(branch_path)
            and dataset["arm_rows_sha256"] == sha256(arm_path)
            and dataset["parent_summary_sha256"] == sha256(parent_path)
            and self_hash(dataset, "dataset_sha256")
        ),
        "report_self_hash_exact": self_hash(report, "report_sha256"),
        "dataset_manifest_exact": (
            self_hash(manifest, "manifest_sha256")
            and all(manifest_file_checks)
            and manifest["no_model_training"] is True
        ),
        "zero_calibration_locked_training": all(
            int(report["counters"][name]) == 0
            for name in [
                "m5",
                "critic",
                "selector",
                "carq_training",
                "calibration",
                "locked",
                "automatic_retry",
                "generator_mutation",
            ]
        ),
        "m4_scientific_route_absent_before_validation": not (
            M4 / "C3G_Q2_R1_M4_ROUTE.json"
        ).exists(),
    }
    passed = all(checks.values())
    validation = {
        "schema_version": "c3g_q2_r1_m4_independent_validation_v2",
        "status": "PASS" if passed else "FAIL",
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "failed_checks": [name for name, value in checks.items() if not value],
        "branch_count": len(branches),
        "arm_count": len(recomputed_arms),
        "parent_count": len(parents),
        "stable_arms": sum(item["stable"] for item in recomputed_arms),
        "unstable_arms": sum(not item["stable"] for item in recomputed_arms),
        "label_counts": dict(sorted(recomputed_label_counts.items())),
        "provenance_counts": dict(sorted(source_counts.items())),
        "recomputed_hashes": {
            "dataset": sha256(dataset_path),
            "branch_rows": sha256(branch_path),
            "arm_rows": sha256(arm_path),
            "parent_summary": sha256(parent_path),
            "report": sha256(report_path),
            "report_md": sha256(report_md_path),
            "dataset_manifest": sha256(manifest_path),
        },
        "counters": {
            "simulator_reset_after_collection": 0,
            "env_step_after_collection": 0,
            "provider_request_after_collection": 0,
            "calibration": 0,
            "locked": 0,
            "m5": 0,
            "critic": 0,
            "selector": 0,
            "carq_training": 0,
            "automatic_retry": 0,
        },
        "scientific_route_published": False,
    }
    validation["validation_sha256"] = json_hash(validation)
    validation_path = M4 / "C3G_Q2_R1_M4_INDEPENDENT_VALIDATION.json"
    atomic_json(validation_path, validation)
    atomic_bytes(
        M4 / "C3G_Q2_R1_M4_INDEPENDENT_VALIDATION.md",
        f"""# C3G-Q2-R1 M4 Independent Validation

- Status: `{validation["status"]}`
- Checks: {validation["passed"]}/{validation["total"]}
- Branches: {validation["branch_count"]}
- Arms: {validation["arm_count"]}
- Parents: {validation["parent_count"]}
- Stable / unstable arms: {validation["stable_arms"]} / {validation["unstable_arms"]}
- Provenance: {validation["provenance_counts"]}
- Labels: {validation["label_counts"]}
- Calibration / Locked / model training: 0 / 0 / 0
- Scientific route published by validator: no
""".encode(),
    )
    atomic_bytes(
        M4 / "C3G_Q2_R1_M4_INDEPENDENT_VALIDATION.log",
        (
            json.dumps(
                {
                    "status": validation["status"],
                    "passed": validation["passed"],
                    "total": validation["total"],
                    "failed_checks": validation["failed_checks"],
                },
                sort_keys=True,
            )
            + "\n"
        ).encode(),
    )
    print(
        json.dumps(
            {
                "status": validation["status"],
                "checks": f"{validation['passed']}/{validation['total']}",
                "stable": validation["stable_arms"],
                "unstable": validation["unstable_arms"],
            },
            sort_keys=True,
        )
    )
    if not passed:
        raise SystemExit("M4 independent validation failed; route publication forbidden")


if __name__ == "__main__":
    main()
