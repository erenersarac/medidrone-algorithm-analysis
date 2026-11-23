"""Run algorithms serially, independently validate them, and retain raw results."""

import argparse
import csv
import json
import math
import os
import platform
import random
import subprocess
from dataclasses import asdict, replace
from pathlib import Path
from time import process_time, sleep

from src import clarke_wright, genetic, tabu
from src.budget import BudgetExpired, Deadline, ImprovementTrace
from src.instances import read_instance, write_instance
from src.solution import RunResult, crossings
from src.validate import validate

FIELDS = ["run_id", "instance", "algorithm", "seed", "budget_seconds", "runtime_seconds", "cpu_seconds",
          "initialization_seconds", "first_feasible_seconds", "iterations", "cost", "route_count",
          "parameters", "status", "reason", "overrun_seconds", "crossing_edges", "crossing_routes",
          "euclidean_cost", "diagnostics"]

MIN_CPU_FRACTION = 0.90
CPU_RETRIES = 3


def check_cpu_allocation(row, minimum=MIN_CPU_FRACTION):
    """Reject substantial scheduling interference in CPU-bound timed runs."""
    elapsed = row["runtime_seconds"]
    if elapsed < 1:
        return  # Very short baselines are dominated by timer resolution/overhead.
    cpu = row.get("cpu_seconds")
    if cpu is None or not math.isfinite(cpu) or cpu < minimum * elapsed:
        raise ValueError("Insufficient CPU time for a controlled timing run. Preserve this attempt and exclude it from the timed comparison.")


def hardware_description():
    text = f"Machine: {platform.machine()}\nProcessor: {platform.processor()}\nLogical CPUs: {os.cpu_count()}\nOS: {platform.platform()}\n"
    if platform.system() == "Darwin":
        for label, key in [("CPU model", "machdep.cpu.brand_string"), ("Physical cores", "hw.physicalcpu"), ("Memory bytes", "hw.memsize")]:
            try:
                value = subprocess.check_output(["/usr/sbin/sysctl", "-n", key], text=True, stderr=subprocess.DEVNULL).strip()
                text += f"{label}: {value}\n"
            except (OSError, subprocess.CalledProcessError):
                text += f"{label}: unavailable\n"
    return text


def check_team_instance(instance, seed):
    if type(seed) is not int or instance.n != 100 or instance.metadata.get("purpose") != "team" or instance.metadata.get("seed") != seed:
        raise ValueError("Saved team data must have 100 customers and match the configured team seed.")
    if (instance.coordinates[0] != (500, 500) or instance.capacity != 100
            or instance.max_vehicles != (sum(instance.demands) + 99) // 100 + 1
            or instance.distance_mode != "MEDIDRONE" or instance.crossing_penalty != 150
            or any(q > 30 for q in instance.demands[1:])
            or any(not 0 <= v <= 1000 for point in instance.coordinates for v in point)):
        raise ValueError("Saved team data violate the Task 2 depot, demands, square, Q, K, or penalty rules.")


def resolve_parameters(algorithm, parameters):
    if algorithm == "cw":
        if parameters:
            raise ValueError("CW has no tunable parameters.")
        return {}
    return {"ga": genetic, "ts": tabu}[algorithm].resolve_config(parameters)


def check_seeds(seeds):
    if not seeds or any(type(seed) is not int for seed in seeds) or len(set(seeds)) != len(seeds):
        raise ValueError("Run seeds must be a nonempty list of distinct integers.")


def penalty_pair(instance, output):
    """Keep geometry/demands fixed and label the two different objectives."""
    if instance.distance_mode != "MEDIDRONE":
        raise ValueError("Penalty comparison requires an unrounded MediDrone input.")
    paths = []
    for penalty in (0, 150):
        variant = replace(instance, name=f"{instance.name}_P{penalty}", crossing_penalty=penalty,
                          metadata={**instance.metadata, "penalty_comparison_source": instance.name})
        path = Path(output) / "inputs" / f"{variant.name}.json"
        if path.exists():
            raise FileExistsError(path)
        write_instance(variant, path)
        paths.append(str(path))
    return paths


