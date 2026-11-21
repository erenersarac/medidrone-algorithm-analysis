# MediDrone project plan

Build a correct, reproducible CMP 3005 submission that every team member can explain. Keep a feature if the assignment requires it or it catches a plausible correctness error. Add other work only after the required submission is ready.

Source: Dr. Günet Eroğlu, `CMP3005_Term_Project_2026-27.pdf`, pages 1–7. The assignment determines required content; the implementation choices below are ours.

## Decisions and current state

- Team: Eren Ersaraç, Yusuf Şamil Seyfioğlu, and Barış Dokgöz.
- Language: Python. Documentation, report, and slides will be in English.
- Algorithms use ordinary Python data structures. No Numba or JIT.
- The repository is connected. Core solvers, validation, tests, and experiment commands run locally. Final experiments and written submissions are not complete.
- Student ID suffixes are pending. Only the last four digits of each ID are needed to calculate the final team seed. Development can proceed with public benchmarks and labeled temporary data.
- Our working seed interpretation is the sum of the three four-digit suffix values. This is an interpretation of the brief, not a confirmed instructor clarification; state it and the calculation in the report, or confirm it with the instructor. If clarified differently, regenerate the final team data and its results.
- M1 submission/feedback status is still unknown. Its recommended date was 20 November; M1 itself is required.

### Code audit: 21 November 2026

All source modules, tests, experiment scripts, this plan, and the seven-page brief
were reviewed. A separate review of the core and experiment layer found issues
that now have regression coverage:

- Nearest-neighbor lists are directed. TS now processes each unordered swap/2-opt/
  2-opt* pair appearing in either direction, rather than silently dropping pairs
  according to customer-ID order.
- Work finishing after the deadline no longer increments completed GA generations
  or TS steps. Unexpected search errors preserve diagnostic routes and traces but
  are rejected as successful runs; the batch stops after recording the error.
- Configs reject unknown keys and resolve all default values before saving them.
  Tuning overrides cannot consume reserved final seeds.
- CSVs record actual population sizes, completed decoding branches, TS start
  compression/overload, and budget overruns. Analysis revalidates saved routes,
  costs, improvement traces, and crossing metrics before building report artifacts.
- Sensitivity supports the required GA crossover/mutation/population settings and
  TS tenure/candidate/initial-penalty settings. An unsolved instance plot and a
  P=0/P=150 experiment use existing modules. Penalty plots verify identical geometry,
  demands, capacity, fleet, source, seeds, parameters, and budgets across variants.

Verification: 131 tests passed in the development environment and in a clean
temporary Python 3.12.14 environment installed from `requirements.txt`. The short
review batch has 35 recorded runs across all four benchmarks and all three tiny
inputs. It deliberately retains an excess-fleet CW outcome and a one-second TS
timeout without feasibility on A-n45-k6; these do not enter accepted-cost means.
All accepted solutions passed the independent checker. Parameter and penalty
commands produced validated tables/figures. The fixed-work pilot completed two
iterations with two repeats at n=50/100/200/400/800; feasibility is recorded
separately and is not required for measuring completed search work.

An additional single-seed, 30-second A-n45-k6 check returned independently valid
costs 944 for TS and 1156 for GA. The TS result matches the saved BKS; the GA gap
is approximately 22.46%. This supports continuing parameter tuning, not a claim
that the development GA settings are competitive or that either algorithm is
generally optimal. Records are in `results/review-budget-check/`.

These are implementation checks. Ten-seed final runs, parameter selection, the
actual team data, full measurement interpretation, theory/report and slides remain
open. No grade or solution-quality guarantee follows from passing the tests.

### Implementation checkpoint: 21 November 2026

Implemented in plan order: data model/parser and independent validator; CW and
Split; exhaustive tiny solving; four tested move families; TS; GA; shared run
collection; summaries and figures; sensitivity and fixed-work timing commands.
The README contains the actual CLI. Unchecked items below may include report
explanations or final evidence even when their supporting code already exists.

The four CVRPLIB reference solutions were independently validated. Tiny exact
costs are 2969.0880905809317 (7 customers), 2408.426663648748 (8), and
2793.117738319708 (9), with all n! permutations checked. The 9-customer solve
took approximately 5.23 seconds on this machine; this is an observation, not a
runtime guarantee. Raw exact records are in `results/exact/`.

`results/smoke-initial/` contains one seed per stochastic solver, two seconds per
run, on A-n32-k5, A-n80-k10, and the three tiny instances. Every returned solution
passed validation. TS reached cost 784 on A-n32-k5; both stochastic solvers hit
all three tiny optima in these checks. This does not establish ten-run reliability.

`results/sensitivity-pilot/` checks the study pipeline at a deliberately short
0.5-second budget. `results/complexity-pilot-verified/` checks sizes 20/40/80 with
three iterations and two repeats. These pilots are not final measurements or
grounds for choosing parameters; full studies must run serially on an idle machine.

Selected reproducibility settings are saved: tiny seeds 7007/8008/9009, tuning
instance seed 6060, tuning run seeds 1001–1003, final run seeds 2001–2010. The
generator uses five alternating-side cluster centers, Gaussian standard deviation
60, rejection at the square boundary, and 20% uniform customers. These are our
documented choices. The final team seed is still unset.

Next: measured parameter selection on both tuning inputs; full timing studies
using the now-recorded GA layered-Split frequency; theory/M1 and report drafting;
actual team generation, penalty comparison, and final ten-seed evaluation.
No bonus memetic search, statistical test, or Makefile has been added.

## Files

Create modules when their work begins, not as empty placeholders.

