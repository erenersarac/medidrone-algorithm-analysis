"""Vary one parameter at a time on the two tuning instances."""

import argparse
import csv
import json
import math
from pathlib import Path

from experiments.run import FIELDS, check_seeds, hardware_description, resolve_parameters, run_one
from src.instances import read_instance


PARAMETERS = {
    "ga": {"population_size": int, "crossover_rate": float, "mutation_rate": float, "elite_count": int},
    "ts": {"fixed_tenure": int, "candidate_count": int, "penalty_initial": float, "penalty_window": int},
}


def study_settings(algorithm, base, parameter, values):
    if parameter not in PARAMETERS[algorithm]:
        raise ValueError(f"Unsupported {algorithm} study parameter: {parameter}")
    converted, configurations = [], []
    for value in values:
        if not math.isfinite(value):
            raise ValueError("Parameter values must be finite.")
        kind = PARAMETERS[algorithm][parameter]
        if kind is int and value != int(value):
            raise ValueError("This parameter requires integer values.")
        value = kind(value)
        settings = dict(base)
        if parameter == "fixed_tenure":
            settings.update(tenure_min=value, tenure_max=value)
        else:
            settings[parameter] = value
        configurations.append(resolve_parameters(algorithm, settings))
        converted.append(value)
    if len(set(converted)) != len(converted) or not converted:
        raise ValueError("Use distinct parameter values.")
    return converted, configurations


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/experiment.json")
    parser.add_argument("--algorithm", choices=["ts", "ga"], required=True)
    parser.add_argument("--parameter", help="Default: fixed_tenure for TS, population_size for GA.")
    parser.add_argument("--values", nargs="+", type=float, required=True)
    parser.add_argument("--seconds", type=float, default=10)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    config = json.loads(Path(args.config).read_text())
    parameters = resolve_parameters(args.algorithm, json.loads(Path(config["algorithm_configs"][args.algorithm]).read_text()))
    parameter = args.parameter or ("fixed_tenure" if args.algorithm == "ts" else "population_size")
    values, configurations = study_settings(args.algorithm, parameters, parameter, args.values)
    if not math.isfinite(args.seconds) or args.seconds <= 0:
        parser.error("Use a finite positive budget.")
    check_seeds(config["tuning_seeds"])
    if set(config["tuning_seeds"]) & set(config["final_seeds"]):
        parser.error("Tuning and final seeds must be disjoint.")
    paths = [config["benchmarks"][0], *[d["path"] for d in config["datasets"]["tuning"]]]
    for path in paths:
        read_instance(path)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=False)
    (output / "hardware.txt").write_text(hardware_description())
    (output / "settings.json").write_text(json.dumps({"phase": "sensitivity",
        "algorithm": args.algorithm, "parameter": parameter, "values": values, "seconds": args.seconds,
        "minimum_cpu_fraction": None,
        "seeds": config["tuning_seeds"], "inputs": paths, "base_parameters": parameters}, indent=2) + "\n")
    with (output / "runs.csv").open("w", newline="") as raw, \
         (output / "solutions.jsonl").open("w") as solutions, \
         (output / "traces.jsonl").open("w") as traces:
        writer = csv.DictWriter(raw, fieldnames=FIELDS + ["parameter", "value"])
        writer.writeheader()
        for value, settings in zip(values, configurations):
            for path in paths:
                for seed in config["tuning_seeds"]:
                    row, solution, events = run_one(path, args.algorithm, seed, args.seconds, settings)
                    run_id = f"{row['instance']}-{args.algorithm}-{value}-{seed}"
                    writer.writerow({"run_id": run_id, **row, "parameter": parameter, "value": value})
                    solutions.write(json.dumps({"run_id": run_id, **solution}) + "\n")
                    for event in events:
                        traces.write(json.dumps({"run_id": run_id, **event}) + "\n")
                    for handle in (raw, solutions, traces):
                        handle.flush()
                    print(f"{run_id}: {row['status']} {row['cost']}", flush=True)
                    if row["reason"].startswith(("validation:", "error:")):
                        raise RuntimeError(row["reason"])


if __name__ == "__main__":
    main()
