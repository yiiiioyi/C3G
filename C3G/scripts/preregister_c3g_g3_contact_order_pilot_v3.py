#!/usr/bin/env python3
"""Freeze V3 after correcting passive drift and fresh-restore observation checks."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
V2_SCRIPT = ROOT / "scripts/preregister_c3g_g3_contact_order_pilot_v2.py"
V2_FAILURE = ROOT / "outputs/c3g_g3_contact_order_pilot/v2/G3_CONTACT_ORDER_PILOT_PREFLIGHT_V2.json"
OUT = ROOT / "outputs/c3g_g3_contact_order_pilot/v3"


def jhash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load_module():
    spec = importlib.util.spec_from_file_location("g3d_prereg_v2", V2_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("G3D_V3_PREREG_HELPER_IMPORT_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    if OUT.exists():
        raise SystemExit("G3D_V3_PROTOCOL_OUTPUT_NOT_FRESH")
    module = load_module()
    module.OUT = OUT
    module.main()
    protocol_path = OUT / "G3_CONTACT_ORDER_PILOT_PROTOCOL_V1.json"
    protocol = json.loads(protocol_path.read_text())
    protocol["schema_version"] = "c3g_g3_contact_order_pilot_protocol_v3"
    protocol["status"] = "G3D_V3_OUTCOME_BLIND_PILOT_PREFLIGHT_PROTOCOL_FROZEN_PARENT_MATERIALIZATION_PENDING"
    protocol["repair_v2_failure_preserved"] = str(V2_FAILURE.relative_to(ROOT))
    protocol["repair_v2_failure_sha256"] = hashlib.sha256(V2_FAILURE.read_bytes()).hexdigest()
    protocol["repair_v3"] = {"passive_stability_metric": "target object world-position drift", "fresh_restore_observation_check": "compare immediately after restore without mutating observables", "automatic_retry": False}
    protocol.pop("protocol_sha256", None)
    protocol["protocol_sha256"] = jhash(protocol)
    protocol_path.write_text(json.dumps(protocol, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": protocol["status"], "artifact": str(protocol_path.relative_to(ROOT)), "coordinates": 144}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