```text
README.md                         # Setup and exact reproduction commands
requirements.txt
.gitignore
Makefile                          # Optional shortcuts to documented commands
configs/
    ga.json
    ts.json
    experiment.json               # Instance list, team/run seeds, time budgets
src/
    __init__.py
    instances.py                  # Parser, generator, Instance
    solution.py                   # Routes, cost, RunResult
    validate.py                   # Independent checks
    budget.py                     # Deadline and improvement trace
    exact.py
    split.py
    clarke_wright.py
    moves.py                      # Move deltas and application
    tabu.py
    genetic.py
    local_search.py                # Only if implementing the memetic bonus
tests/
    test_instances.py             # Parsing, normalization, distance modes
    test_validate.py              # Deliberately broken solutions
    test_split.py                 # Independent enumeration of cuts
    test_exact.py                 # Hand-checkable small cases
    test_cw.py                    # Determinism and merge validity
    test_moves.py                 # All move deltas and state updates
    test_tabu.py                  # Tabu, aspiration, feasible incumbent
    test_genetic.py               # Permutations, ranking, Split fast path
    test_budget.py                # Timing and improvement trace
    fixtures/                    # Small manually understandable inputs
experiments/
    __init__.py
    run.py
    complexity.py
    sensitivity.py
    analyze.py
    plots.py
data/
    benchmarks/
    tiny/
    team/
    tuning/                       # Separate 60-customer synthetic tuning instance
    references.json
results/
    tuning/                       # Separate from final evaluation
    final/
        runs.csv
        solutions.jsonl
        traces.jsonl
        tables/
        figures/
    complexity/                   # Required timing samples and plots
    sensitivity/                  # Parameter-study records and plots
docs/
    PLAN.md                       # This document; not an assignment requirement
report/                           # Add when writing; source and final PDF
slides/                           # Add when preparing the defense
```

Use `python -m experiments.run` from the repository root. Report and slide sources can be added when needed; separate files for every report section are unnecessary. Keep final CSVs, routes, and traces in the submission so results remain verifiable.

## 1. Theory, data, and basic checks

Write the theory alongside implementation rather than postponing it.

- [ ] Define optimization and decision CVRP: depot returns, each customer once, capacity Q, at most K routes, and the decision bound.
- [ ] Explain NP membership, certificate, verifier cost, and numeric assumptions.
- [ ] Give Hamiltonian Cycle to metric TSP to CVRP reductions, polynomial constructions, both directions, and the composition argument.
- [ ] Prove capacity-only feasibility NP-complete using Bin Packing or Partition and explain its effect on finding feasible solutions.
- [ ] Prove that the opposite-side penalty preserves the triangle inequality. A numerical metric test supplements this proof, not replaces it.
- [x] Download A-n32-k5, A-n45-k6, A-n60-k9, and A-n80-k10 from CVRPLIB. Use the name's k value as K (5, 6, 9, 10); record K, BKS value, BKS solution route count, source URLs, and retrieval dates in `references.json`. Independently validate reference routes/costs and check their count against K before computing gaps. A count below K is allowed by the at-most-K model; investigate any unexpected difference rather than changing K silently.
- [x] Write our parser. Normalize the declared depot to 0 with an explicit ID mapping; customer count is DIMENSION minus 1. Extract K from the required instance name and check source consistency. Verify parser fields and published solution costs.
- [x] For these EUC_2D benchmarks, compute `int(sqrt(dx*dx + dy*dy) + 0.5)`. Team distances remain unrounded Euclidean distance plus P for opposite sides. Store the distance rule with the instance.
- [ ] Generate the team instance: 1000 by 1000 square, depot (500, 500), 100 customers, 4–6 clusters across both sides, roughly 20% uniform customers, demands 1–30, Q=100, K=ceil(sum(q)/Q)+1, P=150. Use 80 clustered and 20 uniform customers in five clusters and state that interpretation.
- [ ] Record the chosen seed interpretation and calculation and save the generated data. Seek instructor clarification if available; do not present the interpretation as explicitly settled by the brief. Depot x=500 belongs to the Asian side; apply this to depot edges too.
- [ ] Prepare M1: 2–3 pages with definitions, reduction sketches, seed calculation, and the team-instance plot.

Store coordinates, demands, Q, K, sides, and the distance rule in `Instance`. Use a Python list/tuple matrix and do not modify it during search. No checksum machinery is needed. Internal routes contain customer IDs only; add depot edges implicitly. Save the best solution as a tuple of tuples.

`validate.py` independently reads the supported raw input, computes its own distances, and checks IDs, unique coverage, nonempty routes, loads, route count, and recomputed cost. It must not reuse the solver's parser, distance matrix, cached state, or cost function. Test missing/duplicate customers, overload, excess routes, and false costs.

Use `EPS=1e-9` for improvement and aspiration. Use documented tolerances for floating-point equality checks; counts, IDs, and capacities remain exact.

## 2. Clarke–Wright, Split, and tiny ground truth

Finish these before TS and GA. Implement Split before using it inside exact solving.

- [ ] Implement parallel Clarke–Wright: one route per customer, savings sorted by `(-saving, i, j)`, merges only between endpoints of different routes, correct orientation, and capacity checks. Verify deterministic behavior and derive the actual runtime.
- [ ] Report raw CW cost, route count, and feasibility. If it exceeds K, do not label it feasible. A separately labeled compressed/overloaded copy may initialize penalized TS; it is not a successful baseline solution.
- [ ] Implement unrestricted Split and fleet-limited `dp[k][j]`, including reconstruction. Explain the DAG, recurrence, `O(nL)` unrestricted cost, and `O(KnL)` fleet-limited cost, with general bounds `O(n²)` and `O(Kn²)`.
- [x] Test fixed-order Split against an independent enumeration of all `2^(n-1)` cut patterns, checking both optimal cost and infeasibility. Test unrestricted and fleet-limited variants.
- [x] Generate and save tiny instances with 7, 8, and 9 customers. Include meaningful multi-route cases and record seeds.
- [x] Compute exact optima by enumerating every customer permutation and using tested Split. Permit the same equivalence-tested unrestricted-first fast path as GA: accept its optimum when it uses at most K routes, otherwise obtain a fleet-feasible optimum with layered Split or prove that order infeasible with the tested minimum-route-count check. Validate returned routes and check smaller hand-solvable examples. Measure tiny-case runtime without assuming a one-minute bound. A second subset-DP implementation is not required.

For positive demands, L is bounded by `min(n, floor(Q/q_min))`. This bounds segment length but does not remove the K factor. Do not assume global CVRP optimum equals the Split result of one arbitrary permutation.

## 3. Moves and Tabu Search

