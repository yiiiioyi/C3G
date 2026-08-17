import json
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run_mock_opportunity_audit.py"
CONFIG = ROOT / "configs" / "mock_opportunity_handcheck.json"


def _run(output_dir, *extra):
    env = dict(os.environ)
    env.update(
        CUDA_VISIBLE_DEVICES="",
        C3G_DEVICE="cpu",
        OMP_NUM_THREADS="4",
        MKL_NUM_THREADS="4",
    )
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--max-parent-states",
            "4",
            "--max-branches",
            "4",
            "--seed",
            "0",
            "--output-dir",
            str(output_dir),
            "--config",
            str(CONFIG),
            *extra,
        ],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def test_mock_handcheck_writes_expected_debug_only_metrics_and_resumes(tmp_path):
    output = tmp_path / "audit"
    first = _run(output)
    assert first.returncode == 0, first.stderr
    payload = json.loads(first.stdout)
    assert payload["written"] is True
    assert payload["formal_opportunity_audit"] is False
    assert payload["metrics"]["base_success"] == 0.5
    assert payload["metrics"]["oracle_at_k"] == 0.75
    assert payload["metrics"]["opportunity_at_k"] == 0.5
    assert payload["metrics"]["successful_candidates_mean"] == 1.5
    assert "NOT_FOR_PAPER" in payload["debug_labels"]

    resumed = _run(output, "--resume")
    assert resumed.returncode == 0, resumed.stderr
    assert json.loads(resumed.stdout)["written"] is False


def test_mock_handcheck_rejects_unregistered_fixture_shape(tmp_path):
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="", C3G_DEVICE="cpu")
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--max-parent-states",
            "3",
            "--max-branches",
            "4",
            "--seed",
            "0",
            "--output-dir",
            str(tmp_path / "audit"),
            "--config",
            str(CONFIG),
        ],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode != 0
    assert "exact registered" in result.stderr
