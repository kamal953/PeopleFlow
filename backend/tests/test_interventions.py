"""Phase 2: interventions (note, escalate, edit_handoff), the log-only notifier and
computed outcomes (claude.md B5). Real PostgreSQL, Organization C scenarios.

Scenario facts used here (app/seed_scenarios.py):
- S1 Client Alpha (owner: Implementation manager): handoff 2->3, Implementation ->
  Integration, returned twice; seeded HR note on it. Handoff 1->2 accepted.
- S3 Courier rollout (owner: Account Management manager): open blocker on step 3,
  a Warehouse Operations task, resolver Integration; seeded escalation by the
  Warehouse Operations manager.
- S4 Client Beta (owner: Implementation manager): open blocker on step 5, a
  Training task, resolver Integration.
- S5 Dispatch SLA: one resolved blocker.
"""

import json
import threading
import time
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.auth import create_token
from app.db import SessionLocal
from app.main import app as fastapi_app
from app.models import Blocker, Intervention, Task, User
from app.schemas.blockers import BlockerOut, BlockerTaskRef
from app.schemas.common import DepartmentRef, InitiativeRef, PersonRef
from app.schemas.handoffs import HandoffEventOut, HandoffOut, TaskRef
from app.services import interventions, notifier

HR, KOFI, LENA, TOMAS, HANA, NADIA = (
    "hr_c", "implementation_manager_c", "integration_manager_c", "warehouseops_manager_c",
    "training_manager_c", "accountmgmt_manager_c",
)
VIKRAM, ISHITA = "integration_employee_c", "implementation_employee_c"
SEEDED_NOTE = "Asked Implementation and Integration to agree a configuration checklist before the next submission."
SEEDED_ESCALATION = "The live-order test has been waiting on this blocker for several days."


class Recorder:
    def __init__(self, fail: bool = False):
        self.calls: list[tuple[list[int], str, dict]] = []
        self.fail = fail

    def send(self, recipient_user_ids, kind, record_ids):
        self.calls.append((list(recipient_user_ids), kind, dict(record_ids)))
        if self.fail:
            raise RuntimeError("notifier is down")


@pytest.fixture
def sent():
    recorder = Recorder()
    previous = notifier.set_notifier(recorder)
    yield recorder
    notifier.set_notifier(previous)


@pytest.fixture
def intervene(call_c, sc):
    def make(user, initiative_key, body, key="random"):
        return call_c(user, "POST", f"/initiatives/{sc[initiative_key]}/interventions", body, key)

    return make


def count_interventions(db, **filters) -> int:
    db.expire_all()
    q = select(func.count()).select_from(Intervention)
    for column, value in filters.items():
        q = q.where(getattr(Intervention, column) == value)
    return db.execute(q).scalar_one()


# ---------------------------------------------------------------- note

def test_hr_note_on_a_handoff(intervene, sc, sent):
    r = intervene(HR, "initiative_s1_c", {"action": "note", "handoff_id": sc["handoff_s1_2_3_c"], "note": " Checked "})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["detail"] == "full" and body["action"] == "note" and body["note"] == "Checked"
    assert body["actor_label"] == "HR" and body["actor"]["id"] == sc[HR]
    assert body["outcome"] == {"status": "unaccepted", "days": 0, "overdue": False}
    assert "recipients" not in body and "recipient_user_ids" not in body
    assert sent.calls == []  # a note notifies nobody


def test_employee_cannot_intervene(intervene, sc):
    for body in ({"action": "note", "blocker_id": sc["blocker_s4_5_c"], "note": "x"},
                 {"action": "escalate", "blocker_id": sc["blocker_s4_5_c"], "note": "x"}):
        assert intervene(VIKRAM, "initiative_s4_c", body).status_code == 403


def test_manager_note_in_scope_and_out_of_scope(intervene, sc, db):
    # Training's own task is blocked in S4: in scope.
    r = intervene(HANA, "initiative_s4_c", {"action": "note", "blocker_id": sc["blocker_s4_5_c"], "note": "Following up"})
    assert r.status_code == 201, r.text
    assert r.json()["actor_label"] == "Training manager"
    # Integration resolves the S4 blocker: in scope too.
    r = intervene(LENA, "initiative_s4_c", {"action": "note", "blocker_id": sc["blocker_s4_5_c"], "note": "On it"})
    assert r.status_code == 201
    # The S1 handoff is Implementation -> Integration: Training is not involved.
    r = intervene(HANA, "initiative_s1_c", {"action": "note", "handoff_id": sc["handoff_s1_2_3_c"], "note": "x"})
    assert r.status_code == 403
    assert count_interventions(db, actor_id=sc[HANA]) == 1


def test_owner_column_wins_over_manager_column(intervene, sc, db):
    # Kofi (Implementation manager) owns S4; Implementation is not involved in its blocker.
    r = intervene(KOFI, "initiative_s4_c", {"action": "note", "blocker_id": sc["blocker_s4_5_c"], "note": "Owner note"})
    assert r.status_code == 201, r.text
    assert r.json()["actor_label"] == "Owner"
    db.expire_all()
    row = db.execute(select(Intervention).where(Intervention.id == r.json()["id"])).scalar_one()
    assert row.actor_role == "owner"
    # Nadia owns S3 but not S4.
    r = intervene(NADIA, "initiative_s4_c", {"action": "note", "blocker_id": sc["blocker_s4_5_c"], "note": "x"})
    assert r.status_code == 403


def test_note_refused_on_closed_targets(intervene, sc, call_c):
    r = intervene(HR, "initiative_s1_c", {"action": "note", "handoff_id": sc["handoff_s1_1_2_c"], "note": "x"})
    assert r.status_code == 409 and "accepted" in r.json()["detail"]
    resolved = sc["blocker_s5_2_c"]
    r = intervene(HR, "initiative_s5_c", {"action": "note", "blocker_id": resolved, "note": "x"})
    assert r.status_code == 409 and "resolved" in r.json()["detail"]
    r = call_c(KOFI, "PATCH", f"/initiatives/{sc['initiative_s4_c']}", {"action": "complete", "outcome_note": "Done"})
    assert r.status_code == 200, r.text
    r = intervene(HR, "initiative_s4_c", {"action": "note", "blocker_id": sc["blocker_s4_5_c"], "note": "x"})
    assert r.status_code == 409 and "not active" in r.json()["detail"]


