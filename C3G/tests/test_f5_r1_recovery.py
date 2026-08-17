from pathlib import Path

from c3g.experiments.f2_r2_instrumented_replay import _json
from c3g.experiments.f5_r1_recovery import _prefix_exact


ROOT = Path(__file__).resolve().parents[1]


def test_locked_attempt_1_prefix_is_still_byte_exact() -> None:
    output = ROOT / "outputs/f5_task5_generator_family_evaluation"
    inventory = _json(output / "F5_R1_PREFIX_INVENTORY.json")
    assert len(inventory["rows"]) == 50
    assert _prefix_exact(ROOT, output, inventory)


def test_recovery_runner_declares_exact_no_rerun_lineage() -> None:
    source = (ROOT / "c3g/experiments/f5_r1_recovery.py").read_text()
    assert 'for coordinate in preflight["remaining"]' in source
    assert 'prefix + recovery_branches' in source
    assert '"attempt_1_completed_branch_reruns": 0' in source
    assert 'len(recovery_branches) != REMAINING_COUNT' in source


def test_independent_validator_does_not_import_runner() -> None:
    source = (ROOT / "scripts/validate_f5_r1_recovery.py").read_text()
    assert "from c3g.experiments.f5_task5_family_evaluation import" not in source
    assert "from c3g.experiments.f5_r1_recovery import" not in source
    assert 'checks["attempt_1_prefix_50_hashes_unchanged"]' in source
    assert 'checks["recovery_exact_suffix_250_and_unified_300"]' in source
