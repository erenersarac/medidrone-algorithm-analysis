"""Sequential parameter sweeps followed by fresh-seed, full-budget confirmation."""

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path
from statistics import mean

from experiments.analyze import read_results


SWEEPS = {
    "ga": [("population_size", [30, 50, 80]),
           ("crossover_rate", [0.7, 0.9, 1.0]),
           ("mutation_rate", [0.1, 0.2, 0.4])],
    "ts": [("fixed_tenure", [5, 8, 12, 16]),
           ("candidate_count", [10, 15, 25]),
           ("penalty_initial", [0.5, 1.0, 4.0])],
}


def rank_candidates(candidates, preferred=None):
    """Feasibility first; then equally weighted, per-instance normalized means."""
    schedules = [{(r["instance"], r["seed"], r["budget_seconds"]) for r in rows}
                 for rows in candidates.values()]
    if (not schedules or not schedules[0]
            or any(s != schedules[0] for s in schedules)
            or any(len(rows) != len(schedules[0]) for rows in candidates.values())):
        raise ValueError("Candidate schedules must match exactly, without duplicates.")
    names = sorted({item[0] for item in schedules[0]})
    summaries = {}
    for label, rows in candidates.items():
        instances = {}
        for name in names:
            subset = [r for r in rows if r["instance"] == name]
            costs = [r["cost"] for r in subset if r["status"] == "ok"]
            if any(c is None or not math.isfinite(c) or c <= 0 for c in costs):
                raise ValueError("Accepted tuning costs must be finite and positive.")
            instances[name] = {"valid": len(costs), "attempted": len(subset),
                               "mean_cost": mean(costs) if costs else None}
        summaries[label] = {"invalid_runs": sum(v["attempted"] - v["valid"] for v in instances.values()),
                            "instances": instances}
    floors = {name: min((s["instances"][name]["mean_cost"] for s in summaries.values()
                        if s["instances"][name]["mean_cost"] is not None), default=None)
              for name in names}
    for summary in summaries.values():
        ratios = [v["mean_cost"] / floors[name] if v["mean_cost"] is not None else math.inf
                  for name, v in summary["instances"].items()]
        score = mean(ratios)
        summary["normalized_mean"] = score if math.isfinite(score) else None
    def key(label):
        s = summaries[label]
        return (s["invalid_runs"], s["normalized_mean"] if s["normalized_mean"] is not None else math.inf,
                label != preferred, list(candidates).index(label))
    winner = min(candidates, key=key)
    return winner, summaries


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def command(*args):
    subprocess.run([sys.executable, "-m", *map(str, args)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/experiment.json")
    parser.add_argument("--output", default="results/tuning")
    args = parser.parse_args()
    config = json.loads(Path(args.config).read_text())
    confirmation_seeds = [1101, 1102, 1103]
    if set(confirmation_seeds) & set(config["tuning_seeds"] + config["final_seeds"]):
        raise ValueError("Confirmation, sweep and final seeds must be separate.")
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=False)
    baseline = {a: json.loads(Path(p).read_text()) for a, p in config["algorithm_configs"].items()}
    baseline_config = json.loads(json.dumps(config))
    for algorithm, parameters in baseline.items():
        path = output / f"baseline-{algorithm}.json"
        save(path, parameters)
        baseline_config["algorithm_configs"][algorithm] = str(path)
    save(output / "baseline-experiment.json", baseline_config)
    current = {a: dict(p) for a, p in baseline.items()}
    work = json.loads(json.dumps(config))
    work["algorithm_configs"] = {a: str(output / f"working-{a}.json") for a in baseline}
    work_path = output / "working-experiment.json"
    save(work_path, work)
    for a, p in current.items():
        save(work["algorithm_configs"][a], p)
    # Record the entire protocol before observing any outcomes.
    save(output / "protocol.json", {"sweeps": SWEEPS, "sweep_seconds": 10,
        "sweep_seeds": config["tuning_seeds"], "confirmation_seeds": confirmation_seeds,
        "confirmation_budgets": config["budgets"], "baseline": baseline,
        "inputs": [config["benchmarks"][0], *[d["path"] for d in config["datasets"]["tuning"]]],
        "selection": "Minimize invalid runs, then equal-weight mean of per-instance mean costs divided by the best candidate mean on that instance. Exact ties retain the current setting, then the listed order.",
        "confirmation": "Compare the combined sweep candidate with the original baseline on fresh seeds at final budgets. Freeze the winner before final evaluation; retain baseline on ties.",
        "scope": "One sequential coordinate sweep, not a global optimum or an exhaustive interaction search. A-n32-k5 also belongs to the final benchmark set."})
    decisions = []
    for algorithm, stages in SWEEPS.items():
        for parameter, values in stages:
            folder = output / f"{algorithm}-{parameter}"
            command("experiments.sensitivity", "--config", work_path, "--algorithm", algorithm,
                    "--parameter", parameter, "--values", *values, "--seconds", 10, "--output", folder)
            rows, _, _ = read_results(folder)
            candidates = {str(value): [r for r in rows if float(r["value"]) == value] for value in values}
            preferred = str(current[algorithm].get(parameter))
            if parameter == "fixed_tenure":
                preferred = str(current[algorithm]["tenure_min"]) if current[algorithm]["tenure_min"] == current[algorithm]["tenure_max"] else None
            winner, scores = rank_candidates(candidates, preferred)
            value = values[list(candidates).index(winner)]
            if parameter == "fixed_tenure":
                current[algorithm].update(tenure_min=value, tenure_max=value)
            else:
                current[algorithm][parameter] = value
            save(work["algorithm_configs"][algorithm], current[algorithm])
            decisions.append({"algorithm": algorithm, "parameter": parameter, "selected": value, "scores": scores})
            save(output / "decisions.json", decisions)
            command("experiments.plots", "--results", folder, "--kind", "sensitivity")
            print(f"SELECTED {algorithm} {parameter}={value}", flush=True)
    frozen = {}
    for algorithm in baseline:
        candidates = {}
        for label, parameters in [("baseline", baseline[algorithm]), ("candidate", current[algorithm])]:
            confirmation = json.loads(json.dumps(config))
            confirmation["tuning_seeds"] = confirmation_seeds
            parameter_path = output / f"confirmation-{algorithm}-{label}.json"
            save(parameter_path, parameters)
            confirmation["algorithm_configs"][algorithm] = str(parameter_path)
            config_path = output / f"confirmation-{algorithm}-{label}-experiment.json"
            save(config_path, confirmation)
            folder = output / f"confirm-{algorithm}-{label}"
            command("experiments.run", "--config", config_path, "--phase", "tuning",
                    "--algorithms", algorithm, "--output", folder)
            candidates[label], _, _ = read_results(folder)
            command("experiments.analyze", "--results", folder)
        winner, scores = rank_candidates(candidates, "baseline")
        frozen[algorithm] = dict(baseline[algorithm] if winner == "baseline" else current[algorithm])
        decisions.append({"algorithm": algorithm, "stage": "confirmation", "selected": winner, "scores": scores})
        save(output / "decisions.json", decisions)
        print(f"CONFIRMED {algorithm}: {winner} {frozen[algorithm]}", flush=True)
    # Explicit output files; do not silently change the main configuration.
    for algorithm, parameters in frozen.items():
        save(output / f"selected-{algorithm}.json", parameters)
    final_config = json.loads(json.dumps(config))
    final_config["algorithm_configs"] = {a: str(output / f"selected-{a}.json") for a in frozen}
    save(output / "frozen-experiment.json", final_config)
    print("Tuning complete; selected parameters and frozen configuration saved.", flush=True)


if __name__ == "__main__":
    main()
