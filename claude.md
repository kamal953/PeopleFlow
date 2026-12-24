# PeopleFlow — specification (V1 baseline + V2 roadmap)

> **Status of this file.** Approved by the user on 2026-12-22 as Claude Code's instructions. Part A is the built V1 and stays unchanged. Part B is the V2 roadmap: approving this file does **not** approve building any Part B feature.
> Items in Part B are marked **PROPOSED** or **APPROVED** (Phase 1, B4, was approved on 2026-12-22; Phase 2, B5, on 2026-12-23). Phases 1 and 2 are complete; Phase 3, B5a, was approved on 2026-12-23, and its Part A (the study kit) was completed and accepted the same day. Part B, the study itself, is run by the user. A PROPOSED item becomes buildable only when the user marks it **APPROVED**, and each phase still ends with passing tests and a report before the next starts. Do not expand the product scope on your own.
> The previous V1-only specification is in git history at tag `v1-demo`.

## Product status

PeopleFlow is a **product concept** for a possible future internal tool. Nothing is approved: no trial, no real users, no real data.

- All data is sample data. Every dashboard says "Sample data".
- Do not claim any organization has these problems or has asked for this system.
- Any step that needs real employee data (including sending anything to an AI provider) needs the user's written go-ahead first.
- **Product direction:** PeopleFlow is a proposed future internal product concept. This does not imply any organization's approval, adoption or a commitment to deploy. Keep the existing organisation-isolation architecture as a technical capability, but add no client-facing commercial features (billing, client onboarding, tenant administration) and assume no real rollout.
- Privacy or data-protection law (for example India's DPDP Act) is a reason to obtain qualified legal review before any real employee data is processed. This file makes no claim that any processing is compliant or not.

Cross-department initiative coordination that produces manager-reviewed employee development evidence. The core object is the handoff: one team delivers to another, who accepts it or returns it with a reason.

---

# Part A — V1 baseline (built, tested, tagged `v1-demo`; unchanged)

## Stack
Modular monolith. No microservices, queues or outbox.
Backend: Python, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, PyJWT, bcrypt, pytest.
Frontend: React, Vite, TypeScript, Tailwind.
Tests run against real PostgreSQL, never SQLite (locking behaviour differs).

    backend/app/{main.py, db.py, auth.py, idempotency.py, models.py, seed.py}
    backend/app/{routers,services,schemas}/
    backend/{alembic,tests}/
    frontend/src/{api,pages,components}/
    docker-compose.yml   # PostgreSQL only

Business rules live in services/. Routers only validate, call a service and return.

## Commands
    docker compose up -d db
    cd backend && alembic upgrade head && python -m app.seed   # seed resets demo data
    cd backend && uvicorn app.main:app --reload
    cd backend && pytest
    cd frontend && npm run dev

Environment: DATABASE_URL, JWT_SECRET, CORS_ORIGIN, SEED_PASSWORD, VITE_API_URL. No secrets in code.

## Rules that must never break
- Every table has org_id. Every query filters on it. It comes from the JWT, never from the request. Another organization's resource returns 404.
- Authorization is checked on the server for the specific resource, not only the role.
- State changes use a conditional update (UPDATE ... WHERE id AND org_id AND status = expected RETURNING). No row means 409.
- A state change and its history record commit in one transaction.
- handoff_events is append-only.
- Health and metrics are computed from records, never stored or hardcoded.

## Roles
Account roles: hr, manager, employee. Initiative owner is initiatives.owner_id, not a role.

| Action | Who |
|---|---|
| Create initiative | HR |
| Complete initiative | Owner |
| Nominate | HR, owner, or a manager for their own direct reports |
| Accept or decline nomination | The nominee |
| Reopen declined nomination | Whoever may nominate |
| Mark participation completed | Owner |
| Create tasks, assign them, create dependencies | Owner |
| Start or complete task, report blocker, submit reflection | The assignee or participant |
| Resolve blocker | Owner or a manager of the resolver department |
| Submit handoff | Its giver |
| Accept or return handoff | Its receiver |
| Review contribution | The employee's manager (users.manager_id) |
| Read reflection and review text | That employee, their manager, HR |
| HR dashboard | HR |
| Read initiative and report | HR, owner, participants |

## Data model
All tenant-scoped tables have id, org_id, created_at. `organizations` is the only exception (it has no org_id).

- organizations (no org_id), departments
- users: name, email (unique), password_hash, role, department_id, manager_id
- initiatives: title, objective, success_measure, owner_id, sponsor_id, status (active, completed), due_date, completed_at, outcome_note
- initiative_departments
- participations: initiative_id, user_id, role_title, hours_per_week, status, decline_reason. Unique (org_id, initiative_id, user_id)
- tasks: initiative_id, department_id, assignee_id, title, status, due_date, completed_at
- dependencies: predecessor_task_id, successor_task_id. Unique (org_id, predecessor, successor)
- handoffs: dependency_id (unique), giver_id, receiver_id, criteria, due_date, status
- handoff_events: handoff_id, actor_id, action, reason
- blockers: task_id, raised_by, resolver_department_id, description, resolved_at, resolution_note
- interventions: initiative_id, handoff_id or blocker_id, hr_user_id, note. **The table exists in migration 0001 but V1 never reads or writes it.** Phase 2 (B5, approved) reshapes it in migration 0003 and adds the service, endpoint and UI.
- reflections: participation_id (unique), learned, wants_to_develop
- reviews: participation_id (unique), reviewer_id, comment
- skills, skill_evidence: participation_id, skill_id, task_id, source (self_reported, manager_confirmed), confirmed_by
- idempotency_records: actor_id, key, request_hash, response_status, response_body. Unique (org_id, actor_id, key)

Use foreign keys (composite with org_id where practical). Indexes start with org_id, including tasks(org_id, initiative_id, status), handoffs(org_id, status, due_date), participations(org_id, user_id, status).

## State machines
**Handoff:** draft → submitted → accepted, or submitted → returned → submitted.
- Return requires a non-empty reason (422).
- accepted is final.
- Submit requires the giver task to be in_progress.
- Accept is refused while the giver task is blocked.

**Task:** not_started → in_progress → completed, with in_progress ↔ blocked.
- Start requires every incoming cross-department handoff accepted and every same-department predecessor completed.
- A task with outgoing handoffs cannot be completed manually. It completes automatically when the last one is accepted. Lock the giver task row while checking.
- It stays blocked until no blocker on it is open. Blockers can be reported only on in_progress or blocked tasks.

**Dependency:**
- Both tasks belong to the same initiative and have assignees.
- The predecessor is not completed; the successor is not_started.
- Lock the initiative row, then reject cycles (409).
- If the departments differ, create a draft handoff in the same transaction. Giver is the predecessor's assignee, receiver is the successor's.

**Participation:** nominated → accepted → completed, or nominated → declined → nominated (same row).
- Only users with an accepted participation can be assigned tasks.
- Completion requires at least one completed task by that user.
- Declined participations never appear in development records.

**Development record:**
- Reflection and review require a completed participation.
- Skill evidence must point to a completed task of the same initiative, assigned to that participant.
- A missing review shows as "not reviewed". No scores, ratings or rankings.

## Idempotency
- Every POST, PATCH and PUT except login requires an Idempotency-Key header (400 if missing).
- Hash method, path and body.
- Inside the business transaction, first INSERT ... ON CONFLICT DO NOTHING the key.
- Inserted: do the work and save status and body on that row, in the same transaction.
- Exists with the same hash: return the saved response.
- Exists with a different hash: 422.
- A failed request rolls back, so its key can be reused.
- The frontend generates one key per user action and reuses it on retry.

## API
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
    GET   /health                            # no prefix, no auth
    GET   /directory                         # added with approval (V1 final milestone)

Not built in V1: `POST /initiatives/{id}/interventions` (Part B, Phase 2, approved in B5).

## Health and metrics
"Overdue" means past due_date and not completed or accepted.
- Delayed task: overdue, with no unaccepted incoming handoff and no open blocker.
- Stalled: an overdue handoff whose successor task is also overdue, or an unaccepted handoff returned twice or more.
- At risk: not stalled, and has a delayed task, overdue handoff or open blocker.
- On track: none of the above.

| Metric | Calculation |
|---|---|
| Initiative completion | completed / all initiatives |
| On-time completion | tasks completed on or before due date / completed tasks |
| Pending handoffs | unaccepted and past due |
| Blocker resolution time | resolved_at minus created_at |
| Returned handoffs | total return events, and unaccepted handoffs with a return |
| Participation | accepted or completed participations |
| Feedback completion | reviewed / completed participations (show "n/a" when zero) |
| Skills documented | distinct skills with manager-confirmed evidence |

## Seed data
- Organization A: one HR user; Sales, Pre-sales, Product and Onboarding, each with a manager and an employee. The Onboarding manager owns "Improve customer onboarding coordination".
- Employees have accepted participations. Tasks run Sales → Pre-sales → Product → Onboarding, with handoffs. Earlier handoffs are accepted; Product → Onboarding is draft with the Product task in_progress.
- Organization B: one HR user and one initiative, to prove isolation.
- Due dates are relative to the seed date. All passwords come from SEED_PASSWORD.
- Every dashboard is labelled "Sample data".

## Tests
Each state transition and each protected endpoint gets one allowed and one refused case. Always cover: return without reason, wrong receiver, early task start, cycle, replayed key, reused key with new body, cross-organization access, another employee's review, two simultaneous accepts.

---

# Part B — V2 (PROPOSED unless marked APPROVED; only APPROVED items are buildable)

## B1. Direction
Move from tracking work to helping managers improve how work gets done, in this order: reliable data, then interventions, then optional AI. Operational value must be shown without AI before AI is added.

## B2. Working rules for V2
- Finish each phase with passing tests (V1's 204 tests and every earlier V2 test must still pass, updated only where an approved decision changes them), then stop and report before the next phase.
- Ask before adding a dependency, table, endpoint or notification provider, even inside an approved phase, unless an APPROVED section names it. PROPOSED sections name candidates; they do not approve them.
- V1 stays stable. Do not change V1 behaviour or migrations; add new migrations only.
- If a rule is ambiguous or contradicts another, ask instead of guessing.
- Run the tests before saying something works.

## B3. Phases

| Phase | Scope | AI |
|---|---|---|
| 0. Credible prototype — **done** | Version control: repository and tag `v1-demo` on GitHub. Demo-password feature removed from the frontend. **Scenario seed** (below) with tests. User decisions (2026-12-22): HTTPS, domain, database backups and a staging copy are **not needed** while PeopleFlow is a concept on sample data with no live deployment; revisit before any redeploy for other people or any real data. *Revisited 2026-12-24 for a redeploy shared with other people: the user chose plain HTTP again, on sample data only.* AI provider, processing-region and data-handling due diligence is acknowledged as the user's paperwork, outside the code; no real data is sent, and it blocks nothing before Phase 4. No SSO, HR import or billing. | No |
| 1. Templates and portfolio findings — **APPROVED 2026-12-22, complete** | Versioned initiative templates; deterministic cross-initiative findings (B4) | No |
| 2. Intervention loop — **APPROVED 2026-12-23, complete 2026-12-23** | Action contracts (note, escalate, edit handoff), interventions by HR, owners and managers, computed outcomes, log-only notifier (B5) | No |
| 3. Validation study — **APPROVED 2026-12-23; Part A complete 2026-12-23** | Controlled concept-validation and usability study: synthetic data, consenting evaluators, scripted scenarios, metrics in B8. Not a trial and not users from a target organization unless the user says so (B5a) | No |
| 4. AI explanation, then recommendations | Optional, evidence-checked, human-approved | Yes |
| 5. Development insights | Rule-based, kept apart from staffing and performance decisions | No |

**Scenario seed (Phase 0).** Three or four initiatives from the three use cases (warehouse onboarding and go-live, marketplace or courier integration, fulfilment improvement), with planted problems of known cause: a repeatedly returned handoff, an overdue handoff, two initiatives waiting on the same department, a blocker that stays open, and one initiative with no real delay. Tests assert that the findings match the planted problems.

**Two separate datasets.** *Development scenarios* (the planted problems above) are used to build and test the deterministic findings and to tune prompts. *Evaluation scenarios* are separate variations, written and fixed before prompt tuning, with predefined expected findings and evidence. They are held out: never used to tune a prompt. Limit to state in reports: the AI is tested on data we wrote, so a pass shows it follows our scenarios, not that it works on real operations.

## B4. Phase 1 — templates and portfolio findings (APPROVED 2026-12-22)
Approved by the user on 2026-12-22: decisions D1–D9, the architecture below, and the manager blocker-visibility rule. The full proposal is in git history (`PHASE1_PROPOSAL.md`). The tables, columns and endpoints named here are approved. Anything not named here still needs approval.
Build order: **slice 1a** (templates, create-from-template, planned links, scenario seed, UI), then **slice 1b** (portfolio and visibility). Run the full suite after each slice, and give one report at the end of the phase. Phase 1 has no AI, no notifications, no stored findings and no links between initiatives.

**Decisions**
- **D1.** Templates are seed-only. There are no endpoints or screens to create or edit them; versioning lives in the tables.
- **D2.** Two template roles mapped to the same department gives 422, so every template link stays a cross-department handoff.
- **D3.** Template links are created one at a time through the existing `POST /dependencies`, from a "Planned links" list. No new endpoint.
- **D4.** `GET /portfolio` is for HR and managers; employees get 403.
- **D5.** Findings contain no free text (criteria, return reasons, blocker descriptions) and no person names. Committed hours are the only exception.
- **D6.** Template-step comparison is HR only, and only for a version used by at least 2 active initiatives.
- **D7.** *Repeated returns:* a (giver department → receiver department) pair with at least 2 return events. *Waiting on the same department:* open blockers from at least 2 initiatives with the same resolver department.
- **D8.** The scenario seed is rebuilt from the three templates (below).
- **D9.** `python -m app.seed` always includes Organization C; there is no `--scenarios` flag. The login page lists Organization C as a "Scenario organization" group. Tests call `seed()` and `seed_scenarios()` separately.

**Tables** (new migration only). Each has id, org_id, created_at, `UNIQUE (org_id, id)` and composite foreign keys, as in V1.

| Table | Columns | Constraints |
|---|---|---|
| `initiative_templates` | name, description | `UNIQUE (org_id, name)` |
| `template_versions` | template_id, version (≥ 1) | `UNIQUE (org_id, template_id, version)` |
| `template_tasks` | version_id, position (≥ 1), department_role, title, due_offset_days (≥ 0) | `UNIQUE (org_id, version_id, position)`; `UNIQUE (org_id, version_id, id)`; role and title not empty |
| `template_dependencies` | version_id, predecessor_template_task_id, successor_template_task_id, criteria | `UNIQUE (org_id, predecessor, successor)`; predecessor ≠ successor; foreign keys `(org_id, version_id, step_id)` → `template_tasks (org_id, version_id, id)`, so both steps belong to the same version |

- New nullable columns: `initiatives.template_version_id` and `tasks.template_task_id`, indexed `(org_id, template_version_id)` and `(org_id, template_task_id)`. They are null for V1 data and for tasks the owner adds later.
- A trigger rejects UPDATE and DELETE on all four template tables, as `handoff_events` does; TRUNCATE still works for the seed and tests. A change is a new version, and initiatives keep the version they came from.
- In seeded versions, links form no cycle and the two steps of a link have different roles. Tests check both.

**Create from a template: `POST /initiatives`** (HR only, as in V1) accepts optional `template_version_id`, `department_map` (role → department_id) and `start_date`. Requests without them behave exactly as in V1.
- **404:** the version is not in the caller's organization. A missing version and another organization's version give an identical status and body. V1's 422s for owner, sponsor and departments are unchanged.
- **422 when:**
  - a role is unmapped;
  - the map names a role the version doesn't have;
  - a mapped department is not in the organization;
  - two roles map to the same department;
  - `department_map` or `start_date` is sent without a template;
  - `department_ids` is sent with a template;
  - neither a template nor `department_ids` is sent;
  - `start_date` is before today;
  - the initiative's `due_date` is earlier than `start_date` plus the largest offset. The message names the earliest allowed date.
- `start_date` defaults to the server's local date. It is not stored.
- Each step becomes a task: department from the map, title copied, `due_date` = `start_date` + `due_offset_days`, no assignee, `template_task_id` set. The initiative's departments are the mapped ones. Everything runs in one transaction under the existing idempotency handling.

**Planned links: `GET /initiatives/{id}`** gains two fields, computed and never stored. They are new fields only; no existing field changes.
- `template`: {name, version}, or null.
- `planned_links`: empty for an initiative without a template. Each item has predecessor_task_id, successor_task_id, criteria, due_date (the predecessor task's due date), status and reason.

`status` is the first that applies:
1. `created`: a dependency between the two tasks exists.
2. `not_possible`: V1 would refuse with 409. `reason` is the first that applies:
   - `initiative_completed`
   - `predecessor_completed`
   - `successor_started` (the successor is no longer not_started)
   - `would_cycle` (the successor already leads to the predecessor through existing links)
3. `needs_assignees`: either task has no assignee.
4. `ready`.

`reason` is null except for `not_possible`. The status is advice: V1 still enforces every rule when the owner creates the link.

**`GET /templates`:** HR only (403 otherwise). Returns the caller's organization's templates with their versions, steps and links.

**Seeded templates** (Organization C, version 1). Offsets are days after the start date. The names are generic operations steps, not claims about any company.
- **Warehouse onboarding and go-live**
  - Steps:
    1. Account Management "Hand over signed warehouse scope" (3)
    2. Implementation "Configure warehouse in the platform" (14)
    3. Integration "Connect shipping and ERP integrations" (24)
    4. Warehouse Operations "Validate pick, pack and dispatch flow" (30)
    5. Training "Prepare go-live training" (35)
  - Links:
    - 1→2 "Scope lists sites, sales channels and the go-live date."
    - 2→3 "Platform configuration is complete and documented."
    - 3→4 "Integrations pass an end-to-end test order."
    - 2→5 "Configuration is documented for trainers."
- **Marketplace or courier integration rollout**
  - Steps:
    1. Implementation "Collect channel requirements" (5)
    2. Integration "Build order and label sync" (15)
    3. Warehouse Operations "Test on live orders" (20)
    4. Training "Train warehouse staff on the new channel" (26)
  - Links:
    - 1→2 "Requirements cover order flow, labels, pickup windows and cut-off times."
    - 2→3 "Sync passes the agreed test cases in the test environment."
    - 3→4 "Live-order test results are signed off."
- **Fulfilment improvement**
  - Steps:
    1. Warehouse Operations "Define the improvement measures" (5)
    2. Integration "Expose the data feed" (15)
    3. Training "Publish the operating guide" (25)
  - Links:
    - 1→2 "Measures are defined with formulas and data sources."
    - 2→3 "Data feed is live and documented."

**Portfolio: `GET /portfolio`.**
- Covers active initiatives of the caller's organization.
- Computed on request and never stored.
- Labelled "Sample data".
- "Today" is the server's local date, and "overdue" means what it means in V1.
- Every list is alphabetical (template steps by position) and never ranked by size.

| Finding | Definition | Each item shows (HR view) |
|---|---|---|
| Waiting on a department | Open blockers grouped by resolver department. A group is *shared* when its blockers come from at least 2 initiatives. | Department; open blockers; per blocker: initiative, blocked task title, days open |
| Repeated returns between departments | Return events on handoffs in active initiatives, by (giver task's department → receiver task's department). Listed at 2 or more events. | Both departments; return events; handoffs returned; handoffs still unaccepted; initiatives |
| Overdue handoffs | Unaccepted handoffs past their due date | Initiative; both departments and task titles; days overdue; whether the successor task is also overdue |
| Template steps (HR only) | Each version used by at least 2 active initiatives. Per link: initiatives where it was created, handoffs returned at least once, return events, overdue now. Per step: tasks overdue now, tasks completed after their due date. | Template, version, step or link, counts |
| Committed hours | Sum of `hours_per_week` over a person's **accepted** participations in active initiatives | Person (name, department); total a week; each initiative with its hours. Sorted by name; no thresholds, colours or "overloaded" labels |

**Who sees what.** The backend query enforces this, with a separate response model for managers. A field a manager may not see is absent from the JSON, not null.
- **HR:** everything in the organization.
- **Manager:** only items their department takes part in: a blocker it resolves or whose blocked task is its own, or a return pair or overdue handoff where it is giver or receiver. Nothing else appears, not even as a count.
  - Their own side is shown in full: their own task titles, initiative title, dates and counts.
  - The other side shows only the department's name, a status and counts: no task title, person or free text.
  - **Blockers:** if the blocked task is their department's, its title is shown. If their department only resolves the blocker, they see the initiative, the blocked task's department, its status and days open, but not the task title.
  - No blocker description or other free text, ever.
  - Committed hours only for their direct reports (`users.manager_id`).
  - No template-step finding.
- **Employee:** 403.
- **Other organizations:** nothing.

A department appearing in several initiatives is **not** evidence of overload: never label a person or department "overloaded". No employee ranking. Opening a record still goes through V1's permissions.

**Scenario seed (D8).**
- Organization C gets the three templates, with departments named like the roles.
- The five scenario initiatives are built from the templates, keeping Phase 0's planted problems:
  - Client Alpha (warehouse): link 2→3 returned twice, so **stalled**.
  - Marketplace rollout (integration): link 2→3 overdue and its successor overdue, so **stalled**.
  - Courier rollout (integration): open blocker on step 3, resolver Integration, so **at risk**.
  - Client Beta (warehouse): open blocker on step 5, resolver Integration, so **at risk**.
  - Dispatch SLA (fulfilment): one blocker resolved in 5 hours, so **on track**.
- Record keys are names, not list positions.
- Committed hours come only from records. The Integration employee has five accepted participations of 6 hours (30 a week), each with an assigned task in that initiative.
- Tests compare the Portfolio figure with an independent SUM, and check that every accepted participation in Organization C has an assigned task.

**Frontend.**
- **New-initiative form:** an optional template picker. Role → department pickers are prefilled only on an exact name match, and HR confirms each one. A start date field.
- **Initiative page:** "From template: name, version", and a Planned links list with the reason in words. The owner's "Create link" opens the existing link form prefilled with criteria and due date, which the owner can change. Others see the list read-only.
- **Portfolio page:** a nav link for HR and managers, the five sections, "Sample data", and factual wording only.
- **Login page:** an Organization C group.

**Tests** (real PostgreSQL).
- One allowed and one refused case for each endpoint and rule, including every 422 above.
- The identical 404 for missing and foreign versions.
- Idempotency: a replay creates no duplicate tasks, and the same key with a new body gives 422.
- Template tables reject UPDATE and DELETE.
- A version 2 leaves an initiative made from version 1 unchanged.
- Planned-link transitions, and each precedence overlap.
- Portfolio findings match the planted scenarios.
- Manager visibility: the serialised JSON contains none of the other side's titles and no free text.
- Isolation, and completed initiatives are excluded.
- Regression: the 212 existing tests pass, with Phase 0's scenario tests updated per D8, and `npm run build` passes.
- Mutation checks: removing the manager department filter, the distinct-department check or the immutability trigger must each make a test fail.

**Not in Phase 1:** template authoring, comparisons across template versions, automatic link creation, links between initiatives, availability or overload conclusions, rankings, stored findings, notifications, AI.

## B5. Phase 2 — action contracts and interventions (APPROVED 2026-12-23; complete 2026-12-23)
Approved by the user on 2026-12-23 after two team reviews: decisions P2-D1–P2-D14 below, including the review corrections and clarifications. The full proposal is in git history (`PHASE2_PROPOSAL.md`). The table change, endpoint and fields named here are approved. Anything not named here still needs approval.

**Closure (2026-12-23).** The user accepted Phase 2 after the end-of-phase report: slices 2a and 2b built, 310 backend tests passing, mutation and browser checks passing. Decisions made at closure, reflected below:
- **Ownership grants `edit_handoff` whatever the account role.** An HR user who owns the initiative may edit its handoffs; being HR alone, or a manager or employee without ownership, does not.
- **Permission and the role snapshot are separate.** The matrix decides whether the actor may act. `actor_role` always follows the priority HR > owner > manager, so an HR owner's edit is recorded as `hr` (label "HR").
- **Edit versus submit:** the concurrency test wording is corrected (see Tests), because V1's submit stays unchanged.
- **Portfolio finding ids:** the Phase 1 compatibility clarification under API.
Build order: **slice 2a** (migration 0003, `note`, `escalate`, the log notifier, outcomes, the endpoint and fields, the seed, screens), then **slice 2b** (`edit_handoff`). Run the full suite after each slice and give one report at the end of the phase. Phase 2 has no AI, no real notifications, no approval workflow, no real data and no actions beyond the three below.

The loop: **finding (Phase 1) → intervention by an authorised person (recorded) → outcome (computed from actual record transitions, never assumed)**.

**Action contracts.** Each action is a named contract. The person allowed to act also approves it (P2-D1): there is no request-then-approve step in Phase 2. The proposed → approved state machine belongs to AI recommendations (B6).

| | `note` | `escalate` | `edit_handoff` |
|---|---|---|---|
| Valid target | Open blocker or unaccepted handoff | Open blocker only | Handoff in `draft` or `returned` only |
| Who may act | See the permission matrix | See the permission matrix | Initiative owner |
| Preconditions, rechecked inside the transaction under lock | Initiative active; target open; actor in scope | As for `note`; no earlier escalation of this blocker by this actor | Initiative active; handoff `draft` or `returned`; valid fields |
| Service | `services/interventions.py` | `services/interventions.py`, then the notifier after commit | `services/interventions.py`, conditional update on `handoffs` |
| Idempotency | Existing `idempotency.execute` | Same; a replay sends nothing | Same |
| Outcome evidence | Target's transition timestamps | Blocker's `resolved_at` | Handoff's accept event |
| State changed meanwhile | 409, nothing recorded | 409, nothing recorded or sent | 409, nothing recorded |

- Reassigning a task is not an intervention: the owner reassigns through V1's `PATCH /tasks/{id}` as today.
- Only `services/interventions.py` inserts intervention rows, the seed included.

**Permission matrix** (server-side, for the specific record; no V1 permission is widened). If the actor qualifies under more than one column, the first matching column from the left decides `actor_role` (HR > owner > manager). Permission and `actor_role` are separate: a cell grants or refuses the action, and the snapshot priority never widens or narrows it.

| Action | HR | Initiative owner | Manager | Employee |
|---|---|---|---|---|
| `note` | Any active initiative in the organization | Their own initiatives | Items that involve their department (Phase 1's `_involving` scope) | 403 |
| `escalate` | Any open blocker | Blockers in their own initiatives | A blocker on their own department's task whose resolver is another department | 403 |
| `edit_handoff` | 403, unless they own the initiative: then allowed through ownership and recorded as `hr` | Handoffs in their own initiatives | 403 | 403 |

**Rules**
- **Escalation recipients (P2-D4).** Every manager of the resolver department under V1's rule (role `manager`, `department_id` equal to the department), excluding the actor.
  - The response carries `recipient_user_ids`.
  - If there is no manager, or the actor is the only one: the escalation is still recorded, the response returns `recipient_user_ids: []` and `recipients: "none"`, and the notifier is not called.
  - The screen says **"Escalation recorded"**, never "Manager notified".
  - Nobody is designated as a department's manager (B10 item 2 stays open).
- **Notifier (P2-D5).** It has one method, `send(recipient_user_ids, kind, record_ids)`.
  - The only implementation writes one structured log line with user and record ids only: no emails, names or note text.
  - It runs **after commit**, so a rolled-back action notifies nobody. An idempotent replay returns the saved response and sends nothing.
  - Best effort, no retries. **If the notifier fails after commit, the API still returns 201 with the recorded intervention.** The failure is logged separately and the intervention record is not changed.
  - No response field or screen implies delivery.
  - No provider, queue or outbox.
- **Append-only (P2-D6).** A trigger rejects UPDATE and DELETE on `interventions`; TRUNCATE still works. A correction is a new note.
- **Escalation concurrency (P2-D7).** At most one escalation per blocker per actor (a second gives 409). Inside the transaction, in V1's lock order:
  1. lock the blocked task row `FOR UPDATE`;
  2. lock the blocker row `FOR UPDATE` and recheck that `resolved_at` is null (409 otherwise);
  3. check for an earlier escalation by this actor (409);
  4. insert.

  V1's blocker resolution locks the same task row first, so the two serialise and V1 is unchanged. `note` on a blocker takes the same locks.
- **Handoff edits (P2-D8).**
  - Order: lock the giver task row; `SELECT` the handoff `FOR UPDATE`, reading **both** previous criteria and previous due date; then `UPDATE handoffs SET criteria, due_date WHERE id AND org_id AND status IN ('draft','returned') RETURNING`. No row gives 409.
  - Never while `submitted` or once `accepted`.
  - At least one field must change; criteria must not be empty; the due date must not be in the past. Otherwise 422.
  - Both previous values are stored even if only one field changes.
  - `handoff_events` and its constraint are unchanged. `note` on a handoff takes the same locks.
- **Several interventions on one handoff.** Each intervention keeps its own `created_at` and, for edits, its own previous-value snapshot. There is no shared lifecycle per intervention.
  - The edited due date changes the handoff's current overdue status from then on.
  - It never rewrites an earlier intervention's snapshot.
- **Outcomes (P2-D9).** Computed on every request and never stored. All timestamps are PostgreSQL `timestamptz` (`now()`), and differences are computed in UTC.
  - Blocker: `resolved_at − intervention.created_at` → "Resolved N days after the intervention". Otherwise "Still open, N days after the intervention".
  - Handoff: the **first** `accept` event created after `intervention.created_at` (there is at most one, because accepted is final) → "Accepted N days after the intervention". Otherwise "Still unaccepted", plus "overdue" when it is past its current due date by the server's local date, as in V1.
  - Each intervention on the same handoff measures from its own `created_at` to that same acceptance event.
  - "N days" is whole elapsed days, rounded down; under one day it shows "less than a day".
  - Always "after", never "by" (no control group). Outcomes are never added up into a success rate.
- **Visibility (P2-D10).**

  | Viewer | Sees |
  |---|---|
  | HR, the initiative owner, the author | Everything: action, target, date, author name, note, previous values, outcome |
  | Other readers of the initiative (participants) | Action, target, date and outcome only; never the note, author name or previous values |
  | A manager in the Portfolio | Their own interventions in full. Others on items that involve their department: action, date, the author's role label and outcome, with no note and no name. Other departments' task titles stay hidden, as in Phase 1. |
  | Employees | 403 on the Portfolio, as in Phase 1 |

  Role labels ("HR", "Owner", "Integration manager") come from the stored snapshot, never from the user's current role or department. With no stored department the label is "Manager".
- **No effect on findings (P2-D14).** Phase 1 finding definitions, V1 health and every metric stay as they are. Interventions appear only in the new `interventions` fields. A finding disappears only when its underlying record changes.

**Migration `0003`** (`down_revision = '0002'`; checked against the repository: `0001` → `0002` (Phase 1), single head `0002`). It reshapes the empty, unused `interventions` table and edits no earlier migration:
- rename `hr_user_id` to `actor_id`;
- add `actor_role` (`hr`, `owner`, `manager`) and nullable `actor_department_id` (composite FK to `departments`), both a snapshot at the time of the action;
- add `action` (`note`, `escalate`, `edit_handoff`);
- add `previous_criteria` and `previous_due_date`;
- check constraints:
  - the existing exactly-one-target check stays;
  - `escalate` requires `blocker_id`;
  - `edit_handoff` requires `handoff_id`;
  - both previous values are non-null for `edit_handoff` and null otherwise;
  - the note is non-empty for `note` and `escalate`, and optional for `edit_handoff`;
- indexes `(org_id, blocker_id)` and `(org_id, handoff_id)`;
- the append-only trigger.

Target state ("open", "draft or returned") is checked by the service under lock, not by constraints.

**API (P2-D12)**
- `POST /initiatives/{id}/interventions`, with an Idempotency-Key.
  - Body: `action`, `handoff_id` or `blocker_id`, `note`; for `edit_handoff`, optional `criteria` and `due_date`.
  - 201 with the intervention, and for `escalate` also `recipient_user_ids` and `recipients`.
  - 404, identical in status and body, for a target that is missing, in another organization or in another initiative.
  - 409 for a completed initiative, a resolved blocker, an accepted handoff, a submitted handoff (edit) or a repeat escalation.
  - 422 for invalid input or an invalid action–target combination.
- `GET /initiatives/{id}` gains `interventions` (a new field only), filtered by the visibility rules.
- `GET /portfolio` gains `interventions` on active initiatives: HR sees all; a manager sees their own and those on items involving their department.
- **Phase 1 compatibility clarification (accepted by the user on 2026-12-23).** Each Portfolio finding item about one blocker or one handoff gains its id (`blocker_id` or `handoff_id`), so the Intervene button can name its target. The change is additive only:
  - the id is a reference for the approved actions, not a permission: the backend still checks organization, initiative, target type and the actor's permission for that record;
  - a manager receives ids only for items already in their Phase 1 scope, and no other department's task title, person or free text is added;
  - aggregate items (return pairs, template steps, committed hours) get no id.

**Seed (P2-D13).** Organization C gains one HR note on Client Alpha's twice-returned handoff, and one escalation of the courier rollout blocker by the Warehouse Operations manager. Both are written through the service. Phase 1 finding tests stay unchanged.

**Frontend.**
- Portfolio: an "Intervene" button on blocker and handoff items for those allowed to act, and an Interventions section with outcomes.
- Initiative page: an Interventions section after Blockers, and "Edit criteria or due date" for the owner on draft and returned handoffs (slice 2b).
- Factual wording only; "Sample data" on every screen.

**Tests** (real PostgreSQL).
- Permissions and errors:
  - one allowed and one refused case per action and per row of the permission matrix;
  - the identical 404;
  - every 409 and 422 above.
- Idempotency: a replay creates no second row and sends no second notification; the same key with a new body gives 422.
- Concurrency:
  - two simultaneous escalations, one of which gets 409;
  - an escalation racing resolution: never an escalation recorded on a resolved blocker;
  - an edit racing the giver's submit (corrected at closure): the two serialise through the agreed locking and conditional-update rules. If the submit happens first, the edit receives 409 and records nothing. If the edit happens first, it succeeds and the submit may then succeed against the edited handoff. No edit can modify a submitted handoff, and no successful edit is lost.
- Notifier:
  - recipients exclude the actor;
  - both empty-recipient cases;
  - a failing notifier still returns 201 and leaves the record unchanged;
  - a rolled-back action logs nothing.
- Constraints and records:
  - direct inserts of invalid action–target combinations, or of edits missing a previous value, are rejected;
  - both previous values are stored for a single-field edit;
  - the role and department snapshot is unchanged after the user's row changes;
  - the append-only trigger rejects UPDATE and DELETE.
- Outcomes:
  - every wording;
  - several interventions on one handoff measured against the same first acceptance;
  - an edited due date changes current overdue status but not earlier snapshots.
- Visibility: the serialised JSON for participants and managers carries no hidden note, name, previous value or other-side title.
- No effect on findings: health, dashboard and Portfolio findings are identical before and after interventions.
- Regression: the 254 existing tests pass, and `npm run build` passes.
- Mutation checks: each of these must make a test fail:
  - removing the manager scope check;
  - removing the handoff edit's status condition;
  - removing the escalation lock or recheck;
  - removing the action–target constraint.

**Not in Phase 2:**
- an approval workflow;
- real email, Teams or Slack;
- designating a department's manager;
- reassignment as an intervention;
- automatic or suggested actions;
- AI;
- stored outcomes or success rates;
- causal claims;
- real employee data;
- an "Escalated to you" section on My work (deferred until a real notification mechanism is considered).

## B5a. Phase 3 — concept-validation and usability study (APPROVED 2026-12-23; Part A complete 2026-12-23)
Approved by the user on 2026-12-23 after one review: decisions P3-D1–P3-D7 accepted and two clarifications incorporated. The full proposal is in git history (`PHASE3_PROPOSAL.md`). Numbered B5a so that existing references to B6–B10 stay valid. The commands, files and tests named here are approved; anything not named still needs approval. Baseline: Phase 2 closed at `02682e5`, 310 backend tests.

**Part A closure (2026-12-23).** The user accepted Part A after the end-of-Part-A report: slices 3a, 3b and 3c built, the full backend suite passing with the 310 earlier tests unchanged, every mutation check caught, and the pilot dry run passing. Decisions made at closure, reflected below:
- **The interventions usefulness rating is descriptive only.** The usefulness threshold applies to the four finding types. The interventions rating is reported as its median, distribution and comments, with no pass or fail. No threshold is added after responses are seen.
- **"Target finding gone"** means the target blocker was resolved, or the target handoff accepted, after the intervention: Phase 2's outcome evidence. It measures a later state change, not causation.
- **Re-seeding** may disable the append-only triggers only inside the same transaction as the deletes, so that a failure before commit rolls back both the rows and the triggers. Tests cover the failure path and the successful restoration.
- **Private materials** (answer key, facilitator card, final protocol, raw sheets) are kept by the user in a private local folder outside the repository: on an encrypted device where available, with an encrypted backup, and open only to the user and authorised facilitators. Not in a public repository or an ordinary cloud-sync folder.
- **No mid-study changes.** The protocol, tasks, questionnaire, answer key and thresholds are frozen and dated before the first counted session and are not changed once data collection begins, even if an evaluator struggles; the difficulty is recorded as a finding.
- **The pilot's wording defect** (the manager Portfolio puts "a" before a department name that starts with a vowel) stays unchanged during the study and needs a separately approved correction. *Approved by the user and fixed on 2026-12-24, before any study session.*

**Question.** The tests show that the rules hold. Phase 3 asks whether people who did not build PeopleFlow can name the cause of each planted problem from the Portfolio, record the right intervention, read an outcome without taking it as a causal claim, and understand manager visibility. It also asks whether they find each kind of finding useful. This is the evidence B1 requires before AI is considered.

**Two parts.** **Part A**, the study kit, is built and verified by Claude Code. **Part B**, the study itself, is run by the user with consenting evaluators. Claude Code does not run sessions with people.

**Decisions**
- **P3-D1 Local sessions.** In person is simplest. A remote evaluator must operate the application, not watch: the session uses a screen-sharing tool that gives the evaluator remote control of the facilitator's local study environment. Nothing is deployed, and the Phase 0 HTTPS and access decisions stay closed.
- **P3-D2 New scenario variation**, not Organization C, whose answers are published and rehearsed in demos.
- **P3-D3 Facilitator measurement only.** No in-app telemetry, tracking, recording or analytics.
- **P3-D4 5 to 8 evaluators**: consenting adults with HR, people-manager or operations-coordination experience, recruited by the user. Not staff of a target organization unless the user says so.
- **P3-D5 Thresholds** as below, fixed and dated before the first counted session and never changed afterwards.
- **P3-D6 Private materials.** The answer key, the facilitator card and raw sheets stay outside the public repository. Only aggregate, anonymised results may be committed, after the user reviews them.
- **P3-D7 Consent** is written by the user. The study proceeds only with informed, voluntary participation. No compliance claim is made; legal review if in doubt.

**Part A deliverables** (slices in this order; full suite and build after each; one report at the end of Part A):
- **Slice 3a: study variation and seeding.**
  - New scenario set from the three existing templates, with generic names only. Planted problems:
    1. a handoff returned twice between a pair other than Implementation → Integration;
    2. an overdue handoff whose successor task is also overdue;
    3. two initiatives with open blockers resolved by the same department R, other than Integration;
    4. one initiative with no real delay;
    5. the two seeded interventions defined below.
  - `python -m app.study_seed --sessions N` creates N identical organizations, "Study S01" to "Study S0N", with pseudonymous accounts in the `.study.example` domain. Running it again replaces only study organizations. `python -m app.seed`, Organizations A to C and the login page's demo list are unchanged.
- **Slice 3b: read-only metrics.** `python -m app.study_metrics --org S01` prints the B8 record-based metrics as JSON and as a Markdown table. It is a script, not an endpoint, and it never writes.
- **Slice 3c: documents, private materials and pilot.**
  - Documents: `STUDY_PROTOCOL.md`, `STUDY_FACILITATOR_GUIDE.md`, `STUDY_TASKS.md`, `STUDY_QUESTIONNAIRE.md`, `STUDY_RESULTS_TEMPLATE.md`.
  - The answer key and facilitator card are written outside the repository.
  - A pilot dry run of the whole facilitator script in a headless browser on a fresh study organization. Pilot data is never counted.

**Session personas and seeded interventions (clarification 1).** Fixed by the seed so every scripted step can be executed:

| Item | Definition |
|---|---|
| Shared resolver department R | Resolves blocker X (initiative X) and blocker Y (initiative Y) |
| Step 5 persona | Manager of the department whose task carries blocker X; not R, and not the owner of initiative X. Expected action: escalate |
| Step 6 persona | Owner of the initiative with the twice-returned handoff (status `returned`, giver task in progress). Expected action: edit criteria |
| Step 7 persona | Manager of R: reads what they can and cannot see |
| Step 8 counterpart | The facilitator, as R's manager, resolves blocker X; the evaluator reads the outcome |
| Seeded intervention 1 (open) | Escalation of blocker **Y** by the **owner of initiative Y** |
| Seeded intervention 2 (resolved) | HR note on the no-delay initiative's blocker, recorded before it was resolved |

No seeded escalation is by the step 5 persona or on blocker X, so the evaluator's escalation is never refused as a duplicate. Nothing is seeded on the twice-returned handoff.

**Session (about 60 minutes).** Consent outside the app and a scripted 2-minute introduction, then:
- as HR (steps 1 to 4), find:
  - the department two initiatives wait on;
  - the repeatedly returned handoff and its pair;
  - an overdue handoff holding up the next task;
  - the initiative with no real delay;
- steps 5 to 8 as in the table;
- the questionnaire.

The facilitator plays every counterpart from the script.

**Private answer key (clarification 2).**
- No test, script or document in the repository reads the answer key or facilitator card, refers to their location, or needs them.
- The tests assert the scenario facts directly from the seed and the API.
- `STUDY_TASKS.md` and `STUDY_FACILITATOR_GUIDE.md` contain no answers and no study account names; the guide refers to targets by step only. A test enforces this.
- Residual risk: the public seed code and tests describe the planted problems. The protocol does not point evaluators to the repository, asks them not to look the project up, and the report records anyone who had seen it.

**Metrics**
- **Record-based (B8), per study organization at session end:**
  - time a handoff stays unaccepted (first `submit` to `accept`, or to session end);
  - return events per handoff, and handoffs returned at least once;
  - blocker open time (`resolved_at − created_at`, or open at session end);
  - interventions whose target finding is gone at session end, worded "after", never "because";
  - "proposed interventions managers accept" is reported as **not applicable** until Phase 4, with nothing standing in for it.
- These figures describe the scenario and the scripted moves; they are not evidence that behaviour improved.
- **Observed and questionnaire measures:**
  - cause identification per planted problem: correct, partly correct or incorrect, by criteria in the key;
  - task success for steps 5 and 6: without help, with help, or not completed; plus time on task and help requests;
  - comprehension in steps 7 and 8, including whether the outcome was read as causal;
  - a 5-point usefulness rating per finding type and for interventions;
  - the 10-item System Usability Scale.

**Thresholds** (80% means at least ⌈0.8 × N⌉ of N counted evaluators: 5 → 4, 6 → 5, 7 → 6, 8 → 7):
- each planted problem's cause identified correctly by at least ⌈0.8N⌉;
- steps 5 and 6 completed without help by at least ⌈0.8N⌉;
- outcome read as causal by at most 1;
- usefulness median at least 4 of 5 for each of the four finding types (the interventions rating is descriptive only);
- System Usability Scale mean at least 68.

Every percentage is reported with its numerator and denominator. Every result is reported, including misses; a miss is a finding, not a reason to re-run.

**Tests for Part A** (real PostgreSQL):
- Planted problems and seeding:
  - each planted problem appears in the Portfolio as defined, and the no-delay initiative has no finding;
  - study organizations are identical and isolated from Organizations A, B, C and from each other;
  - re-seeding replaces only study organizations;
  - the seed contains pseudonymous names and the `.study.example` domain only.
- Metrics script:
  - its output matches independent SQL;
  - it writes nothing (row counts before and after).
- **Session executability:** on a fresh study organization:
  - the step 5 escalation gives 201 with non-empty recipients and no duplicate refusal;
  - the step 6 edit gives 201;
  - the counterpart moves succeed;
  - after step 8 the evaluator's escalation reads "Resolved … after the intervention" while seeded intervention 1 stays open.
- **No answers in the public documents** (as above).
- **Regression:** the 310 existing tests pass unchanged, and `npm run build` passes.
- **Mutation checks**, each of which must make a test fail:
  - removing a planted problem;
  - changing a metric definition;
  - dropping the org filter in `study_metrics`.

**Limits every report states.**
- The data is synthetic and written by the builders, the sample is small, evaluators are not real users, and the facilitator played every counterpart.
- A successful study supports one claim only: a small group of evaluators could understand and use this prototype under controlled conditions.
- It does not establish product-market fit, operational improvement, causation by interventions, or demand from any organization.

**Not in Phase 3:**
- AI;
- real employee data;
- users from a target organization (unless the user says so);
- new product features or any change to Phase 0–2 behaviour, wording or migrations; defects found during the study are recorded and fixed only through a separately approved change;
- new tables, endpoints or dependencies;
- deployment;
- evaluator identities in the app or the repository;
- recording;
- using the study variation as the Phase 4 held-out AI evaluation set, unless the user decides so later.

## B6. Phase 4 — AI (PROPOSED; optional, off by default)
**Boundaries**
- The model has no tools and no database access. It receives a numbered set of records and returns structured output only.
- Retrieval uses the authenticated organization and the caller's permissions. Reflection and review text is never sent.
- Names are replaced by labels (for example "Employee E3, Pre-sales") before sending and mapped back after. Free text such as blocker descriptions is treated as untrusted data, never as instructions, and may still contain names; users are told this.
- Structured output is validated. Every cited record ID must be one that was supplied; otherwise the answer is rejected.
- Timeouts and bounded retries. If AI fails or is switched off, every other feature works unchanged.
- Log model identifier, prompt version and evaluation results.
- No real data goes to an AI provider until the user approves the provider, region and data handling in writing.

**Each finding states:** observed fact, possible explanation, missing information, and a qualitative support level. The level is not a probability: *high* = the cited records directly support the explanation; *medium* = they support a plausible explanation but leave gaps; *low* = insufficient evidence. Evidence and missing information are always shown next to it.

**Candidate tables (minimum data only):** `ai_analysis_runs`, `ai_findings`, `ai_recommendations`. These are an audit record. They are never read back as current state.
- **Stored:** the source record IDs, model identifier, prompt version, the validated structured response, the evaluation result and the status.
- **Not stored:** raw free text, names, reflection or review text. If a redacted input snapshot is kept at all, it is the pseudonymised version only.
- Retention period and deletion rules are decided and approved before any persistence is implemented.

**Recommendation state machine (separate from the intervention record):**
proposed → approved → executed, or → failed; proposed → rejected; proposed → stale.
- Each change is a conditional update; no row means 409.
- At approval, re-run the finding. If it no longer holds, the recommendation becomes stale and nothing executes.
- Approval runs the matching action contract through its existing service. AI recommends; an authorised human decides.
- Recommendations may name only actions from the allowed list in B5.

**No agent in V2.** Revisit only if a measured comparison shows an agent beats the plain pipeline.

## B7. Phase 5 — development insights (PROPOSED)
Rule-based only: filter by manager-confirmed skill and show the evidence behind it. Order alphabetically; no scores, rankings or "best candidate". Suggestions are limited to development opportunities an employee may choose to explore, never assignment, staffing or performance decisions. Reflection and review text stays out of AI. Before real data is ever used, employees must be told that completed-work evidence may be used for development suggestions, and legal review is required (see Product status).

## B8. Evaluation and release gates (proposed targets, to be calibrated)
**Validation study metrics (from records):** time a handoff stays unaccepted; how often handoffs are returned; how long blockers stay open; how many proposed interventions managers accept; how often a finding is gone after intervention; whether managers rate findings useful. These show usefulness in the study; they do not prove an intervention caused an improvement or that the problem exists at any organization.

**Release gates**
- 100%: organization-isolation, permission and unauthorised-action tests.
- 100%: deterministic findings match the planted scenarios (a rule either matches its definition or is a bug).
- 100%: AI answers cite only supplied record IDs (automatic check).
- At least 90%: AI explanations judged supported by their cited records on the held-out evaluation set, with these conditions: a minimum set size fixed before the first run (proposed: at least 30 cases covering every scenario category below); at least two reviewers per judgment, with disagreements adjudicated; results reported per scenario category; every unsupported claim listed, not just the percentage. A pass on a small synthetic set is evidence of prototype behaviour, not production readiness.
- Zero critical unsupported recommendations on the evaluation set.
- All V1 and V2 backend tests pass; no regression in existing frontend flows.
- AI evaluation scenarios: one overdue handoff; a repeatedly returned handoff; a shared blocker; several independent delays; no real delay; insufficient information.
- Action-execution tests: unauthorised manager, wrong organization, stale state, duplicate approval, concurrent change, missing input, failed downstream operation.

## B9. Out of scope for V2
Links between initiatives, agents, SSO, HR-system import, billing and client onboarding, real employee data, capacity or overload conclusions, employee rankings or scores, microservices, queues.

## B10. Open decisions
1. Email provider and delivery semantics, later Teams or Slack.
2. How a department's responsible manager is designated. *Decided 2026-12-23 for Phase 2:* no approval step (the authorised actor acts), and escalation goes to every manager of the resolver department (B5).
3. AI provider, region, data handling and retention (only if real data is ever approved).
4. *Decided 2026-12-22:* the Phase 1 template tables are approved (B4).
5. Minimum evaluation-set size and reviewers for Phase 4.
