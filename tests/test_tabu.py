import random

import pytest

from src.budget import Deadline
from src.instances import Instance, read_instance
from src.moves import RouteState, evaluate_move, nearest_neighbors
from src.tabu import choose_move, solve
from src.validate import validate
from src import clarke_wright, tabu as tabu_module
from src.moves import candidate_moves


CONFIG = {"candidate_count": 5, "tenure_min": 5, "tenure_max": 12}


def test_tabu_clears_fully_blocked_neighborhood():
    instance = read_instance("data/tiny/tiny_7.json")
    state = RouteState([list(range(1, 8))], instance)
    neighbors = nearest_neighbors(instance, 5)
    tabu = {(a, b): 1000 for a in range(8) for b in range(a + 1, 8)}
    move, delta = choose_move(state, neighbors, tabu, 0, 1, -1, Deadline(10))
    assert not tabu
    assert delta == evaluate_move(state, move)


def test_fixed_iterations_repeat_and_return_independently_valid_solution():
    path = "data/benchmarks/A-n32-k5.vrp"
    instance = read_instance(path)
    first = solve(instance, CONFIG, random.Random(42), Deadline(30), max_iters=30)
    second = solve(instance, CONFIG, random.Random(42), Deadline(30), max_iters=30)
    assert first.solution == second.solution
    assert first.iterations == second.iterations == 30
    assert first.reason == "iteration_limit"
    assert validate(path, first.solution.routes, first.solution.cost).valid
    assert all(a.best_cost > b.best_cost for a, b in zip(first.trace, first.trace[1:]))


def test_zero_budget_has_no_fabricated_solution():
    instance = read_instance("data/tiny/tiny_7.json")
    result = solve(instance, CONFIG, random.Random(42), Deadline(0))
    assert result.solution is None and result.trace == ()
    assert result.reason == "no_feasible:time_limit"


def test_tabu_expiry_and_feasible_aspiration(monkeypatch):
    instance = read_instance("data/tiny/tiny_7.json")
    state = RouteState(clarke_wright.solve(instance).routes, instance)
    neighbors = nearest_neighbors(instance, 5)
    move = next(m for m in candidate_moves(state, neighbors)
                if evaluate_move(state, m).added and state.overload + evaluate_move(state, m).overload == 0)
    delta = evaluate_move(state, move)
    monkeypatch.setattr(tabu_module, "candidate_moves", lambda *_: iter([move]))
    active = {edge: 4 for edge in delta.added}
    # A first feasible incumbent overrides active tabu, without clearing memory.
    choose_move(state, neighbors, active, 3, 1, float("inf"), Deadline(10))
    assert active
    # At exactly the expiry selection it is admissible without aspiration.
    choose_move(state, neighbors, active, 4, 1, -1, Deadline(10))
    assert active
    # One selection earlier it is blocked; only the recovery reset exposes it.
    choose_move(state, neighbors, active, 3, 1, -1, Deadline(10))
    assert not active


@pytest.mark.parametrize("config", [{"penalty_initial": True}, {"penalty_min": float("nan")},
                                   {"candidate_count": False}, {"tenure_min": 13}, {"typo": 2}])
def test_bad_config_is_rejected(config):
    with pytest.raises(ValueError):
        tabu_module.resolve_config(config)


def test_penalty_updates_and_compressed_start_are_recorded():
    overloaded = Instance("packing", ((0, 0), (1, 0), (2, 1), (3, 0)), (0, 6, 6, 6), 10, 2)
    result = solve(overloaded, {"penalty_window": 1}, random.Random(42), Deadline(10), max_iters=3)
    assert result.reason == "no_feasible:iteration_limit"
    assert result.diagnostics["compressed_start"] is True
    assert result.diagnostics["cw_routes"] == 3
    assert result.diagnostics["initial_overload"] == 2
    assert result.diagnostics["penalty_final"] == 8
    feasible = Instance("roomy", overloaded.coordinates, (0, 1, 1, 1), 100, 2)
    result = solve(feasible, {"penalty_window": 1}, random.Random(42), Deadline(10), max_iters=3)
    assert result.diagnostics["penalty_final"] == 0.125
    assert result.diagnostics["candidate_evaluations"] > 0


def test_late_move_application_is_not_counted(monkeypatch):
    now = [0.0]
    original = tabu_module.apply_move
    def late_apply(*args, **kwargs):
        original(*args, **kwargs)
        now[0] = 2.0
    monkeypatch.setattr(tabu_module, "apply_move", late_apply)
    result = solve(read_instance("data/tiny/tiny_7.json"), {}, random.Random(42),
                   Deadline(1, clock=lambda: now[0]), max_iters=1)
    assert result.reason == "time_limit" and result.iterations == 0
    assert result.solution and result.trace[-1].elapsed_seconds < 1


def test_no_candidate_error_keeps_initial_solution():
    instance = Instance("one", ((0, 0), (1, 0)), (0, 1), 1, 1)
    result = solve(instance, {}, random.Random(42), Deadline(10), max_iters=1)
    assert result.reason.startswith("error:ValueError: No nontrivial candidate")
    assert result.solution.cost == 2 and result.trace[0].best_cost == 2
