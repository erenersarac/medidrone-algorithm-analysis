"""Read CVRPLIB data and generate reproducible Euclidean delivery instances."""

import argparse
import json
import math
import random
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Instance:
    name: str
    coordinates: tuple[tuple[float, float], ...]
    demands: tuple[int, ...]
    capacity: int
    max_vehicles: int
    distance_mode: str = "EUC_2D"
    crossing_penalty: float = 0.0
    original_ids: tuple[int, ...] = ()
    metadata: dict = field(default_factory=dict, compare=False)
    distances: list[list[float]] = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        coordinates = tuple(tuple(point) for point in self.coordinates)
        demands = tuple(self.demands)
        object.__setattr__(self, "coordinates", coordinates)
        object.__setattr__(self, "demands", demands)
        if len(coordinates) < 2 or len(demands) != len(coordinates):
            raise ValueError("Coordinates and demands must include one depot and customers.")
        if any(len(p) != 2 or any(isinstance(x, bool) or not isinstance(x, (int, float))
                                 or not math.isfinite(x) for x in p) for p in coordinates):
            raise ValueError("Coordinates must be finite numeric pairs.")
        if type(self.capacity) is not int or self.capacity <= 0:
            raise ValueError("Capacity must be a positive integer.")
        if type(self.max_vehicles) is not int or self.max_vehicles <= 0:
            raise ValueError("Fleet size must be a positive integer.")
        if any(type(q) is not int for q in demands) or demands[0] != 0:
            raise ValueError("Demands must be integers and depot demand must be zero.")
        if any(q <= 0 or q > self.capacity for q in demands[1:]):
            raise ValueError("Customer demands must be between 1 and capacity.")
        if self.distance_mode not in {"EUC_2D", "MEDIDRONE"}:
            raise ValueError(f"Unsupported distance mode: {self.distance_mode}")
        if (isinstance(self.crossing_penalty, bool)
                or not isinstance(self.crossing_penalty, (int, float))
                or not math.isfinite(self.crossing_penalty) or self.crossing_penalty < 0):
            raise ValueError("Crossing penalty must be finite and nonnegative.")
        if self.distance_mode == "EUC_2D" and self.crossing_penalty != 0:
            raise ValueError("EUC_2D does not include a crossing penalty.")
        ids = tuple(self.original_ids) or tuple(range(len(coordinates)))
        if len(ids) != len(coordinates) or len(set(ids)) != len(ids):
            raise ValueError("Original node IDs must be unique and match the dimension.")
        if any(type(i) is not int for i in ids):
            raise ValueError("Node IDs must be integers.")
        object.__setattr__(self, "original_ids", ids)
        matrix = [[0] * len(coordinates) for _ in coordinates]
        for i, (x, y) in enumerate(coordinates):
            for j in range(i):
                xx, yy = coordinates[j]
                value = math.hypot(x - xx, y - yy)
                if self.distance_mode == "EUC_2D":
                    value = int(value + 0.5)
                elif (x >= 500) != (xx >= 500):
                    value += self.crossing_penalty
                if not math.isfinite(value):
                    raise ValueError("Coordinate differences produced a nonfinite distance.")
                matrix[i][j] = matrix[j][i] = value
        object.__setattr__(self, "distances", matrix)

    @property
    def n(self):
        return len(self.demands) - 1

    @property
    def sides(self):
        return tuple(int(x >= 500) for x, _ in self.coordinates)


def read_instance(path):
    path = Path(path)
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text())
        instance = Instance(
            name=data["name"], coordinates=data["coordinates"], demands=data["demands"],
            capacity=data["capacity"], max_vehicles=data["max_vehicles"],
            distance_mode=data["distance_mode"], crossing_penalty=data.get("crossing_penalty", 0),
            original_ids=data.get("original_ids", ()), metadata=data.get("metadata", {}),
        )
        if "sides" in data and (any(type(s) is not int for s in data["sides"])
                                or tuple(data["sides"]) != instance.sides):
            raise ValueError("Stored sides disagree with coordinates.")
        return instance
    return read_vrp(path)


