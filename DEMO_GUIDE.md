# PeopleFlow: presenter's guide to every feature

Live site: the address of your own deployment (sample data only). Run the demo locally or follow `README.md` to deploy it.
If the browser warns that the site is not secure, click Continue: it is a demo without a domain name.

Before each demo, reset the data so every step works from the beginning. On the server, run:

```
sudo -u peopleflow bash -c 'cd /opt/peopleflow/backend && .venv/bin/python -m app.seed'
```

Tip: the sign-in is per browser tab. Open two or three tabs, each signed in as a different person, to show both sides of a handoff at once.

---

## 1. The problem and the idea (say this first, about one minute)

**Problem.** Work that crosses teams (Sales, then Pre-sales, then Product, then Onboarding) fails at the handoffs:

- teams hand work over in chat or email, so nobody sees who is waiting on whom;
- a task counts as "done" even though the next team never accepted what it received;
- when work is sent back, the reason is lost;
- HR and leadership hear about delays late;
- the people who did the cross-team work end up with no recorded evidence of what they learned.

**Idea.** PeopleFlow tracks the *handoff*: one team delivers, the next team accepts it or returns it with a reason. Everything else is built around that: tasks, health, blockers. When a person's part is finished, their reflection and their manager's review become reviewed development evidence. HR sees operational results and people results in one place. Nothing is scored or ranked.

---

## 2. Who is who

There are three account types. Being an initiative's **owner** is not an account type: it is a role per initiative.

| Account type | Can do |
|---|---|
| **HR** | Create initiatives, nominate anyone, reopen declined nominations, see the HR dashboard and the whole Portfolio, read every initiative, report and the reflection and review text |
| **Manager** | Nominate their own direct reports, review a direct report's contribution, resolve blockers assigned to their department, see the Portfolio items that involve their department, and be an initiative owner |
| **Employee** | Accept or decline nominations, do tasks, give and receive handoffs, write a reflection |
| **Initiative owner** (any account) | Manage that initiative: tasks, assignments, dependencies, completing participations and completing the initiative |

Demo people (all in "Organization A"):

| Email | Person | Role in the story |
|---|---|---|
| `hr@org-a.example` | Avery Hart | HR |
| `onboarding.manager@org-a.example` | Grace Okafor | Onboarding manager and **owner** of the demo initiative |
| `sales.employee@org-a.example` / `sales.manager@org-a.example` | Sam Patel / Maya Lopez | Sales; Maya is Sam's manager |
| `presales.employee@org-a.example` / `presales.manager@org-a.example` | Priya Shah / Daniel Kim | Pre-sales |
| `product.employee@org-a.example` / `product.manager@org-a.example` | Tom Becker / Elena Rossi | Product; Tom gives the next handoff |
| `onboarding.employee@org-a.example` | Leo Martin | Onboarding; receives it |
| `hr@org-b.example` | Jordan Blake | A **different organization**, used to show isolation |

The starting story: the initiative "Improve customer onboarding coordination" runs four tasks in a chain. Sales and Pre-sales are finished and their handoffs accepted. Product (Tom) is in progress. Onboarding (Leo) has not started and is waiting for Tom's handoff, which is still a draft.

A third sample organization, **Organization C** (the scenario organization), shows templates and the Portfolio: see section 3.8.

---

## 3. Screen by screen

### 3.1 Sign in
- Every screen carries the **Sample data** label.
- Beside the form, **Demo accounts** lists every person, one row per department, as **Name (Department)** with their designation, email and part in the story. Pick a person and press Enter to sign in as them. Organization C's people are in a separate **Scenario organization** group.
- Inside the app, every person picker (nominate, owner, sponsor, assignee) uses the same label, for example **Elena Rossi (Product) · Manager · product.manager@org-a.example**, grouped by department. After you pick someone to nominate, a line under the picker tells you which account to sign in as so they can answer.
- Say: "Each person sees only what their role allows."

### 3.2 My work (every person's home)
- Four tiles: open tasks, handoffs needing you, nominations waiting, development to do.
- Sections appear only when relevant: **Nominations for you**, **Blockers for you to resolve**, **Handoffs**, **My tasks**, **Team development** (managers), **My development** (employees whose participation is complete), **Initiatives**.
- Say: "The first thing you see is what needs *you*."

