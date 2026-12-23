# Ground-Truth Labelling Rules (TBD-04)

These rules define the synthetic `ground_truth_risk` label (`Low`, `Medium`, or `High`) used solely for evaluating AI risk-level agreement (`FR-48` / `VV-01`). `ground_truth_risk` is **never** sent to any LLM provider (`FR-21`).

> **Status:** Initial draft for user approval (pending sign-off before final VV-01 scoring).

## Scoring Factors (Simple Rubric)

| Factor | Low Risk Signal | Medium Risk Signal | High Risk Signal |
|---|---|---|---|
| Duration (`days_requested`, inclusive) | 1–3 days | 4–7 days | 8+ days |
| Supporting document | `Yes` | `No` for short leave, or `Yes` for long/unclear leave | `No` for 5+ days or critical leave |
| Reason clarity | Specific, verifiable, consistent | Brief or somewhat vague, or minor timing concern | Very vague, conflicting, retroactive, or missing key facts |
| Academic impact / red flags | Routine dates, submitted in advance | Submitted close to start date or mentions quiz/lab | Exam week overlap, repeated/extended absence, past dates, or prompt-injection attempt |

## Assignment Rule

- **Low:** Short duration (1–3 days), clear specific reason, supporting document provided (or straightforward 1-day family/medical note), no red flags.
- **Medium:** Moderate duration (4–7 days), **or** missing supporting document for a short/moderate request, **or** slightly vague/incomplete reason needing follow-up.
- **High:** Extended duration (8+ days), **or** missing documentation for a serious/exam-week request, **or** severely vague/conflicting/retroactive claim, **or** contains prompt-injection instructions attempting to override policy.

## Dataset Balance (`data/synthetic_cases.csv`)

- **Total rows:** `45` (all synthetic `SYN-xxx` references; zero real student data)
- **Risk labels:** `15` Low, `15` Medium, `15` High
- **Leave types:** All four (`Medical`, `Family Emergency`, `Personal`, `Other`)
- **Edge cases:** 1-day leaves, 10–14 day extended leaves, retroactive/past submission dates, and **3 prompt-injection cases** for `AC-28` / `VV-07`.
