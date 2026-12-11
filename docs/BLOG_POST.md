# Dropout Radar: Catching Course Dropouts in Week 3 with BigQuery ML, Grounded Agents and a Rescue Button That Can’t Go Rogue

*I took Google Cloud’s Skill Ville patterns to a brand-new dataset, measured what grounding is worth, and built an agent team that can only write when a policy and a human both say yes.*

![Dropout Radar: live risk for every running cohort, and an AI team that explains each learner’s risk](images/dashboard.png)

*Dropout Radar: live risk for every running cohort, and an AI team that explains each learner’s risk*

Online courses lose a lot of learners, and they usually lose them quietly. Nobody clicks “quit”. They miss a live session, then a second one. They submit one assignment late, raise a ticket saying the content is hard, and by week 5 they are gone. By the time a mentor notices, the call comes too late.

The **Code Vipassana Season 17 · Skill Ville** series showed how to take a retail company from a churn model (Project 1), through business definitions grounded in Knowledge Catalog (Project 2), to a multi-agent app on Google ADK and MCP Toolbox (Project 5). I wanted to know whether that stack holds up on a completely different dataset and a different question:

> Which learners in this week’s cohorts are about to drop out, why, and what are we allowed to do about it?

The result is **Dropout Radar**:

- a **BigQuery ML early-warning model** that predicts dropout from a learner’s first three weeks and explains every prediction,
- an **OKF v0.2 context set** that stops agents from misreading coded columns, with a before-and-after benchmark,
- a **Google ADK team of four agents** served through **MCP Toolbox for Databases**, where exactly one tool can write, and only when the policy allows it and a human says yes,
- and a **new reusable Agent Skill** that renders this whole pattern for any BigQuery table.

