import pytest

from c3g.benchmarks.checkpoint_scope import (
    MULTI_SUITE_STATUS,
    SPATIAL_ONLY_STATUS,
    classify_training_scope,
    map_dataset_tasks_to_suites,
)


SUITES = {
    "libero_spatial": [f"spatial_{i}" for i in range(10)],
    "libero_object": [f"object_{i}" for i in range(10)],
    "libero_goal": [f"goal_{i}" for i in range(10)],
    "libero_10": [f"long_{i}" for i in range(10)],
}


def _rows(names):
    return [
        {"task_index": index, "task_language": name.replace("_", " ")}
        for index, name in enumerate(names)
    ]


def _train(episodes=None):
    return {"dataset": {"repo_id": "lerobot/libero", "episodes": episodes, "revision": None}}


def test_multi_suite_scope_authorizes_spatial_and_goal_position():
    names = sum((SUITES[key] for key in ["libero_10", "libero_goal", "libero_object", "libero_spatial"]), [])
    mapped = map_dataset_tasks_to_suites(_rows(names), SUITES)
    result = classify_training_scope(_train(), {"total_tasks": 40}, mapped)
    assert result["status"] == MULTI_SUITE_STATUS
    assert result["primary_libero_pro_position_suites_authorized"] == [
        "libero_spatial",
        "libero_goal",
    ]


def test_spatial_only_scope_forbids_goal_primary_screen():
    mapped = map_dataset_tasks_to_suites(_rows(SUITES["libero_spatial"]), SUITES)
    result = classify_training_scope(_train(), {"total_tasks": 10}, mapped)
    assert result["status"] == SPATIAL_ONLY_STATUS
    assert result["primary_libero_pro_position_suites_authorized"] == ["libero_spatial"]
    assert result["goal_object_long_ood_if_spatial_only"]


def test_scope_rejects_episode_filter_or_unknown_task():
    mapped = map_dataset_tasks_to_suites(_rows(SUITES["libero_spatial"]), SUITES)
    with pytest.raises(ValueError, match="episode-filtered"):
        classify_training_scope(_train(episodes=[0]), {"total_tasks": 10}, mapped)
    with pytest.raises(ValueError, match="absent"):
        map_dataset_tasks_to_suites(_rows(["unknown task"]), SUITES)
