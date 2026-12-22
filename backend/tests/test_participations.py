"""Milestone 3: nominations and the participation state machine.

nominated -> accepted -> completed, or nominated -> declined -> nominated.
"""

import threading

import pytest
from sqlalchemy import select

from app.models import Participation, User
from tests.helpers import OWNER

INITIATIVE = "initiative_a"


@pytest.fixture
def new_report(db, ids):
    """A new Sales employee reporting to the Sales manager, with no participation."""
    user = User(org_id=ids["org_a"], name="Nina Reed", email="nina@org-a.example", password_hash="x",
                role="employee", department_id=ids["dept_sales"], manager_id=ids["sales_manager"])
    db.add(user)
    db.commit()
    ids["new_report"] = user.id
    return "new_report"


def nominate(call, ids, actor, nominee, *, initiative=INITIATIVE, role_title="Reviewer", hours=2, key="random"):
    body = {"user_id": ids[nominee] if isinstance(nominee, str) else nominee,
            "role_title": role_title, "hours_per_week": hours}
    return call(actor, "POST", f"/initiatives/{ids[initiative]}/participations", body, key=key)


def act(call, actor, participation_id, action, **extra):
    return call(actor, "PATCH", f"/participations/{participation_id}", {"action": action, **extra})


def seeded_participation(db, ids, user_key):
    return db.execute(
        select(Participation.id).where(
            Participation.initiative_id == ids[INITIATIVE], Participation.user_id == ids[user_key]
        )
    ).scalar_one()


def status_of(db, participation_id):
    return db.execute(select(Participation.status).where(Participation.id == participation_id)).scalar_one()


def nominated(call, ids, nominee, actor="hr_a"):
    r = nominate(call, ids, actor, nominee)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def declined(call, ids, nominee):
    pid = nominated(call, ids, nominee)
    assert act(call, nominee, pid, "decline", decline_reason="No capacity this quarter").status_code == 200
    return pid


def complete_initiative(call, ids):
    r = call(OWNER, "PATCH", f"/initiatives/{ids[INITIATIVE]}", {"action": "complete", "outcome_note": "Done"})
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------- nominate

def test_hr_nominates(call, ids):
    r = nominate(call, ids, "hr_a", "product_manager", role_title="  Advisor ", hours=1.5)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "nominated"
    assert body["user"]["id"] == ids["product_manager"]
    assert body["role_title"] == "Advisor"
    assert body["hours_per_week"] == 1.5
    assert body["initiative"]["id"] == ids[INITIATIVE]
    assert body["decline_reason"] is None


def test_owner_nominates(call, ids):
    assert nominate(call, ids, OWNER, "product_manager").status_code == 201


def test_manager_nominates_own_direct_report(call, ids, new_report):
    assert nominate(call, ids, "sales_manager", new_report).status_code == 201


def test_manager_cannot_nominate_someone_elses_report(call, ids, new_report):
    assert nominate(call, ids, "product_manager", new_report).status_code == 403


def test_employee_and_participant_cannot_nominate(call, ids):
    # product_employee is a participant but not the owner, HR or a manager.
    assert nominate(call, ids, "product_employee", "product_manager").status_code == 403


def test_duplicate_nomination_is_409(call, ids):
    assert nominate(call, ids, "hr_a", "sales_employee").status_code == 409  # already accepted
    nominated(call, ids, "product_manager")
    assert nominate(call, ids, OWNER, "product_manager").status_code == 409


def test_declined_nominee_cannot_be_nominated_again_only_reopened(call, ids):
    declined(call, ids, "product_manager")
    assert nominate(call, ids, "hr_a", "product_manager").status_code == 409


def test_nominate_validation(call, ids):
    assert nominate(call, ids, "hr_a", "product_manager", hours=0).status_code == 422
    assert nominate(call, ids, "hr_a", "product_manager", role_title="   ").status_code == 422
    assert nominate(call, ids, "hr_a", 999999).status_code == 422


def test_nominate_cross_org(call, ids):
    # Org B HR cannot nominate into Org A's initiative ...
    assert nominate(call, ids, "hr_b", "hr_b").status_code == 404
    # ... and Org A cannot nominate an Org B user.
    assert nominate(call, ids, "hr_a", "hr_b").status_code == 422


