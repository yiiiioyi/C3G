"""Atomic per-decision evidence journal for policy-service diagnostics."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Mapping

from c3g.policy.service_preflight import PolicyServiceHTTPError
from c3g.utils.hashing import sha256_file


DIAGNOSTIC_LABELS = ("DIAGNOSTIC_ONLY", "INCOMPLETE_SCREEN", "NOT_FOR_TASK_SELECTION", "NOT_FOR_PAPER")


class DiagnosticJournalError(RuntimeError):
    pass


def _atomic_bytes(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_bytes(
        path,
        (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8"),
    )


class DecisionDiagnosticJournal:
    def __init__(self, root: Path | str, *, protocol: Mapping[str, Any]) -> None:
        self.root = Path(root)
        if self.root.exists():
            raise DiagnosticJournalError(f"diagnostic journal already exists: {self.root}")
        self.root.mkdir(parents=True)
        _atomic_json(
            self.root / "DIAGNOSTIC_MANIFEST.json",
            {
                "schema_version": "c3g_policy_decision_diagnostic_v1",
                "labels": list(DIAGNOSTIC_LABELS),
                "screen_status": "SCREEN_INCOMPLETE",
                "task_selection_authorized": False,
                "protocol": dict(protocol),
            },
        )

    def record_before(
        self,
        *,
        decision_index: int,
        evidence: Mapping[str, Any],
        observation_bytes: bytes,
        state_closure_bytes: bytes,
    ) -> Path:
        decision = self.root / "decisions" / f"decision-{int(decision_index):04d}"
        if decision.exists():
            raise DiagnosticJournalError("decision journal entry already exists")
        decision.mkdir(parents=True)
        observation_hash = hashlib.sha256(observation_bytes).hexdigest()
        closure_bytes_hash = hashlib.sha256(state_closure_bytes).hexdigest()
        if evidence.get("observation_hash") != observation_hash:
            raise DiagnosticJournalError("journal observation hash mismatch")
        _atomic_bytes(decision / "observation.bin", observation_bytes)
        _atomic_bytes(decision / "state_closure.bin", state_closure_bytes)
        _atomic_json(
            decision / "request_pending.json",
            {
                **dict(evidence),
                "state_closure_bytes_sha256": closure_bytes_hash,
                "status": "REQUEST_PENDING",
                "labels": list(DIAGNOSTIC_LABELS),
            },
        )
        return decision

    def record_success(self, *, decision_index: int, evidence: Mapping[str, Any]) -> None:
        decision = self.root / "decisions" / f"decision-{int(decision_index):04d}"
        if not (decision / "request_pending.json").is_file():
            raise DiagnosticJournalError("success has no pending request evidence")
        _atomic_json(decision / "request_success.json", {**dict(evidence), "status": "SUCCESS"})

    def record_failure(self, *, decision_index: int, error: PolicyServiceHTTPError) -> None:
        decision = self.root / "decisions" / f"decision-{int(decision_index):04d}"
        if not (decision / "request_pending.json").is_file():
            raise DiagnosticJournalError("failure has no pending request evidence")
        _atomic_bytes(decision / "response_body.raw", error.response_body)
        evidence = error.to_evidence_dict()
        evidence["response_body_file"] = "response_body.raw"
        _atomic_json(decision / "request_failure.json", {**evidence, "status": "HTTP_FAILURE"})

    def finalize_attempt(self, summary: Mapping[str, Any]) -> None:
        files = {
            str(path.relative_to(self.root)): sha256_file(path)
            for path in sorted(self.root.rglob("*"))
            if path.is_file() and path.name != "ATTEMPT_SUMMARY.json"
        }
        _atomic_json(
            self.root / "ATTEMPT_SUMMARY.json",
            {**dict(summary), "files_sha256": files, "task_selection_authorized": False},
        )
