import json
import shutil
from pathlib import Path

import pytest

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8"
ATTEMPT1 = BASE / "execution"
RECOVERY = BASE / "recovery_attempt_2"


def load(path: Path):
    return json.loads(path.read_text())


def load_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def test_preregistered_protocol_and_later_authorized_history_are_both_preserved():
    protocol = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL.json")
    validation = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL_INDEPENDENT_VALIDATION.json")
    assert protocol["status"] == "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PREREGISTERED_AWAITING_EXPLICIT_AUTHORIZATION"
    assert sha256_json({k: v for k, v in protocol.items() if k != "protocol_sha256"}) == protocol["protocol_sha256"]
    assert not protocol["authority"]["explicit_user_authorization_present"]
    assert not protocol["authority"]["simulation_authorized"]
    assert not protocol["authority"]["provider_inference_authorized"]
    assert validation["status"] == "PASS"
    assert validation["checks_passed"] == validation["checks_total"] == 13
    assert (
        RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_AUTHORIZATION_T0.json"
    ).is_file()
    assert (RECOVERY / "execution").is_dir()


def test_exact_prefix_suffix_partition_and_no_rerun():
    original = load_jsonl(BASE / "C3G_Q2_R1_M1_WORKLOAD.jsonl")
    prefix = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PREFIX_INVENTORY.json")
    remaining = load_jsonl(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_REMAINING_WORKLOAD.jsonl")
    expected = [
        (row["canonical_row"], row["candidate_index"], repeat, row["m1_coordinate_sha256"])
        for row in original
        if row["candidate_index"] in [2, 3, 4, 5, 6, 7]
        for repeat in range(3)
    ]
    observed_prefix = [
        (row["canonical_row"], row["candidate_index"], row["repeat"], row["m1_mapping_coordinate_sha256"])
        for row in prefix["rows"]
    ]
    observed_remaining = [
        (row["canonical_row"], row["candidate_index"], row["repeat"], row["original_m1_coordinate_sha256"])
        for row in remaining
    ]
    assert len(expected) == 216
    assert observed_prefix == expected[:188]
    assert observed_remaining == expected[188:]
    assert observed_remaining[0][:3] == (35, 4, 2)
    assert observed_remaining[-1][:3] == (49, 7, 2)
    assert not set(observed_prefix) & set(observed_remaining)


def test_prefix_hashes_and_failed_partial_are_preserved():
    prefix = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PREFIX_INVENTORY.json")
    assert prefix["rows_count"] == 188
    assert all(not row["terminal_outcome_used_for_recovery_selection"] for row in prefix["rows"])
    for row in prefix["rows"]:
        directory = ROOT / row["source_directory"]
        assert sha256_file(directory / "branch_summary.json") == row["branch_summary_sha256"]
        assert sha256_file(directory / "branch_manifest.json") == row["branch_manifest_sha256"]
    failed = ATTEMPT1 / "branches/oc/row-35/candidate-04/.repeat-2.c3g-q2-r1-m1.tmp.failed"
    assert failed.is_dir()
    assert not (ATTEMPT1 / "branches/oc/row-35/candidate-04/repeat-2").exists()


def test_original_scientific_gates_are_bitwise_referenced():
    protocol = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL.json")
    original_path = BASE / "C3G_Q2_R1_M1_PROTOCOL.json"
    original = load(original_path)
    assert protocol["sources_sha256"]["original_protocol"] == sha256_file(original_path)
    assert protocol["scientific_invariants"]["m2_gate"] == original["m2_gate"]
    assert protocol["scientific_invariants"]["route_precedence"] == original["route_precedence"]
    assert protocol["scientific_invariants"]["route_rules"] == original["route_rules"]
    assert protocol["scientific_invariants"]["numeric_threshold_changes"] == 0
    assert protocol["scientific_invariants"]["candidate_mapping_changes"] == 0
    assert protocol["scientific_invariants"]["parent_inventory_changes"] == 0


def test_runner_rejects_before_preflight_when_authorization_is_absent(
    monkeypatch, tmp_path
):
    import c3g.experiments.c3g_q2_r1_m1_recovery as recovery_runner

    def forbidden_preflight(*args, **kwargs):
        raise AssertionError("preflight must not run without explicit authorization T0")

    isolated_recovery = tmp_path / recovery_runner.RECOVERY_REL
    isolated_recovery.mkdir(parents=True)
    for filename in (
        "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL.json",
        "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL_INDEPENDENT_VALIDATION.json",
    ):
        shutil.copy2(RECOVERY / filename, isolated_recovery / filename)
    monkeypatch.setattr(recovery_runner, "_preflight", forbidden_preflight)
    with pytest.raises(recovery_runner.M1RecoveryError, match="explicit recovery authorization T0 is absent"):
        recovery_runner.run(tmp_path)
    assert not (isolated_recovery / "execution").exists()
