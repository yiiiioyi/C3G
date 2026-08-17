#!/usr/bin/env python3
"""Independent validation for the CONTACT_ORDER G3-B split preflight."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "outputs/c3g_g3_contact_order_split/v1/G3_CONTACT_ORDER_SOURCE_HELDOUT_SPLIT_PREFLIGHT_V1.json"
OUT = ROOT / "outputs/c3g_g3_contact_order_split/v1/G3_CONTACT_ORDER_SOURCE_HELDOUT_SPLIT_PREFLIGHT_V1_INDEPENDENT_VALIDATION.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def main() -> int:
    artifact = json.loads(ARTIFACT.read_text())
    targets = artifact["heldout_target_tasks"]
    pilot = artifact["pilot"]
    source_keys = [row["task_key"] for row in artifact["source_tasks"]]
    target_keys = [row["task_key"] for row in targets]
    checks = {
        "artifact_status_pass": artifact.get("status") == "G3_CONTACT_ORDER_SPLIT_PREFLIGHT_PASS_G3C_READY_NOT_EXECUTED",
        "artifact_self_hash_exact": artifact.get("preflight_sha256") == sha256_json({key: value for key, value in artifact.items() if key != "preflight_sha256"}),
        "two_source_two_target_disjoint": source_keys == ["libero_spatial_swap/task4", "libero_spatial_swap/task5"]
        and target_keys == ["libero_spatial_swap/task6", "libero_spatial_swap/task7"]
        and not (set(source_keys) & set(target_keys)),
        "target_assets_exact": all(
            sha256_file(Path(row["bddl_path"])) == row["bddl_sha256"]
            and sha256_file(Path(row["init_path"])) == row["init_sha256"]
            for row in targets
        ),
        "parent_orders_exact": all(
            [row["parent_rank"] for row in rows] == [0, 1]
            and all(isinstance(row["environment_seed"], int) and isinstance(row["episode_index"], int) for row in rows)
            for rows in artifact["target_parent_order"].values()
        ),
        "k8_controls_exact": len(pilot["arms"]) == 8
        and [row["arm_index"] for row in pilot["arms"]] == list(range(8))
        and pilot["branch_count"] == 3 * 2 * 8 * 3 == 144,
        "role_contract_exact": {row["role"] for row in pilot["arms"]} >= {"baseline", "source_template", "geometry_only", "negative_control", "abstain", "analysis_only_upper_bound"},
        "oracle_analysis_only": next(row for row in pilot["arms"] if row["arm_id"] == "ORACLE_AT_K")["deployable"] is False,
        "boundary_zero": artifact["execution_boundary"] == {
            "simulator_started": False,
            "provider_requests": 0,
            "candidate_executions": 0,
            "target_outcome_fields_read": 0,
            "automatic_retry": False,
        },
        "producer_checks_all_pass": all(artifact["checks"].values()),
    }
    result = {
        "schema_version": "c3g_g3_contact_order_source_heldout_split_preflight_v1_independent_validation",
        "status": "PASS" if all(checks.values()) else "FAIL_CLOSED",
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
        "artifact": str(ARTIFACT.relative_to(ROOT)),
        "artifact_sha256": sha256_file(ARTIFACT),
        "checks": checks,
        "passed_check_count": sum(bool(value) for value in checks.values()),
        "check_count": len(checks),
        "execution_boundary": {
            "simulator_started": False,
            "provider_requests": 0,
            "candidate_executions": 0,
            "target_outcome_fields_read": 0,
            "automatic_retry": False,
        },
    }
    atomic_json(OUT, result)
    print(json.dumps({"status": result["status"], "artifact": str(OUT), "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
