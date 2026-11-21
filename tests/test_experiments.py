import json
import csv
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from experiments.run import FIELDS, check_team_instance, main, penalty_pair, run_one
from experiments.analyze import read_results
from experiments.sensitivity import study_settings
from src.instances import generate_instance, read_instance
from src import tabu


@pytest.mark.parametrize("algorithm", ["cw", "ts", "ga"])
def test_end_to_end_validated_result(algorithm):
    params = json.loads(Path(f"configs/{algorithm}.json").read_text()) if algorithm != "cw" else {}
    row, solution, trace = run_one("data/tiny/tiny_7.json", algorithm, 42, 10, params, max_iters=3)
    assert row["status"] == solution["status"] == "ok"
    assert row["cost"] == solution["cost"]
    assert solution["routes"]
    assert trace and trace[-1]["best_cost"] == row["cost"]


@pytest.mark.parametrize("algorithm", ["ts", "ga"])
def test_failed_search_is_retained_without_fake_cost(algorithm):
    row, solution, trace = run_one("data/tiny/tiny_7.json", algorithm, 1, 0, {})
    assert row["status"] == "invalid"
    assert row["cost"] is None and solution["routes"] is None
    assert trace == []


def test_final_team_seed_must_match_saved_data():
    instance = generate_instance(100, 1234, purpose="team")
    check_team_instance(instance, 1234)
    with pytest.raises(ValueError, match="match"):
        check_team_instance(instance, 1235)
    with pytest.raises(ValueError, match="match"):
        check_team_instance(generate_instance(100, 1234, purpose="tuning"), 1234)


@pytest.mark.parametrize("change", [{"crossing_penalty": 0}, {"capacity": 99}, {"max_vehicles": 100}, {"distance_mode": "EUC_2D", "crossing_penalty": 0}])
def test_final_team_rules_are_checked_beyond_metadata(change):
    instance = generate_instance(100, 1234, purpose="team")
    with pytest.raises(ValueError, match="Task 2"):
        check_team_instance(replace(instance, **change), 1234)


def save_run(folder, algorithm="ga"):
    row, solution, events = run_one("data/tiny/tiny_7.json", algorithm, 42, 10, {}, max_iters=1)
    run_id = "check"
    with (folder / "runs.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerow({"run_id": run_id, **row})
    (folder / "solutions.jsonl").write_text(json.dumps({"run_id": run_id, **solution}) + "\n")
    (folder / "traces.jsonl").write_text("".join(json.dumps({"run_id": run_id, **event}) + "\n" for event in events))
    return row, solution, events


def test_resolved_parameters_and_diagnostics_are_saved(tmp_path):
    row, _, _ = save_run(tmp_path)
    assert json.loads(row["parameters"])["population_size"] == 50
    diagnostics = json.loads(row["diagnostics"])
    assert diagnostics["evaluated_tours"] == sum(diagnostics[key] for key in ("split_fast", "split_layered", "split_infeasible"))
    assert diagnostics["population_initial"] == 50
    assert read_results(tmp_path)[0][0]["status"] == "ok"


def test_saved_routes_are_revalidated_before_tables(tmp_path):
    save_run(tmp_path)
    path = tmp_path / "solutions.jsonl"
    record = json.loads(path.read_text())
    record["routes"][0].pop()
    path.write_text(json.dumps(record) + "\n")
    with pytest.raises(ValueError, match="failed validation"):
        read_results(tmp_path)


def test_late_trace_is_rejected(tmp_path):
    save_run(tmp_path)
    path = tmp_path / "traces.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines()]
    records[-1]["elapsed_seconds"] = 10
    path.write_text("".join(json.dumps(record) + "\n" for record in records))
    with pytest.raises(ValueError, match="in-budget"):
        read_results(tmp_path)


def test_crossing_summary_cannot_trust_edited_csv(tmp_path):
    save_run(tmp_path)
    path = tmp_path / "runs.csv"
    with path.open() as handle:
        rows = list(csv.DictReader(handle))
    rows[0]["crossing_edges"] = 999
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="crossing_edges"):
        read_results(tmp_path)


