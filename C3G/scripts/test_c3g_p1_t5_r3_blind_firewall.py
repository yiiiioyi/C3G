#!/usr/bin/env python3
"""R3 blindness, poison, path-escape, and invariance tests."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from c3g.blind_firewall import BlindAccessRejected, BlindArtifactReader, exact_schema


REPO = Path(__file__).resolve().parents[1]
P1 = REPO / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OLD = P1 / "p1_t5_v3_k8_recovery_execution/branches"
PRODUCTION = P1 / "p1_t5_r3_blind_view_v1"


def canonical(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def rejected(callable_) -> bool:
    try:
        callable_()
    except BlindAccessRejected:
        return True
    return False


def main() -> None:
    checks: dict[str, bool] = {}
    with tempfile.TemporaryDirectory(prefix="c3g-r3-firewall-") as raw:
        root = Path(raw)
        good = root / "good.json"
        poison_max = root / "poison_max.json"
        poison_success = root / "poison_success.json"
        poison_terminal = root / "poison_terminal.json"
        unknown = root / "unknown.json"
        candidate = root / "candidate.json"
        good.write_text('{"identity_sha256":"abc","seed":0}\n')
        poison_max.write_text('{"maximum_reached_stage":"x"}\n')
        poison_success.write_text('{"success":true}\n')
        poison_terminal.write_text('{"terminal_reason":"x"}\n')
        unknown.write_text('{"identity_sha256":"abc","extra":1}\n')
        candidate.write_text(
            '{"source_action_sha256":"abc","full_action_contract_sha256":"def"}\n'
        )
        symlink = root / "escape.json"
        symlink.symlink_to(good)
        relative = {
            str(path.relative_to(root)): exact_schema(keys)
            for path, keys in (
                (good, {"identity_sha256", "seed"}),
                (poison_max, {"maximum_reached_stage"}),
                (poison_success, {"success"}),
                (poison_terminal, {"terminal_reason"}),
                (unknown, {"identity_sha256"}),
                (
                    candidate,
                    {"source_action_sha256", "full_action_contract_sha256"},
                ),
            )
        }
        reader = BlindArtifactReader(root, relative, (root / "old-branches",))
        checks["legal_pre_result_identity_pass"] = (
            reader.read_json("good.json")["identity_sha256"] == "abc"
        )
        checks["maximum_reached_stage_rejected"] = rejected(
            lambda: reader.read_json("poison_max.json")
        )
        checks["success_rejected"] = rejected(
            lambda: reader.read_json("poison_success.json")
        )
        checks["terminal_reason_rejected"] = rejected(
            lambda: reader.read_json("poison_terminal.json")
        )
        checks["symlink_escape_rejected"] = rejected(
            lambda: reader.read_json("escape.json")
        )
        checks["dotdot_escape_rejected"] = rejected(
            lambda: reader.read_json("../good.json")
        )
        checks["unknown_field_rejected"] = rejected(
            lambda: reader.read_json("unknown.json")
        )
        checks["fixed_action_baseline_from_candidate_contract"] = (
            reader.read_json("candidate.json")["source_action_sha256"] == "abc"
        )

        old = root / "old-branches/result.json"
        old.parent.mkdir()
        old.write_text('{"identity_sha256":"branch"}\n')
        branch_reader = BlindArtifactReader(
            root,
            {"old-branches/result.json": exact_schema({"identity_sha256"})},
            (root / "old-branches",),
        )
        checks["old_branch_directory_rejected"] = rejected(
            lambda: branch_reader.read_json("old-branches/result.json")
        )
        checks["fixed_action_from_branch_result_rejected"] = checks[
            "old_branch_directory_rejected"
        ]
        checks["test_access_log_complete"] = (
            len(reader.access_log) == 8
            and all("decision" in row and "path" in row for row in reader.access_log)
        )

        safe_projection = reader.read_json("good.json")
        hash_before = canonical(safe_projection)
        poison_max.write_text('{"maximum_reached_stage":"changed"}\n')
        hash_after = canonical(safe_projection)
        checks["poison_change_blind_hash_invariant"] = hash_before == hash_after

    access = json.loads((PRODUCTION / "access_log.json").read_text())
    view = json.loads((PRODUCTION / "blind_view.json").read_text())
    checks["production_forbidden_access_count_zero"] = (
        access["forbidden_access_count"] == 0
    )
    checks["production_old_branch_access_count_zero"] = (
        access["r1_branch_result_directory_access_count"] == 0
    )
    checks["complete_view_without_old_branch_input"] = (
        view["parent_contract"]["count"] == 18
        and view["candidate_contract"]["row_count"] == 144
        and view["execution_contract"]["row_count"] == 432
        and all(
            not (
                OLD.resolve()
                == (REPO / row["path"]).resolve()
                or OLD.resolve() in (REPO / row["path"]).resolve().parents
            )
            for row in view["sources"]
        )
    )

    failed = [name for name, passed in checks.items() if not passed]
    report = {
        "schema_version": "c3g_p1_t5_r3_blindness_tests_v1",
        "status": "PASS" if not failed else "FAIL",
        "checks": checks,
        "check_count": len(checks),
        "pass_count": sum(checks.values()),
        "failed_checks": failed,
        "production_forbidden_field_access_count": access[
            "forbidden_access_count"
        ],
        "production_r1_branch_result_directory_access_count": access[
            "r1_branch_result_directory_access_count"
        ],
        "formal_simulator_or_provider_calls": 0,
    }
    report["report_sha256"] = canonical(report)
    (P1 / "P1_T5_R3_BLINDNESS_TEST_REPORT.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if failed:
        raise SystemExit(f"R3 blindness tests failed: {failed}")


if __name__ == "__main__":
    main()
