"""Optimal contiguous partitions of a fixed customer permutation."""

from math import inf

from .solution import Solution


def _prefixes(tour, instance):
    if len(tour) != instance.n or any(type(i) is not int for i in tour) or set(tour) != set(range(1, instance.n + 1)):
        raise ValueError("A giant tour must contain every customer exactly once.")
    demand = [0]
    edges = [0] * (len(tour) + 1)
    for index, customer in enumerate(tour):
        demand.append(demand[-1] + instance.demands[customer])
        if index:
            edges[index + 1] = edges[index] + instance.distances[tour[index - 1]][customer]
    return demand, edges


def minimum_routes(tour, instance):
    """Minimum number of capacity-feasible contiguous groups for this order."""
    count, load = 1, 0
    for customer in tour:
        q = instance.demands[customer]
        if load + q > instance.capacity:
            count += 1
            load = 0
        load += q
    return count


def split(tour, instance, *, limited=True, deadline=None):
    """Return the optimal fixed-order Solution, or None if K makes it impossible."""
    tour = tuple(tour)
    load, edge = _prefixes(tour, instance)
    n, d, q = len(tour), instance.distances, instance.capacity
    if deadline:
        deadline.check()
    if not limited:
        costs = [0] + [inf] * n
        parent = [-1] * (n + 1)
        for end in range(1, n + 1):
            if deadline:
                deadline.check()
            for start in range(end - 1, -1, -1):
                if load[end] - load[start] > q:
                    break
                route_cost = d[0][tour[start]] + edge[end] - edge[start + 1] + d[tour[end - 1]][0]
                candidate = costs[start] + route_cost
                if candidate < costs[end]:
                    costs[end], parent[end] = candidate, start
        routes, end = [], n
        while end:
            start = parent[end]
            routes.append(tour[start:end])
            end = start
    else:
        k_max = min(instance.max_vehicles, n)
        if minimum_routes(tour, instance) > k_max:
            return None
        costs = [[inf] * (n + 1) for _ in range(k_max + 1)]
        parent = [[-1] * (n + 1) for _ in range(k_max + 1)]
        costs[0][0] = 0
        for k in range(1, k_max + 1):
            for end in range(k, n + 1):
                if deadline:
                    deadline.check()
                for start in range(end - 1, k - 2, -1):
                    if load[end] - load[start] > q:
                        break
                    route_cost = d[0][tour[start]] + edge[end] - edge[start + 1] + d[tour[end - 1]][0]
                    candidate = costs[k - 1][start] + route_cost
                    if candidate < costs[k][end]:
                        costs[k][end], parent[k][end] = candidate, start
        k = min(range(1, k_max + 1), key=lambda layer: costs[layer][n])
        routes, end = [], n
        while end:
            start = parent[k][end]
            routes.append(tour[start:end])
            end, k = start, k - 1
    routes.reverse()
    # Recompute the recovered route cost instead of exposing prefix subtraction drift.
    solution = Solution.from_routes(routes, instance)
    if deadline:
        deadline.check()
    return solution


def evaluate_tour(tour, instance, deadline=None, stats=None):
    """Return lexicographic GA score and an optional feasible decoded solution."""
    unrestricted = split(tour, instance, limited=False, deadline=deadline)
    if len(unrestricted.routes) <= instance.max_vehicles:
        if stats is not None:
            stats["split_fast"] = stats.get("split_fast", 0) + 1
            stats["evaluated_tours"] = stats.get("evaluated_tours", 0) + 1
        return (0, unrestricted.cost), unrestricted
    r = minimum_routes(tour, instance)
    if r > instance.max_vehicles:
        if stats is not None:
            stats["split_infeasible"] = stats.get("split_infeasible", 0) + 1
            stats["evaluated_tours"] = stats.get("evaluated_tours", 0) + 1
        return (r - instance.max_vehicles, unrestricted.cost), None
    constrained = split(tour, instance, limited=True, deadline=deadline)
    if stats is not None:
        stats["split_layered"] = stats.get("split_layered", 0) + 1
        stats["evaluated_tours"] = stats.get("evaluated_tours", 0) + 1
    return (0, constrained.cost), constrained
