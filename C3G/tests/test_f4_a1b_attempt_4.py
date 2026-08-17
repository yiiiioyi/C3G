import json
import math
from pathlib import Path

from c3g.experiments.f4_a1b_attempt_3 import analyze_source, read_rows
from c3g.experiments.f4_a1b_attempt_4 import frozen_thresholds, replay_triggers, support_jitter


ROOT = Path(__file__).resolve().parents[1]


def source_data():
    return {source: analyze_source(source, read_rows(ROOT, source)) for source in (0, 4)}


def test_recovery_contract_changes_only_support_interval():
    protocol = json.loads((ROOT / "protocols/F4_A1B_R2_SUPPORT_CONSISTENCY_RECOVERY.json").read_text())
    assert protocol["scope_change"]["to"] == "first stable grasp through handoff inclusive"
    assert protocol["frozen_statistics"] == {
        "quantile": 0.99,
        "quantile_method": "linear",
        "translation_margin_m": 0.001,
        "rotation_margin_rad": math.pi / 180,
        "vertical_regression_margin_m": 0.002,
        "contact_loss_window_steps": 3,
    }


def test_calibration_support_equals_replay_support_for_both_sources():
    data = source_data()
    support = {source: support_jitter(data[source]) for source in (0, 4)}
    for source in (0, 4):
        assert support[source]["start"] == data[source]["indices"]["stable"]
        assert support[source]["end"] == data[source]["indices"]["handoff"]
        assert len(support[source]["translation"]) == support[source]["end"] - support[source]["start"] + 1


def test_frozen_threshold_replay_is_self_consistent_without_adaptation():
    data = source_data()
    support = {source: support_jitter(data[source]) for source in (0, 4)}
    thresholds = frozen_thresholds(data, support)
    assert replay_triggers(data[0], support[0], thresholds) == []
    assert replay_triggers(data[4], support[4], thresholds) == []
