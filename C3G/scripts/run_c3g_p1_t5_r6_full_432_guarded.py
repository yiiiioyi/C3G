#!/usr/bin/env python3
"""R6 formal stub: runtime is frozen, execution remains explicitly unauthorized."""

from __future__ import annotations

import json
import os
from pathlib import Path

from c3g.experiments.c3g_p1_t5_r5_runtime import runtime_identity


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
AUTHORIZATION = P1 / "P1_T5_R6_EXPLICIT_EXECUTION_AUTHORIZATION.json"


def authorization_guard() -> None:
    runtime_identity(import_modules=False)
    if not AUTHORIZATION.is_file():
        raise SystemExit("P1_T5_R6_FULL_432_EXECUTION_NOT_AUTHORIZED")
    authorization = json.loads(AUTHORIZATION.read_text())
    if authorization.get("status") != "P1_T5_R6_FULL_432_EXPLICITLY_AUTHORIZED_ONCE":
        raise SystemExit("P1_T5_R6_AUTHORIZATION_INVALID")
    raise SystemExit("P1_T5_R6_EXECUTION_IMPLEMENTATION_REQUIRES_AUTHORIZED_ACTIVATION")


def main() -> int:
    authorization_guard()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

