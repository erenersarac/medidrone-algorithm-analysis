import itertools
import json
import math
from pathlib import Path

import pytest

from src.instances import Instance, generate_instance, read_instance, read_reference_solution, write_instance
from src.solution import crossings, total_cost
from src.validate import validate


@pytest.mark.parametrize("name,n,k,cost", [
    ("A-n32-k5", 31, 5, 784), ("A-n45-k6", 44, 6, 944),
    ("A-n60-k9", 59, 9, 1354), ("A-n80-k10", 79, 10, 1763),
])
def test_official_reference_routes(name, n, k, cost):
    path = Path("data/benchmarks") / f"{name}.vrp"
    instance = read_instance(path)
    routes, reference_cost = read_reference_solution(path.with_suffix(".sol"))
    assert (instance.n, instance.capacity, instance.max_vehicles) == (n, 100, k)
    assert len(routes) == k
    assert total_cost(routes, instance) == reference_cost == cost
    assert validate(path, routes, reference_cost).valid


def test_half_rounding_and_unrounded_crossings():
    rounded = Instance("test", ((0, 0), (2.5, 0)), (0, 1), 1, 1)
    assert rounded.distances[0][1] == 3  # Python round(2.5) would give 2.
    team = Instance("team", ((500, 500), (499, 499)), (0, 1), 1, 1, "MEDIDRONE", 150)
    assert team.distances[0][1] == pytest.approx(math.sqrt(2) + 150)
    assert crossings((1,), team) == 2
    assert team.sides == (1, 0)


def test_generation_roundtrip_and_metric(tmp_path):
    a = generate_instance(100, 123, purpose="development")
    b = generate_instance(100, 123, purpose="development")
    assert a == b
    assert a.n == 100 and a.metadata["uniform_count"] == 20
    assert 0 in a.sides and 1 in a.sides
    assert all(0 <= value <= 1000 for point in a.coordinates for value in point)
    path = tmp_path / "instance.json"
    write_instance(a, path)
    assert read_instance(path) == a
    tiny = generate_instance(9, 42)
    d = tiny.distances
    for i, j, k in itertools.product(range(10), repeat=3):
        assert d[i][k] <= d[i][j] + d[j][k] + 1e-9
    data = json.loads(path.read_text())
    data["sides"][0] = 0
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="sides"):
        read_instance(path)


def test_missing_team_seed_is_not_silently_replaced():
    with pytest.raises(ValueError, match="seed"):
        generate_instance(100, None, purpose="team")


@pytest.mark.parametrize("replacement", ["EDGE_WEIGHT_TYPE : EXPLICIT", "CAPACITY : 0", "DIMENSION : 33"])
def test_bad_benchmark_headers(tmp_path, replacement):
    source = Path("data/benchmarks/A-n32-k5.vrp").read_text()
    key = replacement.split(":")[0].strip()
    rows = [replacement if line.split(":")[0].strip() == key else line for line in source.splitlines()]
    path = tmp_path / "A-n32-k5.vrp"
    path.write_text("\n".join(rows))
    with pytest.raises(ValueError):
        read_instance(path)
    assert not validate(path, ((1,),), 0).valid


def test_nonfirst_depot_and_unordered_ids(tmp_path):
    path = tmp_path / "fixture-k1.vrp"
    path.write_text("""NAME : fixture-k1
TYPE : CVRP
DIMENSION : 3
EDGE_WEIGHT_TYPE : EUC_2D
CAPACITY : 10
NODE_COORD_SECTION
30 3 4
10 0 0
20 6 8
DEMAND_SECTION
20 2
30 0
10 1
DEPOT_SECTION
30
-1
EOF
""")
    instance = read_instance(path)
    assert instance.original_ids == (30, 10, 20)
    assert instance.demands == (0, 1, 2)
    assert total_cost(((1, 2),), instance) == 20
    assert validate(path, ((1, 2),), 20).valid
