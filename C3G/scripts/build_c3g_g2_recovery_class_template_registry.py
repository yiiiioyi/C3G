#!/usr/bin/env python3
"""Build an outcome-blind recovery-class/template registry for G2."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
G1 = ROOT / "outputs/c3g_g1_generator_library_support_audit/G1_GENERATOR_LIBRARY_SUPPORT_AUDIT.json"
OUT = ROOT / "outputs/c3g_g2_recovery_class_template_registry"
ARTIFACT = OUT / "G2_RECOVERY_CLASS_TEMPLATE_REGISTRY.json"


def load(path: Path):
    return json.loads(path.read_text())


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    data = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(data).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def main() -> int:
    g1 = load(G1)

    classes = [
        {
            "class_id": "CONTACT_ORDER",
            "physical_mechanism": "contact timing / close ordering",
            "source_failure_signals": ["NO_CONTACT", "FAILED_GRASP"],
            "source_template_support": {"source_tasks": ["libero_spatial_swap/task5"], "count": 1},
            "object_centric_template_ids": ["source_template_row0", "source_template_row4"],
            "world_frame_template_ids": ["WF_TASK5_CONTACT_ORDER"],
            "eqcrg_operator_ids": ["EQ_NOMINAL"],
            "support_status": "PROVISIONAL_ONE_SOURCE_TASK",
            "heldout_required": True,
        },
        {
            "class_id": "DEPTH_OFFSET",
            "physical_mechanism": "depth too shallow or too deep",
            "source_failure_signals": ["NO_CONTACT", "FAILED_GRASP", "FAILED_LIFT"],
            "source_template_support": {"source_tasks": [], "count": 0},
            "object_centric_template_ids": [],
            "world_frame_template_ids": [],
            "eqcrg_operator_ids": ["EQ_DEPTH_NEG", "EQ_DEPTH_POS"],
            "support_status": "GEOMETRY_ONLY_UNSUPPORTED_SOURCE_CLASS",
            "heldout_required": True,
        },
        {
            "class_id": "WRIST_ORIENTATION_OFFSET",
            "physical_mechanism": "wrist angle or orientation error",
            "source_failure_signals": ["FAILED_GRASP", "NO_CONTACT"],
            "source_template_support": {"source_tasks": [], "count": 0},
            "object_centric_template_ids": [],
            "world_frame_template_ids": [],
            "eqcrg_operator_ids": ["EQ_YAW_NEG", "EQ_YAW_POS"],
            "support_status": "GEOMETRY_ONLY_UNSUPPORTED_SOURCE_CLASS",
            "heldout_required": True,
        },
        {
            "class_id": "LATERAL_OFFSET",
            "physical_mechanism": "lateral position error",
            "source_failure_signals": ["NO_CONTACT", "FAILED_GRASP", "PLACE_FAILURE"],
            "source_template_support": {"source_tasks": [], "count": 0},
            "object_centric_template_ids": [],
            "world_frame_template_ids": [],
            "eqcrg_operator_ids": ["EQ_LATERAL_NEG", "EQ_LATERAL_POS"],
            "support_status": "GEOMETRY_ONLY_UNSUPPORTED_SOURCE_CLASS",
            "heldout_required": True,
        },
        {
            "class_id": "TOP_GRASP_APPROACH",
            "physical_mechanism": "top-grasp approach/contact topology",
            "source_failure_signals": ["NO_CONTACT", "FAILED_GRASP"],
            "source_template_support": {"source_tasks": [], "count": 0},
            "object_centric_template_ids": [],
            "world_frame_template_ids": [],
            "eqcrg_operator_ids": ["EQ_NOMINAL", "EQ_DEPTH_NEG", "EQ_DEPTH_POS"],
            "support_status": "NOT_EXPLICITLY_LABELED_IN_CURRENT_SOURCE_LIBRARY",
            "heldout_required": True,
        },
        {
            "class_id": "SIDE_CONTACT",
            "physical_mechanism": "side-contact recovery",
            "source_failure_signals": ["NO_CONTACT", "FAILED_GRASP"],
            "source_template_support": {"source_tasks": [], "count": 0},
            "object_centric_template_ids": [],
            "world_frame_template_ids": [],
            "eqcrg_operator_ids": [],
            "support_status": "UNSUPPORTED_ABSTAIN",
            "heldout_required": True,
        },
        {
            "class_id": "SOURCE_SUPPORT_CHANGE",
            "physical_mechanism": "source support changes (table, drawer, ramekin, box)",
            "source_failure_signals": ["NO_CONTACT", "FAILED_GRASP", "FAILED_LIFT"],
            "source_template_support": {"source_tasks": ["libero_spatial_swap/task5"], "count": 1},
            "object_centric_template_ids": ["source_template_row0", "source_template_row4"],
            "world_frame_template_ids": ["WF_TASK5_SOURCE_RAMEKIN"],
            "eqcrg_operator_ids": ["EQ_NOMINAL"],
            "support_status": "ONE_SOURCE_SUPPORT_ONLY_NOT_GENERALIZED",
            "heldout_required": True,
        },
        {
            "class_id": "GOAL_SUPPORT_CHANGE",
            "physical_mechanism": "goal support changes (plate, bowl, stove, rack)",
            "source_failure_signals": ["PLACE_FAILURE", "RELEASE_FAILURE", "DROP_OR_SLIP"],
            "source_template_support": {"source_tasks": ["libero_spatial_swap/task5"], "count": 1},
            "object_centric_template_ids": ["source_template_row0", "source_template_row4"],
            "world_frame_template_ids": ["WF_TASK5_GOAL_PLATE"],
            "eqcrg_operator_ids": ["EQ_NOMINAL"],
            "support_status": "ONE_SOURCE_SUPPORT_ONLY_NOT_GENERALIZED",
            "heldout_required": True,
        },
    ]

    k8_templates = {
        "WORLD_FRAME_K8": {
            "budget": 8,
            "slot_0": "Base",
            "slots_1_to_7": "seven frozen world-frame candidates",
            "source_outcome_dependency": "source metadata only",
            "current_implementation_status": "TASK5_MATCHED_CONTROL_ONLY",
        },
        "OBJECT_CENTRIC_SOURCE_K8": {
            "budget": 8,
            "slot_0": "Base",
            "slots_1_to_2": ["source_template_row0", "source_template_row4"],
            "slots_3_to_7": "bounded source-template parameter variants",
            "source_outcome_dependency": "source success library only; target outcomes forbidden",
            "current_implementation_status": "TASK5_SOURCE_ONLY",
        },
        "EQCRG_GEOMETRY_K8": {
            "budget": 8,
            "slot_0": "Base",
            "slots_1_to_7": [
                "EQ_NOMINAL",
                "EQ_DEPTH_NEG",
                "EQ_DEPTH_POS",
                "EQ_YAW_NEG",
                "EQ_YAW_POS",
                "EQ_LATERAL_NEG",
                "EQ_LATERAL_POS",
            ],
            "source_outcome_dependency": "none",
            "current_implementation_status": "DECLARED_7_OPERATOR_COMPILER; ROLE_GENERALIZATION_UNPROVEN",
        },
    }

    checks = {
        "outcome_blind_classification": True,
        "classes_not_task_name_only": all("physical_mechanism" in item for item in classes),
        "all_classes_have_explicit_support_status": all(item["support_status"] for item in classes),
        "three_equal_budget_families": all(item["budget"] == 8 for item in k8_templates.values()),
        "object_centric_has_two_historical_templates": k8_templates["OBJECT_CENTRIC_SOURCE_K8"]["slots_1_to_2"] == ["source_template_row0", "source_template_row4"],
        "eqcrg_has_seven_frozen_operators": len(k8_templates["EQCRG_GEOMETRY_K8"]["slots_1_to_7"]) == 7,
        "no_class_claimed_generalized": not any(item["support_status"] == "GENERALIZED" for item in classes),
        "g3_source_support_gate_fails": sum(item["source_template_support"]["count"] >= 2 for item in classes) == 0,
        "g3_requires_source_expansion": True,
        "g4_not_authorized": True,
    }
    status = "G2_OUTCOME_BLIND_CLASS_TEMPLATE_REGISTRY_PASS_SOURCE_EXPANSION_REQUIRED" if all(checks.values()) else "G2_CLASS_TEMPLATE_REGISTRY_FAIL_CLOSED"
    result = {
        "schema_version": "c3g_g2_recovery_class_template_registry_v1",
        "status": status,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "outcome_blind": True,
        "target_outcome_fields_read": 0,
        "simulator_started": False,
        "provider_requests": 0,
        "candidate_executions": 0,
        "automatic_retry": False,
        "class_registry": classes,
        "equal_budget_template_families": k8_templates,
        "support_rule": "A class is generalized only with >=2 distinct source tasks and a disjoint held-out target; otherwise it is provisional or unsupported.",
        "source_expansion_required": {
            "required_before_g3": True,
            "minimum_additional_source_tasks": 3,
            "reason": "G3 requires >=4 source tasks, while G1 found one source task.",
            "must_include": ["at least one second source task for each intended physical class", "a separate held-out target split"],
        },
        "g3_gate": "BLOCKED_UNTIL_SOURCE_LIBRARY_SUPPORT_AND_HELDOUT_SPLIT_ARE_FROZEN",
        "input_g1_sha256": sha256_file(G1),
        "checks": checks,
    }
    result["registry_sha256"] = sha256_json(result)
    atomic_json(ARTIFACT, result)
    print(json.dumps({"status": status, "artifact": str(ARTIFACT), "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
