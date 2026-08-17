import json
import os
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PYTHON = Path("/home/yixiuhong/.conda/envs/pi0lerobot/bin/python")


def call(script: str, output: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="", C3G_DEVICE="cpu")
    return subprocess.run(
        [str(PYTHON), str(ROOT / "scripts" / script), "--output-dir", str(output)],
        cwd=ROOT, env=env, text=True, capture_output=True, check=False,
    )


def test_t3_t0_lock_and_independent_validation(tmp_path):
    out = tmp_path / "p1"
    assert call("preregister_c3g_p1_t0_t1_t2.py", out).returncode == 0
    assert call("validate_c3g_p1_t0_t1_t2.py", out).returncode == 0
    locked = call("lock_c3g_p1_t3_t0.py", out)
    assert locked.returncode == 0, locked.stdout + locked.stderr
    validated = call("validate_c3g_p1_t3_t0.py", out)
    assert validated.returncode == 0, validated.stdout + validated.stderr
    report = json.loads((out / "P1_T3_T0_INDEPENDENT_VALIDATION.json").read_text())
    assert report["status"] == "P1_T3_T0_INDEPENDENT_VALIDATION_PASS"
    assert report["checks_passed"] == report["checks_total"]


def test_t3_refuses_nonfresh_or_wrong_cpu_guard(tmp_path):
    out = tmp_path / "p1"
    assert call("preregister_c3g_p1_t0_t1_t2.py", out).returncode == 0
    assert call("validate_c3g_p1_t0_t1_t2.py", out).returncode == 0
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="0", C3G_DEVICE="cuda")
    failed = subprocess.run(
        [str(PYTHON), str(ROOT / "scripts/lock_c3g_p1_t3_t0.py"), "--output-dir", str(out)],
        cwd=ROOT, env=env, text=True, capture_output=True, check=False,
    )
    assert failed.returncode != 0
    lock = json.loads((out / "P1_T3_T0_EVIDENCE_LOCK.json").read_text())
    assert lock["checks"]["cpu_only_guard"] is False
