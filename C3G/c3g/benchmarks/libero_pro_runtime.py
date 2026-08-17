"""Freeze the official LIBERO-PRO runtime recipe without modifying its source."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any


EXPECTED_COMMIT = "eafdb809426b13153aa1e4c42d6601844217dfec"
EXPECTED_TREE = "afa43e29238aab2e4bca08af028602291012494f"
EXPECTED_PYTHON = "3.8.13"
EXPECTED_REQUIREMENTS = {
    "bddl": "1.0.1",
    "gym": "0.25.2",
    "numpy": "1.22.4",
    "opencv-python": "4.6.0.66",
    "robosuite": "1.4.0",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_value(root: Path, expression: str) -> str:
    import subprocess

    return subprocess.run(
        ["git", "-C", str(root), "rev-parse", expression],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _requirements(path: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r"([A-Za-z0-9_.-]+)==([^\s]+)", line)
        if not match:
            raise ValueError(f"official requirement is not an exact pin: {line!r}")
        rows.append({"name": match.group(1), "version": match.group(2)})
    return rows


def build_runtime_lock(source_root: Path) -> dict[str, Any]:
    source_root = source_root.resolve()
    readme = source_root / "README.md"
    requirements = source_root / "requirements.txt"
    setup = source_root / "setup.py"
    rows = _requirements(requirements)
    pins = {row["name"].lower(): row["version"] for row in rows}
    text = readme.read_text(encoding="utf-8")
    python_match = re.search(r"conda create -n libero_pro python=([0-9.]+)", text)
    if python_match is None:
        raise ValueError("official README Python recipe not found")
    python_version = python_match.group(1)
    commit = _git_value(source_root, "HEAD^{commit}")
    tree = _git_value(source_root, "HEAD^{tree}")
    exact = (
        commit == EXPECTED_COMMIT
        and tree == EXPECTED_TREE
        and python_version == EXPECTED_PYTHON
        and all(pins.get(name) == version for name, version in EXPECTED_REQUIREMENTS.items())
    )
    if not exact:
        raise ValueError("official runtime identity or critical pins drifted")

    absent = [
        name
        for name in ("environment.yml", "environment.yaml", "Dockerfile", "dockerfile")
        if not (source_root / name).exists()
    ]
    return {
        "schema_version": "c3g_libero_pro_runtime_lock_v1",
        "status": "OFFICIAL_RUNTIME_LOCK_PASS",
        "official_source": {
            "root": str(source_root),
            "commit": commit,
            "tree": tree,
            "files": {
                "README.md": _sha256(readme),
                "requirements.txt": _sha256(requirements),
                "setup.py": _sha256(setup),
            },
            "absent_recipe_files": absent,
        },
        "official_recipe": {
            "python": python_version,
            "requirements": rows,
            "gpu_torch_command_present": True,
            "editable_install_command_present": True,
            "setup_python_requires": ">=3",
            "setup_install_requires": [],
        },
        "critical_simulation_lock": {
            "python": {"constraint": "==3.8.13", "evidence": "README.md"},
            "gym": {"constraint": "==0.25.2", "evidence": "requirements.txt"},
            "numpy": {"constraint": "==1.22.4", "evidence": "requirements.txt"},
            "robosuite": {"constraint": "==1.4.0", "evidence": "requirements.txt"},
            "bddl": {"constraint": "==1.0.1", "evidence": "requirements.txt"},
            "opencv-python": {"constraint": "==4.6.0.66", "evidence": "requirements.txt"},
            "mujoco": {
                "constraint": None,
                "evidence": "no direct official repository pin; resolve only as robosuite dependency and record result",
            },
            "mujoco-py": {"constraint": None, "evidence": "not named by official repository recipe"},
            "imageio": {"constraint": None, "evidence": "not named by official repository recipe"},
        },
        "conflicts_and_decisions": [
            {
                "official_evidence": "README requests CUDA torch 1.11.0+cu113 stack",
                "decision": "exclude from simulator worker",
                "reason": "C3G CPU-only boundary and simulator adapter does not load local policy",
            },
            {
                "official_evidence": "README requests pip install -e .",
                "decision": "exclude editable install",
                "reason": "prior exact-source audit found zero packages; use explicit source-root bootstrap",
            },
            {
                "official_evidence": "no environment.yml or Dockerfile and no direct MuJoCo pin",
                "decision": "do not invent a MuJoCo version; record the isolated resolver result",
                "reason": "official requirements pin robosuite but leave its backend transitive",
            },
        ],
        "worker_install_plan": {
            "prefix": "/home/yixiuhong/.conda/envs/c3g_libero_pro",
            "python": "3.8.13",
            "install_official_requirements": True,
            "install_gpu_torch": False,
            "install_local_policy": False,
            "editable_install_official_source": False,
            "bootstrap": "isolated_subprocess_explicit_source_root",
            "repair_limit": 3,
        },
    }


def render_runtime_lock(lock: dict[str, Any]) -> str:
    pins = lock["critical_simulation_lock"]
    reqs = lock["official_recipe"]["requirements"]
    lines = [
        "# LIBERO-PRO Official Runtime Lock",
        "",
        f"Status: `{lock['status']}`",
        "",
        f"Official commit: `{lock['official_source']['commit']}`  ",
        f"Official tree: `{lock['official_source']['tree']}`",
        "",
        "## Locked recipe",
        "",
        f"- Python: `{pins['python']['constraint']}`",
        f"- Direct official requirements: {len(reqs)} exact pins",
        f"- Gym / NumPy / robosuite / bddl: `{pins['gym']['constraint']}` / "
        f"`{pins['numpy']['constraint']}` / `{pins['robosuite']['constraint']}` / "
        f"`{pins['bddl']['constraint']}`",
        "- MuJoCo and imageio have no direct repository pin. Their resolved versions must be recorded after installation.",
        "",
        "## Evidence conflicts and decisions",
        "",
    ]
    for row in lock["conflicts_and_decisions"]:
        lines.append(f"- {row['official_evidence']}: **{row['decision']}** — {row['reason']}.")
    lines += [
        "",
        "The CPU worker will not install CUDA PyTorch, will not load a local policy, and will not run",
        "`pip install -e` against the official source. C3G will retain explicit source-root bootstrap.",
        "",
    ]
    return "\n".join(lines)


def write_runtime_lock(lock: dict[str, Any], json_path: Path, markdown_path: Path) -> None:
    json_path.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path.write_text(render_runtime_lock(lock), encoding="utf-8")
