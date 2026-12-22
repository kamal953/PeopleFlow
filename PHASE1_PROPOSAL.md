# Phase 1 proposal — initiative templates and portfolio findings

> **Status: APPROVED by the user on 2026-12-22 (D1–D9, the architecture, and the blocker-visibility clarification in 2.3).**
> The approved content replaces section B4 of `claude.md`, marked APPROVED; this file is then deleted and stays in git history.
> Phase 1 adds no AI, no notifications, no stored findings and no links between initiatives.
>
> **Revised after team review (2026-12-22).** Four review points are in: an explicit `start_date` (1.4), a 404 for a template version outside the caller's organization (1.4), field-level masking for managers (2.3) and the planned-link status order (1.5). Checking them against the code also led to four changes marked *(added)* below: link due dates come from the predecessor task, which avoids a new column; start-date and due-date rules; cycle and completed-initiative cases under `not_possible`; and a rule that linked template steps have different roles.

## What Phase 1 delivers

1. **Templates.** HR can create an initiative from one of three standard templates (warehouse go-live, marketplace or courier integration, fulfilment improvement). The template's steps become the initiative's first tasks, and its handoff criteria are offered as planned links.
2. **Portfolio findings.** A new Portfolio page shows patterns across all active initiatives: departments that several initiatives are waiting on, repeated returns between two departments, overdue handoffs, how the same template step goes in different initiatives, and committed hours per person. Everything is computed from records on request, as facts.

Because initiatives built from the same template share their steps, findings can compare like with like ("the Configure → Connect integrations handoff was returned in one of two go-lives") instead of matching task titles.

---

## Decisions to approve

Each has a recommended default. Reply "approve all" or name the numbers to change.