def read_vrp(path):
    """Support the explicit coordinate/demand sections used by Augerat Set A."""
    path = Path(path)
    headers, coordinates, demands, depots = {}, {}, {}, []
    section = None
    depot_ended = False
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        if line == "EOF":
            break
        if line.endswith("_SECTION"):
            if line not in {"NODE_COORD_SECTION", "DEMAND_SECTION", "DEPOT_SECTION"}:
                raise ValueError(f"Unsupported section: {line}")
            section = line
            continue
        if section == "NODE_COORD_SECTION":
            node, x, y = line.split()
            node = int(node)
            if node in coordinates:
                raise ValueError("Duplicate coordinate node.")
            coordinates[node] = (float(x), float(y))
        elif section == "DEMAND_SECTION":
            node, demand = map(int, line.split())
            if node in demands:
                raise ValueError("Duplicate demand node.")
            demands[node] = demand
        elif section == "DEPOT_SECTION":
            for token in line.split():
                if depot_ended:
                    raise ValueError("Data after depot terminator.")
                if token == "-1":
                    depot_ended = True
                else:
                    depots.append(int(token))
        else:
            key, separator, value = line.partition(":")
            if not separator:
                parts = line.split(maxsplit=1)
                if len(parts) != 2:
                    raise ValueError(f"Malformed header: {line}")
                key, value = parts
            key, value = key.strip(), value.strip()
            if key in headers and key != "COMMENT":
                raise ValueError(f"Duplicate header: {key}")
            headers[key] = value
    if headers.get("TYPE") != "CVRP" or headers.get("EDGE_WEIGHT_TYPE") != "EUC_2D":
        raise ValueError("Only CVRP with EUC_2D weights is supported.")
    dimension = int(headers["DIMENSION"])
    if len(coordinates) != dimension or coordinates.keys() != demands.keys():
        raise ValueError("Dimension or coordinate/demand IDs do not match.")
    if not depot_ended or len(depots) != 1 or depots[0] not in coordinates:
        raise ValueError("Exactly one declared depot and its terminator are required.")
    name = headers["NAME"]
    fleet = re.search(r"-k(\d+)$", name)
    if not fleet:
        raise ValueError("Instance NAME must specify the fleet as -kN.")
    k = int(fleet.group(1))
    file_fleet = re.search(r"-k(\d+)$", path.stem)
    if file_fleet and int(file_fleet.group(1)) != k:
        raise ValueError("Filename and NAME disagree on fleet size.")
    comment_fleet = re.search(r"No of trucks:\s*(\d+)", headers.get("COMMENT", ""))
    if comment_fleet and int(comment_fleet.group(1)) != k:
        raise ValueError("COMMENT and NAME disagree on fleet size.")
    ids = (depots[0],) + tuple(sorted(set(coordinates) - set(depots)))
    return Instance(name, tuple(coordinates[i] for i in ids), tuple(demands[i] for i in ids),
                    int(headers["CAPACITY"]), k, original_ids=ids)


def instance_data(instance):
    """Serializable input fields, without the derived distance matrix."""
    return {
        "name": instance.name, "coordinates": instance.coordinates,
        "demands": instance.demands, "capacity": instance.capacity,
        "max_vehicles": instance.max_vehicles, "distance_mode": instance.distance_mode,
        "crossing_penalty": instance.crossing_penalty, "sides": instance.sides,
        "original_ids": instance.original_ids, "metadata": instance.metadata,
    }


def write_instance(instance, path):
    data = instance_data(instance)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def generate_instance(n, seed, *, name="development", purpose="development", penalty=150):
    """Five alternating-side Gaussian clusters and 20% uniform customers."""
    if type(seed) is not int or type(n) is not int or n < 1:
        raise ValueError("An explicit integer seed and positive customer count are required.")
    if purpose not in {"development", "tiny", "tuning", "scaling", "team"}:
        raise ValueError("Unknown dataset purpose.")
    if purpose == "team" and n != 100:
        raise ValueError("The final team instance must have 100 customers.")
    rng = random.Random(seed)
    centers = [(rng.uniform(100, 400) if i % 2 == 0 else rng.uniform(600, 900),
                rng.uniform(100, 900)) for i in range(5)]
    uniform_count = int(0.2 * n + 0.5)
    coordinates = [(500.0, 500.0)]
    for i in range(n - uniform_count):
        cx, cy = centers[i % 5]
        while True:
            x, y = rng.gauss(cx, 60), rng.gauss(cy, 60)
            if 0 <= x <= 1000 and 0 <= y <= 1000:
                coordinates.append((x, y))
                break
    coordinates.extend((rng.uniform(0, 1000), rng.uniform(0, 1000))
                       for _ in range(uniform_count))
    customers = coordinates[1:]
    rng.shuffle(customers)
    coordinates = [coordinates[0], *customers]
    demands = (0,) + tuple(rng.randint(1, 30) for _ in range(n))
    metadata = {"seed": seed, "purpose": purpose, "cluster_count": 5,
                "cluster_centers": centers, "cluster_stddev": 60,
                "uniform_count": uniform_count, "boundary_rule": "rejection sampling"}
    return Instance(name, tuple(coordinates), demands, 100,
                    (sum(demands) + 99) // 100 + 1, "MEDIDRONE", penalty, metadata=metadata)


def read_reference_solution(path):
    """CVRPLIB .sol files use customer indices 1..n with depot index 0."""
    routes, cost = [], None
    for line in Path(path).read_text().splitlines():
        if line.startswith("Route #"):
            routes.append(tuple(map(int, line.split(":", 1)[1].split())))
        elif line.startswith("Cost "):
            if cost is not None:
                raise ValueError("Duplicate reference cost.")
            cost = float(line.split()[1])
        elif line.strip():
            raise ValueError(f"Unsupported reference solution line: {line}")
    if not routes or cost is None or not math.isfinite(cost):
        raise ValueError("Reference solution needs routes and finite cost.")
    return tuple(routes), cost


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["generate"])
    parser.add_argument("--config", required=True)
    parser.add_argument("--dataset", required=True, choices=["tiny", "tuning", "team"])
    args = parser.parse_args()
    config = json.loads(Path(args.config).read_text())
    entries = config["datasets"][args.dataset]
    for entry in entries:
        seed = config["team_seed"] if args.dataset == "team" else entry["seed"]
        instance = generate_instance(entry["customers"], seed, name=entry["name"], purpose=args.dataset)
        if args.dataset == "team":
            instance.metadata["seed_interpretation"] = config["seed_interpretation"]
        output = Path(entry["path"])
        if output.exists():
            raise FileExistsError(f"Refusing to replace existing dataset: {output}")
        write_instance(instance, output)
        print(f"{output}: {instance.n} customers, K={instance.max_vehicles}")


if __name__ == "__main__":
    main()