def test_solver_error_preserves_diagnostics_but_is_not_accepted(tmp_path, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("injected scan failure")
    monkeypatch.setattr(tabu, "choose_move", broken)
    row, solution, events = save_run(tmp_path, "ts")
    assert row["status"] == "invalid" and row["cost"] is None
    assert row["reason"].startswith("error:RuntimeError")
    assert solution["routes"] and events  # Retained diagnostic incumbent, not a valid run.
    assert read_results(tmp_path)[0][0]["status"] == "invalid"


def test_penalty_pair_changes_only_name_penalty_and_provenance(tmp_path):
    instance = read_instance("data/tiny/tiny_7.json")
    variants = [read_instance(path) for path in penalty_pair(instance, tmp_path)]
    assert [v.crossing_penalty for v in variants] == [0, 150]
    for variant in variants:
        assert variant.coordinates == instance.coordinates
        assert variant.demands == instance.demands
        assert (variant.capacity, variant.max_vehicles, variant.original_ids) == (instance.capacity, instance.max_vehicles, instance.original_ids)
    for i in range(instance.n + 1):
        for j in range(instance.n + 1):
            assert variants[1].distances[i][j] - variants[0].distances[i][j] == pytest.approx(150 * (instance.sides[i] != instance.sides[j]))


def test_probability_sensitivity_does_not_truncate_values():
    values, configs = study_settings("ga", {}, "mutation_rate", [0.1, 0.2, 0.4])
    assert values == [0.1, 0.2, 0.4]
    assert [config["mutation_rate"] for config in configs] == values
    assert all(config["crossover_rate"] == 0.9 for config in configs)


@pytest.mark.parametrize("parameter, values", [("population_size", [10.5]), ("mutation_rate", [float("nan")]), ("mutation_rate", [0.2, 0.2]), ("mutation_rate", [1.1]), ("candidate_count", [5])])
def test_invalid_sensitivity_settings_rejected(parameter, values):
    with pytest.raises(ValueError):
        study_settings("ga", {}, parameter, values)


@pytest.mark.parametrize("flags", [["--seconds", "nan"], ["--seconds", "-1"], ["--algorithms", "ga", "ga"]])
def test_bad_run_cli_fails_before_creating_output(tmp_path, monkeypatch, flags):
    output = tmp_path / "runs"
    monkeypatch.setattr(sys, "argv", ["run", "--phase", "smoke", "--output", str(output), *flags])
    with pytest.raises(SystemExit):
        main()
    assert not output.exists()


def test_tuning_override_cannot_reuse_final_seed(tmp_path, monkeypatch):
    output = tmp_path / "tuning"
    monkeypatch.setattr(sys, "argv", ["run", "--phase", "tuning", "--seeds", "2001", "--output", str(output)])
    with pytest.raises(SystemExit):
        main()
    assert not output.exists()


def test_penalty_plot_rejects_mismatched_data_and_protocol(tmp_path):
    from experiments.plots import check_penalty_pair
    from src.instances import write_instance
    instance = read_instance("data/tiny/tiny_7.json")
    paths = penalty_pair(instance, tmp_path)
    variants = [read_instance(path) for path in paths]
    rows = [dict(instance=v.name, algorithm="ts", seed=42, budget_seconds=1, parameters="{}") for v in variants]
    records = {str(i): {"instance": v.name, "input_path": path} for i, (v, path) in enumerate(zip(variants, paths))}
    check_penalty_pair(rows, records)
    rows[1]["seed"] = 43
    with pytest.raises(ValueError, match="matching"):
        check_penalty_pair(rows, records)
    rows[1]["seed"] = 42
    shifted = list(variants[1].coordinates)
    shifted[1] = (shifted[1][0] + 1, shifted[1][1])
    write_instance(replace(variants[1], coordinates=tuple(shifted)), paths[1])
    with pytest.raises(ValueError, match="geometry"):
        check_penalty_pair(rows, records)
