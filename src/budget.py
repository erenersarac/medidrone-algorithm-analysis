"""A shared monotonic budget and a compact best-feasible-solution trace."""

import math
from dataclasses import dataclass
from time import perf_counter


class BudgetExpired(Exception):
    """Cooperative cancellation of work that has exceeded its run budget."""


class Deadline:
    def __init__(self, seconds, clock=perf_counter):
        if isinstance(seconds, bool) or not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Budget must be finite and nonnegative.")
        self.seconds = seconds
        self.clock = clock
        self.start = clock()

    def elapsed(self):
        return self.clock() - self.start

    def expired(self):
        return self.elapsed() >= self.seconds

    def check(self):
        if self.expired():
            raise BudgetExpired


@dataclass(frozen=True)
class TraceEvent:
    elapsed_seconds: float
    iteration: int
    best_cost: float


class ImprovementTrace:
    def __init__(self, deadline):
        self.deadline = deadline
        self.events = []

    def record(self, cost, iteration):
        """Caller supplies only feasible costs; return whether accepted in time."""
        if not math.isfinite(cost) or cost < 0 or type(iteration) is not int or iteration < 0:
            raise ValueError("Trace needs a finite nonnegative cost and iteration.")
        elapsed = self.deadline.elapsed()
        if elapsed >= self.deadline.seconds:
            return False
        if self.events and cost >= self.events[-1].best_cost - 1e-9:
            return False
        self.events.append(TraceEvent(elapsed, iteration, cost))
        return True
