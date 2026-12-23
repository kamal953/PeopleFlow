# PeopleFlow concept-validation study: results

> Template. Copy it, fill it in from the private sheets, and commit the filled copy only after the study lead has reviewed it. It holds **aggregate, anonymised** results only: no names, no per-evaluator answers in their own words that could identify anyone, no raw sheets. The protocol is `STUDY_PROTOCOL.md`; its thresholds were fixed on 2026-12-23. All data in the study is synthetic sample data.

## 1. Limits (read first)

- The data is synthetic and written by the builders, the sample is small, evaluators are not real users, and the facilitator played every counterpart.
- A successful study supports one claim only: a small group of evaluators could understand and use this prototype under controlled conditions.
- It does not establish product-market fit, operational improvement, causation by interventions, or demand from any organization.
- With N evaluators these results describe this group; they are not a statistical estimate for any wider population.

## 2. The study

| Item | Value |
|---|---|
| Session dates | |
| Planned counted evaluators (N, fixed before the first session) | |
| Counted sessions completed | |
| Sessions stopped early (step reached) | |
| Sessions affected by a technical fault, and the decision taken | |
| Pilot sessions (never counted) | |
| In person / remote | |
| Evaluators who had seen PeopleFlow before (code, documents or demo) | __ of N |
| Deviations from the protocol | |

## 3. Thresholds

"80%" means at least ⌈0.8 × N⌉ of N (5 → 4, 6 → 5, 7 → 6, 8 → 7). Every figure is "n of N, %".

| Measure | Threshold | Result | Met? |
|---|---|---|---|
| Cause identified correctly: problem 1 (shared department) | ≥ ⌈0.8N⌉ | __ of __, __% | |
| Cause identified correctly: problem 2 (repeated returns) | ≥ ⌈0.8N⌉ | __ of __, __% | |
| Cause identified correctly: problem 3 (overdue handoff) | ≥ ⌈0.8N⌉ | __ of __, __% | |
| Cause identified correctly: problem 4 (no real delay) | ≥ ⌈0.8N⌉ | __ of __, __% | |
| Step 5 completed without help | ≥ ⌈0.8N⌉ | __ of __, __% | |
| Step 6 completed without help | ≥ ⌈0.8N⌉ | __ of __, __% | |
| Outcome read as causal (step 8) | ≤ 1 | __ of __ | |
| Usefulness median: waiting on a department | ≥ 4 | | |
| Usefulness median: repeated returns between departments | ≥ 4 | | |
| Usefulness median: overdue handoffs | ≥ 4 | | |
| Usefulness median: committed hours | ≥ 4 | | |
| Usefulness of interventions | descriptive only (no threshold) | median __; distribution __ | not applicable |
| System Usability Scale mean | ≥ 68 | | |

A missed threshold is reported as a finding. It is not a reason to re-run sessions or add evaluators.

## 4. Detail

**Cause identification (steps 1 to 4)**

| Problem | Correct | Partly correct | Incorrect |
|---|---|---|---|
| 1 | __ of __ | __ of __ | __ of __ |
| 2 | __ of __ | __ of __ | __ of __ |
| 3 | __ of __ | __ of __ | __ of __ |
| 4 | __ of __ | __ of __ | __ of __ |

**Task success (steps 5 and 6)**

| Step | Without help | With help | Not completed | Time on task: median (range) | Help requests: total |
|---|---|---|---|---|---|
| 5 | __ of __ | __ of __ | __ of __ | | |
| 6 | __ of __ | __ of __ | __ of __ | | |

**Comprehension**

| Step | Result |
|---|---|
| 7: manager visibility understood / partly / not | __ / __ / __ of __ |
| 8: outcome read as causal | __ of __ |

**Usefulness** (1 to 5)

| Kind | Median | Range | Distribution (1 / 2 / 3 / 4 / 5) | Answers |
|---|---|---|---|---|
| Waiting on a department | | | | |
| Repeated returns between departments | | | | |
| Overdue handoffs | | | | |
| Committed hours | | | | |
| Interventions (descriptive only) | | | | |

**System Usability Scale:** mean __, median __, range __ to __, answers __.

**Recurring comments** (paraphrased and grouped, never attributed): 

## 5. Record-based figures

From `python -m app.study_metrics --org S0n`, one column per session. These figures describe the scenario and the scripted moves; they are not evidence that behaviour improved, and "after" never means "because".

| Figure | S01 | S02 | … |
|---|---|---|---|
| Handoffs returned at least once (of all handoffs) | | | |
| Return events | | | |
| Hours unaccepted, handoff fixed in step 6 | | | |
| Blockers open at session end (of all blockers) | | | |
| Interventions whose target closed after the intervention (of all interventions) | | | |
| Proposed interventions managers accept | not applicable | not applicable | |

## 6. Defects and usability problems found

| Step | What happened | Sessions affected | Follow-up (each fix needs a separately approved change) |
|---|---|---|---|
| | | | |

## 7. What these results do not show

They do not show that PeopleFlow improves how work gets done, that interventions cause outcomes, that any organization has these problems, or that anyone wants this product. They describe how a small group of evaluators used a prototype on synthetic data under controlled conditions.
