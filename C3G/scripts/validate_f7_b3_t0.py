#!/usr/bin/env python3
"""Independent, offline-only validation of the F7-B3 T0 package."""

import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f7_b_harm_collection_v1"
PARENTS = [20, 13, 6, 24, 49, 35]
SLOTS = [0, 1, 2, 7]
FAMILIES = ["OBJECT_CENTRIC_GEOMETRY_K8", "WORLD_FRAME_GEOMETRY_K8", "MAGNITUDE_MATCHED_BLIND_K8", "OLD_TEMPORAL_RESIDUAL_K8"]


def canon(value): return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
def jhash(value): return hashlib.sha256(canon(value)).hexdigest()
def fhash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
def load(path): return json.loads(path.read_text())
def lines(path): return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
def self_hash(doc, field): return jhash({key: value for key, value in doc.items() if key != field}) == doc[field]


def main():
    destination = OUT / "t0_independent_validation_v1"
    if destination.exists(): raise RuntimeError("T0 validation destination exists")
    t0 = load(OUT / "F7_B3_T0_EVIDENCE_LOCK.json")
    manifest = load(OUT / "F7_B3_T0_MANIFEST.json")
    parents = load(OUT / "F7_B3_BASE_SUCCESS_PARENT_INVENTORY.json")["rows"]
    mapping = lines(OUT / "F7_B_HARM_CANDIDATE_MAPPING.jsonl")
    keys = {(row["canonical_row"], row["family_id"], row["candidate_index"]) for row in mapping}
    expected = {(parent, family, slot) for parent in PARENTS for family in FAMILIES for slot in SLOTS}
    checks = {
        "t0_self_hash": self_hash(t0, "t0_sha256"),
        "manifest_self_hash": self_hash(manifest, "manifest_sha256"),
        "manifest_files": all(fhash(OUT / name) == expected_hash for name, expected_hash in manifest["files_sha256"].items()),
        "authority_route": t0["authority_route"] == "F7_B_HARM_COLLECTION_AUTHORIZED_NOT_RUN",
        "parents_exact": [row["canonical_row"] for row in parents] == PARENTS,
        "parent_snapshots_exact": all(row["parent_decision_index"] == 0 and row["parent_environment_timestep"] == 10 and row["parent_remaining_horizon"] == 390 for row in parents),
        "mapping_96": len(mapping) == 96,
        "mapping_inventory_exact": keys == expected,
        "coordinate_self_hashes": all(jhash({key: value for key, value in row.items() if key != "coordinate_sha256"}) == row["coordinate_sha256"] for row in mapping),
        "candidate_outcome_reads_zero": all(row["candidate_outcome_fields_read"] == 0 for row in mapping),
        "families_exact": t0["families"] == FAMILIES,
        "slots_exact": t0["candidate_slots"] == SLOTS,
        "workload_exact": t0["workload"] == {"formal": 288, "reuse": 72, "new": 216},
        "service_identity_exact": t0["service_identity_sha256"] == "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64",
        "execution_zero": not any(t0["execution_counts_at_t0"].values()),
        "forbidden_zero": not any(t0["forbidden"].values()),
        "output_fresh_of_branches": not (OUT / "branches").exists(),
        "automatic_retry_false": not t0["automatic_retry"],
    }
    if not all(checks.values()): raise RuntimeError(f"T0 validation failed: {[key for key, value in checks.items() if not value]}")
    validation = {"schema_version": "c3g_f7_b3_t0_independent_validation_v1", "status": "PASS", "checks_passed": len(checks), "checks_total": len(checks), "checks": checks, "simulator_resets": 0, "provider_requests": 0}
    validation["validation_sha256"] = jhash(validation)
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".t0_independent_validation_v1.", dir=destination.parent))
    path = staging / "F7_B3_T0_INDEPENDENT_VALIDATION.json"
    path.write_bytes(canon(validation) + b"\n")
    vm = {"schema_version": "c3g_f7_b3_t0_validation_manifest_v1", "status": "PASS", "files_sha256": {path.name: fhash(path)}}
    vm["manifest_sha256"] = jhash(vm)
    (staging / "F7_B3_T0_VALIDATION_MANIFEST.json").write_bytes(canon(vm) + b"\n")
    os.replace(staging, destination)
    print(json.dumps({"status": "PASS", "checks": f"{len(checks)}/{len(checks)}"}))


if __name__ == "__main__": main()