### 3.3 Creating an initiative (HR only)
- My work, then **New initiative**: title, objective, success measure, owner, optional sponsor, due date and the departments involved. In Organization C the form can also start from a template (section 3.8).
- Say: "An initiative is a goal with an owner and a measure of success, not just a list of tasks."

### 3.4 The initiative page
Top card: objective, success measure, departments, owner, sponsor, due date and **health**. Then, in order:

1. **Participants.** HR or the owner nominates a person with a role title and hours per week. The nominee sees it on My work and can **accept** or **decline** (a reason is required). HR or the owner can **reopen** a declined nomination. When someone's work is finished, the owner presses **Mark completed**.
2. **Tasks.** The owner creates tasks (title, department, due date, optional assignee) and can assign or reassign a task until it starts. Only people who accepted a nomination can be assigned. The assignee presses **Start** and **Complete**.
3. **Dependencies.** The owner links "this must finish before that can start". If the two tasks are in different departments, a **draft handoff** is created, and the owner writes its acceptance criteria and due date.
4. **Handoffs.** Each card shows the giver, the receiver, the acceptance criteria and a **timeline** of everything that happened. The person whose turn it is sees **Your turn**.
5. **Blockers.** Someone working on a task reports what is blocking them and which department can resolve it. That department's manager (or the owner) resolves it with a note.
6. **Finish.** The owner completes the initiative with an outcome note. After that it is read-only.

### 3.5 Employee development (My work)
- **My development** (employee): after the owner marks their participation completed, they write what they learned and what they want to develop, and optionally claim skills.
- **Team development** (manager): the manager sees their direct reports' reflections and writes a review.

### 3.6 HR dashboard (HR only)
Eight tiles, an initiatives table with health, and four lists of what needs attention. Section 5 explains each figure.

### 3.7 Initiative report
Open it from the initiative page or from the dashboard. It has operational outcomes (tasks, handoffs, blockers) and employee-development outcomes (participants, reviews, skills). It can be read by HR, the owner and participants.

### 3.8 Organization C: templates, planned links and the Portfolio
Sign in as `hr@org-c.example` (Riley Shah). Organization C has five departments (Account Management, Implementation, Integration, Warehouse Operations, Training), each with a manager and an employee, and five initiatives built from three templates. Each initiative carries a planted problem whose cause is known, and one has no real delay.

**Templates (HR).** My work, then **New initiative**, then pick a template, for example "Marketplace or courier integration rollout, version 1". Pick a department for each template role: a department whose name matches the role exactly is filled in, but HR confirms every one. Set a start date; the form shows the earliest allowed due date. Creating the initiative makes one unassigned task per template step, due a set number of days after the start date. Templates cannot be edited: a change would be a new version, and existing initiatives keep the version they came from.

**Planned links (initiative page).** An initiative made from a template lists its planned links, each with a status: **Created**, **Ready**, **Needs assignees**, or **Not possible** with the reason in words. On a ready link, the owner presses **Create link**: the usual link form opens with the template's acceptance criteria and due date filled in, and the owner can change them. Every rule is still checked when the link is created.

**Portfolio (HR and managers).** Findings across the active initiatives, calculated from the records when the page loads:

| Section | What it shows |
|---|---|
| Waiting on a department | Open blockers grouped by the department asked to resolve them; **Shared** when they come from two or more initiatives |
| Repeated returns between departments | Department pairs (giving → receiving) with two or more return events |
| Overdue handoffs | Unaccepted handoffs past their due date, and whether the receiving task is also overdue |
| Template steps (HR only) | For each template version used by two or more active initiatives: per link and per step, how often it was returned, is overdue or finished late |
| Committed hours | Each person's hours a week on accepted participations in active initiatives, sorted by name |

What to show:
- **As Riley (HR):** Integration is the resolver for two open blockers from two initiatives (the courier rollout and the Client Beta go-live), so the group is marked Shared. Implementation → Integration has two return events (Client Alpha). The marketplace rollout's handoff is overdue, and so is the task waiting for it. Vikram Nair (Integration) has 30 hours a week across five initiatives, 6 in each.
- **As Lena Fischer** (`integration.manager@org-c.example`): only items that involve Integration. For blockers that Integration resolves on other departments' tasks, she sees the initiative, the department, the task's status and the days open, but not the task's title.
- **As Hana Sato** (`training.manager@org-c.example`): only Training's items. Client Beta's training task appears with its title, because it is Training's own task. The Implementation → Integration returns do not appear at all.
- **As an employee:** there is no Portfolio link, and the server refuses the request.

