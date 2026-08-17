#!/usr/bin/env python3
"""Independent recovery validator; does not import the recovery builder or runner."""

import hashlib
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f7_b_harm_collection_v1/recovery_attempt_2_v1"
CANONICAL = "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python"

def jh(v): return hashlib.sha256(json.dumps(v, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
def fh(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p): return json.loads(p.read_text())
def sh(d, f): return jh({k: v for k, v in d.items() if k != f}) == d[f]

def main():
    target = OUT / "F7_B3_RECOVERY_INDEPENDENT_VALIDATION.json"
    if target.exists(): raise RuntimeError("recovery validation already exists")
    env = load(OUT / "F7_B3_RECOVERY_ENVIRONMENT_LOCK.json")
    t0 = load(OUT / "F7_B3_RECOVERY_T0.json")
    probe = subprocess.run([CANONICAL, "-c", "import libero,robosuite,numpy,torch,c3g; print('PASS')"], cwd=ROOT, text=True, capture_output=True, timeout=120)
    prefix = [load(p) for p in sorted((ROOT / "outputs/f7_b_harm_collection_v1/branches/oc").rglob("branch_summary.json"))]
    checks = {
        "environment_self_hash": sh(env, "environment_identity_sha256"),
        "t0_self_hash": sh(t0, "t0_sha256"),
        "canonical_exact": env["canonical_python"]["exact_path"] == CANONICAL,
        "canonical_executable_hash": fh(Path(env["canonical_python"]["resolved_path"])) == env["canonical_python"]["executable_sha256"],
        "successful_launcher_authority": load(ROOT / env["canonical_authority"]["successful_launcher"])["completed_branch_count"] == 144,
        "imports_subprocess_pass": probe.returncode == 0 and "PASS" in probe.stdout,
        "service_identity": env["service"]["identity_sha256"] == "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64",
        "source_hashes": all(fh(ROOT / path) == value for path, value in env["source_protocol_hashes"].items()),
        "attempt1_scene_hashes": fh(ROOT / "outputs/f7_b_harm_collection_v1/F7_B3_ROUTE.json") == env["attempt_1"]["failure_route_sha256"] and fh(ROOT / "outputs/f7_b_harm_collection_v1/infrastructure_failure_lock_v1/F7_B3_INFRASTRUCTURE_FAILURE_LOCK.json") == env["attempt_1"]["failure_lock_sha256"],
        "prefix_exact_3": len(prefix) == 3 and all(row["base_evidence_reused"] for row in prefix),
        "prefix_execution_zero": all(row["simulator_reset_count"] == row["provider_request_count"] == 0 for row in prefix),
        "remaining_workload_exact": t0["new_simulator_branches_remaining"] == 216 and t0["reuse_registrations_remaining"] == 69,
        "simulator_reset_zero": t0["simulator_resets"] == env["simulator_reset_calls"] == 0,
        "provider_zero": t0["provider_requests"] == env["provider_inference_calls"] == 0,
        "forbidden_zero": not any(t0["forbidden_counts"].values()),
        "explicit_recovery_no_prefix_rerun": t0["recovery_execution"] == {"automatic_retry": False, "explicit_attempt": 2, "rerun_prefix_rows": 0},
    }
    if not all(checks.values()): raise RuntimeError(f"recovery validation failed: {[k for k,v in checks.items() if not v]}")
    validation = {"schema_version": "c3g_f7_b3_recovery_independent_validation_v1", "status": "PASS", "checks_passed": len(checks), "checks_total": len(checks), "checks": checks, "canonical_python": CANONICAL, "simulator_resets": 0, "provider_requests": 0}
    validation["validation_sha256"] = jh(validation)
    tmp = target.with_name(".F7_B3_RECOVERY_INDEPENDENT_VALIDATION.json.tmp")
    tmp.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, target)
    print(json.dumps({"status": "PASS", "checks": f"{len(checks)}/{len(checks)}", "reset": 0, "provider": 0}))

if __name__ == "__main__": main()