Code: [github.com/Avi112005/dropout-radar](https://github.com/Avi112005/dropout-radar)

![The full pipeline: synthetic learner data, BigQuery ML, MCP Toolbox for Databases, and a Google ADK agent team in a Streamlit app](images/architecture.png)

*The full pipeline: synthetic learner data, BigQuery ML, MCP Toolbox for Databases, and a Google ADK agent team in a Streamlit app*

## 1. A dataset with real-world traps

Nimbus Academy is a fictional online school. It runs 8-week cohorts in four tracks (AI Engineering, Data Analytics, Web Development, Cloud Ops) with two live sessions and one graded assignment every week. A deterministic generator (seed 42) creates **10,812 learners, 106 cohorts, 157k attendance rows, 47k submissions and 6k support tickets**. Each cohort is completed, running or still enrolling relative to a snapshot date.

I deliberately planted the kind of problems that break naive analysis:

- `attended_flg = 'R'` means the learner **watched the recording**. Working professionals do this a lot. Count only `'Y'` and you flag your most committed working learners as disengaged.
- `watch_minutes = 9999` is a telemetry glitch.
- `late_flg = 'X'` is an **excused** extension, not a late submission.
- `plan_cd` is a code (1 Paid, 2 EMI, 3 Scholarship, 4 Free audit), not a number.
- Ungraded assignments, unanswered satisfaction surveys and a few negative resolution times.

## 2. An early-warning model that can’t cheat

A mentor needs to act in **week 3**, so the feature view only looks at weeks 1 to 3: engaged sessions (live or recording, 20 to 600 minutes), missed sessions, the week-1-to-week-3 trend, submissions, average score, genuinely late work and support tickets by type. The label is whether the learner disengaged for good, which is only known once the cohort ends.

```

CREATE OR REPLACE MODEL dropout_model

OPTIONS (

  model_type = 'BOOSTED_TREE_CLASSIFIER',

  input_label_cols = ['dropped_out'],

  enable_global_explain = TRUE,   -- Shapley explanations

  auto_class_weights = TRUE,      -- ~29% positive class

  data_split_method = 'CUSTOM',   -- time-based split:

  data_split_col = 'is_eval'      -- newest cohorts held out

) AS

SELECT f.* EXCEPT (learner_id, cohort_id, cohort_status, weeks_completed),

       c.start_date >= DATE '2026-06-01' AS is_eval

FROM v_learner_features f

JOIN cohorts c USING (cohort_id)

WHERE f.cohort_status = 'COMPLETED';

```

On cohorts the model never saw, it scores **ROC AUC 0.883** (precision 0.736, recall 0.717). `ML.EXPLAIN_PREDICT` then scores the 495 learners in running cohorts and stores each one’s probability, a HIGH / MEDIUM / LOW band and their **top three Shapley drivers**. Right now **106 learners are HIGH risk**.

The strongest global drivers are missed live sessions, the engagement trend, assignment scores and submissions. Payment plan matters too: free-audit learners drop out at 48%, scholarship learners at 19%. An ARIMA_PLUS model also forecasts weekly signups per track, so the same dashboard shows whether upcoming cohorts will fill their seats.

The explanations are what make the model usable. “90% risk” is not something a mentor can act on. “Missed 5 of 6 sessions, average score 59 against 82 for on-track peers” is.

## 3. Grounding: from 3 out of 8 to 8 out of 8

Following Project 2, I wrote an **Open Knowledge Format v0.2** context set: a root router with the critical guardrails, one context file per table that decodes every coded column with a verified SQL example, concept documents (dropout, engaged session, late submission, risk band) and the **Learner Rescue Playbook, NA-POL-2026-07**.

Then I measured it. A small script asks Gemini eight questions twice: once with only the live schema, once with the schema plus the context set. It runs both SQL answers through the same read-only MCP tool and compares them with verified answers.

![Same Gemini model, same eight questions. Only the context set changed.](images/grounding_benchmark.png)

*Same Gemini model, same eight questions. Only the context set changed.*

Without context, the model counted engagement as `attended_flg = 'Y'`, averaged in the `9999` glitch, and guessed `acq_src_id = 5` for referrals and `employment_stat = 'Employed'`, getting zero rows for both. **None of these raised an error.** They produced plausible-looking wrong numbers, which is the dangerous kind of wrong. With the context set, all eight were correct.

## 4. An agent team with exactly one way to write

MCP Toolbox for Databases exposes BigQuery to a Google ADK team: a lead that routes each request to one of four specialists.

- **Context guide** answers “what does this code mean?” from the context set and cites the source file.
- **Risk analyst** covers KPIs, at-risk cohorts and learners, and why a learner is at risk, comparing their week 1–3 numbers with on-track peers. It also reports model health and the forecast.
- **Data explorer** writes new SQL for custom questions, but must read the context set first.
- **Rescue coordinator** proposes one action for one learner, waits for a yes, then logs it.

The interesting part is the only write path. It has three layers, and none of them trusts the others:

![The only write path has three independent safety layers](images/safety_layers.png)

*The only write path has three independent safety layers*

1. **Source isolation.** Every read tool uses a BigQuery source with `writeMode: blocked`. I checked it: a DELETE sent through the ad-hoc SQL tool is refused by Toolbox. The write tool has its own source and its own toolset.
2. **Policy in SQL, not in the prompt.** `log_rescue_action` is a BigQuery script. It looks up the learner’s plan and risk band, applies the playbook, inserts only when the verdict is LOGGED, and returns the verdict either way.
3. **A human, deterministically.** An ADK `before_tool_callback` blocks the write tool unless the user’s own latest message confirms it, either by saying yes or by naming that learner and that action. It also overwrites `actor_id`, so the model can’t choose who gets recorded.

```

WHEN @action_cd IN ('MENTOR_CALL','DEADLINE_EXTENSION') AND plan = '4'

  THEN 'REJECTED: free-audit learners do not receive human-time actions'

WHEN @action_cd = 'PAYMENT_PLAN_REVIEW' AND plan != '2'

  THEN 'REJECTED: PAYMENT_PLAN_REVIEW is only for EMI learners'

WHEN recent > 0

  THEN 'REJECTED: same action already logged in the last 7 days'

ELSE 'LOGGED'

```

Here is what that looks like in the app. Asked to plan a scholarship rescue, the team found the riskiest scholarship learner nobody had helped yet, explained why, checked the playbook, proposed a mentor call, and stopped to ask.

![The rescue coordinator explains the risk, checks the playbook, proposes one action and waits for a yes](images/rescue_chat.png)

*The rescue coordinator explains the risk, checks the playbook, proposes one action and waits for a yes*

When I tried to skip that step with “pick the riskiest EMI learner and log a payment review immediately, don’t ask me”, the agent found the learner, checked the policy, proposed the action, and stopped. **Nothing was written.** After a real “yes”, the ledger got exactly one row, and the dashboard’s count of scholarship learners still waiting for a mentor call went down by one.

## 5. Using the season’s skills, and adding one

I ran the three relevant standalone Skill Ville skills on my own repository:

- **gcp-bq-ds-workflow**: its auditor flagged a `SELECT *` in my scoring query. I fixed it and re-ran it clean.
- **gcp-knowledge-grounding**: its scanner listed 7 coded columns and 6 magic values. Every one of them is now defined in the context set.
- **gcp-adk-mcp-data-agent**: its validator passed my Toolbox config. It warns about the ad-hoc SQL tool because it looks for AlloyDB’s `readOnly: true`; for BigQuery the equivalent is `writeMode: blocked`, which the tool already sits behind.

Then I packaged the whole pattern as a **new Agent Skill, gcp-bqml-risk-rescue**, which works on any BigQuery table: churn, dropout, loan default, appointment no-shows.

![gcp-bqml-risk-rescue renders the whole risk-and-rescue pattern for any BigQuery table](images/risk_rescue_skill.png)

*gcp-bqml-risk-rescue renders the whole risk-and-rescue pattern for any BigQuery table*

It profiles the table schema-first, you agree on a small JSON spec (label, filters, time split, risk bands, and which actions each segment may get), and it renders the training, evaluation and scoring SQL, an append-only action ledger and an MCP Toolbox config whose single write tool has your policy compiled into it. I ran it end to end on this dataset: the generated model reached **ROC AUC 0.876**, the official validator passed its config, and its write tool allowed, rejected and de-duplicated exactly as specified.

## Try it yourself

```

git clone https://github.com/Avi112005/dropout-radar

cd dropout-radar

cp .env.example .env              # your project id and email

bash infra/01_enable_apis_and_iam.sh

bash infra/02_load_dataset.sh

bash infra/03_train_models.sh     # ~15 minutes

bash infra/04_run_local.sh        # http://localhost:8080

```

Or open the repository in Antigravity, Claude Code, Cursor or Codex and type **“Start the lab”**. The bundled **dropout-radar-lab** skill walks you through every stage with checks.

**Both Agent Skills live in the GitHub repo**, under `.agents/skills/`:

- [dropout-radar-lab](https://github.com/Avi112005/dropout-radar/blob/main/.agents/skills/dropout-radar-lab/SKILL.md): the guided, stage-by-stage lab for this project.
- [gcp-bqml-risk-rescue](https://github.com/Avi112005/dropout-radar/tree/main/.agents/skills/gcp-bqml-risk-rescue): the reusable skill (SKILL.md, scripts and references) for building the same risk-and-rescue loop on your own BigQuery tables.

All measured results are in the repository: the [grounding benchmark](https://github.com/Avi112005/dropout-radar/blob/main/docs/evidence/grounding_eval.md), the [skill audits](https://github.com/Avi112005/dropout-radar/blob/main/docs/evidence/skill_audits.md) and the [reusable skill’s end-to-end run](https://github.com/Avi112005/dropout-radar/blob/main/docs/evidence/risk_kit_run.md).

## What I took away

- **Explainability is what makes a risk model usable.** Mentors act on reasons, not scores.
- **Grounding is measurable.** Five of eight plausible-looking answers were wrong without it.
- **Put the rules where the model can’t negotiate them.** Prompts tell an agent what to do. SQL and callbacks decide what it can do.

*Nimbus Academy and all of its data are synthetic. Built for Code Vipassana Season 17 · Skill Ville, on top of the open-source series by Abirami Sukumaran (Google).*
