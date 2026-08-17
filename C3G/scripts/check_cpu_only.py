#!/usr/bin/env python3
"""P0-T2 acceptance check for the C3G CPU-only runtime."""

from __future__ import annotations

import json

from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    report = assert_cpu_only(config_device="cpu")
    print(json.dumps(report.to_dict(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
