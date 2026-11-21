import json
import sys
from pathlib import Path

import pytest

from experiments import run
from src.budget import BudgetExpired
from src.instances import generate_instance, write_instance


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
