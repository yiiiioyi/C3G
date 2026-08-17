#!/usr/bin/env python3
"""Publish a versioned four-family discovery aggregate bundle."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
NAME = "c2_discovery_aggregate_v1"
FAMILIES = ("OBJECT_CENTRIC_GEOMETRY_K8", "WORLD_FRAME_GEOMETRY_K8", "MAGNITUDE_MATCHED_BLIND_K8", "OLD_TEMPORAL_RESIDUAL_K8")
FROZEN_SCHEMA = "c3g_f6_r2_stage_aggregate_v1"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def family_tree_hash(slug: str) -> str:
    root = OUT / f"branches/{slug}"
    rows = [{"path": path.relative_to(root).as_posix(), "sha256": digest(path)} for path in sorted(root.rglob("*")) if path.is_file()]
    return canonical(rows)


def validate_frozen_aggregate(
    aggregate: dict[str, Any], *, actual_tree_hashes: dict[str, str], expected_tree_hashes: dict[str, str],
) -> dict[str, dict[str, int | float]]:
    """Return strict family summaries or fail closed on any schema/inventory drift."""

    if aggregate.get("schema_version") != FROZEN_SCHEMA:
        raise ValueError("frozen aggregate schema version mismatch")
    if aggregate.get("families") != list(FAMILIES) or set(aggregate.get("family_metrics", {})) != set(FAMILIES):
        raise ValueError("four-family inventory mismatch")
    if aggregate.get("formal_branch_rows") != 576 or len(aggregate.get("pair_rows", [])) != 192:
        raise ValueError("formal branch/pair inventory mismatch")
    if actual_tree_hashes != expected_tree_hashes or set(actual_tree_hashes) != set(FAMILIES):
        raise ValueError("frozen family tree hash mismatch")
    summaries: dict[str, dict[str, int | float]] = {}
    for family in FAMILIES:
        metrics = aggregate["family_metrics"][family]
        if "terminal_successes" in metrics or "terminal_success_branches" not in metrics:
            raise ValueError("frozen terminal-success field mismatch")
        required = ("stable_successful_pairs", "stable_rescue_geometries", "terminal_success_branches", "opportunity_at_8")
        if any(key not in metrics for key in required):
            raise ValueError("required frozen family metric missing")
        summaries[family] = {key: metrics[key] for key in required}
    return summaries


def supplemental_comparisons(aggregate: dict[str, Any]) -> dict[str, Any]:
    pairs = aggregate["pair_rows"]
    success = {family: {(row["canonical_row"], row["candidate_index"]) for row in pairs if row["family_id"] == family and row["stable_success"]} for family in FAMILIES}
    per_parent = {family: {str(parent): sum(row == parent for row, _candidate in values) for parent in (31, 26, 9, 19, 18, 28)} for family, values in success.items()}
    memberships: dict[str, list[list[int]]] = {}
    for parent in (31, 26, 9, 19, 18, 28):
        for candidate in range(8):
            members = [family for family in FAMILIES if (parent, candidate) in success[family]]
            memberships.setdefault("|".join(members) if members else "NONE", []).append([parent, candidate])
    parent_comparisons = {}
    for name, comparison in aggregate["paired_comparisons"].items():
        first, second = comparison["first_family"], comparison["second_family"]
        parent_comparisons[name] = {
            str(parent): {
                "first_wins": sum((parent, candidate) in success[first] and (parent, candidate) not in success[second] for candidate in range(8)),
                "first_losses": sum((parent, candidate) in success[second] and (parent, candidate) not in success[first] for candidate in range(8)),
                "ties": sum(((parent, candidate) in success[first]) == ((parent, candidate) in success[second]) for candidate in range(8)),
            }
            for parent in (31, 26, 9, 19, 18, 28)
        }
    return {"stable_successful_pairs_by_parent": per_parent, "four_family_overlap_by_membership": memberships, "parent_pairwise_wins_losses_ties": parent_comparisons}


def main() -> None:
    final, temporary = OUT / NAME, OUT / f".{NAME}.tmp"
    if final.exists() or temporary.exists(): raise RuntimeError("aggregate publication path must be fresh")
    aggregate = json.loads((OUT / "discovery_aggregate.json").read_text())
    residual = json.loads((OUT / "c2_old_residual_independent_validation_v1/F6_R2_C2_OLD_RESIDUAL_INDEPENDENT_VALIDATION.json").read_text())
    failure_lock = json.loads((OUT / "c2_discovery_aggregate_publication_failure_lock_v1/F6_R2_C2_DISCOVERY_AGGREGATE_PUBLICATION_FAILURE_LOCK.json").read_text())
    slugs = {FAMILIES[0]: "oc", FAMILIES[1]: "world", FAMILIES[2]: "blind", FAMILIES[3]: "residual"}
    actual_trees = {family: family_tree_hash(slug) for family, slug in slugs.items()}
    family_summaries = validate_frozen_aggregate(aggregate, actual_tree_hashes=actual_trees, expected_tree_hashes=failure_lock["frozen_inputs"]["family_tree_sha256"])
    expected_metrics = {FAMILIES[0]: (24, 6, 72), FAMILIES[1]: (25, 6, 75), FAMILIES[2]: (10, 4, 30), FAMILIES[3]: (0, 0, 0)}
    checks = {
        "aggregate_self_hash_exact": aggregate["aggregate_sha256"] == canonical({key: value for key, value in aggregate.items() if key != "aggregate_sha256"}),
        "four_families_exact": aggregate["families"] == list(FAMILIES) and aggregate["formal_branch_rows"] == 576,
        "residual_independent_validation_pass": residual["status"] == "F6_R2_C2_OLD_RESIDUAL_INDEPENDENT_VALIDATION_PASS",
        "preexisting_metrics_immutable": all((summary["stable_successful_pairs"], summary["stable_rescue_geometries"], summary["terminal_success_branches"]) == expected_metrics[family] for family, summary in family_summaries.items()),
        "frozen_schema_and_trees_exact": aggregate["schema_version"] == FROZEN_SCHEMA and actual_trees == failure_lock["frozen_inputs"]["family_tree_sha256"],
        "failure_archive_immutable": digest(OUT / "F6_R2_C2_DISCOVERY_AGGREGATE_PUBLICATION_FAILURE.json") == failure_lock["failure"]["failure_record_sha256"],
        "no_later_execution": not (OUT / "d_calibration_branch_rows.jsonl").exists() and not (OUT / "branches/locked").exists(),
    }
    if not all(checks.values()): raise RuntimeError(f"aggregate publication checks failed: {checks}")
    revision = json.loads((OUT / "c2_outcome_blind_protocol_revision_recovery_attempt_2/F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION_RECOVERY_ATTEMPT_2.json").read_text())
    document = {"schema_version": "c3g_f6_r2_c2_discovery_aggregate_publication_v1", "status": "F6_R2_C2_DISCOVERY_AGGREGATE_COMPLETE_ROUTE_PENDING_INDEPENDENT_VALIDATION", "created_at_utc": datetime.now(timezone.utc).isoformat(), "checks": checks, "source_aggregate_sha256": digest(OUT / "discovery_aggregate.json"), "frozen_family_summaries": family_summaries, "supplemental_comparisons": supplemental_comparisons(aggregate), "frozen_route_predicates": revision["discovery_gate"], "claim_boundary": revision["claim_boundary"]["c2_discovery_only"], "aggregate": aggregate, "route_selected": None, "automatic_retry": False}
    document["publication_sha256"] = canonical(document)
    temporary.mkdir(parents=True)
    (temporary / "F6_R2_C2_DISCOVERY_AGGREGATE.json").write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
    metrics = aggregate["family_metrics"]
    lines = ["# F6-R2-C2 Discovery aggregate", "", "Route remains pending independent validation.", ""] + [f"- {family}: stable pairs={metrics[family]['stable_successful_pairs']}/48, rescue={metrics[family]['stable_rescue_geometries']}/6, terminal={metrics[family]['terminal_success_branches']}/144, Opportunity@8={metrics[family]['opportunity_at_8']}" for family in FAMILIES]
    (temporary / "F6_R2_C2_DISCOVERY_REPORT.md").write_text("\n".join(lines) + "\n")
    files = {path.name: digest(path) for path in sorted(temporary.iterdir())}
    manifest = {"schema_version": "c3g_f6_r2_c2_discovery_manifest_v1", "status": document["status"], "files_sha256": files}
    manifest["manifest_sha256"] = canonical(manifest)
    (temporary / "F6_R2_C2_DISCOVERY_MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    temporary.replace(final)
    print(document["status"], "5/5")


if __name__ == "__main__": main()
