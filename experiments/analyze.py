"""Build cost/runtime/gap summaries from saved runs; never rerun a solver."""

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev

from src.validate import validate
from src.instances import instance_data, read_instance, read_reference_solution
from src.solution import crossings


def load_references(path="data/references.json", input_paths=(), required_names=()):
    """Bind reference costs to checked source solutions and the matching inputs."""
    references = json.loads(Path(path).read_text())
    actual = {instance.name: instance for instance in map(read_instance, input_paths)}
    required = set(required_names) | (set(actual) & {"A-n32-k5", "A-n45-k6", "A-n60-k9", "A-n80-k10", "tiny_7", "tiny_8", "tiny_9"})
    if required - references.keys():
        raise ValueError(f"Missing required reference values: {sorted(required - references.keys())}")
    for name, reference in references.items():
        if actual and name not in actual:
            continue
        keys = {"bks", "optimum"} & reference.keys()
        if len(keys) != 1:
            raise ValueError(f"Reference {name} needs exactly one BKS or optimum.")
        value = reference[next(iter(keys))]
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"Invalid reference cost for {name}.")
        instance = read_instance(reference["path"])
        if instance.name != name or (name in actual and instance != actual[name]):
            raise ValueError(f"Reference input differs from the run input: {name}.")
        if "bks" in reference:
            routes, cost = read_reference_solution(reference["reference_solution"])
            if (reference["max_vehicles"] != instance.max_vehicles
                    or reference["reference_route_count"] != len(routes)
                    or not math.isclose(cost, value, rel_tol=1e-12, abs_tol=1e-9)):
                raise ValueError(f"BKS metadata disagrees with its solution: {name}.")
        else:
            evidence = json.loads(Path(reference["evidence"]).read_text())
            expected_input = json.loads(json.dumps(instance_data(instance)))
            if (evidence.get("input") != expected_input or evidence.get("instance") != name
                    or evidence.get("optimal") is not True or evidence.get("feasible") is not True
                    or evidence.get("permutations") != math.factorial(instance.n)
                    or not math.isclose(evidence["cost"], value, rel_tol=1e-12, abs_tol=1e-9)):
                raise ValueError(f"Exact reference is stale or incomplete: {name}. Recompute it for this input.")
            routes = evidence["routes"]
        verdict = validate(reference["path"], routes, value)
        if not verdict.valid:
            raise ValueError(f"Reference {name} failed independent validation: {verdict.reason}")
    return references


def check_saved_protocol(rows, folder):
    """A partial final/study folder cannot stand in for its declared experiment."""
    path = Path(folder) / "settings.json"
    if not path.exists():
        return  # Standalone saved-run fixtures and early development records.
    settings = json.loads(path.read_text())
    if settings.get("minimum_cpu_fraction") is not None:
        from experiments.run import check_cpu_allocation
        for row in rows:
            check_cpu_allocation(row, settings["minimum_cpu_fraction"])
    phase = settings.get("phase")
    if phase not in ("final", "sensitivity"):
        return
    inputs = {instance.name: instance for instance in map(read_instance, settings["inputs"])}
    seeds = settings["seeds"]
    if not seeds or any(type(seed) is not int for seed in seeds) or len(set(seeds)) != len(seeds):
        raise ValueError("Recorded protocol has invalid seeds.")
    if len(inputs) != len(settings["inputs"]):
        raise ValueError("Recorded protocol has duplicate inputs.")
    expected = set()
    if phase == "final":
        benchmarks = {"A-n32-k5": 31, "A-n45-k6": 44, "A-n60-k9": 59, "A-n80-k10": 79}
        tiny = [i for i in inputs.values() if i.name not in benchmarks and i.n in (7, 8, 9)]
        team = [i for i in inputs.values() if i.metadata.get("purpose") == "team"]
        if (len(seeds) != 10 or set(settings["algorithms"]) != {"cw", "ga", "ts"}
                or len(inputs) != 8 or len(team) != 1 or team[0].n != 100
                or sorted(i.n for i in tiny) != [7, 8, 9]
                or any(name not in inputs or inputs[name].n != n for name, n in benchmarks.items())
                or settings.get("seconds_override") is not None or settings.get("max_iters") is not None):
            raise ValueError("Final protocol needs four benchmarks, three tiny inputs, one team input and ten seeds.")
        from experiments.run import check_team_instance
        check_team_instance(team[0], settings.get("team_seed"))
        load_references(input_paths=settings["inputs"], required_names=set(inputs) - {team[0].name})
        for name, instance in inputs.items():
            budget = settings["budgets"]["small_seconds" if instance.n <= settings["budgets"]["small_max_customers"] else "large_seconds"]
            for algorithm in ("cw", "ts", "ga"):
                parameters = json.dumps({**settings["parameters"].get(algorithm, {}), "max_iters": None}, sort_keys=True)
                for seed in seeds[:1] if algorithm == "cw" else seeds:
                    expected.add((name, algorithm, seed, budget, parameters))
        actual = {(r["instance"], r["algorithm"], r["seed"], r["budget_seconds"], r["parameters"]) for r in rows}
    else:
        from experiments.sensitivity import study_settings
        algorithm = settings["algorithm"]
        parameter = settings.get("parameter") or ("fixed_tenure" if algorithm == "ts" else "population_size")
        values, configs = study_settings(algorithm, settings["base_parameters"], parameter, settings["values"])
        for value, config in zip(values, configs):
            parameters = json.dumps({**config, "max_iters": None}, sort_keys=True)
            for name in inputs:
                for seed in seeds:
                    expected.add((name, algorithm, seed, settings["seconds"], parameters, parameter, float(value)))
        actual = {(r["instance"], r["algorithm"], r["seed"], r["budget_seconds"], r["parameters"], r["parameter"], float(r["value"])) for r in rows}
    if actual != expected or len(rows) != len(expected):
        raise ValueError(f"Incomplete or inconsistent {phase} experiment: saved runs do not match settings.json.")


