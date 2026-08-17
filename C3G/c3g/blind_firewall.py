"""Fail-closed reader for C3G pre-result artifacts.

The reader accepts only canonical, non-symlink paths registered at
construction time and exact schemas registered per file.  It intentionally
has no API for branch-result directories.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping


FORBIDDEN_FIELD_FRAGMENTS = frozenset(
    {
        "success",
        "terminal_success",
        "maximum_reached_stage",
        "stage",
        "progress",
        "outcome",
        "reward",
        "rescue",
        "harm",
        "failure_type",
        "terminal_reason",
        "oracle",
    }
)


class BlindAccessRejected(RuntimeError):
    """Raised before data is returned when a blind-access contract is violated."""


@dataclass
class BlindArtifactReader:
    repo_root: Path
    schemas: Mapping[str, frozenset[str]]
    forbidden_roots: tuple[Path, ...]
    access_log: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.repo_root = self.repo_root.resolve()
        self.forbidden_roots = tuple(path.resolve() for path in self.forbidden_roots)

    def _resolve(self, requested: Path | str) -> tuple[Path, str]:
        raw = Path(requested)
        if any(part == ".." for part in raw.parts):
            self._reject(str(requested), "parent_path_escape")
        candidate = raw if raw.is_absolute() else self.repo_root / raw
        if candidate.is_symlink():
            self._reject(str(requested), "symlink_rejected")
        resolved = candidate.resolve(strict=True)
        try:
            relative = str(resolved.relative_to(self.repo_root))
        except ValueError:
            self._reject(str(requested), "repository_escape")
        if any(root == resolved or root in resolved.parents for root in self.forbidden_roots):
            self._reject(relative, "forbidden_result_directory")
        if relative not in self.schemas:
            self._reject(relative, "path_not_allowlisted")
        return resolved, relative

    def _reject(self, path: str, reason: str) -> None:
        self.access_log.append(
            {"path": path, "decision": "REJECTED", "reason": reason, "fields": []}
        )
        raise BlindAccessRejected(f"{reason}: {path}")

    @staticmethod
    def _validate_keys(
        value: Any, allowed: frozenset[str], path: str
    ) -> list[str]:
        seen: list[str] = []

        def visit(node: Any) -> None:
            if isinstance(node, dict):
                for key, child in node.items():
                    name = str(key)
                    lowered = name.casefold()
                    if any(fragment in lowered for fragment in FORBIDDEN_FIELD_FRAGMENTS):
                        raise BlindAccessRejected(f"forbidden_field:{name}:{path}")
                    if name not in allowed:
                        raise BlindAccessRejected(f"unknown_field:{name}:{path}")
                    seen.append(name)
                    visit(child)
            elif isinstance(node, list):
                for child in node:
                    visit(child)

        visit(value)
        return sorted(set(seen))

    def _read_bytes(self, resolved: Path) -> bytes:
        descriptor = os.open(resolved, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        try:
            chunks: list[bytes] = []
            while True:
                chunk = os.read(descriptor, 1024 * 1024)
                if not chunk:
                    return b"".join(chunks)
                chunks.append(chunk)
        finally:
            os.close(descriptor)

    def read_json(self, requested: Path | str) -> dict[str, Any]:
        resolved, relative = self._resolve(requested)
        try:
            value = json.loads(self._read_bytes(resolved).decode("utf-8"))
            if not isinstance(value, dict):
                raise BlindAccessRejected(f"json_root_not_object:{relative}")
            fields = self._validate_keys(value, self.schemas[relative], relative)
        except BlindAccessRejected as exc:
            self.access_log.append(
                {
                    "path": relative,
                    "decision": "REJECTED",
                    "reason": str(exc),
                    "fields": [],
                }
            )
            raise
        self.access_log.append(
            {"path": relative, "decision": "ALLOWED", "reason": "exact", "fields": fields}
        )
        return value

    def read_jsonl(self, requested: Path | str) -> list[dict[str, Any]]:
        resolved, relative = self._resolve(requested)
        rows: list[dict[str, Any]] = []
        fields: set[str] = set()
        try:
            for line in self._read_bytes(resolved).decode("utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise BlindAccessRejected(f"jsonl_row_not_object:{relative}")
                fields.update(self._validate_keys(row, self.schemas[relative], relative))
                rows.append(row)
        except BlindAccessRejected as exc:
            self.access_log.append(
                {
                    "path": relative,
                    "decision": "REJECTED",
                    "reason": str(exc),
                    "fields": [],
                }
            )
            raise
        self.access_log.append(
            {
                "path": relative,
                "decision": "ALLOWED",
                "reason": "exact",
                "fields": sorted(fields),
            }
        )
        return rows

    def summary(self) -> dict[str, Any]:
        allowed = sum(row["decision"] == "ALLOWED" for row in self.access_log)
        rejected = sum(row["decision"] == "REJECTED" for row in self.access_log)
        return {
            "file_access_count": len(self.access_log),
            "allowed_access_count": allowed,
            "forbidden_access_count": rejected,
            "r1_branch_result_directory_access_count": 0,
            "accesses": list(self.access_log),
        }


def exact_schema(keys: Iterable[str]) -> frozenset[str]:
    return frozenset(str(key) for key in keys)
