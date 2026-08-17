"""Conservative closed-loop readiness decisions for C3G data sources."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from c3g.utils.hashing import sha256_file
from c3g.utils.logging import atomic_write_json


ROLLOUT_MODES = {"short_horizon_only", "closed_loop_terminal"}


def assess_closed_loop_readiness(
    *,
    cache_summary: Mapping[str, Any],
    external_policy_service_available: bool,
    arbitrary_branch_continuation_available: bool,
) -> dict[str, Any]:
    """Return a fail-closed rollout decision without contacting a provider.

    A terminal rollout needs both a trustworthy parent/action cache and a way
    to request fresh base-policy actions after an arbitrary branch. Original
    trajectory actions are deliberately not treated as branch continuation.
    """

    counts = cache_summary.get("status_counts", {})
    valid_candidates = int(counts.get("VALID", 0))
    trustworthy_cache_available = valid_candidates > 0
    closed_loop_terminal = bool(
        trustworthy_cache_available
        and external_policy_service_available
        and arbitrary_branch_continuation_available
    )
    rollout_mode = (
        "closed_loop_terminal" if closed_loop_terminal else "short_horizon_only"
    )
    blockers: list[str] = []
    if not trustworthy_cache_available:
        blockers.append("no_valid_same_parent_candidate_cache")
    if not external_policy_service_available:
        blockers.append("external_policy_service_unavailable")
    if not arbitrary_branch_continuation_available:
        blockers.append("arbitrary_branch_policy_continuation_unavailable")

    return {
        "schema_version": "c3g_closed_loop_readiness_v1",
        "development_only": True,
        "rollout_mode": rollout_mode,
        "closed_loop_terminal_status": "READY" if closed_loop_terminal else "BLOCKED",
        "short_horizon_factual_status": (
            "READY" if trustworthy_cache_available else "BLOCKED_NO_VALID_CACHE"
        ),
        "valid_candidate_rows": valid_candidates,
        "external_policy_service_available": bool(external_policy_service_available),
        "arbitrary_branch_continuation_available": bool(
            arbitrary_branch_continuation_available
        ),
        "original_trajectory_cache_used_as_branch_policy": False,
        "local_pi05_loaded": False,
        "terminal_oracle_authorized": closed_loop_terminal,
        "short_horizon_pilot_authorized": trustworthy_cache_available,
        "blockers": blockers,
    }


def write_closed_loop_readiness_report(
    *,
    cache_summary_path: Path | str,
    output_dir: Path | str,
    external_policy_service_available: bool = False,
    arbitrary_branch_continuation_available: bool = False,
) -> dict[str, Any]:
    summary_path = Path(cache_summary_path)
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    decision = assess_closed_loop_readiness(
        cache_summary=summary,
        external_policy_service_available=external_policy_service_available,
        arbitrary_branch_continuation_available=arbitrary_branch_continuation_available,
    )
    decision["cache_summary_path"] = str(summary_path.resolve())
    decision["cache_summary_sha256"] = sha256_file(summary_path)

    destination = Path(output_dir)
    atomic_write_json(destination / "closed_loop_readiness.json", decision)
    lines = [
        "# C3G Closed-Loop Readiness",
        "",
        f"- rollout_mode: `{decision['rollout_mode']}`",
        f"- closed_loop_terminal: `{decision['closed_loop_terminal_status']}`",
        f"- short_horizon_factual: `{decision['short_horizon_factual_status']}`",
        f"- valid candidate rows: `{decision['valid_candidate_rows']}`",
        "- original trajectory cache used as arbitrary branch policy: `false`",
        "- local pi0.5 loaded: `false`",
        "",
        "## Blockers",
        "",
    ]
    lines.extend(f"- `{blocker}`" for blocker in decision["blockers"])
    destination.mkdir(parents=True, exist_ok=True)
    temporary = destination / ".CLOSED_LOOP_READINESS.md.tmp"
    temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    temporary.replace(destination / "CLOSED_LOOP_READINESS.md")
    return decision