def check_cpu_exclusions(folder, rows, solutions):
    """Every retry must be explained by a preserved, CPU-ineligible attempt."""
    settings_path = folder / "settings.json"
    settings = json.loads(settings_path.read_text()) if settings_path.exists() else {}
    limit = settings.get("cpu_retry_limit", 0)
    path, csv_path = folder / "excluded_cpu.jsonl", folder / "excluded_cpu.csv"
    records = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    csv_rows = []
    if csv_path.exists():
        with csv_path.open() as handle:
            csv_rows = list(csv.DictReader(handle))
    if len(csv_rows) != len(records) or len({r["run_id"] for r in records}) != len(records):
        raise ValueError("CPU exclusion records must match exactly once in CSV and JSONL.")
    accepted = {r["run_id"]: r for r in rows}
    attempts = defaultdict(list)
    from experiments.run import FIELDS, check_cpu_allocation
    for record, saved_csv in zip(records, csv_rows):
        run_id, excluded = record["scheduled_run_id"], record["row"]
        if run_id not in accepted or record["exclusion_reason"] != "cpu_fraction_below_threshold":
            raise ValueError("CPU exclusion refers to an unknown run or criterion.")
        expected = {"run_id": record["run_id"], **excluded,
                    "scheduled_run_id": run_id, "attempt": record["attempt"]}
        if saved_csv != {k: "" if expected[k] is None else str(expected[k]) for k in FIELDS + ["scheduled_run_id", "attempt"]}:
            raise ValueError("CPU exclusion CSV and JSONL disagree.")
        for key in ("instance", "algorithm", "seed", "budget_seconds", "parameters"):
            if excluded[key] != accepted[run_id][key]:
                raise ValueError("A CPU retry changed the input, seed, budget or parameters.")
        if record["solution"]["input_path"] != solutions[run_id]["input_path"]:
            raise ValueError("A CPU retry changed its input path.")
        if excluded["reason"].startswith("error:") or (excluded["algorithm"] != "cw" and excluded["reason"].startswith("validation:")):
            raise ValueError("A solver error cannot be hidden as a CPU retry.")
        try:
            check_cpu_allocation(excluded, settings["minimum_cpu_fraction"])
        except ValueError:
            pass
        else:
            raise ValueError("A CPU-eligible result was improperly excluded.")
        if excluded["status"] == "ok" and not validate(record["solution"]["input_path"], record["solution"]["routes"], excluded["cost"]).valid:
            raise ValueError("An excluded attempt's reported feasible solution failed validation.")
        attempts[run_id].append(record["attempt"])
    for row in rows:
        count = json.loads(row.get("diagnostics") or "{}").get("cpu_retries", 0)
        if type(count) is not int or not 0 <= count <= limit or attempts[row["run_id"]] != list(range(1, count + 1)):
            raise ValueError("Accepted run's CPU retry count disagrees with its excluded attempts.")


