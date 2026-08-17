#!/usr/bin/env python3
"""Independent family validator; does not import the F7/F6 runner or publisher."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f7_b_harm_collection_v1"
SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
PARENTS = (20, 13, 6, 24, 49, 35)
SLOTS = (0, 1, 2, 7)
FAMILY_SLUG = {
    "OBJECT_CENTRIC_GEOMETRY_K8": "oc",
    "WORLD_FRAME_GEOMETRY_K8": "world",
    "MAGNITUDE_MATCHED_BLIND_K8": "blind",
    "OLD_TEMPORAL_RESIDUAL_K8": "residual",
}


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def json_hash(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load(path: Path) -> Any:
    return json.loads(path.read_text())


def lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def self_hash(doc: dict[str, Any], field: str) -> bool:
    return json_hash({key: value for key, value in doc.items() if key != field}) == doc.get(field)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("family", choices=tuple(FAMILY_SLUG))
    args = parser.parse_args()
    family, slug = args.family, FAMILY_SLUG[args.family]
    destination = OUT / f"family_validation/{slug}_v1"
    if destination.exists():
        raise RuntimeError("versioned family validation already exists")
    mapping_rows = lines(OUT / "F7_B_HARM_CANDIDATE_MAPPING.jsonl")
    mapping = {
        (int(row["canonical_row"]), row["family_id"], int(row["candidate_index"])): row
        for row in mapping_rows
    }
    expected = {(parent, family, slot, repeat) for parent in PARENTS for slot in SLOTS for repeat in range(3)}
    summaries: list[dict[str, Any]] = []
    tree_rows: list[dict[str, Any]] = []
    duplicate_keys: list[tuple[int, str, int, int]] = []
    observed: set[tuple[int, str, int, int]] = set()
    for parent, _, slot, repeat in sorted(expected):
        directory = OUT / f"branches/{slug}/row-{parent:02d}/candidate-{slot:02d}/repeat-{repeat}"
        required = {"branch_summary.json", "step_rows.jsonl", "provider_rows.jsonl", "branch_manifest.json", "stdout.log", "stderr.log", "launcher.json"}
        if slot == 0:
            required.add("reuse_provenance.json")
        if not directory.is_dir() or not required.issubset({path.name for path in directory.iterdir()}):
            raise RuntimeError(f"missing branch files: {directory}")
        manifest = load(directory / "branch_manifest.json")
        if not self_hash(manifest, "manifest_sha256"):
            raise RuntimeError(f"manifest self-hash mismatch: {directory}")
        for name, expected_hash in manifest["files_sha256"].items():
            if file_hash(directory / name) != expected_hash:
                raise RuntimeError(f"branch file hash mismatch: {directory}/{name}")
        summary = load(directory / "branch_summary.json")
        key = (int(summary["canonical_row"]), summary["family_id"], int(summary["candidate_index"]), int(summary["repeat"]))
        if key in observed:
            duplicate_keys.append(key)
        observed.add(key)
        coordinate = mapping[(parent, family, slot)]
        if (
            key != (parent, family, slot, repeat)
            or summary["mapping_coordinate_sha256"] != coordinate["coordinate_sha256"]
            or summary["candidate_descriptor_sha256"] != json_hash(coordinate["descriptor"])
            or summary["parent_state_closure_sha256"] != coordinate["parent_state_closure_sha256"]
            or summary["parent_observation_sha256"] != coordinate["parent_observation_sha256"]
            or summary["service_identity_sha256"] != SERVICE
            or summary["service_identity_drift"]
            or summary["automatic_retry"]
            or summary["action_rejection"]
            or summary["infrastructure_failure"]
            or summary["post_terminal_env_step_count"]
            or summary["post_terminal_provider_request_count"]
        ):
            raise RuntimeError(f"branch provenance/guard mismatch: {directory}")
        launcher = load(directory / "launcher.json")
        if launcher["launcher_exit_code"] != 0 or not launcher["python_runner_complete"] or launcher["automatic_retry"]:
            raise RuntimeError(f"launcher mismatch: {directory}")
        if slot == 0:
            provenance = load(directory / "reuse_provenance.json")
            source = ROOT / provenance["source_directory"]
            if not summary["base_evidence_reused"] or summary["simulator_reset_count"] or summary["provider_request_count"] or not provenance["read_only"] or provenance["outcome_recomputed"]:
                raise RuntimeError(f"reuse semantics mismatch: {directory}")
            if any(file_hash(source / name) != expected_hash for name, expected_hash in provenance["source_files_sha256"].items()):
                raise RuntimeError(f"reuse source hash drift: {directory}")
        elif summary["base_evidence_reused"] or summary["simulator_reset_count"] != 1:
            raise RuntimeError(f"new branch semantics mismatch: {directory}")
        summaries.append(summary)
        tree_rows.append({
            "branch": directory.relative_to(ROOT).as_posix(),
            "manifest_file_sha256": file_hash(directory / "branch_manifest.json"),
            "manifest_self_sha256": manifest["manifest_sha256"],
        })
    extra = []
    family_root = OUT / f"branches/{slug}"
    for summary_path in family_root.rglob("branch_summary.json"):
        summary = load(summary_path)
        key = (int(summary["canonical_row"]), summary["family_id"], int(summary["candidate_index"]), int(summary["repeat"]))
        if key not in expected:
            extra.append(key)
    grouped: dict[tuple[int, int], list[bool]] = defaultdict(list)
    for row in summaries:
        grouped[(int(row["canonical_row"]), int(row["candidate_index"]))].append(bool(row["terminal_success"]))
    if len(grouped) != 24 or any(len(values) != 3 for values in grouped.values()):
        raise RuntimeError("pair inventory mismatch")
    success_counts = Counter(sum(values) for values in grouped.values())
    stable_success = sum(count == 3 for count in map(sum, grouped.values()))
    stable_failure = sum(count == 0 for count in map(sum, grouped.values()))
    unstable = 24 - stable_success - stable_failure
    completion_path = OUT / f"F7_B3_{slug.upper()}_COMPLETION.json"
    completion = load(completion_path)
    checks = {
        "completion_self_hash": self_hash(completion, "completion_sha256"),
        "formal_72": len(summaries) == 72,
        "reuse_18": sum(row["base_evidence_reused"] for row in summaries) == 18,
        "new_54": sum(not row["base_evidence_reused"] for row in summaries) == 54,
        "inventory_exact": observed == expected,
        "missing_zero": not (expected - observed),
        "duplicates_zero": not duplicate_keys,
        "extra_zero": not extra,
        "parents_exact": {row["canonical_row"] for row in summaries} == set(PARENTS),
        "slots_exact": {row["candidate_index"] for row in summaries} == set(SLOTS),
        "repeats_exact": {row["repeat"] for row in summaries} == {0, 1, 2},
        "service_identity_exact": {row["service_identity_sha256"] for row in summaries} == {SERVICE},
        "infrastructure_failure_zero": not any(row["infrastructure_failure"] for row in summaries),
        "action_rejection_zero": not any(row["action_rejection"] for row in summaries),
        "post_terminal_violation_zero": not any(row["post_terminal_env_step_count"] or row["post_terminal_provider_request_count"] for row in summaries),
        "automatic_retry_zero": not any(row["automatic_retry"] for row in summaries),
        "branch_rows_hash": file_hash(OUT / f"F7_B3_{slug.upper()}_BRANCH_ROWS.jsonl") == completion["branch_rows_sha256"],
        "pair_count_24": len(grouped) == 24,
    }
    if not all(checks.values()):
        raise RuntimeError(f"family validation failed closed: {[name for name, passed in checks.items() if not passed]}")
    tree_doc = {
        "schema_version": "c3g_f7_b3_family_tree_hash_v1",
        "family_id": family,
        "branch_count": 72,
        "branches": sorted(tree_rows, key=lambda row: row["branch"]),
    }
    tree_doc["tree_sha256"] = json_hash(tree_doc["branches"])
    validation = {
        "schema_version": "c3g_f7_b3_family_independent_validation_v1",
        "status": "PASS",
        "family_id": family,
        "checks_passed": len(checks),
        "checks_total": len(checks),
        "checks": checks,
        "formal_branch_count": 72,
        "reuse_branch_count": 18,
        "new_simulator_branch_count": 54,
        "terminal_success_branches": sum(row["terminal_success"] for row in summaries),
        "stable_candidate_pairs": stable_success + stable_failure,
        "stable_success_pairs": stable_success,
        "stable_failure_pairs": stable_failure,
        "unstable_candidate_pairs": unstable,
        "repeat_success_count_histogram": {str(key): success_counts[key] for key in range(4)},
        "infrastructure_failures": 0,
        "action_rejections": 0,
        "post_terminal_violations": 0,
        "tree_sha256": tree_doc["tree_sha256"],
    }
    validation["validation_sha256"] = json_hash(validation)
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{slug}_v1.", dir=destination.parent))
    try:
        validation_name = f"F7_B3_{slug.upper()}_INDEPENDENT_VALIDATION.json"
        (staging / validation_name).write_bytes(canonical(validation) + b"\n")
        (staging / f"F7_B3_{slug.upper()}_TREE_HASH.json").write_bytes(canonical(tree_doc) + b"\n")
        manifest = {
            "schema_version": "c3g_f7_b3_family_validation_manifest_v1",
            "status": "PASS",
            "files_sha256": {path.name: file_hash(path) for path in staging.iterdir() if path.is_file()},
        }
        manifest["manifest_sha256"] = json_hash(manifest)
        (staging / f"F7_B3_{slug.upper()}_VALIDATION_MANIFEST.json").write_bytes(canonical(manifest) + b"\n")
        os.replace(staging, destination)
    except Exception:
        import shutil
        shutil.rmtree(staging, ignore_errors=True)
        raise
    print(json.dumps({"status": "PASS", "family": family, "checks": f"{len(checks)}/{len(checks)}", "stable_pairs": stable_success + stable_failure, "unstable_pairs": unstable}, sort_keys=True))


if __name__ == "__main__":
    main()
