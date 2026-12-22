# PeopleFlow — Project Status

Handover for a fresh Claude Code session. Last verified 2026-12-22, after the final milestone, the UI polish pass and the EC2 deployment (address kept out of this repository).

## 1. Purpose and architecture
PeopleFlow coordinates cross-department initiatives. Its core object is the **handoff**: one team delivers work to another, which accepts it or returns it with a reason. The project's goal is manager-reviewed employee development evidence.

- **Shape:** modular monolith, with no queues, notifications or AI features.
- **Backend:** FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16 (Docker), PyJWT, bcrypt, pytest. Code is in `backend/app/`.
  - `routers/` validate the request, call a service and return its result.
  - `services/` hold all business rules and own the transaction boundaries.
  - `schemas/` define the Pydantic request and response models.
- **Frontend:** React 19, Vite 8, TypeScript 7, Tailwind 4. No router or state library: navigation is a `view` state in `App.tsx`.
- **Deployment target:** EC2. Postgres runs in Docker, uvicorn under systemd, and nginx serves the built frontend and proxies `/api` and `/health`. The config files and `deploy/setup.sh` are in `deploy/`; the steps are in `README.md`. **Deployed 2026-12-22, plain HTTP, address not recorded here** (AWS EC2 `t3.micro`, region ap-south-1, Ubuntu 26.04, Python 3.14), plain HTTP.

## 2. The specification
**`CLAUDE.md` (spelled `claude.md` on disk) is the authoritative specification.** Read it fully before changing anything. Its working rules:
- Ask before adding a dependency, table or endpoint.
- Ask when the spec is ambiguous.
- Finish each slice with passing tests, then stop and report.

## 3. Completed milestones

