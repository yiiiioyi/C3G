#!/usr/bin/env python3
"""Freeze G3-C V2 after the V1 target-selector failure."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "scripts/preregister_c3g_g3_contact_order_generator_audit_v1.py"
V1_PROTOCOL = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v1/G3_CONTACT_ORDER_GENERATOR_AUDIT_PROTOCOL_V1.json"
V1_FAILURE = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v1/G3_CONTACT_ORDER_GENERATOR_AUDIT_FAILURE_V1.json"
OUT = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v2/G3_CONTACT_ORDER_GENERATOR_AUDIT_PROTOCOL_V2.json"
RUNNER = ROOT / "scripts/run_c3g_g3_contact_order_generator_audit_v2.py"


def load_v1():
    spec = importlib.util.spec_from_file_location("g3c_v1_prereg", V1)
    if spec is None or spec.loader is None:
        raise RuntimeError("G3C_V1_HELPER_IMPORT_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def main() -> int:
    if OUT.exists():
        raise SystemExit("G3C_V2_PROTOCOL_OUTPUT_NOT_FRESH")
    base = json.loads(V1_PROTOCOL.read_text())
    base["schema_version"] = "c3g_g3_contact_order_generator_audit_protocol_v2"
    base["status"] = "G3C_V2_OUTCOME_BLIND_GENERATOR_AUDIT_PROTOCOL_READY"
    base["runner"] = str(RUNNER.relative_to(ROOT))
    base["target_selector"] = {"method": "official_bddl_goal_subject", "rule": "select the exact object name in the first parsed goal predicate; expected subject akita_black_bowl_1 for Task4/5/6/7", "outcome_blind": True}
    base["repair"] = {"v1_failure_preserved": str(V1_FAILURE.relative_to(ROOT)), "v1_failure_sha256": sha256_file(V1_FAILURE), "root_cause": "target object selector required one bowl although official BDDL has two bowl instances; goal subject disambiguates target", "automatic_retry": False}
    base["created_at_utc"] = datetime.now(timezone.utc).isoformat()
    base["checks"]["v1_failure_preserved"] = V1_FAILURE.is_file()
    base["checks"]["goal_subject_selector_frozen"] = True
    base["execution_boundary"] = {"simulator_started": False, "simulator_resets": 0, "env_steps": 0, "candidate_executions": 0, "provider_requests": 0, "target_outcome_fields_read": 0, "automatic_retry": False}
    base.pop("protocol_sha256", None)
    base["protocol_sha256"] = sha256_json(base)
    atomic_json(OUT, base)
    print(json.dumps({"status": base["status"], "artifact": str(OUT)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
