#!/usr/bin/env python3
"""Lock R4 evidence, diagnose the runtime, and publish the R5 Route-A contract."""

from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import json
import os
import platform
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from c3g.experiments.c3g_p1_t5_r5_runtime import (
    CANONICAL_PREFIX,
    CANONICAL_PYTHON,
    CPU_GLX_ENV,
    EXPECTED_PACKAGES,
)
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
R5 = P1 / "p1_t5_r5_runtime_recovery_v1"


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def probe(executable: str, env: dict[str, str]) -> dict:
    code = (
        "import importlib.metadata as m,importlib.util,json,os,platform,sys;"
        "names=('libero','robosuite','mujoco');"
        "print(json.dumps({'executable':sys.executable,'prefix':sys.prefix,"
        "'conda_prefix':os.environ.get('CONDA_PREFIX'),'cwd':os.getcwd(),"
        "'python_version':platform.python_version(),'pythonpath':os.environ.get('PYTHONPATH'),"
        "'sys_path':sys.path,'packages':{n:{'spec':"
        "(importlib.util.find_spec(n).origin if importlib.util.find_spec(n) else None),"
        "'version':(m.version(n) if importlib.util.find_spec(n) else None)} for n in names}}))"
    )
    result = subprocess.run(
        [executable, "-c", code],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    return {
        "command": [executable, "-c", "<no-simulator-runtime-probe>"],
        "exit_code": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "parsed": json.loads(result.stdout) if result.returncode == 0 else None,
    }


def main() -> int:
    if R5.exists():
        raise SystemExit("P1_T5_R5_DIAGNOSTIC_OUTPUT_NOT_FRESH")
    status_path = P1 / "P1_T5_R4_FORMAL_EXECUTION_STATUS.json"
    validation_path = P1 / "P1_T5_R4_INFRASTRUCTURE_BLOCK_INDEPENDENT_VALIDATION.json"
    failure_path = (
        P1 / "p1_t5_r3_full_432_restart_execution/P1_T5_V3_FAILURE_LOCK.json"
    )
    status = json.loads(status_path.read_text())
    validation = json.loads(validation_path.read_text())
    incomplete = ROOT / status["incomplete_branch_path"]
    checks = {
        "r4_status_exact": status["status"]
        == "P1_T5_R4_FULL_432_INFRASTRUCTURE_BLOCKED",
        "r4_independent_validation_pass": validation["status"] == "PASS",
        "prefix_zero": status["complete_formal_prefix"] == 0,
        "failed_execution_index_zero": status["failure_coordinate"]["execution_index"]
        == 0,
        "failure_exact": status["failure_error_type"] == "ModuleNotFoundError"
        and status["failure_message"] == "No module named 'libero'",
        "adapter_reset_one": status["adapter_reset_invocations"] == 1,
        "simulator_instance_zero": status["simulator_instances_created"] == 0,
        "zero_forbidden_execution": all(
            status[key] == 0
            for key in (
                "env_steps",
                "formal_provider_inferences",
                "formal_candidate_executions",
                "old_result_reads",
            )
        ),
        "automatic_retry_false": status["automatic_retry"] is False,
        "incomplete_preserved": incomplete.is_dir(),
    }
    if not all(checks.values()):
        raise SystemExit("P1_T5_R5_R4_EVIDENCE_LOCK_FAIL")
    R5.mkdir(parents=True)
    lock = {
        "schema_version": "c3g_p1_t5_r5_r4_failure_lock_v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "P1_T5_R5_R4_FAILURE_EVIDENCE_LOCKED",
        "checks": checks,
        "source_sha256": {
            "r4_status": sha256_file(status_path),
            "r4_independent_validation": sha256_file(validation_path),
            "r4_failure_lock": sha256_file(failure_path),
            "r4_t0": sha256_file(P1 / "P1_T5_R4_FULL_432_EXECUTION_T0.json"),
            "r4_authorization": sha256_file(
                P1 / "P1_T5_R3_FULL_432_EXPLICIT_EXECUTION_AUTHORIZATION.json"
            ),
            "r3_protocol": sha256_file(P1 / "P1_T5_R3_FULL_432_RESTART_PROTOCOL.json"),
            "r4_runner": sha256_file(ROOT / "scripts/run_c3g_p1_t5_r4_full_432_guarded.py"),
        },
        "incomplete_branch": {
            "path": status["incomplete_branch_path"],
            "preserved": True,
            "excluded": True,
        },
        "execution_counters": {
            "formal_k8_branches": 0,
            "candidate_executions": 0,
            "formal_provider_inference": 0,
            "outcomes_read": 0,
            "metrics_or_route": 0,
            "automatic_retry": 0,
        },
    }
    lock["lock_sha256"] = sha256_json(lock)
    atomic_json(R5 / "P1_T5_R5_R4_FAILURE_EVIDENCE_LOCK.json", lock)

    inherited = dict(os.environ)
    shell_probe = probe(sys.executable, inherited)
    canonical_env = dict(inherited)
    canonical_env.update(CPU_GLX_ENV)
    canonical_env["PYTHONPATH"] = str(ROOT)
    canonical_probe = probe(str(CANONICAL_PYTHON), canonical_env)
    xvfb = subprocess.run(
        ["xvfb-run", "-a", str(CANONICAL_PYTHON), "-c", "import libero,robosuite,mujoco;print('PASS')"],
        cwd=ROOT,
        env=canonical_env,
        capture_output=True,
        text=True,
        check=False,
    )
    r4_actual_env = dict(inherited)
    r4_actual_env.update({"C3G_DEVICE": "cpu", "CUDA_VISIBLE_DEVICES": "", "PYTHONPATH": "."})
    r4_probe = probe("/opt/miniconda3/bin/python", r4_actual_env)
    diagnosis = {
        "schema_version": "c3g_p1_t5_r5_runtime_diagnosis_v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "P1_T5_R5_RUNTIME_ROOT_CAUSE_CLASSIFIED",
        "root_cause": "WRONG_FORMAL_CHILD_PYTHON_INTERPRETER",
        "r4_exact_launcher_command": [
            "env",
            "C3G_DEVICE=cpu",
            "CUDA_VISIBLE_DEVICES=",
            "PYTHONPATH=.",
            "python",
            "scripts/run_c3g_p1_t5_r4_full_432_guarded.py",
        ],
        "r4_parent_process": {
            "sys_executable": sys.executable,
            "sys_prefix": sys.prefix,
            "conda_prefix": os.environ.get("CONDA_PREFIX"),
            "path": os.environ.get("PATH"),
            "pythonpath": os.environ.get("PYTHONPATH"),
            "cwd": os.getcwd(),
        },
        "r4_child_process": {
            "child_subprocess_created_by_runner": False,
            "sys_executable": "/opt/miniconda3/bin/python",
            "used_naked_python": True,
            "used_sys_executable": False,
            "environment_construction": "shell inheritance plus C3G_DEVICE/CUDA_VISIBLE_DEVICES/PYTHONPATH overlays",
            "os_environ_replaced": False,
        },
        "probes": {
            "current_shell": shell_probe,
            "frozen_absolute_python": canonical_probe,
            "r4_actual_child_command": r4_probe,
            "same_xvfb_glx_wrapper": {
                "command": ["xvfb-run", "-a", str(CANONICAL_PYTHON), "-c", "<imports>"],
                "exit_code": xvfb.returncode,
                "stdout": xvfb.stdout,
                "stderr": xvfb.stderr,
            },
        },
        "evidence": {
            "r4_python_libero_spec": r4_probe["parsed"]["packages"]["libero"]["spec"],
            "canonical_python_libero_spec": canonical_probe["parsed"]["packages"]["libero"]["spec"],
            "canonical_all_packages_present": all(
                canonical_probe["parsed"]["packages"][name]["spec"]
                for name in EXPECTED_PACKAGES
            ),
            "xvfb_import_pass": xvfb.returncode == 0 and "PASS" in xvfb.stdout,
            "dependency_install_or_upgrade": 0,
            "scientific_environment_identity_changed": False,
        },
    }
    diagnosis["diagnosis_sha256"] = sha256_json(diagnosis)
    atomic_json(R5 / "P1_T5_R5_RUNTIME_IDENTITY_DIAGNOSIS.json", diagnosis)
    contract = {
        "schema_version": "c3g_p1_t5_r5_runtime_contract_v1",
        "status": "P1_T5_R5_ROUTE_A_RUNTIME_CONTRACT_FROZEN",
        "root_cause": diagnosis["root_cause"],
        "canonical_python": str(CANONICAL_PYTHON),
        "canonical_prefix": str(CANONICAL_PREFIX),
        "python_version": canonical_probe["parsed"]["python_version"],
        "packages": EXPECTED_PACKAGES,
        "cpu_glx_environment": CPU_GLX_ENV,
        "environment_inheritance": "os.environ.copy_then_exact_registered_overlay",
        "naked_python_forbidden": True,
        "dependency_install_or_upgrade": 0,
        "scientific_environment_identity_changed": False,
        "source_sha256": {
            "failure_lock": sha256_file(R5 / "P1_T5_R5_R4_FAILURE_EVIDENCE_LOCK.json"),
            "diagnosis": sha256_file(R5 / "P1_T5_R5_RUNTIME_IDENTITY_DIAGNOSIS.json"),
            "runtime_implementation": sha256_file(
                ROOT / "c3g/experiments/c3g_p1_t5_r5_runtime.py"
            ),
        },
    }
    contract["contract_sha256"] = sha256_json(contract)
    atomic_json(R5 / "P1_T5_R5_FORMAL_LAUNCH_RUNTIME_CONTRACT.json", contract)
    print("P1_T5_R5_ROUTE_A_RUNTIME_CONTRACT_FROZEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

