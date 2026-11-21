"""Customer-only route records and ordinary solver-side evaluation."""

from dataclasses import dataclass, field
from .instances import Instance

EPS = 1e-9


def route_cost(route, instance):
    if not route:
        return 0
    d = instance.distances
    return d[0][route[0]] + sum(d[a][b] for a, b in zip(route, route[1:])) + d[route[-1]][0]


def route_load(route, instance):
    return sum(instance.demands[i] for i in route)


def total_cost(routes, instance):
    return sum(route_cost(route, instance) for route in routes)


def total_overload(routes, instance):
    return sum(max(0, route_load(route, instance) - instance.capacity) for route in routes)


def crossings(route, instance):
    nodes = (0, *route, 0)
    sides = instance.sides
    return sum(sides[a] != sides[b] for a, b in zip(nodes, nodes[1:]))


@dataclass(frozen=True)
class Solution:
    routes: tuple[tuple[int, ...], ...]
    cost: float

    @classmethod
    def from_routes(cls, routes, instance: Instance):
        frozen = tuple(tuple(route) for route in routes if route)
        return cls(frozen, total_cost(frozen, instance))


@dataclass(frozen=True)
class RunResult:
    solution: Solution | None
    iterations: int
    initialization_seconds: float
    runtime_seconds: float
    trace: tuple
    reason: str
    diagnostics: dict = field(default_factory=dict)

    @property
    def first_feasible_seconds(self):
        return self.trace[0].elapsed_seconds if self.trace else None