Say: "These are facts from the records, not verdicts. Being in several initiatives is not evidence that a person or a team is overloaded, and nothing is ranked."

### 3.9 Interventions (Organization C)
An intervention records what someone did about a finding. Its outcome is worked out from the records each time the page loads, and it says what happened *after* the intervention, never that the intervention caused it. Interventions never change a finding, a health status or a dashboard figure.

| Action | Who | On what |
|---|---|---|
| **Note** | HR (anywhere); the initiative owner; a manager on items that involve their department | An open blocker or a handoff not yet accepted |
| **Escalate** | HR; the owner; a manager whose department's task is blocked by another department (once per person per blocker) | An open blocker only |
| **Edit criteria or due date** | The initiative owner only | A handoff in draft or returned; both previous values are kept |

The sample data starts with two: an HR note on Client Alpha's twice-returned handoff (a day old) and an escalation of the courier rollout blocker by Tomas Silva, the Warehouse Operations manager (two days old).

What to show:
- **As Riley (HR):** the Portfolio's **Interventions** section lists both, in full: author, note and outcome ("Still unaccepted, 1 day after the intervention", "Still open, 2 days after the intervention"). Press **Intervene** on Client Beta's blocker and record a note: it appears with "less than a day after the intervention".
- **As Hana Sato** (Training manager): Client Beta's training task is blocked by Integration, so **Intervene** also offers **Escalate**. Recording it shows "Escalation recorded". Nothing is sent to anyone; the server only writes a log line with ids. A second escalation by Hana is refused.
- **As Lena Fischer** (Integration manager): she sees these interventions because they involve Integration, but with the author's role only ("Warehouse Operations manager", "Training manager", "HR"): no note, no name.
- **As Kofi Mensah** (`implementation.manager@org-c.example`, owner of Client Alpha): on the initiative page, a returned or draft handoff has **Edit criteria or due date**. Change the criteria: the card shows the new text, the handoff stays returned, and the Interventions section shows "Previously: due …; criteria …".
- **As Ishita Rao** (`implementation.employee@org-c.example`, a participant): the initiative page lists the edit and its outcome, without the note, the author or the previous values.

Say: "The person allowed to act records it; there is no approval step. Escalation is recorded, not delivered: there is no email or chat integration in this concept."

---

## 4. The rules the system enforces (the part that makes it trustworthy)

| Rule | How to show it |
|---|---|
| A task cannot start until its incoming handoffs are accepted and its same-department predecessors are completed | As Leo, open the initiative and press **Start** on "Run customer kickoff session": it is refused with the reason |
| A handoff can only be submitted by its giver, and only while the giver's task is in progress | Only Tom sees **Submit** |
| Only the receiver can accept or return | Only Leo sees **Accept** and **Return** |
| A return needs a reason | As Leo press **Return** with the box empty |
| Accepted is final, and the history cannot be edited or deleted | The timeline is permanent (the database itself refuses changes) |
| A task with outgoing handoffs cannot be completed by hand: it completes automatically when the last handoff is accepted | After Leo accepts, Tom's task becomes Completed on its own |
| A handoff cannot be accepted while the giver's task is blocked | As Tom, submit the handoff, then report a blocker on his task; as Leo, try to accept: refused until the blocker is resolved |
| Dependencies cannot form a loop | As Grace, create two new tasks with assignees, link A before B, then try B before A: refused |
| Only accepted participants can be given tasks | A nominated person is not in the assignee list |
| A participation can be completed only if the person finished at least one task | Tom's cannot yet, Sam's can |
| Reflection and review need a completed participation, and can be submitted once | A second attempt is refused |
| Skill evidence must point to the person's own completed task in the same initiative | The skill picker lists only those tasks |
| Only the employee's own manager can review | Daniel cannot review Sam; Grace cannot either |
| A completed initiative is read-only, except marking participations completed | Try adding a task afterwards |

Also worth saying: every action is checked on the server, not just hidden in the screen. One organization can never see another's data (Jordan at Organization B gets "not found" for everything here). Clicking twice or retrying a slow request never creates duplicates.

