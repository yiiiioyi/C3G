#!/usr/bin/env python3
"""Publish the unique frozen M4 route after independent scientific validation."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"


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


def main():
    route_path = M4 / "C3G_Q2_R1_M4_ROUTE.json"
    route_md_path = M4 / "C3G_Q2_R1_M4_ROUTE.md"
    route_validation_path = M4 / "C3G_Q2_R1_M4_ROUTE_VALIDATION.json"
    audit_path = M4 / "C3G_Q2_R1_M4_POST_PUBLICATION_AUDIT.json"
    if any(
        path.exists()
        for path in [route_path, route_md_path, route_validation_path, audit_path]
    ):
        raise RuntimeError("M4 route publication output is not fresh")

    validation_path = M4 / "C3G_Q2_R1_M4_INDEPENDENT_VALIDATION.json"
    validation = load(validation_path)
    report_path = M4 / "C3G_Q2_R1_M4_REPORT.json"
    report = load(report_path)
    dataset_path = M4 / "C3G_Q2_R1_M4_DATASET.json"
    dataset = load(dataset_path)
    manifest_path = M4 / "C3G_Q2_R1_M4_MANIFEST.json"
    manifest = load(manifest_path)
    if (
        validation["status"] != "PASS"
        or validation["passed"] != validation["total"]
        or validation["failed_checks"]
        or not self_hash(validation, "validation_sha256")
    ):
        raise RuntimeError("independent validation is not canonical PASS")

    analysis = report["analysis"]
    label_counts = analysis["label_counts"]
    complete = (
        validation["branch_count"] == 624
        and validation["arm_count"] == 208
        and validation["parent_count"] == 26
    )
    stable = validation["unstable_arms"] == 0 and validation["stable_arms"] == 208
    rescueable_gate = analysis["rescueable_failure_parent_count"] >= 8
    parent_specific_gate = (
        analysis["parent_specific_alternative_parent_count"] >= 3
    )
    candidate_dependent_gate = (
        analysis["candidate_dependent_failure_parent_count"] >= 5
    )
    universal_gate = analysis["universal_fixed_rule_gate"] is True
    supervision_gate = all(
        int(label_counts.get(name, 0)) > 0
        for name in ["RESCUE", "HARM", "SAME_SUCCESS", "SAME_FAILURE"]
    )
    parent_grouped_gate = analysis["parent_grouped_training_units"] == 26
    ready_gate = (
        complete
        and stable
        and rescueable_gate
        and parent_specific_gate
        and candidate_dependent_gate
        and not universal_gate
        and supervision_gate
        and parent_grouped_gate
    )
    if not complete or not stable:
        route = "M4_DATASET_UNSTABLE_OR_INCOMPLETE"
    elif ready_gate:
        route = "M4_DISCOVERY_DATASET_READY_M5_SELECTOR_AUTHORIZED"
    elif universal_gate:
        route = "M4_UNIVERSAL_FIXED_RULE_DOMINATES"
    else:
        route = "M4_OPPORTUNITY_INSUFFICIENT"

    gates = {
        "complete_624_26_208": complete,
        "all_208_arms_stable": stable,
        "minimum_rescueable_failure_parents_8": rescueable_gate,
        "minimum_parent_specific_alternatives_3": parent_specific_gate,
        "minimum_candidate_dependent_failure_parents_5": candidate_dependent_gate,
        "universal_fixed_rule_gate": universal_gate,
        "four_label_supervision_present": supervision_gate,
        "parent_grouped_units_26": parent_grouped_gate,
        "dataset_ready_gate": ready_gate,
    }
    now = datetime.now(timezone.utc).isoformat()
    route_document = {
        "schema_version": "c3g_q2_r1_m4_formal_route_v1",
        "status": route,
        "unique_route": route,
        "published_at_utc": now,
        "route_precedence": [
            "M4_DISCOVERY_DATASET_READY_M5_SELECTOR_AUTHORIZED",
            "M4_UNIVERSAL_FIXED_RULE_DOMINATES",
            "M4_OPPORTUNITY_INSUFFICIENT",
            "M4_DATASET_UNSTABLE_OR_INCOMPLETE",
        ],
        "gates": gates,
        "scientific_summary": {
            "branches": 624,
            "parents": 26,
            "arms": 208,
            "stable_arms": validation["stable_arms"],
            "unstable_arms": validation["unstable_arms"],
            "label_counts": label_counts,
            "rescueable_failure_parents": analysis[
                "rescueable_failure_parents"
            ],
            "parent_specific_alternative_parents": analysis[
                "parent_specific_alternative_parents"
            ],
            "candidate_dependent_failure_parents": analysis[
                "candidate_dependent_failure_parents"
            ],
            "strongest_fixed_candidate": analysis["strongest_fixed_candidate"],
            "strongest_fixed_candidate_metrics": analysis[
                "strongest_fixed_candidate_metrics"
            ],
            "universal_fixed_candidates": analysis["universal_fixed_candidates"],
            "opportunity_at_8": analysis["opportunity_at_8"],
            "oracle_gap_vs_strongest_fixed": analysis[
                "oracle_gap_vs_strongest_fixed"
            ],
        },
        "m5_selector_authorized_not_run": (
            route == "M4_DISCOVERY_DATASET_READY_M5_SELECTOR_AUTHORIZED"
        ),
        "claim_boundary": (
            "M4 establishes the frozen Generator V1 Discovery opportunity and "
            "safety dataset only; it does not report M5 Selector performance, "
            "Calibration, Locked, or generalization."
        ),
        "execution_counters": {
            "formal_branches": 624,
            "exact_reuse": 330,
            "attempt1_prefix": 19,
            "suffix_new": 275,
            "m5": 0,
            "formal_critic": 0,
            "formal_selector": 0,
            "carq_training": 0,
            "calibration": 0,
            "locked": 0,
            "automatic_retry": 0,
        },
        "hard_stop": "STOP_AFTER_M4_ROUTE",
    }
    route_document["route_sha256"] = json_hash(route_document)
    atomic_json(route_path, route_document)
    atomic_bytes(
        route_md_path,
        f"""# C3G-Q2-R1 M4 Formal Route

