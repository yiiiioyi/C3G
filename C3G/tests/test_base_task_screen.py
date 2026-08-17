import json
from pathlib import Path

from c3g.experiments.base_task_screen import summarize_tasks, validate_config


def _rows(rates):
    rows = []
    for task_id, success_count in enumerate(rates):
        for episode in range(8):
            success = episode < success_count
            rows.append(
                {
                    "task_id": task_id,
                    "task_instruction": f"task {task_id}",
                    "terminal_success": success,
                    "environment_abnormal": False,
                    "obvious_language_goal_error_proxy": False,
                }
            )
    return rows


def test_registered_f0_t4_config_is_frozen():
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "configs/f0_t4_base_only_task_screen.json").read_text())
    validate_config(config)
    assert config["candidate_generation"] is False
    assert config["execution_prefix"] == 10


def test_task_selection_uses_only_base_gate_fields():
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "configs/f0_t4_base_only_task_screen.json").read_text())
    summaries, selected = summarize_tasks(_rows([0, 2, 3, 4, 6, 8]), config)
    assert [row["task_id"] for row in summaries if row["eligible_primary_gate"]] == [2, 3]
    assert selected["task_id"] == 3
    assert selected["success_rate"] == 0.5


def test_inactive_failure_proxy_blocks_task():
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "configs/f0_t4_base_only_task_screen.json").read_text())
    rows = _rows([4, 4, 4, 4, 4, 4])
    rows[4]["obvious_language_goal_error_proxy"] = True
    summaries, _ = summarize_tasks(rows, config)
    assert summaries[0]["eligible_primary_gate"] is False
