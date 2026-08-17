#!/usr/bin/env python3
"""Independent fail-closed validator for the F-N2/F-N3 protocol."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
POST = ROOT / "outputs" / "c3g_post_d1_staged_research_v1"
PROTOCOL = POST / "fn2_fn3_ablation_protocol_v1" / "FN2_FN3_FROZEN_ABLATION_PROTOCOL.json"
OUT = POST / "fn2_fn3_ablation_protocol_v1" / "FN2_FN3_PROTOCOL_INDEPENDENT_VALIDATION.json"
SOURCE_PATHS = {
    "B1_V1_CROSS_TASK_EXECUTABILITY_AUDIT.json": POST / "b1_g1_executable_contract_v1" / "B1_V1_CROSS_TASK_EXECUTABILITY_AUDIT.json",
    "G1_EQCRG_V2_FROZEN_DESIGN.json": POST / "b1_g1_executable_contract_v1" / "G1_EQCRG_V2_FROZEN_DESIGN.json",
    "G1_RUNTIME_WITNESS_REPORT.json": POST / "g1_eqcrg_runtime_witness_v1" / "G1_RUNTIME_WITNESS_REPORT.json",
    "G1_RUNTIME_WITNESS_INDEPENDENT_VALIDATION.json": POST / "g1_eqcrg_runtime_witness_v1" / "G1_RUNTIME_WITNESS_INDEPENDENT_VALIDATION.json",
    "B2_PROTOCOL.json": POST / "b2_eqcrg_pilot_v1" / "B2_PROTOCOL.json",
    "B2_FROZEN_ANALYSIS_PROTOCOL.json": POST / "b2_eqcrg_pilot_v1" / "B2_FROZEN_ANALYSIS_PROTOCOL.json",
}


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    p = json.loads(PROTOCOL.read_text())
    payload = dict(p)
    claimed_hash = payload.pop("protocol_sha256")
    layers = p["fn3_contract_layer_ablation"]["layers"]
    forbidden = set(p["fn2_semantic_only_ablation"]["forbidden_construction_inputs"])
    counters = p["execution_counters_at_freeze"]
    checks = {
        "canonical_protocol_hash_exact": claimed_hash == hashlib.sha256(canonical_bytes(payload)).hexdigest(),
        "all_source_hashes_exact": all(p["sources"].get(name) == sha256(path) for name, path in SOURCE_PATHS.items()),
        "fn2_matched_geometry_explicit": "operator numeric values" in p["fn2_semantic_only_ablation"]["matched_factors"],
        "fn2_outcome_blind_fields_complete": {"terminal success", "Rescue", "Harm", "Oracle choice", "arm ranking"}.issubset(forbidden),
        "synthetic_alias_guard_explicit": "cannot establish scientific value" in p["fn2_semantic_only_ablation"]["interpretation_guard"],
        "five_nested_layers_exact": [row["id"] for row in layers] == ["L0", "L1", "L2", "L3", "L4"] and p["fn3_contract_layer_ablation"]["nestedness_required"] is True,
        "full_trace_layer_exact": "state/contact/event" in layers[-1]["contract"],
        "raw_evidence_requirement_complete": set(p["fn3_contract_layer_ablation"]["raw_evidence_requirement"]) == {
            "source and executed action-prefix arrays", "state-prefix arrays", "contact and event arrays", "canonical hashes and manifests"
        },
        "parent_is_statistical_unit": p["statistical_unit"].startswith("parent;"),
        "b2_no_retroactive_mutation": p["relationship_to_b2"]["b2_must_remain_frozen"] and p["relationship_to_b2"]["no_retroactive_change_to_b2_arms"],
        "scientific_failure_route_explicit": "engineering hygiene" in p["advance_gate"]["failure_route"],
        "zero_execution_counters": set(counters) == {"simulator_reset", "env_step", "provider_request", "candidate_execution", "outcome_read"} and all(value == 0 for value in counters.values()),
        "no_automatic_next_stage": p["automatic_next_stage"] is False,
    }
    passed = sum(checks.values())
    result = {
        "schema_version": "c3g_post_d1_fn2_fn3_protocol_independent_validation_v1",
        "status": "FN2_FN3_PROTOCOL_INDEPENDENT_VALIDATION_PASS" if passed == len(checks) else "FN2_FN3_PROTOCOL_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "imports_protocol_builder": False,
        "protocol_file_sha256": sha256(PROTOCOL),
    }
    temp = OUT.with_suffix(".json.tmp")
    temp.write_bytes(canonical_bytes(result))
    temp.replace(OUT)
    print(json.dumps({"status": result["status"], "passed": passed, "total": len(checks)}, sort_keys=True))
    if passed != len(checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
