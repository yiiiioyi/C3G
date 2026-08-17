#!/usr/bin/env python3
"""Independent recomputation for the post-S4 frozen-selector audit."""

import argparse
import collections
import hashlib
import json
import os
from pathlib import Path


def load_rows(path):
    with path.open() as stream:
        return [json.loads(line) for line in stream]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def self_hash(value):
    body = dict(value)
    body.pop("report_sha256", None)
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--formal-rows", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    published = json.loads(args.report.read_text())
    formal = load_rows(args.formal_rows)
    predictions = load_rows(args.predictions)
    grouped = collections.defaultdict(list)
    for row in formal:
        grouped[(row["s3_parent_id"], int(row["candidate_index"]))].append(
            bool(row["terminal_success"])
        )
    outcome = {key: sum(values) >= 2 for key, values in grouped.items()}
    parents = sorted({key[0] for key in grouped})
    decision = collections.defaultdict(dict)
    for row in predictions:
        decision[row["selector"]][row["formal_parent_id"]] = row["formal_candidate_id"]
    recomputed = {}
    for name, mapping in sorted(decision.items()):
        successes = [False if mapping[parent] is None else outcome[(parent, int(mapping[parent]))]
                     for parent in parents]
        recomputed[name] = sum(successes)
    expected = {name: value["success_parents"]
                for name, value in published["selector_results"].items()}
    checks = {
        "report_self_hash": published["report_sha256"] == self_hash(published),
        "sources_exact": published["source_sha256"] == {
            "predictions": digest(args.predictions), "formal_rows": digest(args.formal_rows)},
        "shape_54x8x3": len(parents) == 54 and len(formal) == 1296 and len(grouped) == 432,
        "repeat_stability_432": all(len(values) == 3 and len(set(values)) == 1
                                    for values in grouped.values()),
        "predictions_frozen_blind": len(predictions) == 270 and
                                    all(row["s3_s4_outcome_fields_read"] == 0 for row in predictions),
        "selector_successes_exact": recomputed == expected,
        "strongest_fixed_c1_51": sum(outcome[(parent, 1)] for parent in parents) == 51,
        "no_selector_exceeds_c1": not published["positive_selector_over_c1"] and
                                  max(recomputed.values()) < 51,
        "no_new_execution_or_training": all(value == 0 for value in published["counters"].values()),
    }
    result = {
        "schema_version": "c3g_post_s4_frozen_selector_prospective_audit_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks_passed": sum(checks.values()), "checks_total": len(checks),
        "checks": checks, "recomputed_success_parents": recomputed,
        "audited_report_sha256": digest(args.report),
    }
    temporary = args.output.with_name("." + args.output.name + ".tmp")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    os.replace(temporary, args.output)
    raise SystemExit(0 if result["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
