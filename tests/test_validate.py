import pytest

from src.instances import Instance, write_instance
from src.validate import validate


@pytest.fixture
def fixture(tmp_path):
    instance = Instance("fixture", ((0, 0), (3, 0), (0, 4), (3, 4)), (0, 3, 3, 2), 5, 2)
    path = tmp_path / "fixture.json"
    write_instance(instance, path)
    return instance, path


def test_independent_cost_even_if_solver_matrix_is_corrupted(fixture):
    instance, path = fixture
    instance.distances[0][1] = 100000
    # Route 1: 3+4+5=12; route 2: 4+4=8.
    assert validate(path, ((1, 3), (2,)), 20).valid
    verdict = validate(path, ((1, 3), (2,)), 100017)
    assert not verdict.valid and verdict.cost == 20


@pytest.mark.parametrize("routes,cost", [
    (((1,), (2,)), 14),                 # missing customer
    (((1, 3), (2, 3)), 24),             # duplicate
    (((1, 2), (3,)), 22),               # overloaded
    (((1,), (2,), (3,)), 24),           # excess vehicles
    (((0, 1, 3), (2,)), 20),            # embedded depot
    (((1, 3), (2,), ()), 20),           # empty route
    (((1, 4), (2,)), 20),               # unknown ID
    (((True, 3), (2,)), 20),            # booleans are not IDs
    (((1, 3), (2,)), float("nan")),
    (((1, 3), (2,)), 19),               # incorrect cost
])
def test_reject_corrupted_solutions(fixture, routes, cost):
    _, path = fixture
    assert not validate(path, routes, cost).valid
