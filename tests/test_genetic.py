import random

import pytest

from src import genetic
from src.budget import Deadline
from src.genetic import DEFAULT_CONFIG, mutate, order_crossover, resolve_config, solve
from src.instances import Instance, read_instance
from src.validate import validate


def test_operators_preserve_customer_permutation():
    rng = random.Random(7)
    for n in range(1, 30):
        a = tuple(range(1, n + 1))
        for _ in range(20):
            b = tuple(rng.sample(a, n))
            child = mutate(order_crossover(a, b, rng), rng)
            assert tuple(sorted(child)) == a


def test_fixed_generation_repeatability_and_feasible_trace():
    path = "data/tiny/tiny_8.json"
    instance = read_instance(path)
    config = {"population_size": 12, "elite_count": 2, "attempt_factor": 5}
    a = solve(instance, config, random.Random(42), Deadline(10), max_iters=10)
    b = solve(instance, config, random.Random(42), Deadline(10), max_iters=10)
    assert a.solution == b.solution
    assert a.iterations == b.iterations == 10
    assert a.reason == "iteration_limit"
    assert validate(path, a.solution.routes, a.solution.cost).valid
    assert a.solution.cost == a.trace[-1].best_cost
    assert all(x.best_cost > y.best_cost for x, y in zip(a.trace, a.trace[1:]))


def test_zero_budget():
    instance = read_instance("data/tiny/tiny_7.json")
    result = solve(instance, {}, random.Random(1), Deadline(0))
    assert result.solution is None and result.trace == ()


@pytest.mark.parametrize("config", [{"mutation_rate": True}, {"crossover_rate": float("nan")},
                                   {"population_size": False}, {"attempt_factor": 0}, {"typo": 2}])
def test_bad_config_is_rejected(config):
    with pytest.raises(ValueError):
        resolve_config(config)


def test_resolved_defaults_and_bounded_small_population():
    settings = resolve_config({"population_size": 3})
    assert settings == {**DEFAULT_CONFIG, "population_size": 3}
    instance = Instance("two", ((0, 0), (1, 0), (2, 0)), (0, 1, 1), 2, 1)
    result = solve(instance, {"attempt_factor": 1}, random.Random(42), Deadline(10), max_iters=0)
    assert result.reason == "iteration_limit"
    assert result.diagnostics["population_initial"] == result.diagnostics["population_final"] == 2
    assert result.diagnostics["population_min"] == 2
    assert result.diagnostics["evaluated_tours"] == 2
    assert result.diagnostics["duplicate_attempts"] > 0


def test_late_duplicate_attempt_does_not_count_a_completed_generation(monkeypatch):
    instance = Instance("two", ((0, 0), (1, 0), (2, 0)), (0, 1, 1), 2, 1)
    now, calls = [0.0], [0]
    def late_duplicate(tour, rng):
        calls[0] += 1
        if calls[0] == 3:
            now[0] = 2.0
        return (1, 2)
    monkeypatch.setattr(genetic, "mutate", late_duplicate)
    result = solve(instance, {"population_size": 3, "elite_count": 1, "attempt_factor": 1,
                              "crossover_rate": 0, "mutation_rate": 1}, random.Random(42),
                   Deadline(1, clock=lambda: now[0]), max_iters=1)
    assert result.reason == "time_limit" and result.iterations == 0
    assert result.solution is not None and result.trace[-1].elapsed_seconds < 1


def test_decoder_error_retains_prior_feasible_incumbent_and_trace(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("injected decoder failure")
    monkeypatch.setattr(genetic, "evaluate_tour", fail)
    path = "data/tiny/tiny_7.json"
    result = solve(read_instance(path), {}, random.Random(42), Deadline(10))
    assert result.reason == "error:RuntimeError: injected decoder failure"
    assert result.solution and result.trace
    assert validate(path, result.solution.routes, result.solution.cost).valid
