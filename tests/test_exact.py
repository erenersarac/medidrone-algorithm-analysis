from src.exact import solve_exact
from src.instances import Instance


def test_hand_solved_line_with_two_vehicles():
    instance = Instance("line", ((0, 0), (1, 0), (2, 0), (3, 0)), (0, 1, 1, 1), 2, 2)
    solution, checked = solve_exact(instance)
    assert checked == 6
    assert solution.cost == 8
    assert sorted(c for route in solution.routes for c in route) == [1, 2, 3]


def test_genuinely_infeasible_capacity_packing():
    instance = Instance("packing", ((0, 0), (1, 0), (2, 0), (3, 0)), (0, 6, 6, 6), 10, 2)
    solution, checked = solve_exact(instance)
    assert solution is None and checked == 6