- [x] Implement and test relocate, swap, intra-route 2-opt, and 2-opt*. Four moves are our chosen scope; the brief requires at least three.
- [x] For hundreds of seeded random cases and targeted edge cases, compare distance and overload deltas with full independent recomputation. Include adjacent swaps, depot boundaries, short routes, and route creation/deletion.
- [x] Maintain loads, route/position maps, and prefix loads where needed. Test affected-route updates against rebuilt state; no separate environment-controlled debug mode is required.
- [x] Start TS from CW, using a clearly labeled compressed state if its route count exceeds K. Permit temporary overload with score `distance + lambda * total_overload`, but maintain at most K nonempty routes and report only feasible incumbents.
- [x] Use edge-based tabu with canonical undirected keys and exact expiry semantics. Aspiration allows a new best feasible solution. Handle unchanged/repeated depot edges correctly.
- [x] Start tuning with tenure sampled from [5, 12] and m=15 nearest-customer candidates. Generate a bounded number of moves per neighbor pair, including depot/empty-route cases.
- [x] Start lambda at 1, bounded to [1e-6, 1e6]. Every 10 accepted moves, halve it if all resulting states are feasible, double it if none are, otherwise retain it. Keep lambda fixed during a scan.
- [x] Record only best feasible distance, never the penalized search score. Handle stopping without a feasible incumbent explicitly. No restart mechanism is planned.
- [x] If a completed candidate scan has nontrivial candidates but every one is tabu and fails aspiration, clear the tabu list and rescan using the current state and the remaining deadline. Do not terminate a normal run for tabu blockage. This clears search memory; it does not restart or perturb the solution. Test this recovery path.
- [ ] Demonstrate CW and TS on A-n32-k5 for M2, approximately 10 minutes.

Measure candidate generation and affected-route update costs rather than assuming every iteration is constant-time. Overloaded routes may be longer than feasible capacity-limited routes.

## 4. Genetic Algorithm

- [x] Use tuple permutations, binary tournament, OX, swap/inversion mutation, and elitism. Seed with concatenated CW routes plus shuffled permutations.
- [ ] Development settings: population 50, crossover 0.9, mutation 0.2, elites 2. Store them in config, tune later, and reject duplicates with a bounded attempt count and explicit small-population handling.
- [x] Evaluate unrestricted Split first. If its optimal partition uses at most K routes, it is also optimal under the fleet limit: use that result directly.
- [x] Otherwise compute the minimum contiguous route count r by greedy longest-feasible-prefix splitting. Test r against exhaustive cuts. If r <= K, run layered Split to obtain the best K-feasible partition. If r > K, retain the individual as infeasible for selection only.
- [x] Rank feasible individuals by `(0, feasible_cost)` and infeasible ones by `(r-K, unrestricted_cost)`. This is a lexicographic selection rule, not a reported route cost. No large M constant, repair routine, or Split cache is needed.
- [x] Maintain the best feasible individual separately and record only its actual cost in results/traces. If none is found, report failure.
- [ ] Test permutation preservation, elitism, evaluation fast-path equivalence to layered Split, and feasible-before-infeasible ranking.

A memetic variant remains a bonus. If added, reuse tested moves and encode improved routes back into the chromosome so the improvement survives reproduction.

## 5. Shared runs and experiments

Use `solve(instance, config, rng, deadline, max_iters=None) -> RunResult`. Return the best feasible routes/cost, completed iterations, initialization/total time, and trace. Use an injected `random.Random(seed)` and deterministic tie rules. No hash-seed configuration or process-per-run framework is needed.

- [x] Create a fresh `perf_counter` deadline and RNG for each run. Count CW initialization, candidate preprocessing, and population construction in the same solver budget. Check time in expensive inner loops and record actual runtime/overrun.
- [x] Log the first feasible solution and subsequent improvements, timed from the deadline start. Plot post-step curves on a common grid, carrying normally completed runs to budget end. Do not backfill before first feasibility or use improvements discovered after the deadline. Show valid-run counts when aggregating.
- [ ] Use separate recorded seed sets and output locations for tuning and final evaluation. Tune on A-n32-k5 plus a saved synthetic 60-customer instance generated with its own recorded seed, separate from the team/tiny/final data. The synthetic tuning instance is excluded from final benchmark tables; disclose that A-n32-k5 is also a final instance. Freeze final parameters after considering both tuning sizes, before final runs.
- [ ] Run GA and TS 10 times per required instance, serially on the same machine. Select 30 seconds for n<=50 and 60 seconds otherwise; these durations are our choice from the brief's examples. Report hardware.
- [x] Validate before accepting a result. Use a simple `status` column (`ok` or `invalid`) and a reason for invalid/no-solution/error outcomes. Retain failed attempts without accepting their costs. Report valid runs out of 10; compute cost/gap statistics on valid runs with that count visible.
- [x] Save instance, algorithm, seed, budget, actual runtime, initialization time, first-feasible time, completed iterations, cost, route count, resolved parameter values, status, and reason in raw CSV. Keep per-run routes and traces keyed by run ID.
- [ ] Report best, mean, standard deviation, runtime, and `100*(cost-BKS)/BKS` for benchmark instances. For tiny instances, report exact-optimum gaps and hits out of 10. Do not invent a BKS for team data.
- [x] Include deterministic CW results without presenting repeated seeds as independent stochastic runs.
- [ ] Plot GA/TS convergence on at least one medium instance and the best team routes with colors and x=500. Count crossings over depot-inclusive routes and report both crossing edges and routes that cross.
- [ ] Compare P=0 and P=150 on the same team geometry/demands to support discussion of the penalty's effect.
- [ ] Complete at least one plotted parameter-sensitivity study. Explain performance differences from the observed data and discuss approximation guarantees versus practical metaheuristics in 1–2 paragraphs.

The five main instances require about 80 minutes of allocated GA/TS solver time at these budgets. Tiny cases, tuning, complexity, sensitivity, and processing are additional. Commit hashes, per-run software metadata, occupancy explanations, and extensive manifests are not required for this plan.

## 6. Required complexity measurements

