import json
import os
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PYTHON = Path("/home/yixiuhong/.conda/envs/pi0lerobot/bin/python")


def run(script: str, output: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="", C3G_DEVICE="cpu")
    return subprocess.run(
        [str(PYTHON), str(ROOT / "scripts" / script), "--output-dir", str(output)],
        cwd=ROOT, env=env, text=True, capture_output=True, check=False,
    )


def test_protocol_builder_and_independent_validator(tmp_path):
    output = tmp_path / "p1"
    built = run("preregister_c3g_p1_t0_t1_t2.py", output)
    assert built.returncode == 0, built.stderr
    validated = run("validate_c3g_p1_t0_t1_t2.py", output)
    assert validated.returncode == 0, validated.stdout + validated.stderr
    report = json.loads((output / "P1_T0_T1_T2_INDEPENDENT_VALIDATION.json").read_text())
    assert report["status"] == "P1_T0_T1_T2_PROTOCOL_VALIDATION_PASS"
    assert report["checks_passed"] == report["checks_total"]


def test_pilot_is_complete_balanced_and_outcome_blind(tmp_path):
    output = tmp_path / "p1"
    assert run("preregister_c3g_p1_t0_t1_t2.py", output).returncode == 0
    rows = [json.loads(x) for x in (output / "P1_T0_PARENT_INVENTORY.jsonl").read_text().splitlines()]
    assert len(rows) == 18
    assert len({(x["perturbation_type"], x["severity"], x["direction_sign"]) for x in rows}) == 18
    assert all(x["source_split"] == "discovery" for x in rows)
    assert all(x["candidate_outcome_fields_read"] == 0 for x in rows)


def test_candidate_and_task_boundaries_are_frozen(tmp_path):
    output = tmp_path / "p1"
    assert run("preregister_c3g_p1_t0_t1_t2.py", output).returncode == 0
    freeze = json.loads((output / "P1_T1_CANDIDATE_SEMANTIC_FREEZE.json").read_text())
    task = json.loads((output / "P1_T2_TASK_ELIGIBILITY_PROTOCOL.json").read_text())
    assert freeze["formal_mapping"] == {"K": 8, "fraction": 0.5, "indices": list(range(8)), "mutable": False}
    assert freeze["realized_action_equivalence"]["exact_class"] == [2, 7]
    assert freeze["mandatory_fixed_baseline"]["candidate_index"] == 1
    assert task["base_only_screen"]["candidate_rollouts"] == 0
    assert task["routes"]["fewer_than_two"] == "P1_MULTITASK_ELIGIBILITY_BLOCKED"
