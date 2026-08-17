#!/usr/bin/env python3
"""Write the F1-R1 official runtime lock from a read-only checkout."""

from __future__ import annotations

import argparse
from pathlib import Path

from c3g.benchmarks.libero_pro_runtime import build_runtime_lock, write_runtime_lock


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--json-output", type=Path, default=Path("LIBERO_PRO_RUNTIME_LOCK.json"))
    parser.add_argument("--markdown-output", type=Path, default=Path("LIBERO_PRO_RUNTIME_LOCK.md"))
    args = parser.parse_args()
    lock = build_runtime_lock(args.source_root)
    write_runtime_lock(lock, args.json_output, args.markdown_output)
    print(lock["status"])


if __name__ == "__main__":
    main()
