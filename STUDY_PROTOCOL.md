# PeopleFlow concept-validation and usability study: protocol

> **Status.** Approved specification: `claude.md` B5a (2026-12-23). The thresholds in section 10 were fixed on **2026-12-23**, before any counted session, and are never changed afterwards. PeopleFlow is a product concept on **synthetic sample data**; this study is not a trial and has no real users or real data.

## 1. Question

The automated tests show that PeopleFlow's rules hold. They cannot show whether people who did not build it can use it. This study asks whether a small group of evaluators can:

1. name the cause of each planted problem from the Portfolio;
2. record a fitting intervention, as the right person, without help;
3. read an intervention's outcome without taking it as a causal claim;
4. understand what a manager can and cannot see;

and whether they find each kind of finding useful. This is the evidence the roadmap requires before any AI feature is considered.

## 2. What the results can and cannot show

- The data is synthetic and written by the builders, the sample is small, evaluators are not real users, and the facilitator plays every counterpart.
- A successful study supports one claim only: a small group of evaluators could understand and use this prototype under controlled conditions.
- It does not establish product-market fit, operational improvement, causation by interventions, or demand from any organization.
- With 5 to 8 evaluators the results describe this group. They are not a statistical estimate for any wider population.

## 3. Roles

- **Study lead** (the project owner): recruits evaluators, writes the consent form, keeps the private materials, runs or supervises every session, and fills in the results.
- **Facilitator**: runs the session from `STUDY_FACILITATOR_GUIDE.md` and the private facilitator card, plays every counterpart, and keeps the observation sheet. May be the study lead.
- **Evaluator**: a consenting adult who works through `STUDY_TASKS.md` and answers `STUDY_QUESTIONNAIRE.md`.

## 4. Evaluators

- **5 to 8** consenting adults with HR, people-manager or operations-coordination experience, recruited by the study lead. The planned number N is written down before the first counted session.
- Not staff of a target organization, unless the study lead decides otherwise in writing.
- Not people who helped build PeopleFlow.
- Each evaluator is known in every study record only by a code (E01, E02, and so on). Names and contact details stay with the consent forms, never in the application or the repository.
- Before the session the facilitator asks whether the evaluator has seen PeopleFlow before (its code, documents or a demo). The answer is recorded and reported; it does not exclude anyone.

## 5. Consent