def test_missing_foreign_and_other_initiative_targets_give_the_same_404(intervene, sc, ids):
    responses = [
        intervene(HR, "initiative_s1_c", {"action": "note", "handoff_id": 10**12, "note": "x"}),
        intervene(HR, "initiative_s1_c", {"action": "note", "handoff_id": ids["handoff_sales_presales"], "note": "x"}),
        intervene(HR, "initiative_s1_c", {"action": "note", "handoff_id": sc["handoff_s2_2_3_c"], "note": "x"}),
    ]
    assert {r.status_code for r in responses} == {404}
    assert len({r.text for r in responses}) == 1
    blockers = [
        intervene(HR, "initiative_s4_c", {"action": "escalate", "blocker_id": 10**12, "note": "x"}),
        intervene(HR, "initiative_s4_c", {"action": "escalate", "blocker_id": sc["blocker_s3_3_c"], "note": "x"}),
    ]
    assert {r.status_code for r in blockers} == {404}
    assert len({r.text for r in blockers}) == 1


def test_invalid_requests_give_422(intervene, sc):
    s4, b = "initiative_s4_c", sc["blocker_s4_5_c"]
    for body in (
        {"action": "note", "note": "no target"},
        {"action": "note", "blocker_id": b, "handoff_id": sc["handoff_s1_2_3_c"], "note": "two targets"},
        {"action": "note", "blocker_id": b, "note": "   "},
        {"action": "note", "blocker_id": b},
        {"action": "escalate", "handoff_id": sc["handoff_s1_2_3_c"], "note": "escalating a handoff"},
        {"action": "edit_handoff", "handoff_id": sc["handoff_s1_2_3_c"], "note": "no field to change"},
        {"action": "note", "blocker_id": b, "note": "x", "surprise": 1},
    ):
        assert intervene(HR, s4, body).status_code == 422, body


# ---------------------------------------------------------------- escalate