def run_one(path, algorithm, seed, seconds, parameters, max_iters=None):
    instance = read_instance(path)
    parameters = resolve_parameters(algorithm, parameters)
    rng = random.Random(seed)
    cpu_start = process_time()
    deadline = Deadline(seconds)
    try:
        if algorithm == "cw":
            solution = clarke_wright.solve(instance, deadline)
            elapsed = deadline.elapsed()
            trace = ImprovementTrace(deadline)
            # CW can violate K. Do not label its trace feasible before checking.
            if len(solution.routes) <= instance.max_vehicles:
                if not trace.record(solution.cost, 0):
                    raise BudgetExpired("CW completed after its deadline.")
            elapsed = deadline.elapsed()
            result = RunResult(solution, 0, elapsed, elapsed, tuple(trace.events), "completed",
                               {"cw_routes": len(solution.routes), "cw_cost": solution.cost})
        else:
            solver = {"ga": genetic.solve, "ts": tabu.solve}[algorithm]
            result = solver(instance, parameters, rng, deadline, max_iters=max_iters)
        cpu_seconds = process_time() - cpu_start
        accepted = result.solution is not None and not result.reason.startswith("error:")
        reason = result.reason
        if accepted:
            verdict = validate(path, result.solution.routes, result.solution.cost)
            accepted = verdict.valid
            if not accepted:
                reason = f"validation: {verdict.reason}"
        else:
            reason = result.reason
        counts = [crossings(route, instance) for route in result.solution.routes] if accepted and instance.distance_mode == "MEDIDRONE" else None
        row = {
            "instance": instance.name, "algorithm": algorithm, "seed": seed,
            "budget_seconds": seconds, "runtime_seconds": result.runtime_seconds, "cpu_seconds": cpu_seconds,
            "initialization_seconds": result.initialization_seconds,
            "first_feasible_seconds": result.first_feasible_seconds,
            "iterations": result.iterations,
            "cost": result.solution.cost if accepted else None,
            "route_count": len(result.solution.routes) if accepted else None,
            "parameters": json.dumps({**parameters, "max_iters": max_iters}, sort_keys=True),
            "status": "ok" if accepted else "invalid", "reason": reason,
            "overrun_seconds": max(0.0, result.runtime_seconds - seconds),
            "crossing_edges": sum(counts) if counts is not None else None,
            "crossing_routes": sum(c > 0 for c in counts) if counts is not None else None,
            "euclidean_cost": result.solution.cost - instance.crossing_penalty * sum(counts) if counts is not None else None,
            "diagnostics": json.dumps(result.diagnostics, sort_keys=True),
        }
        # Keep invalid CW routes too, clearly labeled diagnostic by row status.
        solution_record = {"instance": instance.name, "input_path": str(path),
                           "status": row["status"], "reason": reason,
                           "cost": result.solution.cost if result.solution else None,
                           "routes": result.solution.routes if result.solution else None}
        return row, solution_record, [asdict(event) for event in result.trace]
    except Exception as error:
        reason = "no_feasible:time_limit" if isinstance(error, BudgetExpired) else f"error:{type(error).__name__}: {error}"
        elapsed = deadline.elapsed()
        return {
            "instance": instance.name, "algorithm": algorithm, "seed": seed,
            "budget_seconds": seconds, "runtime_seconds": elapsed, "cpu_seconds": process_time() - cpu_start,
            "initialization_seconds": None, "first_feasible_seconds": None,
            "iterations": None, "cost": None, "route_count": None,
            "parameters": json.dumps({**parameters, "max_iters": max_iters}, sort_keys=True),
            "status": "invalid", "reason": reason,
            "overrun_seconds": max(0.0, elapsed - seconds),
            "crossing_edges": None, "crossing_routes": None, "euclidean_cost": None, "diagnostics": "{}",
        }, {"instance": instance.name, "input_path": str(path), "status": "invalid",
            "routes": None, "cost": None, "reason": reason}, []


