"""Constant-size edge deltas and affected-route state updates."""

from collections import Counter
from dataclasses import dataclass

from .solution import Solution, route_cost


@dataclass(frozen=True)
class Move:
    kind: str
    r: int
    i: int
    s: int
    j: int


@dataclass(frozen=True)
class Delta:
    distance: float
    overload: int
    removed: tuple
    added: tuple


class RouteState:
    def __init__(self, routes, instance):
        self.instance = instance
        self.routes = [list(r) for r in routes if r]
        if len(self.routes) > instance.max_vehicles:
            raise ValueError("TS state exceeds the fleet limit.")
        if sorted(c for route in self.routes for c in route) != list(range(1, instance.n + 1)):
            raise ValueError("TS state must serve every customer once.")
        self.routes += [[] for _ in range(instance.max_vehicles - len(self.routes))]
        self.loads = [0] * len(self.routes)
        self.prefix = [[] for _ in self.routes]
        self.route_of = [-1] * (instance.n + 1)
        self.pos_of = [-1] * (instance.n + 1)
        for r in range(len(self.routes)):
            self.refresh(r)
        self.cost = sum(route_cost(route, instance) for route in self.routes)
        self.overload = sum(max(0, load - instance.capacity) for load in self.loads)

    def refresh(self, r):
        prefix = [0]
        for pos, c in enumerate(self.routes[r]):
            self.route_of[c], self.pos_of[c] = r, pos
            prefix.append(prefix[-1] + self.instance.demands[c])
        self.prefix[r], self.loads[r] = prefix, prefix[-1]

    def snapshot(self):
        return Solution.from_routes(self.routes, self.instance)


def _edge_counts(edges):
    return Counter((min(a, b), max(a, b)) for a, b in edges if a != b)


def evaluate_move(state, move):
    """Indices are in the pre-move routes; tail indices are cut positions."""
    kind, r, i, s, j = move.kind, move.r, move.i, move.s, move.j
    a, b = state.routes[r], state.routes[s]
    demand, d, capacity = state.instance.demands, state.instance.distances, state.instance.capacity
    new_loads = {r: state.loads[r], s: state.loads[s]}
    if kind == "relocate":
        if not 0 <= i < len(a) or not 0 <= j <= len(b) or (r == s and j in (i, i + 1)):
            raise ValueError("Invalid or trivial relocate.")
        u = a[i]
        prev, nxt = (a[i - 1] if i else 0), (a[i + 1] if i + 1 < len(a) else 0)
        left, right = (b[j - 1] if j else 0), (b[j] if j < len(b) else 0)
        removed = [(prev, u), (u, nxt), (left, right)]
        added = [(prev, nxt), (left, u), (u, right)]
        if r != s:
            new_loads[r] -= demand[u]
            new_loads[s] += demand[u]
    elif kind == "swap":
        if not 0 <= i < len(a) or not 0 <= j < len(b) or (r == s and i == j):
            raise ValueError("Invalid or trivial swap.")
        if r == s and i > j:
            i, j = j, i
        u, v = a[i], b[j]
        left = a[i - 1] if i else 0
        right = b[j + 1] if j + 1 < len(b) else 0
        if r == s and j == i + 1:
            removed = [(left, u), (u, v), (v, right)]
            added = [(left, v), (v, u), (u, right)]
        else:
            after_u = a[i + 1] if i + 1 < len(a) else 0
            before_v = b[j - 1] if j else 0
            removed = [(left, u), (u, after_u), (before_v, v), (v, right)]
            added = [(left, v), (v, after_u), (before_v, u), (u, right)]
        if r != s:
            new_loads[r] += demand[v] - demand[u]
            new_loads[s] += demand[u] - demand[v]
    elif kind == "two_opt":
        if r != s or not 0 <= i < j < len(a):
            raise ValueError("Invalid 2-opt segment.")
        left, right = (a[i - 1] if i else 0), (a[j + 1] if j + 1 < len(a) else 0)
        removed = [(left, a[i]), (a[j], right)]
        added = [(left, a[j]), (a[i], right)]
    elif kind == "two_opt_star":
        if r == s or not 0 <= i <= len(a) or not 0 <= j <= len(b):
            raise ValueError("Invalid 2-opt* cuts.")
        if (i == len(a) and j == len(b)) or (i == 0 and j == 0):
            raise ValueError("Trivial tail exchange.")
        left, u = (a[i - 1] if i else 0), (a[i] if i < len(a) else 0)
        before, v = (b[j - 1] if j else 0), (b[j] if j < len(b) else 0)
        removed = [(left, u), (before, v)]
        added = [(left, v), (before, u)]
        tail_a = state.loads[r] - state.prefix[r][i]
        tail_b = state.loads[s] - state.prefix[s][j]
        new_loads[r] += tail_b - tail_a
        new_loads[s] += tail_a - tail_b
    else:
        raise ValueError(f"Unknown move: {kind}")
    distance = sum(d[x][y] for x, y in added) - sum(d[x][y] for x, y in removed)
    overload = sum(max(0, load - capacity) - max(0, state.loads[r] - capacity)
                   for r, load in new_loads.items())
    old_edges, new_edges = _edge_counts(removed), _edge_counts(added)
    return Delta(distance, overload, tuple(sorted((old_edges - new_edges).elements())),
                 tuple(sorted((new_edges - old_edges).elements())))


