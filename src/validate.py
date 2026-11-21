"""Independent input reader and feasibility checker. No solver imports."""

import argparse
import json
import math
import re
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Validation:
    valid: bool
    cost: float | None
    reason: str


def _read_raw(path):
    path = Path(path)
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text())
        coords, demands = data["coordinates"], data["demands"]
        capacity, fleet = data["capacity"], data["max_vehicles"]
        mode, penalty = data["distance_mode"], data.get("crossing_penalty", 0)
        if "sides" in data:
            expected = [int(point[0] >= 500) for point in coords]
            if any(type(s) is not int for s in data["sides"]) or data["sides"] != expected:
                raise ValueError("Side labels do not match coordinates.")
        ids = data.get("original_ids", list(range(len(coords))))
        if (len(ids) != len(coords) or any(type(i) is not int for i in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("Invalid original ID mapping.")
    else:
        # Deliberately parse sections independently of instances.read_vrp.
        text = path.read_text()
        parts = re.split(r"(?m)^\s*(NODE_COORD_SECTION|DEMAND_SECTION|DEPOT_SECTION)\s*$", text)
        if len(parts) != 7 or parts[1::2] != ["NODE_COORD_SECTION", "DEMAND_SECTION", "DEPOT_SECTION"]:
            raise ValueError("Expected coordinate, demand, and depot sections.")
        header = {}
        for line in parts[0].splitlines():
            if not line.strip():
                continue
            tokens = re.split(r"\s*:\s*|\s+", line.strip(), maxsplit=1)
            if len(tokens) != 2 or (tokens[0] in header and tokens[0] != "COMMENT"):
                raise ValueError("Invalid or duplicate header.")
            header[tokens[0]] = tokens[1]
        if header.get("TYPE") != "CVRP" or header.get("EDGE_WEIGHT_TYPE") != "EUC_2D":
            raise ValueError("Unsupported benchmark format.")
        points, quantities = {}, {}
        for row in parts[2].splitlines():
            if row.strip():
                i, x, y = row.split()
                i = int(i)
                if i in points:
                    raise ValueError("Duplicate coordinates.")
                points[i] = (float(x), float(y))
        for row in parts[4].splitlines():
            if row.strip():
                i, quantity = map(int, row.split())
                if i in quantities:
                    raise ValueError("Duplicate demand.")
                quantities[i] = quantity
        depot_tokens = parts[6].split()
        if depot_tokens and depot_tokens[-1] == "EOF":
            depot_tokens.pop()
        if len(depot_tokens) != 2 or depot_tokens[1] != "-1":
            raise ValueError("Invalid depot declaration.")
        depot = int(depot_tokens[0])
        if depot not in points or points.keys() != quantities.keys():
            raise ValueError("Node or depot IDs disagree.")
        if len(points) != int(header["DIMENSION"]):
            raise ValueError("Dimension mismatch.")
        order = [depot] + sorted(i for i in points if i != depot)
        coords, demands = [points[i] for i in order], [quantities[i] for i in order]
        capacity = int(header["CAPACITY"])
        match = re.search(r"-k([0-9]+)$", header["NAME"])
        if match is None:
            raise ValueError("Missing fleet size.")
        fleet = int(match[1])
        named_fleet = re.search(r"-k([0-9]+)$", path.stem)
        comment_fleet = re.search(r"No of trucks:\s*(\d+)", header.get("COMMENT", ""))
        if any(m and int(m[1]) != fleet for m in (named_fleet, comment_fleet)):
            raise ValueError("Conflicting fleet sizes.")
        mode, penalty = "EUC_2D", 0
    if type(capacity) is not int or capacity <= 0 or type(fleet) is not int or fleet <= 0:
        raise ValueError("Invalid capacity/fleet.")
    if len(coords) < 2 or len(coords) != len(demands):
        raise ValueError("Invalid dimension.")
    if any(len(p) != 2 or any(type(x) not in (int, float) or not math.isfinite(x) for x in p)
           for p in coords):
        raise ValueError("Invalid coordinates.")
    if any(type(q) is not int for q in demands) or demands[0] != 0:
        raise ValueError("Invalid demand type or depot load.")
    if any(q <= 0 or q > capacity for q in demands[1:]):
        raise ValueError("Customer demand outside capacity.")
    if mode not in ("EUC_2D", "MEDIDRONE"):
        raise ValueError("Unsupported distance rule.")
    if type(penalty) not in (int, float) or not math.isfinite(penalty) or penalty < 0:
        raise ValueError("Invalid penalty.")
    if mode == "EUC_2D" and penalty != 0:
        raise ValueError("Unexpected penalty on EUC_2D input.")
    return coords, demands, capacity, fleet, mode, penalty


def validate(path, routes, reported_cost):
    """Return a verdict from the original input, never a solver-side matrix."""
    try:
        coords, demands, capacity, fleet, mode, penalty = _read_raw(path)
        if (type(reported_cost) not in (int, float) or not math.isfinite(reported_cost)
                or reported_cost < 0):
            raise ValueError("Reported cost must be finite and nonnegative.")
        routes = tuple(tuple(route) for route in routes)
        if not routes or len(routes) > fleet:
            raise ValueError("Route count violates the fleet limit.")
        seen = set()
        edges = []
        for route in routes:
            if not route:
                raise ValueError("Empty route.")
            load = 0
            previous = 0
            for customer in route:
                if type(customer) is not int or not 1 <= customer < len(coords):
                    raise ValueError("Unknown customer or depot inside a route.")
                if customer in seen:
                    raise ValueError("Customer visited more than once.")
                seen.add(customer)
                load += demands[customer]
                edges.append((previous, customer))
                previous = customer
            edges.append((previous, 0))
            if load > capacity:
                raise ValueError("Route exceeds capacity.")
        if len(seen) != len(coords) - 1:
            raise ValueError("Some customers are missing.")
        values = []
        for i, j in edges:
            squared = (coords[i][0] - coords[j][0]) ** 2 + (coords[i][1] - coords[j][1]) ** 2
            distance = math.sqrt(squared)
            if mode == "EUC_2D":
                distance = math.floor(distance + 0.5)
            elif (coords[i][0] < 500) != (coords[j][0] < 500):
                distance += penalty
            values.append(distance)
        cost = math.fsum(values)
        if not math.isfinite(cost) or not math.isclose(cost, reported_cost, rel_tol=1e-12, abs_tol=1e-9):
            return Validation(False, cost, "Reported cost differs from independent evaluation.")
        return Validation(True, cost, "")
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, OSError) as error:
        return Validation(False, None, str(error))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", required=True)
    parser.add_argument("--solution", required=True, help="One solution JSON or a runs' solutions.jsonl file.")
    parser.add_argument("--run-id", help="Required when choosing a record from JSONL.")
    args = parser.parse_args()
    path = Path(args.solution)
    if path.suffix == ".jsonl":
        if not args.run_id:
            parser.error("JSONL input requires --run-id.")
        records = [record for line in path.read_text().splitlines()
                   if (record := json.loads(line)).get("run_id") == args.run_id]
        if len(records) != 1:
            parser.error("The run ID must select exactly one saved record.")
        record = records[0]
    else:
        record = json.loads(path.read_text())
    verdict = validate(args.instance, record.get("routes"), record.get("cost"))
    print(json.dumps(asdict(verdict), allow_nan=False))
    return 0 if verdict.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
