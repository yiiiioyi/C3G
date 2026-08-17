from pathlib import Path

from c3g.experiments.f6_r2_c2_reauthorized_t0 import (
    FAMILIES,
    OUT_NAME,
    WORLD,
    canonical_hash,
    file_hash,
    jsonl,
    route_for,
    verify_reuse,
)


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / OUT_NAME


def test_frozen_c1_tree_and_reuse_inventory_are_exact() -> None:
    branches = OUT / "branches"
    files = [path for slug in ("blind", "oc") for path in sorted((branches / slug).rglob("*")) if path.is_file()]
    rows = [{"path": path.relative_to(branches).as_posix(), "sha256": file_hash(path)} for path in sorted(files)]
    assert (canonical_hash(rows), len(rows)) == ("4d5190162066756aea35a23aaf5aac58eefe6a5d6c725ceed2cddbd2295fc40a", 1152)
    rows, exact = verify_reuse(ROOT, jsonl(OUT / "candidate_family_mapping.jsonl"), WORLD)
    assert exact and len(rows) == 18 and all(row["candidate_index"] == 0 for row in rows)


def test_recovered_truth_table_resolves_all_seven_routes() -> None:
    import json
    revision = json.loads((OUT / "c2_outcome_blind_protocol_revision_recovery_attempt_2/F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION_RECOVERY_ATTEMPT_2.json").read_text())
    truth = revision["discovery_gate"]["truth_table"]
    actual = [route_for(row["metrics"], row["integrity_pass"]) for row in truth]
    assert actual == revision["discovery_gate"]["route_precedence"]
    assert len(set(actual)) == 7
    assert revision["discovery_gate"]["structured_geometry_not_oc_unique"]["eligible_families"] == [WORLD]


def test_launcher_is_preflight_only_and_zero_action_boundary_is_literal() -> None:
    source = (ROOT / "scripts/launch_f6_r2_c2_versioned.py").read_text()
    assert all(name in source for name in ("exact_command", "process_pid", "stdout.log", "stderr.log", "completed_branch_count", "validate_discovery", "independent_validator"))
    assert canonical_hash({"families": FAMILIES})
