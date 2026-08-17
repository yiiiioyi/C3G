#!/usr/bin/env python3
"""Validate the non-executing alias taxonomy and repair proposal."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = (
    ROOT
    / "outputs/c3g_p1_task_perturbation_feasibility_v1"
    / "p1_r6r2_s4_s6_authority_reconciliation_v1"
)
TAXONOMY = OUT / "P1_R6R2_S4_S6_PROPOSED_A3_TAXONOMY_EXTENSION_NOT_AUTHORIZED.json"
CONTRACT = OUT / "P1_R6R2_S4_S6_PROPOSED_ALIAS_REPAIR_CONTRACT_NOT_AUTHORIZED.json"
IMPACT = OUT / "P1_R6R2_S4_S6_ALIAS_REPAIR_IMPACT_AUDIT.json"
REPORT = OUT / "P1_R6R2_S4_S6_ALIAS_REPAIR_PROPOSAL_INDEPENDENT_VALIDATION.json"
ALIAS = (
    ROOT
    / "outputs/c3g_p1_task_perturbation_feasibility_v1"
    / "p1_s3_s6_r6_r1_alias_aware_audit_v1"
    / "P1_S3_S6_R6_R1_ALIAS_AWARE_LAST_WRITER_AUDIT.json"
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if REPORT.exists():
        raise SystemExit("ALIAS_REPAIR_PROPOSAL_VALIDATION_NOT_FRESH")
    taxonomy = json.loads(TAXONOMY.read_text(encoding="utf-8"))
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    impact = json.loads(IMPACT.read_text(encoding="utf-8"))
    alias = json.loads(ALIAS.read_text(encoding="utf-8"))
    observed_pairs = {
        frozenset((row["left"], row["right"]))
        for row in alias["alias_graph_before_restore"]
    }
    proposed_pairs = {
        frozenset(row["fields"]) for row in impact["alias_components_observed"]
    }
    checks = {
        "taxonomy_not_authorized": taxonomy["authorization_status"]
        == "PROPOSED_NOT_AUTHORIZED",
        "repair_not_authorized": contract["authorization_status"]
        == "PROPOSED_NOT_AUTHORIZED",
        "new_class_exact": taxonomy["new_class"]["id"] == 11
        and taxonomy["new_class"]["name"]
        == "CONTROLLER_NDARRAY_ALIAS_IN_PLACE_RESTORE_OVERWRITE",
        "single_repair_quota": taxonomy["repair_quota_if_authorized"] == 1
        and contract["repair_quota"] == 1,
        "observed_alias_pairs_complete": observed_pairs == proposed_pairs
        and len(observed_pairs) == 3,
        "no_additional_alias_components": impact[
            "additional_controller_alias_components_observed"
        ]
        == 0,
        "final_replay_only": contract["implementation_scope"]["allowed_region"]
        == "final frozen controller replay only",
        "existing_exact_array_helper_reused": "_assign_exact_array"
        in contract["implementation_scope"]["array_behavior"],
        "scalar_semantics_unchanged": contract["implementation_scope"][
            "scalar_behavior"
        ]
        == "retain existing _assign_numeric semantics",
        "early_replay_unchanged": contract["implementation_scope"][
            "early_replay_behavior"
        ]
        == "unchanged",
        "normal_rollout_unchanged": contract["implementation_scope"][
            "normal_rollout_behavior"
        ]
        == "unchanged",
        "forbidden_tolerance_preserved": any(
            "tolerance" in item for item in contract["forbidden_changes"]
        ),
        "a5_a7_contract_present": len(contract["required_a5_order"]) == 7
        and contract["required_a6"]["closure_fields_exact"] == 203
        and contract["required_a7"]["parents"] == 54,
        "production_restore_hash_unchanged": sha256_file(
            ROOT / "c3g/sim/libero_state.py"
        )
        == "c291af712f98548f03fbe38b72fd170795fc877f3f54c2d2e47d88966a9f12ae",
        "proposal_status_nonexecuting": impact["status"]
        == "P1_R6R2_S4_S6_ALIAS_REPAIR_DESIGN_AUDITED_NOT_EXECUTED",
    }
    status = (
        "P1_R6R2_S4_S6_ALIAS_REPAIR_PROPOSAL_INDEPENDENT_VALIDATION_PASS"
        if all(checks.values())
        else "P1_R6R2_S4_S6_ALIAS_REPAIR_PROPOSAL_INDEPENDENT_VALIDATION_FAILED"
    )
    report = {
        "schema_version": "c3g_p1_r6r2_s4_s6_alias_repair_proposal_independent_validation_v1",
        "status": status,
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "production_mutation": 0,
        "simulator_execution": 0,
        "taxonomy_sha256": sha256_file(TAXONOMY),
        "contract_sha256": sha256_file(CONTRACT),
        "impact_sha256": sha256_file(IMPACT),
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(REPORT, report)
    print(status)
    print(f"{report['checks_passed']}/{report['checks_total']}")
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
