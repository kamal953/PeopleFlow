"""Small helpers shared by Milestone 2 tests."""

from datetime import date, timedelta

OWNER = "onboarding_manager"  # owns initiative_a


def new_task(call, ids, *, dept="dept_onboarding", assignee="onboarding_employee", title="Task", days=7):
    body = {
        "title": title,
        "department_id": ids[dept],
        "due_date": (date.today() + timedelta(days=days)).isoformat(),
    }
    if assignee is not None:
        body["assignee_id"] = ids[assignee]
    r = call(OWNER, "POST", f"/initiatives/{ids['initiative_a']}/tasks", body)
    assert r.status_code == 201, r.text
    return r.json()


def link(call, pred_id, succ_id, *, criteria=None, due_days=None, user=OWNER):
    body = {"predecessor_task_id": pred_id, "successor_task_id": succ_id}
    if criteria is not None:
        body["criteria"] = criteria
    if due_days is not None:
        body["due_date"] = (date.today() + timedelta(days=due_days)).isoformat()
    return call(user, "POST", "/dependencies", body)


def task_action(call, user, task_id, action, **extra):
    return call(user, "PATCH", f"/tasks/{task_id}", {"action": action, **extra})