- [ ] Derive runtime of our CW implementation, one GA generation, and one TS iteration, accounting for the implemented operations.
- [ ] For GA, explain the fast unrestricted path and the layered fallback separately. Worst-case decoding for a population P retains `O(PKnL)`; as K grows with n, bounded L alone does not imply linear scaling. Measure how often layered decoding is needed.
- [ ] For TS, account for bounded candidate scans and affected-route updates; compare this with full re-evaluation of the same candidate moves.
- [ ] Measure iteration/generation time using fixed iteration limits, recorded seeds, identical starting data, initialization timed separately, and several repeated samples. Use synthetic sizes such as 50, 100, 200, 400, 800 subject to a pilot runtime check; record K and other relevant parameters.
- [ ] Produce log–log plots, estimate slopes, compare with theory, and explain discrepancies. Preserve the normal Python runtime settings; no garbage-collection tuning is required.

Only delta-versus-full-evaluation and scaling measurements are required here. Separate neighbor-list/cache/update ablation studies are excluded from the baseline plan.

## 7. Report and submission

- [ ] Write the English report, 10–16 pages plus appendices: modeling, all required proofs, methodology and pseudocode for CW/GA/TS including Split, code complexity, experiments, discussion, and actual team reflection.
- [ ] Include Appendix A with real contributions/percentages and Appendix B with actual AI tools/uses and 2–3 example prompts. Cite sources and identify adapted code. Follow the brief's AI/resource rules; do not invent development experiences or contributions.
- [x] Use no existing VRP/metaheuristic solver libraries to generate reported solutions. Our exact solver needs no external optimizer.
- [ ] Document exact commands for every table and figure, including generation from saved raw results. Verify reproduction from a fresh environment; keep dependencies in `requirements.txt`.
- [ ] Prepare slides and rehearse a 10–15 minute presentation with individual questions across the full work. Every member must understand the submitted code and report.
- [ ] Submit report, code link/ZIP, raw results, and slides via Teams. Ensure the instructor can access the currently private repository, or supply the ZIP.

Optional after required work: a sourced approximation paragraph, memetic GA, and one justified statistical test. Do not add a statistical-method comparison project or assume sample pairing from equal RNG seeds.

## Schedule

| Dates in 2026 | Target |
| --- | --- |
| 21–24 November | Theory, data model/checks, team data when suffixes arrive, M1 preparation/feedback. |
| 25–28 November | Validated CW, tested Split, and tiny exact references. |
| 29 November–3 December | Moves/delta tests, TS, and M2 rehearsal. |
| 4 December | Recommended M2 demo date. |
| 4–6 December | GA and correctness checks; finish method/complexity drafts. |
| 7–9 December | Final experiments, required complexity measurements, sensitivity, plots/tables. |
| 10–11 December | Finish report/slides, reproduction check, defense practice. |
| 12 December | Corrections and packaging buffer. |
| 13 December, before 23:59 | Final Teams submission. |
| Last lecture | Presentation and oral defense; exact date to confirm. |

M1 (2–3 pages) is required but ungraded; 20 November was its recommended date. Intermediate dates above are our planning targets. Draft theory and report sections throughout development.

Rubric coverage: theory 20%; algorithms, code quality, and validation 25%; complexity 10%; experiments 20%; analysis/reflection 10%; oral defense 10%; writing/presentation 5%. Code quality appears within the algorithm component, but this does not require production infrastructure. Bonus items are worth up to an additional 10%.

Check off work only after its evidence exists. No algorithm, measurement, or result is complete merely because its plan is written.


## Technical specification

The sections below specify the agreed design. Most interfaces are now implemented;
the checkpoint above and README distinguish tested commands from remaining work.
Config values remain development settings until tuning is complete.

### Module responsibilities and dependencies

| Module | Responsibility | Boundary |
| --- | --- | --- |
| `instances.py` | Instance model, CVRPLIB reader, generated JSON reader/writer, team/tiny/scaling generator, solver distance matrix | Does not solve routes |
| `solution.py` | Route representation, ordinary cost/load functions, Solution and RunResult records | Does not choose moves |
| `validate.py` | Independent file reader, independent distance/cost calculation, feasibility verdict | Imports no solver/parser helpers |
| `budget.py` | Per-run deadline and first-feasible/improvement events | No algorithm-specific selection policy |
| `split.py` | Unrestricted and fleet-limited decoding of one permutation | Does not search permutations |
| `exact.py` | Enumerate all permutations on tiny instances using tested Split | Never used as the benchmark/team heuristic |
| `clarke_wright.py` | Deterministic capacity-feasible savings construction | Raw result may exceed K and must say so |
| `moves.py` | Candidate descriptions, distance/overload deltas, move application | No tabu tenure or GA reproduction logic |
| `tabu.py` | Current state, penalized move selection, tabu, aspiration, feasible incumbent | Reported objective is distance, not search penalty |
| `genetic.py` | Population, operators, selection score, decoder calls, feasible incumbent | No demand-packing repair, LRU, or large M |
| `local_search.py` | Optional improving-move loop for memetic offspring | Added only with that bonus |
| `experiments/run.py` | Read config, create run objects, call solvers, validate, write results | No algorithm implementation |
| `experiments/analyze.py` | Summaries and reference gaps from saved results | Never silently reruns a solver |
| `experiments/plots.py` | Convergence, route, sensitivity, and scaling visuals | Reads recorded data |
| `experiments/complexity.py` | Fixed-work measurements and delta comparison | Separate from final equal-time evaluation |
| `experiments/sensitivity.py` | One controlled parameter study | Separate outputs and labeled settings |

The solver path is input -> parser/model -> algorithm -> RunResult. The acceptance path is original input plus returned routes -> independent validator -> accepted result row. Tables and figures consume stored accepted results and explicit failure counts.

### Data records

`Instance` fields:

- `name`, original node-ID mapping, depot index 0, and customer count n. Input paths are kept in saved solution records rather than in the model.
- `coordinates`, `demands` with depot demand 0, `capacity`, and `max_vehicles`.
- `distance_mode`: explicitly distinguishes rounded benchmark Euclidean distances from unrounded team Euclidean-plus-crossing distances.
- `crossing_penalty` and `sides` including the depot, where applicable.
- `distances`: a Python list of lists, built once and never mutated by algorithms. Benchmark entries are integers; team entries are floats.

A frozen dataclass can prevent field reassignment but is not a deep-freeze guarantee for the matrix. No checksum test or additional immutable-array layer is planned. Dimensions, finite coordinates/distances, positive capacity, positive customer demands no greater than Q, valid depot, and positive K are checked at input time. Unsupported edge-weight modes fail clearly rather than being interpreted as EUC_2D.

