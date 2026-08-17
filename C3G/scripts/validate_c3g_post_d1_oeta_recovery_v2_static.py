#!/usr/bin/env python3
"""Independent static validation for versioned OETA closure-epoch recovery."""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/oeta_observation_equivalent_twins_v1"
PROTOCOL = CONTROL / "OETA_PAIR_GATE_RECOVERY_V2_PROTOCOL.json"
AUTHORIZATION = CONTROL / "OETA_PAIR_MATERIALIZATION_RECOVERY_V2_AUTHORIZATION.json"
MATERIALIZER = ROOT / "scripts/materialize_c3g_post_d1_oeta_twins_recovery_v2.py"
VALIDATOR = ROOT / "scripts/validate_c3g_post_d1_oeta_pair_gate.py"
FORMAL = ROOT / "scripts/run_c3g_post_d1_oeta_formal_1008_recovery_v2.py"
REPORT = CONTROL / "OETA_PAIR_GATE_RECOVERY_V2_STATIC_INDEPENDENT_VALIDATION.json"
PAIR_ROOT = CONTROL / "pair_materialization_recovery_v2"


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if REPORT.exists():
        raise SystemExit("OETA_RECOVERY_V2_STATIC_VALIDATION_NOT_FRESH")
    protocol = json.loads(PROTOCOL.read_text())
    authorization = json.loads(AUTHORIZATION.read_text())
    materializer_source = MATERIALIZER.read_text()
    formal_source = FORMAL.read_text()
    ast.parse(materializer_source, filename=str(MATERIALIZER))
    ast.parse(formal_source, filename=str(FORMAL))

    env = os.environ.copy()
    env.pop("C3G_POST_D1_OETA_PAIR_ROOT", None)
    guard = subprocess.run(
        [sys.executable, str(MATERIALIZER)],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    materializer_order = (
        materializer_source.index("immediate_closure = fresh.state_closure_hash()")
        < materializer_source.index("fresh_model = base.apply_friction(")
    )
    formal_order = (
        formal_source.index("immediate_closure = adapter.state_closure_hash()")
        < formal_source.index("friction[:] = canonical")
    )
    checks = {
        "protocol_status_exact": protocol.get("status")
        == "OETA_PAIR_GATE_RECOVERY_V2_FROZEN_EXECUTION_AUTHORIZED_ONCE",
        "scientific_protocol_preserved": protocol.get(
            "preserves_scientific_protocol"
        )
        is True,
        "only_epoch_semantics_changed": protocol.get("only_semantic_change", {}).get(
            "new_epoch"
        )
        == "immediate_post_restore_before_model_application",
        "materializer_hash_exact": sha256_file(MATERIALIZER)
        == protocol["materializer_sha256"]
        == authorization["materializer_sha256"],
        "validator_hash_exact": sha256_file(VALIDATOR)
        == protocol["validator_sha256"]
        == authorization["validator_sha256"],
        "formal_recovery_hash_exact": sha256_file(FORMAL)
        == protocol["formal_recovery_runner_sha256"],
        "recovery_protocol_authorization_exact": sha256_file(PROTOCOL)
        == authorization["recovery_protocol_sha256"],
        "materializer_epoch_order_exact": materializer_order,
        "formal_epoch_order_exact": formal_order,
        "materializer_guard_fail_closed": guard.returncode != 0
        and "OETA_RECOVERY_V2_EXPLICIT_VERSIONED_PAIR_ROOT_REQUIRED"
        in guard.stdout + guard.stderr,
        "pair_root_fresh": not PAIR_ROOT.exists(),
        "formal_not_authorized": not (
            CONTROL / "OETA_FORMAL_1008_RECOVERY_V2_AUTHORIZATION.json"
        ).exists(),
        "no_automatic_retry": protocol.get("automatic_retry") is False
        and authorization.get("automatic_retry") is False,
        "zero_outcome_authority": protocol.get("outcome_aggregation_authorized")
        is False
        and authorization.get("outcome_read_authorized") is False,
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_post_d1_oeta_recovery_v2_static_independent_validation",
        "status": "OETA_RECOVERY_V2_STATIC_INDEPENDENT_VALIDATION_PASS_PAIR_EXECUTION_AWAITING_CONFIRMATION"
        if passed == len(checks)
        else "OETA_RECOVERY_V2_STATIC_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "imports_materializer": False,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "formal_branch": 0,
    }
    atomic(REPORT, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
