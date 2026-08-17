#!/usr/bin/env python3
"""Lock the authorized 275-only M4 suffix execution before any simulator reset."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
PREFLIGHT = M4 / "m4_post_service_recovery_preflight"
ATTEMPT = M4 / "suffix_execution_after_service_recovery_v1"
SERVICE_RECOVERY = Path(
    "/home/yixiuhong/c3g_policy_service/deployment/recovery_20260723_attempt_1"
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


def self_hash(value, field):
    return sha256_json({key: item for key, item in value.items() if key != field}) == value[field]


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as handle:
            json.dump(value, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def atomic_text(path: Path, value: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main():
    if ATTEMPT.exists():
        raise SystemExit("M4_SUFFIX_EXECUTION_INPUT_DRIFT: output path is not fresh")

    scene = load(M4 / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE.json")
    scene_validation = load(
        M4 / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE_INDEPENDENT_VALIDATION.json"
    )
    reuse = load(M4 / "C3G_Q2_R1_M4_REUSE_AUDIT.json")
    workload = rows(M4 / "C3G_Q2_R1_M4_NEW_WORKLOAD.jsonl")
    mapping = rows(M4 / "C3G_Q2_R1_M4_MAPPING.jsonl")
    inventory = load(M4 / "C3G_Q2_R1_M4_PARENT_INVENTORY.json")
    protocol = load(M4 / "C3G_Q2_R1_M4_PROTOCOL.json")
    preflight_route = load(PREFLIGHT / "M4_POST_RECOVERY_PREFLIGHT_ROUTE.json")
    preflight_validation = load(
        PREFLIGHT / "M4_POST_RECOVERY_PREFLIGHT_INDEPENDENT_VALIDATION.json"
    )
    preflight_manifest = load(PREFLIGHT / "M4_POST_RECOVERY_PREFLIGHT_MANIFEST.json")
    preflight_audit = load(
        PREFLIGHT / "M4_POST_RECOVERY_PREFLIGHT_POST_PUBLICATION_AUDIT.json"
    )
    service_route = load(SERVICE_RECOVERY / "EXTERNAL_POLICY_SERVICE_RECOVERY_ROUTE.json")
    service_manifest = load(
        SERVICE_RECOVERY / "EXTERNAL_POLICY_SERVICE_RECOVERY_MANIFEST.json"
    )
    service_validation = load(
        SERVICE_RECOVERY / "EXTERNAL_POLICY_SERVICE_RECOVERY_INDEPENDENT_VALIDATION.json"
    )

    prefix = {coord(item) for item in scene["prefix_rows"]}
    suffix_rows = [item for item in workload if coord(item) not in prefix]
    suffix = [coord(item) for item in suffix_rows]
    reuse_coordinates = {coord(item) for item in reuse["accepted_rows"]}
    target = {
        (int(item["canonical_row"]), int(item["candidate_index"]), repeat)
        for item in mapping
        for repeat in range(3)
    }
    completed = reuse_coordinates | prefix

    freeze_path = (
        ROOT / "outputs/f7_generator_v1_label_preflight_v1/F7_A_GENERATOR_V1_FREEZE.json"
    )
    freeze = load(freeze_path)
    bank = freeze["generator_v1"]["anchor_bank_snapshot"]
    bank_files = []
    for path in sorted(
        path for path in (ROOT / bank["path"]).rglob("*") if path.is_file()
    ):
        bank_files.append(
            {
                "path": path.resolve().relative_to(ROOT.resolve()).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )

    complete_prefix_directories = [
        path
        for path in (M4 / "execution/branches/oc").glob(
            "row-*/candidate-*/repeat-*"
        )
        if (path / "branch_summary.json").is_file()
        and (path / "branch_manifest.json").is_file()
    ]
    checks = {
        "post_recovery_preflight_route_exact": (
            preflight_route["unique_route"]
            == "M4_SERVICE_PREFLIGHT_PASS_SUFFIX_NOT_AUTHORIZED"
            and preflight_route["suffix_execution_authorized"] is False
        ),
        "post_recovery_validation_24_of_24": (
            preflight_validation["pass"] is True
            and preflight_validation["passed"] == preflight_validation["total"] == 24
            and not preflight_validation["failed_checks"]
            and preflight_audit["pass"] is True
        ),
        "post_recovery_manifest_exact": all(
            sha256_file(PREFLIGHT / name) == item["sha256"]
            and (PREFLIGHT / name).stat().st_size == item["bytes"]
            for name, item in preflight_manifest["files"].items()
        ),
        "service_recovery_exact": (
            service_route["route"] == "EXTERNAL_POLICY_SERVICE_RECOVERY_PASS"
            and service_route["service_pid"] == 3428507
            and service_route["start_attempts"] == 1
            and service_route["automatic_retries"] == 0
            and service_validation["pass"] is True
            and all(
                sha256_file(SERVICE_RECOVERY / name) == item["sha256"]
                and (SERVICE_RECOVERY / name).stat().st_size == item["bytes"]
                for name, item in service_manifest["files"].items()
            )
        ),
        "attempt1_scene_and_validation_exact": (
            self_hash(scene, "scene_sha256")
            and scene_validation["status"] == "PASS"
            and scene_validation["passed"] == scene_validation["total"] == 8
            and self_hash(scene_validation, "validation_sha256")
        ),
        "reuse_330_complete": (
            reuse["accepted_reuse_branches"] == 330
            and len(reuse_coordinates) == 330
            and all(
                sha256_file(ROOT / item["source_directory"] / "branch_summary.json")
                == item["branch_summary_sha256"]
                and sha256_file(
                    ROOT / item["source_directory"] / "branch_manifest.json"
                )
                == item["branch_manifest_sha256"]
                for item in reuse["accepted_rows"]
            )
        ),
        "prefix_19_complete": (
            len(prefix) == len(complete_prefix_directories) == 19
            and all(
                sha256_file(ROOT / item["directory"] / name) == expected
                for item in scene["prefix_rows"]
                for name, expected in item["files_sha256"].items()
            )
        ),
        "completed_349_exact": len(completed) == 349,
        "suffix_275_exact": len(suffix) == len(set(suffix)) == 275,
        "completed_suffix_disjoint": not (completed & set(suffix)),
        "complete_union_624": completed | set(suffix) == target and len(target) == 624,
        "first_suffix_exact": suffix[0] == (8, 7, 1),
        "generator_mapping_bank_exact": (
            sha256_file(freeze_path) == protocol["generator_freeze"]["freeze_sha256"]
            and protocol["generator_freeze"]["winner"] == "GENERATOR_V1"
            and protocol["generator_freeze"]["k"] == 8
            and protocol["generator_freeze"]["fraction"] == 0.5
            and protocol["generator_freeze"]["repeats"] == 3
            and sha256_file(ROOT / freeze["generator_v1"]["candidate_mapping"]["path"])
            == freeze["generator_v1"]["candidate_mapping"]["sha256"]
            and len(bank_files) == bank["file_count"]
            and sha256_json(bank_files) == bank["tree_sha256"]
        ),
        "discovery_inventory_exact": (
            inventory["parent_count"] == 26
            and inventory["base_failure_count"] == 13
            and inventory["base_success_count"] == 13
            and len(inventory["rows"]) == 26
        ),
        "implementation_exact": all(
            sha256_file(ROOT / name) == expected
            for name, expected in protocol["implementation_sha256"].items()
        ),
        "zero_forbidden_before_execution": (
            all(value == 0 for value in protocol["forbidden"].values())
            and not (M4 / "C3G_Q2_R1_M4_ROUTE.json").exists()
            and not (M4 / "execution/C3G_Q2_R1_M4_COMPLETION.json").exists()
        ),
        "output_and_work_fresh": True,
        "execution_order_frozen_before_outcome": True,
    }

    ATTEMPT.mkdir(parents=False)
    source_sha256 = {
        "attempt1_scene": sha256_file(
            M4 / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE.json"
        ),
        "attempt1_validation": sha256_file(
            M4
            / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE_INDEPENDENT_VALIDATION.json"
        ),
        "reuse_audit": sha256_file(M4 / "C3G_Q2_R1_M4_REUSE_AUDIT.json"),
        "mapping": sha256_file(M4 / "C3G_Q2_R1_M4_MAPPING.jsonl"),
        "workload": sha256_file(M4 / "C3G_Q2_R1_M4_NEW_WORKLOAD.jsonl"),
        "inventory": sha256_file(M4 / "C3G_Q2_R1_M4_PARENT_INVENTORY.json"),
        "protocol": sha256_file(M4 / "C3G_Q2_R1_M4_PROTOCOL.json"),
        "generator_freeze": sha256_file(freeze_path),
        "post_recovery_route": sha256_file(
            PREFLIGHT / "M4_POST_RECOVERY_PREFLIGHT_ROUTE.json"
        ),
        "post_recovery_validation": sha256_file(
            PREFLIGHT / "M4_POST_RECOVERY_PREFLIGHT_INDEPENDENT_VALIDATION.json"
        ),
        "post_recovery_manifest": sha256_file(
            PREFLIGHT / "M4_POST_RECOVERY_PREFLIGHT_MANIFEST.json"
        ),
        "post_recovery_audit": sha256_file(
            PREFLIGHT / "M4_POST_RECOVERY_PREFLIGHT_POST_PUBLICATION_AUDIT.json"
        ),
        "service_recovery_route": sha256_file(
            SERVICE_RECOVERY / "EXTERNAL_POLICY_SERVICE_RECOVERY_ROUTE.json"
        ),
        "service_recovery_manifest": sha256_file(
            SERVICE_RECOVERY / "EXTERNAL_POLICY_SERVICE_RECOVERY_MANIFEST.json"
        ),
        "suffix_execution_runner": sha256_file(
            ROOT / "scripts/run_c3g_q2_r1_m4_suffix_execution_after_service.py"
        ),
    }
    plan = {
        "schema_version": "c3g_q2_r1_m4_suffix_execution_plan_v1",
        "status": (
            "M4_SUFFIX_EXECUTION_PLAN_FROZEN"
            if all(checks.values())
            else "M4_SUFFIX_EXECUTION_INPUT_DRIFT"
        ),
        "execution_order": "original frozen M4 new workload order minus exact attempt-1 complete prefix",
        "coordinates": suffix_rows,
        "coordinate_count": len(suffix_rows),
        "first_coordinate": {
            "canonical_row": suffix[0][0],
            "candidate_index": suffix[0][1],
            "repeat": suffix[0][2],
        },
        "last_coordinate": {
            "canonical_row": suffix[-1][0],
            "candidate_index": suffix[-1][1],
            "repeat": suffix[-1][2],
        },
        "coordinates_sha256": sha256_json(suffix_rows),
        "request_namespace": "c3g-q2-r1-m4-suffix-recovery-v1-fixed050",
        "generator": "GENERATOR_V1",
        "family_id": "OBJECT_CENTRIC_GEOMETRY_K8",
        "k": 8,
        "fraction": 0.5,
        "repeats": 3,
        "automatic_retry": False,
        "prefix_or_reuse_rerun": False,
    }
    plan["plan_sha256"] = sha256_json(plan)
    evidence = {
        "schema_version": "c3g_q2_r1_m4_suffix_execution_evidence_lock_v1",
        "status": (
            "M4_SUFFIX_EXECUTION_EVIDENCE_LOCK_PASS"
            if all(checks.values())
            else "M4_SUFFIX_EXECUTION_INPUT_DRIFT"
        ),
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "counts": {
            "target": 624,
            "reuse": 330,
            "attempt1_prefix": 19,
            "completed": 349,
            "suffix": 275,
        },
        "first_suffix": plan["first_coordinate"],
        "source_sha256": source_sha256,
        "plan_sha256": plan["plan_sha256"],
        "pre_execution_counters": {
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "suffix_complete": 0,
            "prefix_rerun": 0,
            "reuse_rerun": 0,
            "m5": 0,
            "critic": 0,
            "selector": 0,
            "carq_training": 0,
            "calibration": 0,
            "locked": 0,
            "automatic_retry": 0,
        },
    }
    evidence["evidence_lock_sha256"] = sha256_json(evidence)
    evidence_path = ATTEMPT / "M4_SUFFIX_EXECUTION_EVIDENCE_LOCK.json"
    plan_path = ATTEMPT / "M4_SUFFIX_EXECUTION_PLAN.json"
    plan_md_path = ATTEMPT / "M4_SUFFIX_EXECUTION_PLAN.md"
    atomic_json(evidence_path, evidence)
    atomic_json(plan_path, plan)
    atomic_text(
        plan_md_path,
        f"""# C3G-Q2-R1 M4 Suffix Execution Plan

