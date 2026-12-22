PeopleFlow

Cross-department initiative coordination that produces manager-reviewed employee development evidence. The core object is the handoff: one team delivers to another, who accepts it or returns it with a reason.

Stack
Modular monolith. No microservices, queues, outbox, notifications or AI features.
Backend: Python, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, PyJWT, bcrypt, pytest.
Frontend: React, Vite, TypeScript, Tailwind.
Tests run against real PostgreSQL, never SQLite (locking behaviour differs).
backend/app/{main.py, db.py, auth.py, idempotency.py, models.py, seed.py}
backend/app/{routers,services,schemas}/
backend/{alembic,tests}/
frontend/src/{api,pages,components}/
docker-compose.yml   # PostgreSQL only

Business rules live in services/. Routers only validate, call a service and return.

Commands

Set up the scaffold so these work:

docker compose up -d db
cd backend && alembic upgrade head && python -m app.seed   # seed resets demo data
cd backend && uvicorn app.main:app --reload
cd backend && pytest
cd frontend && npm run dev

Environment: DATABASE_URL, JWT_SECRET, CORS_ORIGIN, SEED_PASSWORD, VITE_API_URL. No secrets in code.

Rules that must never break
Every table has org_id. Every query filters on it. It comes from the JWT, never from the request. Another organization's resource returns 404.
Authorization is checked on the server for the specific resource, not only the role.
State changes use a conditional update (UPDATE ... WHERE id AND org_id AND status = expected RETURNING). No row means 409.
A state change and its history record commit in one transaction.
handoff_events is append-only.
Health and metrics are computed from records, never stored or hardcoded.
Roles

Account roles: hr, manager, employee. Initiative owner is initiatives.owner_id, not a role.

Action	Who
Create initiative	HR
Complete initiative	Owner
Nominate	HR, owner, or a manager for their own direct reports
Accept or decline nomination	The nominee
Reopen declined nomination	Whoever may nominate
Mark participation completed	Owner
Create tasks, assign them, create dependencies	Owner
Start or complete task, report blocker, submit reflection	The assignee or participant
Resolve blocker	Owner or a manager of the resolver department
Submit handoff	Its giver
Accept or return handoff	Its receiver
Review contribution	The employee's manager (users.manager_id)
Read reflection and review text	That employee, their manager, HR
HR dashboard	HR
Read initiative and report	HR, owner, participants
Data model

All tables have id, org_id, created_at.

organizations (no org_id), departments
users: name, email (unique), password_hash, role, department_id, manager_id
initiatives: title, objective, success_measure, owner_id, sponsor_id, status (active, completed), due_date, completed_at, outcome_note
initiative_departments
participations: initiative_id, user_id, role_title, hours_per_week, status, decline_reason. Unique (org_id, initiative_id, user_id)
tasks: initiative_id, department_id, assignee_id, title, status, due_date, completed_at
dependencies: predecessor_task_id, successor_task_id. Unique (org_id, predecessor, successor)
handoffs: dependency_id (unique), giver_id, receiver_id, criteria, due_date, status
handoff_events: handoff_id, actor_id, action, reason
blockers: task_id, raised_by, resolver_department_id, description, resolved_at, resolution_note
interventions: initiative_id, handoff_id or blocker_id, hr_user_id, note
reflections: participation_id (unique), learned, wants_to_develop
reviews: participation_id (unique), reviewer_id, comment
skills, skill_evidence: participation_id, skill_id, task_id, source (self_reported, manager_confirmed), confirmed_by
idempotency_records: actor_id, key, request_hash, response_status, response_body. Unique (org_id, actor_id, key)

Use foreign keys (composite with org_id where practical). Indexes start with org_id, including tasks(org_id, initiative_id, status), handoffs(org_id, status, due_date), participations(org_id, user_id, status).

State machines

Handoff: draft → submitted → accepted, or submitted → returned → submitted.

Return requires a non-empty reason (422).
accepted is final.
Submit requires the giver task to be in_progress.
Accept is refused while the giver task is blocked.

Task: not_started → in_progress → completed, with in_progress ↔ blocked.

Start requires every incoming cross-department handoff accepted and every same-department predecessor completed.
A task with outgoing handoffs cannot be completed manually. It completes automatically when the last one is accepted. Lock the giver task row while checking.
It stays blocked until no blocker on it is open. Blockers can be reported only on in_progress or blocked tasks.

