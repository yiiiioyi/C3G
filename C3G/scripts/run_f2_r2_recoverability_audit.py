#!/usr/bin/env python3
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from c3g.experiments.f2_r2_recoverability import run_audit


def main() -> int:
    report = run_audit(
        repo_root=Path.cwd(),
        created_at_utc=datetime.now(timezone.utc).isoformat(),
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "gate": report["gate"],
                "output_directory": (
                    "outputs/f2_r2_observability_candidate_truth_v1/recoverability"
                ),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
