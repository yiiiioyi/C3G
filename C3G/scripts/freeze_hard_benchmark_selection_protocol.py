#!/usr/bin/env python3
"""Atomically freeze F1 hard-benchmark selection thresholds."""

from __future__ import annotations

import argparse
from pathlib import Path

from c3g.benchmarks.hard_benchmark import build_protocol, render_protocol_markdown, validate_protocol
from c3g.utils.logging import atomic_write_json
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json-output", type=Path, default=Path("HARD_BENCHMARK_SELECTION_PROTOCOL.json"))
    parser.add_argument("--markdown-output", type=Path, default=Path("HARD_BENCHMARK_SELECTION_PROTOCOL.md"))
    args = parser.parse_args()
    assert_cpu_only(config_device="cpu", source_paths=(Path(__file__),))
    value = build_protocol()
    validate_protocol(value)
    atomic_write_json(args.json_output, value)
    args.markdown_output.write_text(render_protocol_markdown(value), encoding="utf-8")
    print(value["status"])
    print(value["protocol_sha256"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
