import copy
import csv
import json

import pytest

from experiments import run
from experiments.analyze import check_cpu_exclusions


@pytest.fixture
def sample():
    row, solution, trace = run.run_one("data/tiny/tiny_7.json", "ga", 42, 30, {}, 0)
    row.update(runtime_seconds=30, cpu_seconds=30)
    return row, solution, trace


def call_retry(tmp_path, monkeypatch, attempts, retries=3):
    calls = []
    def fake(*args):
        calls.append(args)
        return copy.deepcopy(attempts[len(calls) - 1])
    monkeypatch.setattr(run, "run_one", fake)
    monkeypatch.setattr(run, "sleep", lambda _: None)
    result = run.run_with_cpu_retries("data/tiny/tiny_7.json", "ga", 42, 30, {},
                                      tmp_path, "tiny_7-ga-42", 0, retries)
    return result, calls


def test_first_eligible_attempt_wins_even_if_its_cost_is_worse(tmp_path, monkeypatch, sample):
    poor_cpu, eligible = copy.deepcopy(sample), copy.deepcopy(sample)
    poor_cpu[0].update(cpu_seconds=15, cost=1)
    eligible[0]["cost"] = 9999
    result, calls = call_retry(tmp_path, monkeypatch, [poor_cpu, eligible, sample])
    assert len(calls) == 2 and calls[0] == calls[1]
    assert result[0]["cost"] == 9999
    assert json.loads(result[0]["diagnostics"])["cpu_retries"] == 1
    excluded = json.loads((tmp_path / "excluded_cpu.jsonl").read_text())
    assert excluded["row"]["cost"] == 1 and excluded["attempt"] == 1


@pytest.mark.parametrize("reason", ["no_feasible:time_limit", "error:example", "validation:example"])
def test_solution_failure_is_not_a_reason_to_retry(tmp_path, monkeypatch, sample, reason):
    failed = copy.deepcopy(sample)
    failed[0].update(status="invalid", cost=None, reason=reason)
    if reason.startswith(("error:", "validation:")):
        failed[0]["cpu_seconds"] = 1
    _, calls = call_retry(tmp_path, monkeypatch, [failed])
    assert len(calls) == 1
    assert not (tmp_path / "excluded_cpu.jsonl").exists()


def test_retry_limit_preserves_every_failed_attempt(tmp_path, monkeypatch, sample):
    failed = copy.deepcopy(sample)
    failed[0]["cpu_seconds"] = 10
    with pytest.raises(RuntimeError, match="retry limit"):
        call_retry(tmp_path, monkeypatch, [failed, failed, failed], retries=2)
    assert len((tmp_path / "excluded_cpu.jsonl").read_text().splitlines()) == 3


def test_exclusion_audit_checks_the_cpu_criterion_and_recorded_attempts(tmp_path, monkeypatch, sample):
    poor_cpu = copy.deepcopy(sample)
    poor_cpu[0]["cpu_seconds"] = 15
    result, _ = call_retry(tmp_path, monkeypatch, [poor_cpu, sample])
    (tmp_path / "settings.json").write_text(json.dumps({"cpu_retry_limit": 3, "minimum_cpu_fraction": 0.9}))
    accepted = {"run_id": "tiny_7-ga-42", **result[0]}
    solutions = {accepted["run_id"]: result[1]}
    check_cpu_exclusions(tmp_path, [accepted], solutions)
    # A false retry count must not let an excluded attempt disappear.
    accepted["diagnostics"] = json.dumps({"cpu_retries": 0})
    with pytest.raises(ValueError, match="retry count"):
        check_cpu_exclusions(tmp_path, [accepted], solutions)
    accepted["diagnostics"] = result[0]["diagnostics"]
    record = json.loads((tmp_path / "excluded_cpu.jsonl").read_text())
    record["row"]["cpu_seconds"] = 30
    (tmp_path / "excluded_cpu.jsonl").write_text(json.dumps(record) + "\n")
    csv_path = tmp_path / "excluded_cpu.csv"
    with csv_path.open() as handle:
        saved = list(csv.DictReader(handle))
    saved[0]["cpu_seconds"] = "30"
    with csv_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(saved[0]))
        writer.writeheader()
        writer.writerows(saved)
    with pytest.raises(ValueError, match="improperly excluded"):
        check_cpu_exclusions(tmp_path, [accepted], solutions)
