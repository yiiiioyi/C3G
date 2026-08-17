import json
from pathlib import Path

import pytest

from c3g.experiments.base_task_screen_v3 import (
    BaseTaskScreenV3Error,
    SCHEMA,
    validate_config,
    write_episode_atomic,
)


def test_registered_f0_t4_v3_config_is_frozen_and_isolated():
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "configs/f0_t4_base_only_task_screen_v3.json").read_text())
    validate_config(config)
    assert config["schema_version"] == SCHEMA
    assert config["output_dir"].endswith("_v3")
    assert config["required_policy_protocol_version"] == "c3g_frozen_policy_v3"
    assert config["candidate_generation"] is False
    assert config["critic"] is False

    changed = dict(config, episode_indices=list(range(7)))
    with pytest.raises(BaseTaskScreenV3Error, match="config mismatch"):
        validate_config(changed)


def test_episode_writer_is_atomic_and_refuses_overwrite(tmp_path):
    summary = {"task_id": 0, "episode_index": 0, "terminal_success": True}
    steps = [{"decision_index": 0, "policy_protocol_version": "c3g_frozen_policy_v3"}]
    episode = write_episode_atomic(
        tmp_path, task_id=0, episode_index=0, summary=summary, steps=steps
    )
    assert episode.is_dir()
    assert (episode / "EPISODE_MANIFEST.json").is_file()
    assert not (episode.parent / ".task-00-episode-00.tmp").exists()
    with pytest.raises(BaseTaskScreenV3Error, match="already exists"):
        write_episode_atomic(
            tmp_path, task_id=0, episode_index=0, summary=summary, steps=steps
        )
