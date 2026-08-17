"""Offline-only F7-A freeze and F7-B label-feasibility preflight.

This module only reads already-published evidence and writes protocol artifacts.  It
contains no simulator, provider, environment, calibration, critic, or selector entry
point.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


ROUTE_STATUS = "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE"
FINAL_STATUS = "F7_B_HARM_COLLECTION_AUTHORIZED_NOT_RUN"
FAMILIES = (
    "OBJECT_CENTRIC_GEOMETRY_K8",
    "WORLD_FRAME_GEOMETRY_K8",
    "MAGNITUDE_MATCHED_BLIND_K8",
    "OLD_TEMPORAL_RESIDUAL_K8",
)
K4 = (0, 1, 2, 7)
FAILURE_PARENT_ORDER = (31, 26, 9, 19, 18, 28)
FEATURES = (
    "source_target_xy_distance_m",
    "initial_eef_to_bowl_distance_m",
    "minimum_workspace_margin_m",
)
BIN_RANK = {"FAR_GEOMETRY": 0, "MID_GEOMETRY": 1, "NEAR_GEOMETRY": 2}


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_value(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(payload).hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text())


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def relative(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def file_lock(root: Path, path: Path) -> dict[str, Any]:
    return {"path": relative(root, path), "bytes": path.stat().st_size, "sha256": sha256_file(path)}


def tree_lock(root: Path, directory: Path) -> dict[str, Any]:
    files = [file_lock(root, p) for p in sorted(directory.rglob("*")) if p.is_file()]
    return {
        "path": relative(root, directory),
        "file_count": len(files),
        "files": files,
        "tree_sha256": sha256_value(files),
    }


def verify_self_hash(document: dict[str, Any], field: str) -> None:
    expected = document[field]
    copy = dict(document)
    del copy[field]
    if sha256_value(copy) != expected:
        raise RuntimeError(f"self hash mismatch: {field}")


def stable_success_parent_selection(
    geometry_rows: list[dict[str, Any]],
    success_inventory: dict[str, Any],
    failure_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    geometry = {row["canonical_row"]: row for row in geometry_rows}
    eligible = {
        row["canonical_row"]: row
        for row in success_inventory["rows"]
        if row["split"] == "discovery" and row["status"] == "STABLE_SUCCESS_3_OF_3"
    }
    if len(eligible) != 13:
        raise RuntimeError(f"expected 13 discovery stable-success geometries, got {len(eligible)}")
    minima = {key: min(row[key] for row in geometry_rows) for key in FEATURES}
    maxima = {key: max(row[key] for row in geometry_rows) for key in FEATURES}
    remaining = dict(eligible)
    selected: list[dict[str, Any]] = []
    for failure in failure_rows:
        source = geometry[failure["canonical_row"]]

        def cost(item: tuple[int, dict[str, Any]]) -> tuple[Any, ...]:
            row_id, inventory = item
            candidate = geometry[row_id]
            squared = sum(
                ((source[key] - candidate[key]) / (maxima[key] - minima[key])) ** 2
                for key in FEATURES
            )
            return (
                abs(BIN_RANK[failure["geometry_bin"]] - BIN_RANK[inventory["geometry_bin"]]),
                round(squared, 15),
                inventory["geometry_fingerprint"],
                row_id,
            )

        ranked = sorted(remaining.items(), key=cost)
        row_id, inventory = ranked[0]
        match_cost = cost(ranked[0])
        selected.append(
            {
                "selection_rank": len(selected),
                "matched_failure_parent_row": failure["canonical_row"],
                "canonical_row": row_id,
                "geometry_bin": inventory["geometry_bin"],
                "geometry_fingerprint": inventory["geometry_fingerprint"],
                "base_status_authority": "STABLE_SUCCESS_3_OF_3",
                "match_cost": {
                    "ordinal_bin_distance": match_cost[0],
                    "normalized_geometry_squared_distance": match_cost[1],
                },
                "tie_break": [inventory["geometry_fingerprint"], row_id],
                "candidate_outcome_fields_read": 0,
            }
        )
        del remaining[row_id]
    rule = {
        "name": "GREEDY_WITHOUT_REPLACEMENT_OUTCOME_BLIND_GEOMETRY_MATCH_V1",
        "eligible_pool": "F6-R1 discovery rows already frozen as STABLE_SUCCESS_3_OF_3",
        "failure_parent_order": list(FAILURE_PARENT_ORDER),
        "feature_order": list(FEATURES),
        "normalization": "MIN_MAX_OVER_ALL_50_FROZEN_GEOMETRY_ROWS",
        "lexicographic_cost": [
            "absolute ordinal geometry-bin distance",
            "sum squared normalized feature distance rounded to 15 decimals",
            "geometry_fingerprint",
            "canonical_row",
        ],
        "selection_without_replacement": True,
        "candidate_outcome_fields_read": 0,
        "base_outcome_use_boundary": "Only the previously frozen stable-success class defines eligibility.",
        "feature_minima": minima,
        "feature_maxima": maxima,
    }
    return selected, rule


def audit_existing_labels(rows_by_family: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    pair_rows: dict[tuple[int, str, int], list[dict[str, Any]]] = defaultdict(list)
    for family, rows in rows_by_family.items():
        if len(rows) != 144:
            raise RuntimeError(f"{family}: expected 144 rows, got {len(rows)}")
        for row in rows:
            if row["family_id"] != family or row["split"] != "discovery":
                raise RuntimeError(f"{family}: family/split mismatch")
            if row["post_terminal_env_step_count"] != 0 or row["post_terminal_provider_request_count"] != 0:
                raise RuntimeError(f"{family}: post-terminal activity")
            if row["service_identity_drift"] or row["automatic_retry"]:
                raise RuntimeError(f"{family}: drift or retry")
            pair_rows[(row["canonical_row"], family, row["candidate_index"])].append(row)
    if len(pair_rows) != 192:
        raise RuntimeError(f"expected 192 discovery pairs, got {len(pair_rows)}")
    base: dict[tuple[int, str], bool] = {}
    outcomes: dict[tuple[int, str, int], bool] = {}
    for key, repeats in pair_rows.items():
        repeat_ids = sorted(row["repeat"] for row in repeats)
        values = {bool(row["terminal_success"]) for row in repeats}
        if repeat_ids != [0, 1, 2] or len(values) != 1:
            raise RuntimeError(f"unstable or incomplete pair {key}")
        outcomes[key] = values.pop()
        if key[2] == 0:
            base[(key[0], key[1])] = outcomes[key]
    labels: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    by_family: dict[str, Counter[str]] = {family: Counter() for family in FAMILIES}
    for key in sorted(outcomes):
        row_id, family, candidate_index = key
        b, c = base[(row_id, family)], outcomes[key]
        label = (
            "SAME_SUCCESS" if b and c else "HARM" if b else "RESCUE" if c else "SAME_FAILURE"
        )
        counts[label] += 1
        by_family[family][label] += 1
        labels.append(
            {
                "canonical_row": row_id,
                "family_id": family,
                "candidate_index": candidate_index,
                "repeat_count": 3,
                "base_stable_success": b,
                "candidate_stable_success": c,
                "label": label,
            }
        )
    if any(base.values()):
        raise RuntimeError("existing Base-failure inventory contains a Base success")
    return {
        "pair_count": 192,
        "raw_branch_count": 576,
        "all_pairs_stable_3_of_3": True,
        "label_counts": {name: counts.get(name, 0) for name in ("RESCUE", "HARM", "SAME_SUCCESS", "SAME_FAILURE", "UNSTABLE")},
        "family_label_counts": {
            family: {name: by_family[family].get(name, 0) for name in ("RESCUE", "HARM", "SAME_SUCCESS", "SAME_FAILURE", "UNSTABLE")}
            for family in FAMILIES
        },
        "pair_labels": labels,
    }


def build(root: Path, destination: Path) -> dict[str, Any]:
    root = root.resolve()
    f6r1 = root / "outputs/f6_r1_task5_geometry_expansion"
    f6r2 = root / "outputs/f6_r2_task5_geometry_generalization"
    route_path = f6r2 / "F6_R2_C2_DISCOVERY_ROUTE.json"
    route = read_json(route_path)
    verify_self_hash(route, "route_sha256")
    if route["status"] != ROUTE_STATUS or route["discovery_independent_validation"] != "PASS":
        raise RuntimeError("authoritative F6-R2 route is not frozen PASS")
    if route["calibration"] != "AUTHORIZED_NOT_RUN_REQUIRES_SEPARATE_TASK" or route["locked_geometry"] != "NOT_AUTHORIZED":
        raise RuntimeError("Calibration/Locked state drift")

    aggregate_path = f6r2 / "c2_discovery_aggregate_v1/F6_R2_C2_DISCOVERY_AGGREGATE.json"
    validation_path = f6r2 / "c2_discovery_independent_validation_v1/F6_R2_C2_DISCOVERY_INDEPENDENT_VALIDATION.json"
    audit_path = f6r2 / "c2_discovery_post_publication_audit_v1/F6_R2_C2_DISCOVERY_POST_PUBLICATION_AUDIT.json"
    validation = read_json(validation_path)
    audit = read_json(audit_path)
    if not str(validation.get("status", "")).endswith("_PASS") or not str(audit.get("status", "")).endswith("_PASS"):
        raise RuntimeError("F6-R2 independent validation/audit not PASS")

    family_files = {
        "OBJECT_CENTRIC_GEOMETRY_K8": f6r2 / "c1_oc_branch_rows.jsonl",
        "WORLD_FRAME_GEOMETRY_K8": f6r2 / "c2_world_branch_rows.jsonl",
        "MAGNITUDE_MATCHED_BLIND_K8": f6r2 / "c1_blind_branch_rows.jsonl",
        "OLD_TEMPORAL_RESIDUAL_K8": f6r2 / "c2_residual_branch_rows.jsonl",
    }
    rows_by_family = {family: read_jsonl(path) for family, path in family_files.items()}
    label_audit = audit_existing_labels(rows_by_family)

    parent_inventory_path = f6r2 / "selected_parent_inventory.json"
    inventory = read_json(parent_inventory_path)
    failure_rows = [row for row in inventory["rows"] if row["split"] == "discovery"]
    if tuple(row["canonical_row"] for row in failure_rows) != FAILURE_PARENT_ORDER:
        raise RuntimeError("Base-failure parent inventory/order mismatch")

    geometry_path = f6r1 / "geometry_fingerprint_rows.jsonl"
    success_path = f6r1 / "stable_success_geometry_inventory.json"
    geometry_rows = read_jsonl(geometry_path)
    success_inventory = read_json(success_path)
    success_parents, matching_rule = stable_success_parent_selection(geometry_rows, success_inventory, failure_rows)
    base_rows = read_jsonl(f6r1 / "base_screen_branch_rows.jsonl")
    base_lookup = {(row["canonical_row"], row["repeat_index"]): row for row in base_rows}
    for selected in success_parents:
        row_id = selected["canonical_row"]
        repeats = [base_lookup[(row_id, repeat)] for repeat in range(3)]
        if not all(row["terminal_success"] and row["split"] == "discovery" for row in repeats):
            raise RuntimeError(f"selected Base-success evidence mismatch at row {row_id}")
        boundary_files = [f6r1 / f"base_branches/row-{row_id:02d}/repeat-{repeat}/decision_boundaries.jsonl" for repeat in range(3)]
        boundaries = [read_jsonl(path)[0] for path in boundary_files]
        if any(b["decision_index"] != 0 or b["environment_timestep"] != 10 or b["remaining_horizon"] != 390 for b in boundaries):
            raise RuntimeError(f"invalid continuation boundary row {row_id}")
        if len({b["state_closure_hash"] for b in boundaries}) != 1 or len({b["observation_hash"] for b in boundaries}) != 1:
            raise RuntimeError(f"non-identical repeated boundary row {row_id}")
        selected["parent_snapshot"] = {
            "decision_index": 0,
            "environment_timestep": 10,
            "remaining_horizon": 390,
            "state_closure_sha256": boundaries[0]["state_closure_hash"],
            "observation_sha256": boundaries[0]["observation_hash"],
            "repeat_boundary_files": [file_lock(root, path) for path in boundary_files],
        }

    mapping_path = f6r2 / "candidate_family_mapping.jsonl"
    mapping = read_jsonl(mapping_path)
    if len(mapping) != 288 or len({row["coordinate_id"] for row in mapping}) != 288:
        raise RuntimeError("candidate mapping is not exactly 288 unique coordinates")
    discovery_mapping = [row for row in mapping if row["split"] == "discovery"]
    if len(discovery_mapping) != 192:
        raise RuntimeError("candidate mapping discovery count mismatch")
    k4_examples: dict[str, list[dict[str, Any]]] = {}
    for family in FAMILIES:
        examples = [row for row in discovery_mapping if row["family_id"] == family and row["canonical_row"] == 31 and row["candidate_index"] in K4]
        if [row["candidate_index"] for row in examples] != list(K4):
            raise RuntimeError(f"K4 slot inventory mismatch for {family}")
        k4_examples[family] = [
            {"candidate_index": row["candidate_index"], "coordinate_sha256": row["coordinate_sha256"], "descriptor_sha256": sha256_value(row["descriptor"])}
            for row in examples
        ]

    bank_dir = root / "outputs/f4_a1c_sparse_object_centric_skill_bank"
    source_paths = [
        root / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json",
        mapping_path,
        f6r2 / "F6_R2_PROTOCOL.json",
        root / "protocols/F3_TEMPORAL_RESIDUAL_PROTOCOL.json",
    ]
    source_locks = [file_lock(root, path) for path in source_paths if path.exists()]

    claim_boundary = route["claim_boundary"]
    freeze = {
        "schema_version": "c3g_f7_a_generator_v1_freeze_v1",
        "status": "F7_A_GENERATOR_V1_PERMANENTLY_FROZEN",
        "f6_r2_formal_route": ROUTE_STATUS,
        "claim_boundary": claim_boundary,
        "discovery_raw_evidence": {
            "formal_branch_count": 576,
            "pair_count": 192,
            "family_branch_counts": {family: len(rows_by_family[family]) for family in FAMILIES},
            "files": [file_lock(root, family_files[family]) for family in FAMILIES],
            "aggregate": file_lock(root, aggregate_path),
            "independent_validation": file_lock(root, validation_path),
            "post_publication_audit": file_lock(root, audit_path),
        },
        "generator_v1": {
            "families": list(FAMILIES),
            "candidate_mapping": file_lock(root, mapping_path),
            "mapping_coordinates": 288,
            "discovery_coordinates": 192,
            "source_authorities": source_locks,
            "anchor_bank_snapshot": tree_lock(root, bank_dir),
            "mutation_permitted": False,
        },
        "base_failure_parents": failure_rows,
        "base_success_parents": success_parents,
        "base_success_selection_rule": matching_rule,
        "k4_freeze": {
            "selected_candidate_indices": list(K4),
            "rule": "Select slot 0 Base anchor, slots 1 and 2 complementary first two non-Base generator modes, and slot 7 frozen composite/endpoint mode; apply identically to every family before reading any candidate outcome.",
            "candidate_outcome_fields_read": 0,
            "family_examples_at_failure_parent_row_31": k4_examples,
        },
        "stage_boundaries": {
            "calibration": "AUTHORIZED_BUT_INTENTIONALLY_NOT_RUN_IN_F7_PREFLIGHT",
            "locked_geometry": "NOT_RUN_NOT_AUTHORIZED",
            "simulator_rollouts": 0,
            "provider_requests": 0,
            "critic": "NOT_RUN",
            "selector": "NOT_RUN",
            "visual_model": "NOT_RUN",
            "v2_generator": "NOT_RUN",
            "anchor_bank_mutations": 0,
            "tuning": "NOT_RUN",
        },
    }

    label_protocol = {
        "schema_version": "c3g_f7_b_counterfactual_pair_label_protocol_v1",
        "status": "FROZEN_NOT_EXECUTED_ON_BASE_SUCCESS_CANDIDATES",
        "unit": "(parent, family, candidate_index) pair with exactly three repeats",
        "stability": "A side is stable iff all three registered repeats exist and terminal_success is identical; otherwise label UNSTABLE.",
        "precedence": ["UNSTABLE", "RESCUE", "HARM", "SAME_SUCCESS", "SAME_FAILURE"],
        "truth_table": [
            {"base": "FAIL", "candidate": "SUCCESS", "label": "RESCUE"},
            {"base": "SUCCESS", "candidate": "FAIL", "label": "HARM"},
            {"base": "SUCCESS", "candidate": "SUCCESS", "label": "SAME_SUCCESS"},
            {"base": "FAIL", "candidate": "FAIL", "label": "SAME_FAILURE"},
            {"base": "UNSTABLE", "candidate": "ANY", "label": "UNSTABLE"},
            {"base": "ANY", "candidate": "UNSTABLE", "label": "UNSTABLE"},
        ],
        "candidate_zero_semantics": "Registered separately per family as the identical frozen Base continuation and eligible only for evidence reuse.",
        "existing_base_failure_audit": label_audit,
        "claim_boundary": "Existing labels establish Rescue/Same-failure inventory only. Harm/Same-success feasibility and learnability remain unknown until separately authorized collection and audit.",
    }

    future_root = "outputs/f7_b_harm_collection_v1"
    workload = {
        "schema_version": "c3g_f7_b_harm_collection_workload_v1",
        "status": FINAL_STATUS,
        "base_success_parent_count": 6,
        "families": 4,
        "candidate_slots_per_family": 4,
        "candidate_indices": list(K4),
        "repeats": 3,
        "formal_branch_count": 288,
        "reuse_branch_registrations": 72,
        "new_simulator_branches": 216,
        "derivation": {
            "formal": "6 parents * 4 families * 4 candidates * 3 repeats = 288",
            "reuse": "6 parents * 4 families * candidate-0 * 3 repeats = 72",
            "new": "6 parents * 4 families * 3 non-Base candidates * 3 repeats = 216",
        },
        "planned_paths": {
            "root": future_root,
            "mapping": f"{future_root}/F7_B_HARM_CANDIDATE_MAPPING.jsonl",
            "branches": f"{future_root}/branches/<family>/row-<canonical_row>/candidate-<00|01|02|07>/repeat-<0|1|2>",
            "branch_rows": f"{future_root}/F7_B_HARM_BRANCH_ROWS.jsonl",
            "completion": f"{future_root}/F7_B_HARM_COMPLETION.json",
            "aggregate": f"{future_root}/F7_B_LABEL_FEASIBILITY_AGGREGATE.json",
            "independent_validation": f"{future_root}/independent_validation_v1/F7_B_LABEL_FEASIBILITY_INDEPENDENT_VALIDATION.json",
            "route": f"{future_root}/F7_B_LABEL_FEASIBILITY_ROUTE.json",
        },
        "t0_conditions": [
            "F7-A freeze, this label protocol, success-parent inventory, K4 indices, Generator V1 authorities, Bank tree, and all upstream SHA256 identities match exactly.",
            "All six Base-success parents retain 3/3 success and identical decision-0/timestep-10/horizon-390 snapshots.",
            "A fresh outcome-blind 6x4x4 mapping is atomically published before any candidate outcome exists; selected indices and all numerical generator settings are unchanged.",
            "The planned output root is absent; exact workload is 288 formal = 72 registered reuse + 216 new, with no automatic retry.",
            "Calibration, Locked, Critic, Selector, visual model, V2 Generator, tuning, and Bank mutation remain zero/not run.",
            "Independent validator is versioned, does not import the collector/builder, recomputes all hashes, inventories, selection, mapping, labels, counts, and route gates from raw frozen sources.",
            "Any mismatch fails closed before reset/provider request; post-publication audit must rehash the immutable package and assert zero forbidden execution.",
        ],
        "current_execution": {"simulator_rollouts": 0, "provider_requests": 0, "new_branches": 0, "base_reuse_registrations": 0},
    }

    package = {
        "F7_A_GENERATOR_V1_FREEZE.json": freeze,
        "F7_B_COUNTERFACTUAL_LABEL_PROTOCOL.json": label_protocol,
        "F7_B_HARM_WORKLOAD.json": workload,
    }
    for doc in package.values():
        doc["document_sha256"] = sha256_value(doc)

    if destination.exists():
        raise RuntimeError(f"destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{destination.name}.", dir=destination.parent))
    try:
        for name, doc in package.items():
            (staging / name).write_bytes(canonical_bytes(doc))
        manifest = {
            "schema_version": "c3g_f7_generator_v1_label_preflight_manifest_v1",
            "status": "PREFLIGHT_PACKAGE_PUBLISHED_PENDING_INDEPENDENT_VALIDATION",
            "files": [file_lock(root, path) if False else {"name": path.name, "bytes": path.stat().st_size, "sha256": sha256_file(path)} for path in sorted(staging.iterdir())],
            "forbidden_execution_counts": {"simulator_rollouts": 0, "provider_requests": 0, "calibration": 0, "locked": 0, "critic": 0, "selector": 0, "bank_mutations": 0},
        }
        manifest["manifest_sha256"] = sha256_value(manifest)
        (staging / "F7_PREFLIGHT_MANIFEST.json").write_bytes(canonical_bytes(manifest))
        os.replace(staging, destination)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return {"status": "PREFLIGHT_PACKAGE_PUBLISHED_PENDING_INDEPENDENT_VALIDATION", "destination": str(destination), "selected_success_rows": [x["canonical_row"] for x in success_parents], "label_counts": label_audit["label_counts"], "workload": {"formal": 288, "reuse": 72, "new": 216}}
