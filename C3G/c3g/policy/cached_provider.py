"""Read-only action provider backed by a provenance-checked JSON manifest."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.policy.base import PolicyProvider, PolicyProviderError, PolicyRequest
from c3g.types import ActionChunk
from c3g.utils.hashing import sha256_file


class CachedPolicyProvider(PolicyProvider):
    def __init__(self, manifest_path: Path | str) -> None:
        self.manifest_path = Path(manifest_path).resolve()
        payload = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        if payload.get("schema_version") != "c3g_policy_cache_v1":
            raise PolicyProviderError("unsupported policy cache schema")
        raw_entries = payload.get("entries")
        if not isinstance(raw_entries, list):
            raise PolicyProviderError("policy cache entries must be a list")
        entries: dict[str, Mapping[str, Any]] = {}
        for entry in raw_entries:
            if not isinstance(entry, dict):
                raise PolicyProviderError("policy cache entry must be an object")
            cache_key = str(entry.get("cache_key", ""))
            if not cache_key or cache_key in entries:
                raise PolicyProviderError("cache keys must be non-empty and unique")
            entries[cache_key] = entry
        self._entries = entries

    def _action_path(self, entry: Mapping[str, Any]) -> Path:
        raw_path = Path(str(entry.get("action_path", "")))
        if raw_path.is_absolute():
            raise PolicyProviderError("cached action_path must be relative to its manifest")
        base = self.manifest_path.parent
        resolved = (base / raw_path).resolve()
        try:
            resolved.relative_to(base)
        except ValueError as exc:
            raise PolicyProviderError("cached action_path escapes manifest directory") from exc
        return resolved

    @staticmethod
    def _match(entry: Mapping[str, Any], request: PolicyRequest, field_name: str) -> None:
        if entry.get(field_name) != getattr(request, field_name):
            raise PolicyProviderError(
                f"cached {field_name} mismatch for {request.cache_key!r}: "
                f"expected {getattr(request, field_name)!r}, got {entry.get(field_name)!r}"
            )

    def get_action(self, request: PolicyRequest) -> ActionChunk:
        try:
            entry = self._entries[request.cache_key]
        except KeyError as exc:
            raise PolicyProviderError(f"cache miss for {request.cache_key!r}") from exc
        for field_name in (
            "observation_hash",
            "checkpoint_id",
            "normalization_id",
            "action_space",
            "horizon",
            "action_dim",
        ):
            self._match(entry, request, field_name)

        action_path = self._action_path(entry)
        if not action_path.is_file():
            raise PolicyProviderError(f"cached action file is missing: {action_path}")
        expected_hash = str(entry.get("action_sha256", ""))
        actual_hash = sha256_file(action_path)
        if actual_hash != expected_hash:
            raise PolicyProviderError(
                f"cached action SHA256 mismatch: expected {expected_hash}, got {actual_hash}"
            )
        try:
            values = np.load(action_path, allow_pickle=False)
        except (OSError, ValueError) as exc:
            raise PolicyProviderError(f"cannot load cached action: {exc}") from exc
        try:
            return ActionChunk(
                values=values,
                horizon=request.horizon,
                action_dim=request.action_dim,
                action_space=request.action_space,
                normalization_id=request.normalization_id,
            )
        except ValueError as exc:
            raise PolicyProviderError(f"invalid cached action payload: {exc}") from exc
