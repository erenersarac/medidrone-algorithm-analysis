import math

import pytest

from experiments.analyze import summarize


def test_invalid_costs_not_pooled_and_exact_hits_have_attempted_denominator():
    rows = [dict(instance="tiny", algorithm="ga", budget_seconds=30, parameters="{}",
                 status="ok", cost=100, runtime_seconds=30),
            dict(instance="tiny", algorithm="ga", budget_seconds=30, parameters="{}",
                 status="invalid", cost=None, runtime_seconds=30)]
    result = summarize(rows, {"tiny": {"optimum": 100}})[0]
    assert result["valid"] == 1 and result["attempted"] == 2
    assert result["mean_cost"] == 100 and result["std_cost"] is None
    assert result["optimum_hits"] == 1 and result["mean_gap_percent"] == 0


def test_team_has_no_fake_reference():
    row = dict(instance="team", algorithm="ts", budget_seconds=60, parameters="{}",
               status="ok", cost=3000, runtime_seconds=60)
    result = summarize([row], {})[0]
    assert result["reference"] is None and result["best_gap_percent"] is None


def test_runtime_includes_failed_attempts_but_gap_uses_only_valid_costs():
    base = dict(instance="example", algorithm="ga", budget_seconds=30, parameters="{}")
    rows = [{**base, "status": "ok", "cost": 100, "runtime_seconds": 20},
            {**base, "status": "ok", "cost": 120, "runtime_seconds": 30},
            {**base, "status": "invalid", "cost": None, "runtime_seconds": 10}]
    result = summarize(rows, {"example": {"bks": 100}})[0]
    assert result["best_runtime_seconds"] == 10
    assert result["mean_runtime_seconds"] == 20
    assert result["std_runtime_seconds"] == 10
    assert result["mean_gap_percent"] == 10
    assert result["std_gap_percent"] == pytest.approx(math.sqrt(200))


def test_post_step_resampling_does_not_backfill():
    from experiments.plots import sample_trace
    values = sample_trace([{"elapsed_seconds": 2, "best_cost": 10}, {"elapsed_seconds": 5, "best_cost": 8}], [0, 2, 4, 5, 10])
    assert math.isnan(values[0])
    assert list(values[1:]) == [10, 10, 8, 8]


def test_unequal_algorithm_budgets_cannot_be_summarized_together():
    base = dict(instance="tiny", parameters="{}", status="ok", cost=100, runtime_seconds=30)
    rows = [{**base, "algorithm": "ga", "budget_seconds": 30},
            {**base, "algorithm": "ts", "budget_seconds": 60}]
    with pytest.raises(ValueError, match="equal budgets"):
        summarize(rows, {})
