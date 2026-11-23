"""Fixed-work solver timings and identical-candidate delta comparisons."""

import argparse
import csv
import json
import math
import random
from pathlib import Path
from time import perf_counter, process_time

from experiments.run import hardware_description, resolve_parameters
from src import clarke_wright, genetic, tabu
from src.budget import Deadline
from src.instances import generate_instance, write_instance
from src.moves import RouteState, candidate_moves, evaluate_move, nearest_neighbors
from src.solution import total_cost, total_overload
from src.validate import validate


def full_delta(state, move):
    """Reference: copy routes, apply the move, and rescore all routes/loads."""
    routes = [r.copy() for r in state.routes]
    r, i, s, j = move.r, move.i, move.s, move.j
    a, b = routes[r], routes[s]
    if move.kind == "relocate":
        customer = a.pop(i)
        b.insert(j - 1 if r == s and j > i else j, customer)
    elif move.kind == "swap":
        a[i], b[j] = b[j], a[i]
    elif move.kind == "two_opt":
        a[i:j + 1] = reversed(a[i:j + 1])
    elif move.kind == "two_opt_star":
        a[i:], b[j:] = b[j:], a[i:]
    else:
        raise ValueError("Unknown move.")
    return total_cost(routes, state.instance) - state.cost, total_overload(routes, state.instance) - state.overload


def delta_samples(instance, m, seed, count, repeats):
    raw = clarke_wright.solve(instance)
    state = RouteState(clarke_wright.compress_for_tabu(raw, instance), instance)
    candidates = list(candidate_moves(state, nearest_neighbors(instance, m)))
    moves = random.Random(seed).sample(candidates, min(count, len(candidates)))
    if not moves:
        raise ValueError("No candidates available for timing.")
    # Verify the exact same candidate set before timing either implementation.
    for move in moves:
        delta, full = evaluate_move(state, move), full_delta(state, move)
        if not math.isclose(delta.distance, full[0], rel_tol=1e-12, abs_tol=1e-9) or delta.overload != full[1]:
            raise AssertionError(f"Delta disagreement: {move}")
    rows = []
    for repeat in range(repeats):
        # Alternate order to avoid always warming the same implementation first.
        methods = [("delta", evaluate_move), ("full", full_delta)]
        for label, evaluate in methods[::1 if repeat % 2 == 0 else -1]:
            cpu_start = process_time()
            start = perf_counter()
            for move in moves:
                evaluate(state, move)
            elapsed = perf_counter() - start
            cpu_seconds = process_time() - cpu_start
            rows.append({"n": instance.n, "repeat": repeat, "method": label,
                         "candidates": len(moves), "seconds": elapsed,
                         "cpu_seconds": cpu_seconds,
                         "seconds_per_candidate": elapsed / len(moves)})
    return rows


def write_csv(path, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/experiment.json")
    parser.add_argument("--sizes", nargs="+", type=int, default=[50, 100, 200, 400, 800])
    parser.add_argument("--iterations", type=int, default=20)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--candidates", type=int, default=500)
    parser.add_argument("--safety-seconds", type=float, default=300)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if min(args.iterations, args.repeats, args.candidates, *args.sizes) < 1 or not math.isfinite(args.safety_seconds) or args.safety_seconds <= 0:
        parser.error("Counts and safety deadline must be positive.")
    if len(set(args.sizes)) != len(args.sizes):
        parser.error("Sizes must be distinct.")
    config = json.loads(Path(args.config).read_text())
    parameters = {key: resolve_parameters(key, json.loads(Path(path).read_text())) for key, path in config["algorithm_configs"].items()}
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=False)
    (output / "hardware.txt").write_text(hardware_description())
    (output / "settings.json").write_text(json.dumps({**vars(args), "parameters": parameters,
        "minimum_cpu_fraction": None,
        "generation_seed_rule": "90000+n", "run_seed_rule": "3001+repeat",
        "full_evaluation": "Includes route copy and move application; excludes candidate generation."}, indent=2) + "\n")
    timings, deltas = [], []
    for n in args.sizes:
        instance = generate_instance(n, 90000 + n, name=f"scaling_{n}", purpose="scaling")
        path = output / f"scaling_{n}.json"
        write_instance(instance, path)
        for repeat in range(args.repeats):
            for algorithm, solver in [("ts", tabu.solve), ("ga", genetic.solve)]:
                cpu_start = process_time()
                result = solver(instance, parameters[algorithm], random.Random(3001 + repeat),
                                Deadline(args.safety_seconds), max_iters=args.iterations)
                cpu_seconds = process_time() - cpu_start
                complete = (result.iterations == args.iterations
                            and result.reason.removeprefix("no_feasible:") == "iteration_limit"
                            and result.runtime_seconds <= args.safety_seconds)
                valid = bool(result.solution and validate(path, result.solution.routes, result.solution.cost).valid)
                timings.append({"n": n, "K": instance.max_vehicles,
                    "L_bound": min(n, instance.capacity // min(instance.demands[1:])),
                    "algorithm": algorithm, "repeat": repeat, "seed": 3001 + repeat,
                    "population_size": parameters["ga"]["population_size"],
                    "candidate_count": parameters["ts"]["candidate_count"],
                    "requested_iterations": args.iterations, "completed_iterations": result.iterations,
                    "initialization_seconds": result.initialization_seconds, "runtime_seconds": result.runtime_seconds,
                    "cpu_seconds": cpu_seconds,
                    "seconds_per_iteration": (result.runtime_seconds - result.initialization_seconds) / result.iterations if complete else None,
                    "completed": complete, "feasible": valid, "reason": result.reason,
                    "diagnostics": json.dumps(result.diagnostics, sort_keys=True),
                    "layered_split_fraction": result.diagnostics.get("split_layered", 0) / result.diagnostics["evaluated_tours"]
                        if result.diagnostics.get("evaluated_tours") else None})
                write_csv(output / "iterations.csv", timings)
                print(f"n={n} {algorithm} repeat={repeat}: completed={complete}, feasible={valid}", flush=True)
                if result.solution and not valid:
                    raise AssertionError("Independent validation failed during timing.")
                if result.reason.startswith("error:"):
                    raise RuntimeError(result.reason)
        deltas.extend(delta_samples(instance, parameters["ts"]["candidate_count"], 4001, args.candidates, args.repeats))
        write_csv(output / "deltas.csv", deltas)


if __name__ == "__main__":
    main()
