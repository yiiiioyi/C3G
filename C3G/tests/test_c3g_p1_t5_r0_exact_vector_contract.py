from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import numpy as np
import pytest

from c3g.experiments.c3g_p1_t5_exact_vector import (
    ExactPerturbationVectorError,
    load_frozen_exact_perturbation_vector,
    validate_runtime_vector,
)
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
CONTRACT = P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json"


def _temporary_contract(tmp_path: Path, parent_id: str = "P1D4R-16") -> tuple[Path, dict, Path]:
    contract = json.loads(CONTRACT.read_text())
    record = next(row for row in contract["parents"] if row["parent_id"] == parent_id)
    contract["parents"] = [record]
    vector_source = P1 / record["vector_file"]
    vector_target = tmp_path / record["vector_file"]
    vector_target.parent.mkdir(parents=True)
    shutil.copy2(vector_source, vector_target)
    contract["contract_sha256"] = sha256_json(
        {key: value for key, value in contract.items() if key != "contract_sha256"}
    )
    path = tmp_path / CONTRACT.name
    path.write_text(json.dumps(contract, indent=2, sort_keys=True) + "\n")
    return path, contract, vector_target


def _rewrite_contract(path: Path, contract: dict) -> None:
    contract["contract_sha256"] = sha256_json(
        {key: value for key, value in contract.items() if key != "contract_sha256"}
    )
    path.write_text(json.dumps(contract, indent=2, sort_keys=True) + "\n")


def test_first_failed_parent_row28_exact_reconstruction() -> None:
    frozen = load_frozen_exact_perturbation_vector("P1D4R-16")
    record = next(
        row
        for row in json.loads(CONTRACT.read_text())["parents"]
        if row["parent_id"] == "P1D4R-16"
    )
    assert record["canonical_row"] == 28
    assert list(frozen.uint64_bit_patterns) == record["uint64_bit_patterns"]


def test_all_18_parent_vectors_exact() -> None:
    contract = json.loads(CONTRACT.read_text())
    loaded = [
        load_frozen_exact_perturbation_vector(record["parent_id"])
        for record in contract["parents"]
    ]
    assert len(loaded) == 18
    assert len({row.parent_id for row in loaded}) == 18


def test_single_value_tamper_rejected(tmp_path: Path) -> None:
    path, contract, vector_path = _temporary_contract(tmp_path)
    vector = np.load(vector_path, allow_pickle=False)
    vector[0] += np.float64(1e-12)
    np.save(vector_path, vector, allow_pickle=False)
    contract["parents"][0]["vector_file_sha256"] = sha256_file(vector_path)
    _rewrite_contract(path, contract)
    with pytest.raises(ExactPerturbationVectorError, match="byte hash"):
        load_frozen_exact_perturbation_vector("P1D4R-16", contract_path=path)


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda value: value.astype(np.float32), "dtype/byte-order"),
        (lambda value: value.reshape(1, 3), "shape"),
        (lambda value: value.astype(">f8"), "dtype/byte-order"),
    ],
)
def test_dtype_shape_byteorder_rejected(
    tmp_path: Path, mutation, message: str
) -> None:
    path, contract, vector_path = _temporary_contract(tmp_path)
    vector = mutation(np.load(vector_path, allow_pickle=False))
    np.save(vector_path, vector, allow_pickle=False)
    contract["parents"][0]["vector_file_sha256"] = sha256_file(vector_path)
    _rewrite_contract(path, contract)
    with pytest.raises(ExactPerturbationVectorError, match=message):
        load_frozen_exact_perturbation_vector("P1D4R-16", contract_path=path)


def test_old_serialized_vector_path_rejected() -> None:
    inventory = [
        json.loads(line)
        for line in (
            P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
        ).read_text().splitlines()
        if line.strip()
    ]
    item = next(row for row in inventory if row["pilot_parent_id"] == "P1D4R-16")
    with pytest.raises(ExactPerturbationVectorError, match="runtime vector"):
        validate_runtime_vector(
            "P1D4R-16",
            np.asarray(item["translation_xyz_m"], dtype=np.float64),
        )


def test_runtime_renormalization_rejected() -> None:
    frozen = load_frozen_exact_perturbation_vector("P1D4R-06")
    renormalized = (
        frozen.vector
        / np.linalg.norm(frozen.vector)
        * frozen.semantic_magnitude_m
    )
    assert not np.array_equal(renormalized, frozen.vector)
    with pytest.raises(ExactPerturbationVectorError, match="runtime vector"):
        validate_runtime_vector("P1D4R-06", renormalized)


def test_wrong_magnitude_rejected() -> None:
    with pytest.raises(ExactPerturbationVectorError, match="magnitude"):
        load_frozen_exact_perturbation_vector(
            "P1D4R-16", expected_magnitude_m=0.030000000001
        )


def test_wrong_parent_id_rejected() -> None:
    with pytest.raises(ExactPerturbationVectorError, match="parent ID"):
        load_frozen_exact_perturbation_vector("P1D4R-99")


def test_expected_closure_hash_mismatch_rejected() -> None:
    with pytest.raises(ExactPerturbationVectorError, match="closure"):
        load_frozen_exact_perturbation_vector(
            "P1D4R-16", expected_parent_closure_sha256="0" * 64
        )


def test_formal_runner_has_no_old_vector_execution_path() -> None:
    source = (ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py").read_text()
    assert "PerturbationSpec.from_mapping(item)" not in source
    assert 'item["translation_xyz_m"]' not in source
    assert "load_frozen_exact_perturbation_vector" in source
    assert "validate_runtime_vector" in source


def test_no_authorization_formal_execution_guard(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from scripts import run_c3g_p1_t5_v3_k8_guarded as guarded

    monkeypatch.setenv("C3G_DEVICE", "cpu")
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "")
    historical = tmp_path / "historical"
    historical.mkdir()
    (historical / "authorization.json").write_text(
        json.dumps({"status": "HISTORICAL_AUTHORIZATION_PRESERVED"}) + "\n"
    )
    current = tmp_path / "current"
    monkeypatch.setattr(guarded, "AUTHORIZATION", current / "authorization.json")
    monkeypatch.setattr(guarded, "OUTPUT", current / "formal_output")
    assert (historical / "authorization.json").is_file()
    assert not guarded.AUTHORIZATION.exists()
    with pytest.raises(SystemExit, match="NOT_AUTHORIZED"):
        guarded.authorization_guard()
    assert not guarded.OUTPUT.exists()