def test_nominate_into_completed_initiative_is_409(call, ids):
    complete_initiative(call, ids)
    assert nominate(call, ids, "hr_a", "product_manager").status_code == 409


def test_nomination_replay_returns_same_response(call, ids):
    first = nominate(call, ids, "hr_a", "product_manager", key="nom-1")
    replay = nominate(call, ids, "hr_a", "product_manager", key="nom-1")
    assert first.status_code == replay.status_code == 201
    assert first.json() == replay.json()
    assert nominate(call, ids, "hr_a", "product_manager", hours=4, key="nom-1").status_code == 422


# ---------------------------------------------------------------- accept / decline

def test_nominee_accepts_and_can_then_read_initiative(call, ids, db):
    pid = nominated(call, ids, "product_manager")
    assert call("product_manager", "GET", f"/initiatives/{ids[INITIATIVE]}").status_code == 403
    r = act(call, "product_manager", pid, "accept")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "accepted"
    assert call("product_manager", "GET", f"/initiatives/{ids[INITIATIVE]}").status_code == 200


def test_only_nominee_can_accept_or_decline(call, ids, db):
    pid = nominated(call, ids, "product_manager")
    for actor in ("hr_a", OWNER, "product_employee"):
        assert act(call, actor, pid, "accept").status_code == 403
        assert act(call, actor, pid, "decline", decline_reason="x").status_code == 403
    assert status_of(db, pid) == "nominated"


def test_accept_twice_is_409(call, ids):
    pid = nominated(call, ids, "product_manager")
    assert act(call, "product_manager", pid, "accept").status_code == 200
    assert act(call, "product_manager", pid, "accept").status_code == 409
    assert act(call, "product_manager", pid, "decline", decline_reason="Changed my mind").status_code == 409


def test_nominee_declines_with_reason(call, ids):
    pid = nominated(call, ids, "product_manager")
    r = act(call, "product_manager", pid, "decline", decline_reason="  No capacity  ")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "declined"
    assert r.json()["decline_reason"] == "No capacity"


def test_decline_requires_reason(call, ids, db):
    pid = nominated(call, ids, "product_manager")
    assert act(call, "product_manager", pid, "decline").status_code == 422
    assert act(call, "product_manager", pid, "decline", decline_reason="   ").status_code == 422
    assert status_of(db, pid) == "nominated"


def test_decline_reason_only_with_decline(call, ids):
    pid = nominated(call, ids, "product_manager")
    assert act(call, "product_manager", pid, "accept", decline_reason="x").status_code == 422


def test_accept_on_completed_initiative_is_409(call, ids):
    pid = nominated(call, ids, "product_manager")
    complete_initiative(call, ids)
    assert act(call, "product_manager", pid, "accept").status_code == 409


def test_participation_cross_org_is_404(call, ids, db):
    pid = nominated(call, ids, "product_manager")
    for action, extra in (("accept", {}), ("decline", {"decline_reason": "x"}), ("reopen", {}), ("complete", {})):
        assert act(call, "hr_b", pid, action, **extra).status_code == 404
    assert status_of(db, pid) == "nominated"


