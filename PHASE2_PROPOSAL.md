# Phase 2 proposal: action contracts and interventions

**Status: APPROVED 2026-12-23**, after a second team review. The approved specification is B5 in `claude.md`, which takes precedence over this document.

The second review added three clarifications, which are included in B5:
1. **Migration numbering.** Checked against the repository: `0001` → `0002` (Phase 1 templates), with a single head `0002`. The new migration is `0003` with `down_revision = '0002'`.
2. **Several interventions on one handoff.** Each keeps its own timestamp and previous-value snapshot. Each outcome is measured against the first acceptance event after that intervention. An edited due date changes the current overdue status but never rewrites an earlier snapshot.
3. **Notifier failure after commit.** The API still returns 201. The failure is logged separately, and the intervention record is unchanged. Nothing implies delivery.

**Revised 2026-12-23 after the team review.** The review approved the direction and decisions P2-D1 to P2-D13 in principle, subject to six corrections. These are now included:
1. Valid action–target combinations are enforced by the service and by database constraints (P2-D2, P2-D11).
2. Empty-recipient escalations are explicit, and the screen says "Escalation recorded" (P2-D4).
3. A handoff edit always stores both previous values (P2-D8).
4. Escalation locks and rechecks the blocker in a lock order that is compatible with blocker resolution (P2-D7).
5. Outcomes use the intervention's timestamp and the target's real transition timestamp (P2-D9).
6. The actor's role and department are recorded as they were when the action was taken (P2-D10, P2-D11).

The review also settled the two open questions (section 9): participants get limited visibility, and the My work "Escalated to you" section is deferred. It added one rule: interventions never change Phase 1 findings or health (P2-D14).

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

These are the only valid action–target combinations:

| Action | Valid target | Checked by the database (P2-D11) | Checked by the service, inside the transaction |
|---|---|---|---|
| `note` | Open blocker or unaccepted handoff | Exactly one target | The blocker is unresolved, or the handoff is not accepted |
| `escalate` | Open blocker only | `blocker_id` set, `handoff_id` null | The blocker is unresolved |
| `edit_handoff` | Draft or returned handoff only | `handoff_id` set, `blocker_id` null; both previous values set | The handoff is `draft` or `returned` |

States change over time, so "open" and "draft or returned" cannot be database constraints; the service checks them under lock. Every intervention is written by `services/interventions.py` only. No other code path inserts intervention rows, and the seed uses the same service.

Reassigning a task is **not** wrapped as an intervention. It already exists for the owner, and wrapping it would mean adding a third target type to the table. The owner can reassign as today and record a note on the related handoff.

**P2-D3. Who may do what.** This is checked on the server for the specific record. No V1 permission is widened.

| Action | HR | Initiative owner | Manager | Employee |
|---|---|---|---|---|
| `note` | Any active initiative in the organization | Their own initiatives | Items that involve their department (the Phase 1 scope) | 403 |
| `escalate` | Any open blocker | Blockers in their own initiatives | A blocker on their own department's task whose resolver is another department | 403 |
| `edit_handoff` | 403 | Handoffs in their own initiatives | 403 | 403 |

`edit_handoff` is owner only because the owner wrote the criteria and due date when creating the link (V1). A person who qualifies in two ways (for example a manager who owns the initiative) is recorded under the first column that applies, from left to right.

**P2-D4. Escalation goes to every manager of the resolver department**, using the V1 rule and leaving out the person escalating. There is no designated manager in Phase 2, so B10 item 2 stays open.
- The response carries `recipient_user_ids`, the user ids passed to the notifier.
- **Empty recipients:** if the resolver department has no manager, or the actor is its only manager, the escalation is still recorded. The response returns `recipient_user_ids: []` with `recipients: "none"`, and the notifier is not called. This is not reported as a notification.
- The notifier only writes a log line, so the screen says **"Escalation recorded"**, never "Manager notified". When recipients are empty it adds: "There is no other manager of the resolver department."

**P2-D5. A log-only notifier behind an interface.** It has one method: `send(recipient_user_ids, kind, record_ids)`.
- The only implementation writes one structured log line. It contains user ids and record ids, but no emails, names or note text.
- It runs after the transaction commits, so a rolled-back action notifies nobody. It is best effort: no retries, no delivery guarantee. A notifier failure never fails the action.
- An idempotent replay returns the saved response without running the action, so it sends nothing.
- No provider, queue or outbox. Choosing a provider remains B10 item 1.

**P2-D6. Interventions are append-only.** A trigger rejects UPDATE and DELETE, as on `handoff_events`; TRUNCATE still works for the seed and tests. A correction is a new note.

**P2-D7. At most one open escalation per blocker per person.** A second escalation of the same open blocker by the same person gives 409. After a blocker is resolved and a new one is raised, escalation is possible again, because it is a different blocker.

Inside the transaction, escalation:
1. locks the blocked task row `FOR UPDATE`;
2. locks the blocker row `FOR UPDATE` and rechecks that `resolved_at` is still null, otherwise 409;
3. checks for an earlier escalation of this blocker by this actor, otherwise 409;
4. inserts the intervention.

This follows V1's lock order (initiative, then task, then handoff or blocker). V1's blocker resolution already locks the same task row before its conditional update, so the two serialise on that row:
- If resolution commits first, the escalation sees `resolved_at` set and gets 409.
- If the escalation commits first, the resolution proceeds normally.

No V1 code changes. `note` on a blocker takes the same two locks to recheck that the blocker is open.