def read_runs(folder):
    with (Path(folder) / "runs.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        for key in ("cost", "runtime_seconds", "cpu_seconds", "budget_seconds", "initialization_seconds", "first_feasible_seconds", "overrun_seconds", "euclidean_cost"):
            row[key] = float(row[key]) if row.get(key) else None
        for key in ("iterations", "route_count", "seed", "crossing_edges", "crossing_routes"):
            row[key] = int(row[key]) if row.get(key) else None
        if row["status"] not in ("ok", "invalid"):
            raise ValueError("Unknown run status.")
        for key in ("runtime_seconds", "budget_seconds"):
            if row[key] is None or not math.isfinite(row[key]) or row[key] < 0:
                raise ValueError(f"Invalid {key} in saved run.")
        if row["status"] == "invalid" and row["cost"] is not None:
            raise ValueError("Invalid runs must not have accepted costs.")
        row["parameters"] = json.dumps(json.loads(row["parameters"]), sort_keys=True)
    if len({row["run_id"] for row in rows}) != len(rows):
        raise ValueError("Duplicate run IDs in CSV.")
    if len({(r["instance"], r["algorithm"], r["seed"], r["parameters"], r["budget_seconds"]) for r in rows}) != len(rows):
        raise ValueError("Repeated seeds for the same experimental setting.")
    return rows


def read_results(folder):
    """Recheck saved accepted routes and traces before producing report artifacts."""
    folder = Path(folder)
    rows = read_runs(folder)
    check_saved_protocol(rows, folder)
    records = [json.loads(line) for line in (folder / "solutions.jsonl").read_text().splitlines()]
    solutions = {record["run_id"]: record for record in records}
    ids = {row["run_id"] for row in rows}
    if len(solutions) != len(records) or set(solutions) != ids:
        raise ValueError("Solution records must match the CSV run IDs exactly once.")
    check_cpu_exclusions(folder, rows, solutions)
    traces = defaultdict(list)
    for line in (folder / "traces.jsonl").read_text().splitlines():
        event = json.loads(line)
        if event["run_id"] not in ids:
            raise ValueError("Trace refers to an unknown run.")
        traces[event["run_id"]].append(event)
    for row in rows:
        record = solutions[row["run_id"]]
        if record["status"] != row["status"] or record["instance"] != row["instance"]:
            raise ValueError("CSV and solution record disagree.")
        previous_time, previous_cost = -1, math.inf
        events = traces[row["run_id"]]
        for event in events:
            time, cost = event["elapsed_seconds"], event["best_cost"]
            if (not math.isfinite(time) or not previous_time <= time < row["budget_seconds"]
                    or time < 0 or (row["overrun_seconds"] is not None and time > row["runtime_seconds"] + 1e-9)
                    or not math.isfinite(cost) or cost < 0 or cost >= previous_cost - 1e-9):
                raise ValueError("Trace must contain chronological in-budget strict improvements.")
            previous_time, previous_cost = time, cost
        if events and (row["first_feasible_seconds"] is None or not math.isclose(events[0]["elapsed_seconds"], row["first_feasible_seconds"], abs_tol=1e-9)):
            raise ValueError("First-feasible time disagrees with the trace.")
        if row["status"] == "ok":
            if row["reason"].startswith("error:"):
                raise ValueError("A crashed run cannot be an accepted result.")
            verdict = validate(record["input_path"], record["routes"], row["cost"])
            if not verdict.valid:
                raise ValueError(f"Saved solution {row['run_id']} failed validation: {verdict.reason}")
            if (not math.isclose(record["cost"], row["cost"], rel_tol=1e-12, abs_tol=1e-9)
                    or len(record["routes"]) != row["route_count"] or not events
                    or not math.isclose(events[-1]["best_cost"], row["cost"], rel_tol=1e-12, abs_tol=1e-9)):
                raise ValueError("Saved cost, route count, or final trace disagrees with CSV.")
            instance = read_instance(record["input_path"])
            if instance.name != row["instance"]:
                raise ValueError("Saved input name disagrees with CSV.")
            if instance.distance_mode == "MEDIDRONE":
                counts = [crossings(route, instance) for route in record["routes"]]
                expected = {"crossing_edges": sum(counts), "crossing_routes": sum(c > 0 for c in counts),
                            "euclidean_cost": row["cost"] - instance.crossing_penalty * sum(counts)}
                for key, value in expected.items():
                    if row[key] is not None and not math.isclose(row[key], value, rel_tol=1e-12, abs_tol=1e-9):
                        raise ValueError(f"Saved {key} disagrees with independently checked routes.")
                    row[key] = value  # Also reconstruct absent metrics in older pilot CSVs.
        expected_overrun = max(0.0, row["runtime_seconds"] - row["budget_seconds"])
        if row["overrun_seconds"] is not None and not math.isclose(row["overrun_seconds"], expected_overrun, abs_tol=1e-6):
            raise ValueError("Saved overrun disagrees with runtime and budget.")
    return rows, solutions, traces


def summarize(rows, references):
    groups = defaultdict(list)
    budgets = defaultdict(set)
    for row in rows:
        if row["status"] not in ("ok", "invalid"):
            raise ValueError("Unknown run status.")
        groups[row["instance"], row["algorithm"]].append(row)
        if row["algorithm"] in ("ga", "ts"):
            budgets[row["instance"]].add(row["budget_seconds"])
    if any(len(values) > 1 for values in budgets.values()):
        raise ValueError("Algorithm comparisons require equal budgets per instance.")
    summaries = []
    for (instance, algorithm), group in sorted(groups.items()):
        if len({(r["budget_seconds"], r["parameters"]) for r in group}) > 1:
            raise ValueError("Do not pool different configurations/budgets into one algorithm summary.")
        valid = [row for row in group if row["status"] == "ok"]
        costs = [row["cost"] for row in valid]
        if any(cost is None or not math.isfinite(cost) for cost in costs):
            raise ValueError("Accepted rows must have finite costs.")
        ref = references.get(instance, {})
        reference = ref.get("bks", ref.get("optimum"))
        gaps = [100 * (cost - reference) / reference for cost in costs] if reference is not None else []
        cpu_fractions = [r["cpu_seconds"] / r["runtime_seconds"] for r in group
                         if r.get("cpu_seconds") is not None and r["runtime_seconds"] >= 1]
        summaries.append({
            "instance": instance, "algorithm": algorithm, "attempted": len(group), "valid": len(valid),
            "cpu_excluded_attempts": sum(json.loads(r.get("diagnostics") or "{}").get("cpu_retries", 0) for r in group),
            "mean_cpu_fraction": mean(cpu_fractions) if cpu_fractions else None,
            "min_cpu_fraction": min(cpu_fractions) if cpu_fractions else None,
            "best_cost": min(costs) if costs else None, "mean_cost": mean(costs) if costs else None,
            "std_cost": stdev(costs) if len(costs) > 1 else None,
            "best_runtime_seconds": min(r["runtime_seconds"] for r in group),
            "mean_runtime_seconds": mean(r["runtime_seconds"] for r in group),
            "std_runtime_seconds": stdev(r["runtime_seconds"] for r in group) if len(group) > 1 else None,
            "reference": reference, "reference_kind": "bks" if "bks" in ref else "exact" if "optimum" in ref else "none",
            "best_gap_percent": min(gaps) if gaps else None, "mean_gap_percent": mean(gaps) if gaps else None,
            "std_gap_percent": stdev(gaps) if len(gaps) > 1 else None,
            "optimum_hits": sum(math.isclose(c, ref["optimum"], rel_tol=1e-12, abs_tol=1e-9) for c in costs)
                if "optimum" in ref else None,
            "max_overrun_seconds": max(max(0, r["runtime_seconds"] - r["budget_seconds"]) for r in group),
            "mean_crossing_edges": mean(r["crossing_edges"] for r in valid) if valid and all(r.get("crossing_edges") is not None for r in valid) else None,
            "mean_crossing_routes": mean(r["crossing_routes"] for r in valid) if valid and all(r.get("crossing_routes") is not None for r in valid) else None,
            "mean_euclidean_cost": mean(r["euclidean_cost"] for r in valid) if valid and all(r.get("euclidean_cost") is not None for r in valid) else None,
            "raw_cw_cost": json.loads(group[0].get("diagnostics") or "{}").get("cw_cost") if algorithm == "cw" else None,
            "raw_cw_route_count": json.loads(group[0].get("diagnostics") or "{}").get("cw_routes") if algorithm == "cw" else None,
        })
    return summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", required=True)
    parser.add_argument("--references", default="data/references.json")
    args = parser.parse_args()
    folder = Path(args.results)
    rows, solutions, _ = read_results(folder)
    references = load_references(args.references, {r["input_path"] for r in solutions.values()})
    summaries = summarize(rows, references)
    if not summaries:
        raise ValueError("No runs to summarize.")
    output = folder / "tables" / "summary.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)
    print(output)


if __name__ == "__main__":
    main()
