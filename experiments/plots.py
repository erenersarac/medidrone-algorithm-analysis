"""Plot saved convergence traces and best routes without running algorithms."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import NullLocator
import numpy as np

from experiments.analyze import load_references, read_results, summarize
from src.instances import read_instance
from src.solution import crossings


def sample_trace(events, grid):
    """Post-step values; no feasible value exists before the first event."""
    values = np.full(len(grid), np.nan)
    index = 0
    best = np.nan
    for i, time in enumerate(grid):
        while index < len(events) and events[index]["elapsed_seconds"] <= time:
            best = events[index]["best_cost"]
            index += 1
        values[i] = best
    return values


def convergence(rows, traces, output):
    # Also reject mixed settings and unequal GA/TS budgets before plotting.
    summarize(rows, {})
    groups = defaultdict(list)
    for row in rows:
        if row["algorithm"] in ("ga", "ts"):
            groups[row["instance"]].append(row)
    for name, group in groups.items():
        if len({r["budget_seconds"] for r in group}) != 1:
            raise ValueError("Convergence comparison needs equal budgets.")
        budget = group[0]["budget_seconds"]
        grid = np.linspace(0, budget, 501)
        fig, ax = plt.subplots(figsize=(7, 4))
        for algorithm, color in [("ga", "#2456a6"), ("ts", "#bb4d26")]:
            runs = [r for r in group if r["algorithm"] == algorithm]
            valid = [r for r in runs if r["status"] == "ok"]
            if not valid:
                continue
            samples = np.array([sample_trace(traces[r["run_id"]], grid) for r in valid])
            available = np.all(np.isfinite(samples), axis=0)
            median = np.full(len(grid), np.nan)
            median[available] = np.median(samples[:, available], axis=0)
            ax.step(grid, median, where="post", color=color,
                    label=f"{algorithm.upper()}: median, {len(valid)}/{len(runs)} valid")
        ax.set(xlabel="Elapsed time (s), including initialization", ylabel="Best feasible cost", title=name)
        ax.legend()
        ax.grid(alpha=0.2)
        fig.tight_layout()
        fig.savefig(output / f"{name}-convergence.png", dpi=160)
        plt.close(fig)


def route_plots(rows, solutions, output):
    names = sorted({row["instance"] for row in rows})
    for name in names:
        valid = [r for r in rows if r["instance"] == name and r["status"] == "ok"]
        if not valid:
            continue
        best = min(valid, key=lambda r: r["cost"])
        record = solutions[best["run_id"]]
        instance = read_instance(record["input_path"])
        fig, ax = plt.subplots(figsize=(6, 6))
        colors = plt.get_cmap("tab20")
        for i, route in enumerate(record["routes"]):
            points = [instance.coordinates[c] for c in [0, *route, 0]]
            ax.plot([p[0] for p in points], [p[1] for p in points], "o-", markersize=3, color=colors(i % 20), label=f"Route {i+1}")
        ax.scatter(*instance.coordinates[0], marker="s", s=90, color="black", zorder=4, label="Depot")
        cross_label = ""
        if instance.distance_mode == "MEDIDRONE":
            ax.axvline(500, color="gray", linestyle="--", linewidth=1)
            counts = [crossings(route, instance) for route in record["routes"]]
            cross_label = f"; {sum(c > 0 for c in counts)} crossing routes, {sum(counts)} crossing edges"
        ax.set(title=f"{name} | {best['algorithm'].upper()} | cost {best['cost']:.2f}\n{cross_label.lstrip('; ')}",
               xlabel="x", ylabel="y")
        ax.set_aspect("equal")
        ax.legend(fontsize=7, loc="best")
        fig.tight_layout()
        fig.savefig(output / f"{name}-routes.png", dpi=160)
        plt.close(fig)


def sensitivity(folder, output):
    rows, solutions, _ = read_results(folder)
    references = load_references(input_paths={r["input_path"] for r in solutions.values()})
    summaries = []
    if len({r["parameter"] for r in rows}) != 1 or len({r["algorithm"] for r in rows}) != 1:
        raise ValueError("A sensitivity plot must vary one parameter of one algorithm.")
    values = sorted({float(row["value"]) for row in rows})
    for value in values:
        for summary in summarize([row for row in rows if float(row["value"]) == value], references):
            summaries.append({"value": value, **summary})
    tables = folder / "tables"
    tables.mkdir(exist_ok=True)
    with (tables / "sensitivity.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)
    for name in sorted({row["instance"] for row in summaries}):
        group = [row for row in summaries if row["instance"] == name]
        has_reference = group[0]["reference"] is not None
        key = "mean_gap_percent" if has_reference else "mean_cost"
        fig, ax = plt.subplots(figsize=(6, 4))
        spread = "std_gap_percent" if has_reference else "std_cost"
        ax.errorbar([r["value"] for r in group],
                    [r[key] if r[key] is not None else np.nan for r in group],
                    yerr=[r[spread] or 0 for r in group], fmt="o-", capsize=4,
                    label="Mean ± sample SD")
        for row in group:
            if row[key] is not None:
                ax.annotate(f"{row['valid']}/{row['attempted']} valid", (row["value"], row[key]),
                            xytext=(0, 8), textcoords="offset points", ha="center", fontsize=8)
        ax.set(xlabel=rows[0]["parameter"].replace("_", " "),
               ylabel="Mean gap to BKS (%)" if has_reference else "Mean feasible cost", title=name)
        ax.margins(x=0.12, y=0.18)
        ax.legend(fontsize=8)
        ax.grid(alpha=0.2)
        fig.tight_layout()
        fig.savefig(output / f"{name}-sensitivity.png", dpi=160)
        plt.close(fig)


def instance_plot(path, output):
    instance = read_instance(path)
    fig, ax = plt.subplots(figsize=(7, 7))
    for side, color, label in [(0, "#2456a6", "European side"), (1, "#bb4d26", "Asian side")]:
        customers = [c for c in range(1, instance.n + 1) if instance.sides[c] == side]
        ax.scatter([instance.coordinates[c][0] for c in customers], [instance.coordinates[c][1] for c in customers],
                   s=[12 + instance.demands[c] for c in customers], color=color, label=label)
    ax.scatter(*instance.coordinates[0], marker="s", color="black", s=90, label="Depot")
    ax.axvline(500, color="gray", linestyle="--")
    ax.set(xlim=(0, 1000), ylim=(0, 1000), aspect="equal", xlabel="x", ylabel="y",
           title=f"{instance.name}: {instance.n} customers, Q={instance.capacity}, K={instance.max_vehicles}")
    ax.legend()
    fig.tight_layout()
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=160)
    plt.close(fig)


def check_penalty_pair(rows, solutions):
    inputs = {record["instance"]: read_instance(record["input_path"]) for record in solutions.values()}
    if len(inputs) != 2:
        raise ValueError("Penalty comparison requires exactly two inputs.")
    a, b = inputs.values()
    if ({a.crossing_penalty, b.crossing_penalty} != {0, 150}
            or a.distance_mode != "MEDIDRONE" or b.distance_mode != "MEDIDRONE"
            or not a.metadata.get("penalty_comparison_source")
            or a.metadata.get("penalty_comparison_source") != b.metadata.get("penalty_comparison_source")
            or (a.coordinates, a.demands, a.capacity, a.max_vehicles) != (b.coordinates, b.demands, b.capacity, b.max_vehicles)):
        raise ValueError("Penalty inputs must share geometry, demands, fleet, capacity and source, at P=0/P=150.")
    settings = {name: {(r["algorithm"], r["seed"], r["budget_seconds"], r["parameters"]) for r in rows if r["instance"] == name}
                for name in inputs}
    if not settings[a.name] or settings[a.name] != settings[b.name]:
        raise ValueError("Penalty variants require matching algorithms, seeds, budgets and parameters.")
    return inputs


def penalty_plot(rows, solutions, output):
    inputs = check_penalty_pair(rows, solutions)
    summaries = summarize(rows, {})
    groups = defaultdict(list)
    for summary in summaries:
        instance = inputs[summary["instance"]]
        groups[summary["algorithm"]].append((instance.crossing_penalty, summary))
    fig, ax = plt.subplots(figsize=(6, 4))
    for algorithm, group in sorted(groups.items()):
        group.sort(key=lambda pair: pair[0])
        ax.plot([p for p, _ in group], [s["mean_crossing_routes"] if s["mean_crossing_routes"] is not None else np.nan for _, s in group], "o-", label=algorithm.upper())
    ax.set(xlabel="Crossing penalty P", ylabel="Mean routes crossing the boundary",
           title="Same customers and demands; depot edges included")
    ax.legend()
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(output / "penalty-crossings.png", dpi=160)
    plt.close(fig)


def complexity(folder, output):
    with (folder / "iterations.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    settings_path = folder / "settings.json"
    settings = json.loads(settings_path.read_text()) if settings_path.exists() else {}
    if settings.get("minimum_cpu_fraction") is not None:
        from experiments.run import check_cpu_allocation
        for row in rows:
            check_cpu_allocation({"runtime_seconds": float(row["runtime_seconds"]),
                                  "cpu_seconds": float(row["cpu_seconds"])}, settings["minimum_cpu_fraction"])
    slopes = []
    fig, ax = plt.subplots(figsize=(6, 4))
    for algorithm in ("ga", "ts"):
        groups = defaultdict(list)
        for row in rows:
            if row["algorithm"] == algorithm and row["completed"] == "True":
                groups[int(row["n"])].append(float(row["seconds_per_iteration"]))
        ns = np.array(sorted(groups))
        medians = np.array([np.median(groups[n]) for n in ns])
        if len(ns) < 2:
            continue
        slope, intercept = np.polyfit(np.log(ns), np.log(medians), 1)
        slopes.append({"algorithm": algorithm, "slope": slope, "intercept": intercept, "sizes": len(ns)})
        ax.loglog(ns, medians, "o-", label=f"{algorithm.upper()}, slope={slope:.2f}")
        ax.loglog(ns, np.exp(intercept) * ns**slope, "--", alpha=0.4)
    ax.set(xlabel="Customers (n)", ylabel="Median seconds per completed iteration/generation",
           title="Fixed-work timing; initialization excluded")
    sizes = sorted({int(row["n"]) for row in rows})
    ax.set_xticks(sizes, labels=[str(n) for n in sizes])
    ax.xaxis.set_minor_locator(NullLocator())
    ax.legend()
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(output / "scaling.png", dpi=160)
    plt.close(fig)
    tables = folder / "tables"
    tables.mkdir(exist_ok=True)
    with (tables / "slopes.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["algorithm", "slope", "intercept", "sizes"])
        writer.writeheader()
        writer.writerows(slopes)
    with (folder / "deltas.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    fig, ax = plt.subplots(figsize=(6, 4))
    for method in ("delta", "full"):
        groups = defaultdict(list)
        for row in rows:
            if row["method"] == method:
                groups[int(row["n"])].append(float(row["seconds_per_candidate"]))
        ns = sorted(groups)
        ax.plot(ns, [1e6 * np.median(groups[n]) for n in ns], "o-", label=method)
    ax.set(xlabel="Customers (n)", ylabel="Median microseconds per candidate",
           title="Same candidates and initial state\nFull evaluation includes copying and applying the move")
    ax.legend()
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(output / "deltas.png", dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results")
    parser.add_argument("--kind", choices=["all", "convergence", "routes", "sensitivity", "complexity", "instance", "penalty"], default="all")
    parser.add_argument("--instance", help="Generate only this instance's figure(s).")
    parser.add_argument("--input", help="Input file for the unsolved instance plot.")
    parser.add_argument("--output", help="PNG path for the unsolved instance plot.")
    args = parser.parse_args()
    if args.kind == "instance":
        if not args.input or not args.output:
            parser.error("Instance plots require --input and --output.")
        instance_plot(args.input, args.output)
        print(args.output)
        return
    if not args.results:
        parser.error("Saved-run plots require --results.")
    folder = Path(args.results)
    output = folder / "figures"
    output.mkdir(exist_ok=True)
    if args.kind in ("sensitivity", "complexity"):
        {"sensitivity": sensitivity, "complexity": complexity}[args.kind](folder, output)
        print(output)
        return
    rows, solutions, traces = read_results(folder)
    if args.instance:
        rows = [r for r in rows if r["instance"] == args.instance]
        if not rows:
            raise ValueError("Requested instance has no recorded runs.")
    if args.kind in ("all", "convergence"):
        convergence(rows, traces, output)
    if args.kind in ("all", "routes"):
        route_plots(rows, solutions, output)
    if args.kind == "penalty":
        penalty_plot(rows, solutions, output)
        route_plots(rows, solutions, output)
    print(output)


if __name__ == "__main__":
    main()