def test_simultaneous_accept_and_decline_only_one_succeeds(auth_headers, client, ids, call, db):
    pid = nominated(call, ids, "product_manager")
    barrier = threading.Barrier(2)
    results: list[int] = []
    lock = threading.Lock()

    def send(body):
        headers = auth_headers("product_manager")
        barrier.wait()
        r = client.patch(f"/api/v1/participations/{pid}", json=body, headers=headers)
        with lock:
            results.append(r.status_code)

    threads = [threading.Thread(target=send, args=({"action": "accept"},)),
               threading.Thread(target=send, args=({"action": "decline", "decline_reason": "busy"},))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [200, 409]
    assert status_of(db, pid) in ("accepted", "declined")


# ---------------------------------------------------------------- reopen

@pytest.mark.parametrize("actor", ["hr_a", OWNER])
def test_hr_or_owner_reopens_declined_nomination(call, ids, actor):
    pid = declined(call, ids, "product_manager")
    r = act(call, actor, pid, "reopen")
    assert r.status_code == 200, r.text
    assert r.json()["id"] == pid  # same row
    assert r.json()["status"] == "nominated"
    # The nominee can now accept the reopened nomination.
    assert act(call, "product_manager", pid, "accept").status_code == 200


def test_manager_reopens_own_reports_nomination(call, ids, new_report):
    pid = declined(call, ids, new_report)
    assert act(call, "sales_manager", pid, "reopen").status_code == 200


def test_reopen_refused_for_nominee_and_other_manager(call, ids, db, new_report):
    pid = declined(call, ids, new_report)
    assert act(call, new_report, pid, "reopen").status_code == 403
    assert act(call, "product_manager", pid, "reopen").status_code == 403
    assert status_of(db, pid) == "declined"


def test_reopen_requires_declined(call, ids):
    pid = nominated(call, ids, "product_manager")
    assert act(call, "hr_a", pid, "reopen").status_code == 409


def test_reopen_on_completed_initiative_is_409(call, ids):
    pid = declined(call, ids, "product_manager")
    complete_initiative(call, ids)
    assert act(call, "hr_a", pid, "reopen").status_code == 409


# ---------------------------------------------------------------- complete

def test_owner_completes_participation_with_completed_task(call, ids, db):
    pid = seeded_participation(db, ids, "sales_employee")  # Sales task is completed
    r = act(call, OWNER, pid, "complete")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "completed"
    # A completed participant still reads the initiative but can't take new tasks.
    assert call("sales_employee", "GET", f"/initiatives/{ids[INITIATIVE]}").status_code == 200
    body = {"title": "More", "department_id": ids["dept_sales"], "due_date": "2099-01-01",
            "assignee_id": ids["sales_employee"]}
    assert call(OWNER, "POST", f"/initiatives/{ids[INITIATIVE]}/tasks", body).status_code == 422


def test_complete_requires_a_completed_task(call, ids, db):
    pid = seeded_participation(db, ids, "product_employee")  # Product task is in progress
    assert act(call, OWNER, pid, "complete").status_code == 409
    assert status_of(db, pid) == "accepted"


def test_only_owner_completes_participation(call, ids, db):
    pid = seeded_participation(db, ids, "sales_employee")
    for actor in ("hr_a", "sales_employee", "sales_manager"):
        assert act(call, actor, pid, "complete").status_code == 403
    assert status_of(db, pid) == "accepted"


def test_complete_requires_accepted(call, ids, db):
    pid = seeded_participation(db, ids, "sales_employee")
    assert act(call, OWNER, pid, "complete").status_code == 200
    assert act(call, OWNER, pid, "complete").status_code == 409
    nominee = nominated(call, ids, "product_manager")
    assert act(call, OWNER, nominee, "complete").status_code == 409


def test_owner_can_complete_participation_after_initiative_completed(call, ids, db):
    complete_initiative(call, ids)
    pid = seeded_participation(db, ids, "presales_employee")
    assert act(call, OWNER, pid, "complete").status_code == 200


# ---------------------------------------------------------------- visibility

def test_owner_and_hr_see_nominations_and_declines_participants_do_not(call, ids):
    pending = nominated(call, ids, "product_manager")
    refused = declined(call, ids, "sales_manager")
    for user in ("hr_a", OWNER):
        parts = {p["id"]: p for p in call(user, "GET", f"/initiatives/{ids[INITIATIVE]}").json()["participants"]}
        assert parts[pending]["status"] == "nominated"
        assert parts[refused]["decline_reason"] == "No capacity this quarter"
    parts = call("product_employee", "GET", f"/initiatives/{ids[INITIATIVE]}").json()["participants"]
    assert {p["status"] for p in parts} == {"accepted"}
    assert len(parts) == 4


def test_my_work_lists_pending_nominations(call, ids):
    pid = nominated(call, ids, "product_manager")
    work = call("product_manager", "GET", "/me/work").json()
    assert [n["id"] for n in work["nominations"]] == [pid]
    assert work["nominations"][0]["initiative"]["title"] == "Improve customer onboarding coordination"
    assert call("product_employee", "GET", "/me/work").json()["nominations"] == []
    act(call, "product_manager", pid, "accept")
    assert call("product_manager", "GET", "/me/work").json()["nominations"] == []


def test_nominated_user_cannot_be_assigned_a_task(call, ids):
    nominated(call, ids, "product_manager")
    body = {"title": "Advise", "department_id": ids["dept_product"], "due_date": "2099-01-01",
            "assignee_id": ids["product_manager"]}
    assert call(OWNER, "POST", f"/initiatives/{ids[INITIATIVE]}/tasks", body).status_code == 422
