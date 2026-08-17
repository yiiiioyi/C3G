#!/usr/bin/env python3
"""Independent validation for CONTACT_ORDER source-only reconciliation V1."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PREREG = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration"
ARTIFACT = PREREG / "G3_CONTACT_ORDER_SOURCE_SUPPORT_RECONCILIATION_V1.json"
SOURCE_VALIDATOR = ROOT / "scripts/validate_c3g_g3_source_library_expansion.py"
OUT = PREREG / "G3_CONTACT_ORDER_SOURCE_SUPPORT_RECONCILIATION_V1_INDEPENDENT_VALIDATION.json"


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


def source_validator():
    spec = importlib.util.spec_from_file_location("g3_source_reconciliation_independent", SOURCE_VALIDATOR)
    if spec is None or spec.loader is None:
        raise RuntimeError("G3_CONTACT_ORDER_RECONCILIATION_INDEPENDENT_IMPORT_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    artifact = json.loads(ARTIFACT.read_text())
    validator = source_validator()
    evidence = artifact["source_evidence"]
    task4 = evidence["libero_spatial_swap/task4"]
    task5 = evidence["libero_spatial_swap/task5"]
    checks = {
        "artifact_status_pass": artifact.get("status") == "G3_CONTACT_ORDER_SOURCE_SUPPORT_RECONCILIATION_PASS_TWO_SOURCE_TASKS",
        "artifact_self_hash_exact": artifact.get("reconciliation_sha256") == sha256_json({key: value for key, value in artifact.items() if key != "reconciliation_sha256"}),
        "contact_order_only_two_distinct_sources": [row["task_key"] for row in artifact["source_tasks"]] == ["libero_spatial_swap/task4", "libero_spatial_swap/task5"]
        and all("CONTACT_ORDER" in row["physical_mechanisms"] for row in artifact["source_tasks"]),
        "task4_records_revalidate": len(task4) == 2 and all(validator.validate_parent(entry) for entry in task4),
        "task5_trajectories_revalidate": len(task5) == 2 and all(
            row["repeat_count"] == 3
            and row["repeat_exact"]
            and (ROOT / row["registered_trajectory"]).exists()
            and sha256_file(ROOT / row["registered_trajectory"]) == row["trajectory_sha256"]
            for row in task5
        ),
        "task3_negative_branch_preserved": artifact["task3_negative_branch"]["role"].startswith("preserved_failed"),
        "execution_boundary_zero": artifact["execution_boundary"] == {
            "simulator_started": False,
            "provider_requests": 0,
            "candidate_executions": 0,
            "target_outcome_fields_read": 0,
            "automatic_retry": False,
        },
        "producer_checks_all_pass": all(artifact["checks"].values()),
    }
    result = {
        "schema_version": "c3g_g3_contact_order_source_support_reconciliation_v1_independent_validation",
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
