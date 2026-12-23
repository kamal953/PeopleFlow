"""Phase 3 record-based study metrics (claude.md B5a, slice 3b; B8). Sample data only.

    cd backend && python -m app.study_metrics --org S01

Reads one study organization ("Study S01") at the end of a session and prints
the B8 record-based metrics, first as JSON and then as Markdown tables. It is a
script, not an endpoint, and it never writes: it runs in a READ ONLY transaction
that is rolled back. Every query filters on the study organization's org_id.

Definitions (all "as of" the measurement time, by default the database's now()):
- Handoff time unaccepted: from its first `submit` event to its first `accept`
  event, or to the measurement time if it is still unaccepted. A handoff never
  submitted has no figure.
- Return events per handoff, and handoffs returned at least once.
- Blocker open time: resolved_at - created_at, or to the measurement time if open.
- Interventions whose target closed after the intervention: the target blocker
  was resolved, or the target handoff accepted, after the intervention's
  created_at. This is the outcome evidence Phase 2 defines (B5). It says
  "after", never "because": there is no control group.
- "Proposed interventions managers accept": not applicable until Phase 4. Nothing
  stands in for it.

The output carries no person names and no free text (criteria, reasons,
descriptions, notes). These figures describe the scenario and the scripted moves;
they are not evidence that behaviour improved.
"""

import argparse
import json
import re
import sys
from datetime import datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session, aliased

from app.db import SessionLocal
from app.models import (
    Blocker,
    Department,
    Dependency,
    Handoff,
    HandoffEvent,
    Initiative,
    Intervention,
    Organization,
    Task,
)

ORG_CODE = re.compile(r"^S\d{2}$")
LABEL = "Sample data"
STATEMENT = (
    "Record-based figures for one study organization. They describe the synthetic "
    "scenario and the scripted moves made during the session; they are not evidence "
    "that behaviour improved. 'After the intervention' never means 'because of it'."
)
NOT_APPLICABLE = {
    "status": "not applicable",
    "reason": "AI recommendations (Phase 4) do not exist yet; nothing stands in for this measure.",
}


def _hours(start: datetime, end: datetime) -> float:
    return round((end - start).total_seconds() / 3600, 2)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def study_org_id(session: Session, code: str) -> int:
    if not ORG_CODE.fullmatch(code):
        raise ValueError(f"--org takes a study code such as S01, not {code!r}")
    org_id = session.execute(
        select(Organization.id).where(Organization.name == f"Study {code}")
    ).scalar_one_or_none()
    if org_id is None:
        raise ValueError(f"No organization named 'Study {code}'; run python -m app.study_seed first")
    return org_id


def _handoffs(session: Session, org_id: int, at: datetime) -> dict:
    giver_task, receiver_task = aliased(Task), aliased(Task)
    giver_dept, receiver_dept = aliased(Department), aliased(Department)
    rows = session.execute(
        select(Handoff.id, Initiative.title, giver_dept.name, receiver_dept.name)
        .join(Dependency, (Dependency.org_id == Handoff.org_id) & (Dependency.id == Handoff.dependency_id))
        .join(giver_task, (giver_task.org_id == Handoff.org_id) & (giver_task.id == Dependency.predecessor_task_id))
        .join(receiver_task, (receiver_task.org_id == Handoff.org_id) & (receiver_task.id == Dependency.successor_task_id))
        .join(giver_dept, (giver_dept.org_id == Handoff.org_id) & (giver_dept.id == giver_task.department_id))
        .join(receiver_dept, (receiver_dept.org_id == Handoff.org_id) & (receiver_dept.id == receiver_task.department_id))
        .join(Initiative, (Initiative.org_id == Handoff.org_id) & (Initiative.id == giver_task.initiative_id))
        .where(Handoff.org_id == org_id, Handoff.created_at <= at)
        .order_by(Initiative.title, giver_dept.name, receiver_dept.name, Handoff.id)
    ).all()
    events: dict[int, list[tuple[str, datetime]]] = {}
    for handoff_id, action, created_at in session.execute(
        select(HandoffEvent.handoff_id, HandoffEvent.action, HandoffEvent.created_at)
        .where(HandoffEvent.org_id == org_id, HandoffEvent.created_at <= at)
        .order_by(HandoffEvent.created_at, HandoffEvent.id)
    ):
        events.setdefault(handoff_id, []).append((action, created_at))

    items = []
    for handoff_id, initiative, giver, receiver in rows:
        own = events.get(handoff_id, [])
        submitted = next((t for a, t in own if a == "submit"), None)
        accepted = next((t for a, t in own if a == "accept"), None)
        returns = sum(1 for a, _ in own if a == "return")
        items.append({
            "handoff_id": handoff_id,
            "initiative": initiative,
            "giver_department": giver,
            "receiver_department": receiver,
            "first_submitted_at": _iso(submitted),
            "accepted_at": _iso(accepted),
            "accepted": accepted is not None,
            "hours_unaccepted": _hours(submitted, accepted or at) if submitted else None,
            "return_events": returns,
        })
    return {
        "items": items,
        "summary": {
            "handoffs": len(items),
            "submitted_at_least_once": sum(1 for i in items if i["first_submitted_at"]),
            "accepted": sum(1 for i in items if i["accepted"]),
            "returned_at_least_once": sum(1 for i in items if i["return_events"] > 0),
            "return_events": sum(i["return_events"] for i in items),
        },
    }


