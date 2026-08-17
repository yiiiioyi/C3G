#!/usr/bin/env python3
"""Independent static and fail-closed validation of the OETA materializer."""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/oeta_observation_equivalent_twins_v1"
LOCK = CONTROL / "OETA_MATERIALIZER_IMPLEMENTATION_LOCK.json"
REPORT = CONTROL / "OETA_MATERIALIZER_IMPLEMENTATION_INDEPENDENT_VALIDATION.json"
PATHS = {
    "materializer": ROOT / "scripts/materialize_c3g_post_d1_oeta_twins.py",
    "protocol": CONTROL / "OETA_PREREGISTERED_PROTOCOL.json",
    "pair_inventory": CONTROL / "OETA_PLANNED_PAIR_INVENTORY.jsonl",
    "execution_order": CONTROL / "OETA_EXECUTION_ORDER.jsonl",
    "preregistration_validation": CONTROL / "OETA_PREREGISTRATION_INDEPENDENT_VALIDATION.json",
}


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if REPORT.exists():
        raise SystemExit("OETA_MATERIALIZER_VALIDATION_NOT_FRESH")
    lock = json.loads(LOCK.read_text())
    source = PATHS["materializer"].read_text()
    tree = ast.parse(source)
    functions = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    authorization = CONTROL / "OETA_PAIR_MATERIALIZATION_AUTHORIZATION.json"
    probe = CONTROL / "independent_static_guard_probe"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    env["C3G_POST_D1_OETA_PAIR_ROOT"] = str(probe)
    guard = subprocess.run([sys.executable, str(PATHS["materializer"])], cwd=ROOT, env=env, text=True, capture_output=True, timeout=30, check=False)
    required_tokens = (
        "OETA_EXPLICIT_PAIR_MATERIALIZATION_AUTHORIZATION_REQUIRED",
        "target_geom_indices",
        "geom_contype",
        "geom_conaffinity",
        "friction[np.asarray(indices, dtype=np.int64), 0]",
        "friction[:] = canonical",
        "stable_observation_bytes",
        "fresh_restore_visible_exact",
        "difference_indices_exact",
        "passive_stable",
        "repeat_equality",
        "OETA_PAIR_MATERIALIZATION_INFRASTRUCTURE_HARD_STOP",
        "automatic_retry",
    )
    checks = {
        "lock_status_exact": lock.get("status") == "OETA_MATERIALIZER_IMPLEMENTATION_FROZEN_NOT_AUTHORIZED",
        "source_hashes_exact": all(sha256_file(path) == lock["source_sha256"][name] for name, path in PATHS.items()),
        "authorization_absent": not authorization.exists() and lock["authorization_present"] is False,
        "guard_rejects_without_authorization": guard.returncode != 0 and "OETA_EXPLICIT_PAIR_MATERIALIZATION_AUTHORIZATION_REQUIRED" in guard.stdout + guard.stderr,
        "guard_creates_no_output": not probe.exists(),
        "required_functions_present": {"adapter_for", "target_geom_indices", "apply_friction", "visible_hash", "main"}.issubset(functions),
        "all_invariant_tokens_present": all(token in source for token in required_tokens),
        "fresh_root_required": "OETA_EXPLICIT_VERSIONED_PAIR_ROOT_REQUIRED" in source and "OETA_PAIR_MATERIALIZATION_OUTPUT_NOT_FRESH" in source,
        "workload_accounting_exact": lock["materialization_workload"] == {"pairs": 21, "initial_resets": 21, "fresh_side_reconstruction_resets": 42, "total_resets": 63, "passive_env_steps": 7560, "provider_requests": 0, "candidate_executions": 0},
        "zero_execution": all(value == 0 for value in lock["execution_counters"].values()),
    }
    passed = sum(checks.values())
    value = {
        "status": "OETA_MATERIALIZER_IMPLEMENTATION_INDEPENDENT_VALIDATION_PASS_NOT_AUTHORIZED" if passed == len(checks) else "OETA_MATERIALIZER_IMPLEMENTATION_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "imports_materializer": False,
        "guard_returncode": guard.returncode,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
    }
    atomic(REPORT, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
