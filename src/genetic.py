"""Giant-tour GA with optimal Split decoding and lexicographic feasibility."""

from dataclasses import dataclass
import math

from .budget import BudgetExpired, ImprovementTrace
from .clarke_wright import solve as clarke_wright
from .solution import RunResult
from .split import evaluate_tour

DEFAULT_CONFIG = {
    "population_size": 50, "elite_count": 2, "attempt_factor": 20,
    "crossover_rate": 0.9, "mutation_rate": 0.2,
}


def resolve_config(config):
    if not isinstance(config, dict) or set(config) - set(DEFAULT_CONFIG):
        raise ValueError("Unknown GA configuration key(s).")
    settings = {**DEFAULT_CONFIG, **config}
    size, elites = settings["population_size"], settings["elite_count"]
    if type(size) is not int or type(elites) is not int or not size > elites >= 1:
        raise ValueError("Population size must exceed the positive elite count.")
    if type(settings["attempt_factor"]) is not int or settings["attempt_factor"] < 1:
        raise ValueError("Attempt factor must be a positive integer.")
    rates = (settings["crossover_rate"], settings["mutation_rate"])
    if any(type(p) not in (int, float) or not math.isfinite(p) or not 0 <= p <= 1 for p in rates):
        raise ValueError("Operator probabilities must be finite numbers between zero and one.")
    return settings


@dataclass(frozen=True)
class Individual:
    tour: tuple
    score: tuple


def order_crossover(a, b, rng):
    if len(a) < 2:
        return a
    left, right = sorted(rng.sample(range(len(a)), 2))
    child = [None] * len(a)
    child[left:right + 1] = a[left:right + 1]
    used = set(a[left:right + 1])
    fill = [c for c in b[right + 1:] + b[:right + 1] if c not in used]
    position = (right + 1) % len(a)
    for customer in fill:
        child[position] = customer
        position = (position + 1) % len(a)
    return tuple(child)


def mutate(tour, rng):
    if len(tour) < 2:
        return tour
    child = list(tour)
    left, right = sorted(rng.sample(range(len(tour)), 2))
    if rng.random() < 0.5:
        child[left], child[right] = child[right], child[left]
    else:
        child[left:right + 1] = reversed(child[left:right + 1])
    return tuple(child)


def solve(instance, config, rng, deadline, max_iters=None):
    config = resolve_config(config)
    size, elites, attempt_factor = config["population_size"], config["elite_count"], config["attempt_factor"]
    crossover_rate, mutation_rate = config["crossover_rate"], config["mutation_rate"]
    if max_iters is not None and (type(max_iters) is not int or max_iters < 0):
        raise ValueError("Iteration limit must be nonnegative.")
    trace = ImprovementTrace(deadline)
    best, iterations, initialization = None, 0, None
    reason = "time_limit"
    population = []
    diagnostics = {"evaluated_tours": 0, "split_fast": 0, "split_layered": 0,
                   "split_infeasible": 0, "population_initial": None, "population_final": 0,
                   "population_min": None, "duplicate_attempts": 0, "cw_routes": None, "cw_cost": None}

    def evaluate(tour, generation):
        nonlocal best
        score, solution = evaluate_tour(tour, instance, deadline, stats=diagnostics)
        if solution is not None and trace.record(solution.cost, generation):
            best = solution
        return Individual(tour, score)

    def tournament(population):
        a, b = rng.sample(population, 2)
        return a if a.score <= b.score else b

    try:
        raw = clarke_wright(instance, deadline)
        diagnostics.update(cw_routes=len(raw.routes), cw_cost=raw.cost)
        if len(raw.routes) <= instance.max_vehicles and trace.record(raw.cost, 0):
            best = raw
        seed_tour = tuple(c for route in raw.routes for c in route)
        population = [evaluate(seed_tour, 0)]
        seen = {seed_tour}
        for _ in range(size * attempt_factor):
            deadline.check()
            if len(population) == size:
                break
            tour = list(range(1, instance.n + 1))
            rng.shuffle(tour)
            tour = tuple(tour)
            if tour not in seen:
                population.append(evaluate(tour, 0))
                seen.add(tour)
            else:
                diagnostics["duplicate_attempts"] += 1
        deadline.check()
        initialization = deadline.elapsed()
        diagnostics["population_initial"] = diagnostics["population_min"] = len(population)
        while max_iters is None or iterations < max_iters:
            deadline.check()
            if len(population) < 2:
                reason = "insufficient_distinct_individuals"
                break
            population.sort(key=lambda individual: (individual.score, individual.tour))
            next_population = population[:min(elites, len(population) - 1)]
            seen = {individual.tour for individual in next_population}
            for _ in range(size * attempt_factor):
                deadline.check()
                if len(next_population) == size:
                    break
                a, b = tournament(population), tournament(population)
                child = order_crossover(a.tour, b.tour, rng) if rng.random() < crossover_rate else a.tour
                if rng.random() < mutation_rate:
                    child = mutate(child, rng)
                if child not in seen:
                    next_population.append(evaluate(child, iterations + 1))
                    seen.add(child)
                else:
                    diagnostics["duplicate_attempts"] += 1
            deadline.check()
            population = next_population
            iterations += 1
            diagnostics["population_min"] = min(diagnostics["population_min"], len(population))
        else:
            reason = "iteration_limit"
    except BudgetExpired:
        pass
    except Exception as error:
        reason = f"error:{type(error).__name__}: {error}"
    elapsed = deadline.elapsed()
    diagnostics["population_final"] = len(population)
    return RunResult(best, iterations, initialization if initialization is not None else elapsed,
                     elapsed, tuple(trace.events), reason if best or reason.startswith("error:") else f"no_feasible:{reason}",
                     diagnostics)
