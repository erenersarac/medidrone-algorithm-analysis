import itertools
import math
import random

import pytest

from src.instances import Instance
from src.split import evaluate_tour, minimum_routes, split
from src.budget import BudgetExpired, Deadline


def cut_oracle(tour, instance, limit):
    """Independent exhaustive cuts, computing costs from raw coordinates."""
    best, min_count = math.inf, len(tour)
    for mask in range(1 << (len(tour) - 1)):
        groups, current = [], []
        for i, customer in enumerate(tour):
            current.append(customer)
            if i == len(tour) - 1 or mask & (1 << i):
                groups.append(current)
                current = []
        if any(sum(instance.demands[c] for c in group) > instance.capacity for group in groups):
            continue
        min_count = min(min_count, len(groups))
        if len(groups) > limit:
            continue
        cost = 0
        for group in groups:
            nodes = [0, *group, 0]
            for a, b in zip(nodes, nodes[1:]):
                x, y = instance.coordinates[a]
                xx, yy = instance.coordinates[b]
                distance = math.sqrt((x - xx) ** 2 + (y - yy) ** 2)
                if instance.distance_mode == "EUC_2D":
                    distance = math.floor(distance + 0.5)
                elif (x < 500) != (xx < 500):
                    distance += instance.crossing_penalty
                cost += distance
        best = min(best, cost)
    return best, min_count


@pytest.mark.parametrize("seed", range(25))
def test_split_matches_independent_all_cuts(seed):
    rng = random.Random(seed)
    n = rng.randint(3, 8)
    instance = Instance("cuts", tuple((rng.uniform(450, 550), rng.uniform(0, 100)) for _ in range(n + 1)),
                        (0,) + tuple(rng.randint(1, 7) for _ in range(n)), 10, rng.randint(1, n),
                        "MEDIDRONE" if seed % 2 else "EUC_2D", 150 if seed % 2 else 0)
    tour = list(range(1, n + 1))
    rng.shuffle(tour)
    for limited in (False, True):
        bound = instance.max_vehicles if limited else n
        expected, count = cut_oracle(tour, instance, bound)
        actual = split(tour, instance, limited=limited)
        assert minimum_routes(tour, instance) == count
        if math.isinf(expected):
            assert actual is None
        else:
            assert actual.cost == pytest.approx(expected, abs=1e-9, rel=0)
            assert list(itertools.chain.from_iterable(actual.routes)) == tour
            assert len(actual.routes) <= bound
            assert all(sum(instance.demands[c] for c in r) <= 10 for r in actual.routes)
    score, fast = evaluate_tour(tour, instance)
    slow = split(tour, instance)
    assert (fast is None) == (slow is None)
    if slow:
        assert score[0] == 0
        assert fast.cost == pytest.approx(slow.cost, abs=1e-9, rel=0)
    else:
        assert score[0] == minimum_routes(tour, instance) - instance.max_vehicles


def test_capacity_feasible_order_can_require_too_many_vehicles():
    instance = Instance("packing", ((0, 0), (1, 0), (2, 0), (3, 0), (4, 0)), (0, 6, 6, 4, 4), 10, 2)
    assert split((1, 2, 3, 4), instance) is None
    assert split((1, 3, 2, 4), instance) is not None
    assert evaluate_tour((1, 3, 2, 4), instance)[0] < evaluate_tour((1, 2, 3, 4), instance)[0]


def test_layered_fallback_when_unrestricted_optimum_has_extra_routes():
    # Rounded Euclidean distances need not be metric. Here separate routes cost 2,
    # while their valid one-route combination costs 3.
    instance = Instance("rounding", ((0, 0), (1.49, 0), (0, 0.49)), (0, 1, 1), 2, 1)
    assert len(split((1, 2), instance, limited=False).routes) == 2
    score, result = evaluate_tour((1, 2), instance)
    assert score == (0, 3)
    assert result.routes == ((1, 2),)


def test_bad_permutation():
    instance = Instance("test", ((0, 0), (1, 0), (2, 0)), (0, 1, 1), 2, 1)
    with pytest.raises(ValueError):
        split((1, 1), instance)


def test_decode_counters_count_only_completed_branches():
    packing = Instance("packing", ((0, 0), (1, 0), (2, 0), (3, 0), (4, 0)), (0, 6, 6, 4, 4), 10, 2)
    rounding = Instance("rounding", ((0, 0), (1.49, 0), (0, 0.49)), (0, 1, 1), 2, 1)
    stats = {}
    evaluate_tour((1, 3, 2, 4), packing, stats=stats)
    evaluate_tour((1, 2, 3, 4), packing, stats=stats)
    evaluate_tour((1, 2), rounding, stats=stats)
    assert stats == {"evaluated_tours": 3, "split_fast": 1, "split_infeasible": 1, "split_layered": 1}
    with pytest.raises(BudgetExpired):
        evaluate_tour((1, 2), rounding, Deadline(0), stats=stats)
    assert stats["evaluated_tours"] == 3