| # | Decision | Recommended default |
|---|---|---|
| D1 | Template authoring | **Seed-only in Phase 1.** Templates and versions come from the seed; no endpoints or screens to create or edit them. Versioning is still built into the tables, so authoring can be added later without a redesign. |
| D2 | Two template roles mapped to the same department | **Refused (422).** Each role maps to a different department, so every template link stays a cross-department handoff and initiatives stay comparable. |
| D3 | Creating the template's links | **One at a time through the existing `POST /dependencies`**, from a "Planned links" list on the initiative page with the template's criteria and the predecessor task's due date filled in. No new endpoint; V1's locking, cycle check and handoff rules apply unchanged. |
| D4 | Employees and the Portfolio page | **HR and managers only; employees get 403.** Employees already see their own tasks and handoffs in My work. This changes one line of `claude.md` B4 ("Employee: only findings about their own tasks and handoffs"). |
| D5 | What findings show | **No free text and no person names**, except committed hours (HR: everyone; a manager: their own direct reports). Findings show departments, initiative and task titles, statuses, dates and counts. Return reasons, criteria and blocker descriptions stay behind V1's existing permissions on the initiative page. |
| D6 | Template-step comparison | **Added as a fifth finding, HR only**, and only for a template version used by at least two active initiatives. |
| D7 | Thresholds | **Repeated returns:** a department pair with two or more return events (the same "twice" as V1's stalled rule). **Waiting on the same department:** open blockers from two or more initiatives with the same resolver department. |
| D8 | Scenario seed | **Rebuilt so all five scenario initiatives come from the three templates.** Planted problems and expected health stay the same; Phase 0 tests are updated for new record keys and for committed hours (the Integration employee then works in all five initiatives: 30 hours a week). |
| D9 | Demo data and login page | **`python -m app.seed` always includes Organization C** (the `--scenarios` flag goes away), and the login page lists Organization C's accounts as a "Scenario organization" group. Tests still call `seed()` and `seed_scenarios()` separately, so V1 tests keep their data. |

---

## 1. Templates

### 1.1 New tables

All four have `id`, `org_id`, `created_at`, `UNIQUE (org_id, id)` and composite foreign keys `(org_id, x_id)`, as in V1.

| Table | Columns | Constraints |
|---|---|---|
| `initiative_templates` | `name`, `description` | `UNIQUE (org_id, name)` |
| `template_versions` | `template_id`, `version` (integer, from 1) | `UNIQUE (org_id, template_id, version)`; index `(org_id, template_id)` |
| `template_tasks` | `version_id`, `position`, `department_role` (text, for example "Integration"), `title`, `due_offset_days` (days after the initiative's `start_date`, at least 0) | `UNIQUE (org_id, version_id, position)`; `UNIQUE (org_id, version_id, id)` (used by the next table); role and title not empty |
| `template_dependencies` | `version_id`, `predecessor_template_task_id`, `successor_template_task_id`, `criteria` | `UNIQUE (org_id, predecessor, successor)`; predecessor ≠ successor; both steps must belong to the **same version**, enforced by composite foreign keys `(org_id, version_id, step_id)` |

Every template version's links must form no cycle. *(added)* The two steps of a link must have different roles, so every template link is a cross-department handoff (D2). Both rules are checked by a test on the seeded templates.

### 1.2 Columns added to V1 tables (new migration, both nullable)

- `initiatives.template_version_id`: the version the initiative was created from. Null for initiatives created without a template, including all V1 data.
- `tasks.template_task_id`: the template step a task came from. Null for tasks the owner adds later, and for all V1 data.

Indexes: `initiatives (org_id, template_version_id)`, `tasks (org_id, template_task_id)`. No V1 column, rule or migration changes.

### 1.3 Immutability

A database trigger rejects `UPDATE` and `DELETE` on all four template tables, like V1's `handoff_events` trigger. `TRUNCATE` still works for the seed and tests. A changed template is a new version. Existing initiatives keep pointing at the version they were created from.

### 1.4 Creating an initiative from a template

`POST /initiatives` (HR only, as in V1) accepts three optional fields:

```json
{
  "title": "Warehouse go-live: Client Gamma",
  "objective": "...", "success_measure": "...",
  "owner_id": 14, "sponsor_id": 11, "due_date": "2027-02-15",
  "template_version_id": 3, "start_date": "2027-01-04",
  "department_map": {
    "Account Management": 5, "Implementation": 6, "Integration": 7,
    "Warehouse Operations": 8, "Training": 9
  }
}
```

Rules, all in one transaction under the existing idempotency handling:
- With `template_version_id`, `department_map` is required and `department_ids` must be left out. The initiative's departments are the mapped ones. Without a template, V1 behaviour is unchanged, and `department_ids` is still required.
- **404** if the template version does not exist in the caller's organization. A version that never existed and one belonging to another organization give the identical response (same status and message), so nothing about other organizations leaks. V1's existing 422 for an owner, sponsor or department outside the organization is unchanged.
- **422** if: any role is unmapped; the map names a role the version doesn't have; a mapped department is not in the caller's organization; two roles map to the same department (D2); `department_map` or `start_date` is given without a template; or both `department_ids` and a template are given.
- **Start date.** `start_date` is optional and valid only with a template; if omitted it is the server's local date. It is not stored: it only fixes the task due dates, which V1 cannot edit, so they stay stable. *(added)* 422 if `start_date` is before today (the tasks would be overdue on day one), or if the initiative's `due_date` is earlier than the template's last step (`start_date` plus the largest `due_offset_days`); the message names the earliest allowed due date.
- The template's steps become tasks: department from the map, title copied, `due_date` = `start_date` + `due_offset_days`, **no assignee**, `template_task_id` set. Assignees come later through V1's nominate, accept and assign flow.
- Response: the initiative detail, as in V1, with the additions below.

### 1.5 Planned links

V1 refuses a dependency unless both tasks have assignees (422), so links can't be created with the initiative. `GET /initiatives/{id}` therefore gains two fields, computed from records and never stored:

```json
"template": {"name": "Warehouse onboarding and go-live", "version": 1},
"planned_links": [
  {"predecessor_task_id": 41, "successor_task_id": 42,
   "criteria": "Scope lists sites, sales channels and the go-live date.",
   "due_date": "2027-01-07", "status": "needs_assignees", "reason": null}
]
```

`status` is the **first** of these that applies, in this order:
1. `created`: a dependency between the two tasks already exists.
2. `not_possible`: V1 would refuse it with 409, so assigning people cannot help. `reason` gives the first that applies: `initiative_completed`; `predecessor_completed`; `successor_started` (the successor is no longer `not_started`); `would_cycle` *(added)* (the successor already leads to the predecessor through links the owner created). With any other status, `reason` is null.
3. `needs_assignees`: one of the two tasks has no assignee (V1 would refuse with 422).
4. `ready`: otherwise.

The status is advice computed from current records; V1 still enforces every rule when the link is actually created. *(added)* `due_date` is the predecessor task's due date, which replaces a separate link offset, so no start date has to be stored. Because a first step can be completed before its link exists, the Planned links list shows the `reason` in plain words, so the owner understands why a link is no longer possible.

The owner creates a ready link with the existing `POST /dependencies`, using the prefilled criteria and due date, which the owner can change (D3). `template` is null and `planned_links` is empty for initiatives without a template. These are new fields only; no existing field changes.

### 1.6 The three seeded templates (version 1, Organization C)

Offsets are days after the start date. The names are generic e-commerce operations steps, not claims about any company.

**Warehouse onboarding and go-live.** Roles: Account Management, Implementation, Integration, Warehouse Operations, Training.

| # | Role | Step | Offset |
|---|---|---|---|
| 1 | Account Management | Hand over signed warehouse scope | 3 |
| 2 | Implementation | Configure warehouse in the platform | 14 |
| 3 | Integration | Connect shipping and ERP integrations | 24 |
| 4 | Warehouse Operations | Validate pick, pack and dispatch flow | 30 |
| 5 | Training | Prepare go-live training | 35 |

Links: 1→2 "Scope lists sites, sales channels and the go-live date." · 2→3 "Platform configuration is complete and documented." · 3→4 "Integrations pass an end-to-end test order." · 2→5 "Configuration is documented for trainers." A link's due date is its predecessor task's due date.

**Marketplace or courier integration rollout.** Roles: Implementation, Integration, Warehouse Operations, Training.
Steps: 1 Implementation "Collect channel requirements" (5) · 2 Integration "Build order and label sync" (15) · 3 Warehouse Operations "Test on live orders" (20) · 4 Training "Train warehouse staff on the new channel" (26).
Links: 1→2 "Requirements cover order flow, labels, pickup windows and cut-off times." · 2→3 "Sync passes the agreed test cases in the test environment." · 3→4 "Live-order test results are signed off."

**Fulfilment improvement.** Roles: Warehouse Operations, Integration, Training.
Steps: 1 Warehouse Operations "Define the improvement measures" (5) · 2 Integration "Expose the data feed" (15) · 3 Training "Publish the operating guide" (25).
Links: 1→2 "Measures are defined with formulas and data sources." · 2→3 "Data feed is live and documented."

Note for later phases: in the warehouse template, link 2→3's criteria leave out API credentials and a test environment. That is the planted cause of Client Alpha's two returns, and a natural reason for a version 2.

---

## 2. Portfolio findings

### 2.1 Endpoint

`GET /portfolio` covers active initiatives of the caller's organization only, computed on each request and never stored. It is labelled "Sample data". HR and managers may call it; employees get 403 (D4). "Today" is the server's local date, as in V1.

### 2.2 The findings

Definitions reuse V1's: "overdue" means past due and not completed or accepted. Every list is in a fixed alphabetical order, never ranked by size.

| Finding | Definition | Each item shows |
|---|---|---|
| **Waiting on a department** | Open blockers grouped by resolver department. A group whose blockers come from two or more initiatives is marked as shared (D7). | Department; number of open blockers; per blocker: initiative, blocked task title, days open |
| **Repeated returns between departments** | Return events on handoffs in active initiatives, grouped by (giver task's department → receiver task's department). Listed when a pair has two or more return events (D7). | The two departments; return events; handoffs returned; handoffs still unaccepted; initiatives involved |
| **Overdue handoffs** | Unaccepted handoffs past their due date (V1's "pending"). | Initiative; giver and receiver departments; giver and receiver task titles; days overdue; whether the successor task is also overdue (V1's stalled condition) |
| **Template steps** (HR only, D6) | For each template version used by two or more active initiatives. Per link: initiatives where it was created, handoffs returned at least once, return events, overdue now. Per step: tasks overdue now, tasks completed after their due date. | Template, version, step or link, counts |
| **Committed hours** | Sum of `hours_per_week` over a person's **accepted** participations in active initiatives. Nominated and completed participations don't count. | Person (name, department); total hours a week; each initiative with its hours |

Committed hours are shown as a plain figure, for example "30 hours a week across 5 active initiatives". There are no thresholds, colours or "overloaded" labels, and people are sorted by name, never by hours.

The table above is the **HR view**. Managers receive a smaller response (2.3).

### 2.3 Who sees what (enforced in the backend query)

- **HR:** every finding in the organization.
- **Manager:** only items their department takes part in (a blocker it resolves or whose task is its own; a return pair or overdue handoff where it is giver or receiver). Items that do not involve it are left out entirely, not even as counts.
  - *Their own side* is shown in full: their department's task titles, the initiative title, dates and counts.
  - *Blockers:* if the blocked task belongs to their department, its title is shown. If their department only resolves the blocker, they see the initiative, the blocked task's department, its status and days open, but **not** the task title. Blocker descriptions and other free text are never shown. (V1's My work already shows resolver managers the full blocker; the Portfolio is stricter so that one rule holds across all findings.)
  - *The other side* is reduced to the other department's **name, a status and counts**: no task title, no person, no free text. For an overdue handoff the manager sees their own task title, the other department's name, days overdue and whether the successor task is also overdue. For a returned pair they see both department names and the counts.
  - Committed hours only for their direct reports (`users.manager_id`). No template-step finding.
  - **Enforced by the response schema, not the screen.** Managers get a separate response model with no field for the other side's titles, so those titles are absent from the JSON, not set to null.
- **Employee:** 403.
- Other organizations: nothing. Every query filters on the caller's `org_id`.

Opening a record still goes through V1's permissions on the initiative page: a manager can see the title of an initiative their department takes part in without being able to open it.

---

## 3. Scenario seed changes (D8, D9)

- Organization C gets the three templates above.
- The five scenario initiatives are rebuilt from them, with tasks carrying `template_task_id`. The seed sets dates and statuses directly to plant the problems:
  - Client Alpha (warehouse template): link 2→3 returned twice, so **stalled**.
  - Marketplace rollout (integration template): link 2→3 overdue and its successor overdue, so **stalled**.
  - Courier rollout (integration template): open blocker on step 3, resolver Integration, so **at risk**.
  - Client Beta (warehouse template): open blocker on step 5, resolver Integration, so **at risk**.
  - Dispatch SLA (fulfilment template): no delay, one blocker resolved in 5 hours, so **on track**.
- Record keys in the seed become names instead of list positions, so tests don't depend on ordering.
- **Committed hours come only from records.** The 30 hours (five initiatives × 6) are the sum of five real accepted-participation rows that the seed creates, one per initiative, each for a person who also has an assigned task in that initiative. Nothing is written to the portfolio separately. Tests compare the Portfolio figure with an independent `SUM` over the participation rows, and check that every accepted participation in Organization C has an assigned task.
- `python -m app.seed` always includes Organization C, and the `--scenarios` flag is removed. The V1 seed function itself is unchanged.

---

## 4. API summary

| Change | Detail |
|---|---|
| New `GET /templates` | HR only (403 otherwise). The caller's organization's templates with their versions, steps and links. |
| Changed `POST /initiatives` | Optional `template_version_id`, `department_map` and `start_date` (section 1.4). Requests without them behave exactly as in V1. |
| Changed `GET /initiatives/{id}` | New fields `template` and `planned_links` (section 1.5). |
| New `GET /portfolio` | HR and managers (section 2). |

No other endpoint changes. Template and portfolio rules live in new `services/templates.py` and `services/portfolio.py`. Routers only validate, call a service and return.

## 5. Frontend

- **New-initiative form (HR):** an optional template picker. Choosing one shows each role with a department picker, prefilled only where a department has exactly the role's name; HR confirms every row before creating.
- **Initiative page:** a "From template: name, version" label, and a "Planned links" list. The owner gets a "Create link" button that opens the existing link form with criteria and due date filled in; others see it read-only.
- **Portfolio page:** a header link for HR and managers, the five sections above, the "Sample data" label, and factual wording only.
- **Login page:** an Organization C group (D9).

## 6. Tests (against real PostgreSQL, as always)

Each new endpoint and rule gets one allowed and one refused case. Planned coverage:

- **Templates:** HR lists templates; manager and employee get 403; another organization's templates are never listed. Create from a template gives the right tasks, departments, due dates computed from `start_date` (the default of today, and a future start date), no assignees and `template_task_id`. Each 422 case in section 1.4 is covered, including a past `start_date` and an initiative `due_date` earlier than the template's last step. A template version from another organization and one that never existed give the same 404 with the same body. A replayed idempotency key creates no duplicate tasks; the same key with a new body gives 422.
- **Immutability and versions:** `UPDATE` and `DELETE` on template tables are rejected. Adding a version 2 leaves an initiative created from version 1 unchanged. Seeded template links contain no cycles.
- **Planned links:** status goes from `needs_assignees` to `ready` to `created` through V1's nominate, accept, assign and link steps. `not_possible` appears after a task moves on. Every overlap follows the order in 1.5: a completed predecessor with an unassigned successor is `not_possible`, not `needs_assignees`; an existing dependency is `created` whatever else is true; a link that would close a cycle through a link the owner created is `not_possible` with reason `would_cycle`.
- **Portfolio against the planted scenarios:**
  - Integration is waited on by Courier rollout and Client Beta.
  - Implementation → Integration has two return events on one handoff.
  - The only overdue handoff is the Marketplace rollout's, with its successor overdue.
  - The template-step counts are correct.
  - The Integration employee has 30 hours across five initiatives.
  - Ordering is alphabetical.
- **Visibility:** the manager response model has no field for the other department's task titles, and a test serialises a manager's whole response and checks that none of those titles (nor any free text such as criteria, return reasons or blocker descriptions) appears in it; the Integration manager sees Integration items only; the Training manager does not see the Implementation → Integration pair; a manager sees committed hours only for direct reports and no template-step finding; employees get 403; Organization A's HR sees none of Organization C's findings; completed initiatives are excluded.
- **Regression:** all 212 existing tests still pass, with Phase 0's scenario tests updated as described in D8. `npm run build` passes.
- **Mutation checks**, as in V1: removing the manager department filter, the distinct-department check or the immutability trigger must each make a test fail.

## 7. Not in Phase 1

Template authoring screens or endpoints (unless D1 changes), comparing across template versions, automatic creation of links, links between initiatives, availability or "overload" conclusions, rankings, stored findings, notifications and AI.

## 8. Build order

1. **Slice 1a, templates:** migration, models, seed templates and the rebuilt scenarios, create-from-template, planned links, `GET /templates`, UI, tests.
2. **Slice 1b, portfolio:** `services/portfolio.py`, `GET /portfolio`, visibility rules, Portfolio page, tests.

The full test suite runs after each slice. One report at the end of Phase 1, unless something needs a decision earlier.
