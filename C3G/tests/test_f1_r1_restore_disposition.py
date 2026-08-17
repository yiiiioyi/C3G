import json
from pathlib import Path

import pytest

from scripts.finalize_f1_r1_restore_disposition import (
    OLD_MANIFEST_SHA,
    OLD_REPORT_SHA,
    build_disposition,
)


ROOT = Path(__file__).resolve().parents[1]


def test_real_f1_r1_failure_maps_to_confirmed_incompatibility() -> None:
    value = build_disposition(
        ROOT / "outputs/f1_r1_libero_pro_restore_gate_20260715/LIBERO_PRO_RESTORE_REPORT.json",
        ROOT / "outputs/f1_r1_libero_pro_restore_gate_20260715/LIBERO_PRO_RESTORE_MANIFEST.json",
        ROOT / "F1_R1_T4_RESTORE_RAW.json",
        ROOT / "outputs/libero_pro_restore_gate_20260715/LIBERO_PRO_RESTORE_REPORT.json",
        ROOT / "outputs/libero_pro_restore_gate_20260715/LIBERO_PRO_RESTORE_MANIFEST.json",
    )
    assert value["route"] == "BENCHMARK_INCOMPATIBLE_CONFIRMED"
    assert value["downstream"]["R1-T6_base_screen"] == "NOT_RUN_RESTORE_GATE_FAILED"
    assert all(value["checks"].values())


def test_preserved_hash_constants_are_exact() -> None:
    assert OLD_REPORT_SHA == "626bbf7bddfa59c08b9c139d139e5c440e5939ce66f27c357690a3feb7da9785"
    assert OLD_MANIFEST_SHA == "cb665e519c3f3b8a285035797979033e06330a817d29f6e8eae3600a948fe127"
