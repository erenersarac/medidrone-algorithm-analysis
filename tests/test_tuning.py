import pytest

from experiments.tune import rank_candidates


def rows(small, large, invalid=False):
    return [{"instance": name, "seed": 1001, "budget_seconds": 10,
             "status": "invalid" if invalid and name == "small" else "ok",
             "cost": cost if not (invalid and name == "small") else None}
            for name, cost in [("small", small), ("large", large)]]


def test_normalization_gives_both_instances_equal_weight():
    winner, _ = rank_candidates({"a": rows(100, 12000), "b": rows(110, 10000)})
    assert winner == "b"
    winner, _ = rank_candidates({"a": rows(100, 120), "b": rows(110, 100)})
    assert winner == "b"


def test_feasibility_precedes_cost():
    winner, _ = rank_candidates({"a": rows(100, 100), "b": rows(1, 1, invalid=True)})
    assert winner == "a"


def test_tie_keeps_baseline():
    winner, _ = rank_candidates({"candidate": rows(10, 20), "baseline": rows(10, 20)}, "baseline")
    assert winner == "baseline"


def test_unequal_schedules_are_rejected():
    with pytest.raises(ValueError, match="schedules"):
        rank_candidates({"a": rows(10, 20), "b": rows(10, 20)[:1]})
