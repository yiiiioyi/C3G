#!/usr/bin/env python3
"""Static independent validation for G3-C V2 protocol."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v2/G3_CONTACT_ORDER_GENERATOR_AUDIT_PROTOCOL_V2.json"
OUT = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v2/G3_CONTACT_ORDER_GENERATOR_AUDIT_PROTOCOL_V2_INDEPENDENT_VALIDATION.json"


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
    checks = {
        "status_ready": artifact.get("status") == "G3C_V2_OUTCOME_BLIND_GENERATOR_AUDIT_PROTOCOL_READY",
        "self_hash_exact": artifact.get("protocol_sha256") == sha256_json({key: value for key, value in artifact.items() if key != "protocol_sha256"}),
        "v1_failure_preserved": Path(ROOT / artifact["repair"]["v1_failure_preserved"]).is_file() and len(artifact["repair"]["v1_failure_sha256"]) == 64,
        "goal_subject_rule_exact": artifact["target_selector"]["method"] == "official_bddl_goal_subject" and artifact["target_selector"]["outcome_blind"] is True,
        "task_order_exact": [row["task_key"] for row in artifact["task_order"]] == ["libero_spatial_swap/task4", "libero_spatial_swap/task5", "libero_spatial_swap/task6", "libero_spatial_swap/task7"],
        "declarations_exact": artifact.get("declared_k") == 9 and len({row["declaration_id"] for row in artifact["declarations"]}) == 9,
        "boundary_zero": artifact["execution_boundary"] == {"simulator_started": False, "simulator_resets": 0, "env_steps": 0, "candidate_executions": 0, "provider_requests": 0, "target_outcome_fields_read": 0, "automatic_retry": False},
        "runner_present": (ROOT / artifact["runner"]).is_file(),
        "producer_checks_all_pass": all(artifact["checks"].values()),
    }
    result = {"schema_version": "c3g_g3_contact_order_generator_audit_protocol_v2_independent_validation", "status": "PASS" if all(checks.values()) else "FAIL_CLOSED", "validated_at_utc": datetime.now(timezone.utc).isoformat(), "artifact": str(ARTIFACT.relative_to(ROOT)), "artifact_sha256": sha256_file(ARTIFACT), "checks": checks, "passed_check_count": sum(bool(value) for value in checks.values()), "check_count": len(checks), "execution_boundary": {"simulator_started": False, "simulator_resets": 0, "env_steps": 0, "candidate_executions": 0, "provider_requests": 0, "target_outcome_fields_read": 0, "automatic_retry": False}}
    atomic_json(OUT, result)
    print(json.dumps({"status": result["status"], "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