| Milestone | Scope | Result |
|---|---|---|
| 1 | Schema, seed, login, idempotency, handoff submit / return / accept, minimal page | Done |
| 2 | Tasks, dependencies, cycle check, start and completion rules, blockers; plus `GET /initiatives`, `GET /initiatives/{id}` with health, and UI | Done |
| 3 | Create and complete initiatives, nominations, participation state machine, `GET /directory`, and minimal UI | Done |
| Final | Reflections, reviews, skill evidence, HR dashboard, initiative report, UI for them, and EC2 deployment (the user's single final milestone, covering the old milestones 4 and 5) | Done |
| Polish | UI consistency pass over every screen (no workflow or API changes), then redeployed | Done |

**Test results (verified 2026-12-22):**
- `pytest`: **204 passed** in about 190 s against real PostgreSQL (`peopleflow_test`). The final milestone added 34 tests in `test_development.py` and `test_dashboard.py`; Milestone 3 added 51 in `test_participations.py` and `test_initiative_lifecycle.py`.
- Final-milestone mutation checks, all caught: text privacy check disabled (1 test fails), review manager check removed (5), completed-task rule removed from skill evidence (1), completed-participation rule removed from reviews (1), dashboard HR check removed (1), feedback-completion denominator changed (3).
- End-to-end, final milestone: 19/19 checks against a local server and 20/20 against the deployed site. The server's demo data was reseeded afterwards.
- Mutation checks, all caught by tests:
  - Status condition removed from the handoff UPDATE: 4 tests fail.
  - Cycle check removed: 3 tests fail.
  - Start prerequisites removed: 2 tests fail.
  - Initiative lock removed: the disjoint-edges concurrency test fails.
  - Milestone 3, in `services/participations.py`: status condition removed, 4 tests fail. Nominate authorization removed, 2 fail. Completed-task check removed, 1 fails. Decline-reason check removed, 1 fails. Active-initiative check removed, 2 fail.
- End-to-end runs against live servers: Milestone 1, 17/17 checks passed. Milestone 2, 23/23 passed. Milestone 3, 27/27 passed. The dev database was re-seeded afterwards.
- Frontend: `npm run build` (type-check plus build) passes.
- **Browser smoke test** (Chrome driven by `puppeteer-core`, run from a scratch folder outside the project, so no project dependency was added): 30/30 checks passed locally and 30/30 against the deployed site. It signs in as HR, owner, manager and employees and covers: handoff submit, return without a reason (inline error), return, resubmit and accept; marking a participation completed; a reflection with a self-reported skill; a manager review confirming it; the owner's report hiding text that HR's report shows; and the dashboard figures. A separate 9/9 mobile check (390 px wide) found no sideways scrolling on any page. The scripts live in the session scratch folder and are not part of the repository.

**Endpoints implemented** (under `/api/v1` unless noted):
- `POST /auth/login`
- `GET /me/work`, which also returns `blockers_to_resolve`, `nominations`, `development` (own completed participations) and `team_development` (direct reports')
- `POST /participations/{id}/reflection`, `POST /participations/{id}/review`
- `GET /dashboard/hr` (HR only), `GET /initiatives/{id}/report` (HR, owner, participants)
- `GET /initiatives`
- `POST /initiatives` (HR)
- `GET /initiatives/{id}`
- `PATCH /initiatives/{id}`: `complete`, with `outcome_note` (owner)
- `POST /initiatives/{id}/participations`: nominate
- `PATCH /participations/{id}`: `accept`, `decline`, `reopen` or `complete`
- `GET /directory`: departments, users and skills of the caller's organization (added with the user's approval; no emails)
- `POST /initiatives/{id}/tasks`
- `PATCH /tasks/{id}`: `assign`, `start` or `complete`
- `POST /dependencies`
- `POST /handoffs/{id}/events`: `submit`, `accept` or `return`
- `POST /tasks/{id}/blockers`
- `PATCH /blockers/{id}`: `resolve`
- `GET /health`, with no prefix and no auth

## 4. Decisions and invariants to preserve

**Organization isolation**
- Every org-scoped table has `UNIQUE (org_id, id)`. Children reference it with composite foreign keys `(org_id, x_id)`, so the database rejects a link to another org's record.
- `org_id` comes only from the JWT. Every query filters on it.
- Another organization's resource returns **404**.
- A same-org user without permission gets **403**.
- The one unfiltered query is login by email. Email is globally unique.

**State changes**
- Every state change is a conditional `UPDATE ... WHERE id AND org_id AND status IN (expected) RETURNING`. No row returned means **409**.
- A wrong state in a related record is also 409, for example a giver task that isn't `in_progress`.
- Invalid input is 422.

**Locking**
- Lock order is initiative, then task, then handoff or blocker.
- Creating a dependency locks the initiative `FOR UPDATE`, then both tasks in id order.
- Start, complete, report blocker, handoff events and assign each lock their task row first.

**Idempotency** (`app/idempotency.py`, driven by `services/*.py`)
- `execute()` runs inside the business transaction:
  1. `INSERT ... ON CONFLICT DO NOTHING` the key.
  2. Do the work.
  3. Store the response status and body.
  4. Commit.
- The request hash covers method, path and canonicalised JSON body. A different hash for the same key gives 422.
- A failed request rolls back, so its key can be reused.
- Services must not commit themselves.

**History and health**
- `handoff_events` is append-only. A database trigger rejects UPDATE and DELETE; `TRUNCATE` still works for the seed and tests.
- Health is computed from records in `services/health.py`, a pure function. "Today" is the server's local date.

**Decisions the user made**
- Reassigning a task is allowed only while it's `not_started`. Draft handoffs follow the new assignee; a handoff past draft gives 409.
- A cross-department dependency requires both `criteria` and `due_date`, otherwise 422. Same-department links ignore them.
- Resolving a blocker requires a non-empty `resolution_note`.
- Returning a handoff requires a non-empty reason.
- Milestone 3:
  - Declining a nomination requires a non-empty `decline_reason`, otherwise 422.
  - Completing an initiative needs only a non-empty `outcome_note`. Open tasks, handoffs and blockers don't prevent it; they freeze, because writes on a completed initiative give 409.
  - Once an initiative is completed, the owner can still mark participations completed. Nominate, accept, decline and reopen give 409.
  - The UI covers HR create, nominate and reopen, the nominee's accept and decline, and the owner's complete actions.
  - `GET /directory` is open to any signed-in user in the organization. It returns departments and users (id, name, role, department_id, manager_id), with no emails.
  - Managers can nominate and reopen their direct reports through the API only. The UI doesn't offer it, because `GET /initiatives` doesn't list unrelated initiatives to managers.

**Other defaults applied** (accepted without objection)
- A task's department must be linked to the initiative, otherwise 422.
- Writes on a non-active initiative give 409.
- "Participants" means participations with status `accepted` or `completed`.
- "Manager of the resolver department" means `role = manager` and `department_id = resolver_department_id`.
- Handoff events are recorded only for `submit`, `accept` and `return`.
- When the last outgoing handoff is accepted, the giver task completes automatically, and that check holds the giver task's row lock.
- Milestone 3 defaults:
  - Nominating someone who already has a participation gives 409. A declined nomination goes through `reopen` instead.
  - The create body requires a non-empty `department_ids`; duplicates are collapsed. `sponsor_id` is optional.
  - An owner, sponsor, department or nominee outside the caller's organization gives 422.
  - "A manager for their own direct reports" means `role = manager` and `nominee.manager_id = caller.id`.
  - Reopening keeps the old `decline_reason`; the next decline overwrites it.
  - Initiative detail shows nominated and declined participations, with the decline reason, only to HR and the owner. Others see accepted and completed ones.
  - `GET /me/work` returns `nominations`: the caller's participations in `nominated` status.
  - Nominate and participation changes read the initiative `FOR SHARE`, so they serialize with completing it.

**Frontend**
- Each user action gets one idempotency key (`api/useAction.ts`, `ActionKeys`). The key is reused after a network failure and dropped once the server answers.
- Keys use a `crypto.getRandomValues` fallback, because plain-HTTP EC2 isn't a secure context for `randomUUID`.

## 5. Running it
Configuration lives in the repository-root `.env`; see `.env.example` for the variable names.
- Postgres runs on **127.0.0.1:5433**, because 5432 is used by another local project.
- `TEST_DATABASE_URL` must differ from `DATABASE_URL`.

Windows PowerShell 5.1 has no `&&`, so run the commands one per line:
```
docker compose up -d db
cd backend
.\.venv\Scripts\activate
alembic upgrade head
python -m app.seed          # resets the demo data
uvicorn app.main:app --reload
pytest                      # migrates and re-seeds peopleflow_test for every test
cd ..\frontend
npm run dev                 # http://localhost:5173
```

**Demo accounts.** All passwords are the value of `SEED_PASSWORD`.
- `onboarding.manager@org-a.example`: owns the initiative.
- `product.employee@org-a.example`: gives the Product → Onboarding handoff.
- `onboarding.employee@org-a.example`: receives it.
- `presales.manager@org-a.example`: resolves Pre-sales blockers.
- `hr@org-a.example`: HR for Organization A.
- `hr@org-b.example`: HR for Organization B, used to prove isolation.

## 6. Known limitations and unverified areas
- **Deployed over plain HTTP only.** No HTTPS or domain, so tokens and the demo password travel unencrypted. Acceptable for sample data only. **Current Chrome and Edge block or warn on plain-HTTP sites to a public address** (HTTPS-first behaviour): the headless browsers failed with `ERR_BLOCKED_BY_CLIENT` until Chrome's HTTPS-upgrade features were switched off with a launch flag, and real users will likely meet a "doesn't support a secure connection" warning page with a way to continue. Real use needs a domain plus a certificate (for example `certbot --nginx`). The address changes if the instance is stopped and started, unless an Elastic IP is attached. The SSH rule is limited to the owner's IP and may need updating if that IP changes.
- **Small server:** 1 GB RAM plus 1 GB swap (added by `deploy/setup.sh`).
- **Demo password:** generated on the server in `/opt/peopleflow/.env` (`SEED_PASSWORD`); it is not stored in this repository. The deployed login page prints it, because the deployed frontend was built with the optional `VITE_DEMO_PASSWORD` (see `README.md`). That means anyone who opens the link can sign in as any demo user, including HR. A redeploy built without that variable hides it again; if the server's `SEED_PASSWORD` ever changes, rebuild with the new value or the hint will be wrong.
- **The UI was exercised by an automated browser, not by a person.** The smoke test (see section 3) covers the main flows, but nobody has used it by hand, and only Chrome was tested.
- **No `resolved_by` column** on blockers (it isn't in the spec), so the record doesn't show who resolved one.
- **Shared seed hash:** all demo users share one bcrypt hash, because they share one password.
- **Server-local dates:** health's "today" uses the server's date. On EC2 that's normally UTC.
- **Deprecation warning:** Starlette warns that it prefers `httpx2` for TestClient. It's harmless, and switching would be a new dependency.
- **No git:** git isn't installed and this isn't a repository, so there's no version history.

## 7. Final-milestone decisions, and what remains
Decisions the user made: skill evidence is recorded inside the reflection and review requests (no new endpoints); development records are read through `/me/work` and the report (no new endpoints); polish comes after deployment.

Defaults applied:
- A reflection or review can be submitted once; a second attempt gives 409.
- A review's `confirm_evidence_ids` and `skills` end up `manager_confirmed` with `confirmed_by`. A claim matching a self-reported row confirms that row instead of duplicating it.
- Text privacy: reflection and review text is returned only to the employee, their manager and HR (`text_visible`). The owner and other participants see "reflection submitted" and "reviewed" / "not reviewed".
- Skills are a fixed list per organization, inserted by the seed (no table or endpoint added). Production data would need another way to add skills.
- Blocker resolution time is the average of `resolved_at - created_at` over resolved blockers, in hours; `null` when none. "On time" compares the completion date in server-local time with the due date.
- `services/health.py` now exposes structured findings (`find_issues`) that both health and the dashboard use.

**UI polish pass (done, deployed 2026-12-22):** presentation only; no API, workflow or backend change, and no new dependency.
- `components/AppShell.tsx`: sticky header with brand, "My work" and (HR only) "HR dashboard" links, the signed-in user and role, and sign out. `App.tsx` keeps a small view stack, so "Back" returns to wherever the user came from. The signed-in user is stored in `sessionStorage` next to the token (`currentUser` in `api/client.ts`).
- `components/ui.tsx` is the shared base: button variants, inputs, cards, `Field` (visible labels), `PageHeader`, `Section` with counts, `Empty`, `LoadError` with retry, skeleton `Loading`, `Metric`, `Chip`.
- Success toasts (`components/toast.ts`, `Toaster.tsx`): `useAction().run(signature, call, successMessage)` shows one. Errors stay inline next to the form.
- Work page: four summary tiles, then needs-action sections first; HR's create-initiative form is behind a "New initiative" button. Initiative page: header card, participants, tasks with owner forms, dependencies, handoffs, blockers, finish. Handoff cards show a timeline, a "Your turn" marker and the return reason.
- The dashboard's initiatives table becomes cards below 768 px (before this, the Open and Report buttons were cut off on phones).
- Login: a **Demo accounts** panel beside the form lists every seeded person, one row per department, as Name (Department), designation, email and their part in the story. Picking one fills the email (and the password on the demo build) and focuses Sign in. The list lives in `src/demo.ts` and mirrors `backend/app/seed.py`: change both together.
- Person pickers (nominate, owner, sponsor, task assignee) all use `components/people.tsx`: "Name (Department) · Designation", grouped by department in directory pickers. On the demo build only, the sign-in email is appended, and the nominate form says whom to sign in as. Browser-checked locally and on the live site: 24/24, including that every listed account signs in and matches the server's name, department and designation.
- Not done on purpose: no dark mode, animations or charts. Reports show reflection and review text in the same layout for every role that may read it.

**Remaining:**
- Optional Milestone 6 (interventions) is not built.
- HTTPS, as described in section 6.

## 8. Repository state
- **No unfinished work.** All milestones through the final one are complete and deployed.
- **Database:** migration `0001` is at head on both local databases and the server. No migration was needed after Milestone 1. The local dev database holds freshly seeded demo data.
- **Processes:** the `hr_operations-db-1` container is running locally. No local app servers are running.
- **Server:** `/opt/peopleflow` on the EC2 instance holds the app, `.env` (mode 600) and the Docker volume with the data. Services: `peopleflow-api` (systemd), `nginx`, `docker`, all enabled.
- **Local-only files, never to be committed or shared:** `.env` (secrets), `backend/.venv/`, `frontend/node_modules/`, `frontend/dist/` and `.pytest_cache/`.
- `.vscode/settings.json` exists, but nothing in this project created it.
- `backend/alembic/README` and `script.py.mako` are Alembic scaffolding.
