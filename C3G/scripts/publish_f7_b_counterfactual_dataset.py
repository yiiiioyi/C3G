#!/usr/bin/env python3
"""Publish the pair-level F7 counterfactual label dataset from frozen raw evidence."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
HARM = ROOT / "outputs/f7_b_harm_collection_v1"
DEST = HARM / "counterfactual_dataset_v1"
FAILURE_PARENTS = (31, 26, 9, 19, 18, 28)
SUCCESS_PARENTS = (20, 13, 6, 24, 49, 35)
FAMILIES = (
    "OBJECT_CENTRIC_GEOMETRY_K8",
    "WORLD_FRAME_GEOMETRY_K8",
    "MAGNITUDE_MATCHED_BLIND_K8",
    "OLD_TEMPORAL_RESIDUAL_K8",
)
SLUG = dict(zip(FAMILIES, ("oc", "world", "blind", "residual")))
FAILURE_FILES = {
    FAMILIES[0]: "c1_oc_branch_rows.jsonl",
    FAMILIES[1]: "c2_world_branch_rows.jsonl",
    FAMILIES[2]: "c1_blind_branch_rows.jsonl",
    FAMILIES[3]: "c2_residual_branch_rows.jsonl",
}


def canon(value: Any) -> bytes: return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
def jhash(value: Any) -> str: return hashlib.sha256(canon(value)).hexdigest()
def fhash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""): digest.update(chunk)
    return digest.hexdigest()
def load(path: Path) -> Any: return json.loads(path.read_text())
def lines(path: Path) -> list[dict[str, Any]]: return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
def self_hash(doc: dict[str, Any], field: str) -> bool: return jhash({key: value for key, value in doc.items() if key != field}) == doc[field]


def label_pair(base: list[bool], candidate: list[bool]) -> str:
    if len(base) != 3 or len(candidate) != 3 or sum(base) not in (0, 3) or sum(candidate) not in (0, 3): return "UNSTABLE"
    if sum(base) == 0 and sum(candidate) == 3: return "STABLE_RESCUE"
    if sum(base) == 0 and sum(candidate) == 0: return "STABLE_SAME_FAILURE"
    if sum(base) == 3 and sum(candidate) == 0: return "STABLE_HARM"
    return "STABLE_SAME_SUCCESS"


def distributions(rows: list[dict[str, Any]], key: str) -> dict[str, dict[str, int]]:
    result: dict[str, Counter[str]] = defaultdict(Counter)
    for row in rows: result[str(row[key])][row["label"]] += 1
    names = ("STABLE_RESCUE", "STABLE_HARM", "STABLE_SAME_SUCCESS", "STABLE_SAME_FAILURE", "UNSTABLE")
    return {group: {name: counts[name] for name in names} for group, counts in sorted(result.items())}


def main() -> None:
    if DEST.exists(): raise RuntimeError("versioned dataset destination exists")
    route = load(HARM / "F7_B3_ROUTE.json")
    if route["status"] != "F7_B_INFRASTRUCTURE_BLOCKED": raise RuntimeError("attempt-1 route history drift")
    for family in FAMILIES:
        slug = SLUG[family]
        completion = load(HARM / f"F7_B3_{slug.upper()}_COMPLETION.json")
        validation = load(HARM / f"family_validation/{slug}_v1/F7_B3_{slug.upper()}_INDEPENDENT_VALIDATION.json")
        if completion["formal_branch_count"] != 72 or validation["status"] != "PASS": raise RuntimeError(f"family incomplete: {family}")

    dataset: list[dict[str, Any]] = []
    f6 = ROOT / "outputs/f6_r2_task5_geometry_generalization"
    for family in FAMILIES:
        source_path = f6 / FAILURE_FILES[family]
        branch_rows = lines(source_path)
        grouped: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
        for row in branch_rows: grouped[(int(row["canonical_row"]), int(row["candidate_index"]))].append(row)
        for parent in FAILURE_PARENTS:
            base_rows = sorted(grouped[(parent, 0)], key=lambda row: row["repeat"])
            base = [bool(row["terminal_success"]) for row in base_rows]
            for candidate in range(8):
                candidates = sorted(grouped[(parent, candidate)], key=lambda row: row["repeat"])
                outcomes = [bool(row["terminal_success"]) for row in candidates]
                dataset.append({
                    "pair_id": f"failure-row-{parent:02d}-{SLUG[family]}-candidate-{candidate:02d}",
                    "base_side": "BASE_FAILURE",
                    "canonical_row": parent,
                    "family_id": family,
                    "candidate_index": candidate,
                    "sample_unit": "PARENT_FAMILY_CANDIDATE_PAIR",
                    "repeat_count": 3,
                    "base_repeat_outcomes": base,
                    "candidate_repeat_outcomes": outcomes,
                    "candidate_success_count": sum(outcomes),
                    "label": label_pair(base, outcomes),
                    "stable": label_pair(base, outcomes) != "UNSTABLE",
                    "raw_evidence": {"path": source_path.relative_to(ROOT).as_posix(), "sha256": fhash(source_path), "branch_ids": [row["branch_id"] for row in candidates]},
                })

    for family in FAMILIES:
        slug = SLUG[family]
        for parent in SUCCESS_PARENTS:
            base_dirs = [HARM / f"branches/{slug}/row-{parent:02d}/candidate-00/repeat-{repeat}" for repeat in range(3)]
            base_rows = [load(directory / "branch_summary.json") for directory in base_dirs]
            base = [bool(row["terminal_success"]) for row in base_rows]
            for candidate in (0, 1, 2, 7):
                directories = [HARM / f"branches/{slug}/row-{parent:02d}/candidate-{candidate:02d}/repeat-{repeat}" for repeat in range(3)]
                candidates = [load(directory / "branch_summary.json") for directory in directories]
                outcomes = [bool(row["terminal_success"]) for row in candidates]
                dataset.append({
                    "pair_id": f"success-row-{parent:02d}-{slug}-candidate-{candidate:02d}",
                    "base_side": "BASE_SUCCESS",
                    "canonical_row": parent,
                    "family_id": family,
                    "candidate_index": candidate,
                    "sample_unit": "PARENT_FAMILY_CANDIDATE_PAIR",
                    "repeat_count": 3,
                    "base_repeat_outcomes": base,
                    "candidate_repeat_outcomes": outcomes,
                    "candidate_success_count": sum(outcomes),
                    "label": label_pair(base, outcomes),
                    "stable": label_pair(base, outcomes) != "UNSTABLE",
                    "raw_evidence": {"paths": [directory.relative_to(ROOT).as_posix() for directory in directories], "branch_manifest_sha256": [fhash(directory / "branch_manifest.json") for directory in directories]},
                })
    if len(dataset) != 288 or len({row["pair_id"] for row in dataset}) != 288: raise RuntimeError("dataset pair inventory drift")
    failure_rows = [row for row in dataset if row["base_side"] == "BASE_FAILURE"]
    success_rows = [row for row in dataset if row["base_side"] == "BASE_SUCCESS"]
    if len(failure_rows) != 192 or len(success_rows) != 96: raise RuntimeError("side inventory drift")
    labels = Counter(row["label"] for row in dataset)
    success_labels = Counter(row["label"] for row in success_rows)
    rescue_parents = sorted({row["canonical_row"] for row in failure_rows if row["label"] == "STABLE_RESCUE"})
    harm_parents = sorted({row["canonical_row"] for row in success_rows if row["label"] == "STABLE_HARM"})
    exclusive = {"Rescue": [], "Harm": []}
    for base_side, target, name in (("BASE_FAILURE", "STABLE_RESCUE", "Rescue"), ("BASE_SUCCESS", "STABLE_HARM", "Harm")):
        relevant = [row for row in dataset if row["base_side"] == base_side]
        grouped: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
        for row in relevant: grouped[(row["canonical_row"], row["candidate_index"])].append(row)
        for (parent, candidate), rows in sorted(grouped.items()):
            hits = [row["family_id"] for row in rows if row["label"] == target]
            if len(hits) == 1: exclusive[name].append({"canonical_row": parent, "candidate_index": candidate, "family_id": hits[0]})
    overlap: dict[str, Counter[int]] = {"BASE_FAILURE": Counter(), "BASE_SUCCESS": Counter()}
    for side in overlap:
        grouped: dict[tuple[int, int], int] = defaultdict(int)
        target = "STABLE_RESCUE" if side == "BASE_FAILURE" else "STABLE_HARM"
        for row in dataset:
            if row["base_side"] == side and row["label"] == target: grouped[(row["canonical_row"], row["candidate_index"])] += 1
        overlap[side].update(grouped.values())
    unstable_ratio = success_labels["UNSTABLE"] / 96
    quality_checks = {
        "pair_inventory_288": len(dataset) == 288,
        "failure_side_192": len(failure_rows) == 192,
        "success_side_96": len(success_rows) == 96,
        "formal_288": sum(load(HARM / f"F7_B3_{SLUG[f].upper()}_COMPLETION.json")["formal_branch_count"] for f in FAMILIES) == 288,
        "reuse_72": sum(load(HARM / f"F7_B3_{SLUG[f].upper()}_COMPLETION.json")["reuse_branch_count"] for f in FAMILIES) == 72,
        "new_216": sum(load(HARM / f"F7_B3_{SLUG[f].upper()}_COMPLETION.json")["new_simulator_branch_count"] for f in FAMILIES) == 216,
        "base_success_stable": all(row["base_repeat_outcomes"] == [True, True, True] for row in success_rows),
        "success_unstable_le_25pct": unstable_ratio <= 0.25,
        "harm_at_least_2_parents": len(harm_parents) >= 2,
        "split_disjoint": not (set(FAILURE_PARENTS) & set(SUCCESS_PARENTS)),
        "repeats_not_samples": all(row["sample_unit"] == "PARENT_FAMILY_CANDIDATE_PAIR" for row in dataset),
    }
    tree_rows = []
    for family in FAMILIES:
        for path in sorted((HARM / f"branches/{SLUG[family]}").rglob("branch_manifest.json")):
            tree_rows.append({"path": path.relative_to(ROOT).as_posix(), "sha256": fhash(path)})
    tree = {"schema_version": "c3g_f7_b3_harm_collection_tree_hash_v1", "branch_manifest_count": len(tree_rows), "branch_manifests": tree_rows, "tree_sha256": jhash(tree_rows)}
    statistics = {
        "overall_label_inventory": {name: labels[name] for name in ("STABLE_RESCUE", "STABLE_HARM", "STABLE_SAME_SUCCESS", "STABLE_SAME_FAILURE", "UNSTABLE")},
        "per_parent": distributions(dataset, "canonical_row"),
        "per_family": distributions(dataset, "family_id"),
        "per_slot": distributions(dataset, "candidate_index"),
        "stable_pairs": sum(row["stable"] for row in dataset),
        "unstable_pairs": labels["UNSTABLE"],
        "stable_ratio": sum(row["stable"] for row in dataset) / 288,
        "success_side_unstable_ratio": unstable_ratio,
        "rescue_parent_coverage": rescue_parents,
        "harm_parent_coverage": harm_parents,
        "family_exclusive": exclusive,
        "candidate_family_overlap_histogram": {side: {str(k): v for k, v in sorted(counter.items())} for side, counter in overlap.items()},
        "base_side_balance": {"BASE_FAILURE": 192, "BASE_SUCCESS": 96},
        "repeat_agreement": {"all_three_agree": sum(row["candidate_success_count"] in (0, 3) for row in dataset), "one_or_two_successes": labels["UNSTABLE"]},
    }
    dataset_doc = {"schema_version": "c3g_f7_b_counterfactual_label_dataset_v1", "status": "PUBLISHED_PENDING_INDEPENDENT_VALIDATION", "sample_unit": "PARENT_FAMILY_CANDIDATE_PAIR", "pair_count": 288, "rows": dataset, "statistics": statistics, "quality_checks": quality_checks}
    dataset_doc["dataset_sha256"] = jhash(dataset_doc)
    summary = {"schema_version": "c3g_f7_b_harm_collection_summary_v1", "status": "COMPLETE_288_OF_288", "formal": 288, "reuse": 72, "new": 216, "family_formal": {family: 72 for family in FAMILIES}, "label_inventory": statistics["overall_label_inventory"], "quality_checks": quality_checks}
    summary["summary_sha256"] = jhash(summary)
    report = "# F7-B Counterfactual Label Dataset\n\n" + "\n".join([f"- Pair samples: 288 (failure-side 192, success-side 96)", f"- Raw Harm workload: 288 formal = 72 reuse + 216 new", f"- Labels: `{json.dumps(statistics['overall_label_inventory'], sort_keys=True)}`", f"- Rescue parent coverage: `{rescue_parents}`", f"- Harm parent coverage: `{harm_parents}`", f"- Success-side unstable ratio: `{unstable_ratio:.6f}`", "- Repeats are provenance for one pair sample; they are not independent samples."])+"\n"
    DEST.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".counterfactual_dataset_v1.", dir=DEST.parent))
    try:
        (staging / "F7_B_COUNTERFACTUAL_LABEL_DATASET.json").write_bytes(canon(dataset_doc) + b"\n")
        (staging / "F7_B_COUNTERFACTUAL_LABEL_REPORT.md").write_text(report)
        (staging / "F7_B_HARM_COLLECTION_SUMMARY.json").write_bytes(canon(summary) + b"\n")
        (staging / "F7_B_HARM_COLLECTION_TREE_HASH.json").write_bytes(canon(tree) + b"\n")
        manifest = {"schema_version": "c3g_f7_b_counterfactual_label_manifest_v1", "status": "PUBLISHED_PENDING_INDEPENDENT_VALIDATION", "files_sha256": {path.name: fhash(path) for path in staging.iterdir() if path.is_file()}, "source_freeze_sha256": fhash(ROOT / "outputs/f7_generator_v1_label_preflight_v1/F7_A_GENERATOR_V1_FREEZE.json")}
        manifest["manifest_sha256"] = jhash(manifest)
        (staging / "F7_B_COUNTERFACTUAL_LABEL_MANIFEST.json").write_bytes(canon(manifest) + b"\n")
        os.replace(staging, DEST)
    except Exception:
        import shutil
        shutil.rmtree(staging, ignore_errors=True)
        raise
    print(json.dumps({"status": dataset_doc["status"], "labels": statistics["overall_label_inventory"], "harm_parents": harm_parents, "unstable_ratio": unstable_ratio, "quality_pass": all(quality_checks.values())}, sort_keys=True))


if __name__ == "__main__": main()
