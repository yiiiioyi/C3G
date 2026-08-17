import json
from pathlib import Path

from c3g.experiments.f4_a1b_attempt_3 import analyze_source


ROOT=Path(__file__).resolve().parents[1]
def rows(source): return [json.loads(x) for x in (ROOT/f"outputs/f4_a1a_raw_success_collection/rollouts/row-{source:02d}/repeat-0/step_object_rows.jsonl").read_text().splitlines()]


def test_modes_and_event_factorized_pregrasp_resolve():
    a,b=analyze_source(0,rows(0)),analyze_source(4,rows(4))
    assert a["mode"]=="OPEN_CONTACT_THEN_CLOSE" and b["mode"]=="PRECLOSE_THEN_CONTACT"
    assert a["search_end"]==36 and b["search_end"]==35
    assert a["rows"][a["indices"]["pregrasp"]]["environment_timestep"]==36
    assert b["rows"][b["indices"]["pregrasp"]]["environment_timestep"]==35


def test_shared_landmarks_resolve_for_both_sources():
    expected={0:(54,54,70,80),4:(53,53,70,80)}
    for source in (0,4):
        d=analyze_source(source,rows(source)); got=tuple(d["rows"][d["indices"][k]]["environment_timestep"] for k in ["stable","lift","endpoint","handoff"])
        assert got==expected[source] and d["endpoint_reason"]=="B"


def test_builder_names_only_canonical_numeric_sources():
    text=(ROOT/"c3g/experiments/f4_a1b_attempt_3.py").read_text()
    assert "repeat-1/step_object_rows" not in text and "repeat-2/step_object_rows" not in text
    assert "F4_A1A_STEP_OBJECT_ROWS.jsonl" not in text and "failure_parent" not in text.lower() or "failure_parent_rows_read" in text