**P2-D8. Handoff edits.**
- The edit is a conditional `UPDATE handoffs SET criteria, due_date WHERE id AND org_id AND status IN ('draft','returned') RETURNING`. No row returned gives 409: for example, the handoff was submitted or accepted first.
- It is allowed in `draft` and `returned`, never while `submitted` (the receiver is reviewing it) or once `accepted` (final).
- At least one field must change. Criteria must not be empty. The due date must not be in the past. Otherwise 422.
- Order inside the transaction: lock the giver task row, then `SELECT` the handoff `FOR UPDATE`. That reads **both** the previous criteria and the previous due date, even if only one of them changes. Then run the conditional update above. The intervention row stores both previous values as a complete snapshot, in the same transaction.
- `note` on a handoff takes the same locks to recheck that the handoff is not accepted.
- `handoff_events` and its constraint are unchanged, so V1's timeline rules stay as they are. The initiative page shows the edit in its Interventions list.

**P2-D9. Outcome check, computed on every request and never stored.**

| Target | Outcome shown |
|---|---|
| Blocker | "Still open, N days after the intervention", or "Resolved N days after the intervention" |
| Handoff | "Accepted N days after the intervention", or "Still unaccepted", with "overdue" if past its due date now |

The wording is always "after", never "by": there is no control group (B5). Outcomes are not added up into a success rate.

**Timestamps.** Every timestamp involved is a time-zone-aware `timestamptz` written by PostgreSQL (`now()`), and differences are computed in UTC:
- Blocker resolved: `blockers.resolved_at` minus `interventions.created_at`.
- Handoff accepted: the `created_at` of its `accept` event in `handoff_events` minus `interventions.created_at`. A handoff has at most one accept event, because accepted is final.
- Still open or unaccepted: request time minus `interventions.created_at`.
- "N days" is whole elapsed days, rounded down. Under one day it shows "less than a day".

"Overdue" is checked against the handoff's due date and the server's local date, as in V1 and Phase 1. Outcomes always come from these recorded transition timestamps, never from the current state alone.

**P2-D10. Who sees intervention notes.** A note is free text and may mention people.

| Viewer | Sees |
|---|---|
| HR, the initiative owner, the note's author | Action, target, date, author's name, note, previous values (for an edit), outcome |
| Others who can read the initiative (participants) | Action, target, date, outcome; no note, no author name |
| A manager in the Portfolio | Their own interventions in full. Other interventions on items that involve their department: action, date, author's role ("HR", "Owner", "Integration manager") and outcome, but no note and no name. The other department's task titles stay hidden, as in Phase 1. |
| Employees in the Portfolio | Nothing (403, as in Phase 1) |

Role labels such as "Integration manager" come from the snapshot stored on the intervention (P2-D11): the actor's role and department **when the action was taken**. They are never recalculated from the user's current role or department. If no department was recorded, the label is the generic "Manager".

**P2-D11. One migration, `0003`, reshapes the unused `interventions` table.** It is empty everywhere, including the stopped server. The migration:
- renames `hr_user_id` to `actor_id`;
- adds `actor_role` (`hr`, `owner`, `manager`) and `actor_department_id`. Both are a snapshot taken at the time of the action and never updated. `actor_department_id` is the actor's department then, with a composite foreign key to `departments`; it may be null, for example for HR without a department;
- adds `action` (`note`, `escalate`, `edit_handoff`);
- adds check constraints for the action–target combinations in P2-D2: `escalate` needs `blocker_id`, and `edit_handoff` needs `handoff_id`;
- adds `previous_criteria` and `previous_due_date`. A check constraint requires both to be non-null for `edit_handoff` and both null for the other actions;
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

**P2-D14. Interventions never change findings or health.** Phase 1's finding definitions, V1's health rules and every existing metric stay exactly as they are. An intervention appears only in the new `interventions` fields. A finding disappears only when the underlying record changes: the blocker is resolved, the handoff is accepted, or an edited due date is no longer past. It never disappears because an intervention exists.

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
  - An escalation racing the blocker's resolution: either the escalation gets 409, or both succeed with the escalation recorded first. Never an escalation recorded on a resolved blocker.
- Notifier:
  - Recipients are the resolver department's managers, without the actor.
  - Empty recipients (no manager, or the actor is the only one) still record the escalation, return `recipients: "none"` and do not call the notifier.
  - A failing notifier still returns 201 and keeps the record.
  - A rolled-back action logs nothing.
- Action–target combinations: the service refuses each invalid combination (422 or 409). Direct database inserts of an invalid combination, or of an edit missing a previous value, are rejected by the constraints.
- `edit_handoff` stores both previous values when only the criteria changes, and when only the due date changes.
- Snapshot: changing a user's role or department in the database after an intervention leaves its stored role, department and label unchanged.
- Append-only trigger rejects UPDATE and DELETE.
- Outcome checks: each wording in P2-D9, before and after the blocker is resolved or the handoff is accepted. Durations are computed from the stored timestamps, including the "less than a day" case.
- No effect on findings (P2-D14): health, the HR dashboard figures and the Portfolio's five findings are identical before and after recording interventions.
- Visibility: the serialised JSON for participants and for managers contains no note text and no author names where P2-D10 hides them, and no other-side task titles.
- Regression: all 254 existing tests pass; `npm run build` passes.
- Mutation checks: each of these changes must make a test fail:
  - removing the manager scope check;
  - removing the status condition in the handoff edit;
  - removing the escalation lock or the open-blocker recheck;
  - removing the action–target check constraint.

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
- An "Escalated to you" section on My work (deferred; see section 9).

## 9. Questions settled by the review

1. **Participants see interventions in a limited form**, as in P2-D10. HR, the owner and the author see everything. Other people who can read the initiative see the action, target, date and outcome, but never the note, the author's name or the previous values.
2. **"Escalated to you" on My work is deferred.** The log-only notifier delivers nothing, and an inbox would raise questions about acknowledgement, dismissal and repeat escalation. Escalations stay visible in the intervention history and the Portfolio. Revisit this when a real notification mechanism is considered.
