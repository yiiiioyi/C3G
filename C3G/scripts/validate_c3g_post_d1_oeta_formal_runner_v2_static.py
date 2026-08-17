#!/usr/bin/env python3
"""Independent static validation of OETA formal runner V2 identity evidence."""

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
LOCK = CONTROL / "OETA_FORMAL_RUNNER_IMPLEMENTATION_LOCK_V2.json"
RUNNER = ROOT / "scripts/run_c3g_post_d1_oeta_formal_1008.py"
REPORT = CONTROL / "OETA_FORMAL_RUNNER_V2_STATIC_INDEPENDENT_VALIDATION.json"


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if REPORT.exists():
        raise SystemExit("OETA_FORMAL_V2_STATIC_VALIDATION_NOT_FRESH")
    lock = json.loads(LOCK.read_text())
    source = RUNNER.read_text()
    probe = CONTROL / "formal_v2_static_guard_probe"
    env = os.environ.copy()
    env.update({"PYTHONPATH": str(ROOT), "C3G_POST_D1_OETA_RUN_ROOT": str(probe), "C3G_POST_D1_OETA_PAIR_ROOT": str(CONTROL / "pair_probe")})
    guard = subprocess.run([sys.executable, str(RUNNER)], cwd=ROOT, env=env, text=True, capture_output=True, timeout=30, check=False)
    fields = ("closure_expected", "closure_actual", "visible_expected", "visible_actual", "contact_expected", "contact_actual", "friction_expected", "friction_actual", "target_geom_indices", "env_step_before_identity", "provider_request_before_identity")
    checks = {
        "v2_status_exact": lock.get("status") == "OETA_FORMAL_1008_RUNNER_V2_BRANCH_IDENTITY_EVIDENCE_FROZEN_NOT_AUTHORIZED",
        "runner_hash_exact": sha256_file(RUNNER) == lock["formal_runner_sha256"],
        "identity_artifact_name_exact": lock["branch_identity_artifact"] == "oeta_preaction_identity.json" and '"oeta_preaction_identity.json"' in source,
        "all_identity_fields_published": all(field in source for field in fields),
        "identity_written_to_tmp": "repeat-{coordinate['repeat_id']}.tmp" in source and "formal_identity_evidence_path" in source,
        "branch_engine_manifest_will_register_file": "engine.run_branch" in source and "engine.atomic_json(Path(parent[\"formal_identity_evidence_path\"])" in source,
        "authorization_absent": not (CONTROL / "OETA_FORMAL_1008_AUTHORIZATION.json").exists(),
        "guard_fail_closed": guard.returncode != 0 and "OETA_FORMAL_EXPLICIT_AUTHORIZATION_REQUIRED" in guard.stdout + guard.stderr,
        "guard_no_output": not probe.exists(),
        "zero_execution": all(value == 0 for value in lock["execution_counters"].values()),
    }
    passed = sum(checks.values())
    value = {"status": "OETA_FORMAL_RUNNER_V2_STATIC_INDEPENDENT_VALIDATION_PASS_NOT_AUTHORIZED" if passed == len(checks) else "OETA_FORMAL_RUNNER_V2_STATIC_INDEPENDENT_VALIDATION_FAIL", "checks": checks, "passed": passed, "total": len(checks), "imports_runner": False, "simulator_reset": 0, "env_step": 0, "provider_request": 0, "candidate_execution": 0, "outcome_read": 0, "formal_branch": 0}
    atomic(REPORT, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
