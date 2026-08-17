#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from c3g.experiments.failure_recoverability_audit import run_audit


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--protocol",
        type=Path,
        default=Path("F2_T5_FAILURE_RECOVERABILITY_PROTOCOL.json"),
    )
    args = parser.parse_args()
    root = args.repo_root.resolve()
    protocol = args.protocol if args.protocol.is_absolute() else root / args.protocol
    report = run_audit(
        repo_root=root,
        protocol_path=protocol,
        created_at_utc=datetime.now(timezone.utc).isoformat(),
    )
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