def run_with_cpu_retries(path, algorithm, seed, seconds, parameters, output, run_id,
                         max_iters=None, retries=CPU_RETRIES):
    """Accept the first CPU-eligible attempt, regardless of its solution cost/status."""
    for attempt in range(retries + 1):
        row, solution, trace = run_one(path, algorithm, seed, seconds, parameters, max_iters)
        diagnostics = json.loads(row["diagnostics"])
        diagnostics["cpu_retries"] = attempt
        row["diagnostics"] = json.dumps(diagnostics, sort_keys=True)
        fatal = row["reason"].startswith("error:") or (algorithm != "cw" and row["reason"].startswith("validation:"))
        if fatal:
            return row, solution, trace  # The caller preserves the error and stops.
        try:
            check_cpu_allocation(row)
        except ValueError:
            exclusion_id = f"{run_id}-cpu-attempt-{attempt + 1}"
            record = {"run_id": exclusion_id, "scheduled_run_id": run_id, "attempt": attempt + 1,
                      "exclusion_reason": "cpu_fraction_below_threshold", "row": row,
                      "solution": solution, "trace": trace}
            with (Path(output) / "excluded_cpu.jsonl").open("a") as handle:
                handle.write(json.dumps(record, allow_nan=False) + "\n")
            csv_path = Path(output) / "excluded_cpu.csv"
            new = not csv_path.exists()
            with csv_path.open("a", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=FIELDS + ["scheduled_run_id", "attempt"])
                if new:
                    writer.writeheader()
                writer.writerow({"run_id": exclusion_id, **row, "scheduled_run_id": run_id, "attempt": attempt + 1})
            print(f"{run_id}: excluded CPU attempt {attempt + 1}, fraction={row['cpu_seconds'] / row['runtime_seconds']:.3f}", flush=True)
            if attempt == retries:
                raise RuntimeError("CPU retry limit reached. All attempts are preserved; this batch is incomplete.")
            sleep(5)  # Outside every solver's budget; allow transient contention to settle.
        else:
            return row, solution, trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/experiment.json")
    parser.add_argument("--phase", choices=["smoke", "tuning", "final", "penalty"], required=True)
    parser.add_argument("--instances", nargs="+")
    parser.add_argument("--algorithms", nargs="+", choices=["cw", "ts", "ga"])
    parser.add_argument("--seeds", nargs="+", type=int)
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--max-iters", type=int)
    parser.add_argument("--output")
    args = parser.parse_args()
    config = json.loads(Path(args.config).read_text())
    if args.phase == "final" and any(x is not None for x in
            (args.instances, args.algorithms, args.seeds, args.seconds, args.max_iters)):
        parser.error("Use smoke/tuning for overrides; final must use the frozen configuration.")
    if args.phase in ("final", "penalty") and args.instances is None and config["team_seed"] is None:
        parser.error("This phase needs the actual team seed and generated team instance.")
    if args.seconds is not None and (not math.isfinite(args.seconds) or args.seconds <= 0):
        parser.error("The budget override must be finite and positive.")
    if args.max_iters is not None and args.max_iters < 0:
        parser.error("The iteration limit must be nonnegative.")
    if args.phase == "final":
        if len(config["datasets"]["team"]) != 1:
            parser.error("Final evaluation requires exactly one team instance.")
        paths = config["benchmarks"] + [d["path"] for kind in ("tiny", "team") for d in config["datasets"][kind]]
        seeds = config["final_seeds"]
        if len(seeds) != 10 or len(set(seeds)) != 10:
            parser.error("Final experiments require 10 distinct seeds.")
    elif args.phase == "tuning":
        paths = [config["benchmarks"][0]] + [d["path"] for d in config["datasets"]["tuning"]]
        seeds = config["tuning_seeds"]
    elif args.phase == "penalty":
        paths = [d["path"] for d in config["datasets"]["team"]]
        seeds = config["final_seeds"]
    else:
        paths = [config["datasets"]["tiny"][0]["path"]]
        seeds = [42]
    paths, seeds = args.instances or paths, args.seeds or seeds
    algorithms = args.algorithms or ["cw", "ts", "ga"]
    check_seeds(seeds)
    if len(set(algorithms)) != len(algorithms):
        parser.error("Duplicate algorithms.")
    if len(set(paths)) != len(paths) or len(set(seeds)) != len(seeds):
        parser.error("Duplicate input paths or seeds.")
    if set(config["tuning_seeds"]) & set(config["final_seeds"]):
        parser.error("Tuning and final seeds must be disjoint.")
    if args.phase == "tuning" and set(seeds) & set(config["final_seeds"]):
        parser.error("Tuning overrides cannot use reserved final seeds.")
    instances = [read_instance(path) for path in paths]  # Fail before creating an output folder.
    if args.phase == "final":
        for dataset in config["datasets"]["team"]:
            check_team_instance(read_instance(dataset["path"]), config["team_seed"])
        expected = {"A-n32-k5": 31, "A-n45-k6": 44, "A-n60-k9": 59, "A-n80-k10": 79}
        actual = {read_instance(path).name: read_instance(path).n for path in config["benchmarks"]}
        if actual != expected:
            parser.error("Final evaluation requires all four specified benchmarks.")
        if sorted(read_instance(d["path"]).n for d in config["datasets"]["tiny"]) != [7, 8, 9]:
            parser.error("Final evaluation requires the 7-, 8-, and 9-customer tiny inputs.")
        from experiments.analyze import load_references
        load_references(input_paths=paths, required_names=set(actual) | {read_instance(d["path"]).name for d in config["datasets"]["tiny"]})
    if args.phase == "penalty":
        if len(instances) != 1 or instances[0].distance_mode != "MEDIDRONE":
            parser.error("Penalty comparison needs exactly one unrounded MediDrone input.")
        if args.instances is None:
            check_team_instance(instances[0], config["team_seed"])
    if len({instance.name for instance in instances}) != len(instances):
        parser.error("Instance names must be unique.")
    parameters = {key: resolve_parameters(key, json.loads(Path(value).read_text())) for key, value in config["algorithm_configs"].items()}
    if type(config["budgets"]["small_max_customers"]) is not int or config["budgets"]["small_max_customers"] < 1:
        parser.error("The small-instance threshold must be a positive integer.")
    for name in ("small_seconds", "large_seconds"):
        if type(config["budgets"][name]) not in (int, float) or not math.isfinite(config["budgets"][name]) or config["budgets"][name] <= 0:
            parser.error("Configured budgets must be finite and positive.")
    output = Path(args.output or f"results/{args.phase}")
    output.mkdir(parents=True, exist_ok=False)
    if args.phase == "penalty":
        paths = penalty_pair(instances[0], output)
        instances = [read_instance(path) for path in paths]
    (output / "hardware.txt").write_text(hardware_description())
    (output / "settings.json").write_text(json.dumps({"phase": args.phase, "inputs": paths,
        "team_seed": config["team_seed"], "seed_interpretation": config["seed_interpretation"],
        "minimum_cpu_fraction": None,
        "cpu_retry_limit": 0,
        "cpu_retry_rule": "Record CPU time; no CPU-based exclusion, retry or stopping. Equal wall-clock budgets apply.",
        "seeds": seeds, "algorithms": algorithms, "seconds_override": args.seconds,
        "max_iters": args.max_iters, "budgets": config["budgets"], "parameters": parameters}, indent=2) + "\n")
    with (output / "runs.csv").open("w", newline="") as csv_file, \
         (output / "solutions.jsonl").open("w") as solution_file, \
         (output / "traces.jsonl").open("w") as trace_file:
        writer = csv.DictWriter(csv_file, fieldnames=FIELDS)
        writer.writeheader()
        for path, instance in zip(paths, instances):
            budget = config["budgets"]["small_seconds" if instance.n <= config["budgets"]["small_max_customers"] else "large_seconds"]
            if args.phase == "smoke":
                budget = 1
            if args.seconds is not None:
                budget = args.seconds
            for algorithm in algorithms:
                for seed in seeds if algorithm != "cw" else seeds[:1]:
                    run_id = f"{instance.name}-{algorithm}-{seed}"
                    row, solution, trace = run_one(path, algorithm, seed, budget, parameters.get(algorithm, {}), args.max_iters)
                    writer.writerow({"run_id": run_id, **row})
                    solution_file.write(json.dumps({"run_id": run_id, **solution}, allow_nan=False) + "\n")
                    for event in trace:
                        trace_file.write(json.dumps({"run_id": run_id, **event}, allow_nan=False) + "\n")
                    for handle in (csv_file, solution_file, trace_file):
                        handle.flush()
                    print(f"{run_id}: {row['status']} cost={row['cost']} iterations={row['iterations']}", flush=True)
                    if row["reason"].startswith("error:") or (row["reason"].startswith("validation:") and algorithm != "cw"):
                        raise RuntimeError(f"{run_id}: {row['reason']}")


if __name__ == "__main__":
    main()
