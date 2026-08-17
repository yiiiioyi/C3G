import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/audit_c3g_q2_r1_o15_candidate_equivalence.py"


def load_module():
    spec = importlib.util.spec_from_file_location("o15", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_clopper_pearson_zero_of_thirteen_bounds():
    module = load_module()
    result = module.clopper_pearson(0, 13)
    assert 0.20 < result["one_sided_95_upper"] < 0.21
    assert 0.24 < result["two_sided_95_ci"][1] < 0.25


def test_candidate_outcome_vectors_are_not_all_duplicates():
    module = load_module()
    arms = module.jsonl(module.ARMS)
    grouped = {
        (int(row["canonical_row"]), int(row["candidate_index"])): int(
            row["terminal_success"]
        )
        for row in arms
    }
    parents = sorted({parent for parent, _ in grouped})
    vectors = {
        candidate: tuple(grouped[(parent, candidate)] for parent in parents)
        for candidate in range(1, 8)
    }
    assert len(set(vectors.values())) == 6
    assert sum(a != b for a, b in zip(vectors[1], vectors[3])) == 2
    assert sum(a != b for a, b in zip(vectors[1], vectors[6])) == 2
    assert vectors[2] == vectors[7]