`Solution` stores immutable customer-only routes and distance. Loads can be computed or held in mutable search state; the validator recomputes them. For example, `((2, 5, 1), (3, 4))` represents `0-2-5-1-0` and `0-3-4-0`. Empty routes and embedded depot IDs are excluded from exported solutions.

`RunResult` contains an optional best feasible Solution, completed iterations, initialization seconds, total seconds, first-feasible seconds (or none), improvement events, a stopping/failure reason, and a small diagnostics dictionary. An error may retain a diagnostic incumbent but the runner rejects it as a successful run. If no feasible solution exists, cost is absent; zero is not a placeholder for failure.

Search state belongs to the solver. TS may keep mutable route lists, load per route, customer route/position maps, and per-route load prefixes. Use stable route identifiers or slots; after a move, update only the affected routes and correctly handle a released/created slot. Snapshot a new best by copying its route contents to tuples, not by retaining mutable aliases.

### Dataset formats and references

Keep original `.vrp` files unchanged. Generated instances use JSON containing name, coordinates, demands, Q, K, distance mode, P, sides, generator seed, and generator settings. The independent validator reads these original files itself.

Benchmark names include the depot in their dimension: the four required customer counts are 31, 44, 59, and 79. Verify the source file's dimension and depot instead of using the name as the parser. The name provides the expected fleet limits 5, 6, 9, and 10 for these required instances; check against the reference metadata when downloading.

`references.json` stores each benchmark's name, K, source, retrieval date, published BKS, reference-solution source, and reference route count. Obtain and validate the reference routes to check customer coverage, capacity, recomputed rounded cost, and route count <=K before accepting gap comparisons. Route count is counted from the solution file, not copied from the instance name. A reference with fewer than K routes is still feasible; one exceeding K cannot be used as a feasible same-constraint comparison without resolving the discrepancy. Tiny references store the computed exact optimum and method. Team and synthetic tuning BKS remain absent. Do not insert guessed reference costs or route counts.

The working team-seed convention is to interpret each student's final four digits as a number and sum the three values. The brief's wording could instead be read as a digit sum, so document the chosen convention and explicit arithmetic in the report, or obtain an instructor clarification. Store `seed_interpretation` with generator settings. Final team generation waits for the suffixes, not for unrelated implementation work. If the convention changes, regenerate team data and rerun dependent experiments. Keep team seed, synthetic tuning seed, and algorithm run seeds separate. Generate the same saved geometry/demands for P=0 and P=150 comparisons; do not regenerate customers between penalty variants.

The implemented generator uses five centers, alternating x ranges [100,400] and
[600,900], with y uniform in [100,900]. Clustered customers are allocated cyclically
to centers and sampled with standard deviation 60 on each axis, rejecting points
outside the square. Twenty percent of customers are uniform; customer order is
shuffled before demands are drawn. Every generated JSON records these settings.
Tiny/scaling data reuse the generator with declared sizes and seeds; hand-built
fixtures isolate specific correctness cases.

### Distance and cost rules

For a benchmark edge:

`d(i,j) = int(sqrt((x_i-x_j)^2 + (y_i-y_j)^2) + 0.5)`.

For a team edge:

`d(i,j) = sqrt((x_i-x_j)^2 + (y_i-y_j)^2) + P * [side_i != side_j]`.

The diagonal is zero. The depot is at (500,500) and Asian under the given side rule. A route's cost includes its first and last depot edges. Its load is the sum of customer demands, never a depot demand. Total solution cost sums the route costs.

Use `candidate < incumbent - 1e-9` for strict heuristic improvement and aspiration. This threshold does not authorize rounding stored costs. In exact/DP minimization retain the smaller computed candidate, with deterministic tie handling; use tolerances when comparing independently computed floating-point answers. Structural feasibility has no numerical tolerance.

### Independent validation and acceptance

The validator returns a verdict, recomputed cost, and an explanation when invalid. It checks input integrity, recognized customer IDs, no depot inside customer routes, nonempty routes, each customer exactly once, loads no greater than Q, at most K routes, and agreement with the claimed cost. Implicit depot edges are always included.

A successful run writes `status=ok` only after this validation. Otherwise write `status=invalid` with a reason such as no feasible incumbent, invalid returned route, or runtime error. Do not average the failed cost, silently omit the run, or label a search failure as proof that the instance is infeasible. Preserve useful diagnostics in the failure reason. Validation time is outside the algorithm budget.

### Clarke–Wright details

Start from n singleton routes. For each customer pair compute `s(i,j)=d(0,i)+d(0,j)-d(i,j)`. Process records sorted by `(-s,i,j)`. Merge only distinct routes with i and j at usable endpoints and combined load at most Q; reverse orientation when necessary. Update route membership on accepted merges. Pair checks should not scan every route.

Computing savings uses O(n²) time/storage; sorting costs O(n² log n). At most n-1 merges occur, so O(n) bookkeeping per accepted merge contributes O(n²). This justifies the intended overall bound if the implementation follows these operations.

If raw CW uses more than K routes, retain its cost, route count, and invalid status. For TS initialization only, repeatedly merge the two lowest-load routes with deterministic tie/orientation rules until at most K remain, allowing overload. Time this preparation inside TS. This is a starting state, not a claim that CW found a feasible solution. The GA seed is the raw CW routes flattened to a permutation and decoded normally.

### Split recurrence and exact solving

Let the permutation be `v_1,...,v_n`. DAG nodes `0,...,n` represent consumed prefixes. Arc `i -> j`, i<j, represents the route serving `v_(i+1),...,v_j`; it exists when the segment demand is at most Q. Its cost is:

`w(i,j) = d(0,v_(i+1)) + sum(t=i+1..j-1, d(v_t,v_(t+1))) + d(v_j,0)`.

Use prefix demands and prefix adjacent-edge costs for constant-time segment load/cost. Positive demands let a segment scan stop when capacity is exceeded.

Unrestricted recurrence:

`F[0]=0; F[j]=min(F[i]+w(i,j))` over feasible predecessors i.

Fleet-limited recurrence:

`D[0,0]=0; D[0,j>0]=infinity; D[k,j]=min(D[k-1,i]+w(i,j))`.

