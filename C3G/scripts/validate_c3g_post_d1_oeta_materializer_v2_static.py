#!/usr/bin/env python3
"""Independent static validation of OETA materializer V2 raw evidence."""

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
LOCK = CONTROL / "OETA_MATERIALIZER_IMPLEMENTATION_LOCK_V2.json"
MATERIALIZER = ROOT / "scripts/materialize_c3g_post_d1_oeta_twins.py"
REPORT = CONTROL / "OETA_MATERIALIZER_V2_STATIC_INDEPENDENT_VALIDATION.json"


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if REPORT.exists():
        raise SystemExit("OETA_MATERIALIZER_V2_STATIC_VALIDATION_NOT_FRESH")
    lock = json.loads(LOCK.read_text())
    source = MATERIALIZER.read_text()
    probe = CONTROL / "v2_static_guard_probe"
    env = os.environ.copy()
    env.update({"PYTHONPATH": str(ROOT), "C3G_POST_D1_OETA_PAIR_ROOT": str(probe)})
    guard = subprocess.run([sys.executable, str(MATERIALIZER)], cwd=ROOT, env=env, text=True, capture_output=True, timeout=30, check=False)
    raw_tokens = ("trajectory_path", "contacts_path", "target_positions_xyz_m", "trajectory_file_sha256", "contact_file_sha256")
    checks = {
        "v2_status_exact": lock.get("status") == "OETA_MATERIALIZER_V2_RAW_PASSIVE_EVIDENCE_FROZEN_NOT_AUTHORIZED",
        "materializer_hash_exact": sha256_file(MATERIALIZER) == lock["materializer_sha256"],
        "raw_evidence_tokens_present": all(token in source for token in raw_tokens),
        "raw_counts_exact": lock["raw_evidence_contract"]["trajectory_npz_per_side_repeat"] == lock["raw_evidence_contract"]["contact_json_per_side_repeat"] == 126,
        "summary_only_forbidden": lock["raw_evidence_contract"]["summary_only_validation_forbidden"] is True,
        "authorization_absent": not (CONTROL / "OETA_PAIR_MATERIALIZATION_AUTHORIZATION.json").exists(),
        "guard_fail_closed": guard.returncode != 0 and "OETA_EXPLICIT_PAIR_MATERIALIZATION_AUTHORIZATION_REQUIRED" in guard.stdout + guard.stderr,
        "guard_no_output": not probe.exists(),
        "zero_execution": all(value == 0 for value in lock["execution_counters"].values()),
    }
    passed = sum(checks.values())
    value = {"status": "OETA_MATERIALIZER_V2_STATIC_INDEPENDENT_VALIDATION_PASS_NOT_AUTHORIZED" if passed == len(checks) else "OETA_MATERIALIZER_V2_STATIC_INDEPENDENT_VALIDATION_FAIL", "checks": checks, "passed": passed, "total": len(checks), "imports_materializer": False, "simulator_reset": 0, "env_step": 0, "provider_request": 0, "candidate_execution": 0, "outcome_read": 0}
    atomic(REPORT, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
