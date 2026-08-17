import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("f6_r2_c2_supervisor", ROOT / "scripts/supervise_f6_r2_c2_world_then_residual.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def fixture():
    launcher = {"exit_code": 1, "completed_branch_count": 144, "operation": "c2_world_recovery"}
    completion = {"status": "F6_R2_C2_WORLD_COMPLETE", "formal_branch_rows": 144, "preserved_prefix_rows": 3, "rerun_prefix_rows": 0}
    return launcher, completion


def classify(**overrides):
    _, completion = fixture()
    values = {
        "wrapper_exit_code": 1,
        "stdout": "[robosuite WARNING] warning\nF6_R2_C2_WORLD_COMPLETE\n",
        "stderr": "/usr/bin/xvfb-run: line 186: kill: (1) - No such process\n",
        "completion": completion,
        "branch_count": 144,
        "manifest_exact": True,
        "final_output_tmp_contamination": False,
        "service_identity_exact": True,
        "independent_validator_pass": True,
        "publication_completed_at": 10.0,
        "wrapper_cleanup_observed_at": 11.0,
        "wrapper_exited_during_workload": False,
    }
    values.update(overrides)
    return MODULE.classify_family_completion(**values)


def test_specific_xvfb_cleanup_exit_is_accepted() -> None:
    launcher, completion = fixture()
    assert MODULE.cleanup_exit_is_specific(launcher, "F6_R2_C2_WORLD_COMPLETE\n", "/usr/bin/xvfb-run: line 186: kill: (1) - No such process\n", completion)
    realistic_stdout = "[robosuite WARNING] warning\nLocal assets not found. Downloading from HuggingFace Hub...\nAssets already downloaded at /tmp/assets\nF6_R2_C2_WORLD_COMPLETE\n"
    assert MODULE.cleanup_exit_is_specific(launcher, realistic_stdout, "/usr/bin/xvfb-run: line 186: kill: (1) - No such process\n", completion)


def test_python_or_scientific_failure_is_never_accepted() -> None:
    launcher, completion = fixture()
    assert not MODULE.cleanup_exit_is_specific(launcher, "F6_R2_C2_WORLD_COMPLETE\n", "Traceback: ValueError\n", completion)
    completion["rerun_prefix_rows"] = 1
    assert not MODULE.cleanup_exit_is_specific(launcher, "F6_R2_C2_WORLD_COMPLETE\n", "/usr/bin/xvfb-run: line 186: kill: (1) - No such process\n", completion)


def test_old_residual_requires_explicit_supervisor_flag() -> None:
    source = (ROOT / "scripts/supervise_f6_r2_c2_world_then_residual.py").read_text()
    assert "--allow-old-residual" in source
    assert "WORLD_ACCEPTED_NO_RERUN_OLD_RESIDUAL_AUTHORIZED_NOT_RUN" in source


def test_python_pass_complete_known_cleanup_is_accepted() -> None:
    result = classify()
    assert result["accepted"] and result["python_runner_exit"] == "PASS" and result["scientific_publication_status"] == "COMPLETE" and result["wrapper_cleanup_exit"] == "KNOWN_XVFB_ALREADY_EXITED_PID_WARNING"


def test_python_fail_with_cleanup_is_rejected() -> None:
    assert not classify(stdout="Traceback: failure\n")["accepted"]


def test_branch_143_is_rejected() -> None:
    assert not classify(branch_count=143)["accepted"]


def test_manifest_mismatch_is_rejected() -> None:
    assert not classify(manifest_exact=False)["accepted"]


def test_tmp_contamination_is_rejected() -> None:
    assert not classify(final_output_tmp_contamination=True)["accepted"]


def test_unknown_stderr_is_rejected() -> None:
    assert not classify(stderr="unknown wrapper failure\n")["accepted"]


def test_service_identity_drift_is_rejected() -> None:
    assert not classify(service_identity_exact=False)["accepted"]


def test_cleanup_during_workload_is_rejected() -> None:
    assert not classify(publication_completed_at=12.0, wrapper_cleanup_observed_at=11.0, wrapper_exited_during_workload=True)["accepted"]


def test_wrapper_zero_and_python_pass_is_accepted() -> None:
    result = classify(wrapper_exit_code=0, stderr="", wrapper_cleanup_observed_at=10.0)
    assert result["accepted"] and result["wrapper_cleanup_exit"] == "PASS"


def test_original_world_artifact_hashes_are_immutable() -> None:
    import hashlib
    out = ROOT / "outputs/f6_r2_task5_geometry_generalization"
    assert hashlib.sha256((out / "c2_world_completion.json").read_bytes()).hexdigest() == "4cfaffe23bda2df8adb8e7388abb9dc420559a3d4315c10f70a37ba01d5808cc"
    assert hashlib.sha256((out / "c2_world_branch_rows.jsonl").read_bytes()).hexdigest() == "b8e9a614bc6a52699554ad5295097cd1527da9ce8e2f5754f3d4acb17152860c"
