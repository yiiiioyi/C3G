import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_fallback_preflight_is_fail_closed_and_nonexecuting() -> None:
    value = json.loads((ROOT / "LIBERO_PLUS_FALLBACK_PREFLIGHT.json").read_text())
    assert value["status"] == "FALLBACK_PREFLIGHT_BLOCKED"
    assert value["official_code"]["observed_head_commit"] == (
        "4976dc30028e805ff8094b55501d532c48fec182"
    )
    assert value["official_assets"]["asset_lfs_sha256"] == (
        "96764a4bfbdaea98d4411598caeab235458318fe0f549611b93d1a323027b3cf"
    )
    assert value["official_assets"]["downloaded"] is False
    decisions = value["c3g_decisions"]
    assert decisions["clone_code"] is False
    assert decisions["run_simulation"] is False
    assert decisions["call_policy"] is False
    assert decisions["train_critic"] is False
    assert len(value["hard_blockers"]) >= 5


def test_prior_libero_pro_route_is_not_rewritten() -> None:
    value = json.loads((ROOT / "LIBERO_PLUS_FALLBACK_PREFLIGHT.json").read_text())
    assert value["preserved_prior_route"] == "BENCHMARK_INCOMPATIBLE_CONFIRMED"
    assert value["libero_pro_outcomes_used_for_task_selection"] is False
