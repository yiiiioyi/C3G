#!/usr/bin/env python3
"""Final read-only audit of the recovery-backed M1 publication."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

BASE = ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8"
RECOVERY = BASE / "recovery_attempt_2"
TARGET = BASE / "C3G_Q2_R1_M1_POST_PUBLICATION_AUDIT.json"


def load(path: Path):
    return json.loads(path.read_text())


def main() -> None:
    if TARGET.exists():
        raise RuntimeError("post-publication audit already exists")
    manifest = load(BASE / "C3G_Q2_R1_M1_PUBLICATION_MANIFEST.json")
    validation = load(BASE / "C3G_Q2_R1_M1_PUBLICATION_INDEPENDENT_VALIDATION.json")
    route = load(BASE / "C3G_Q2_R1_M1_ROUTE.json")
    completion = load(RECOVERY / "execution/C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_COMPLETION.json")
    checks = {
        "publication_unchanged": all(sha256_file(BASE / name) == digest for name, digest in manifest["files_sha256"].items()),
        "validation_pass": validation["status"] == "PASS" and validation["recomputed_route"] == route["unique_route"],
        "lineage_72_188_28_unchanged": completion["formal"] == 288 and completion["historical_reuse"] == 72 and completion["attempt_1_prefix"] == 188 and completion["attempt_2_new"] == 28 and completion["attempt_1_reruns"] == 0,
        "no_automatic_retry": not completion["automatic_retry"],
        "publication_hard_stops_zero": all(value == 0 for value in route["publication_execution_counters"].values()),
        "route_is_unique": route["unique_route"] in route["route_precedence"],
    }
    status = "PASS" if all(checks.values()) else "FAIL"
    result = {"schema_version": "c3g_q2_r1_m1_recovery_post_audit_v1", "status": status, "checks": checks, "checks_passed": sum(checks.values()), "checks_total": len(checks), "route": route["unique_route"]}
    result["audit_sha256"] = sha256_json(result)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": status, "checks": f"{sum(checks.values())}/{len(checks)}", "route": route["unique_route"]}, sort_keys=True))
    if status != "PASS":
        raise RuntimeError("recovery post-publication audit failed")


if __name__ == "__main__":
    main()
