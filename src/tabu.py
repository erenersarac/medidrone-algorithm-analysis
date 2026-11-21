"""Route-based Tabu Search with temporary overload and a feasible incumbent."""

import math

from .budget import BudgetExpired, ImprovementTrace
from .clarke_wright import compress_for_tabu, solve as clarke_wright
from .moves import RouteState, apply_move, candidate_moves, evaluate_move, nearest_neighbors
from .solution import EPS, RunResult

DEFAULT_CONFIG = {
    "candidate_count": 15, "tenure_min": 5, "tenure_max": 12,
    "penalty_initial": 1.0, "penalty_min": 1e-6, "penalty_max": 1e6,
    "penalty_window": 10,
}


def resolve_config(config):
    if not isinstance(config, dict) or set(config) - set(DEFAULT_CONFIG):
        raise ValueError("Unknown TS configuration key(s).")
    settings = {**DEFAULT_CONFIG, **config}
    if any(type(settings[key]) is not int or settings[key] < 1
           for key in ("candidate_count", "tenure_min", "tenure_max", "penalty_window")):
        raise ValueError("TS candidate count, tenure, and penalty window must be positive integers.")
    if settings["tenure_min"] > settings["tenure_max"]:
        raise ValueError("Minimum tenure exceeds maximum tenure.")
    values = (settings["penalty_min"], settings["penalty_initial"], settings["penalty_max"])
    if any(type(value) not in (int, float) or not math.isfinite(value) for value in values) or not 0 < values[0] <= values[1] <= values[2]:
        raise ValueError("Invalid finite penalty bounds.")
    return settings


def choose_move(state, neighbors, tabu, iteration, penalty, best_cost, deadline, stats=None):
    """Clear blocking tabu once and rescan; never reset the run's deadline."""
    for attempt in range(2):
        chosen, best_score, has_candidate = None, math.inf, False
        for move in candidate_moves(state, neighbors):
            deadline.check()
            delta = evaluate_move(state, move)
            if stats is not None:
                stats["candidate_evaluations"] = stats.get("candidate_evaluations", 0) + 1
            if not delta.removed and not delta.added:
                continue  # Reversing/swapping whole routes changes no undirected edges.
            has_candidate = True
            feasible = state.overload + delta.overload == 0
            aspiration = feasible and state.cost + delta.distance < best_cost - EPS
            blocked = any(tabu.get(edge, -1) > iteration for edge in delta.added)
            if blocked and not aspiration:
                continue
            score = delta.distance + penalty * delta.overload
            if score < best_score - EPS:
                chosen, best_score = (move, delta), score
        if chosen is not None:
            return chosen
        if not has_candidate:
            raise ValueError("No nontrivial candidate exists; check the instance/neighborhood.")
        if attempt == 0:
            tabu.clear()
            if stats is not None:
                stats["tabu_resets"] = stats.get("tabu_resets", 0) + 1
    raise RuntimeError("Tabu reset failed to expose an existing candidate.")


def solve(instance, config, rng, deadline, max_iters=None):
    config = resolve_config(config)
    m = config["candidate_count"]
    low, high = config["tenure_min"], config["tenure_max"]
    penalty = config["penalty_initial"]
    penalty_min, penalty_max = config["penalty_min"], config["penalty_max"]
    window_size = config["penalty_window"]
    if max_iters is not None and (type(max_iters) is not int or max_iters < 0):
        raise ValueError("Iteration limit must be a nonnegative integer.")
    trace = ImprovementTrace(deadline)
    best, iterations, initialization = None, 0, None
    reason = "time_limit"
    diagnostics = {"cw_routes": None, "cw_cost": None, "compressed_start": None,
                   "initial_overload": None, "penalty_final": penalty,
                   "tabu_resets": 0, "candidate_evaluations": 0}
    try:
        raw = clarke_wright(instance, deadline)
        diagnostics.update(cw_routes=len(raw.routes), cw_cost=raw.cost,
                           compressed_start=len(raw.routes) > instance.max_vehicles)
        # Record a feasible CW incumbent before further preprocessing can exhaust time.
        if len(raw.routes) <= instance.max_vehicles and trace.record(raw.cost, 0):
            best = raw
        routes = compress_for_tabu(raw, instance, deadline)
        state = RouteState(routes, instance)
        diagnostics["initial_overload"] = state.overload
        neighbors = nearest_neighbors(instance, m, deadline)
        initialization = deadline.elapsed()
        tabu, feasible_window = {}, []
        while max_iters is None or iterations < max_iters:
            deadline.check()
            move, delta = choose_move(state, neighbors, tabu, iterations, penalty,
                                      best.cost if best else math.inf, deadline, stats=diagnostics)
            deadline.check()
            apply_move(state, move, delta)
            deadline.check()
            iterations += 1
            tenure = rng.randint(low, high)
            tabu = {edge: expiry for edge, expiry in tabu.items() if expiry > iterations}
            for edge in delta.removed:
                tabu[edge] = iterations + tenure
            if state.overload == 0:
                # Recompute before accepting to avoid accumulated delta drift in results.
                if best is None or state.cost < best.cost - EPS:
                    candidate = state.snapshot()
                    if trace.record(candidate.cost, iterations):
                        best = candidate
                    state.cost = candidate.cost
            feasible_window.append(state.overload == 0)
            if len(feasible_window) == window_size:
                if all(feasible_window):
                    penalty = max(penalty_min, penalty / 2)
                elif not any(feasible_window):
                    penalty = min(penalty_max, penalty * 2)
                feasible_window.clear()
        reason = "iteration_limit"
    except BudgetExpired:
        pass
    except Exception as error:
        reason = f"error:{type(error).__name__}: {error}"
    elapsed = deadline.elapsed()
    diagnostics["penalty_final"] = penalty
    return RunResult(best, iterations, initialization if initialization is not None else elapsed,
                     elapsed, tuple(trace.events), reason if best or reason.startswith("error:") else f"no_feasible:{reason}",
                     diagnostics)
