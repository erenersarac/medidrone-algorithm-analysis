import math
import random

import pytest

from src.instances import Instance
from src.moves import Move, RouteState, apply_move, candidate_moves, evaluate_move, nearest_neighbors


def raw_cost(routes, coordinates, penalty):
    total = 0.0
    for route in routes:
        nodes = [0, *route, 0]
        for i, j in zip(nodes, nodes[1:]):
            x, y = coordinates[i]
            xx, yy = coordinates[j]
            total += math.sqrt((x - xx) ** 2 + (y - yy) ** 2)
            if (x < 500) != (xx < 500):
                total += penalty
    return total


@pytest.mark.parametrize("seed", range(12))
def test_all_four_delta_families_and_state_updates(seed):
    rng = random.Random(seed)
    instance = Instance("moves", tuple((rng.uniform(0, 1000), rng.uniform(0, 1000)) for _ in range(10)),
                        (0,) + tuple(rng.randint(1, 10) for _ in range(9)), 15, 4, "MEDIDRONE", 150)
    routes = [[1, 2, 3, 4], [5, 6, 7], [8, 9], []]
    state = RouteState(routes, instance)
    moves = list(candidate_moves(state, nearest_neighbors(instance, instance.n)))
    # Test all cut positions, including empty tails/routes, beyond candidate restriction.
    for r in range(4):
        for s in range(r + 1, 4):
            for i in range(len(routes[r]) + 1):
                for j in range(len(routes[s]) + 1):
                    if (i, j) != (0, 0) and (i, j) != (len(routes[r]), len(routes[s])):
                        moves.append(Move("two_opt_star", r, i, s, j))
    assert {m.kind for m in moves} == {"relocate", "swap", "two_opt", "two_opt_star"}
    for move in moves:
        current = RouteState(routes, instance)
        before = raw_cost(current.routes, instance.coordinates, 150)
        before_overload = sum(max(0, sum(instance.demands[c] for c in r) - 15) for r in current.routes)
        delta = evaluate_move(current, move)
        apply_move(current, move, delta)
        after = raw_cost(current.routes, instance.coordinates, 150)
        after_overload = sum(max(0, sum(instance.demands[c] for c in r) - 15) for r in current.routes)
        assert delta.distance == pytest.approx(after - before, abs=1e-9, rel=1e-12)
        assert delta.overload == after_overload - before_overload
        assert current.cost == pytest.approx(after, abs=1e-9, rel=1e-12)
        assert current.overload == after_overload
        assert sorted(c for r in current.routes for c in r) == list(range(1, 10))
        for rid, route in enumerate(current.routes):
            assert current.loads[rid] == sum(instance.demands[c] for c in route)
            for pos, c in enumerate(route):
                assert current.route_of[c] == rid and current.pos_of[c] == pos
            assert current.prefix[rid] == [sum(instance.demands[c] for c in route[:i]) for i in range(len(route) + 1)]


def test_random_sequence_preserves_cached_state():
    instance = Instance("moves", tuple((i * 80, i % 3 * 50) for i in range(10)),
                        (0,) + (4,) * 9, 12, 4, "MEDIDRONE", 150)
    state = RouteState([[1, 2, 3], [4, 5, 6], [7, 8, 9]], instance)
    neighbors, rng = nearest_neighbors(instance, 8), random.Random(42)
    for _ in range(500):
        move = rng.choice(list(candidate_moves(state, neighbors)))
        apply_move(state, move)
        assert state.cost == pytest.approx(raw_cost(state.routes, instance.coordinates, 150), rel=1e-12, abs=1e-8)
        assert state.overload == sum(max(0, sum(instance.demands[c] for c in r) - 12) for r in state.routes)


def test_asymmetric_nearest_pair_keeps_swap_and_tail_moves():
    instance = Instance("asymmetric", ((0, 0), (0, 1), (1, 1), (10, 1)), (0, 1, 1, 1), 3, 2)
    state = RouteState([[1, 2], [3]], instance)
    neighbors = nearest_neighbors(instance, 1)
    assert neighbors == [[], [2], [1], [2]]
    moves = list(candidate_moves(state, neighbors))
    swaps = [frozenset((state.routes[m.r][m.i], state.routes[m.s][m.j]))
             for m in moves if m.kind == "swap"]
    assert swaps.count(frozenset((2, 3))) == 1
    assert swaps.count(frozenset((1, 2))) == 1
    assert any(m.kind == "two_opt_star" for m in moves)
