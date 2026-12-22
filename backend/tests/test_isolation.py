from datetime import date

from sqlalchemy import select

from app.models import Department, Dependency, Handoff, HandoffEvent, Task, User

H = "handoff_product_onboarding"


def test_other_org_cannot_act_on_handoff(post_event, db, ids):
    # Org B HR acting on an Org A handoff gets 404, not 403: existence is not revealed.
    assert post_event("hr_b", H, "submit").status_code == 404
    assert post_event("product_employee", H, "submit").status_code == 201
    assert post_event("hr_b", H, "accept").status_code == 404
    assert post_event("hr_b", H, "return", reason="x").status_code == 404
    db.expire_all()
    assert db.execute(select(Handoff.status).where(Handoff.id == ids[H])).scalar_one() == "submitted"


def test_other_org_work_is_invisible(client, auth_headers):
    r = client.get("/api/v1/me/work", headers=auth_headers("hr_b", key=None))
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["email"] == "hr@org-b.example"
    assert body["tasks"] == []
    assert body["handoffs"] == []


def test_my_work_lists_only_my_handoffs(client, auth_headers, ids):
    r = client.get("/api/v1/me/work", headers=auth_headers("product_employee", key=None))
    assert r.status_code == 200
    body = r.json()
    assert [t["title"] for t in body["tasks"]] == ["Configure customer workspace"]
    assert sorted(h["id"] for h in body["handoffs"]) == sorted(
        [ids["handoff_presales_product"], ids["handoff_product_onboarding"]]
    )
    accepted = next(h for h in body["handoffs"] if h["id"] == ids["handoff_presales_product"])
    assert [e["action"] for e in accepted["events"]] == ["submit", "accept"]


def test_org_a_user_cannot_act_on_org_b_handoff(post_event, db, ids):
    org_b = ids["org_b"]
    dept = Department(org_id=org_b, name="Operations")
    db.add(dept)
    db.flush()
    giver = User(org_id=org_b, name="B Giver", email="giver@org-b.example",
                 password_hash="x", role="employee", department_id=dept.id)
    receiver = User(org_id=org_b, name="B Receiver", email="receiver@org-b.example",
                    password_hash="x", role="employee", department_id=dept.id)
    db.add_all([giver, receiver])
    db.flush()
    t1 = Task(org_id=org_b, initiative_id=ids["initiative_b"], department_id=dept.id,
              assignee_id=giver.id, title="B1", status="in_progress", due_date=date.today())
    t2 = Task(org_id=org_b, initiative_id=ids["initiative_b"], department_id=dept.id,
              assignee_id=receiver.id, title="B2", status="not_started", due_date=date.today())
    db.add_all([t1, t2])
    db.flush()
    dep = Dependency(org_id=org_b, predecessor_task_id=t1.id, successor_task_id=t2.id)
    db.add(dep)
    db.flush()
    handoff_b = Handoff(org_id=org_b, dependency_id=dep.id, giver_id=giver.id,
                        receiver_id=receiver.id, criteria="c", due_date=date.today())
    db.add(handoff_b)
    db.commit()

    for user_key in ("hr_a", "product_employee", "onboarding_manager"):
        assert post_event(user_key, handoff_b.id, "submit").status_code == 404
    db.expire_all()
    assert db.get(Handoff, handoff_b.id).status == "draft"
    assert db.execute(
        select(HandoffEvent).where(HandoffEvent.handoff_id == handoff_b.id)
    ).first() is None
