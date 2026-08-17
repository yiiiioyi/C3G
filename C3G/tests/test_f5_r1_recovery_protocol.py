from pathlib import Path

from c3g.experiments.f2_r2_instrumented_replay import _json
from c3g.experiments.f5_r1_recovery_protocol import PREFIX_COUNT, PREFIX_INVENTORY, RECOVERY_PROTOCOL, REMAINING_COUNT, REMAINING_ROWS, audit, expected_rows
from c3g.experiments.f5_task5_family_protocol import jsonl
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]


def test_expected_rows_are_exact_300_and_suffix_is_250() -> None:
    output = ROOT / "outputs/f5_task5_generator_family_evaluation"
    rows = expected_rows(_json(output / "family_protocol.json"), jsonl(output / "candidate_family_mapping.jsonl"))
    assert len(rows) == 300
    assert len(rows[PREFIX_COUNT:]) == REMAINING_COUNT
    assert rows[0]["branch_id"] == "oc_geometry_only-row-01-candidate-00-repeat-0"
    assert rows[49]["branch_id"] == "oc_geometry_only-row-03-candidate-00-repeat-1"
    assert rows[50]["branch_id"] == "oc_geometry_only-row-03-candidate-00-repeat-2"
    assert rows[-1]["branch_id"] == "hold-row-05-canonical-hold-repeat-2"


def test_attempt_1_is_exact_prefix_or_materialized_freeze_is_exact() -> None:
    output = ROOT / "outputs/f5_task5_generator_family_evaluation"
    if not (output / RECOVERY_PROTOCOL).exists():
        result = audit(ROOT)
        assert result["status"] == "PASS"
        assert all(result["checks"].values())
        assert len(result["prefix_inventory"]) == PREFIX_COUNT
        assert len(result["expected"][PREFIX_COUNT:]) == REMAINING_COUNT
        return
    protocol = _json(output / RECOVERY_PROTOCOL)
    inventory = _json(output / PREFIX_INVENTORY)
    remaining = jsonl(output / REMAINING_ROWS)
    assert sha256_json({key: value for key, value in protocol.items() if key != "protocol_fingerprint"}) == protocol["protocol_fingerprint"]
    assert sha256_file(output / PREFIX_INVENTORY) == protocol["prefix_inventory_sha256"]
    assert sha256_file(output / REMAINING_ROWS) == protocol["remaining_coordinates_sha256"]
    assert len(inventory["rows"]) == PREFIX_COUNT
    assert len(remaining) == REMAINING_COUNT
    assert [row["sequence_index"] for row in inventory["rows"] + remaining] == list(range(300))
    assert len({row["branch_id"] for row in inventory["rows"] + remaining}) == 300