---

## 5. How health and the dashboard figures are worked out

All numbers are calculated from the records every time the page loads. Nothing is typed in or stored.

**Initiative health**

- **Stalled:** a handoff is overdue *and* the task waiting for it is also overdue, or a handoff has been returned twice or more and is still not accepted.
- **At risk:** not stalled, but there is a delayed task, an overdue handoff or an open blocker. A *delayed* task is overdue and is not simply waiting for a handoff or a blocker.
- **On track:** none of the above.

**Dashboard tiles**

| Tile | Meaning |
|---|---|
| Initiative completion | Completed initiatives divided by all initiatives |
| On-time task completion | Completed tasks finished on or before their due date, divided by completed tasks |
| Pending handoffs | Handoffs not accepted and past their due date |
| Blocker resolution | Average time from raised to resolved ("n/a" until one is resolved) |
| Returned handoffs | Total returns, and how many unaccepted handoffs have a return |
| Participation | People who accepted or completed their participation |
| Feedback completion | Reviewed participations divided by completed participations ("n/a" when none are complete) |
| Skills documented | Different skills with at least one manager-confirmed example |

---

## 6. Privacy, in one table

| Person | Sees the reflection and review text? | Sees that it was submitted / reviewed? |
|---|---|---|
| The employee | Yes | Yes |
| Their manager | Yes | Yes |
| HR | Yes | Yes |
| The initiative owner, other participants | **No** | Yes ("Reviewed" or "Not reviewed") |
| Someone in another organization | **No**, they cannot even see the initiative | No |

A missing review shows as **Not reviewed**. There are no scores, ratings or rankings anywhere. Declined nominations never appear in development records.

---

## 7. Three demo paths

**5 minutes (the handoff).** Sections 3.4 (handoffs only) and 4: Tom submits, Leo returns without a reason, then with one, Tom resubmits, Leo accepts, Leo starts his task.

**10 minutes (handoff plus development).** The 5-minute path, then: Grace marks Sam's participation completed, Sam writes a reflection with a skill, Maya reviews and confirms the skill, HR opens the dashboard and report, Grace opens the same report and sees the text hidden.

**5 minutes (the Portfolio, Organization C).** Section 3.8: Riley's Portfolio, then Lena's and Hana's, to show that a manager sees only the items that involve their department.

**5 minutes (interventions, Organization C).** Section 3.9: Riley's Interventions section and a new note, Hana's escalation, Lena's role-only view, then Kofi edits a returned handoff's criteria.

**20 minutes (everything).** Add: HR creates an initiative; HR nominates Elena, she declines with a reason, HR reopens, she accepts; Grace creates a task and assigns it to Elena; Tom reports a blocker, Daniel resolves it; Grace creates two assigned tasks, links them one way and shows the reverse link being refused; Grace completes the initiative and shows it becoming read-only.

---

## 8. Likely questions

- **Is this real data?** No. It is sample data and is labelled so.
- **Can one company see another's data?** No. Everything is filtered by the signed-in person's organization on the server.
- **Does it rate or rank people?** No, by design.
- **Does it say who is overloaded?** No. Committed hours are the hours a week recorded on accepted participations, with no thresholds, colours or labels. Being in several initiatives is not evidence of overload.
- **Does it send emails or notifications?** No. People see what needs them on My work. An escalation is recorded and the server writes a log line with ids only; nothing is delivered.
- **Does an intervention fix the problem?** The outcome only says what happened after it ("Resolved 2 days after the intervention"). There is no control group, so it never claims cause, and outcomes are not added up into a success rate.
- **What if two people click at once?** Only one succeeds; the other is told the state changed (for example, two people accepting the same handoff).
- **Is it ready for real use?** It works end to end, but it needs HTTPS (which needs a domain name) before real data.

## 9. What is not included

- Real notifications (email, Teams, Slack), an approval step for interventions, reassignment as an intervention and AI features are not built. AI is a later V2 phase, proposed but not approved.
- Templates cannot be created or edited from the screen; they come from the sample data.
- Managers are allowed to nominate and reopen their own direct reports, but only through the API; the screen offers nominating to HR and initiative owners.
- New skills cannot be added from the screen; the skills list is fixed.
- The site is plain HTTP.
