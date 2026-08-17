import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from scripts import diagnose_c3g_p1_s3_s6_r0_closure as diagnostic


def canonical(value) -> bytes:
    return json.dumps(
        diagnostic.diagnostic_json_value(value),
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def test_numpy_int64_becomes_json_number():
    assert canonical(np.int64(7)) == b"7"


def test_numpy_int32_negative_becomes_json_number():
    assert canonical(np.int32(-3)) == b"-3"


def test_python_int_is_unchanged():
    value = diagnostic.diagnostic_json_value(7)
    assert value == 7
    assert type(value) is int


def test_python_bool_remains_bool():
    value = diagnostic.diagnostic_json_value(True)
    assert value is True
    assert canonical(True) == b"true"


def test_nested_dict_numpy_integer():
    assert json.loads(canonical({"outer": {"value": np.int64(9)}})) == {
        "outer": {"value": 9}
    }


def test_list_and_tuple_numpy_integer():
    converted = diagnostic.diagnostic_json_value(
        [np.int64(1), (np.int32(2), np.int64(3))]
    )
    assert converted == [1, (2, 3)]
    assert all(type(value) is int for value in converted[1])


def test_field_inventory_integer_sites_are_json_numbers():
    value = {
        "element_count": np.int64(4),
        "first_mismatch_index": np.int32(2),
        "shape": [np.int64(2), np.int32(2)],
        "bit_pattern_integer": np.uint64(0x3FF0000000000000),
    }
    decoded = json.loads(canonical(value))
    assert decoded == {
        "bit_pattern_integer": 0x3FF0000000000000,
        "element_count": 4,
        "first_mismatch_index": 2,
        "shape": [2, 2],
    }
    assert all(type(value) is int for value in decoded["shape"])


def test_closure_payload_bytes_and_hash_are_unchanged():
    payload = {
        "float": np.asarray([1.0, -0.0], dtype=np.float64),
        "int": np.asarray([1, -2], dtype=np.int64),
    }
    before = {
        key: hashlib.sha256(value.tobytes()).hexdigest()
        for key, value in payload.items()
    }
    diagnostic.diagnostic_json_value(
        {"shape": [np.int64(value) for value in payload["float"].shape]}
    )
    after = {
        key: hashlib.sha256(value.tobytes()).hexdigest()
        for key, value in payload.items()
    }
    assert before == after
    assert payload["float"].dtype == np.dtype("float64")
    assert payload["int"].dtype == np.dtype("int64")


def test_mismatch_values_and_field_order_are_unchanged():
    value = {
        "field_b": {"index": np.int64(1), "difference": 0.25},
        "field_a": {"index": np.int32(0), "difference": -0.5},
    }
    converted = diagnostic.diagnostic_json_value(value)
    assert list(converted) == ["field_b", "field_a"]
    assert [converted[key]["difference"] for key in converted] == [0.25, -0.5]


def test_unknown_unsupported_type_still_fails_closed():
    unknown = object()
    assert diagnostic.diagnostic_json_value(unknown) is unknown
    with pytest.raises(TypeError):
        json.dumps(diagnostic.diagnostic_json_value({"value": unknown}))


def test_diagnostic_atomic_json_and_jsonl_writers(tmp_path: Path):
    json_path = tmp_path / "report.json"
    jsonl_path = tmp_path / "rows.jsonl"
    diagnostic.atomic_json(json_path, {"value": np.int64(7), "flag": True})
    diagnostic.atomic_jsonl(
        jsonl_path,
        [{"value": np.int32(-3)}, {"nested": [np.int64(4)]}],
    )
    assert json.loads(json_path.read_text()) == {"value": 7, "flag": True}
    assert [
        json.loads(line) for line in jsonl_path.read_text().splitlines()
    ] == [{"value": -3}, {"nested": [4]}]
    assert not list(tmp_path.glob("tmp*"))


def test_no_authorization_formal_s4_guard(monkeypatch, tmp_path: Path):
    from scripts import run_c3g_p1_s4_formal_1296 as formal

    monkeypatch.setattr(formal, "AUTH", tmp_path / "missing-authorization.json")
    monkeypatch.setattr(formal, "OUTPUT", tmp_path / "fresh-output")
    monkeypatch.setattr(formal, "PREFLIGHT", tmp_path / "fresh-preflight.json")
    monkeypatch.setattr(formal, "FAILURE", tmp_path / "fresh-failure.json")
    monkeypatch.setattr(formal, "CHECKPOINTS", tmp_path / "fresh-checkpoints.jsonl")
    monkeypatch.setattr(
        formal,
        "runtime_identity",
        lambda import_modules: {
            "python_executable": "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python",
            "python_version": "3.10.19",
        },
    )
    monkeypatch.setenv("C3G_DEVICE", "cpu")
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "")
    with pytest.raises(FileNotFoundError):
        formal.preflight()
