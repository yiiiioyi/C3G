#!/usr/bin/env python3
"""Independently validate F3-D-R0 and its frozen R1 protocol."""

from pathlib import Path

from c3g.experiments.f3_d_timeout_recovery_validation import validate_timeout_recovery_audit


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    result = validate_timeout_recovery_audit(repo_root=root)
    print(result["status"])

