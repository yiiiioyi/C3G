import json
from pathlib import Path

from c3g.experiments.f6_multitask_selection import _numeric_checks


ROOT = Path(__file__).resolve().parents[1]


def test_only_task5_passes_f6_b_numeric_count_gate() -> None:
    protocol = json.loads((ROOT / "F6_B_MULTITASK_SELECTION_PROTOCOL.json").read_text())
    report = json.loads((ROOT / "F2_R1_T6_POSITION_BASE_SCREEN_REPORT.json").read_text())
    passed = [(row["suite"], row["task_id"]) for row in report["task_summaries"] if all(_numeric_checks(row, protocol["qualification_gates"]).values())]
    assert passed == [("libero_spatial_swap", 5)]


def test_f6_b_independent_validator_does_not_import_selection_runner() -> None:
    source = (ROOT / "scripts/validate_f6_b_multitask_selection.py").read_text()
    assert "from c3g.experiments.f6_multitask_selection import" not in source
    assert "from c3g.experiments.f5_task5_family_evaluation import" not in source
