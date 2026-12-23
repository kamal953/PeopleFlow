# Phase 3 proposal: concept-validation and usability study

> **Status: direction approved by the user on 2026-12-23, with decisions P3-D1 to D7 accepted and two clarifications incorporated (section 8).** It becomes buildable when `claude.md` marks it APPROVED. Baseline: Phase 2 closed at commit `02682e5`, 310 backend tests passing.
> This proposal answers the five questions required before Phase 3 can start: the problem, why it belongs in PeopleFlow, what it depends on, scope and exclusions, and acceptance criteria with verification.

## 1. The problem it solves

PeopleFlow has been built and tested by the people who designed it. The tests prove that the rules hold: findings match the planted problems, permissions hold, and concurrent actions behave. What the tests cannot show is whether **someone who did not build it** can:

- read the Portfolio and correctly name the cause of each planted problem;
- record the right intervention, as the right person, without help;
- read an outcome ("Resolved 2 days after the intervention") without taking it as a claim that the intervention caused the result;
- understand what a manager can and cannot see.

They also cannot show whether evaluators find each kind of finding useful.

At the moment, any claim that the concept is useful rests on the builders' own judgement. B1 sets the order "reliable data, then interventions, then optional AI" and says operational value must be shown **without AI** before AI is added. Phase 3 is the step that produces that evidence, or shows its absence, before Phase 4 is even proposed.

## 2. Why it belongs in PeopleFlow

- It is Phase 3 in the approved roadmap (`claude.md` B3): "Controlled concept-validation and usability study: synthetic data, consenting evaluators, scripted scenarios, metrics in B8. Not a trial and not users from a target organization unless the user says so."
- B8 already names the study metrics. Phase 3 turns them into something that can be measured.
- It adds **no product capability**. Everything built in Phase 3 is study tooling (a seed, a read-only metrics script, documents). Evaluators use the product exactly as it is at `02682e5`.
- It protects the product's credibility: a later claim that "evaluators found X useful" will be backed by a fixed protocol, a pre-set answer key and pre-set thresholds, not by a demo.

## 3. What existing functionality it depends on

| Dependency | Where | Used for |
|---|---|---|
| Organization isolation (org_id from the JWT) | V1 | One identical study organization per session, so sessions never see each other's actions |
| Scenario seed builder | `app/seed_scenarios.py` (Phase 0/1) | Building study organizations with the same structure and planted problem types |
| Portfolio findings and manager visibility | `GET /portfolio` (Phase 1) | The cause-identification tasks |
| Interventions, outcomes, edit handoff | Phase 2 | The intervention tasks and outcome-comprehension questions |
| Handoff events, blocker timestamps, intervention rows | V1, Phase 2 tables | The B8 metrics computed from records |
| Idempotency, permissions, "Sample data" labels | V1 to Phase 2 | Unchanged; evaluators meet the real rules |

Nothing in Phase 3 changes any of these. The Phase 1 and Phase 2 behaviour, tests and migrations stay as they are.

## 4. Scope

Phase 3 has two parts. **Part A** is what Claude Code builds and verifies. **Part B** is the study itself, which the user runs with real evaluators. Claude Code cannot run sessions with people, and does not claim to.

### Part A: the study kit (buildable once approved)

1. **Study scenario variation (P3-D2).** A new scenario set built from the same three templates, with the same problem types as Organization C but different initiative names, a different shared department and a different repeatedly-returned pair. The answer key therefore isn't the one printed in DEMO_GUIDE.md and `claude.md`, and a presenter who knows the Organization C demo can't run the study from memory.
   - Planted problems (proposed; each with a known cause, asserted by tests):
     1. a handoff returned twice between a pair other than Implementation → Integration;
     2. an overdue handoff whose successor task is also overdue;
     3. two initiatives with open blockers resolved by the same department, other than Integration;
     4. one initiative with no real delay;
     5. two pre-seeded interventions, written through `services/interventions.py` and chosen so that they cannot interfere with the evaluator's actions (section 8.1).
   - Generic names only; no real company or client names.
