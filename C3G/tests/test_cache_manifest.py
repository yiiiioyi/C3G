import csv
import json
from pathlib import Path

import numpy as np

from c3g.data.cache_manifest import build_canonical_cache_manifest
from c3g.utils.hashing import sha256_file


def _write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _fixture(tmp_path: Path, *, with_snapshot: bool, nonfinite: bool = False):
    cache_dir = tmp_path / "source" / "raw_artifacts" / "decision_000"
    cache_dir.mkdir(parents=True)
    values = np.zeros((1, 50, 7), dtype=np.float32)
    if nonfinite:
        values[0, 0, 0] = np.nan
    action_path = cache_dir / "raw_candidate_chunks.npy"
    np.save(action_path, values, allow_pickle=False)
    observation_path = cache_dir / "observation.png"
    observation_path.write_bytes(b"not-a-real-image-but-hashable")
    snapshot_path = cache_dir / "snapshot.npz"
    if with_snapshot:
        np.savez(snapshot_path, state=np.zeros(2))
    checksum_path = cache_dir / "checksums.json"
    checksum_path.write_text(
        json.dumps(
            [{"path": str(observation_path), "sha256": sha256_file(observation_path)}]
        ),
        encoding="utf-8",
    )

    checkpoint = tmp_path / "checkpoint"
    checkpoint.mkdir()
    (checkpoint / "config.json").write_text("{}", encoding="utf-8")
    (checkpoint / "norm.bin").write_bytes(b"normalization")
    (checkpoint / "policy_postprocessor.json").write_text(
        json.dumps({"steps": [{"state_file": "norm.bin"}]}), encoding="utf-8"
    )
    episodes = tmp_path / "source" / "episodes.jsonl"
    episode = {
        "command_line": f"runner --policy-path {checkpoint}",
        "method_config": {"execution_horizon": 20},
        "decisions": [
            {
                "raw_candidate_chunks_path": str(action_path),
                "observation_image_path": str(observation_path),
                "decision_artifact_checksums_path": str(checksum_path),
                "snapshot_path": str(snapshot_path) if with_snapshot else "",
            }
        ],
    }
    episodes.write_text(json.dumps(episode) + "\n", encoding="utf-8")
    candidate_csv = tmp_path / "candidates.csv"
    _write_csv(
        candidate_csv,
        [
            {
                "pool_id": "pool-1",
                "source_episodes": str(episodes),
                "task_id": "7",
                "seed": "20",
                "decision_index": "0",
                "candidate_index": "0",
                "raw_candidate_chunks_path": str(action_path),
            }
        ],
    )
    return candidate_csv


def _manifest_rows(output_dir: Path) -> list[dict[str, str]]:
    with (output_dir / "canonical_candidate_cache_manifest.csv").open(
        "r", encoding="utf-8", newline=""
    ) as handle:
        return list(csv.DictReader(handle))


def test_complete_fixture_is_valid_and_not_copied(tmp_path):
    candidate_csv = _fixture(tmp_path, with_snapshot=True)
    output_dir = tmp_path / "audit"
    summary = build_canonical_cache_manifest(
        candidate_csv=candidate_csv, output_dir=output_dir
    )
    row = _manifest_rows(output_dir)[0]
    assert row["provenance_status"] == "VALID"
    assert summary["status_counts"]["VALID"] == 1
    assert summary["legacy_cache_copied"] is False
    assert not (output_dir / "raw_candidate_chunks.npy").exists()


def test_missing_snapshot_is_quarantined(tmp_path):
    candidate_csv = _fixture(tmp_path, with_snapshot=False)
    output_dir = tmp_path / "audit"
    build_canonical_cache_manifest(candidate_csv=candidate_csv, output_dir=output_dir)
    row = _manifest_rows(output_dir)[0]
    assert row["provenance_status"] == "QUARANTINED"
    assert "same_parent_snapshot_missing" in row["provenance_reasons"]


def test_nonfinite_action_is_invalid(tmp_path):
    candidate_csv = _fixture(tmp_path, with_snapshot=True, nonfinite=True)
    output_dir = tmp_path / "audit"
    build_canonical_cache_manifest(candidate_csv=candidate_csv, output_dir=output_dir)
    row = _manifest_rows(output_dir)[0]
    assert row["provenance_status"] == "INVALID"
    assert "nonfinite_action" in row["provenance_reasons"]
