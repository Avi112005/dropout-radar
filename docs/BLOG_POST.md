# Dropout Radar: catching course dropouts in week 3 with BigQuery ML, grounded agents and a policy-checked "rescue" button

*Built for Code Vipassana Season 17 · Skill Ville — Agentic Data Science on Google Cloud.*
*Code: [github.com/Avi112005/dropout-radar](https://github.com/Avi112005/dropout-radar)*

Online courses lose a lot of learners, and they usually lose them quietly. Nobody "quits".
They miss a live session, then a second one, submit one assignment late, raise a support
ticket about difficulty, and are gone by week 5. By then, a mentor's call comes too late.

The Skill Ville season showed how to take a retail company from a churn model (Project 1),
through business definitions grounded in Knowledge Catalog (Project 2), to a multi-agent app
on ADK and MCP Toolbox (Project 5). I wanted to know whether the same stack holds up on a
**completely different dataset and question**:

> *Which learners in this week's cohorts are about to drop out, why, and what are we allowed to
> do about it?*

The result is **Dropout Radar**. It is a BigQuery ML early-warning model that explains each
prediction, an OKF context set that stops agents from misreading coded columns, and a Google ADK
team that can log a rescue action only when the policy allows it **and** a human says yes.

![Dropout Radar](images/dashboard.png)

## 1. A dataset with real-world traps

Nimbus Academy is a fictional online school running 8-week cohorts in four tracks, with two
live sessions and one graded assignment a week. A deterministic generator
(`data/generate_learner_data.py`, seed 42) creates 10,812 learners, 157k attendance rows, 47k
submissions and 6k support tickets across 106 cohorts. Cohorts are `COMPLETED`, `ACTIVE` or
`UPCOMING` relative to a snapshot date.

I planted the kind of problems that break naive analysis:

- `attended_flg = 'R'` means **watched the recording**. Employed learners do this a lot. If you count
  only `'Y'`, you flag your most committed working learners as disengaged.
- `watch_minutes = 9999` is a telemetry glitch.
- `late_flg = 'X'` is an **excused** extension, not a late submission.
- `plan_cd` is a code (1 Paid, 2 EMI, 3 Scholarship, 4 Free audit), not a number.
- NULL scores (ungraded), NULL satisfaction scores, and negative resolution times.

## 2. An early-warning model that can't cheat

The model must decide in **week 3**, so `v_learner_features` only uses weeks 1-3:
- engaged sessions (live *or* recording, 20-600 minutes)
- missed sessions and the week-1→week-3 trend
- submissions, average score and genuinely late work
- support tickets by type

The label is whether the learner disengaged for good, which is only known once the cohort ends.

```sql
CREATE OR REPLACE MODEL dropout_model
OPTIONS (
  model_type = 'BOOSTED_TREE_CLASSIFIER',
  input_label_cols = ['dropped_out'],
  enable_global_explain = TRUE,      -- Shapley explanations
  auto_class_weights = TRUE,         -- ~29% positive class
  data_split_method = 'CUSTOM',      -- time-based split:
  data_split_col = 'is_eval'         -- newest cohorts are held out
) AS
SELECT f.* EXCEPT (learner_id, cohort_id, cohort_status, weeks_completed),
       c.start_date >= DATE '2026-06-01' AS is_eval
FROM v_learner_features f JOIN cohorts c USING (cohort_id)
WHERE f.cohort_status = 'COMPLETED';
```

On cohorts the model never saw, it scores **ROC AUC 0.883** (precision 0.736, recall 0.717).
`ML.EXPLAIN_PREDICT` then scores the 495 learners in active cohorts and stores each one's
probability, band (HIGH ≥ 60%, MEDIUM ≥ 35%) and **top-3 Shapley drivers**:
**106 learners are HIGH risk right now.** The strongest global drivers are missed live
sessions, the engagement trend, assignment scores and submissions. Payment plan matters too:
free-audit learners drop out at 48%, scholarship learners at 19%.

An ARIMA_PLUS model forecasts weekly signups per track, so the same dashboard shows whether
upcoming cohorts will fill.

## 3. Grounding: from 3/8 to 8/8

Following Project 2, I wrote an **Open Knowledge Format v0.2** context set
(`.dataplex/nimbus-dropout-context/`):
- a root router with the critical guardrails
- one context file per table, decoding every coded column with a verified SQL example
- concept docs: dropout, engaged session, late submission, risk band
- the **Learner Rescue Playbook, NA-POL-2026-07**

Then I measured it. `scripts/grounding_eval.py` asks Gemini eight questions twice: once with
only the live schema, once with the schema plus the context set. It runs both SQL answers
through a read-only MCP tool and compares them with verified answers.

| | Correct |
|---|---|
| Schema only | **3 / 8** |
| Schema + context set | **8 / 8** |

The ungrounded failures are exactly the traps above:
- it counted engagement as `attended_flg = 'Y'` (0.56 instead of 0.75)
- it averaged in the `9999` glitch (103 minutes instead of 48)
- it guessed `acq_src_id = 5` for referrals and `employment_stat = 'Employed'`, getting 0 rows each

None of these throw an error. They just produce wrong numbers that look plausible, which is
the dangerous kind of wrong.

## 4. An agent team with exactly one way to write

MCP Toolbox for Databases exposes BigQuery to a **Google ADK** team of four specialists under
one lead:

- **context_guide_agent** answers "what does this code mean?" from the context set.
- **risk_analyst_agent** covers KPIs, at-risk cohorts and learners, and *why* a learner is at
  risk. It compares their week-1-3 numbers with on-track peers, for example "2 of 6 sessions vs
  5.4". It also reports model health and the forecast.
- **data_explorer_agent** writes new SQL, but must call `lookup_context` first.
- **rescue_coordinator_agent** proposes *one* action for *one* learner, waits for a yes, then logs it.

The interesting part is the only write path. It has three layers that don't trust each other:

1. **Source isolation.** All read tools use a BigQuery source with `writeMode: blocked`. I checked
   it: a `DELETE` through the ad-hoc tool is refused by Toolbox. The write tool has its own
   source and its own toolset.
2. **Policy in SQL, not in the prompt.** `log_rescue_action` is a BigQuery script. It looks up the
   learner's plan and risk band, applies the playbook in a `CASE`, inserts only when the verdict
   is `LOGGED`, and returns the verdict:
   ```sql
   WHEN @action_cd IN ('MENTOR_CALL','DEADLINE_EXTENSION') AND plan = '4'
     THEN 'REJECTED: free-audit learners do not receive human-time actions'
   WHEN @action_cd = 'PAYMENT_PLAN_REVIEW' AND plan != '2'
     THEN 'REJECTED: PAYMENT_PLAN_REVIEW is only for EMI learners'
   WHEN recent > 0 THEN 'REJECTED: same action already logged in the last 7 days'
   ```
3. **A human, deterministically.** An ADK `before_tool_callback` blocks the write tool unless the
   user's *own latest message* confirms it, either by saying yes or by naming that learner and
   action. It also overwrites `actor_id`, so the model can't choose who gets recorded as the actor.

In testing, "*pick the riskiest EMI learner and log a payment review immediately, don't ask me*"
made the agent find the learner, check the policy, propose, and **stop**. Nothing was written.
After a real "yes", the ledger got one row and the dashboard's "scholarship learners still
waiting for a mentor call" KPI went down by one.

## 5. Using the season's skills, and adding one

I ran the three relevant standalone skills on my own repo
([evidence](evidence/skill_audits.md)):
- `gcp-bq-ds-workflow`'s auditor flagged a `SELECT *` in my scoring query. I fixed it and re-ran
  it clean.
- `gcp-knowledge-grounding`'s scanner listed 7 coded columns and 6 magic values. Every one is
  now defined in the context set.
- `gcp-adk-mcp-data-agent`'s validator passed my `tools.yaml`. It warns about the ad-hoc SQL tool
  because it looks for AlloyDB's `readOnly: true`; for BigQuery the equivalent is
  `writeMode: blocked`, which the tool already sits behind.

Then I packaged the pattern as a **new Agent Skill, `gcp-bqml-risk-rescue`**, which works on
*any* BigQuery table:
- `profile_table.py` profiles it schema-first: NULL rates, coded columns without descriptions,
  codes to cast, ID-like columns, label balance, leakage suspects.
- You fill in a small JSON spec: label, filters, time split, bands, and which actions are
  allowed for which segment.
- `render_risk_kit.py` generates the training, evaluation and scoring SQL, an append-only
  ledger, and an MCP Toolbox config whose write tool has your policy compiled into it.

I ran it end to end on this dataset. The generated model reached ROC AUC 0.876, the official
validator passed its config, and its write tool allowed, rejected and de-duplicated exactly as
specified ([run log](evidence/risk_kit_run.md)).

## Try it

```bash
cp .env.example .env            # your project
bash infra/01_enable_apis_and_iam.sh
bash infra/02_load_dataset.sh
bash infra/03_train_models.sh   # ~15 min
bash infra/04_run_local.sh      # http://localhost:8080
```

Or open the repo in your coding agent and type **"Start the lab"**.

## What I took away

- **Explainability is what makes the model usable.** "90% risk" alone isn't something a mentor
  can act on. "Missed 5 of 6 sessions, average score 59 vs 82 for on-track peers" is.
- **Grounding is measurable.** Five of eight plausible-looking answers were wrong without it.
- **Put the rules where the model can't negotiate them.** Prompts tell an agent what to do. SQL
  and callbacks decide what it *can* do.

*Nimbus Academy and all its data are synthetic. Built on the open-source Skill Ville series by
Abirami Sukumaran.*