def apply_move(state, move, delta=None):
    if delta is None:
        delta = evaluate_move(state, move)
    r, i, s, j = move.r, move.i, move.s, move.j
    a, b = state.routes[r], state.routes[s]
    if move.kind == "relocate":
        u = a.pop(i)
        b.insert(j - 1 if r == s and j > i else j, u)
    elif move.kind == "swap":
        a[i], b[j] = b[j], a[i]
    elif move.kind == "two_opt":
        a[i:j + 1] = reversed(a[i:j + 1])
    elif move.kind == "two_opt_star":
        tail_a, tail_b = a[i:], b[j:]
        a[i:], b[j:] = tail_b, tail_a
    else:
        raise ValueError("Unknown move.")
    state.refresh(r)
    if r != s:
        state.refresh(s)
    state.cost += delta.distance
    state.overload += delta.overload


def nearest_neighbors(instance, m, deadline=None):
    if type(m) is not int or m < 1:
        raise ValueError("Candidate count must be positive.")
    neighbors = [[]]
    for c in range(1, instance.n + 1):
        if deadline:
            deadline.check()
        neighbors.append(sorted((v for v in range(1, instance.n + 1) if v != c),
                                key=lambda v: (instance.distances[c][v], v))[:m])
    return neighbors


def candidate_moves(state, neighbors):
    """A bounded number of cut/position variants per customer-neighbor pair."""
    seen = set()
    seen_pairs = set()
    empty = next((r for r, route in enumerate(state.routes) if not route), None)
    for c in range(1, state.instance.n + 1):
        r, i = state.route_of[c], state.pos_of[c]
        variants = []
        if empty is not None:
            variants.append(Move("relocate", r, i, empty, 0))
        for v in neighbors[c]:
            s, j = state.route_of[v], state.pos_of[v]
            variants.extend(Move("relocate", r, i, s, pos) for pos in (j, j + 1, 0, len(state.routes[s])))
            pair = (min(c, v), max(c, v))
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                variants.append(Move("swap", r, i, s, j))
                if r == s:
                    lo, hi = sorted((i, j))
                    variants.append(Move("two_opt", r, lo, r, hi))
                else:
                    variants.extend(Move("two_opt_star", r, cut_r, s, cut_s)
                                    for cut_r in (i, i + 1) for cut_s in (j, j + 1))
        for move in variants:
            if move in seen:
                continue
            seen.add(move)
            if move.kind == "relocate" and move.r == move.s and move.j in (move.i, move.i + 1):
                continue
            if move.kind == "two_opt_star" and ((move.i == 0 and move.j == 0)
                    or (move.i == len(state.routes[move.r]) and move.j == len(state.routes[move.s]))):
                continue
            yield move
