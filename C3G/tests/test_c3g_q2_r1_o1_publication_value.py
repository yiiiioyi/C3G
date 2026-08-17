from pathlib import Path
import importlib.util


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/audit_c3g_q2_r1_o1_publication_value.py"


def load_module():
    spec = importlib.util.spec_from_file_location("o1_audit", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_o1_sources_are_published_and_complete():
    module = load_module()
    arms = module.load_jsonl(module.ARM_ROWS)
    route = module.load_json(module.M4_ROUTE)
    assert len(arms) == 208
    assert all(row["stable"] for row in arms)
    assert route["unique_route"] == "M4_OPPORTUNITY_INSUFFICIENT"


def test_o1_recomputed_fixed_candidate_frontier():
    module = load_module()
    arms = module.load_jsonl(module.ARM_ROWS)
    grouped = {}
    for arm in arms:
        grouped.setdefault(int(arm["canonical_row"]), {})[
            int(arm["candidate_index"])
        ] = arm

    metrics = {}
    for candidate_index in range(1, 8):
        success = sum(
            int(candidates[candidate_index]["terminal_success"])
            for candidates in grouped.values()
        )
        harm = sum(
            int(
                candidates[0]["base_side"] == "BASE_SUCCESS"
                and not candidates[candidate_index]["terminal_success"]
            )
            for candidates in grouped.values()
        )
        rescue = sum(
            int(
                candidates[0]["base_side"] == "BASE_FAILURE"
                and candidates[candidate_index]["terminal_success"]
            )
            for candidates in grouped.values()
        )
        metrics[candidate_index] = (success, rescue, harm)

    assert metrics[1] == (25, 12, 0)
    assert metrics[3] == (25, 12, 0)
    assert metrics[6] == (25, 12, 0)
    assert metrics[5] == (24, 13, 2)
    assert max(value[0] for value in metrics.values()) == 25
