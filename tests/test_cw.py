from pathlib import Path

import pytest

from src.clarke_wright import compress_for_tabu, solve
from src.instances import Instance, read_instance
from src.solution import route_load, total_cost


@pytest.mark.parametrize("path", sorted(Path("data/benchmarks").glob("*.vrp")))
def test_deterministic_capacity_feasible_baseline(path):
    instance = read_instance(path)
    a, b = solve(instance), solve(instance)
    assert a == b
    assert sorted(c for route in a.routes for c in route) == list(range(1, instance.n + 1))
    assert all(route_load(r, instance) <= instance.capacity for r in a.routes)
    assert total_cost(a.routes, instance) == a.cost
    compressed = compress_for_tabu(a, instance)
    assert len(compressed) <= instance.max_vehicles
    assert sorted(c for r in compressed for c in r) == list(range(1, instance.n + 1))


def test_excess_fleet_not_hidden():
    instance = Instance("test", ((0, 0), (1, 0), (2, 0), (3, 0)), (0, 6, 6, 6), 10, 2)
    solution = solve(instance)
    assert len(solution.routes) == 3
    start = compress_for_tabu(solution, instance)
    assert len(start) == 2
    assert max(route_load(r, instance) for r in start) > instance.capacity
