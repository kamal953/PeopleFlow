# PeopleFlow — specification (V1 baseline + V2 roadmap)

> **Status of this file.** Approved by the user on 2026-12-22 as Claude Code's instructions. Part A is the built V1 and stays unchanged. Part B is the V2 roadmap: approving this file does **not** approve building any Part B feature.
> Items in Part B are marked **PROPOSED** or **APPROVED** (Phase 1, B4, was approved on 2026-12-22). A PROPOSED item becomes buildable only when the user marks it **APPROVED**, and each phase still ends with passing tests and a report before the next starts. Do not expand the product scope on your own.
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
- interventions: initiative_id, handoff_id or blocker_id, hr_user_id, note. **The table exists in migration 0001 but nothing reads or writes it: no service, endpoint or UI is built.** Phase 2 adds those.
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

Not built in V1: `POST /initiatives/{id}/interventions` (see Part B, Phase 2).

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
| 0. Credible prototype — **done** | Version control: repository and tag `v1-demo` on GitHub. Demo-password feature removed from the frontend. **Scenario seed** (below) with tests. User decisions (2026-12-22): HTTPS, domain, database backups and a staging copy are **not needed** while PeopleFlow is a concept on sample data with no live deployment; revisit before any redeploy for other people or any real data. AI provider, processing-region and data-handling due diligence is acknowledged as the user's paperwork, outside the code; no real data is sent, and it blocks nothing before Phase 4. No SSO, HR import or billing. | No |
| 1. Templates and portfolio findings — **APPROVED 2026-12-22** | Versioned initiative templates; deterministic cross-initiative findings (B4) | No |
| 2. Intervention loop | Action contracts, interventions by HR and managers, outcome check, notifier interface | No |
| 3. Validation study | Controlled concept-validation and usability study: synthetic data, consenting evaluators, scripted scenarios, metrics in B8. Not a trial and not users from a target organization unless the user says so. | No |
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

## B5. Phase 2 — action contracts and interventions (PROPOSED)
Every allowed action is a named contract that defines:
1. Who may request it and who may approve it.
2. Preconditions and permission checks, re-checked at execution time.
3. The single business service that executes it (existing service where one exists).
4. Idempotency behaviour (Idempotency-Key as for every write).
5. The evidence that confirms the outcome.
6. What happens if the state changed before approval (409; nothing executed).

Candidate actions (each still needs its own approval): reassign a not-started task (exists today); edit criteria or due date of an unaccepted handoff (new); escalate an open blocker to its resolver department's manager (record plus notification); record a decision note.

- **"Manager of a department."** V1's rule (`services/blockers.py`): any user with role `manager` and `department_id` equal to the department. V1 does not designate one manager per department, and `users.manager_id` is an employee's own manager, not the department's. Escalation therefore goes to the managers of the resolver department, or to a manager that HR designates if the user approves a way to record that (PROPOSED, not decided).
- The interventions table currently records an HR user only. Allowing managers needs a change (for example `actor_id` plus actor role); this is a PROPOSED migration.
- **Notifier interface.** Email first, behind an interface. The first implementation only writes to the log: best-effort, no retries, no delivery guarantee, and a failure never fails the business action. No provider is chosen and nothing is sent until the user approves a provider and delivery semantics. No queue or outbox.
- **Outcome check.** After an action, compute from records whether the original finding still holds. Say "resolved after intervention", never "resolved by intervention" (no control group).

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
2. Who may approve each action (HR only, or managers for their own scope), and how a department's responsible manager is designated.
3. AI provider, region, data handling and retention (only if real data is ever approved).
4. *Decided 2026-12-22:* the Phase 1 template tables are approved (B4).
5. Minimum evaluation-set size and reviewers for Phase 4.
