#!/usr/bin/env python3
"""Versioned BT1-S1 attempt-4 runner using the installed xset display probe."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/run_c3g_bt1_env_smoke_preflight.py"


def transformed_source() -> str:
    source = SOURCE.read_text(encoding="utf-8")
    replacements = (
        ('PROTOCOL = OUT / "BT1_ENV_SMOKE_PREFLIGHT_PROTOCOL.json"', 'PROTOCOL = OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT4_PROTOCOL.json"'),
        ('AUTH = OUT / "BT1_ENV_SMOKE_PREFLIGHT_AUTHORIZATION.json"', 'AUTH = OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT4_AUTHORIZATION.json"'),
        ('RESULT_ROOT = OUT / "attempt_1"', 'RESULT_ROOT = OUT / "attempt_4"'),
        ('subprocess.run(["xdpyinfo", "-display", protocol["display"]], capture_output=True, text=True, timeout=20, check=False)', 'subprocess.run(["/usr/bin/xset", "-display", protocol["display"], "q"], capture_output=True, text=True, timeout=20, check=False)'),
    )
    if any(source.count(old) != 1 for old, _ in replacements):
        raise SystemExit("BT1_ENV_SMOKE_ATTEMPT4_REPAIR_TARGET_NOT_UNIQUE")
    for old, new in replacements:
        source = source.replace(old, new)
    return source


def main() -> int:
    namespace = {"__file__": str(Path(__file__).resolve()), "__name__": "c3g_bt1_env_smoke_preflight_attempt4_impl", "__package__": None}
    exec(compile(transformed_source(), str(Path(__file__).resolve()), "exec"), namespace)
    return int(namespace["main"]())


if __name__ == "__main__":
    raise SystemExit(main())