def _blockers(session: Session, org_id: int, at: datetime) -> dict:
    task_dept, resolver = aliased(Department), aliased(Department)
    rows = session.execute(
        select(Blocker.id, Initiative.title, task_dept.name, resolver.name, Blocker.created_at, Blocker.resolved_at)
        .join(Task, (Task.org_id == Blocker.org_id) & (Task.id == Blocker.task_id))
        .join(Initiative, (Initiative.org_id == Blocker.org_id) & (Initiative.id == Task.initiative_id))
        .join(task_dept, (task_dept.org_id == Blocker.org_id) & (task_dept.id == Task.department_id))
        .join(resolver, (resolver.org_id == Blocker.org_id) & (resolver.id == Blocker.resolver_department_id))
        .where(Blocker.org_id == org_id, Blocker.created_at <= at)
        .order_by(Initiative.title, Blocker.id)
    ).all()
    items = []
    for blocker_id, initiative, department, resolver_name, created_at, resolved_at in rows:
        resolved = resolved_at if resolved_at is not None and resolved_at <= at else None
        items.append({
            "blocker_id": blocker_id,
            "initiative": initiative,
            "blocked_task_department": department,
            "resolver_department": resolver_name,
            "created_at": _iso(created_at),
            "resolved_at": _iso(resolved),
            "open_at_end": resolved is None,
            "hours_open": _hours(created_at, resolved or at),
        })
    return {
        "items": items,
        "summary": {
            "blockers": len(items),
            "resolved": sum(1 for i in items if not i["open_at_end"]),
            "open_at_end": sum(1 for i in items if i["open_at_end"]),
        },
    }


def _interventions(session: Session, org_id: int, at: datetime) -> dict:
    rows = session.execute(
        select(Intervention.id, Initiative.title, Intervention.action, Intervention.actor_role,
               Intervention.blocker_id, Intervention.handoff_id, Intervention.created_at)
        .join(Initiative, (Initiative.org_id == Intervention.org_id) & (Initiative.id == Intervention.initiative_id))
        .where(Intervention.org_id == org_id, Intervention.created_at <= at)
        .order_by(Intervention.created_at, Intervention.id)
    ).all()
    resolved = dict(session.execute(
        select(Blocker.id, Blocker.resolved_at).where(
            Blocker.org_id == org_id, Blocker.resolved_at.is_not(None), Blocker.resolved_at <= at)
    ).all())
    accepts: dict[int, list[datetime]] = {}
    for handoff_id, created_at in session.execute(
        select(HandoffEvent.handoff_id, HandoffEvent.created_at).where(
            HandoffEvent.org_id == org_id, HandoffEvent.action == "accept", HandoffEvent.created_at <= at)
    ):
        accepts.setdefault(handoff_id, []).append(created_at)

    items = []
    for intervention_id, initiative, action, role, blocker_id, handoff_id, created_at in rows:
        if blocker_id is not None:
            closed = resolved.get(blocker_id)
            closed = closed if closed is not None and closed > created_at else None
            kind, target = "blocker", blocker_id
        else:
            closed = min((t for t in accepts.get(handoff_id, []) if t > created_at), default=None)
            kind, target = "handoff", handoff_id
        items.append({
            "intervention_id": intervention_id,
            "initiative": initiative,
            "action": action,
            "actor_role": role,
            "target": kind,
            "target_id": target,
            "created_at": _iso(created_at),
            "target_closed_after_intervention": closed is not None,
            "hours_from_intervention_to_close": _hours(created_at, closed) if closed else None,
        })
    return {
        "items": items,
        "summary": {
            "interventions": len(items),
            "target_closed_after_intervention": sum(1 for i in items if i["target_closed_after_intervention"]),
            "target_still_open": sum(1 for i in items if not i["target_closed_after_intervention"]),
        },
    }