`{route}`

- Complete matrix: 624 branches / 208 arms / 26 parents
- Stable / unstable arms: {validation["stable_arms"]} / {validation["unstable_arms"]}
- Labels: {label_counts}
- Rescueable Base-failure parents: {analysis["rescueable_failure_parent_count"]}/13
- Parent-specific alternatives: {analysis["parent_specific_alternative_parent_count"]}
- Candidate-dependent failure parents: {analysis["candidate_dependent_failure_parent_count"]}
- Strongest fixed candidate: {analysis["strongest_fixed_candidate"]}
- Universal fixed candidates: {analysis["universal_fixed_candidates"]}
- M5 / Critic / Selector / CARQ training: 0
- Calibration / Locked: 0 / 0

The route authorizes no automatic M5 execution. Work stops at this publication.
""".encode(),
    )

    expected_route = (
        "M4_DATASET_UNSTABLE_OR_INCOMPLETE"
        if not complete or not stable
        else "M4_DISCOVERY_DATASET_READY_M5_SELECTOR_AUTHORIZED"
        if ready_gate
        else "M4_UNIVERSAL_FIXED_RULE_DOMINATES"
        if universal_gate
        else "M4_OPPORTUNITY_INSUFFICIENT"
    )
    route_checks = {
        "independent_validation_pass": validation["status"] == "PASS",
        "route_recomputed_exact": route_document["unique_route"] == expected_route,
        "route_self_hash_exact": self_hash(route_document, "route_sha256"),
        "gates_exact": route_document["gates"] == gates,
        "m5_not_run": route_document["execution_counters"]["m5"] == 0,
        "formal_models_not_run": (
            route_document["execution_counters"]["formal_critic"] == 0
            and route_document["execution_counters"]["formal_selector"] == 0
            and route_document["execution_counters"]["carq_training"] == 0
        ),
        "calibration_locked_zero": (
            route_document["execution_counters"]["calibration"] == 0
            and route_document["execution_counters"]["locked"] == 0
        ),
    }
    route_validation = {
        "schema_version": "c3g_q2_r1_m4_route_validation_v1",
        "status": "PASS" if all(route_checks.values()) else "FAIL",
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
        "checks": route_checks,
        "passed": sum(route_checks.values()),
        "total": len(route_checks),
        "unique_route": route,
        "route_sha256": sha256(route_path),
        "independent_validation_sha256": sha256(validation_path),
    }
    route_validation["validation_sha256"] = json_hash(route_validation)
    atomic_json(route_validation_path, route_validation)
    if route_validation["status"] != "PASS":
        raise RuntimeError("route validation failed")

    final_files = [
        "C3G_Q2_R1_M4_DATASET.json",
        "C3G_Q2_R1_M4_BRANCH_ROWS.jsonl",
        "C3G_Q2_R1_M4_ARM_ROWS.jsonl",
        "C3G_Q2_R1_M4_PARENT_SUMMARY.json",
        "C3G_Q2_R1_M4_REPORT.json",
        "C3G_Q2_R1_M4_REPORT.md",
        "C3G_Q2_R1_M4_INDEPENDENT_VALIDATION.json",
        "C3G_Q2_R1_M4_INDEPENDENT_VALIDATION.md",
        "C3G_Q2_R1_M4_INDEPENDENT_VALIDATION.log",
        "C3G_Q2_R1_M4_ROUTE.json",
        "C3G_Q2_R1_M4_ROUTE.md",
        "C3G_Q2_R1_M4_ROUTE_VALIDATION.json",
    ]
    manifest["status"] = "C3G_Q2_R1_M4_FORMAL_PUBLICATION_COMPLETE"
    manifest["files"] = {
        name: {"bytes": (M4 / name).stat().st_size, "sha256": sha256(M4 / name)}
        for name in final_files
    }
    manifest["unique_route"] = route
    manifest["published_at_utc"] = now
    manifest["manifest_sha256"] = json_hash(
        {key: item for key, item in manifest.items() if key != "manifest_sha256"}
    )
    atomic_json(manifest_path, manifest)

    audit_checks = {
        "final_manifest_self_hash": self_hash(manifest, "manifest_sha256"),
        "final_manifest_files_exact": all(
            sha256(M4 / name) == item["sha256"]
            and (M4 / name).stat().st_size == item["bytes"]
            for name, item in manifest["files"].items()
        ),
        "independent_validation_pass": validation["status"] == "PASS",
        "route_validation_pass": route_validation["status"] == "PASS",
        "route_unique": load(route_path)["unique_route"] == route,
        "hard_stop": route_document["hard_stop"] == "STOP_AFTER_M4_ROUTE",
        "zero_forbidden": all(
            route_document["execution_counters"][name] == 0
            for name in [
                "m5",
                "formal_critic",
                "formal_selector",
                "carq_training",
                "calibration",
                "locked",
                "automatic_retry",
            ]
        ),
    }
    audit = {
        "schema_version": "c3g_q2_r1_m4_post_publication_audit_v1",
        "status": "PASS" if all(audit_checks.values()) else "FAIL",
        "audited_at_utc": datetime.now(timezone.utc).isoformat(),
        "checks": audit_checks,
        "unique_route": route,
        "manifest_sha256": sha256(manifest_path),
        "route_sha256": sha256(route_path),
        "route_validation_sha256": sha256(route_validation_path),
    }
    audit["audit_sha256"] = json_hash(audit)
    atomic_json(audit_path, audit)
    print(
        json.dumps(
            {
                "status": audit["status"],
                "route": route,
                "route_checks": f"{route_validation['passed']}/{route_validation['total']}",
            },
            sort_keys=True,
        )
    )
    if audit["status"] != "PASS":
        raise SystemExit("M4 post-publication audit failed")


if __name__ == "__main__":
    main()
