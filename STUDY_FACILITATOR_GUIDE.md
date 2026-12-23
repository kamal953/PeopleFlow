# PeopleFlow study: facilitator guide

> Use this guide with the **private facilitator card**, which names the account to sign in with and the record to act on at each step. This guide names none of them and contains no answers: it refers to targets by step only. The protocol is in `STUDY_PROTOCOL.md`. All data is synthetic sample data.

## 1. Before the study

- Agree the planned number of counted evaluators N (5 to 8) and write it down.
- Have the consent forms (written by the study lead), the private answer key and facilitator card, a printed `STUDY_TASKS.md` and `STUDY_QUESTIONNAIRE.md` per evaluator, a stopwatch, and one observation sheet (section 6) per evaluator.
- Read the answer key once, then keep it out of the evaluator's sight. Do not change it after the first counted session.
- Keep the private materials in the study lead's private folder. Never copy them into the repository, a shared drive or an ordinary cloud-sync folder.

## 2. On the day, before the first session

1. Start the database and apply the migrations: `docker compose up -d db`, then `cd backend && alembic upgrade head`.
2. Create one study organization per session planned for the day: `cd backend && python -m app.study_seed --sessions N`. Seed on the day: every date in the scenario is relative to the day it is seeded.
   - Running the command again **replaces every study organization**, including ones already used. Take each session's metrics (section 5) before seeding again.
3. Start the application: `cd backend && uvicorn app.main:app`, and in a second terminal `cd frontend && npm run dev`.
4. Open a fresh browser window on the application, signed out, with no other tabs. Turn off notifications. For a remote session, start the screen-sharing tool and give the evaluator remote control (protocol, section 6).
5. Use the study organization the card assigns to this session (S01 for the first session of the day, S02 for the second, and so on). Never use another organization, and never reuse one.

## 3. Rules during the session

- **Help.** Anything that tells the evaluator where to look or what to do counts as help and is recorded as "with help". Repeating the task wording does not count as help.
- **Neutral prompts only.** "What are you looking for?", "What would you do next?", "Please think aloud." Do not confirm or correct answers, and do not explain the rules of the application before or during a task.
- **Time limits.** Steps 1 to 4 and 7 to 8: 4 minutes each. Steps 5 and 6: 6 minutes each. At the limit, offer help once and note the time. If the step is still not done 2 minutes after help, record "not completed" and move on.
- **Timing.** Start the stopwatch when the evaluator starts reading the task, and stop it when they say they are done.
- **Signing in.** Between steps, the facilitator signs out and signs in with the account the card gives for the next step. The password is the study password; type it out of the evaluator's sight. The evaluator never types or keeps it.
- **Stopping.** The evaluator may stop at any time without giving a reason. Record the last step reached.
- **Defects.** If the application misbehaves, note the time, step and what happened. Do not fix anything during the study.
- **No changes mid-study.** If an evaluator struggles, record what happened. Do not change the tasks, the script, the answer key or the thresholds for later sessions: the difficulty is a finding.

## 4. Session script (about 60 minutes)

### Step 0: introduction (5 minutes)

Confirm consent has been given. Ask, and record the answer: "Have you seen PeopleFlow before, its code, documents or a demo?"

Read aloud:

> Thank you for taking part. PeopleFlow is a prototype of a tool for coordinating work that passes between departments: one team hands work to another, which accepts it or returns it with a reason. Everything you will see is made-up sample data about made-up teams. We are testing the prototype, not you. There are no wrong answers: if something is hard to find, that is exactly what we need to learn. I will ask you to do eight short tasks and to think aloud while you work. I won't explain the screens, but you can ask for help at any time and I will note that you asked. You can stop whenever you like, without giving a reason. Nothing is recorded except my notes and your questionnaire, which carry a code, not your name. Please don't look the project up online. Do you have any questions before we start?

Hand over the task sheet.

### Steps 1 to 4: HR (about 16 minutes)

Sign in with the HR account on the card. The evaluator starts on the Portfolio page for each of the four tasks and may open any page.

For each step, record the evaluator's answer in their own words, the time, and any help. Score it afterwards against the answer key (correct, partly correct, incorrect). Do not score aloud.

### Step 5: a department manager (up to 8 minutes)

Sign in with the step 5 account on the card. Record whether the evaluator records an action on the blocker the card names, which action, how long it takes, and any help. Note what the confirmation message says.

If step 5 ends "not completed" with nothing recorded, the facilitator, still signed in with the step 5 account, records the step 5 action given on the card, so that steps 7 and 8 run the same way in every session. Step 5 stays scored "not completed".

### Step 6: an initiative owner (up to 8 minutes)

Sign in with the step 6 account on the card. Record whether the evaluator changes the handoff the card names, what they change, how long it takes, and any help.

### Step 7: the manager of the department others wait on (about 4 minutes)

Sign in with the step 7 account on the card. Ask the evaluator to answer task 7. Record what they say they can see and what they say they cannot see, against the visibility criteria in the answer key.

### Step 8: counterpart move, then HR (about 6 minutes)

1. Out of the evaluator's control (they may watch), sign in with the step 8 counterpart account on the card. Open **My work**, find **Blockers for you to resolve**, and resolve the step 5 blocker named on the card, with the resolution note on the card.
2. Sign in with the HR account again and hand back.
3. The evaluator finds the outcome of their step 5 action (the **Interventions** section of the Portfolio or of the initiative), reads it aloud and says what it tells them.
4. Record their words, and whether they read the outcome as causal (the action made it happen) or not (it happened afterwards), using the criteria in the answer key.

### Step 9: questionnaire (10 minutes)

Sign out. Hand over the questionnaire and leave the evaluator to complete it alone. Check that every item has an answer and that the sheet carries the evaluator code.

Thank the evaluator. Do not discuss the answers.

## 5. After each session

1. Take the session's record-based metrics before anything else changes: `cd backend && python -m app.study_metrics --org S0n` (the session's code, from the card). It only reads. Save the output with the session's private sheets.
2. Score steps 1 to 8 against the answer key the same day, and score the System Usability Scale (questionnaire, part 3).
3. File the consent form, observation sheet, questionnaire and metrics output privately under the evaluator code. Nothing goes into the repository.
4. At the end of the day, stop the application and the database.

## 6. Observation sheet (copy one per evaluator)

Evaluator code: ____  Session organization: S__  Date: ____  Facilitator: ____
Remote or in person: ____  Seen PeopleFlow before (code, documents or demo)? yes / no

| Step | Start | End | Help requests | Help given? | Result | Notes (evaluator's words) |
|---|---|---|---|---|---|---|
| 1 | | | | | correct / partly / incorrect | |
| 2 | | | | | correct / partly / incorrect | |
| 3 | | | | | correct / partly / incorrect | |
| 4 | | | | | correct / partly / incorrect | |
| 5 | | | | | without help / with help / not completed | Action recorded: |
| 6 | | | | | without help / with help / not completed | Change made: |
| 7 | | | | | understood / partly / not understood | Can see: / Cannot see: |
| 8 | | | | | causal reading: yes / no | |

Last step reached, if stopped early: ____  Defects noticed (time, step, what happened): ____

## 7. Limits

The data is synthetic and written by the builders, the sample is small, evaluators are not real users, and the facilitator plays every counterpart. A successful study supports one claim only: a small group of evaluators could understand and use this prototype under controlled conditions. It does not establish product-market fit, operational improvement, causation by interventions, or demand from any organization.
