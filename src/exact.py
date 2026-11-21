"""Exhaustive permutation search for tiny instances, with tested Split decoding."""

import argparse
import json
from itertools import permutations
from pathlib import Path
from time import perf_counter

from .instances import instance_data, read_instance
from .split import evaluate_tour
from .validate import validate


def solve_exact(instance):
    if instance.n > 9:
        raise ValueError("Exhaustive solving is restricted to at most 9 customers.")
    best = None
    checked = 0
    for tour in permutations(range(1, instance.n + 1)):
        _, solution = evaluate_tour(tour, instance)
        checked += 1
        if solution is not None and (best is None or solution.cost < best.cost):
            best = solution
    return best, checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise FileExistsError(f"Refusing to replace {output}")
    instance = read_instance(args.instance)
    start = perf_counter()
    solution, checked = solve_exact(instance)
    elapsed = perf_counter() - start
    if solution is not None:
        verdict = validate(args.instance, solution.routes, solution.cost)
        if not verdict.valid:
            raise ValueError(verdict.reason)
    result = {
        "instance": instance.name, "method": "all permutations + optimal fixed-order Split",
        "permutations": checked, "runtime_seconds": elapsed,
        "feasible": solution is not None, "optimal": True,
        "cost": solution.cost if solution else None, "routes": solution.routes if solution else None,
        "input": instance_data(instance),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