2. **Study seed command.** `python -m app.study_seed --sessions N` creates N identical study organizations, "Study S01" to "Study S0N". Each has pseudonymous accounts (for example `hr@s01.study.example`) and no real names. It is a separate command: `python -m app.seed` and the login page's demo list stay as they are. Running it again replaces only the study organizations.
3. **Metrics script, read-only.** `python -m app.study_metrics --org S01` prints the record-based B8 metrics for one study organization as JSON and as a Markdown table (section 6). It is a script, not an endpoint, and it never writes.
4. **Study documents** (in the repository, sample content only):
   - `STUDY_PROTOCOL.md`: purpose, evaluator profile, consent procedure, session flow, data handling, pre-set thresholds and their stopping rule, and the limits of the evidence;
   - `STUDY_FACILITATOR_GUIDE.md`: the session script minute by minute, including the counterpart moves the facilitator makes as other roles. It refers to targets by step ("the blocker the evaluator escalated in step 5"), never by name; the exact accounts and targets are on the private facilitator card;
   - `STUDY_TASKS.md`: the evaluator task sheet. It contains no answers, and no account, department or initiative name that would give one away;
   - `STUDY_QUESTIONNAIRE.md`: the post-session questionnaire (section 6);
   - `STUDY_RESULTS_TEMPLATE.md`: the aggregate results report, with a section listing every limit.
5. **Answer key and facilitator card.** The expected answers, the evidence and the scoring criteria for each task, plus a facilitator card with the exact accounts and targets for each step. Both are fixed before the first session and held **outside the public repository** (P3-D6). The tests never read them: they assert the scenario facts independently (section 8.2).
6. **Pilot dry run.** Claude Code runs the whole facilitator script against a fresh study organization in a headless browser, playing every role. This shows that each task can be completed and that each counterpart move works. Pilot data is never counted as study data.

### Part B: running the study (the user, after Part A is accepted)

- Recruit consenting evaluators (P3-D4), run the sessions per the protocol, and fill in the questionnaire and observation sheets keyed by evaluator code (E01, E02, and so on).
- Run `study_metrics` per session and record the output.
- Fill in the results report from the aggregates. Claude Code can help aggregate anonymised sheets on request. Raw sheets never enter the repository.

### Session design (proposed, about 60 minutes)

| Step | Persona the evaluator uses | Task (answers in the private key) |
|---|---|---|
| 0 | none | Consent (outside the app), a 2-minute product introduction read from the script, no training |
| 1 | HR | Which department are two initiatives waiting on? |
| 2 | HR | Which handoff keeps coming back, and between which departments? |
| 3 | HR | Is any handoff overdue and holding up the next task? |
| 4 | HR | Which initiative has no real delay? |
| 5 | Manager of a blocked department | Record the right intervention for the blocker on your team's task (expected: escalate) |
| 6 | Initiative owner | The returned handoff's criteria are the problem. Fix them (expected: edit criteria) |
| 7 | Manager of the resolver department | What can you see about the intervention from step 5, and what can't you see? |
| 8 | HR | The facilitator, as the resolver, resolves the blocker. Read the outcome aloud and say what it means (checks the "after, not because" reading) |
| 9 | none | Questionnaire |

Evaluators switch personas through accounts the facilitator gives them from the private card. The facilitator plays every counterpart (giver, receiver, resolver) by following the script, so every session sees the same sequence. The personas are fixed by the seed (section 8.1); for example, the step 5 manager is not the owner of that initiative, so the intervention is recorded with a department-manager label.

## 5. Explicit exclusions

- **No AI**, and nothing sent to an AI provider.
- **No real employee data** and **no users from a target organization**, unless the user says so in writing. Evaluators work only with synthetic data.
- **No new product features** and no change to Phase 0–2 behaviour, rules, wording or migrations. Defects found during the study are recorded in the results and fixed only through a separately approved change.
- **No new tables, endpoints or dependencies.** No in-app telemetry, click tracking, recording or analytics (P3-D3). Time on task is measured by the facilitator.
- **No deployment for remote evaluators** unless P3-D1 chooses it. That would reopen the Phase 0 decisions on HTTPS, domain and access control first.
- **No storing of evaluator identities** in the app or the repository. No video or audio recording.
- **No metric for "proposed interventions managers accept".** B8 lists it, but proposals exist only with Phase 4 recommendations. It is reported as "not applicable in Phase 3" and nothing stands in for it.
- **No causal claims** about interventions, **no claim about any organization's operations**, and **no claim of production readiness**.
- The study variation is **not** the Phase 4 held-out AI evaluation set unless the user later decides so. It would then still have to meet B8's conditions.

## 6. Acceptance criteria and verification

### 6.1 Metrics

**Record-based (B8), computed by `study_metrics` per study organization at session end:**

| B8 metric | Definition used |
|---|---|
| Time a handoff stays unaccepted | Per handoff: from its first `submit` event to its `accept` event, or to the end of the session if not accepted |
| How often handoffs are returned | Return events per handoff, and handoffs with at least one return |
| How long blockers stay open | `resolved_at − created_at`, or open at the end of the session |
| Proposed interventions managers accept | Not applicable in Phase 3 (section 5) |
| How often a finding is gone after intervention | Of the interventions recorded in the session, how many have their target finding gone at session end, worded "after", never "because of" |
| Whether managers rate findings useful | Questionnaire only (below) |

