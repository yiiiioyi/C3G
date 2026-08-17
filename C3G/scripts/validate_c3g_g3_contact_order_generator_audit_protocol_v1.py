#!/usr/bin/env python3
"""Static independent validation for the G3-C compiler audit protocol."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v1/G3_CONTACT_ORDER_GENERATOR_AUDIT_PROTOCOL_V1.json"
OUT = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v1/G3_CONTACT_ORDER_GENERATOR_AUDIT_PROTOCOL_V1_INDEPENDENT_VALIDATION.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def main() -> int:
    artifact = json.loads(ARTIFACT.read_text())
    declarations = artifact["declarations"]
    ids = [row["declaration_id"] for row in declarations]
    checks = {
        "status_ready": artifact.get("status") == "G3C_OUTCOME_BLIND_GENERATOR_AUDIT_PROTOCOL_READY",
        "self_hash_exact": artifact.get("protocol_sha256") == sha256_json({key: value for key, value in artifact.items() if key != "protocol_sha256"}),
        "class_exact": artifact.get("class_id") == "CONTACT_ORDER",
        "task_order_exact": [row["task_key"] for row in artifact["task_order"]] == ["libero_spatial_swap/task4", "libero_spatial_swap/task5", "libero_spatial_swap/task6", "libero_spatial_swap/task7"],
        "role_order_exact": [row["role"] for row in artifact["task_order"]] == ["source", "source", "heldout_target", "heldout_target"],
        "declaration_count_exact": artifact.get("declared_k") == len(declarations) == 9,
        "declaration_ids_unique": len(set(ids)) == 9,
        "frozen_operator_ids_exact": artifact["frozen_operator_ids"] == ["EQ_NOMINAL", "EQ_DEPTH_NEG", "EQ_DEPTH_POS", "EQ_YAW_NEG", "EQ_YAW_POS", "EQ_LATERAL_NEG", "EQ_LATERAL_POS"],
        "source_template_provenance_exact": [row.get("source_task") for row in declarations[:2]] == ["libero_spatial_swap/task4", "libero_spatial_swap/task5"],
        "runtime_boundary_zero": artifact["execution_boundary"] == {"simulator_started": False, "simulator_resets": 0, "env_steps": 0, "candidate_executions": 0, "provider_requests": 0, "target_outcome_fields_read": 0, "automatic_retry": False},
        "witness_no_candidate_steps": artifact["runtime_witness"]["candidate_env_steps"] == 0 and artifact["runtime_witness"]["provider_requests"] == 0 and artifact["runtime_witness"]["target_outcome_fields_read"] == 0,
        "runner_present": (ROOT / artifact["runner"]).is_file() and len(artifact["inputs"]["compiler_sha256"]) == 64,
        "producer_checks_all_pass": all(artifact["checks"].values()),
    }
    result = {"schema_version": "c3g_g3_contact_order_generator_audit_protocol_v1_independent_validation", "status": "PASS" if all(checks.values()) else "FAIL_CLOSED", "validated_at_utc": datetime.now(timezone.utc).isoformat(), "artifact": str(ARTIFACT.relative_to(ROOT)), "artifact_sha256": sha256_file(ARTIFACT), "checks": checks, "passed_check_count": sum(bool(value) for value in checks.values()), "check_count": len(checks), "execution_boundary": {"simulator_started": False, "simulator_resets": 0, "env_steps": 0, "candidate_executions": 0, "provider_requests": 0, "target_outcome_fields_read": 0, "automatic_retry": False}}
    atomic_json(OUT, result)
    print(json.dumps({"status": result["status"], "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
