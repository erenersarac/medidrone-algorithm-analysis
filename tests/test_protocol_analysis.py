import json
from pathlib import Path

import pytest

from experiments.analyze import check_saved_protocol, load_references
from src.instances import generate_instance, read_instance, write_instance


def final_records(tmp_path):
    config = json.loads(Path("configs/experiment.json").read_text())
    team = tmp_path / "team.json"
    write_instance(generate_instance(100, 1234, name="medidrone_team", purpose="team"), team)
    paths = config["benchmarks"] + [entry["path"] for entry in config["datasets"]["tiny"]] + [str(team)]
    parameters = {key: json.loads(Path(path).read_text()) for key, path in config["algorithm_configs"].items()}
    settings = {"phase": "final", "inputs": paths, "seeds": config["final_seeds"],
                "algorithms": ["cw", "ts", "ga"], "seconds_override": None, "max_iters": None,
                "budgets": config["budgets"], "parameters": parameters, "team_seed": 1234}
    (tmp_path / "settings.json").write_text(json.dumps(settings))
    rows = []
    for path in paths:
        instance = read_instance(path)
        for algorithm in settings["algorithms"]:
            for seed in settings["seeds"][:1] if algorithm == "cw" else settings["seeds"]:
                rows.append({"instance": instance.name, "algorithm": algorithm, "seed": seed,
                    "budget_seconds": 30 if instance.n <= 50 else 60,
                    "parameters": json.dumps({**parameters.get(algorithm, {}), "max_iters": None}, sort_keys=True)})
    return rows


def test_complete_final_schedule_is_accepted(tmp_path):
    rows = final_records(tmp_path)
    assert len(rows) == 168  # 8 inputs, one CW + ten TS + ten GA runs each.
    check_saved_protocol(rows, tmp_path)


@pytest.mark.parametrize("change", ["missing_run", "missing_algorithm", "wrong_seed", "wrong_budget", "wrong_parameters"])
def test_partial_or_changed_final_cannot_produce_final_tables(tmp_path, change):
    rows = final_records(tmp_path)
    if change == "missing_run":
        rows.pop()
    elif change == "missing_algorithm":
        rows = [row for row in rows if row["algorithm"] != "ts"]
    elif change == "wrong_seed":
        rows[-1]["seed"] = 42
    elif change == "wrong_budget":
        rows[-1]["budget_seconds"] = 15
    else:
        rows[-1]["parameters"] = "{}"
    with pytest.raises(ValueError, match="Incomplete or inconsistent"):
        check_saved_protocol(rows, tmp_path)


def sensitivity_records(tmp_path):
    from experiments.sensitivity import study_settings
    base = json.loads(Path("configs/ga.json").read_text())
    paths = ["data/benchmarks/A-n32-k5.vrp", "data/tuning/tuning_60.json"]
    seeds = [1001, 1002, 1003]
    values, configs = study_settings("ga", base, "mutation_rate", [0.1, 0.3])
    settings = {"phase": "sensitivity", "inputs": paths, "seeds": seeds, "algorithm": "ga",
                "parameter": "mutation_rate", "values": values, "base_parameters": base, "seconds": 0.5}
    (tmp_path / "settings.json").write_text(json.dumps(settings))
    rows = [{"instance": read_instance(path).name, "algorithm": "ga", "seed": seed,
             "budget_seconds": 0.5, "parameters": json.dumps({**config, "max_iters": None}, sort_keys=True),
             "parameter": "mutation_rate", "value": str(value)}
            for value, config in zip(values, configs) for path in paths for seed in seeds]
    return rows


def test_saved_sensitivity_protocol_is_accepted(tmp_path):
    check_saved_protocol(sensitivity_records(tmp_path), tmp_path)


@pytest.mark.parametrize("change", ["budget", "other_parameter", "varied_value", "seed", "missing_run"])
def test_one_factor_study_rejects_changed_protocol(tmp_path, change):
    rows = sensitivity_records(tmp_path)
    if change == "budget":
        rows[-1]["budget_seconds"] = 2
    elif change == "other_parameter":
        settings = json.loads(rows[-1]["parameters"])
        settings["population_size"] = 100
        rows[-1]["parameters"] = json.dumps(settings, sort_keys=True)
    elif change == "varied_value":
        rows[-1]["value"] = "0.9"
    elif change == "seed":
        rows[-1]["seed"] = 42
    else:
        rows.pop()
    with pytest.raises(ValueError, match="Incomplete or inconsistent"):
        check_saved_protocol(rows, tmp_path)


def test_saved_reference_solutions_and_exact_inputs_are_valid():
    assert len(load_references()) == 7


def test_bks_cannot_disagree_with_published_solution(tmp_path):
    references = json.loads(Path("data/references.json").read_text())
    references["A-n32-k5"]["bks"] = 700
    path = tmp_path / "references.json"
    path.write_text(json.dumps(references))
    with pytest.raises(ValueError, match="BKS metadata"):
        load_references(path)


def test_exact_optimum_cannot_be_reused_after_demand_change(tmp_path):
    references = json.loads(Path("data/references.json").read_text())
    data = json.loads(Path("data/tiny/tiny_7.json").read_text())
    data["demands"][1] += 1  # Geometry and the old route's distance are unchanged.
    input_path = tmp_path / "tiny_7.json"
    input_path.write_text(json.dumps(data))
    references["tiny_7"]["path"] = str(input_path)
    path = tmp_path / "references.json"
    path.write_text(json.dumps(references))
    with pytest.raises(ValueError, match="stale or incomplete"):
        load_references(path)


def test_required_reference_cannot_silently_disappear(tmp_path):
    references = json.loads(Path("data/references.json").read_text())
    del references["A-n32-k5"]
    path = tmp_path / "references.json"
    path.write_text(json.dumps(references))
    with pytest.raises(ValueError, match="Missing required"):
        load_references(path, ["data/benchmarks/A-n32-k5.vrp"])
