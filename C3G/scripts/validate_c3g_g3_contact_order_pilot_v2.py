#!/usr/bin/env python3
"""Run the repaired outcome-blind G3-D parent preflight in a fresh V2 root."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
V1_SCRIPT = ROOT / "scripts/validate_c3g_g3_contact_order_pilot_v1.py"
OUT = ROOT / "outputs/c3g_g3_contact_order_pilot/v2"


def load_module():
    spec = importlib.util.spec_from_file_location("g3d_validate_v1", V1_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("G3D_V2_VALIDATE_HELPER_IMPORT_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    module = load_module()
    module.OUT = OUT
    module.PROTOCOL = OUT / "G3_CONTACT_ORDER_PILOT_PROTOCOL_V1.json"
    module.PLANNED = OUT / "G3_CONTACT_ORDER_PILOT_PLANNED_PARENT_INVENTORY_V1.jsonl"
    module.ORDER = OUT / "G3_CONTACT_ORDER_PILOT_EXECUTION_ORDER_V1.jsonl"
    module.PARENT_DIR = OUT / "parents"
    module.PREFLIGHT = OUT / "G3_CONTACT_ORDER_PILOT_PREFLIGHT_V2.json"
    module.VALIDATION = OUT / "G3_CONTACT_ORDER_PILOT_PREFLIGHT_V2_INDEPENDENT_VALIDATION.json"
    code = module.main()
    if module.PREFLIGHT.exists():
        value = json.loads(module.PREFLIGHT.read_text())
        value["schema_version"] = "c3g_g3_contact_order_pilot_preflight_v2"
        value["status"] = "G3D_V2_OUTCOME_BLIND_PILOT_PREFLIGHT_PASS_AUTHORIZATION_PENDING" if value.get("status", "").endswith("PASS_AUTHORIZATION_PENDING") else value.get("status", "G3D_V2_PREFLIGHT_FAIL_CLOSED")
        value["repair"] = {"v1_failure_preserved": "outputs/c3g_g3_contact_order_pilot/v1/G3_CONTACT_ORDER_PILOT_PREFLIGHT_ATTEMPT3_SOURCE_CLOSURE_CONTRACT_FAILURE.json", "automatic_retry": False}
        value.pop("preflight_sha256", None)
        import hashlib
        value["preflight_sha256"] = hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        module.atomic_json(module.PREFLIGHT, value)
    if module.VALIDATION.exists():
        value = json.loads(module.VALIDATION.read_text())
        value["schema_version"] = "c3g_g3_contact_order_pilot_preflight_independent_validation_v2"
        module.atomic_json(module.VALIDATION, value)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
