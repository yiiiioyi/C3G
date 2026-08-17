#!/usr/bin/env python3
"""Independent static/fail-closed audit of the OETA formal runner."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/oeta_observation_equivalent_twins_v1"
LOCK = CONTROL / "OETA_FORMAL_RUNNER_IMPLEMENTATION_LOCK.json"
RUNNER = ROOT / "scripts/run_c3g_post_d1_oeta_formal_1008.py"
REPORT = CONTROL / "OETA_FORMAL_RUNNER_STATIC_INDEPENDENT_VALIDATION.json"
PATHS = {
    "formal_runner": RUNNER,
    "exercised_eqcrg_branch_engine": ROOT / "scripts/run_c3g_post_d1_b2_eqcrg_formal_144.py",
    "pair_gate_validator": ROOT / "scripts/validate_c3g_post_d1_oeta_pair_gate.py",
    "protocol": CONTROL / "OETA_PREREGISTERED_PROTOCOL.json",
    "execution_order": CONTROL / "OETA_EXECUTION_ORDER.jsonl",
}


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if REPORT.exists():
        raise SystemExit("OETA_FORMAL_STATIC_VALIDATION_NOT_FRESH")
    lock = json.loads(LOCK.read_text())
    source = RUNNER.read_text()
    probe = CONTROL / "formal_v1_static_guard_probe"
    env = os.environ.copy()
    env.update({"PYTHONPATH": str(ROOT), "C3G_POST_D1_OETA_RUN_ROOT": str(probe), "C3G_POST_D1_OETA_PAIR_ROOT": str(CONTROL / "pair_probe")})
    guard = subprocess.run([sys.executable, str(RUNNER)], cwd=ROOT, env=env, text=True, capture_output=True, timeout=30, check=False)
    identity_tokens = ("OETA formal closure identity mismatch", "OETA formal visible observation identity mismatch", "OETA formal contact identity mismatch", "OETA formal friction model identity mismatch")
    guard_tokens = ("OETA_FORMAL_EXPLICIT_VERSIONED_PATHS_REQUIRED", "OETA_FORMAL_EXPLICIT_AUTHORIZATION_REQUIRED", "pair_gate_pass", "coordinates_unique", "cpu_guard", "OETA_FORMAL_INFRASTRUCTURE_HARD_STOP", "automatic_retry")
    checks = {
        "lock_status_exact": lock.get("status") == "OETA_FORMAL_1008_RUNNER_FROZEN_NOT_AUTHORIZED",
        "all_source_hashes_exact": all(sha256_file(path) == lock["source_sha256"][name] for name, path in PATHS.items()),
        "workload_exact": lock["workload"] == {"pairs": 21, "side_parents": 42, "formal_k": 8, "repeats": 3, "branches": 1008},
        "uses_exercised_engine": "run_c3g_post_d1_b2_eqcrg_formal_144" in source and "engine.run_branch" in source,
        "restore_replays_friction": "friction[:] = canonical" in source and "friction[np.asarray(indices, dtype=np.int64), 0]" in source,
        "all_identity_checks_present": all(token in source for token in identity_tokens),
        "all_runtime_guards_present": all(token in source for token in guard_tokens),
        "authorization_absent": not (CONTROL / "OETA_FORMAL_1008_AUTHORIZATION.json").exists(),
        "guard_fail_closed": guard.returncode != 0 and "OETA_FORMAL_EXPLICIT_AUTHORIZATION_REQUIRED" in guard.stdout + guard.stderr,
        "guard_no_output": not probe.exists(),
        "zero_execution": all(value == 0 for value in lock["execution_counters"].values()),
    }
    passed = sum(checks.values())
    value = {"status": "OETA_FORMAL_RUNNER_STATIC_INDEPENDENT_VALIDATION_PASS_NOT_AUTHORIZED" if passed == len(checks) else "OETA_FORMAL_RUNNER_STATIC_INDEPENDENT_VALIDATION_FAIL", "checks": checks, "passed": passed, "total": len(checks), "imports_runner": False, "guard_returncode": guard.returncode, "simulator_reset": 0, "env_step": 0, "provider_request": 0, "candidate_execution": 0, "outcome_read": 0, "formal_branch": 0}
    atomic(REPORT, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