- The study lead writes the consent form. Participation is informed and voluntary, and consent is obtained outside the application before the session starts.
- The form says what is collected (facilitator notes, questionnaire answers, and the records of the session's study organization), that nothing is recorded on audio or video, how long the raw sheets are kept, and that the evaluator may stop at any time without giving a reason.
- This protocol makes no claim that the study complies with any law. If in doubt, the study lead obtains qualified legal review before the first session.

## 6. Setting

- Sessions run on the facilitator's own computer, with nothing deployed. In person is simplest.
- A remote evaluator must operate the application, not watch it. The session uses a screen-sharing tool that gives the evaluator remote control of the facilitator's local study environment. The evaluator never receives an address, account or password of their own.

## 7. Materials

| Material | Where it is kept |
|---|---|
| `STUDY_PROTOCOL.md` (this file), `STUDY_FACILITATOR_GUIDE.md`, `STUDY_TASKS.md`, `STUDY_QUESTIONNAIRE.md`, `STUDY_RESULTS_TEMPLATE.md` | Public repository. They contain no answers. |
| Answer key (expected answers, evidence and scoring criteria) and facilitator card (accounts and records for each step) | Private, with the study lead, outside the public repository. Fixed before the first counted session. |
| Consent forms, observation sheets, questionnaires, metrics output per session | Private, with the study lead. Never committed. |
| Aggregate, anonymised results | May be committed after the study lead reviews them. |

The private materials are kept in a private local folder outside the repository, on an encrypted device where available, with an encrypted backup. Only the study lead and authorised facilitators can open them. They are never put in a public repository, a shared drive or an ordinary cloud-sync folder.

Residual risk: the public seed code and tests describe the planted problems. Evaluators are not pointed to the repository, are asked not to look the project up before or during the session, and the results record anyone who had seen it.

## 8. Data and measurement

- Each session uses its own study organization ("Study S01", "Study S02", and so on), created on the day by `python -m app.study_seed --sessions N`. Accounts are pseudonymous and use the `.study.example` domain.
- There is no in-application telemetry, tracking, recording or analytics. The facilitator measures time on task with a stopwatch and records observations by hand.
- Nothing is sent to an AI provider.
- At the end of each session the facilitator runs `python -m app.study_metrics --org S0n` (read-only) and keeps the output with that session's private sheets.

## 9. Session (about 60 minutes)

| Step | Evaluator's role in the application | Task |
|---|---|---|
| 0 | none | Consent (already obtained), the scripted introduction (2 minutes). No tutorial. |
| 1–4 | HR | Find four things in the Portfolio and name their causes (see `STUDY_TASKS.md`). |
| 5 | A department manager whose task is blocked | Raise the blocker with the department it waits on. |
| 6 | An initiative owner | Fix a handoff that keeps being returned. |
| 7 | The manager of the department others wait on | Describe what this manager can and cannot see. |
| 8 | HR | Read the outcome of the step 5 action after the facilitator, in another role, has made a change. |
| 9 | none | Questionnaire. |

The facilitator signs the evaluator in for each step and plays every counterpart from the script, so every session sees the same sequence.

## 10. Measures and thresholds

**Observed and questionnaire measures:**
- **Cause identification**, per planted problem (steps 1 to 4): correct, partly correct or incorrect, by the criteria in the answer key.
- **Task success**, steps 5 and 6: completed without help, completed with help, or not completed; plus time on task and the number of help requests.
- **Comprehension**: step 7 (manager visibility), and step 8: whether the outcome was read as causal (yes or no).
- **Usefulness**: a 5-point rating for each finding type (waiting on a department, repeated returns between departments, overdue handoffs, committed hours) and for interventions, each with an optional comment. The four finding types are compared with the threshold below. The interventions rating is **descriptive only**: it is reported as its median, distribution and comments, with no pass or fail.
- **Usability**: the 10-item System Usability Scale (SUS), scored 0 to 100.

**Thresholds** (fixed 2026-12-23). "80%" means at least ⌈0.8 × N⌉ of the N counted evaluators:

| N counted | 5 | 6 | 7 | 8 |
|---|---|---|---|---|
| Required for 80% | 4 | 5 | 6 | 7 |

| Measure | Threshold |
|---|---|
| Cause identification | at least ⌈0.8N⌉ correct, for each planted problem |
| Steps 5 and 6 | each completed without help by at least ⌈0.8N⌉ |
| Outcome read as causal (step 8) | at most 1 evaluator |
| Usefulness | median at least 4 of 5, for each of the four finding types |
| Usefulness of interventions | descriptive only: no threshold |
| System Usability Scale | mean at least 68 |

**Record-based measures** (computed by `study_metrics` per study organization at session end):
- time a handoff stays unaccepted (first submit to accept, or to session end);
- return events per handoff, and handoffs returned at least once;
- blocker open time (`resolved_at − created_at`, or open at session end);
- interventions whose target closed after the intervention: the blocker was resolved, or the handoff accepted, after it was recorded. Worded "after", never "because";
- proposed interventions managers accept: **not applicable** until AI recommendations exist, with nothing standing in for it.

In a scripted study these figures describe the scenario and the scripted moves. They show that the measurement works; they are not evidence that behaviour improved.

## 11. Rules for counting and reporting

- Every percentage is reported with its numerator and denominator ("5 of 6, 83%").
- Every result is reported, including those that miss a threshold. A miss is a finding, not a reason to re-run sessions or add evaluators.
- Nothing is changed once the first counted session has started: not the protocol, the task sheet, the questionnaire, the answer key or the thresholds, even if an evaluator struggles. A difficulty is recorded as a finding.
- No threshold is added, removed or changed after responses have been seen.
- The study ends after the N planned counted sessions. A session the evaluator stops early is reported as incomplete, with the steps it reached, and is not replaced to reach a threshold. If a technical fault (not the evaluator) prevents a session, the study lead records it and may add one session; the results state the fault and the decision.
- Pilot sessions are marked as pilots and never counted.
- Defects found during the study are recorded in the results. The application is not changed during the study; a fix needs a separately approved change.

## 12. Pilot

Before the first counted session, Claude Code ran the whole facilitator script in a headless browser on a fresh study organization, playing every role, to show that each step can be completed and each counterpart move works. Its data is not study data and was deleted afterwards. The study lead may also run a pilot with a person who is then not counted.

Pilot of 2026-12-23: every step was completed and every counterpart move worked. It found two defects. The metrics script failed on Windows when its output was redirected to a file; this was fixed before any session, and a test now covers it. The manager's Portfolio shows "a" instead of "an" before a department name that starts with a vowel; this is application wording, and with the study lead's approval it was corrected on 2026-12-24, before any session.

## 13. Not part of this study

AI, real employee data, users from a target organization (unless the study lead decides so in writing), changes to the application, deployment, evaluator identities in the application or the repository, audio or video recording, and use of the study scenarios as an AI evaluation set.
