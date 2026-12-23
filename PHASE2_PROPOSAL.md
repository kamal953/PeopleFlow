# Phase 2 proposal: action contracts and interventions

**Status: PROPOSED, not approved.** Nothing here may be built until the user marks it APPROVED in `claude.md` (B5). This document is for review. It changes no code.

PeopleFlow remains a product concept on sample data. Phase 2 sends no email and uses no AI or real data.

## 1. Goal

Phase 1 shows findings: overdue handoffs, repeated returns, blockers waiting on a department. Phase 2 lets an authorised person **act on a finding and record it**. Afterwards the system shows, from the records, whether the finding still holds.

The loop: **finding → intervention (recorded) → outcome check (computed)**.

Phase 2 shows operational value without AI (B1). It also produces the intervention records the Phase 3 study needs.

## 2. What exists today

| Item | State |
|---|---|
| `interventions` table (migration `0001`) | Empty and unused. Columns: initiative, exactly one of handoff or blocker, `hr_user_id`, note. No service, endpoint or screen. |
| Reassign a not-started task | Built in V1: the owner uses `PATCH /tasks/{id}`. Draft handoffs follow the new assignee. |
| Who manages a department | V1 rule (`services/blockers.py`): any user with role `manager` whose `department_id` is that department. Nobody is designated as the department's manager. |
| Handoff history | `handoff_events` accepts only `submit`, `accept` and `return`, and is append-only. |
| Manager scope | Phase 1's `_involving` filter: items the manager's department gives, receives, resolves or owns. |

## 3. Decisions to approve

Each decision has a recommendation. Change or reject any of them.

**P2-D1. No separate approval step in Phase 2.** The person who is allowed to act also acts; the contract's "approver" is that person. The proposed → approved state machine (B6) belongs to AI recommendations in Phase 4 and is not built now.
*Why:* without AI there is nobody to approve on behalf of. A request-then-approve flow would add a table and screens and give no new evidence.

**P2-D2. Three actions in Phase 2.** The other B5 candidates are left out.

| Action | Target | Changes other records? |
|---|---|---|
| `note`: record a decision note | an open blocker or an unaccepted handoff | No |
| `escalate`: escalate an open blocker to the resolver department's managers | an open blocker | No; the notifier writes a log line |
| `edit_handoff`: change the criteria or due date of a handoff | a handoff in `draft` or `returned` | Yes: the handoff row |

Reassigning a task is **not** wrapped as an intervention. It already exists for the owner, and wrapping it would mean adding a third target type to the table. The owner can reassign as today and record a note on the related handoff.

**P2-D3. Who may do what.** This is checked on the server for the specific record. No V1 permission is widened.

| Action | HR | Initiative owner | Manager | Employee |
|---|---|---|---|---|
| `note` | Any active initiative in the organization | Their own initiatives | Items that involve their department (the Phase 1 scope) | 403 |
| `escalate` | Any open blocker | Blockers in their own initiatives | A blocker on their own department's task whose resolver is another department | 403 |
| `edit_handoff` | 403 | Handoffs in their own initiatives | 403 | 403 |

`edit_handoff` is owner only because the owner wrote the criteria and due date when creating the link (V1). A person who qualifies in two ways (for example a manager who owns the initiative) is recorded under the first column that applies, from left to right.

**P2-D4. Escalation goes to every manager of the resolver department**, using the V1 rule and leaving out the person escalating. There is no designated manager in Phase 2, so B10 item 2 stays open. If the resolver department has no manager, the escalation is still recorded and the response says that nobody was notified.

**P2-D5. A log-only notifier behind an interface.** It has one method: `send(recipient_user_ids, kind, record_ids)`.
- The only implementation writes one structured log line. It contains user ids and record ids, but no emails, names or note text.
- It runs after the transaction commits, so a rolled-back action notifies nobody. It is best effort: no retries, no delivery guarantee. A notifier failure never fails the action.
- An idempotent replay returns the saved response without running the action, so it sends nothing.
- No provider, queue or outbox. Choosing a provider remains B10 item 1.

**P2-D6. Interventions are append-only.** A trigger rejects UPDATE and DELETE, as on `handoff_events`; TRUNCATE still works for the seed and tests. A correction is a new note.

**P2-D7. At most one open escalation per blocker per person.** A second escalation of the same open blocker by the same person gives 409. The blocker row is locked while checking, so two simultaneous requests cannot both succeed. After the blocker is resolved and a new one is raised, escalation is possible again, because it is a different blocker.

**P2-D8. Handoff edits.**
- The edit is a conditional `UPDATE handoffs SET criteria, due_date WHERE id AND org_id AND status IN ('draft','returned') RETURNING`. No row returned gives 409: for example, the handoff was submitted or accepted first.
- It is allowed in `draft` and `returned`, never while `submitted` (the receiver is reviewing it) or once `accepted` (final).
- At least one field must change. Criteria must not be empty. The due date must not be in the past. Otherwise 422.
- The intervention row stores the previous criteria and due date, in the same transaction.
- `handoff_events` and its constraint are unchanged, so V1's timeline rules stay as they are. The initiative page shows the edit in its Interventions list.

**P2-D9. Outcome check, computed on every request and never stored.**

| Target | Outcome shown |
|---|---|
| Blocker | "Still open, N days after the intervention", or "Resolved N days after the intervention" |
| Handoff | "Accepted N days after the intervention", or "Still unaccepted", with "overdue" if past its due date now |

The wording is always "after", never "by": there is no control group (B5). Outcomes are not added up into a success rate.

**P2-D10. Who sees intervention notes.** A note is free text and may mention people.

