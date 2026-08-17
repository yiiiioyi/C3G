#!/usr/bin/env python3
"""Score pre-S4 frozen selector decisions after the S4 outcome seal opened."""

import argparse
import collections
import hashlib
import json
import os
from pathlib import Path


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_hash(value):
    payload = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def rows(path):
    return [json.loads(line) for line in path.open()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--formal-rows", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    predictions = rows(args.predictions)
    formal = rows(args.formal_rows)
    repeats = collections.defaultdict(list)
    for row in formal:
        repeats[(row["s3_parent_id"], int(row["candidate_index"]))].append(
            bool(row["terminal_success"])
        )
    outcomes = {key: sum(values) >= 2 for key, values in repeats.items()}
    parents = sorted({parent for parent, _ in outcomes})
    assert len(parents) == 54 and len(outcomes) == 54 * 8
    assert all(len(values) == 3 and len(set(values)) == 1 for values in repeats.values())

    decisions = collections.defaultdict(dict)
    for row in predictions:
        assert row["s3_s4_outcome_fields_read"] == 0
        decisions[row["selector"]][row["formal_parent_id"]] = row["formal_candidate_id"]
    assert all(set(mapping) == set(parents) for mapping in decisions.values())

    fixed = {f"C{candidate}": sum(outcomes[(parent, candidate)] for parent in parents)
             for candidate in range(8)}
    selectors = {}
    for selector, mapping in sorted(decisions.items()):
        chosen = {parent: mapping[parent] for parent in parents}
        success = {
            parent: False if chosen[parent] is None else outcomes[(parent, int(chosen[parent]))]
            for parent in parents
        }
        result = {
            "success_parents": sum(success.values()),
            "selection_counts": dict(sorted(collections.Counter(
                "ABSTAIN" if value is None else f"C{int(value)}" for value in chosen.values()
            ).items())),
        }
        for baseline in (1, 2):
            rescue = sum(success[parent] and not outcomes[(parent, baseline)] for parent in parents)
            harm = sum(not success[parent] and outcomes[(parent, baseline)] for parent in parents)
            result[f"relative_to_C{baseline}"] = {
                "rescue": rescue, "harm": harm, "net_rescue": rescue - harm
            }
        selectors[selector] = result

    report = {
        "schema_version": "c3g_post_s4_frozen_selector_prospective_audit_v1",
        "status": "POST_S4_FROZEN_SELECTOR_PROSPECTIVE_AUDIT_COMPLETE",
        "interpretation": (
            "Predictions were frozen with s3_s4_outcome_fields_read=0 before S4; "
            "this audit scores them after the formal outcome seal opened and does not refit."
        ),
        "parents": 54,
        "formal_cells": 432,
        "repeat_stable_cells": 432,
        "fixed_success_parents": fixed,
        "selector_results": selectors,
        "strongest_fixed": {"candidate": "C1", "success_parents": fixed["C1"]},
        "positive_selector_over_c1": [
            name for name, value in selectors.items()
            if value["success_parents"] > fixed["C1"]
        ],
        "counters": {"simulator_reset": 0, "env_step": 0, "provider_request": 0,
                     "candidate_execution": 0, "training": 0},
        "source_sha256": {"predictions": file_hash(args.predictions),
                          "formal_rows": file_hash(args.formal_rows)},
    }
    report["report_sha256"] = canonical_hash(report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name("." + args.output.name + ".tmp")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, args.output)


if __name__ == "__main__":
    main()
