import pytest

from src.budget import BudgetExpired, Deadline, ImprovementTrace


def test_initialization_and_late_improvements():
    now = [100.0]
    deadline = Deadline(10, clock=lambda: now[0])
    trace = ImprovementTrace(deadline)
    now[0] = 102.5
    assert trace.record(20, 0)
    assert trace.events[0].elapsed_seconds == 2.5
    now[0] = 105
    assert not trace.record(20 - 1e-10, 1)
    assert not trace.record(21, 2)
    assert trace.record(19, 3)
    now[0] = 110
    assert not trace.record(18, 4)
    with pytest.raises(BudgetExpired):
        deadline.check()
    assert len(trace.events) == 2
    assert trace.events[-1].best_cost == 19


@pytest.mark.parametrize("seconds", [-1, float("nan"), float("inf")])
def test_invalid_budget(seconds):
    with pytest.raises(ValueError):
        Deadline(seconds)