Dependency:

Both tasks belong to the same initiative and have assignees.
The predecessor is not completed; the successor is not_started.
Lock the initiative row, then reject cycles (409).
If the departments differ, create a draft handoff in the same transaction. Giver is the predecessor's assignee, receiver is the successor's.

Participation: nominated → accepted → completed, or nominated → declined → nominated (same row).

Only users with an accepted participation can be assigned tasks.
Completion requires at least one completed task by that user.
Declined participations never appear in development records.

Development record:

Reflection and review require a completed participation.
Skill evidence must point to a completed task of the same initiative, assigned to that participant.
A missing review shows as "not reviewed". No scores, ratings or rankings.
Idempotency
Every POST, PATCH and PUT except login requires an Idempotency-Key header (400 if missing).
Hash method, path and body.
Inside the business transaction, first INSERT ... ON CONFLICT DO NOTHING the key.
Inserted: do the work and save status and body on that row, in the same transaction.
Exists with the same hash: return the saved response.
Exists with a different hash: 422.
A failed request rolls back, so its key can be reused.
The frontend generates one key per user action and reuses it on retry.
API

Prefix /api/v1, JSON. Errors: 400, 401, 403, 404, 409, 422.

POST  /auth/login
GET   /me/work
GET   /initiatives
POST  /initiatives
GET   /initiatives/{id}                  # tasks, handoffs with events, blockers, health
PATCH /initiatives/{id}                  # complete, with outcome_note
POST  /initiatives/{id}/participations
PATCH /participations/{id}               # accept, decline, reopen, complete
POST  /initiatives/{id}/tasks
PATCH /tasks/{id}                        # assign, start, complete
POST  /dependencies
POST  /handoffs/{id}/events              # submit, accept, return
POST  /tasks/{id}/blockers
PATCH /blockers/{id}
POST  /participations/{id}/reflection
POST  /participations/{id}/review
GET   /dashboard/hr
GET   /initiatives/{id}/report
POST  /initiatives/{id}/interventions    # last slice
GET   /health                            # no prefix, no auth
Health and metrics

"Overdue" means past due_date and not completed or accepted.

Delayed task: overdue, with no unaccepted incoming handoff and no open blocker.
Stalled: an overdue handoff whose successor task is also overdue, or an unaccepted handoff returned twice or more.
At risk: not stalled, and has a delayed task, overdue handoff or open blocker.
On track: none of the above.
Metric	Calculation
Initiative completion	completed / all initiatives
On-time completion	tasks completed on or before due date / completed tasks
Pending handoffs	unaccepted and past due
Blocker resolution time	resolved_at minus created_at
Returned handoffs	total return events, and unaccepted handoffs with a return
Participation	accepted or completed participations
Feedback completion	reviewed / completed participations (show "n/a" when zero)
Skills documented	distinct skills with manager-confirmed evidence
Seed data
Organization A: one HR user; Sales, Pre-sales, Product and Onboarding, each with a manager and an employee. The Onboarding manager owns "Improve customer onboarding coordination".
Employees have accepted participations. Tasks run Sales → Pre-sales → Product → Onboarding, with handoffs. Earlier handoffs are accepted; Product → Onboarding is draft with the Product task in_progress.
Organization B: one HR user and one initiative, to prove isolation.
Due dates are relative to the seed date. All passwords come from SEED_PASSWORD.
Every dashboard is labelled "Sample data".
Build order

Finish each slice with passing tests, then stop and report before starting the next.

Schema, seed, login, idempotency, handoff submit → return → accept with a minimal page, deployed.
Tasks, dependencies, cycle check, start and completion rules, blockers.
Initiatives, nominations, participation.
Reflection, review, skill evidence.
One-page HR view and report.
Only if time remains: interventions, visual polish.
Tests

Each state transition and each protected endpoint gets one allowed and one refused case. Always cover: return without reason, wrong receiver, early task start, cycle, replayed key, reused key with new body, cross-organization access, another employee's review, two simultaneous accepts.

Working rules
Build only what is in this file. Ask before adding a dependency, table or endpoint.
If a rule here is ambiguous or contradicts another, ask instead of guessing.
Run the tests before saying something works.