The answer is `min(D[k,n], k=1..min(K,n))`. Parent pointers recover routes. Impossible states remain infinite and are returned as infeasible, not as an empty zero-cost solution. Unrestricted Split has O(nL) time and O(n) DP storage; layered Split has O(KnL) time and O(Kn) storage for recovery.

The test oracle enumerates every cut/no-cut mask of a fixed permutation, independently sums segment demands/costs, and rejects excessive route counts. It must not call the production Split recurrence. It checks feasible cost, reconstructed coverage/capacity/K, and agreement on no feasible split.

`exact.py` enumerates n! permutations and takes the least feasible fleet-limited Split cost. Every feasible route collection can be flattened to some permutation, so this exhaustive search covers an optimum without a triangle-inequality shortcut. At n=9 there are 362,880 permutations; measure runtime instead of promising this is instantaneous. The conservative bound is O(n! K n L). The unrestricted fast path is permitted only after equivalence tests; it does not change the exhaustive search requirement. Store exact routes and costs for the 7/8/9-customer cases and check hand-solvable examples. This solver intentionally shares tested Split, so the independent cut oracle is essential.

### Move calculations and Tabu Search

For relocating u from between a,b into an edge c,d in another route:

`delta = d(a,b)-d(a,u)-d(u,b) + d(c,u)+d(u,d)-d(c,d)`.

Endpoints can be depot 0. Same-route relocation requires indices/edges from the removal-adjusted route; skip no-ops and test adjacency separately.

For nonoverlapping swaps of u between a,b and v between c,d:

`delta = d(a,v)+d(v,b)+d(c,u)+d(u,d) - d(a,u)-d(u,b)-d(c,v)-d(v,d)`.

Do not use this unmodified for adjacent same-route customers. Their shared edge needs the dedicated case.

For symmetric intra-route 2-opt, replacing boundary edges (a,b),(c,d):

`delta = d(a,c)+d(b,d)-d(a,b)-d(c,d)`.

For inter-route 2-opt*, swapping tails after a and c, whose next nodes are b and d:

`delta = d(a,d)+d(c,b)-d(a,b)-d(c,d)`.

Internal tail edges retain cost. Prefix loads yield new tail/route loads in O(1). Empty tails and depot boundaries require explicit cases.

For affected routes, overload delta is the difference of `sum(max(0,new_load-Q))` and `sum(max(0,old_load-Q))`. Combine it with distance delta using the current lambda. Candidate evaluation is O(1), but applying reversals/tail exchanges and rebuilding affected maps/prefixes costs O(ell_a+ell_b).

TS chooses the lowest-scoring admissible move even if it worsens current distance; this allows leaving local minima. Skip trivial moves, preserve unique service and route count, and let the penalty guide overload removal. Freeze lambda within each scan; after a completed ten-move window update it as specified above and recompute the current penalized score from distance and overload.

Tabu keys are canonical undirected edges. Determine truly removed/added edges, accounting for unchanged edges and duplicate depot edges of a singleton. Removed edges are forbidden from being re-added for the sampled tenure. If move t removes an edge with tenure T, forbid reintroduction in the next T move selections; cover expiry with an off-by-one test. A candidate may override tabu only if it supplies a new best feasible distance, including the first feasible incumbent.

Precompute nearest-customer lists with deterministic ties. For each customer-neighbor pair generate a bounded number of relocate positions, swaps, 2-opt boundaries, and 2-opt* cuts. Include depot boundary and one equivalent empty-route target where allowed. Avoid hiding a scan of all routes/positions inside each candidate. Count candidates while developing to verify the bound.

Normal TS runs stop only at the time limit or optional iteration limit. If candidates exist but tabu blocks all of them and aspiration permits none, clear tabu and rescan under the same deadline; do not terminate or reset elapsed time. Do not update the penalty window or accepted-iteration count merely for clearing/rescanning. This adds at most a second scan for that selection and does not change its asymptotic candidate bound. Return the best feasible incumbent, not necessarily the final current state. No solution restart or random perturbation is planned. If no nontrivial candidate exists even before applying tabu, expose a degenerate/input/candidate-generation issue explicitly rather than spinning until timeout or mislabeling it a normal tabu blockage. Tests must force a fully tabu-blocked neighborhood and verify continued search, preserved incumbent, and deadline accounting.

### GA evaluation and reproduction

For each tuple chromosome:

1. Run unrestricted Split and recover its optimal partition.
2. If its route count is <=K, score `(0, cost)` and retain those feasible routes.
3. Otherwise greedily pack consecutive customers to capacity to obtain minimum contiguous route count r. Positive demands ensure this greedy count is minimal; test it against all cuts.
4. If r<=K, call layered Split and score `(0, constrained_cost)`.
5. If r>K, score `(r-K, unrestricted_cost)` for selection only, with no feasible solution attached.

The fast path is valid because an unrestricted optimum that is already feasible under K cannot be improved by imposing that restriction. An unrestricted optimal partition with too many routes does not by itself prove K-infeasibility, hence steps 3–4.

Binary tournament selects the lexicographically smaller score. OX copies a segment from one parent and fills remaining customers in the other parent's order. At crossover probability 0.9, otherwise copy a parent. With mutation probability 0.2, choose swap or inversion. Keep two elites from a requested population of 50. Track a separate best feasible solution throughout initialization and reproduction.

Reject duplicate tuples with bounded retries and deadline checks. If uniqueness prevents reaching the requested size, use a reported smaller viable population, adjusting elite count; if fewer than two distinct individuals exist, terminate explicitly with the best feasible incumbent or failure. Keep all retry work in the budget. No unbounded loops, hidden repair, LRU, or large penalty constant.

### Config contents

| File | Fields |
| --- | --- |
| `ga.json` | Population 50, crossover 0.9, mutation 0.2, elite count 2, bounded duplicate-attempt setting |
| `ts.json` | Tenure min/max 5/12, candidate m=15, lambda initial 1, bounds 1e-6/1e6, window 10 |
| `experiment.json` | Input paths, tuning/final seed lists, team seed and interpretation, separate synthetic tuning seed/path, 30/60-second budget rule, algorithm configs, output location |

The duplicate-attempt bound, exact seed lists, cluster generator settings, and final tuned parameters are to be recorded when implemented/tuned. Do not present missing numbers as settled. Team seed remains null until the real suffixes arrive; final team generation must reject that missing input rather than silently choosing a seed.

