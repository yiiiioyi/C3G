"""Frozen runtime contract for the P1-T5 R5 simulator recovery."""

from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import importlib.util
import os
import platform
import sys
from pathlib import Path
from typing import Mapping


CANONICAL_PYTHON = Path("/home/yixiuhong/.conda/envs/pi0lerobot/bin/python")
CANONICAL_PREFIX = Path("/home/yixiuhong/.conda/envs/pi0lerobot")
CANONICAL_PREFIX_RESOLVED = Path(
    "/home/__compress_data/yixiuhong/.conda/envs/lerobotpi0"
)
EXPECTED_PYTHON_VERSION = "3.10.19"
EXPECTED_PACKAGES = {
    "libero": {
        "version": "0.1.1",
        "module_sha256": "01ba4719c80b6fe911b091a7c05124b64eeece964e09c058ef8f9805daca546b",
    },
    "robosuite": {
        "version": "1.4.0",
        "module_sha256": "5d2f28b31e57c07739cd9a9029ec7180ff67496bd465f5e5e936ed985b023b99",
    },
    "mujoco": {
        "version": "3.6.0",
        "module_sha256": "f8e5b528617004b6215e16cb0c945faf1f8c7b5d798e5b92e3aabce19c838497",
    },
}
CPU_GLX_ENV = {
    "C3G_DEVICE": "cpu",
    "CUDA_VISIBLE_DEVICES": "",
    "OMP_NUM_THREADS": "4",
    "MKL_NUM_THREADS": "4",
    "MUJOCO_GL": "glx",
    "PYOPENGL_PLATFORM": "glx",
    "LIBGL_ALWAYS_SOFTWARE": "1",
    "MESA_LOADER_DRIVER_OVERRIDE": "llvmpipe",
    "CONDA_PREFIX": str(CANONICAL_PREFIX),
}


class RuntimeContractError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inherited_runtime_environment(
    source: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Copy the complete environment and overlay only the frozen runtime fields."""

    env = dict(os.environ if source is None else source)
    env.update(CPU_GLX_ENV)
    root = str(Path(__file__).resolve().parents[2])
    current = env.get("PYTHONPATH", "")
    entries = [entry for entry in current.split(os.pathsep) if entry]
    if root not in entries:
        entries.insert(0, root)
    env["PYTHONPATH"] = os.pathsep.join(entries)
    return env


def reject_naked_python(command: list[str]) -> None:
    if not command:
        raise RuntimeContractError("EMPTY_CHILD_COMMAND")
    if command[0] in {"python", "python3"}:
        raise RuntimeContractError("NAKED_PYTHON_INVOCATION_REJECTED")
    if Path(command[0]) != CANONICAL_PYTHON:
        raise RuntimeContractError("WRONG_FORMAL_CHILD_PYTHON_INTERPRETER")


def runtime_identity(*, import_modules: bool = True) -> dict:
    executable = Path(sys.executable)
    prefix = Path(sys.prefix)
    if executable.resolve() != CANONICAL_PYTHON.resolve():
        raise RuntimeContractError("WRONG_FORMAL_CHILD_PYTHON_INTERPRETER")
    if prefix.resolve() != CANONICAL_PREFIX_RESOLVED:
        raise RuntimeContractError("WRONG_CONDA_PREFIX")
    if os.environ.get("CONDA_PREFIX") != str(CANONICAL_PREFIX):
        raise RuntimeContractError("WRONG_CONDA_PREFIX_ENV")
    if platform.python_version() != EXPECTED_PYTHON_VERSION:
        raise RuntimeContractError("PYTHON_VERSION_DRIFT")

    packages = {}
    for name, expected in EXPECTED_PACKAGES.items():
        spec = importlib.util.find_spec(name)
        if spec is None or spec.origin is None:
            raise RuntimeContractError(f"MISSING_PACKAGE:{name}")
        module = importlib.import_module(name) if import_modules else None
        module_path = Path(module.__file__ if module is not None else spec.origin).resolve()
        version = importlib.metadata.version(name)
        digest = sha256_file(module_path)
        if version != expected["version"]:
            raise RuntimeContractError(f"PACKAGE_VERSION_DRIFT:{name}")
        if digest != expected["module_sha256"]:
            raise RuntimeContractError(f"PACKAGE_MODULE_HASH_DRIFT:{name}")
        if CANONICAL_PREFIX_RESOLVED not in module_path.parents:
            raise RuntimeContractError(f"PACKAGE_SOURCE_PATH_DRIFT:{name}")
        packages[name] = {
            "version": version,
            "module_file": str(module_path),
            "module_sha256": digest,
            "find_spec_origin": spec.origin,
        }
    return {
        "python_executable": str(executable),
        "python_executable_resolved": str(executable.resolve()),
        "python_version": platform.python_version(),
        "sys_prefix": str(prefix),
        "sys_prefix_resolved": str(prefix.resolve()),
        "conda_prefix": os.environ.get("CONDA_PREFIX"),
        "cwd": os.getcwd(),
        "sys_path": list(sys.path),
        "pythonpath": os.environ.get("PYTHONPATH"),
        "packages": packages,
        "cpu_glx_environment": {
            key: os.environ.get(key) for key in CPU_GLX_ENV
        },
    }

