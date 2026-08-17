import json
import os
import subprocess
from pathlib import Path

import pytest

from c3g.experiments.c3g_p1_t5_protocol import (
    action_contract_rows,
    build_execution_order,
    equivalence_summary,
    reuse_decision,
    select_route,
)


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"


def all_reuse_checks(value=True):
    return {
        "parent_snapshot_hash_exact": value,
        "parent_observation_hash_exact": value,
        "perturbation_semantics_exact": value,
        "perturbation_amplitude_exact": value,
        "v3_parent_id_exact": value,
        "candidate_id_action_hash_exact": value,
        "candidate_mapping_source_exact": value,
        "fraction_exact": value,
        "repeat_exact": value,
        "service_identity_exact": value,
        "continuation_task_success_exact": value,
        "environment_restore_exact": value,
    }


def test_reuse_positive_and_tamper_negative():
    assert reuse_decision(
        historical_parent_id="P1D4R-00", checks=all_reuse_checks()
    ) == ("EXACT_REUSE", "ALL_EXACT_IDENTITY_FIELDS_MATCH")
    tampered = all_reuse_checks()
    tampered["parent_snapshot_hash_exact"] = False
    assert reuse_decision(
        historical_parent_id="P1D4R-00", checks=tampered
    ) == ("REJECTED", "PARENT_SNAPSHOT_HASH_MISMATCH")


def test_v3_parent_mismatch_and_old_p1p02_rejected():
    mismatch = all_reuse_checks()
    mismatch["v3_parent_id_exact"] = False
    assert reuse_decision(
        historical_parent_id="P1P-00", checks=mismatch
    ) == ("REJECTED", "PARENT_ID_MISMATCH_V2_TO_V3")
    assert reuse_decision(
        historical_parent_id="P1P-02", checks=all_reuse_checks()
    ) == ("REJECTED", "OLD_P1P02_DYNAMICALLY_UNSTABLE_EXCLUDED")


def test_p1p03_temporary_rejected_in_audit():
    audit = json.loads((P1 / "P1_T5_V3_K8_REUSE_AUDIT.json").read_text())
    assert audit["p1p03_temporary"]["decision"] == "REJECTED"
    assert audit["terminal_outcome_fields_read"] == 0


def test_candidate_duplicate_and_effective_k():
    parent = {
        "pilot_parent_id": "P1D4R-X",
        "source_parent_id": "P1P-X",
        "canonical_row": 1,
        "range_version": "P1_D4_V3",
        "parent_spec_sha256": "p",
    }
    table = [
        {
            "candidate_index": index,
            "realized_action_class": "RA2_7" if index in (2, 7) else f"RA{index}",
            "interpretable_name": str(index),
            "descriptor_sha256": str(index),
            "source_descriptor_fingerprint": str(index),
        }
        for index in range(8)
    ]
    actions = {index: ("duplicate" if index in (2, 7) else str(index)) for index in range(8)}
    mappings = {index: str(index) for index in range(8)}
    result = equivalence_summary(
        action_contract_rows(
            parent=parent,
            candidate_table=table,
            source_action_hashes=actions,
            source_mapping_hashes=mappings,
        )
    )
    assert result["formal_k"] == 8
    assert result["k_eff"] == 7
    assert result["duplicate_candidate_pairs"] == [[2, 7]]


def test_outcome_blind_sequence_is_complete_and_deterministic():
    parents = [f"P1D4R-{index:02d}" for index in range(18)]
    first = build_execution_order(parents)
    second = build_execution_order(parents)
    assert first == second
    assert len(first) == 432
    assert len({row["branch_id"] for row in first}) == 432
    assert not any("outcome" in key for row in first for key in row)


def test_route_precedence():
    base = {
        "oracle_minus_base_pp": 10,
        "stable_all_fail_parents": 0,
        "stable_all_fail_perturbation_groups": 0,
        "oracle_minus_strongest_fixed_pp": 9,
        "stable_candidate_dependent_parents": 6,
        "candidate_dependent_perturbation_groups": 2,
        "oracle_minus_k2_pp": 6,
        "oracle_minus_strongest_safe_fixed_pp": 9,
        "selected_baseline_stable_harm_parents": 0,
    }
    insufficient = dict(base, oracle_minus_base_pp=7.99)
    assert select_route(insufficient) == "P1_OPPORTUNITY_INSUFFICIENT"
    generator = dict(
        base,
        stable_all_fail_parents=2,
        stable_all_fail_perturbation_groups=2,
    )
    assert select_route(generator) == "P1_GENERATOR_EXPANSION_JUSTIFIED"
    assert select_route(base) == "P1_PARENT_CONDITIONED_SELECTOR_JUSTIFIED"


def test_no_authorization_execution_guard(monkeypatch, tmp_path):
    from scripts import run_c3g_p1_t5_v3_k8_guarded as guarded

    monkeypatch.setenv("C3G_DEVICE", "cpu")
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "")
    historical_output = tmp_path / "historical_formal_output"
    historical_output.mkdir()
    current = tmp_path / "current"
    monkeypatch.setattr(guarded, "AUTHORIZATION", current / "authorization.json")
    monkeypatch.setattr(guarded, "OUTPUT", current / "formal_output")
    assert historical_output.is_dir()
    assert not guarded.AUTHORIZATION.exists()
    with pytest.raises(
        SystemExit, match="P1_T5_V3_FORMAL_EXECUTION_NOT_AUTHORIZED"
    ):
        guarded.authorization_guard()
    assert not guarded.OUTPUT.exists()


def test_cpu_guard_precedes_authorization():
    env = dict(os.environ, PYTHONPATH=".", C3G_DEVICE="cuda", CUDA_VISIBLE_DEVICES="0")
    result = subprocess.run(
        [str(Path(os.sys.executable)), "scripts/run_c3g_p1_t5_v3_k8_guarded.py"],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode != 0
    assert "P1_T5_V3_CPU_GUARD_FAIL" in result.stdout + result.stderr


def test_protocol_schemas_and_final_state():
    protocol = json.loads((P1 / "P1_T5_V3_K8_FORMAL_PROTOCOL.json").read_text())
    status = json.loads((P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json").read_text())
    assert protocol["formal_workload"]["branches"] == 432
    assert protocol["formal_workload"]["exact_reuse_branches"] == 0
    assert status["status"] == (
        "P1_T5_V3_K8_RECOVERY_READY_AWAITING_EXPLICIT_EXECUTION_AUTHORIZATION"
    )
    assert status["formal_k8_branches_executed"] == 0
