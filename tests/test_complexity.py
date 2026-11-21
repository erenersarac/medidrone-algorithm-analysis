import csv
import sys

from experiments.complexity import main


def test_fixed_work_cli_records_both_solvers_and_delta_methods(tmp_path, monkeypatch):
    output = tmp_path / "timings"
    monkeypatch.setattr(sys, "argv", ["complexity", "--sizes", "12", "--iterations", "1",
        "--repeats", "1", "--candidates", "8", "--output", str(output)])
    main()
    with (output / "iterations.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    assert {r["algorithm"] for r in rows} == {"ga", "ts"}
    assert all(r["completed"] == "True" and r["feasible"] == "True" for r in rows)
    with (output / "deltas.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    assert {r["method"] for r in rows} == {"delta", "full"}
    assert len({r["candidates"] for r in rows}) == 1
