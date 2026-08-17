import importlib.util
from pathlib import Path


SCRIPT = Path("scripts/validate_f6_r2_c1.py")
SPEC = importlib.util.spec_from_file_location("f6_r2_c1_validation", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def test_stable_pair_requires_three_exact_repeats():
    base = {
        "family_id": MODULE.OC, "canonical_row": 31, "candidate_index": 1,
        "terminal_success": True, "termination_reason": "SUCCESS", "final_environment_timestep": 100,
        "maximum_reached_stage": "S5", "failure_type": None, "action_sequence_hash": "same",
        "intervention_steps_executed": 5, "continuation_duration": 90,
    }
    rows = [{**base, "repeat": repeat} for repeat in range(3)]
    assert MODULE._stable_pair(rows)["stable_success"] is True
    assert MODULE._stable_pair(rows[:2])["stable"] is False
    changed = [{**row, "repeat": row["repeat"], "action_sequence_hash": "different" if row["repeat"] == 2 else "same"} for row in rows]
    assert MODULE._stable_pair(changed)["stable"] is False


def test_canonical_hash_is_order_independent():
    assert MODULE.canonical_hash({"b": [2], "a": 1}) == MODULE.canonical_hash({"a": 1, "b": [2]})
