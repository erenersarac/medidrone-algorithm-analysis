"""Build cost/runtime/gap summaries from saved runs; never rerun a solver."""

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev

from src.validate import validate
from src.instances import read_instance
from src.solution import crossings


def read_runs(folder):
    with (Path(folder) / "runs.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        for key in ("cost", "runtime_seconds", "budget_seconds", "initialization_seconds", "first_feasible_seconds", "overrun_seconds", "euclidean_cost"):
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
    records = [json.loads(line) for line in (folder / "solutions.jsonl").read_text().splitlines()]
    solutions = {record["run_id"]: record for record in records}
    ids = {row["run_id"] for row in rows}
    if len(solutions) != len(records) or set(solutions) != ids:
        raise ValueError("Solution records must match the CSV run IDs exactly once.")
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
        summaries.append({
            "instance": instance, "algorithm": algorithm, "attempted": len(group), "valid": len(valid),
            "best_cost": min(costs) if costs else None, "mean_cost": mean(costs) if costs else None,
            "std_cost": stdev(costs) if len(costs) > 1 else None,
            "mean_runtime_seconds": mean(r["runtime_seconds"] for r in group),
            "reference": reference, "reference_kind": "bks" if "bks" in ref else "exact" if "optimum" in ref else "none",
            "best_gap_percent": min(gaps) if gaps else None, "mean_gap_percent": mean(gaps) if gaps else None,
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
    rows, _, _ = read_results(folder)
    summaries = summarize(rows, json.loads(Path(args.references).read_text()))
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
