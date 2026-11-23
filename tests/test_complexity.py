import csv
import json
import sys

import pytest

from experiments.complexity import main


def test_timing_plot_rejects_insufficient_cpu_time(tmp_path):
    from experiments.plots import complexity
    (tmp_path / "settings.json").write_text(json.dumps({"minimum_cpu_fraction": 0.9}))
    (tmp_path / "iterations.csv").write_text("runtime_seconds,cpu_seconds\n10,4\n")
    with pytest.raises(ValueError, match="Insufficient CPU"):
        complexity(tmp_path, tmp_path / "figures")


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