In a scripted study these record figures mostly describe the scenario and the facilitator's scripted moves. They check that the measurement works and give the session's figures; they are **not** evidence that behaviour improved. The evidence of usefulness comes from the measures below.

**Observed and questionnaire measures:**
- **Cause identification:** per planted problem, whether the evaluator names the cause the answer key records (correct, partly correct, or incorrect, using criteria written in the key).
- **Task success** for tasks 5 and 6: completed without help, completed with help, or not completed. Plus time on task (facilitator stopwatch) and the number of help requests.
- **Comprehension:**
  - task 7 (manager visibility);
  - task 8, whether the evaluator reads the outcome as causal (yes or no).
- **Usefulness:** a 5-point rating for each finding type (waiting on a department, repeated returns, overdue handoffs, committed hours) and for interventions, plus one open comment each.
- **Usability:** the standard 10-item System Usability Scale.

### 6.2 Thresholds, fixed before the first session (P3-D5, accepted)

| Measure | Proposed threshold |
|---|---|
| Cause identification | at least 80% of evaluators correct, for each planted problem |
| Tasks 5 and 6 | at least 80% completed without help |
| Outcome read as causal (task 8) | at most 1 evaluator |
| Usefulness | median at least 4 of 5, for each finding type |
| System Usability Scale | mean at least 68 |

**Counting rule for "80%".** With N counted evaluators, a threshold of 80% means at least ⌈0.8 × N⌉ of them:

| N | 5 | 6 | 7 | 8 |
|---|---|---|---|---|
| Required | 4 | 5 | 6 | 7 |

Every percentage in the results is reported with its numerator and denominator (for example "5 of 6, 83%"). With 5 to 8 evaluators, the results describe this group; they are not a statistical estimate for any wider population, and they do not establish broad market validation.

The thresholds and the answer key are fixed and dated before the first counted session and never changed afterwards. Every result is reported, including those that miss a threshold. A missed threshold is a finding, not a reason to re-run the study until it passes.

### 6.3 Phase 3 build acceptance (Part A)

