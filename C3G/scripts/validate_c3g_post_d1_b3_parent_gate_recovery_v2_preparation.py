#!/usr/bin/env python3
"""Independent no-simulator validator for B3 parent-gate recovery preparation."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/b3_narrowed_confirmatory_v1"
PREPARATION = CONTROL / "B3_PARENT_GATE_RECOVERY_V2_PREPARATION.json"
VALIDATION = CONTROL / "B3_PARENT_GATE_RECOVERY_V2_PREPARATION_INDEPENDENT_VALIDATION.json"
FAILURE = CONTROL / "B3_PARENT_GATE_INFRASTRUCTURE_FAILURE.json"
PROTOCOL = CONTROL / "B3_PROTOCOL.json"
PARENTS = CONTROL / "B3_PLANNED_PARENT_INVENTORY.jsonl"
ORDER = CONTROL / "B3_EXECUTION_ORDER.jsonl"
PREREG_VALIDATION = CONTROL / "B3_PREREGISTRATION_INDEPENDENT_VALIDATION.json"
RUNNER = ROOT / "scripts/materialize_c3g_post_d1_b3_parents.py"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if VALIDATION.exists():
        raise SystemExit("B3_PARENT_RECOVERY_VALIDATION_NOT_FRESH")
    prep = json.loads(PREPARATION.read_text())
    recovery = ROOT / prep["recovery_output"]
    failure = json.loads(FAILURE.read_text())
    parents = [json.loads(line) for line in PARENTS.read_text().splitlines() if line]
    order = [json.loads(line) for line in ORDER.read_text().splitlines() if line]
    runner_text = RUNNER.read_text()
    checks = {
        "preparation_ready": prep.get("status") == "B3_PARENT_GATE_RECOVERY_V2_READY_AWAITING_EXPLICIT_AUTHORIZATION",
        "attempt1_preserved_exact": prep.get("attempt1_failure_sha256") == sha256(FAILURE) and failure.get("completed_parents") == 0,
        "frozen_sources_exact": (
            prep.get("frozen_protocol_sha256") == sha256(PROTOCOL)
            and prep.get("planned_parent_inventory_sha256") == sha256(PARENTS)
            and prep.get("execution_order_sha256") == sha256(ORDER)
            and prep.get("preregistration_validation_sha256") == sha256(PREREG_VALIDATION)
        ),
        "runner_hash_exact": prep.get("recovery_runner_sha256") == sha256(RUNNER),
        "inventory_order_exact": len(parents) == 54 and len(order) == 1296,
        "recovery_output_fresh": not recovery.exists(),
        "display_100_currently_free": not Path("/tmp/.X11-unix/X100").exists() and not Path("/tmp/.X100-lock").exists(),
        "runner_control_output_separated": (
            'OUT = Path(os.environ.get("C3G_POST_D1_B3_PARENT_ROOT", str(CONTROL))).resolve()' in runner_text
            and 'PROTOCOL = CONTROL / "B3_PROTOCOL.json"' in runner_text
            and 'PLANNED = CONTROL / "B3_PLANNED_PARENT_INVENTORY.jsonl"' in runner_text
        ),
        "zero_execution_not_authorized": (
            prep.get("execution_authorized") is False
            and all(prep.get(key) == 0 for key in ("simulator_reset", "env_step", "provider_request", "candidate_execution", "outcome_read"))
            and prep.get("automatic_retry") is False
        ),
        "scientific_contract_unchanged": (
            prep.get("scientific_protocol_modified") is False
            and prep.get("parent_inventory_modified") is False
            and prep.get("execution_order_modified") is False
        ),
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_post_d1_b3_parent_gate_recovery_v2_preparation_independent_validation_v1",
        "status": "B3_PARENT_GATE_RECOVERY_V2_PREPARATION_INDEPENDENT_VALIDATION_PASS_AWAITING_AUTHORIZATION" if passed == len(checks) else "B3_PARENT_GATE_RECOVERY_V2_PREPARATION_INDEPENDENT_VALIDATION_FAIL",
        "imports_preparation_builder": False,
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "simulator_reset": 0,
        "env_step": 0,
    }
    atomic(VALIDATION, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
