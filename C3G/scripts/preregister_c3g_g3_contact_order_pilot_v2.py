#!/usr/bin/env python3
"""Re-freeze G3-D after V1 separated file and closure-state hash contracts."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
V1_SCRIPT = ROOT / "scripts/preregister_c3g_g3_contact_order_pilot_v1.py"
V1_FAILURE = ROOT / "outputs/c3g_g3_contact_order_pilot/v1/G3_CONTACT_ORDER_PILOT_PREFLIGHT_ATTEMPT3_SOURCE_CLOSURE_CONTRACT_FAILURE.json"
OUT = ROOT / "outputs/c3g_g3_contact_order_pilot/v2"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def load_module():
    spec = importlib.util.spec_from_file_location("g3d_prereg_v1", V1_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("G3D_V2_PREREG_HELPER_IMPORT_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    if OUT.exists():
        raise SystemExit("G3D_V2_PROTOCOL_OUTPUT_NOT_FRESH")
    module = load_module()
    module.OUT = OUT
    module.main()
    inventory_path = OUT / "G3_CONTACT_ORDER_PILOT_PLANNED_PARENT_INVENTORY_V1.jsonl"
    rows = [json.loads(line) for line in inventory_path.read_text().splitlines() if line]
    state_hashes = {
        "G3D-T4-P0": "12044ad130bfd1269a46f9c200b1b57e6ed71dc74260f75019880a7c86788a8f",
        "G3D-T4-P1": "f8d884428f5968098756c82144ed855588e46f8840b0779ef7c2c26c987e0d04",
    }
    for row in rows:
        if row["origin"] != "canonical_reset":
            closure_path = ROOT / row["closure_file"]
            row["closure_file_sha256"] = sha256_file(closure_path)
            if row["parent_id"] in state_hashes:
                row["closure_sha256"] = state_hashes[row["parent_id"]]
        row["parent_coordinate_sha256"] = sha256_json({key: value for key, value in row.items() if key != "parent_coordinate_sha256"})
    inventory_path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows))
    protocol_path = OUT / "G3_CONTACT_ORDER_PILOT_PROTOCOL_V1.json"
    protocol = json.loads(protocol_path.read_text())
    protocol["schema_version"] = "c3g_g3_contact_order_pilot_protocol_v2"
    protocol["status"] = "G3D_V2_OUTCOME_BLIND_PILOT_PREFLIGHT_PROTOCOL_FROZEN_PARENT_MATERIALIZATION_PENDING"
    protocol["repair"] = {"v1_failure_preserved": str(V1_FAILURE.relative_to(ROOT)), "v1_failure_sha256": sha256_file(V1_FAILURE), "root_cause": "V1 conflated closure file SHA256 with LiberoStateClosure.state_hash", "automatic_retry": False}
    protocol["hash_contract"] = {"closure_file_sha256": "SHA256 of NPZ bytes", "closure_sha256": "LiberoStateClosure.state_hash", "observation_sha256": "observation identity hash"}
    protocol["created_at_utc"] = datetime.now(timezone.utc).isoformat()
    protocol.pop("protocol_sha256", None)
    protocol["protocol_sha256"] = sha256_json(protocol)
    atomic_json(protocol_path, protocol)
    status_path = OUT / "G3_CONTACT_ORDER_PILOT_PREREGISTRATION_STATUS_V1.json"
    status = json.loads(status_path.read_text())
    status["schema_version"] = "c3g_g3_contact_order_pilot_preregistration_status_v2"
    status["status"] = "G3D_V2_PROTOCOL_FROZEN_PARENT_MATERIALIZATION_PENDING"
    status["protocol_sha256"] = protocol["protocol_sha256"]
    status["v1_failure_preserved"] = str(V1_FAILURE.relative_to(ROOT))
    atomic_json(status_path, status)
    print(json.dumps({"status": protocol["status"], "artifact": str(protocol_path.relative_to(ROOT)), "parents": len(rows), "coordinates": 144}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
