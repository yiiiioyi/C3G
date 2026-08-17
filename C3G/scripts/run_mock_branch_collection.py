#!/usr/bin/env python3
"""Run a bounded mock-only branch collector smoke."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from c3g.candidates.first_round import generate_first_round
from c3g.candidates.safety import SafetyConfig, apply_safety_filter
from c3g.collector import BranchCollector, BranchCollectorConfig
from c3g.data.ccd_store import CCDStore
from c3g.sim.mock import MockDeterministicSimulation
from c3g.sim.restore_validation import validate_restore_consistency
from c3g.types import ActionChunk, ObservationRef, ParentStateRecord
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.hashing import sha256_json


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-parent-states", type=int, required=True)
    parser.add_argument("--max-branches", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    assert_cpu_only(config_device="cpu")
    config_data = json.loads(args.config.read_text(encoding="utf-8"))
    collector_config = BranchCollectorConfig(
        max_parent_states=args.max_parent_states,
        max_branches=args.max_branches,
        execution_prefix=int(config_data["execution_prefix"]),
        seed=args.seed,
        rollout_mode=config_data["rollout_mode"],
        resume=args.resume,
        dry_run=args.dry_run,
    )
    jobs = []
    for index in range(args.max_parent_states):
        simulation = MockDeterministicSimulation()
        base = ActionChunk(
            values=np.zeros((50, 7)), horizon=50, action_dim=7,
            action_space="eef_delta", normalization_id="mock-normalization-v1"
        )
        restore_report = validate_restore_consistency(
            simulation, base, execution_prefix=collector_config.execution_prefix
        )
        candidates = apply_safety_filter(
            generate_first_round(base, parent_state_id=f"mock-branch-parent-{index}", seed=args.seed + index),
            SafetyConfig(),
        ).candidate_set
        snapshot = simulation.save_state()
        parent = ParentStateRecord(
            parent_state_id=f"mock-branch-parent-{index}",
            task_id="mock-task",
            episode_seed=args.seed + index,
            decision_step=0,
            instruction="mock instruction",
            observation_refs=(
                ObservationRef("mock-rgb", Path("mock-observation"), "a" * 64, (16, 16, 3), "uint8"),
            ),
            sim_state_hash=snapshot.state_hash,
        )
        collector = BranchCollector(
            adapter=simulation,
            store=CCDStore(args.output_dir),
            config=collector_config,
            restore_consistency_passed=restore_report["status"] == "PASS",
        )
        jobs.append((collector, parent, candidates))
    results = [
        collector.collect_parent(
            parent=parent,
            candidates=candidates,
            lineage_id=sha256_json("mock-branch-lineage"),
            debug_labels=("DEBUG_ONLY", "NOT_FOR_PAPER", "MOCK_POLICY"),
        )
        for collector, parent, candidates in jobs
    ]
    print(json.dumps({"status": "PASS", "results": results}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
