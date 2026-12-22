"""Phase 1, slice 1a: templates, creating an initiative from a template, and
planned links (claude.md B4). Organization C holds the seeded templates."""

from datetime import date, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.models import Initiative, Task, TemplateDependency, TemplateTask, TemplateVersion
from app.schemas.common import DepartmentRef, PersonRef
from app.schemas.tasks import TaskOut
from app.services.templates import compute_planned_links

AM, IMP, INT, WHO, TRN = (
    "Account Management", "Implementation", "Integration", "Warehouse Operations", "Training"
)
SLUG = {AM: "accountmgmt", IMP: "implementation", INT: "integration", WHO: "warehouseops", TRN: "training"}
WAREHOUSE_ROLES = [AM, IMP, INT, WHO, TRN]
FULFILMENT_ROLES = [WHO, INT, TRN]
WAREHOUSE_STEPS = [
    "Hand over signed warehouse scope",
    "Configure warehouse in the platform",
    "Connect shipping and ERP integrations",
    "Validate pick, pack and dispatch flow",
    "Prepare go-live training",
]
FULFILMENT_STEPS = ["Define the improvement measures", "Expose the data feed", "Publish the operating guide"]


def days(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


def role_map(sc, roles):
    return {r: sc[f"dept_{SLUG[r]}_c"] for r in roles}


def template_body(sc, template="warehouse", **overrides):
    roles = {"warehouse": WAREHOUSE_ROLES, "fulfilment": FULFILMENT_ROLES}[template]
    body = {
        "title": "Warehouse go-live: Client Gamma",
        "objective": "Take a third warehouse client from signed scope to live operations.",
        "success_measure": "First live orders within 6 weeks of signature.",
        "owner_id": sc["implementation_manager_c"],
        "sponsor_id": sc["hr_c"],
        "due_date": days(60),
        "template_version_id": sc[f"version_{template}_c"],
        "department_map": role_map(sc, roles),
    }
    body.update(overrides)
    return body


def fulfilment_body(sc, **overrides):
    return template_body(
        sc, "fulfilment", title="Improve packing accuracy", owner_id=sc["warehouseops_manager_c"], **overrides
    )


def count(db, model, org_id):
    return db.execute(select(func.count()).select_from(model).where(model.org_id == org_id)).scalar_one()


def create(call_c, body):
    r = call_c("hr_c", "POST", "/initiatives", body)
    assert r.status_code == 201, r.text
    return r.json()


def detail(call_c, user, initiative_id):
    r = call_c(user, "GET", f"/initiatives/{initiative_id}")
    assert r.status_code == 200, r.text
    return r.json()


def positions(initiative, steps):
    """{step position: task id}, matching the template's step titles."""
    by_title = {t["title"]: t["id"] for t in initiative["tasks"]}
    return {p: by_title[title] for p, title in enumerate(steps, start=1)}


def statuses(initiative, steps):
    """{(from position, to position): (status, reason)} for the planned links."""
    pos = {task_id: p for p, task_id in positions(initiative, steps).items()}
    return {
        (pos[link["predecessor_task_id"]], pos[link["successor_task_id"]]): (link["status"], link["reason"])
        for link in initiative["planned_links"]
    }


def staff(call_c, sc, initiative_id, owner, slug, task_id):
    """Nominate the department's employee, who accepts; the owner assigns the task."""
    r = call_c(owner, "POST", f"/initiatives/{initiative_id}/participations",
               {"user_id": sc[f"{slug}_employee_c"], "role_title": "Member", "hours_per_week": 2})
    assert r.status_code == 201, r.text
    r = call_c(f"{slug}_employee_c", "PATCH", f"/participations/{r.json()['id']}", {"action": "accept"})
    assert r.status_code == 200, r.text
    r = call_c(owner, "PATCH", f"/tasks/{task_id}", {"action": "assign", "assignee_id": sc[f"{slug}_employee_c"]})
    assert r.status_code == 200, r.text


def link(call_c, owner, pred, succ, criteria="Criteria.", due=5):
    return call_c(owner, "POST", "/dependencies", {
        "predecessor_task_id": pred, "successor_task_id": succ, "criteria": criteria, "due_date": days(due),
    })


# ---------------------------------------------------------------- GET /templates

def test_hr_lists_templates_with_versions_steps_and_links(call_c, sc):
    r = call_c("hr_c", "GET", "/templates")
    assert r.status_code == 200, r.text
    templates = r.json()
    assert [t["name"] for t in templates] == [  # alphabetical
        "Fulfilment improvement",
        "Marketplace or courier integration rollout",
        "Warehouse onboarding and go-live",
    ]
    [v1] = templates[2]["versions"]
    assert (v1["id"], v1["version"], v1["roles"]) == (sc["version_warehouse_c"], 1, WAREHOUSE_ROLES)
    assert [(s["position"], s["department_role"], s["title"], s["due_offset_days"]) for s in v1["steps"]] == [
        (1, AM, "Hand over signed warehouse scope", 3),
        (2, IMP, "Configure warehouse in the platform", 14),
        (3, INT, "Connect shipping and ERP integrations", 24),
        (4, WHO, "Validate pick, pack and dispatch flow", 30),
        (5, TRN, "Prepare go-live training", 35),
    ]
    pos = {s["id"]: s["position"] for s in v1["steps"]}
    assert [
        (pos[x["predecessor_template_task_id"]], pos[x["successor_template_task_id"]], x["criteria"])
        for x in v1["links"]
    ] == [
        (1, 2, "Scope lists sites, sales channels and the go-live date."),
        (2, 3, "Platform configuration is complete and documented."),
        (2, 5, "Configuration is documented for trainers."),
        (3, 4, "Integrations pass an end-to-end test order."),
    ]


def test_only_hr_lists_templates(call_c, sc):
    for user in ("integration_manager_c", "integration_employee_c"):
        assert call_c(user, "GET", "/templates").status_code == 403


def test_templates_never_cross_organizations(call, sc):
    for user in ("hr_a", "hr_b"):  # Organizations A and B have no templates of their own
        r = call(user, "GET", "/templates")
        assert r.status_code == 200 and r.json() == []


def _has_cycle(graph: dict[int, list[int]]) -> bool:
    state: dict[int, str] = {}

    def visit(node: int) -> bool:
        state[node] = "open"
        for nxt in graph.get(node, []):
            if state.get(nxt) == "open" or (nxt not in state and visit(nxt)):
                return True
        state[node] = "done"
        return False

    return any(node not in state and visit(node) for node in list(graph))


def test_seeded_template_links_are_acyclic_and_cross_departments(call_c, sc):
    for template in call_c("hr_c", "GET", "/templates").json():
        for version in template["versions"]:
            role = {s["id"]: s["department_role"] for s in version["steps"]}
            graph: dict[int, list[int]] = {}
            for x in version["links"]:
                a, b = x["predecessor_template_task_id"], x["successor_template_task_id"]
                assert role[a] != role[b], (template["name"], x)  # every link is a cross-department handoff
                graph.setdefault(a, []).append(b)
            assert not _has_cycle(graph), template["name"]


# ---------------------------------------------------------------- create from a template

def test_hr_creates_an_initiative_from_a_template(call_c, sc, db):
    start = date.today() + timedelta(days=7)
    body = create(call_c, template_body(sc, start_date=start.isoformat(), due_date=days(7 + 40)))
    assert body["template"] == {"name": "Warehouse onboarding and go-live", "version": 1}
    assert sorted(d["name"] for d in body["departments"]) == sorted(WAREHOUSE_ROLES)
    assert [(t["title"], t["department"]["name"], t["due_date"], t["status"], t["assignee"]) for t in body["tasks"]] == [
        (title, role, (start + timedelta(days=offset)).isoformat(), "not_started", None)
        for title, role, offset in zip(WAREHOUSE_STEPS, WAREHOUSE_ROLES, (3, 14, 24, 30, 35))
    ]
    due = {t["id"]: t["due_date"] for t in body["tasks"]}
    assert statuses(body, WAREHOUSE_STEPS) == {
        (1, 2): ("needs_assignees", None),
        (2, 3): ("needs_assignees", None),
        (2, 5): ("needs_assignees", None),
        (3, 4): ("needs_assignees", None),
    }
    assert all(x["due_date"] == due[x["predecessor_task_id"]] for x in body["planned_links"])
    assert body["planned_links"][0]["criteria"] == "Scope lists sites, sales channels and the go-live date."

    initiative = db.get(Initiative, body["id"])
    assert initiative.template_version_id == sc["version_warehouse_c"]
    step_ids = db.execute(select(Task.template_task_id).where(Task.initiative_id == body["id"])).scalars().all()
    assert sorted(step_ids) == sorted(sc[f"template_task_warehouse_{p}_c"] for p in range(1, 6))
    assert detail(call_c, "implementation_manager_c", body["id"])["id"] == body["id"]  # the owner can read it


def test_start_date_defaults_to_today(call_c, sc):
    body = create(call_c, fulfilment_body(sc))
    assert sorted(t["due_date"] for t in body["tasks"]) == [days(5), days(15), days(25)]


def test_due_date_may_fall_on_the_last_step_but_not_before(call_c, sc):
    start = date.today() + timedelta(days=2)
    last = start + timedelta(days=35)
    create(call_c, template_body(sc, start_date=start.isoformat(), due_date=last.isoformat()))
    early = call_c("hr_c", "POST", "/initiatives",
                   template_body(sc, start_date=start.isoformat(), due_date=(last - timedelta(days=1)).isoformat()))
    assert early.status_code == 422
    assert last.isoformat() in early.json()["detail"]  # the message names the earliest allowed date


def test_create_from_template_refusals(call_c, sc, ids, db):
    before = count(db, Initiative, sc["org_c"])
    full = role_map(sc, WAREHOUSE_ROLES)
    no_training = {r: d for r, d in full.items() if r != TRN}
    template_cases = {
        "a role is unmapped": template_body(sc, department_map=no_training),
        "the map names a role the version doesn't have": template_body(
            sc, department_map={**no_training, TRN: sc["dept_training_c"], "Finance": sc["dept_training_c"]}),
        "a department of another organization": template_body(sc, department_map={**full, TRN: ids["dept_sales"]}),
        "a department that does not exist": template_body(sc, department_map={**full, TRN: 999999}),
        "two roles map to one department": template_body(sc, department_map={**full, TRN: sc["dept_integration_c"]}),
        "department_ids with a template": template_body(sc, department_ids=[sc["dept_training_c"]]),
        "a template without department_map": template_body(sc, department_map=None),
        "start_date in the past": template_body(sc, start_date=days(-1)),
        "due date before the last step": template_body(sc, due_date=days(34)),
    }
    plain = {k: v for k, v in template_body(sc).items() if k not in ("template_version_id", "department_map")}
    plain_cases = {
        "department_map without a template": {**plain, "department_ids": [sc["dept_training_c"]], "department_map": full},
        "start_date without a template": {**plain, "department_ids": [sc["dept_training_c"]], "start_date": days(1)},
        "neither a template nor department_ids": plain,
    }
    for name, body in {**template_cases, **plain_cases}.items():
        r = call_c("hr_c", "POST", "/initiatives", body)
        assert r.status_code == 422, (name, r.text)
    assert count(db, Initiative, sc["org_c"]) == before
    # Control: the same request with a full map of distinct departments is accepted.
    create(call_c, template_body(sc))


def test_missing_and_foreign_template_versions_give_the_same_404(call, sc, ids, db):
    before = (count(db, Initiative, ids["org_a"]), count(db, Initiative, sc["org_c"]))
    body = {
        "title": "Probe", "objective": "Probe.", "success_measure": "Probe.",
        "owner_id": ids["sales_manager"], "due_date": days(60),
        "department_map": {"Sales": ids["dept_sales"]},
    }
    foreign = call("hr_a", "POST", "/initiatives", {**body, "template_version_id": sc["version_warehouse_c"]})
    missing = call("hr_a", "POST", "/initiatives", {**body, "template_version_id": 999999})
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json()  # nothing about Organization C leaks
    assert (count(db, Initiative, ids["org_a"]), count(db, Initiative, sc["org_c"])) == before


def test_only_hr_creates_from_a_template(call_c, sc, db):
    before = count(db, Initiative, sc["org_c"])
    for user in ("implementation_manager_c", "integration_employee_c"):
        assert call_c(user, "POST", "/initiatives", template_body(sc)).status_code == 403
    assert count(db, Initiative, sc["org_c"]) == before


def test_create_from_template_is_idempotent(call_c, sc, db):
    before = (count(db, Initiative, sc["org_c"]), count(db, Task, sc["org_c"]))
    first = call_c("hr_c", "POST", "/initiatives", template_body(sc), key="template-create-1")
    replay = call_c("hr_c", "POST", "/initiatives", template_body(sc), key="template-create-1")
    assert first.status_code == replay.status_code == 201
    assert first.json() == replay.json()
    assert (count(db, Initiative, sc["org_c"]), count(db, Task, sc["org_c"])) == (before[0] + 1, before[1] + 5)
    changed = call_c("hr_c", "POST", "/initiatives", template_body(sc, title="Other"), key="template-create-1")
    assert changed.status_code == 422
    assert (count(db, Initiative, sc["org_c"]), count(db, Task, sc["org_c"])) == (before[0] + 1, before[1] + 5)


# ---------------------------------------------------------------- immutability and versions

@pytest.mark.parametrize("statement", [
    "UPDATE initiative_templates SET name = name || ' (edited)'",
    "DELETE FROM initiative_templates",
    "UPDATE template_versions SET version = version + 10",
    "DELETE FROM template_versions",
    "UPDATE template_tasks SET title = 'Changed'",
    "DELETE FROM template_tasks",
    "UPDATE template_dependencies SET criteria = 'Changed'",
    "DELETE FROM template_dependencies",
])
def test_template_rows_are_immutable(db, sc, statement):
    with pytest.raises(DBAPIError, match="is immutable"):
        db.execute(text(statement))
    db.rollback()


def test_a_new_version_leaves_existing_initiatives_unchanged(call_c, sc, db):
    before = create(call_c, template_body(sc))

    # Version 2 asks for API credentials in the Configure -> Connect handoff.
    v2 = TemplateVersion(org_id=sc["org_c"], template_id=sc["template_warehouse_c"], version=2)
    db.add(v2)
    db.flush()
    steps = [
        TemplateTask(org_id=sc["org_c"], version_id=v2.id, position=p, department_role=r, title=t, due_offset_days=o)
        for p, (r, t, o) in enumerate(
            [(IMP, "Configure warehouse in the platform", 10), (INT, "Connect integrations with test credentials", 20)],
            start=1,
        )
    ]
    db.add_all(steps)
    db.flush()
    db.add(TemplateDependency(
        org_id=sc["org_c"], version_id=v2.id, predecessor_template_task_id=steps[0].id,
        successor_template_task_id=steps[1].id,
        criteria="Configuration is documented; API credentials and a test environment are issued.",
    ))
    db.commit()
    v2_id = v2.id

    after = detail(call_c, "hr_c", before["id"])
    assert after["template"] == {"name": "Warehouse onboarding and go-live", "version": 1}
    assert after["tasks"] == before["tasks"] and after["planned_links"] == before["planned_links"]
    warehouse = next(t for t in call_c("hr_c", "GET", "/templates").json() if t["id"] == sc["template_warehouse_c"])
    assert [v["version"] for v in warehouse["versions"]] == [1, 2]

    newer = create(call_c, template_body(sc, template_version_id=v2_id, department_map=role_map(sc, [IMP, INT])))
    assert newer["template"] == {"name": "Warehouse onboarding and go-live", "version": 2}
    assert [t["title"] for t in newer["tasks"]] == ["Configure warehouse in the platform",
                                                    "Connect integrations with test credentials"]
    assert [x["criteria"] for x in newer["planned_links"]] == [
        "Configuration is documented; API credentials and a test environment are issued."]


# ---------------------------------------------------------------- planned links

def test_initiatives_without_a_template_have_no_planned_links(call, ids):
    d = call("hr_a", "GET", f"/initiatives/{ids['initiative_a']}").json()
    assert d["template"] is None and d["planned_links"] == []


def test_planned_link_goes_from_needs_assignees_to_ready_to_created(call_c, sc):
    owner = "warehouseops_manager_c"
    initiative = create(call_c, fulfilment_body(sc))
    task = positions(initiative, FULFILMENT_STEPS)
    assert statuses(initiative, FULFILMENT_STEPS) == {(1, 2): ("needs_assignees", None), (2, 3): ("needs_assignees", None)}

    staff(call_c, sc, initiative["id"], owner, "warehouseops", task[1])
    staff(call_c, sc, initiative["id"], owner, "integration", task[2])
    current = detail(call_c, owner, initiative["id"])
    assert statuses(current, FULFILMENT_STEPS) == {(1, 2): ("ready", None), (2, 3): ("needs_assignees", None)}

    planned = next(x for x in current["planned_links"] if x["predecessor_task_id"] == task[1])
    r = call_c(owner, "POST", "/dependencies", {
        "predecessor_task_id": task[1], "successor_task_id": task[2],
        "criteria": planned["criteria"], "due_date": planned["due_date"],
    })
    assert r.status_code == 201, r.text
    assert r.json()["handoff"]["criteria"] == "Measures are defined with formulas and data sources."
    assert r.json()["handoff"]["due_date"] == planned["due_date"] == days(5)
    current = detail(call_c, owner, initiative["id"])
    assert statuses(current, FULFILMENT_STEPS) == {(1, 2): ("created", None), (2, 3): ("needs_assignees", None)}
    # A participant sees the same planned links (read-only in the UI).
    assert detail(call_c, "integration_employee_c", initiative["id"])["planned_links"] == current["planned_links"]


def test_completed_predecessor_makes_a_link_not_possible_before_needs_assignees(call_c, sc):
    owner = "warehouseops_manager_c"
    initiative = create(call_c, fulfilment_body(sc))
    task = positions(initiative, FULFILMENT_STEPS)
    staff(call_c, sc, initiative["id"], owner, "warehouseops", task[1])
    for action in ("start", "complete"):  # no outgoing handoff yet, so it can be completed by hand
        r = call_c("warehouseops_employee_c", "PATCH", f"/tasks/{task[1]}", {"action": action})
        assert r.status_code == 200, r.text
    # Step 2 still has no assignee, but assigning one cannot help any more.
    assert statuses(detail(call_c, owner, initiative["id"]), FULFILMENT_STEPS)[(1, 2)] == (
        "not_possible", "predecessor_completed")
    staff(call_c, sc, initiative["id"], owner, "integration", task[2])
    assert link(call_c, owner, task[1], task[2]).status_code == 409  # V1 agrees


def test_started_successor_completed_initiative_and_created_precedence(call_c, sc):
    owner = "implementation_manager_c"
    initiative = create(call_c, template_body(sc))
    task = positions(initiative, WAREHOUSE_STEPS)
    staff(call_c, sc, initiative["id"], owner, "implementation", task[2])
    staff(call_c, sc, initiative["id"], owner, "integration", task[3])
    staff(call_c, sc, initiative["id"], owner, "training", task[5])
    assert link(call_c, owner, task[2], task[3]).status_code == 201
    # Training starts before its link exists.
    assert call_c("training_employee_c", "PATCH", f"/tasks/{task[5]}", {"action": "start"}).status_code == 200
    current = statuses(detail(call_c, owner, initiative["id"]), WAREHOUSE_STEPS)
    assert current == {
        (1, 2): ("needs_assignees", None),
        (2, 3): ("created", None),
        (2, 5): ("not_possible", "successor_started"),
        (3, 4): ("needs_assignees", None),
    }
    r = call_c(owner, "PATCH", f"/initiatives/{initiative['id']}", {"action": "complete", "outcome_note": "Stopped."})
    assert r.status_code == 200, r.text
    assert statuses(detail(call_c, owner, initiative["id"]), WAREHOUSE_STEPS) == {
        (1, 2): ("not_possible", "initiative_completed"),
        (2, 3): ("created", None),  # an existing dependency stays "created" whatever else is true
        (2, 5): ("not_possible", "initiative_completed"),  # the first reason that applies
        (3, 4): ("not_possible", "initiative_completed"),
    }


def test_link_that_would_close_a_cycle_is_not_possible(call_c, sc):
    owner = "warehouseops_manager_c"
    initiative = create(call_c, fulfilment_body(sc))
    task = positions(initiative, FULFILMENT_STEPS)
    staff(call_c, sc, initiative["id"], owner, "warehouseops", task[1])
    staff(call_c, sc, initiative["id"], owner, "integration", task[2])
    # The owner links the two steps the other way round.
    assert link(call_c, owner, task[2], task[1], criteria="Feed before measures.").status_code == 201
    assert statuses(detail(call_c, owner, initiative["id"]), FULFILMENT_STEPS)[(1, 2)] == ("not_possible", "would_cycle")
    assert link(call_c, owner, task[1], task[2]).status_code == 409  # V1 agrees


def _task(task_id, status="not_started", assigned=True, due=date(2027, 1, 10)):
    return TaskOut(
        id=task_id, initiative_id=1, title=f"Task {task_id}", status=status, due_date=due, completed_at=None,
        department=DepartmentRef(id=1, name="D"), assignee=PersonRef(id=9, name="P") if assigned else None,
    )


def test_planned_link_status_precedence():
    def status(pred, succ, deps=(), initiative="active"):
        [planned] = compute_planned_links([(101, 102, "c")], {101: pred, 102: succ}, list(deps), initiative)
        assert planned.due_date == pred.due_date
        return planned.status, planned.reason

    completed, started = "completed", "in_progress"
    assert status(_task(1, completed, False), _task(2, started, False), [(1, 2)], "completed") == ("created", None)
    assert status(_task(1, completed), _task(2, started), [(2, 1)], "completed") == ("not_possible", "initiative_completed")
    assert status(_task(1, completed), _task(2, started), [(2, 1)]) == ("not_possible", "predecessor_completed")
    assert status(_task(1), _task(2, "blocked"), [(2, 1)]) == ("not_possible", "successor_started")
    assert status(_task(1, assigned=False), _task(2), [(2, 3), (3, 1)]) == ("not_possible", "would_cycle")
    assert status(_task(1, completed, False), _task(2, assigned=False)) == ("not_possible", "predecessor_completed")
    assert status(_task(1), _task(2, assigned=False), [(1, 3), (3, 2)]) == ("needs_assignees", None)
    assert status(_task(1), _task(2)) == ("ready", None)
