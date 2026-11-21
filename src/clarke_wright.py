"""Deterministic parallel Clarke–Wright savings construction."""

import argparse
import json

from .instances import read_instance
from .solution import Solution, route_load
from .validate import validate


def solve(instance, deadline=None):
    d = instance.distances
    routes = {i: [i] for i in range(1, instance.n + 1)}
    owner = list(range(instance.n + 1))
    loads = {i: instance.demands[i] for i in routes}
    savings = []
    for i in range(1, instance.n + 1):
        if deadline:
            deadline.check()
        for j in range(i + 1, instance.n + 1):
            savings.append((-(d[0][i] + d[0][j] - d[i][j]), i, j))
    savings.sort()
    for _, i, j in savings:
        if deadline:
            deadline.check()
        a, b = owner[i], owner[j]
        if a == b or loads[a] + loads[b] > instance.capacity:
            continue
        ra, rb = routes[a], routes[b]
        if i not in (ra[0], ra[-1]) or j not in (rb[0], rb[-1]):
            continue
        if ra[-1] != i:
            ra.reverse()
        if rb[0] != j:
            rb.reverse()
        ra.extend(rb)
        for customer in rb:
            owner[customer] = a
        loads[a] += loads.pop(b)
        del routes[b]
    result = Solution.from_routes([routes[i] for i in sorted(routes)], instance)
    if deadline:
        deadline.check()
    return result


def compress_for_tabu(solution, instance, deadline=None):
    """A possibly overloaded start, not a repaired feasible CW result."""
    routes = {i: list(route) for i, route in enumerate(solution.routes)}
    while len(routes) > instance.max_vehicles:
        if deadline:
            deadline.check()
        a, b = sorted(routes, key=lambda r: (route_load(routes[r], instance), r))[:2]
        routes[a].extend(routes.pop(b))
    return [routes[i] for i in sorted(routes)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", required=True)
    args = parser.parse_args()
    instance = read_instance(args.instance)
    solution = solve(instance)
    verdict = validate(args.instance, solution.routes, solution.cost)
    print(json.dumps({"instance": instance.name, "cost": solution.cost, "routes": solution.routes,
                      "route_count": len(solution.routes), "status": "ok" if verdict.valid else "invalid",
                      "reason": verdict.reason}))


if __name__ == "__main__":
    main()
