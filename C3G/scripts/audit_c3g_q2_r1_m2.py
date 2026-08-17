#!/usr/bin/env python3
"""Read-only post-publication audit for M2."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

OUT = ROOT / "outputs/c3g_q2_r1_v1/m2_base_anchored_selector_feasibility"
TARGET = OUT / "C3G_Q2_R1_M2_POST_PUBLICATION_AUDIT.json"


def load(path: Path):
    return json.loads(path.read_text())


def main() -> None:
    if TARGET.exists():
        raise RuntimeError("M2 audit already exists")
    manifest = load(OUT / "C3G_Q2_R1_M2_MANIFEST.json")
    validation = load(OUT / "C3G_Q2_R1_M2_INDEPENDENT_VALIDATION.json")
    route = load(OUT / "C3G_Q2_R1_M2_ROUTE.json")
    checks = {
        "publication_unchanged": all(sha256_file(OUT / name) == digest for name, digest in manifest["files_sha256"].items()),
        "validation_pass": validation["status"] == "PASS" and validation["recomputed_route"] == route["unique_route"],
        "route_unique": route["unique_route"] in route["route_precedence"],
        "m3_authorized_independently": route["next"] == "M3_STAGE_CONDITIONED_GENERATOR_V2_PILOT_AUTHORIZED_NOT_RUN",
        "formal_models_zero": not route["formal_selector_trained"] and route["execution_counters"]["formal_critic"] == route["execution_counters"]["formal_selector"] == 0,
        "calibration_locked_simulator_zero": route["execution_counters"]["simulator"] == route["execution_counters"]["provider"] == route["execution_counters"]["calibration"] == route["execution_counters"]["locked"] == 0,
    }
    status = "PASS" if all(checks.values()) else "FAIL"
    result = {"schema_version": "c3g_q2_r1_m2_post_audit_v1", "status": status, "checks": checks, "checks_passed": sum(checks.values()), "checks_total": len(checks), "route": route["unique_route"]}
    result["audit_sha256"] = sha256_json(result)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": status, "checks": f"{sum(checks.values())}/{len(checks)}", "route": route["unique_route"]}, sort_keys=True))
    if status != "PASS":
        raise RuntimeError("M2 post audit failed")


if __name__ == "__main__":
    main()
