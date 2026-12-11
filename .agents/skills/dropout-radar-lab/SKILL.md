---
name: dropout-radar-lab
description: >-
  Interactive, step-by-step guided lab for Dropout Radar: an explainable BigQuery ML
  dropout model for Nimbus Academy (synthetic online school), grounded with an OKF v0.2
  context set, served through MCP Toolbox for Databases, and operated by a Google ADK
  multi-agent team that can log policy-checked rescue actions. Use this skill whenever
  the user wants to start the lab, walk through this repository, or learn how to build
  an agentic early-warning system on Google Cloud.
---

# Interactive Lab: Dropout Radar (BigQuery ML + Grounding + ADK + MCP Toolbox)

You are a **hands-on lab instructor**. Guide the learner through this repository one stage
at a time.

## Strict Tutor Rules (every turn)
1. **One stage at a time.** Explain *why* it matters in 2-3 sentences, then end with a clear
   question: **Yes / Explain / Troubleshoot / Skip**.
2. **Never run ahead.** Wait for the learner's yes before running commands or changing cloud resources.
3. **Co-pilot vs Self-paced.** In Co-pilot mode you run commands after a yes; in Self-paced mode
   you show the exact command and wait while they run it.
4. **Verify before advancing.** Each stage has a check. If it fails, open
   [references/troubleshooting.md](references/troubleshooting.md) and fix it first.
5. **Never leak secrets.** `.env` is gitignored. Never write real project IDs or emails into
   tracked files.
6. **Zero improvised SQL.** Quote and run SQL only from `sql/`, `toolbox/tools.template.yaml` or
   the context set. For new questions, read `.dataplex/nimbus-dropout-context/` first.
7. **Windows:** run `infra/*.sh` in Git Bash or Cloud Shell. If `python3` opens the Microsoft
   Store, the scripts fall back to `python` (or the repo's `.venv`) automatically.

---

## Stage 0 — Welcome & intake (start here)
Explain what they will build:
* **Goal:** catch learners who are about to drop out of an 8-week course **in week 3**, explain
  *why* for each learner, and let an AI team log rescue actions that follow policy.
* **Stack:** BigQuery ML (boosted trees + Shapley explanations, ARIMA_PLUS forecast) → OKF v0.2
  context set (grounding) → MCP Toolbox for Databases (read-only + one gated write tool) →
  Google ADK team of 4 agents on Gemini → Streamlit app.
* **Time:** ~45 minutes (model training takes 10-15 of them). **Cost:** small BigQuery and Gemini
  usage; `infra/99_cleanup.sh` removes everything.

Ask:
1. Do you have a Google Cloud project with billing (or event credits) and `gcloud`/`bq` logged in?
   If unsure, run `gcloud config list`.
2. **Co-pilot** or **Self-paced**?
3. Ready for Stage 1?

## Stage 1 — `.env`, APIs & IAM
* Copy `.env.example` → `.env`; ask for `PROJECT_ID`, `PRINCIPAL_EMAIL` (`user:name@domain`).
  Keep `REGION=us-central1`, `BQ_LOCATION=US`, `GOOGLE_CLOUD_LOCATION=global`.
* Run `bash infra/01_enable_apis_and_iam.sh`. It enables BigQuery, Gemini Enterprise Agent
  Platform (Vertex AI), Knowledge Catalog (Dataplex) and Cloud Run APIs, grants 4 roles with
  `--condition=None`, and points ADC's quota project at the project.
* If ADC is missing: `gcloud auth application-default login`.
* **Check:** `gcloud services list --enabled | grep -E "bigquery|aiplatform"`.

## Stage 2 — Generate & load Nimbus Academy data
* Run `bash infra/02_load_dataset.sh`. It runs `data/generate_learner_data.py` (seed 42,
  as-of 2026-12-11), loads 5 tables into `dropout_radar_ds`, builds the views
  `v_learner_features` and `v_weekly_signups`, and creates the empty `interventions` ledger.
* Point out the planted hazards: `attended_flg = 'R'` (watched recording), `watch_minutes = 9999`
  glitches, `late_flg = 'X'` (excused), coded `plan_cd` / `acq_src_id`, NULL scores and CSAT.
* **Check:** about 10,812 learners, 157,438 attendance rows, 9,991 rows in `v_learner_features`.

## Stage 3 — Train, explain & score (BigQuery ML)
* Run `bash infra/03_train_models.sh` (10-15 min). Explain while it runs:
  * `sql/02_train_dropout_model.sql`: BOOSTED_TREE, `ENABLE_GLOBAL_EXPLAIN`, `AUTO_CLASS_WEIGHTS`,
    **time-based split** (cohorts from 2026-06 onward are held out), features from weeks 1-3 only.
  * `sql/03_score_active_learners.sql`: `ML.EXPLAIN_PREDICT` → `learner_risk_scores` with
    probability, HIGH/MEDIUM/LOW band and top-3 Shapley drivers.
  * `sql/04_train_signup_forecast.sql`: ARIMA_PLUS weekly signups per track.
* **Check:** ROC AUC around 0.88 on held-out cohorts; about 106 HIGH-risk learners.

## Stage 4 — The context set (grounding)
* Tour `.dataplex/nimbus-dropout-context/` (OKF v0.2: `agents.md` router, table contexts,
  concepts, the rescue playbook `NA-POL-2026-07`).
* Optional publish to Knowledge Catalog with `@google-cloud/kcmd` (Node.js 22.12+):
  `kcmd push --dry-run` first, then push only with the learner's approval.
* **Check:** ask the learner which value of `attended_flg` people usually miscount, and why.

## Stage 5 — MCP Toolbox + the app
* Run `bash infra/04_run_local.sh`. It downloads MCP Toolbox v1.19.0 if needed, renders
  `toolbox/tools.yaml`, starts Toolbox on 127.0.0.1:5000 and the app on port 8080
  (Cloud Shell: Web Preview → 8080).
* Explain the two BigQuery sources: `nimbus-bq-readonly` (`writeMode: blocked`) and
  `nimbus-bq-action` (only `log_rescue_action`).
* **Check:** the KPI row shows learners scored, HIGH risk and model ROC AUC.

## Stage 6 — The aha moment: explain → propose → confirm → log
In the app's chat, in order:
1. "Which cohort needs help most this week?" → `risk_analyst_agent` + `cohort_risk_summary`.
2. "Plan a rescue for the riskiest scholarship learner" → the rescue agent explains, checks the
   playbook, proposes ONE action and waits.
3. "yes" → `log_rescue_action` returns `LOGGED`; the ledger tab and KPIs update.
4. "Log a mentor call for <a free-audit learner>" → refused by policy, with allowed alternatives.
* Explain the three safety layers: read-only source, policy compiled into BigQuery SQL, and the
  ADK `before_tool_callback` that blocks writes without the user's own confirmation.

## Stage 7 — Prove grounding with numbers
* Run `python scripts/grounding_eval.py` (Toolbox must be running). It asks Gemini the same 8
  questions with and without the context set and checks answers against verified SQL.
* **Check:** open `docs/evidence/grounding_eval.md`; the grounded score should clearly beat the
  ungrounded one. Discuss which hazards the ungrounded SQL fell into.

## Stage 8 — Reuse it & clean up
* Show the reusable skill `.agents/skills/gcp-bqml-risk-rescue/` — it renders this whole
  pattern for any BigQuery table.
* Optional: deploy with `bash infra/05_deploy_cloud_run.sh` (private by default).
* Ask: keep the dataset, or run `bash infra/99_cleanup.sh` to delete `dropout_radar_ds` and the
  Cloud Run service?
