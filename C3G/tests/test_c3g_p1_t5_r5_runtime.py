import os
from pathlib import Path

import pytest

from c3g.experiments.c3g_p1_t5_r5_runtime import (
    CANONICAL_PYTHON,
    RuntimeContractError,
    inherited_runtime_environment,
    reject_naked_python,
)


def test_naked_python_rejected():
    with pytest.raises(RuntimeContractError, match="NAKED"):
        reject_naked_python(["python", "runner.py"])
    with pytest.raises(RuntimeContractError, match="NAKED"):
        reject_naked_python(["python3", "runner.py"])


def test_wrong_python_rejected():
    with pytest.raises(RuntimeContractError, match="WRONG_FORMAL"):
        reject_naked_python(["/opt/miniconda3/bin/python", "runner.py"])
    reject_naked_python([str(CANONICAL_PYTHON), "runner.py"])


def test_environment_is_inherited_and_exact_runtime_overlaid():
    env = inherited_runtime_environment({"KEEP_ME": "yes", "PATH": "/registered"})
    assert env["KEEP_ME"] == "yes"
    assert env["PATH"] == "/registered"
    assert env["C3G_DEVICE"] == "cpu"
    assert env["CUDA_VISIBLE_DEVICES"] == ""
    assert env["CONDA_PREFIX"] == "/home/yixiuhong/.conda/envs/pi0lerobot"
    assert str(Path(__file__).resolve().parents[1]) in env["PYTHONPATH"].split(os.pathsep)


def test_stripped_environment_is_detectable():
    env = inherited_runtime_environment({})
    assert "PATH" not in env
    assert env["CONDA_PREFIX"].endswith("pi0lerobot")

