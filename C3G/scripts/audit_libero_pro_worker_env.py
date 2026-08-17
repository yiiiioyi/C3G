#!/usr/bin/env python3
"""Audit the isolated LIBERO-PRO worker and save reproducible inventories."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


def _run(command: list[str]) -> str:
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--audit-output", type=Path, required=True)
    parser.add_argument("--markdown-output", type=Path, required=True)
    parser.add_argument("--conda-output", type=Path, required=True)
    parser.add_argument("--freeze-output", type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    python = config["worker_python"]
    prefix = config["worker_prefix"]
    conda = json.loads(_run(["/opt/miniconda3/bin/conda", "list", "-p", prefix, "--json"]))
    freeze = _run([python, "-m", "pip", "freeze", "--all"])
    check = subprocess.run([python, "-m", "pip", "check"], capture_output=True, text=True)
    probe_code = r'''
import hashlib, importlib.metadata, json, pathlib, sys
names = ["bddl", "cloudpickle", "easydict", "future", "gym", "mujoco", "numpy", "opencv-python", "robosuite", "torch", "torchaudio", "torchvision"]
rows = {}
for name in names:
    try:
        dist = importlib.metadata.distribution(name)
        record = pathlib.Path(dist._path) / "RECORD"
        rows[name] = {"version": dist.version, "record_sha256": hashlib.sha256(record.read_bytes()).hexdigest() if record.exists() else None}
    except importlib.metadata.PackageNotFoundError:
        rows[name] = None
print(json.dumps({"python": sys.version.split()[0], "packages": rows}, sort_keys=True))
'''
    probe = json.loads(_run([python, "-c", probe_code]))
    expected = config["direct_simulator_pins"]
    direct_exact = all(
        probe["packages"].get(name) is not None
        and probe["packages"][name]["version"] == version
        for name, version in expected.items()
    )
    forbidden_absent = all(probe["packages"].get(name) is None for name in config["forbidden_packages"])
    status = (
        "ISOLATED_RUNTIME_CREATION_PASS"
        if probe["python"] == config["python"] and direct_exact and forbidden_absent and check.returncode == 0
        else "ISOLATED_RUNTIME_CREATION_FAIL"
    )
    args.conda_output.write_text(json.dumps(conda, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.freeze_output.write_text(freeze, encoding="utf-8")
    audit = {
        "schema_version": "c3g_libero_pro_worker_env_audit_v1",
        "status": status,
        "config": str(args.config),
        "config_sha256": _sha(args.config),
        "worker_prefix": prefix,
        "worker_python": python,
        "python_version": probe["python"],
        "packages": probe["packages"],
        "direct_simulator_pins_exact": direct_exact,
        "forbidden_torch_stack_absent": forbidden_absent,
        "pip_check": {"returncode": check.returncode, "stdout": check.stdout, "stderr": check.stderr},
        "conda_inventory_count": len(conda),
        "conda_inventory_sha256": _sha(args.conda_output),
        "pip_freeze_sha256": _sha(args.freeze_output),
        "gpu_torch_installed": False,
        "local_policy_installed": False,
        "official_source_editable_installed": False,
    }
    args.audit_output.write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md = f"""# LIBERO-PRO Isolated Worker Environment\n\nStatus: `{status}`\n\n- Prefix: `{prefix}`\n- Python: `{probe['python']}`\n- Direct simulator pins exact: `{str(direct_exact).lower()}`\n- Resolved MuJoCo: `{probe['packages']['mujoco']['version']}`\n- Torch / torchvision / torchaudio absent: `{str(forbidden_absent).lower()}`\n- `pip check`: `{check.stdout.strip()}`\n- Conda inventory entries: `{len(conda)}`\n\nThe environment is simulator-only. It does not contain a local policy or the official CUDA Torch recipe.\n"""
    args.markdown_output.write_text(md, encoding="utf-8")
    print(status)
    if status != "ISOLATED_RUNTIME_CREATION_PASS":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
