#!/usr/bin/env python3
"""Run the single authorized F3-D Candidate Truth Pilot."""

from pathlib import Path

from c3g.experiments.f3_d_candidate_truth import run_candidate_truth_pilot


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    result = run_candidate_truth_pilot(
        repo_root=root,
        execution_protocol_path=root / "F3_D_EXECUTION_PROTOCOL.json",
    )
    print(result["status"])