Use ten distinct final run seeds and a separate tuning list. Same run seed across GA and TS aids bookkeeping but does not imply statistically paired outcomes. Hardware is reported once in the experiment description; per-run platform/commit manifests are omitted.

The two tuning instances are A-n32-k5 and a generated 60-customer instance that never enters the final benchmark set. Save the latter's seed and generator settings. Compare configurations at equal declared budgets within each instance; it has no known BKS, so use its observed feasible costs and success counts rather than inventing a gap. Do not combine raw costs across differently scaled instances without a stated normalization/ranking rule. Shorter tuning budgets may be declared separately; the final 30/60-second comparison remains unchanged. The additional tuning work is outside the 80-minute final-run estimate.

### Timing, traces, and output records

Start a fresh monotonic deadline before algorithm-specific preprocessing/CW/population work. Input file parsing and common matrix construction happen outside both algorithm budgets under the same rule. Record initialization separately, but do not subtract it from elapsed time used to decide whether a candidate was found in budget. GA and TS use the same Deadline code, not the same elapsed instance sequentially.

Check time inside lengthy candidate and offspring loops. Keep the last feasible incumbent completed before the deadline. If an operation finishes late, record elapsed overrun but do not count its newly discovered improvement in the budgeted result. Initializers must propagate cancellation/no-incumbent outcomes honestly. Deadline tests can use a controlled clock rather than brittle exact wall-time assertions.

Trace records are improvement events only: `run_id`, `elapsed_seconds`, `iteration`, and `best_cost`. The first event is the first feasible incumbent at its actual discovery time. Store actual termination time separately. Plots may carry its last value to budget end for a normally completed run, but do not add fabricated improvement events to raw trace or conceal a crash.

For a shared plotting grid, use the most recent event at or before t. Values before first feasibility are unavailable. Prefer the full ten-run mean/median only once all runs have feasible incumbents; otherwise explicitly identify available-run aggregates and show their counts. Never treat missing costs as zero.

`runs.csv` fields:

`run_id, instance, algorithm, seed, budget_seconds, runtime_seconds, initialization_seconds, first_feasible_seconds, iterations, cost, route_count, parameters, status, reason, overrun_seconds, crossing_edges, crossing_routes, euclidean_cost, diagnostics`.

Store `parameters` as an escaped JSON field containing actual resolved values. Cost/route count are absent for unaccepted outcomes. `solutions.jsonl` contains run ID and accepted customer-only routes; invalid candidates may be retained only as clearly labeled diagnostics. `traces.jsonl` contains events tied to the same run ID. Output directories are separate for tuning, final, complexity, and sensitivity work; do not overwrite an earlier dataset implicitly.

GA diagnostics count completed fast, layered, and infeasible decodes and actual
initial/final/minimum population sizes. TS diagnostics record raw CW route count,
compression, initial overload, candidate evaluations, tabu resets, and final lambda.
Crossing counts include depot edges. Euclidean cost subtracts P times crossing
edges from the validated objective, allowing interpretation across penalty variants.

### Analysis and required figures

For each algorithm/instance, report valid runs out of the attempted ten, best/mean/sample-standard-deviation cost, runtime, and benchmark gap. If fewer than two valid runs exist, sample standard deviation is unavailable; do not write zero as if it were measured. Calculate BKS gaps after validation. If a benchmark cost appears better than the reference, investigate parsing, fleet constraints, and rounding before claiming an improvement.

Tiny cases report exact-optimum hit count out of ten, not just the best observed cost. Team data have no external BKS. CW is deterministic; report its measured result and do not inflate its sample count by rerunning unchanged seeds.

Required figure set:

- Team instance before solving, with depot, customers, and the side boundary (M1).
- GA and TS best-feasible-cost convergence versus time on at least one medium instance.
- Best feasible team routes, one color per route and the x=500 line.
- Measured time per generation/iteration versus n on log–log axes with fitted slopes.
- Delta versus full-evaluation timing comparison (table or plot).
- At least one parameter-sensitivity plot, for example tabu tenure versus gap.

Count crossing edges along `[0, *route, 0]` and count routes with at least one crossing separately. A European-only customer route still crosses because its depot is Asian. The P=0/P=150 comparison retains identical customers/demands and uses labeled separate objectives.

### Complexity experiments

CW target: O(n² log n) time, O(n²) savings storage. All algorithms share O(n²) input distance storage; include it in memory discussion.

Unrestricted Split: O(nL) time and O(n) auxiliary space; layered Split: O(KnL)
time and O(Kn) auxiliary space, with K capped at n in this DP. Prefix sums give
constant-time arc costs and loads. Reconstruction and independent solver-side cost
recomputation take O(n). A GA generation evaluates at most P new tours, for
O(PnL) decoding on the fast path and O(PKnL) in the worst case. With retry
multiplier A, operators, tuple hashing and duplicate rejection add O(APn) expected
work. Sorting by `(score, tour)` can compare O(n)-length tours on exact score ties,
so its worst-case term is O(Pn log P), rather than O(P log P). Report initialization
separately. When K grows with n, bounded L alone does not imply linear scaling.

TS uses O(nm) expected candidate-generation/scan work and storage, with constant-size
edge and overload deltas. Applying a move and refreshing affected maps/prefixes costs
O(ell_a+ell_b). Finding an empty slot adds O(K); pruning active tabu edges adds
O(T), where T is bounded by a constant number of removed edges per step times the
maximum tenure. Incumbent snapshots add O(n) on improving steps. For the project
K<=n, fixed tenure and m>=1, these terms fit O(nm+ell_a+ell_b). Candidate sorting
for nearest-neighbor preprocessing costs O(n² log n), inside initialization. The
common matrix uses O(n²) space. Clearing blocked tabu adds at most a second scan.
The full-evaluation reference copies and traverses all routes per candidate, so
its cost is O(n+K), instead of O(1), before candidate generation costs are counted.

Measure fixed completed iteration counts with nonbinding safety deadlines, repeated runs, and median time. GA iterations mean generations; TS iterations mean accepted search steps. Keep their interpretation distinct. Use paired initial states for comparing implementations, but use replayed identical candidate moves for delta savings so search trajectories cannot confound the result. Record actual work if a run stops early.