def collect(session: Session, code: str, at: datetime | None = None) -> dict:
    """The metrics for study organization `code` (e.g. "S01") as of `at`."""
    org_id = study_org_id(session, code)
    if at is None:
        at = session.execute(text("SELECT now()")).scalar_one()
    return {
        "label": LABEL,
        "organization": f"Study {code}",
        "measured_at": at.isoformat(),
        "statement": STATEMENT,
        "handoffs": _handoffs(session, org_id, at),
        "blockers": _blockers(session, org_id, at),
        "interventions": _interventions(session, org_id, at),
        "proposed_interventions_accepted": NOT_APPLICABLE,
    }


def _table(headers: list[str], rows: list[list]) -> list[str]:
    def cell(v):
        if v is None:
            return "-"
        if isinstance(v, bool):
            return "yes" if v else "no"
        return str(v)

    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return lines


def to_markdown(m: dict) -> str:
    h, b, i = m["handoffs"], m["blockers"], m["interventions"]
    out = [f"# Study metrics: {m['organization']} ({m['label']})", "",
           f"Measured at {m['measured_at']}.", "", m["statement"], "",
           "## Handoffs", ""]
    out += _table(["Initiative", "Giver -> receiver", "Submitted first", "Accepted", "Hours unaccepted", "Return events"],
                  [[x["initiative"], f"{x['giver_department']} -> {x['receiver_department']}",
                    x["first_submitted_at"], x["accepted"], x["hours_unaccepted"], x["return_events"]] for x in h["items"]])
    s = h["summary"]
    out += ["", f"{s['handoffs']} handoffs; {s['submitted_at_least_once']} submitted at least once; "
                f"{s['accepted']} accepted; {s['returned_at_least_once']} of {s['handoffs']} returned at least once; "
                f"{s['return_events']} return events.", "", "## Blockers", ""]
    out += _table(["Initiative", "Blocked task's department", "Resolver", "Open at end", "Hours open"],
                  [[x["initiative"], x["blocked_task_department"], x["resolver_department"], x["open_at_end"],
                    x["hours_open"]] for x in b["items"]])
    s = b["summary"]
    out += ["", f"{s['blockers']} blockers; {s['resolved']} resolved; {s['open_at_end']} open at the end.", "",
            "## Interventions", ""]
    out += _table(["Initiative", "Action", "Actor role", "Target", "Target closed after the intervention",
                   "Hours from intervention to close"],
                  [[x["initiative"], x["action"], x["actor_role"], x["target"],
                    x["target_closed_after_intervention"], x["hours_from_intervention_to_close"]] for x in i["items"]])
    s = i["summary"]
    out += ["", f"{s['target_closed_after_intervention']} of {s['interventions']} interventions: target closed "
                f"after the intervention; {s['target_still_open']} of {s['interventions']}: target still open.", "",
            "## Proposed interventions managers accept", "",
            f"{m['proposed_interventions_accepted']['status'].capitalize()}: "
            f"{m['proposed_interventions_accepted']['reason']}", ""]
    return "\n".join(out)


def read_metrics(code: str) -> dict:
    with SessionLocal() as session:
        session.execute(text("SET TRANSACTION READ ONLY"))
        try:
            return collect(session, code)
        finally:
            session.rollback()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print record-based study metrics (read-only).")
    parser.add_argument("--org", required=True, help="Study organization code, e.g. S01")
    args = parser.parse_args(argv)
    # Redirected output on Windows defaults to the ANSI code page; write UTF-8 instead.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        metrics = read_metrics(args.org)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(json.dumps(metrics, indent=2, ensure_ascii=False))
    print()
    print(to_markdown(metrics))
    return 0


if __name__ == "__main__":
    sys.exit(main())
