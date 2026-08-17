#!/usr/bin/env python3
"""Create the read-only F1 checkpoint training-scope audit."""

from __future__ import annotations

import argparse
from pathlib import Path

from c3g.benchmarks.checkpoint_scope import (
    build_checkpoint_scope_audit,
    render_checkpoint_scope_markdown,
    validate_checkpoint_scope_audit,
)
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.logging import atomic_write_json


def _task_rows(path: Path) -> list[dict]:
    import pyarrow.parquet as pq

    table = pq.ParquetFile(path).read_row_group(0).to_pydict()
    return [
        {"task_index": index, "task_language": language}
        for index, language in zip(table["task_index"], table["__index_level_0__"], strict=True)
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint-dir", type=Path, required=True)
    parser.add_argument("--authority", type=Path, required=True)
    parser.add_argument("--registered-config", type=Path, required=True)
    parser.add_argument("--dataset-root", type=Path, required=True)
    parser.add_argument("--dataset-revision-ref", type=Path, required=True)
    parser.add_argument("--suite-task-map", type=Path, required=True)
    parser.add_argument("--json-output", type=Path, default=Path("CHECKPOINT_TASK_SCOPE_AUDIT.json"))
    parser.add_argument("--markdown-output", type=Path, default=Path("CHECKPOINT_TASK_SCOPE_AUDIT.md"))
    parser.add_argument("--verify-model-sha256", action="store_true")
    args = parser.parse_args()
    assert_cpu_only(config_device="cpu", source_paths=(Path(__file__),))
    rows = _task_rows(args.dataset_root / "meta/tasks.parquet")
    value = build_checkpoint_scope_audit(
        checkpoint_dir=args.checkpoint_dir,
        authority_path=args.authority,
        registered_config_path=args.registered_config,
        dataset_root=args.dataset_root,
        dataset_revision_ref=args.dataset_revision_ref,
        suite_task_map_path=args.suite_task_map,
        task_rows=rows,
        verify_model_sha256=args.verify_model_sha256,
    )
    validate_checkpoint_scope_audit(value)
    atomic_write_json(args.json_output, value)
    args.markdown_output.write_text(render_checkpoint_scope_markdown(value), encoding="utf-8")
    print(value["status"])
    print(value["audit_sha256"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