Use a synthetic size series such as 50/100/200/400/800 after a runtime pilot. Record resulting K, relevant L, P, and m. Fit `log(time) = intercept + slope * log(n)` and compare the fitted slope with the model and actual fallback frequency. No GC tuning, JIT, or additional cache/neighbor-list ablation is required.

### Correctness tests and acceptance gates

| Test file | Checks that matter |
| --- | --- |
| `test_instances.py` | Declared dimension/depot, ID mapping, demands/capacity/K, independent expected distances and rounding, saved generator reproducibility |
| `test_validate.py` | Accept hand-checked routes; reject duplicate/missing/unknown customers, depot IDs, empty routes, overload, too many routes, false cost |
| `test_split.py` | All-cut oracle on fixed permutations, K-infeasibility, reconstruction, unrestricted fast path and greedy minimum-route count |
| `test_exact.py` | Known small optimal costs/routes, all-customer coverage, K constraint, recorded n=7/8/9 references |
| `test_cw.py` | Deterministic ties, endpoint/orientation rules, unique service, capacity, honest excess-K outcome |
| `test_moves.py` | Four distance and penalty deltas, adjacent/short/depot/empty-route cases, updated maps/loads/prefixes versus reconstruction |
| `test_tabu.py` | Tabu expiry, aspiration, recovery from a fully tabu-blocked scan, worsening moves allowed, penalty updates, only feasible incumbent exported |
| `test_genetic.py` | Valid permutations, OX/mutation/elitism, lexicographic ranking, bounded duplicate retries, separate feasible best |
| `test_budget.py` | Initialization counted, timestamp origin, stopping/late results, trace only on strict improvements |

Add the team triangle-inequality numerical check to the distance tests. Do not require rounded benchmark matrices to satisfy that test. Include fixed-seed/fixed-iteration repeatability and a small end-to-end run for each solver; compare solutions/costs rather than wall-clock timestamps. A short budget may legitimately expire without feasibility, so test that failure path instead of assuming every arbitrary instance must finish successfully in one second.

The implementation uses pytest, NumPy and Matplotlib at the versions recorded in
`requirements.txt`; solvers use the standard library. A clean temporary environment
passed the full suite. SciPy would only be needed for an optional statistical test.
No VRP solver dependency or external optimizer is used.

If time is tight, cut Makefile first and trim detailed budget/GA test permutations to their essential smoke and correctness cases. Never remove the independent validator tests, the Split cut-reference tests, or the move/delta tests. Keep basic budget accounting and permutation/fitness correctness checks even when their detailed suites shrink. Protect time for theory and report writing rather than expanding test infrastructure.

### Command interface

These entry points now exist. Use new output paths when rerunning experiments;
the README supplies full reproduction commands and explains pending final data.

```bash
python -m pip install -r requirements.txt
python -m pytest tests/test_split.py
python -m pytest tests/test_moves.py
python -m pytest tests
python -m src.instances generate --config configs/experiment.json --dataset team
python -m src.exact --instance data/tiny/tiny_7.json --output results/recheck/tiny_7.json
python -m experiments.run --config configs/experiment.json --phase tuning
python -m experiments.run --config configs/experiment.json --phase final
python -m experiments.analyze --results results/final
python -m experiments.plots --results results/final
python -m experiments.complexity --config configs/experiment.json --output results/complexity
python -m experiments.sensitivity --config configs/experiment.json --algorithm ts --values 5 8 12 16 --output results/tenure-study
```

The generator command needs an explicit requested dataset in config; missing team seed blocks only final team generation, not all development data. Run exact solving for each tiny input. Analysis reads references and recorded configurations and never assumes cost units across different instances are interchangeable. Add per-table/per-figure selectors when implementing the analysis commands so README can name the precise command for each report item. Optional `make tables`, `make figures`, and `make all` are only aliases for these documented operations; state whether `all` reruns costly experiments.

### Theory and final evidence

The report needs coherent proofs, not test output in place of proofs:

- For NP membership, routes form the certificate. A verifier checks coverage, loads, K, and cost in O(n) operations on a valid-size certificate with random-access distances, after input loading; account for finite numeric representation and arithmetic costs. Do not claim this automatically resolves bit-complexity issues for arbitrary exact real numbers.
- Hamiltonian Cycle to metric TSP: complete the graph with distance 1 on original edges and 2 otherwise, and use bound equal to its number of vertices. A tour of at most that bound exists exactly when an original Hamiltonian cycle exists. These distances satisfy the triangle inequality.
- Metric TSP to CVRP: choose one TSP vertex as depot, unit demand on the others, Q equal to their count, and K=1, preserving distances and the bound. Show both directions and polynomial composition.
- Capacity-only feasibility: map positive Bin Packing item sizes (at most Q) to customer demands, bin capacity to Q, and bin limit to K, using a simple complete metric graph. Prove membership and equivalence; account for any oversized-item no-instance in the source formulation.
- Metric penalty: Euclidean distance satisfies the triangle inequality, and `[side_i != side_k] <= [side_i != side_j] + [side_j != side_k]`. Multiply by nonnegative P and add. This proof applies to the unrounded team rule.

Use the required 10–16 page English report plus appendices. Explain actual code behavior, parameters, numeric rules, measured complexity, failed-run counts, and data-supported comparisons. Include genuine surprises/bugs/future work, sources, contribution percentages, and AI usage with examples. Submit slides and prepare every team member for questions across all modules. The report and presentation are work products to write alongside verified code, not automatically generated conclusions from an unfinished plan.

### Scope exclusions and remaining inputs

Excluded: web interface, drone battery/time-window model, changing the required depot, Numba/JIT, subset-DP cross-solver, LRU, large-M selection, GA packing repair, restart machinery, process-per-run orchestration, checksum tests, per-run commit/platform manifests, extra optimization ablations, and a statistical-method comparison exercise.

Still needed: three student-ID suffixes and a documented/clarified seed calculation,
M1 feedback/submission status, measured tuning decisions, full experiments and
interpretation, written theory/report, slides, and the presentation date. Seed
lists, generator settings, benchmark BKS values, and checked reference route counts
are now saved. Do not describe pilot measurements as final experimental evidence.