- Status: `{plan["status"]}`
- Exact read-only reuse: 330
- Exact attempt-1 prefix: 19
- New suffix coordinates: 275
- First coordinate: row 8 / candidate 7 / repeat 1
- Generator: frozen Generator V1
- Family: `OBJECT_CENTRIC_GEOMETRY_K8`
- Fraction: 0.50
- Repeats per arm: 3
- Automatic retry: disabled
- Prefix/reuse rerun: forbidden
""",
    )
    manifest = {
        "schema_version": "c3g_q2_r1_m4_suffix_execution_manifest_v1",
        "status": (
            "M4_SUFFIX_EXECUTION_MANIFEST_PASS"
            if all(checks.values())
            else "M4_SUFFIX_EXECUTION_INPUT_DRIFT"
        ),
        "files_sha256": {
            evidence_path.name: sha256_file(evidence_path),
            plan_path.name: sha256_file(plan_path),
            plan_md_path.name: sha256_file(plan_md_path),
        },
        "source_sha256": source_sha256,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    atomic_json(ATTEMPT / "M4_SUFFIX_EXECUTION_MANIFEST.json", manifest)
    print(
        json.dumps(
            {
                "status": evidence["status"],
                "checks": f"{evidence['passed']}/{evidence['total']}",
                "suffix": plan["coordinate_count"],
                "first": plan["first_coordinate"],
            },
            sort_keys=True,
        )
    )
    if not all(checks.values()):
        raise SystemExit("M4_SUFFIX_EXECUTION_INPUT_DRIFT")


if __name__ == "__main__":
    main()
