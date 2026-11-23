import json
import sys
from pathlib import Path

import pytest

from experiments import run
from src.budget import BudgetExpired
from src.instances import generate_instance, write_instance


def test_cpu_guard_rejects_starved_run_and_accepts_busy_cpu():
    with pytest.raises(ValueError, match="Insufficient CPU"):
        run.check_cpu_allocation({"runtime_seconds": 30, "cpu_seconds": 12})
    with pytest.raises(ValueError, match="Insufficient CPU"):
        run.check_cpu_allocation({"runtime_seconds": 30, "cpu_seconds": None})
    run.check_cpu_allocation({"runtime_seconds": 30, "cpu_seconds": 29.5})
    run.check_cpu_allocation({"runtime_seconds": 0.001, "cpu_seconds": 0.0001})


def test_analysis_rejects_saved_cpu_interference_before_plotting(tmp_path):
    from experiments.analyze import check_saved_protocol
    (tmp_path / "settings.json").write_text(json.dumps({"phase": "penalty", "minimum_cpu_fraction": 0.9}))
    with pytest.raises(ValueError, match="Insufficient CPU"):
        check_saved_protocol([{"runtime_seconds": 60, "cpu_seconds": 25}], tmp_path)


def test_observational_cpu_logging_does_not_abort_or_retry(tmp_path, monkeypatch):
    import csv
    original = run.run_one
    calls = []
    def low_cpu(path, algorithm, seed, seconds, parameters, max_iters):
        calls.append(seed)
        row, solution, trace = original(path, algorithm, seed, seconds, parameters, 0)
        row.update(runtime_seconds=seconds, cpu_seconds=seconds / 2, overrun_seconds=0)
        return row, solution, trace
    output = tmp_path / "observed"
    monkeypatch.setattr(run, "run_one", low_cpu)
    monkeypatch.setattr(sys, "argv", ["run", "--phase", "tuning", "--instances", "data/tiny/tiny_7.json",
        "--algorithms", "ga", "--seeds", "1001", "--seconds", "2", "--output", str(output)])
    run.main()
    assert calls == [1001]
    with (output / "runs.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1 and float(rows[0]["cpu_seconds"]) == 1
    assert json.loads((output / "settings.json").read_text())["minimum_cpu_fraction"] is None
    assert not (output / "excluded_cpu.jsonl").exists()


@pytest.mark.parametrize("team_count", [0, 2])
def test_final_requires_exactly_one_team_input_before_creating_output(tmp_path, monkeypatch, team_count):
    config = json.loads(Path("configs/experiment.json").read_text())
    config["team_seed"] = 1234
    config["datasets"]["team"] = [{"path": f"missing_team_{i}.json"} for i in range(team_count)]
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))
    output = tmp_path / "final"
    monkeypatch.setattr(sys, "argv", ["run", "--phase", "final", "--config", str(path), "--output", str(output)])
    with pytest.raises(SystemExit):
        run.main()
    assert not output.exists()


def test_timeout_record_uses_one_runtime_sample(monkeypatch):
    class AdvancingClock:
        def __init__(self, seconds):
            self.seconds, self.time = seconds, 1.0

        def elapsed(self):
            self.time += 0.01
            return self.time

    def timeout(*args, **kwargs):
        raise BudgetExpired

    monkeypatch.setattr(run, "Deadline", AdvancingClock)
    monkeypatch.setattr(run.clarke_wright, "solve", timeout)
    row, solution, trace = run.run_one("data/tiny/tiny_7.json", "cw", 42, 0.1, {})
    assert row["status"] == "invalid"
    assert row["reason"] == "no_feasible:time_limit"
    assert row["overrun_seconds"] == row["runtime_seconds"] - row["budget_seconds"]
    assert solution["routes"] is None and trace == []


def test_final_settings_preserve_team_seed_convention(tmp_path, monkeypatch):
    config = json.loads(Path("configs/experiment.json").read_text())
    config["team_seed"] = 1234
    team_path = tmp_path / "team.json"
    write_instance(generate_instance(100, 1234, name="medidrone_team", purpose="team"), team_path)
    config["datasets"]["team"][0]["path"] = str(team_path)
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))
    output = tmp_path / "final"
    monkeypatch.setattr(sys, "argv", ["run", "--phase", "final", "--config", str(path), "--output", str(output)])

    class ReachedRuns(Exception):
        pass

    def stop_before_running(*args, **kwargs):
        raise ReachedRuns

    monkeypatch.setattr(run, "run_one", stop_before_running)
    with pytest.raises(ReachedRuns):
        run.main()
    settings = json.loads((output / "settings.json").read_text())
    assert settings["team_seed"] == 1234
    assert settings["seed_interpretation"] == config["seed_interpretation"]
