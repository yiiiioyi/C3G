#!/usr/bin/env python3
"""Run the read-only F3-D-R0 timeout audit and protocol freeze."""

from pathlib import Path

from c3g.experiments.f3_d_timeout_recovery import run_timeout_recovery_audit


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    result = run_timeout_recovery_audit(repo_root=root)
    print(result["route"])

