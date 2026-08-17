from pathlib import Path

from scripts.validate_f6_a_method_lock import validate


ROOT = Path(__file__).resolve().parents[1]


def test_f6_a_method_and_claim_lock_independently_validate() -> None:
    result = validate(ROOT)
    assert result["validation_pass"]
    assert result["status"] == "F6_A_METHOD_LOCK_PASS"
    assert all(result["checks"].values())


def test_f6_a_validator_does_not_import_generator_runner() -> None:
    source = (ROOT / "scripts/validate_f6_a_method_lock.py").read_text()
    assert "f5_task5_family_evaluation" not in source
    assert "f4_task5_generator" not in source
    assert "f6_" not in source.split("def validate", 1)[0]