- **Tests (real PostgreSQL):**
  - each planted problem in the study variation appears in the Portfolio as defined;
  - "no real delay" has no finding;
  - study organizations are identical to each other and isolated from Organizations A, B, C and each other;
  - running `study_seed` again replaces only study organizations;
  - `study_metrics` matches independent SQL on a scripted sequence of actions;
  - `study_metrics` writes nothing (a row-count check before and after);
  - **session executability:** on a fresh study organization, the whole scripted sequence runs through the API with the expected results: the step 5 escalation gives 201 with a non-empty recipient list and no duplicate refusal, the step 6 edit gives 201, the facilitator's counterpart moves succeed, and the step 8 outcome reads "Resolved … after the intervention" while the seeded open intervention stays open;
  - **no answers in public documents:** a test reads `STUDY_TASKS.md` and `STUDY_FACILITATOR_GUIDE.md` and fails if either names a planted answer (the shared department, the repeatedly-returned pair, the overdue handoff's initiative or tasks, the no-delay initiative) or a study account;
  - no real-looking personal data in the study seed (pseudonymous names and the `.study.example` domain only);
  - the 310 existing tests pass unchanged, and `npm run build` passes.
- **Mutation checks:** each must make a test fail:
  - removing a planted problem from the variation;
  - changing a metric definition (for example measuring unaccepted time from the handoff's `created_at` instead of its first `submit` event);
  - dropping the org filter in `study_metrics`.
- **Pilot dry run:** the full facilitator script, run in a headless browser on a fresh study organization, ends with every task completable and every counterpart move working.
- **Documents:** each document exists and states the limits of the evidence. The answer key exists outside the repository, and the tests check the facts it states.

### 6.4 Phase 3 completion (Part B)

Phase 3 is complete when the user has run the planned sessions and the results report is filled in from aggregates. The report must include the limits below, and the user must have reviewed it. Whether the results justify proposing Phase 4 is then the user's decision.

**Limits every report states:** the data is synthetic and was written by the builders; the sample is small; evaluators are not real PeopleFlow users; the facilitator played every counterpart; the results show whether the concept is usable and understood in a controlled setting. They do not show that it works on real operations, that interventions cause improvement, or that any organization has these problems. A successful study supports one claim only: a small group of evaluators could understand and use this prototype under controlled conditions. It cannot establish product-market fit, operational improvement, or demand from any organization.

## 7. Decisions (all accepted by the user on 2026-12-23)

| # | Decision | Recommendation |
|---|---|---|
| P3-D1 | Session mode: in person or screen share on a local machine, or a deployed copy for remote evaluators | **Accepted: local.** In person is simplest. A remote evaluator must operate the application themselves, not watch the facilitator: the session then uses a screen-sharing tool that gives the evaluator remote control of the facilitator's local study environment. Nothing is deployed, so the Phase 0 HTTPS and access decisions stay closed |
| P3-D2 | Study scenarios: a new variation, or reuse Organization C | **Accepted: new variation.** Organization C's answers are published in the repository and rehearsed in demos |
| P3-D3 | Measurement: facilitator observation only, or in-app instrumentation | **Accepted: facilitator only.** In-app instrumentation would need a new table and privacy design, and can be proposed later if needed |
| P3-D4 | Evaluators: number and profile | **Accepted: 5 to 8** consenting adults with HR, people-manager or operations-coordination experience; not staff of a target organization unless the user says so; recruited by the user |
| P3-D5 | Thresholds | **Accepted: as in 6.2**, with the count rule ⌈0.8 × N⌉, fixed before the first counted session |
| P3-D6 | Where the answer key and raw sheets are kept | **Accepted: outside the public repository**, with the user. Only aggregate, anonymised results may be committed, after the user reviews them |
| P3-D7 | Consent form | **Accepted: written by the user.** The study proceeds only with informed, voluntary participation. It says: synthetic data only, no recording, responses kept by evaluator code, aggregate results may be shared. Legal review if the user is unsure (as `claude.md` advises for anything touching personal data). This proposal makes no compliance claim |

## 8. Clarifications required before approval (incorporated 2026-12-23)

### 8.1 Pre-seeded interventions do not interfere with the session

The seed fixes every persona, target and seeded intervention, so the scripted steps are always executable:

| Item | Definition |
|---|---|
| Shared resolver department | Department R resolves two open blockers: blocker X in initiative X, blocker Y in initiative Y |
| Step 5 persona | The manager of the department whose task carries blocker X. That department is not R, and this manager does not own initiative X |
| Step 6 persona | The owner of the initiative with the twice-returned handoff (status `returned`, giver task in progress) |
| Step 7 persona | The manager of department R |
| Step 8 counterpart | The facilitator, as the manager of department R, resolves blocker X |
| Seeded intervention 1 (open outcome) | An **escalation** of blocker **Y** by the **owner of initiative Y**: a different actor and a different blocker from step 5. It stays open throughout the session |
| Seeded intervention 2 (resolved outcome) | An **HR note** on the no-delay initiative's blocker, recorded before that blocker was resolved: "Resolved less than a day after the intervention" |

No seeded escalation is by the step 5 persona or on blocker X, so the evaluator's escalation can never be refused as a duplicate (B5: at most one escalation per blocker per actor). The seeded note has no uniqueness rule. Nothing is seeded on the twice-returned handoff, so step 6 meets no earlier edit. In step 7, R's manager sees both escalations with role labels only, and in step 8 the evaluator's escalation becomes resolved while the seeded one stays open, which gives a contrast to read. The session-executability test (6.3) checks all of this on a fresh study organization.

### 8.2 The answer key stays private

- The answer key and the facilitator card live only outside the public repository. No test, script or document in the repository reads them, refers to their location, or needs them to be present.
- The tests assert the scenario facts directly from the seed and the API: which department two initiatives wait on, which pair has two return events, which handoff is overdue with its successor, which initiative has no finding, and the seeded interventions' outcomes.
- `STUDY_TASKS.md` and `STUDY_FACILITATOR_GUIDE.md` contain no answers. A test enforces this (6.3).
- **Residual risk, stated plainly.** The repository is public, and the study seed's code and tests describe the planted problems, as Organization C's do. Someone who reads the repository could work out the answers. The protocol therefore does not point evaluators to the repository, the briefing asks them not to look the project up before or during the session, and the results report records any evaluator who says they had seen it. Keeping the seed itself out of the repository would remove this risk, but it would also make the study impossible to check, so it is not proposed.

## 9. Order of work

1. **Slice 3a:** study scenario variation, `study_seed`, tests and mutation checks.
2. **Slice 3b:** `study_metrics`, tests and mutation checks.
3. **Slice 3c:** the study documents, the private answer key and the pilot dry run.

After each slice: the full suite and the build. One report at the end of Part A. Then the user runs Part B.
