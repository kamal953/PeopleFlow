# PeopleFlow — specification (V1 baseline + V2 roadmap)

> **Status of this file.** Approved by the user on 2026-12-22 as Claude Code's instructions. Part A is the built V1 and stays unchanged. Part B is the V2 roadmap: approving this file does **not** approve building any Part B feature.
> Items in Part B are marked **PROPOSED**. A PROPOSED item becomes buildable only when the user marks it **APPROVED**, and each phase still ends with passing tests and a report before the next starts. Do not expand the product scope on your own.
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

# Part B — V2 (all PROPOSED; nothing here is buildable until marked APPROVED)

## B1. Direction
Move from tracking work to helping managers improve how work gets done, in this order: reliable data, then interventions, then optional AI. Operational value must be shown without AI before AI is added.

## B2. Working rules for V2
- Finish each phase with passing tests (V1's 204 tests must still pass), then stop and report before the next phase.
- Ask before adding a dependency, table, endpoint or notification provider, even inside an approved phase. This draft names candidates; it does not approve them.
- V1 stays stable. Do not change V1 behaviour or migrations; add new migrations only.
- If a rule is ambiguous or contradicts another, ask instead of guessing.
- Run the tests before saying something works.

## B3. Phases

| Phase | Scope | AI |
|---|---|---|
| 0. Credible prototype — **done** | Version control: repository and tag `v1-demo` on GitHub. Demo-password feature removed from the frontend. **Scenario seed** (below) with tests. User decisions (2026-12-22): HTTPS, domain, database backups and a staging copy are **not needed** while PeopleFlow is a concept on sample data with no live deployment; revisit before any redeploy for other people or any real data. AI provider, processing-region and data-handling due diligence is acknowledged as the user's paperwork, outside the code; no real data is sent, and it blocks nothing before Phase 4. No SSO, HR import or billing. | No |
| 1. Templates and portfolio findings | Versioned initiative templates; deterministic cross-initiative findings | No |
| 2. Intervention loop | Action contracts, interventions by HR and managers, outcome check, notifier interface | No |
| 3. Validation study | Controlled concept-validation and usability study: synthetic data, consenting evaluators, scripted scenarios, metrics in B8. Not a trial and not users from a target organization unless the user says so. | No |
| 4. AI explanation, then recommendations | Optional, evidence-checked, human-approved | Yes |
| 5. Development insights | Rule-based, kept apart from staffing and performance decisions | No |

**Scenario seed (Phase 0).** Three or four initiatives from the three use cases (warehouse onboarding and go-live, marketplace or courier integration, fulfilment improvement), with planted problems of known cause: a repeatedly returned handoff, an overdue handoff, two initiatives waiting on the same department, a blocker that stays open, and one initiative with no real delay. Tests assert that the findings match the planted problems.

**Two separate datasets.** *Development scenarios* (the planted problems above) are used to build and test the deterministic findings and to tune prompts. *Evaluation scenarios* are separate variations, written and fixed before prompt tuning, with predefined expected findings and evidence. They are held out: never used to tune a prompt. Limit to state in reports: the AI is tested on data we wrote, so a pass shows it follows our scenarios, not that it works on real operations.

## B4. Phase 1 — PROPOSED additions
- **Templates (new tables, versioned).** A template has versions. A version lists departments, tasks and dependencies with handoff criteria. Creating an initiative from a template copies it and stores the version it came from, so editing a template never changes old initiatives. A published version is immutable; changes make a new version.
- **Department mapping.** A template names department *roles* (for example "Sales", "Pre-sales"). Creating an initiative requires an explicit mapping from each role to one of the organization's departments. If a role cannot be mapped, creation stops with 422; tasks are never assigned to a guessed department. Candidate tables: `initiative_templates`, `template_versions`, `template_tasks`, `template_dependencies`; candidate column: `initiatives.template_version_id`. Exact shape decided at the start of the phase.
- **Initiatives stay independent.** No links between initiatives and no cross-initiative dependencies (they would break the single-initiative lock and cycle check). Patterns are found from existing relationships only.
- **Deterministic findings**, computed from records on request and never stored, built on `services/health.py`:
  - department pairs with repeated returned handoffs;
  - open blockers grouped by resolver department;
  - overdue handoffs and the initiatives they affect;
  - committed hours per person across active initiatives (a fact, from `hours_per_week`).
- A department appearing in several initiatives is **not** evidence of overload. Never label a person or department "overloaded" without real availability data.
- Candidate endpoints: `GET /templates`, optional `template_version_id` on `POST /initiatives`, `GET /portfolio`. All need approval.
- **Who sees what (enforced in backend retrieval, not the frontend).**
  - HR: all findings in the organization.
  - Manager: findings about records their department is part of (its tasks, handoffs as giver or receiver, blockers it resolves). For other departments, only counts and status of the shared handoff or blocker, no other detail.
  - Employee: only findings about their own tasks and handoffs.
  - Committed hours are visible to HR and to the person's own manager only. No employee-level workload or development data is shown to anyone else.
  - No employee ranking.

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
4. Whether to approve the Phase 1 template tables.
5. Minimum evaluation-set size and reviewers for Phase 4.
