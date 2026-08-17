"""Runtime and source-level guards for the C3G CPU-only contract."""

from __future__ import annotations

import ast
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional, Sequence, Tuple


class CPUOnlyError(RuntimeError):
    """Raised when a requested execution path violates the CPU-only contract."""


@dataclass(frozen=True)
class CUDAFinding:
    path: str
    line: int
    column: int
    rule: str


@dataclass(frozen=True)
class CPUOnlyReport:
    selected_device: str
    cuda_visible_devices: str
    torch_cuda_available: bool
    scanned_python_files: int

    def to_dict(self) -> dict:
        return asdict(self)


def _literal_cuda(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and node.value.strip().lower().startswith("cuda")
    )


class _CUDAPathVisitor(ast.NodeVisitor):
    def __init__(self, path: Path) -> None:
        self.path = path
        self.findings = []

    def _add(self, node: ast.AST, rule: str) -> None:
        self.findings.append(
            CUDAFinding(
                path=str(self.path),
                line=int(getattr(node, "lineno", 0)),
                column=int(getattr(node, "col_offset", 0)),
                rule=rule,
            )
        )

    def visit_Call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Attribute) and node.func.attr == "cuda":
            self._add(node, "cuda_method_call")

        call_name = node.func.attr if isinstance(node.func, ast.Attribute) else None
        if call_name in {"to", "device"} and any(_literal_cuda(arg) for arg in node.args):
            self._add(node, "explicit_cuda_device_call")

        for keyword in node.keywords:
            if keyword.arg == "device" and _literal_cuda(keyword.value):
                self._add(node, "explicit_cuda_device_keyword")
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        if _literal_cuda(node.value):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.lower() in {
                    "device",
                    "torch_device",
                }:
                    self._add(node, "explicit_cuda_device_assignment")
        self.generic_visit(node)


def _python_files(paths: Iterable[os.PathLike | str]) -> Sequence[Path]:
    files = set()
    for raw_path in paths:
        path = Path(raw_path)
        if path.is_dir():
            files.update(item for item in path.rglob("*.py") if item.is_file())
        elif path.is_file() and path.suffix == ".py":
            files.add(path)
    return sorted(files)


def find_cuda_code_paths(
    paths: Iterable[os.PathLike | str],
) -> Tuple[Sequence[CUDAFinding], int]:
    """Return forbidden CUDA code paths and the number of parsed Python files."""

    findings = []
    files = _python_files(paths)
    for path in files:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, UnicodeDecodeError, SyntaxError) as exc:
            raise CPUOnlyError(f"Cannot audit Python source {path}: {exc}") from exc
        visitor = _CUDAPathVisitor(path)
        visitor.visit(tree)
        findings.extend(visitor.findings)
    return tuple(findings), len(files)


def _torch_cuda_available() -> bool:
    try:
        import torch
    except ImportError:
        return False
    return bool(torch.cuda.is_available())


def assert_cpu_only(
    config_device: Optional[str] = None,
    *,
    source_paths: Iterable[os.PathLike | str] = (),
    environ: Optional[Mapping[str, str]] = None,
    cuda_available_probe: Optional[Callable[[], bool]] = None,
) -> CPUOnlyReport:
    """Validate and return the effective C3G CPU-only runtime configuration.

    CUDA hardware may exist on the host, but it is never selected. A non-empty
    ``CUDA_VISIBLE_DEVICES`` is rejected so accidental GPU access fails closed.
    """

    env = os.environ if environ is None else environ
    requested_device = config_device if config_device is not None else env.get("C3G_DEVICE")
    if requested_device is None:
        raise CPUOnlyError("C3G_DEVICE must be set explicitly to 'cpu'.")
    if str(requested_device).strip().lower() != "cpu":
        raise CPUOnlyError(f"C3G only supports device='cpu'; got {requested_device!r}.")

    if "CUDA_VISIBLE_DEVICES" not in env:
        raise CPUOnlyError("CUDA_VISIBLE_DEVICES must be set explicitly to an empty string.")
    cuda_visible_devices = str(env["CUDA_VISIBLE_DEVICES"])
    if cuda_visible_devices.strip():
        raise CPUOnlyError(
            "CUDA_VISIBLE_DEVICES must be empty for C3G CPU-only execution; "
            f"got {cuda_visible_devices!r}."
        )

    findings, scanned_file_count = find_cuda_code_paths(source_paths)
    if findings:
        summary = ", ".join(
            f"{finding.path}:{finding.line} [{finding.rule}]" for finding in findings[:10]
        )
        if len(findings) > 10:
            summary += f", ... ({len(findings)} findings total)"
        raise CPUOnlyError(f"Forbidden CUDA code path detected: {summary}")

    probe = _torch_cuda_available if cuda_available_probe is None else cuda_available_probe
    cuda_available = bool(probe())
    return CPUOnlyReport(
        selected_device="cpu",
        cuda_visible_devices=cuda_visible_devices,
        torch_cuda_available=cuda_available,
        scanned_python_files=scanned_file_count,
    )