def test_manager_escalates_to_the_resolver_department_managers(intervene, sc, sent):
    r = intervene(HANA, "initiative_s4_c", {"action": "escalate", "blocker_id": sc["blocker_s4_5_c"], "note": "Please"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["recipient_user_ids"] == [sc[LENA]] and body["recipients"] == "managers"
    assert body["actor_label"] == "Training manager"
    assert sent.calls == [([sc[LENA]], "blocker_escalated",
                           {"intervention_id": body["id"], "blocker_id": sc["blocker_s4_5_c"]})]


def test_escalation_permissions(intervene, sc):
    b = sc["blocker_s4_5_c"]
    # Integration resolves this blocker: escalating it to itself is refused.
    assert intervene(LENA, "initiative_s4_c", {"action": "escalate", "blocker_id": b, "note": "x"}).status_code == 403
    # Warehouse Operations is not involved in S4.
    assert intervene(TOMAS, "initiative_s4_c", {"action": "escalate", "blocker_id": b, "note": "x"}).status_code == 403
    # HR and the owner may.
    assert intervene(HR, "initiative_s4_c", {"action": "escalate", "blocker_id": b, "note": "x"}).status_code == 201
    r = intervene(KOFI, "initiative_s4_c", {"action": "escalate", "blocker_id": b, "note": "x"})
    assert r.status_code == 201 and r.json()["actor_label"] == "Owner"


def test_one_escalation_per_blocker_per_person(intervene, sc, db):
    b = sc["blocker_s3_3_c"]
    # Seeded: Tomas already escalated the S3 blocker.
    r = intervene(TOMAS, "initiative_s3_c", {"action": "escalate", "blocker_id": b, "note": "again"})
    assert r.status_code == 409 and "already escalated" in r.json()["detail"]
    # Someone else may still escalate it, once.
    assert intervene(HR, "initiative_s3_c", {"action": "escalate", "blocker_id": b, "note": "HR too"}).status_code == 201
    assert intervene(HR, "initiative_s3_c", {"action": "escalate", "blocker_id": b, "note": "HR again"}).status_code == 409
    # A note is not an escalation.
    assert intervene(TOMAS, "initiative_s3_c", {"action": "note", "blocker_id": b, "note": "a note"}).status_code == 201
    assert count_interventions(db, blocker_id=b, action="escalate") == 2


def test_escalation_with_no_other_manager_is_recorded_without_recipients(intervene, sc, call_c, sent):
    # Lena owns S2 and is the only Integration manager: as owner she escalates a
    # blocker that Integration resolves, so nobody else can be named.
    task = sc["task_s2_2_c"]
    r = call_c(VIKRAM, "POST", f"/tasks/{task}/blockers",
               {"resolver_department_id": sc["dept_integration_c"], "description": "Sandbox down"})
    assert r.status_code == 201, r.text
    r = intervene(LENA, "initiative_s2_c", {"action": "escalate", "blocker_id": r.json()["id"], "note": "Escalating"})
    assert r.status_code == 201, r.text
    assert r.json()["recipient_user_ids"] == [] and r.json()["recipients"] == "none"
    assert r.json()["actor_label"] == "Owner"
    assert sent.calls == []  # the notifier is not called at all


def test_escalation_when_the_resolver_department_has_no_manager(intervene, sc, db, sent):
    db.execute(text("UPDATE users SET role = 'employee' WHERE id = :id"), {"id": sc[LENA]})
    db.commit()
    r = intervene(HR, "initiative_s4_c", {"action": "escalate", "blocker_id": sc["blocker_s4_5_c"], "note": "x"})
    assert r.status_code == 201, r.text
    assert r.json()["recipients"] == "none" and sent.calls == []


def test_notifier_failure_after_commit_keeps_201_and_the_record(intervene, sc, db, caplog):
    previous = notifier.set_notifier(Recorder(fail=True))
    try:
        r = intervene(HANA, "initiative_s4_c", {"action": "escalate", "blocker_id": sc["blocker_s4_5_c"], "note": "x"})
    finally:
        notifier.set_notifier(previous)
    assert r.status_code == 201, r.text
    assert r.json()["recipients"] == "managers"  # recorded recipients, not a delivery claim
    assert "delivered" not in r.text and "notified" not in r.text
    assert count_interventions(db, id=r.json()["id"]) == 1
    assert any("notifier failed" in rec.getMessage() for rec in caplog.records)


def test_log_notifier_writes_one_info_line_with_ids_only(intervene, sc, caplog):
    # The default notifier is used here (no `sent` fixture). Its logger shows INFO
    # on its own, so the line is not dropped under uvicorn's WARNING root logger.
    log = notifier.log
    assert log.isEnabledFor(20) and any(h.level <= 20 for h in log.handlers)
    with caplog.at_level("INFO", logger="peopleflow.notifier"):
        r = intervene(HANA, "initiative_s4_c",
                      {"action": "escalate", "blocker_id": sc["blocker_s4_5_c"], "note": "Private escalation text"})
    assert r.status_code == 201, r.text
    lines = [rec.getMessage() for rec in caplog.records if rec.name == "peopleflow.notifier"]
    assert len(lines) == 1
    payload = json.loads(lines[0].removeprefix("notification "))
    assert payload == {
        "kind": "blocker_escalated", "recipient_user_ids": [sc[LENA]], "delivered": False,
        "records": {"intervention_id": r.json()["id"], "blocker_id": sc["blocker_s4_5_c"]},
    }
    assert "Private escalation text" not in lines[0] and "@" not in lines[0] and "Hana" not in lines[0]


def test_refused_or_rolled_back_actions_notify_nobody(intervene, sc, sent, monkeypatch):
    b = sc["blocker_s3_3_c"]
    assert intervene(TOMAS, "initiative_s3_c", {"action": "escalate", "blocker_id": b, "note": "x"}).status_code == 409

    # A failure after the row was inserted rolls the whole transaction back.
    def boom(*args, **kwargs):
        raise RuntimeError("failure after insert")

    monkeypatch.setattr(interventions, "_initiative_views", boom)
    with pytest.raises(RuntimeError):
        intervene(HANA, "initiative_s4_c", {"action": "escalate", "blocker_id": sc["blocker_s4_5_c"], "note": "x"})
    assert sent.calls == []
    with SessionLocal() as s:
        assert s.execute(select(func.count()).select_from(Intervention)
                         .where(Intervention.actor_id == sc[HANA])).scalar_one() == 0


def test_idempotent_replay_records_and_notifies_once(intervene, sc, sent, db):
    key = uuid.uuid4().hex
    body = {"action": "escalate", "blocker_id": sc["blocker_s4_5_c"], "note": "Once"}
    first = intervene(HANA, "initiative_s4_c", body, key=key)
    second = intervene(HANA, "initiative_s4_c", body, key=key)
    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert len(sent.calls) == 1
    assert count_interventions(db, actor_id=sc[HANA]) == 1
    changed = intervene(HANA, "initiative_s4_c", {**body, "note": "Changed"}, key=key)
    assert changed.status_code == 422


# ---------------------------------------------------------------- concurrency

def _post_in_thread(sc, user_key, initiative_key, body, barrier, results, lock):
    with TestClient(fastapi_app) as c:
        headers = {"Authorization": f"Bearer {create_token(sc[user_key], sc['org_c'])}",
                   "Idempotency-Key": uuid.uuid4().hex}
        if barrier is not None:
            barrier.wait()
        r = c.post(f"/api/v1/initiatives/{sc[initiative_key]}/interventions", json=body, headers=headers)
        with lock:
            results.append(r)


def test_two_simultaneous_escalations_by_one_person(sc, db):
    barrier, lock, results = threading.Barrier(2), threading.Lock(), []
    body = {"action": "escalate", "blocker_id": sc["blocker_s4_5_c"], "note": "race"}
    threads = [threading.Thread(target=_post_in_thread, args=(sc, HANA, "initiative_s4_c", body, barrier, results, lock))
               for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(r.status_code for r in results) == [201, 409]
    assert count_interventions(db, actor_id=sc[HANA], action="escalate") == 1


def test_escalation_waits_for_a_resolution_in_progress_and_then_refuses(sc):
    """A resolution holding V1's task lock commits first: the escalation, queued on
    the same lock, must recheck and refuse. Never an escalation on a resolved blocker."""
    blocker_id = sc["blocker_s4_5_c"]
    lock, results = threading.Lock(), []
    with SessionLocal() as resolving:
        task_id = resolving.execute(select(Blocker.task_id).where(Blocker.id == blocker_id)).scalar_one()
        resolving.execute(select(Task.id).where(Task.id == task_id).with_for_update())
        resolving.execute(text("UPDATE blockers SET resolved_at = now(), resolution_note = 'done' WHERE id = :id"),
                          {"id": blocker_id})
        body = {"action": "escalate", "blocker_id": blocker_id, "note": "late"}
        thread = threading.Thread(target=_post_in_thread,
                                  args=(sc, HANA, "initiative_s4_c", body, None, results, lock))
        thread.start()
        time.sleep(1.0)  # the escalation is now queued behind the task lock
        assert not results
        resolving.commit()
    thread.join()
    assert results[0].status_code == 409 and "resolved" in results[0].json()["detail"]


# ---------------------------------------------------------------- records

def test_interventions_are_append_only(sc, db):
    for statement in ("UPDATE interventions SET note = 'changed'", "DELETE FROM interventions"):
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text(statement))
        db.rollback()


@pytest.mark.parametrize("values", [
    {"action": "escalate", "handoff_id": "handoff_s1_2_3_c", "note": "x"},
    {"action": "edit_handoff", "blocker_id": "blocker_s4_5_c", "note": "x",
     "previous_criteria": "c", "previous_due_date": date(2027, 1, 1)},
    {"action": "edit_handoff", "handoff_id": "handoff_s1_2_3_c", "previous_criteria": "c"},
    {"action": "note", "handoff_id": "handoff_s1_2_3_c", "note": "x", "previous_criteria": "c"},
    {"action": "note", "handoff_id": "handoff_s1_2_3_c", "note": "  "},
    {"action": "ignore", "handoff_id": "handoff_s1_2_3_c", "note": "x"},
])
def test_database_rejects_malformed_interventions(sc, db, values):
    resolved = {k: (sc[v] if k in ("handoff_id", "blocker_id") else v) for k, v in values.items()}
    initiative = "initiative_s1_c" if "handoff_id" in values else "initiative_s4_c"
    db.add(Intervention(org_id=sc["org_c"], initiative_id=sc[initiative], actor_id=sc[HR],
                        actor_role="hr", **resolved))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_role_and_department_snapshot_does_not_follow_the_user(intervene, sc, db, call_c):
    r = intervene(HANA, "initiative_s4_c", {"action": "note", "blocker_id": sc["blocker_s4_5_c"], "note": "x"})
    assert r.status_code == 201
    db.execute(text("UPDATE users SET role = 'employee', department_id = :d WHERE id = :id"),
               {"d": sc["dept_integration_c"], "id": sc[HANA]})
    db.commit()
    hr_view = call_c(HR, "GET", "/portfolio").json()["interventions"]
    mine = next(i for i in hr_view if i["id"] == r.json()["id"])
    assert mine["actor_label"] == "Training manager"
    db.expire_all()
    row = db.execute(select(Intervention).where(Intervention.id == r.json()["id"])).scalar_one()
    assert (row.actor_role, row.actor_department_id) == ("manager", sc["dept_training_c"])


# ---------------------------------------------------------------- outcomes

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)


def _blocker(resolved_at):
    return BlockerOut(id=1, task=BlockerTaskRef(id=1, title="t", status="blocked"),
                      initiative=InitiativeRef(id=1, title="i"), raised_by=PersonRef(id=1, name="p"),
                      resolver_department=DepartmentRef(id=1, name="d"), description="x",
                      created_at=T0 - timedelta(days=5), resolved_at=resolved_at, resolution_note=None)


def _handoff(accept_at, due, status):
    events = [HandoffEventOut(id=1, action="submit", reason=None, actor=PersonRef(id=1, name="p"),
                              created_at=T0 - timedelta(days=3))]
    if accept_at is not None:
        events.append(HandoffEventOut(id=2, action="accept", reason=None, actor=PersonRef(id=2, name="q"),
                                      created_at=accept_at))
    ref = TaskRef(id=1, title="t", status="in_progress", due_date=due)
    return HandoffOut(id=1, status=status, criteria="c", due_date=due, initiative=InitiativeRef(id=1, title="i"),
                      giver=PersonRef(id=1, name="p"), receiver=PersonRef(id=2, name="q"),
                      giver_task=ref, receiver_task=ref, events=events)


def test_outcomes_use_recorded_transition_timestamps():
    today = date(2026, 12, 10)
    now = T0 + timedelta(days=4, hours=23)
    out = interventions.compute_outcome(T0, _blocker(None), None, now, today)
    assert (out.status, out.days) == ("open", 4)
    out = interventions.compute_outcome(T0, _blocker(T0 + timedelta(days=2, hours=1)), None, now, today)
    assert (out.status, out.days) == ("resolved", 2)
    out = interventions.compute_outcome(T0, _blocker(T0 + timedelta(hours=5)), None, now, today)
    assert (out.status, out.days) == ("resolved", 0)  # "less than a day"
    out = interventions.compute_outcome(T0, None, _handoff(None, date(2026, 12, 9), "returned"), now, today)
    assert (out.status, out.days, out.overdue) == ("unaccepted", 4, True)
    out = interventions.compute_outcome(T0, None, _handoff(None, date(2026, 12, 12), "returned"), now, today)
    assert out.overdue is False


def test_several_interventions_on_one_handoff_measure_to_the_same_first_acceptance():
    accept_at = T0 + timedelta(days=6)
    handoff = _handoff(accept_at, date(2026, 12, 20), "accepted")
    first = interventions.compute_outcome(T0, None, handoff, T0 + timedelta(days=30), date(2026, 12, 31))
    later = interventions.compute_outcome(T0 + timedelta(days=4), None, handoff, T0 + timedelta(days=30),
                                          date(2026, 12, 31))
    assert (first.status, first.days) == ("accepted", 6)
    assert (later.status, later.days) == ("accepted", 2)


def test_outcome_follows_the_blocker_after_resolution(intervene, sc, call_c):
    r = intervene(HANA, "initiative_s4_c", {"action": "escalate", "blocker_id": sc["blocker_s4_5_c"], "note": "x"})
    assert r.json()["outcome"]["status"] == "open"
    r = call_c(LENA, "PATCH", f"/blockers/{sc['blocker_s4_5_c']}", {"action": "resolve", "resolution_note": "Fixed"})
    assert r.status_code == 200, r.text
    detail = call_c(HR, "GET", f"/initiatives/{sc['initiative_s4_c']}").json()
    assert [i["outcome"]["status"] for i in detail["interventions"]] == ["resolved"]


def test_seeded_interventions_show_their_outcomes(call_c, sc):
    view = {i["id"]: i for i in call_c(HR, "GET", "/portfolio").json()["interventions"]}
    note = view[sc["intervention_s1_note_c"]]
    assert note["outcome"]["status"] == "unaccepted" and note["outcome"]["days"] == 1
    escalation = view[sc["intervention_s3_escalation_c"]]
    assert escalation["outcome"] == {"status": "open", "days": 2, "overdue": None}
    assert escalation["actor_label"] == "Warehouse Operations manager"
    assert escalation["target"]["resolver_department"]["name"] == "Integration"


# ---------------------------------------------------------------- visibility

def test_initiative_page_visibility(call_c, sc):
    s1 = f"/initiatives/{sc['initiative_s1_c']}"
    for user in (HR, KOFI):
        [item] = call_c(user, "GET", s1).json()["interventions"]
        assert item["detail"] == "full" and item["note"] == SEEDED_NOTE and item["actor"]["name"] == "Riley Shah"
    participant = call_c(ISHITA, "GET", s1)
    assert participant.status_code == 200
    [item] = participant.json()["interventions"]
    assert item["detail"] == "limited"
    assert set(item) == {"detail", "id", "action", "handoff_id", "blocker_id", "created_at", "outcome"}
    assert SEEDED_NOTE not in participant.text
    # Riley Shah is also the initiative's sponsor (V1 data), so check the interventions part only.
    assert "Riley Shah" not in json.dumps(participant.json()["interventions"])


def test_portfolio_visibility(call_c, sc):
    hr = call_c(HR, "GET", "/portfolio").json()["interventions"]
    assert {i["id"] for i in hr} == {sc["intervention_s1_note_c"], sc["intervention_s3_escalation_c"]}
    assert all("note" in i and "actor" in i for i in hr)

    lena = call_c(LENA, "GET", "/portfolio")
    items = lena.json()["interventions"]
    assert {i["id"] for i in items} == {sc["intervention_s1_note_c"], sc["intervention_s3_escalation_c"]}
    assert all(i["detail"] == "other" and "note" not in i for i in items)
    assert {i["actor_label"] for i in items} == {"HR", "Warehouse Operations manager"}
    for hidden in (SEEDED_NOTE, SEEDED_ESCALATION, "Riley Shah", "Tomas Silva", "Test on live orders"):
        assert hidden not in lena.text
    note = next(i for i in items if i["id"] == sc["intervention_s1_note_c"])
    assert note["target"]["your_task"]["title"] == "Connect shipping and ERP integrations"
    escalation = next(i for i in items if i["id"] == sc["intervention_s3_escalation_c"])
    assert escalation["target"]["your_task"] is None

    [own] = call_c(TOMAS, "GET", "/portfolio").json()["interventions"]
    assert own["detail"] == "own" and own["note"] == SEEDED_ESCALATION
    assert own["target"]["your_task"]["title"] == "Test on live orders"

    assert call_c(HANA, "GET", "/portfolio").json()["interventions"] == []
    assert call_c(NADIA, "GET", "/portfolio").json()["interventions"] == []
    assert call_c(VIKRAM, "GET", "/portfolio").status_code == 403


MANAGERS = (KOFI, LENA, TOMAS, HANA, NADIA)


def _open_targets(db, org_id):
    """Every open blocker and unaccepted handoff in Organization C's active
    initiatives: (kind, id) -> (initiative id, owner id, involved department ids)."""
    db.expire_all()
    targets = {}
    for row in db.execute(text("""
        SELECT b.id, t.initiative_id, i.owner_id, t.department_id, b.resolver_department_id
        FROM blockers b JOIN tasks t ON t.id = b.task_id JOIN initiatives i ON i.id = t.initiative_id
        WHERE b.org_id = :org AND b.resolved_at IS NULL AND i.status = 'active'"""), {"org": org_id}):
        targets[("blocker", row[0])] = (row[1], row[2], {row[3], row[4]})
    for row in db.execute(text("""
        SELECT h.id, g.initiative_id, i.owner_id, g.department_id, r.department_id
        FROM handoffs h JOIN dependencies d ON d.id = h.dependency_id
        JOIN tasks g ON g.id = d.predecessor_task_id JOIN tasks r ON r.id = d.successor_task_id
        JOIN initiatives i ON i.id = g.initiative_id
        WHERE h.org_id = :org AND h.status <> 'accepted' AND i.status = 'active'"""), {"org": org_id}):
        targets[("handoff", row[0])] = (row[1], row[2], {row[3], row[4]})
    return targets


def _manager_ids(p) -> set[tuple[str, int]]:
    got = {("blocker", x["blocker_id"]) for x in p["waiting_on_you"] + p["your_tasks_waiting"]}
    got |= {("handoff", x["handoff_id"]) for x in p["overdue_handoffs"]}
    got |= {(i["target"]["kind"], i["target"]["id"]) for i in p["interventions"]}
    return got


@pytest.mark.parametrize("manager", MANAGERS)
def test_manager_finding_ids_are_scoped_and_the_server_enforces_scope(call_c, sc, db, manager):
    targets = _open_targets(db, sc["org_c"])
    dept = db.get(User, sc[manager]).department_id
    p = call_c(manager, "GET", "/portfolio").json()
    received = _manager_ids(p)
    # Every id a manager receives belongs to an item that involves their department.
    for target in received:
        assert dept in targets[target][2], (manager, target)
    # The backend accepts a note on each of them ...
    for kind, target_id in sorted(received):
        r = call_c(manager, "POST", f"/initiatives/{targets[(kind, target_id)][0]}/interventions",
                   {"action": "note", f"{kind}_id": target_id, "note": "Scope check"})
        assert r.status_code == 201, (manager, kind, target_id, r.text)
    # ... and refuses every other open target, except in initiatives they own
    # (the owner column of the permission matrix), whatever ids the client sends.
    for (kind, target_id), (initiative_id, owner_id, depts) in sorted(targets.items()):
        if dept in depts or owner_id == sc[manager]:
            continue
        r = call_c(manager, "POST", f"/initiatives/{initiative_id}/interventions",
                   {"action": "note", f"{kind}_id": target_id, "note": "Out of scope"})
        assert r.status_code == 403, (manager, kind, target_id, r.text)


def test_completed_initiatives_drop_out_of_the_portfolio(call_c, sc):
    r = call_c(NADIA, "PATCH", f"/initiatives/{sc['initiative_s3_c']}", {"action": "complete", "outcome_note": "Done"})
    assert r.status_code == 200, r.text
    ids_left = {i["id"] for i in call_c(HR, "GET", "/portfolio").json()["interventions"]}
    assert ids_left == {sc["intervention_s1_note_c"]}


def test_other_organizations_see_nothing(call, call_c, sc, ids):
    assert call("hr_a", "GET", "/portfolio").json()["interventions"] == []
    r = call("hr_a", "POST", f"/initiatives/{sc['initiative_s1_c']}/interventions",
             {"action": "note", "handoff_id": sc["handoff_s1_2_3_c"], "note": "x"})
    assert r.status_code == 404


# ---------------------------------------------------------------- no effect on findings

def _findings(call_c, sc):
    portfolio = call_c(HR, "GET", "/portfolio").json()
    portfolio.pop("interventions")
    health = {k: call_c(HR, "GET", f"/initiatives/{sc[k]}").json()["health"]
              for k in ("initiative_s1_c", "initiative_s2_c", "initiative_s3_c", "initiative_s4_c", "initiative_s5_c")}
    dashboard = call_c(HR, "GET", "/dashboard/hr").json()
    return json.dumps([portfolio, health, dashboard], sort_keys=True)


def test_interventions_change_no_finding_health_or_metric(call_c, intervene, sc, db):
    with_seeded = _findings(call_c, sc)
    intervene(HANA, "initiative_s4_c", {"action": "escalate", "blocker_id": sc["blocker_s4_5_c"], "note": "x"})
    intervene(HR, "initiative_s2_c", {"action": "note", "handoff_id": sc["handoff_s2_2_3_c"], "note": "x"})
    with_more = _findings(call_c, sc)
    db.execute(text("TRUNCATE interventions"))
    db.commit()
    without = _findings(call_c, sc)
    assert with_seeded == with_more == without


# ---------------------------------------------------------------- edit_handoff (slice 2b)
#
# Targets (Organization C seed): S1 handoff 2->3 is returned (owner Kofi, giver
# Ishita, receiver Vikram, giver task in progress); S1 handoff 2->5 is a draft;
# S2 handoff 2->3 is submitted (owner Lena); S1 handoff 1->2 is accepted.

RETURNED, DRAFT, SUBMITTED, ACCEPTED = "handoff_s1_2_3_c", "handoff_s1_2_5_c", "handoff_s2_2_3_c", "handoff_s1_1_2_c"
ISHITA_GIVER, VIKRAM_RECEIVER = ISHITA, VIKRAM


def handoff_state(db, handoff_id):
    db.expire_all()
    return db.execute(text("SELECT status, criteria, due_date FROM handoffs WHERE id = :id"),
                      {"id": handoff_id}).one()


def event_count(db, handoff_id):
    return db.execute(text("SELECT count(*) FROM handoff_events WHERE handoff_id = :id"),
                      {"id": handoff_id}).scalar_one()


def edit(intervene, user, initiative_key, handoff_id, key="random", **fields):
    body = {"action": "edit_handoff", "handoff_id": handoff_id}
    body.update({k: (v.isoformat() if isinstance(v, date) else v) for k, v in fields.items()})
    return intervene(user, initiative_key, body, key=key)


def test_owner_edits_criteria_only_and_both_previous_values_are_stored(intervene, sc, db):
    h = sc[RETURNED]
    before, events = handoff_state(db, h), event_count(db, h)
    r = edit(intervene, KOFI, "initiative_s1_c", h, criteria="  Configuration checklist signed off.  ")
    assert r.status_code == 201, r.text
    body = r.json()
    assert (body["action"], body["actor_label"], body["note"]) == ("edit_handoff", "Owner", None)
    assert body["previous_criteria"] == before.criteria
    assert body["previous_due_date"] == before.due_date.isoformat()  # unchanged field, stored anyway
    after = handoff_state(db, h)
    assert (after.status, after.criteria, after.due_date) == ("returned", "Configuration checklist signed off.",
                                                              before.due_date)
    assert event_count(db, h) == events  # handoff_events is untouched


def test_owner_edits_the_due_date_of_a_draft_with_a_note(intervene, sc, db):
    h = sc[DRAFT]
    before = handoff_state(db, h)
    new_due = date.today() + timedelta(days=10)
    r = edit(intervene, KOFI, "initiative_s1_c", h, due_date=new_due, note="Training starts later.")
    assert r.status_code == 201, r.text
    assert (r.json()["previous_criteria"], r.json()["previous_due_date"]) == (before.criteria,
                                                                             before.due_date.isoformat())
    assert r.json()["note"] == "Training starts later."
    after = handoff_state(db, h)
    assert (after.status, after.criteria, after.due_date) == ("draft", before.criteria, new_due)
    # Today is allowed; the past is not (below).
    assert edit(intervene, KOFI, "initiative_s1_c", h, due_date=date.today()).status_code == 201


def test_only_the_initiative_owner_may_edit(intervene, sc, db):
    h = sc[RETURNED]
    for user in (HR, LENA, ISHITA_GIVER, VIKRAM_RECEIVER, TOMAS):
        r = edit(intervene, user, "initiative_s1_c", h, criteria="Changed by someone else")
        assert r.status_code == 403, (user, r.text)
    assert handoff_state(db, h).criteria != "Changed by someone else"
    assert count_interventions(db, action="edit_handoff") == 0
    assert edit(intervene, KOFI, "initiative_s1_c", h, criteria="Owner's change").status_code == 201


def test_an_hr_user_who_owns_the_initiative_may_edit_and_is_recorded_as_hr(intervene, sc, db):
    """Decided by the user on 2026-12-23 (B5): ownership grants the edit whatever
    the account role; the role snapshot keeps the HR > owner > manager priority."""
    db.execute(text("UPDATE initiatives SET owner_id = :hr WHERE id = :id"),
               {"hr": sc[HR], "id": sc["initiative_s1_c"]})
    db.commit()
    r = edit(intervene, HR, "initiative_s1_c", sc[RETURNED], criteria="HR owner's change")
    assert r.status_code == 201, r.text
    assert r.json()["actor_label"] == "HR"
    db.expire_all()
    assert db.get(Intervention, r.json()["id"]).actor_role == "hr"
    # Being HR alone does not grant the edit.
    assert edit(intervene, HR, "initiative_s4_c", sc["handoff_s4_3_4_c"], criteria="x").status_code == 403


@pytest.mark.parametrize("target, owner, initiative_key, word", [
    (SUBMITTED, LENA, "initiative_s2_c", "submitted"),
    (ACCEPTED, KOFI, "initiative_s1_c", "accepted"),
])
def test_edit_refused_unless_draft_or_returned(intervene, sc, db, target, owner, initiative_key, word):
    h = sc[target]
    before, events = handoff_state(db, h), event_count(db, h)
    r = edit(intervene, owner, initiative_key, h, criteria="Too late", due_date=date.today() + timedelta(days=5))
    assert r.status_code == 409 and word in r.json()["detail"], r.text
    assert handoff_state(db, h) == before and event_count(db, h) == events
    assert count_interventions(db, handoff_id=h) == 0


def test_edit_refused_on_a_completed_initiative(intervene, sc, call_c, db):
    r = call_c(NADIA, "PATCH", f"/initiatives/{sc['initiative_s3_c']}", {"action": "complete", "outcome_note": "Done"})
    assert r.status_code == 200, r.text
    h = sc["handoff_s3_3_4_c"]
    before = handoff_state(db, h)
    r = edit(intervene, NADIA, "initiative_s3_c", h, criteria="After completion")
    assert r.status_code == 409, r.text
    assert handoff_state(db, h) == before


def test_edit_validation_gives_422_and_changes_nothing(intervene, sc, db):
    h = sc[RETURNED]
    before = handoff_state(db, h)
    cases = [
        {},                                                  # nothing to change
        {"criteria": "   "},                                 # empty criteria
        {"due_date": date.today() - timedelta(days=1)},      # past due date
        {"criteria": before.criteria},                       # same value
        {"criteria": before.criteria, "due_date": before.due_date},
        {"due_date": "not-a-date"},
        {"criteria": "x" * 2001},
    ]
    for fields in cases:
        r = edit(intervene, KOFI, "initiative_s1_c", h, **fields)
        assert r.status_code == 422, (fields, r.text)
    # Invalid action-target combinations.
    for body in (
        {"action": "edit_handoff", "blocker_id": sc["blocker_s4_5_c"], "criteria": "x"},
        {"action": "note", "handoff_id": h, "note": "x", "criteria": "x"},
        {"action": "note", "handoff_id": h, "note": "x", "due_date": date.today().isoformat()},
    ):
        assert intervene(KOFI, "initiative_s1_c", body).status_code == 422, body
    assert handoff_state(db, h) == before
    assert count_interventions(db, action="edit_handoff") == 0


def test_edit_missing_foreign_and_other_initiative_handoffs_give_the_same_404(intervene, sc, ids):
    responses = [
        edit(intervene, KOFI, "initiative_s1_c", 10**12, criteria="x"),
        edit(intervene, KOFI, "initiative_s1_c", ids["handoff_sales_presales"], criteria="x"),
        edit(intervene, KOFI, "initiative_s1_c", sc["handoff_s2_3_4_c"], criteria="x"),  # S2's draft, not S1's
    ]
    assert {r.status_code for r in responses} == {404}
    assert len({r.text for r in responses}) == 1


def test_edit_replay_and_reused_key(intervene, sc, db):
    h, key = sc[RETURNED], uuid.uuid4().hex
    first = edit(intervene, KOFI, "initiative_s1_c", h, key=key, criteria="Once")
    second = edit(intervene, KOFI, "initiative_s1_c", h, key=key, criteria="Once")
    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert count_interventions(db, handoff_id=h, action="edit_handoff") == 1
    other = edit(intervene, KOFI, "initiative_s1_c", h, key=key, criteria="A different body")
    assert other.status_code == 422
    assert handoff_state(db, h).criteria == "Once"


def test_edit_waits_for_a_submit_in_progress_and_then_refuses(sc, db):
    """The giver's resubmit holds V1's giver-task lock and commits first: the edit,
    queued on the same lock, finds the handoff submitted and changes nothing."""
    h = sc[RETURNED]
    before = handoff_state(db, h)
    lock, results = threading.Lock(), []
    with SessionLocal() as submitting:
        giver_task = submitting.execute(text(
            "SELECT d.predecessor_task_id FROM handoffs h JOIN dependencies d ON d.id = h.dependency_id "
            "WHERE h.id = :id"), {"id": h}).scalar_one()
        submitting.execute(select(Task.id).where(Task.id == giver_task).with_for_update())
        submitting.execute(text("UPDATE handoffs SET status = 'submitted' WHERE id = :id"), {"id": h})
        body = {"action": "edit_handoff", "handoff_id": h, "criteria": "Late edit"}
        thread = threading.Thread(target=_post_in_thread,
                                  args=(sc, KOFI, "initiative_s1_c", body, None, results, lock))
        thread.start()
        time.sleep(1.0)  # the edit is now queued behind the giver-task lock
        assert not results
        submitting.commit()
    thread.join()
    assert results[0].status_code == 409 and "submitted" in results[0].json()["detail"]
    after = handoff_state(db, h)
    assert (after.status, after.criteria) == ("submitted", before.criteria)
    assert count_interventions(db, action="edit_handoff") == 0


def _submit_in_thread(sc, handoff_id, barrier, results, lock):
    with TestClient(fastapi_app) as c:
        headers = {"Authorization": f"Bearer {create_token(sc[ISHITA_GIVER], sc['org_c'])}",
                   "Idempotency-Key": uuid.uuid4().hex}
        barrier.wait()
        r = c.post(f"/api/v1/handoffs/{handoff_id}/events", json={"action": "submit"}, headers=headers)
        with lock:
            results.append(("submit", r))


def test_simultaneous_edit_and_submit_never_edit_a_submitted_handoff(sc, db):
    """B5 (decided 2026-12-23): the two serialise on the giver-task lock and the
    conditional update. Submit first: the edit gets 409 and records nothing.
    Edit first: it succeeds and the submit may then succeed on the edited
    handoff (V1 unchanged). No edit modifies a submitted handoff; no successful
    edit is lost."""
    h = sc[RETURNED]
    before = handoff_state(db, h)
    barrier, lock, results = threading.Barrier(2), threading.Lock(), []
    body = {"action": "edit_handoff", "handoff_id": h, "criteria": "Raced edit"}
    edit_results: list = []
    threads = [
        threading.Thread(target=_submit_in_thread, args=(sc, h, barrier, results, lock)),
        threading.Thread(target=_post_in_thread, args=(sc, KOFI, "initiative_s1_c", body, barrier, edit_results, lock)),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    [(_, submit)] = results
    [edited] = edit_results
    assert submit.status_code == 201, submit.text  # V1's submit is unchanged
    after = handoff_state(db, h)
    assert after.status == "submitted"
    if edited.status_code == 201:
        assert after.criteria == "Raced edit"
        assert edited.json()["previous_criteria"] == before.criteria
    else:
        assert edited.status_code == 409 and after.criteria == before.criteria
        assert count_interventions(db, action="edit_handoff") == 0


def test_several_interventions_on_one_handoff_keep_their_own_snapshots(intervene, sc, call_c, db):
    h = sc[RETURNED]
    original = handoff_state(db, h)
    first = edit(intervene, KOFI, "initiative_s1_c", h, criteria="First change").json()
    second = edit(intervene, KOFI, "initiative_s1_c", h, criteria="Second change",
                  due_date=date.today() + timedelta(days=7)).json()
    assert first["previous_criteria"] == original.criteria
    assert second["previous_criteria"] == "First change"
    assert second["previous_due_date"] == original.due_date.isoformat()
    # The giver resubmits and the receiver accepts: every intervention on the
    # handoff measures to that same first acceptance.
    assert call_c(ISHITA_GIVER, "POST", f"/handoffs/{h}/events", {"action": "submit"}).status_code == 201
    assert call_c(VIKRAM_RECEIVER, "POST", f"/handoffs/{h}/events", {"action": "accept"}).status_code == 201
    detail = call_c(KOFI, "GET", f"/initiatives/{sc['initiative_s1_c']}").json()
    on_handoff = {i["id"]: i for i in detail["interventions"] if i["handoff_id"] == h}
    assert set(on_handoff) == {sc["intervention_s1_note_c"], first["id"], second["id"]}
    assert {i["outcome"]["status"] for i in on_handoff.values()} == {"accepted"}
    assert on_handoff[sc["intervention_s1_note_c"]]["outcome"]["days"] == 1  # seeded a day earlier
    assert on_handoff[first["id"]]["outcome"]["days"] == on_handoff[second["id"]]["outcome"]["days"] == 0
    # Snapshots are never rewritten by a later edit.
    assert on_handoff[first["id"]]["previous_criteria"] == original.criteria
    assert on_handoff[second["id"]]["previous_criteria"] == "First change"


def test_an_edited_due_date_changes_current_overdue_status_not_earlier_snapshots(intervene, sc, call_c, db):
    h = sc[DRAFT]
    yesterday = date.today() - timedelta(days=1)
    db.execute(text("UPDATE handoffs SET due_date = :d WHERE id = :id"), {"d": yesterday, "id": h})
    db.commit()
    note = intervene(HR, "initiative_s1_c", {"action": "note", "handoff_id": h, "note": "Overdue"}).json()
    assert note["outcome"] == {"status": "unaccepted", "days": 0, "overdue": True}
    assert h in [x["handoff_id"] for x in call_c(HR, "GET", "/portfolio").json()["overdue_handoffs"]]
    moved = edit(intervene, KOFI, "initiative_s1_c", h, due_date=date.today() + timedelta(days=3)).json()
    assert moved["previous_due_date"] == yesterday.isoformat()
    detail = call_c(HR, "GET", f"/initiatives/{sc['initiative_s1_c']}").json()
    views = {i["id"]: i for i in detail["interventions"]}
    assert views[note["id"]]["outcome"]["overdue"] is False  # current status follows the edit
    assert views[moved["id"]]["previous_due_date"] == yesterday.isoformat()  # snapshot kept
    # The finding goes because the record changed, not because of the intervention.
    assert h not in [x["handoff_id"] for x in call_c(HR, "GET", "/portfolio").json()["overdue_handoffs"]]


def test_edit_previous_values_are_hidden_from_participants_and_other_managers(intervene, sc, call_c, db):
    h = sc[RETURNED]
    # A first edit makes the previous value unique (the template's criteria also
    # appear, legitimately, in Planned links).
    old = "Interim criteria only the owner should see again"
    assert edit(intervene, KOFI, "initiative_s1_c", h, criteria=old).status_code == 201
    edit(intervene, KOFI, "initiative_s1_c", h, criteria="Checklist agreed", note="Owner's private reason")
    # Participant (Vikram, receiver): action, target, date and outcome only.
    r = call_c(VIKRAM_RECEIVER, "GET", f"/initiatives/{sc['initiative_s1_c']}")
    mine = [i for i in r.json()["interventions"] if i["action"] == "edit_handoff"]
    assert len(mine) == 2 and all(i["detail"] == "limited" for i in mine)
    text_ = json.dumps(r.json()["interventions"])
    for hidden in (old, "Owner's private reason", "previous_criteria", "previous_due_date", "Kofi"):
        assert hidden not in text_
    assert old not in r.text  # the old criteria appear nowhere on the page
    # Integration manager in the Portfolio: someone else's edit, role only.
    p = call_c(LENA, "GET", "/portfolio")
    views = [i for i in p.json()["interventions"] if i["action"] == "edit_handoff"]
    assert len(views) == 2 and all(v["detail"] == "other" and v["actor_label"] == "Owner" for v in views)
    assert old not in p.text and "Owner's private reason" not in p.text
    # The owner sees their own edit in full.
    p = call_c(KOFI, "GET", "/portfolio").json()
    own = [i for i in p["interventions"] if i["action"] == "edit_handoff"]
    assert all(i["detail"] == "own" for i in own)
    assert sorted(i["previous_criteria"] for i in own)[0] == old


def _without(obj, key):
    if isinstance(obj, dict):
        return {k: _without(v, key) for k, v in obj.items() if k != key}
    if isinstance(obj, list):
        return [_without(v, key) for v in obj]
    return obj


def test_a_criteria_edit_changes_no_finding_health_or_metric(intervene, sc, call_c):
    """Only the handoff's own criteria text changes (the dashboard lists handoffs
    with their current criteria); every finding, health status and figure stays."""
    before = _without(json.loads(_findings(call_c, sc)), "criteria")
    r = edit(intervene, KOFI, "initiative_s1_c", sc[RETURNED], criteria="Only the wording changes")
    assert r.status_code == 201, r.text
    assert _without(json.loads(_findings(call_c, sc)), "criteria") == before