| Viewer | Sees |
|---|---|
| HR, the initiative owner, the note's author | Action, target, date, author's name, note, previous values (for an edit), outcome |
| Others who can read the initiative (participants) | Action, target, date, outcome; no note, no author name |
| A manager in the Portfolio | Their own interventions in full. Other interventions on items that involve their department: action, date, author's role ("HR", "Owner", "Integration manager") and outcome, but no note and no name. The other department's task titles stay hidden, as in Phase 1. |
| Employees in the Portfolio | Nothing (403, as in Phase 1) |

**P2-D11. One migration, `0003`, reshapes the unused `interventions` table.** It is empty everywhere, including the stopped server. The migration:
- renames `hr_user_id` to `actor_id`;
- adds `actor_role` (`hr`, `owner`, `manager`) and `action` (`note`, `escalate`, `edit_handoff`);
- adds `previous_criteria` and `previous_due_date`, set only for `edit_handoff` (check constraint);
- requires a non-empty note for `note` and `escalate`; for `edit_handoff` the note is optional and explains the change;
- adds indexes `(org_id, blocker_id)` and `(org_id, handoff_id)`;
- adds the append-only trigger.

The existing "exactly one target" check and the composite foreign keys stay. V1's migrations are not edited.

**P2-D12. API.** One new endpoint plus new fields, with no other endpoints:
- `POST /initiatives/{id}/interventions`. `claude.md` already reserves this path. Body: `action`, `handoff_id` or `blocker_id`, `note`, and for `edit_handoff` optional `criteria` and `due_date`. It needs an Idempotency-Key.
  - A target in another organization, or not in this initiative, gives 404, identical to a missing target.
  - A completed initiative, a resolved blocker or an accepted handoff gives 409.
- `GET /initiatives/{id}` gains `interventions` (new field only), filtered per P2-D10.
- `GET /portfolio` gains `interventions`: those on active initiatives, filtered per P2-D10. HR sees all; a manager sees their own and those on items involving their department.

**P2-D13. Seed.** Organization C gains one HR note on Client Alpha's twice-returned handoff and one escalation of the courier rollout blocker by the Warehouse Operations manager. Both show "still open" or "still unaccepted". Phase 1's finding tests stay unchanged, because interventions change no finding.

## 4. Action contracts (B5 format)

| | `note` | `escalate` | `edit_handoff` |
|---|---|---|---|
| 1. Who may request / approve | P2-D3; the actor approves (P2-D1) | P2-D3 | Initiative owner |
| 2. Preconditions, checked inside the transaction | Initiative active; target open (blocker unresolved or handoff unaccepted); actor in scope | As for `note`; no open escalation by this actor (P2-D7) | Initiative active; handoff in `draft` or `returned`; valid fields (P2-D8) |
| 3. Executing service | New `services/interventions.py` | `services/interventions.py`, then the notifier after commit | `services/interventions.py`, with a conditional update on `handoffs` |
| 4. Idempotency | Existing `idempotency.execute` | Same; a replay sends no notification | Same |
| 5. Evidence of outcome | P2-D9 on the target | P2-D9 on the blocker | P2-D9 on the handoff |
| 6. State changed meanwhile | 409, nothing recorded | 409, nothing recorded or sent | 409 (no row from the conditional update), nothing recorded |

## 5. Screens

- **Portfolio.** Each blocker and handoff item gets an "Intervene" button for those allowed to act (P2-D3). It opens a small form: choose the action and write the note. A new **Interventions** section lists interventions with their outcomes.
- **Initiative page.** A new **Interventions** section, after Blockers. The owner gets "Edit criteria or due date" on draft and returned handoffs.
- All wording is factual. "Sample data" stays on every screen.

## 6. Build order

- **Slice 2a:** migration `0003`, `note` and `escalate`, the log notifier, outcome checks, the new endpoint and fields, the seed, and the screens.
- **Slice 2b:** `edit_handoff` and its screen.

Run the full suite after each slice and give one report at the end of the phase, as in Phase 1.

## 7. Tests (real PostgreSQL)

- One allowed and one refused case for each action and each row of P2-D3, including employees (403) and managers outside their scope.
- Cross-organization target and a target from another initiative: identical 404.
- 409 for a completed initiative, a resolved blocker, an accepted handoff, and a submitted handoff for `edit_handoff`.
- 422 for an empty note, an empty criteria, a past due date, and an edit that changes nothing.
- Idempotency: a replay creates no second row and sends no second notification; the same key with a new body gives 422.
- Concurrency:
  - Two simultaneous escalations of one blocker by one person: one succeeds, one gets 409.
  - `edit_handoff` racing the giver's submit: exactly one succeeds.
- Notifier:
  - Recipients are the resolver department's managers, without the actor.
  - A failing notifier still returns 201 and keeps the record.
  - A rolled-back action logs nothing.
- Append-only trigger rejects UPDATE and DELETE.
- Outcome checks: each wording in P2-D9, before and after the blocker is resolved or the handoff is accepted.
- Visibility: the serialised JSON for participants and for managers contains no note text and no author names where P2-D10 hides them, and no other-side task titles.
- Regression: all 254 existing tests pass; `npm run build` passes.
- Mutation checks: removing the manager scope check, the status condition in the handoff edit, or the escalation lock must each make a test fail.

## 8. Not in Phase 2

- An approval workflow.
- Real email, Teams or Slack.
- Designating a department's manager.
- Reassignment as an intervention.
- Automatic or suggested actions.
- AI of any kind.
- Stored outcomes or success rates.
- Any claim that an intervention caused an improvement.
- Real employee data.

## 9. Open questions (beyond the decisions above)

1. Should the initiative's participants see interventions at all (P2-D10), or only HR, the owner and the author?
2. Should an escalation also be visible to the resolver department's managers on My work ("Escalated to you")? It would be a new field on `GET /me/work`, not a new endpoint. It is not included above.
