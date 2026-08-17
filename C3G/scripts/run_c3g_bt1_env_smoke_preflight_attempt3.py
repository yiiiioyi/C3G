#!/usr/bin/env python3
"""Versioned attempt-3 wrapper for the corrected BT1 smoke preflight runner."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/run_c3g_bt1_env_smoke_preflight.py"


def transformed_source() -> str:
    source = SOURCE.read_text(encoding="utf-8")
    replacements = (
        ('PROTOCOL = OUT / "BT1_ENV_SMOKE_PREFLIGHT_PROTOCOL.json"', 'PROTOCOL = OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT3_PROTOCOL.json"'),
        ('AUTH = OUT / "BT1_ENV_SMOKE_PREFLIGHT_AUTHORIZATION.json"', 'AUTH = OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT3_AUTHORIZATION.json"'),
        ('RESULT_ROOT = OUT / "attempt_1"', 'RESULT_ROOT = OUT / "attempt_3"'),
    )
    if any(source.count(old) != 1 for old, _ in replacements):
        raise SystemExit("BT1_ENV_SMOKE_ATTEMPT3_REPAIR_TARGET_NOT_UNIQUE")
    for old, new in replacements:
        source = source.replace(old, new)
    return source


def main() -> int:
    namespace = {"__file__": str(Path(__file__).resolve()), "__name__": "c3g_bt1_env_smoke_preflight_attempt3_impl", "__package__": None}
    exec(compile(transformed_source(), str(Path(__file__).resolve()), "exec"), namespace)
    return int(namespace["main"]())


if __name__ == "__main__":
    raise SystemExit(main())
