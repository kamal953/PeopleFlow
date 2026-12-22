"""Initiative health, computed from records (never stored).

"Overdue": past due_date and not completed (task) / not accepted (handoff).
- Delayed task: overdue, with no unaccepted incoming handoff and no open blocker.
- Stalled: an overdue handoff whose successor task is also overdue, or an
  unaccepted handoff returned twice or more.
- At risk: not stalled, and has a delayed task, overdue handoff or open blocker.
- On track: none of the above.
"""

from dataclasses import dataclass, field
from datetime import date

from app.schemas.blockers import BlockerOut
from app.schemas.handoffs import HandoffOut
from app.schemas.initiatives import HealthOut
from app.schemas.tasks import TaskOut


def _task_overdue(due_date: date, status: str, today: date) -> bool:
    return due_date < today and status != "completed"


def handoff_overdue(h: HandoffOut, today: date) -> bool:
    return h.due_date < today and h.status != "accepted"


def return_count(h: HandoffOut) -> int:
    return sum(1 for e in h.events if e.action == "return")


def _label(h: HandoffOut) -> str:
    return f"'{h.giver_task.title}' → '{h.receiver_task.title}'"


@dataclass
class Findings:
    """Structured health findings; the dashboard lists them, health labels them."""

    stalled: list[tuple[HandoffOut, str]] = field(default_factory=list)  # (handoff, reason)
    delayed_tasks: list[TaskOut] = field(default_factory=list)
    overdue_handoffs: list[HandoffOut] = field(default_factory=list)
    open_blockers: list[BlockerOut] = field(default_factory=list)


def find_issues(
    tasks: list[TaskOut], handoffs: list[HandoffOut], blockers: list[BlockerOut], today: date
) -> Findings:
    found = Findings()
    for h in handoffs:
        if handoff_overdue(h, today) and _task_overdue(
            h.receiver_task.due_date, h.receiver_task.status, today
        ):
            found.stalled.append((h, f"Handoff {_label(h)} is overdue and its successor task is overdue"))
        returns = return_count(h)
        if h.status != "accepted" and returns >= 2:
            found.stalled.append((h, f"Handoff {_label(h)} has been returned {returns} times"))

    found.open_blockers = [b for b in blockers if b.resolved_at is None]
    blocked_task_ids = {b.task.id for b in found.open_blockers}
    waiting_task_ids = {h.receiver_task.id for h in handoffs if h.status != "accepted"}
    found.delayed_tasks = [
        t
        for t in tasks
        if _task_overdue(t.due_date, t.status, today)
        and t.id not in waiting_task_ids
        and t.id not in blocked_task_ids
    ]
    found.overdue_handoffs = [h for h in handoffs if handoff_overdue(h, today)]
    return found


def health_from_findings(found: Findings) -> HealthOut:
    if found.stalled:
        return HealthOut(status="stalled", reasons=[reason for _, reason in found.stalled])
    at_risk = (
        [f"Task '{t.title}' is delayed" for t in found.delayed_tasks]
        + [f"Handoff {_label(h)} is overdue" for h in found.overdue_handoffs]
        + [f"Task '{b.task.title}' has an open blocker" for b in found.open_blockers]
    )
    if at_risk:
        return HealthOut(status="at_risk", reasons=at_risk)
    return HealthOut(status="on_track", reasons=[])


def compute_health(
    tasks: list[TaskOut], handoffs: list[HandoffOut], blockers: list[BlockerOut], today: date
) -> HealthOut:
    return health_from_findings(find_issues(tasks, handoffs, blockers, today))
