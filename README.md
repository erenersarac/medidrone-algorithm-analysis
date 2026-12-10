# MediDrone

CMP3005 Analysis of Algorithms term project, 2026–27.

We compare Clarke–Wright, Tabu Search, and a genetic algorithm for capacitated
vehicle routing. The algorithms are written in Python. The GA decodes customer
permutations with Split; TS uses relocate, swap, 2-opt, and 2-opt* moves.

Team: Eren Ersaraç, Yusuf Şamil Seyfioğlu, Barış Dokgöz.

## Run locally

Tested with Python 3.12.14. Run commands from the repository root.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
```

The solvers use only the standard library; NumPy and Matplotlib are used for
analysis and plots.

## Files

| Directory | Contents |
| --- | --- |
| `src/` | Input parser/generator, solvers, move deltas, shared timing, independent validator |
| `tests/` | Split versus exhaustive cuts, move deltas versus recomputation, invalid solutions, solver and experiment checks |
| `configs/` | Algorithm parameters, datasets, seeds, time budgets |
| `data/` | Four benchmarks, tiny and tuning instances, reference costs and sources |
| `experiments/` | Run collection, summaries, plots, timing and sensitivity studies |
| `results/` | Raw runs, routes, improvement traces, exact solutions, generated tables and figures |

The team seed is `2652 + 6873 + 3311 = 12836`: each four-digit suffix is treated
as a number. The saved team instance has 100 customers, total demand 1521,
capacity 100 and a fleet limit of 17. The completed studies are organized as follows:

| Results directory | Contents |
| --- | --- |
| `final/` | Final comparisons, raw runs, routes, traces, tables and figures |
| `tuning/` | Parameter sweeps, confirmation runs and frozen settings |
| `complexity/` | Scaling measurements and delta versus full evaluation |
| `penalty/` | Matched experiments with and without the Bosphorus penalty |
| `exact/` | Exact solutions for the three tiny instances |

Development checks and interrupted batches are archived outside the submission
and remain available in Git history. They are not pooled with the completed studies.
All recorded outcomes within the retained studies, including invalid ones, are kept.

The final batch contains 160 valid GA/TS runs and eight CW baselines. The raw CW
solution for A-n45-k6 uses seven routes against a limit of six, so it is recorded
as invalid and excluded from cost/gap statistics. All 60 GA/TS runs on the tiny
instances reached their exact optima. The separate penalty study contains 40 valid
GA/TS runs and two valid CW baselines. Summaries, routes and improvement traces
are saved alongside each batch; the two summary tables are
[`results/final/tables/summary.csv`](results/final/tables/summary.csv) and
[`results/penalty/tables/summary.csv`](results/penalty/tables/summary.csv).

## Data and exact references

The four Augerat inputs and reference solutions come from
[CVRPLIB](https://galgos.inf.puc-rio.br/cvrplib/en/instances).
`data/references.json` records their sources, retrieval date, fleet limits, costs,
and independently checked route counts. Benchmark distances use `floor(d + 0.5)`.
Generated instances use unrounded Euclidean distances plus 150 for each edge
crossing the x=500 boundary. The depot belongs to the x>=500 side.

The saved 7-, 8-, and 9-customer instances have exact references obtained by
enumerating every permutation and optimally splitting each one. To recompute one
into a new file:

```bash
python -m src.exact --instance data/tiny/tiny_7.json --output results/recheck/tiny_7.json
```

Use `tiny_8` and `tiny_9` in both paths for the other two. A fixed permutation's
Split optimum is not necessarily the global routing optimum.
Each exact record includes the input used to obtain it. Analysis checks this input
and the saved reference routes before computing gaps; changed demands or geometry
require a new exact reference. Benchmark BKS values are checked against their
saved CVRPLIB solutions as well.

Tiny and tuning data are already saved. The generator accepts `--dataset tiny`,
`--dataset tuning`, or `--dataset team` and refuses to overwrite existing inputs.
After recording the real team seed in `configs/experiment.json`:

```bash
python -m src.instances generate --config configs/experiment.json --dataset team
```

## Experiments

A short check on the two benchmark sizes:

```bash
python -m experiments.run --phase smoke --instances data/benchmarks/A-n32-k5.vrp data/benchmarks/A-n80-k10.vrp --seconds 2 --output results/smoke-new
python -m experiments.analyze --results results/smoke-new
python -m experiments.plots --results results/smoke-new
```

Each run saves its fully resolved parameters and seed in `runs.csv`. `solutions.jsonl`
contains routes, and `traces.jsonl` contains the first feasible solution and later
improvements. Parsing and common distance construction happen before the budget;
CW initialization, GA population construction, and TS preprocessing happen inside it.
Every returned solution is independently checked against the raw input.
Table and figure commands recheck the saved routes, costs, and trace consistency.
Final tables also require the complete schedule in `settings.json`: four benchmarks,
three tiny inputs, one team input, ten runs each for GA/TS, and one CW run per input.
An interrupted batch cannot be presented as a completed final experiment.
GA diagnostics record completed Split evaluations by branch and actual population
sizes. TS diagnostics identify a compressed CW start, initial overload, candidate
evaluations, tabu resets, and final penalty. Actual budget overruns are recorded.

To check a saved solution separately:

```bash
python -m src.validate --instance data/tiny/tiny_7.json --solution results/exact/tiny_7.json
python -m src.validate --instance data/benchmarks/A-n32-k5.vrp --solution results/final/solutions.jsonl --run-id A-n32-k5-ts-2001
```

The checker reads the raw instance itself and returns a nonzero exit status for
an invalid solution.

Failed attempts remain in the CSV with `status=invalid` and a reason. Their costs
are excluded from summary statistics, which also report successful/attempted runs.
CW is run once per input. GA and TS use the same configured budgets and seed lists.
Solver errors retain the diagnostic incumbent/trace, are marked invalid, and stop
the batch after saving the failed record. A normal timeout without feasibility is
recorded and the batch continues. An invalid raw CW baseline is retained separately
from any feasible result; the summary includes its raw cost and route count.

Tune on A-n32-k5 and the separate 60-customer synthetic instance:

```bash
python -m experiments.run --phase tuning --seconds 10 --output results/tuning-new
python -m experiments.sensitivity --algorithm ts --values 5 8 12 16 --seconds 10 --output results/tenure-study
python -m experiments.plots --results results/tenure-study --kind sensitivity
```

For the complete parameter-selection procedure in a new output directory:

```bash
python -m experiments.tune --config results/tuning/baseline-experiment.json --output results/tuning-new
```

This performs one sequential sweep of GA population size, crossover and mutation
rates, then TS tenure, candidate count and initial penalty. Each setting gets three
seeds and ten seconds on each tuning input. Selection first minimizes failed runs,
then the equally weighted mean of each input's normalized mean cost. Costs from
different inputs are never pooled directly. The combined candidate is checked
against the original settings on three fresh seeds at the final 30/60-second
budgets. Ties keep the original settings. All choices and the protocol are saved
under the output directory; `frozen-experiment.json` names the selected configs.
This is a controlled search over the listed settings, not a claim of globally
optimal parameters. A-n32-k5 is used in both tuning and final evaluation.

The recorded study contains 114 sweep runs and 24 fresh-seed confirmation runs,
all independently valid. Selected settings are GA population 30, crossover 0.9
and mutation 0.1; TS tenure 8, 15 candidates and initial penalty 1. The GA keeps
two elites, a fixed design choice throughout tuning.
Full comparisons are in `results/tuning/decisions.json`; the original settings
remain in `results/tuning/baseline-*.json`. With fixed tenure, this TS has a
deterministic search trajectory. Repeated seeded runs therefore measure timed
repeatability, not ten independent randomized search paths. No significance
claim is made from these repetitions.

The initial tuning records predate CPU-time instrumentation. The completed final,
penalty and complexity batches record process CPU time as an observation, with
no CPU-based exclusions, retries or stopping. Each scheduled GA/TS run was kept
with its original seed, settings and full wall-clock budget. Earlier attempts with
a CPU threshold are archived separately and are not used in these results.
Legacy exclusion checks remain available for reading those earlier records.

The final and penalty batches ran serially in a local temporary copy outside
Desktop, then were copied back. No other applications or system services were
stopped. Background load was present: the final GA/TS runs had a median CPU-time
to elapsed-time ratio of 99.44%, with a minimum of 79.99%; the penalty study's
minimum was 99.82%. These are not measurements on an otherwise idle machine.
The summary records mean/minimum CPU ratios for runs lasting at least one second,
along with sample standard deviations for cost, runtime and gap. CPU time does
not measure clock frequency or eliminate timing noise.

The sensitivity command changes fixed TS tenure. For GA, use `--algorithm ga` and
population sizes such as `--values 30 50 80`. All other settings stay fixed. The
synthetic tuning input has no known optimum, so its figure shows cost, not a gap.
Choose parameters using both tuning instances; do not pool their raw costs.
Study plots check that the selected parameter is the only setting that changes,
with matching seeds and budgets at every value.
Other supported studies are GA `crossover_rate`, `mutation_rate`, `elite_count`,
and TS `candidate_count`, `penalty_initial`, `penalty_window`. For example:

```bash
python -m experiments.sensitivity --algorithm ga --parameter mutation_rate --values 0.1 0.2 0.4 --seconds 10 --output results/mutation-study
python -m experiments.plots --results results/mutation-study --kind sensitivity
```

Tuning seed overrides cannot use reserved final seeds. Unknown algorithm config
keys are rejected, so a misspelled parameter cannot silently use a default.

To repeat the final batch with the frozen settings in a new directory:

```bash
python -m experiments.run --config results/tuning/frozen-experiment.json --phase final --output results/final-new
python -m experiments.analyze --results results/final-new
python -m experiments.plots --results results/final-new
```

Final runs use ten seeds, 30 seconds through 50 customers and 60 seconds above
that. The four benchmarks plus team instance allocate 80 minutes to GA/TS;
the tiny runs and other studies take additional time. Run timing experiments
serially and avoid competing workloads when possible. Output folders must be new.
Wall-clock stopping can change the last completed iteration between machines or
runs; fixed seeds do not imply byte-identical timed results. The recorded hardware
is an Apple M2 with eight physical cores and 8 GiB RAM (`results/final/hardware.txt`).

Generate the unsolved team-instance figure for M1 after generating the real data:

```bash
python -m experiments.plots --kind instance --input data/team/medidrone_team.json --output results/final/figures/medidrone_team-instance.png
```

Compare the crossing penalty on exactly the same customers and demands:

```bash
python -m experiments.run --config results/tuning/frozen-experiment.json --phase penalty --output results/penalty-new
python -m experiments.analyze --results results/penalty-new
python -m experiments.plots --results results/penalty-new --kind penalty
```

This saves P=0 and P=150 copies of the actual team data under the output folder,
then uses matching seeds, parameters, and budgets for both. The summary includes
crossing edges, routes that cross, and distance without the penalty. Total costs
belong to different objectives and must not be treated as a common BKS gap.
For a pipeline check before team data exist, explicitly pass a generated input
with `--instances`, a short `--seconds` budget, and `--seeds`. Such a run is a pilot.

## Tables and figures

These commands regenerate outputs from saved records without rerunning solvers:

| Output | Command |
| --- | --- |
| Cost, runtime, gap, success count, tiny optimum hits | `python -m experiments.analyze --results results/final` |
| Convergence | `python -m experiments.plots --results results/final --kind convergence` |
| Best routes | `python -m experiments.plots --results results/final --kind routes` |
| One instance's routes | `python -m experiments.plots --results results/final --kind routes --instance medidrone_team` |
| Recorded TS tenure table and figures | `python -m experiments.plots --results results/tuning/ts-fixed_tenure --kind sensitivity` |
| Penalty summary | `python -m experiments.analyze --results results/penalty` |
| Penalty comparison and routes | `python -m experiments.plots --results results/penalty --kind penalty` |
| Timing slopes and figures | `python -m experiments.plots --results results/complexity --kind complexity` |

Convergence uses post-step interpolation on a common time grid. Values are absent
before feasibility and held through the budget after the final improvement.
The median starts when every successful run has a feasible value; the legend
states the number of successful runs.

Collect fixed-work timing samples separately:

```bash
python -m experiments.complexity --config results/tuning/frozen-experiment.json --sizes 50 100 200 400 800 --iterations 20 --repeats 3 --output results/complexity-new
python -m experiments.plots --results results/complexity-new --kind complexity
```

Initialization is recorded separately. Incomplete iteration targets are excluded
from slope fitting. Delta and full evaluation replay the same candidate moves
from the same state; full evaluation includes route copying, move application,
and rescoring. The completed study has 30 solver samples, all reaching 20
iterations, and 30 delta/full-evaluation samples with 500 identical candidates
per comparison. Median full-evaluation/delta time ratios range from 1.27 at n=50
to 19.73 at n=800.

The fitted timing slopes are 0.50 for GA and 1.16 for TS. They describe this
fixed-work sample, not worst-case complexity. GA's layered-Split share changes
with size, falling from about 48% at n=50 to zero at n=400 and n=800; this changes
the work done per generation. All GA/TS timing runs at n=400 and n=800, and TS
at n=200, completed their iteration targets without finding a feasible solution.
Their timings are retained, with feasibility recorded separately.
