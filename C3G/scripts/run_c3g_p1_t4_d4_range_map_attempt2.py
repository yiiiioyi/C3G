#!/usr/bin/env python3
"""Prepared, not self-authorized D4 T1 Attempt 2 launcher."""

from __future__ import annotations

import scripts.run_c3g_p1_t4_d4_range_map as attempt1


def main() -> int:
    attempt1.OUTPUT = attempt1.P1 / "p1_t4_d4_range_map_attempt_2"
    attempt1.INVENTORY = attempt1.P1 / "P1_T4_REPAIRED_PARENT_INVENTORY_V2.jsonl"
    attempt1.T0 = attempt1.P1 / "P1_T4_D4_T1_ATTEMPT2_EXECUTION_T0.json"
    attempt1.T0_VALIDATION = (
        attempt1.P1 / "P1_T4_D4_T1_ATTEMPT2_EXECUTION_T0_INDEPENDENT_VALIDATION.json"
    )
    return attempt1.main()


if __name__ == "__main__":
    raise SystemExit(main())
