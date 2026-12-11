# Evidence: the Skill Ville standalone skills, run on this repository

Dropout Radar was built *with* the season's standalone Agent Skills
([`AbiramiSukumaran/gcp-agentic-data-skills`](https://github.com/AbiramiSukumaran/gcp-agentic-data-skills)),
not just inspired by them. Below is what each skill's bundled script reported on this repo, and
what was changed because of it. Run on 2026-12-11.

## 1. `gcp-bq-ds-workflow` — `scripts/audit_workspace_ds.py --path sql`

**First run:**
```
==> Audited 4 file(s) under sql
    Found 1 item(s): HIGH=0, MEDIUM=1, INFO=0
  [MEDIUM] (cost_hygiene) 03_score_active_learners.sql:15
           Issue: Unbounded `SELECT *` detected.
==> Cryptic / coded column candidates detected (verify in Knowledge Catalog / INFORMATION_SCHEMA):
    attended_flg (8), plan_cd (4), acq_src_id (3), delivery_mode_cd (3), prior_exp_lvl (3), late_flg (2), employment_stat (2)
```
**Action:** replaced the `SELECT *` input of `ML.EXPLAIN_PREDICT` with an explicit column list,
dry-ran it, rebuilt `learner_risk_scores` (same 106 / 120 / 269 band split).

**Second run:**
```
==> Audited 4 file(s) under sql
    [OK] No static engine-routing, Spark Connect, or BQML hygiene issues flagged.
```
The skill's other rules are built into `sql/02_train_dropout_model.sql`: `ENABLE_GLOBAL_EXPLAIN = TRUE`,
`AUTO_CLASS_WEIGHTS = TRUE`, and every non-model statement is dry-run before it executes
(`infra/03_train_models.sh`).

## 2. `gcp-knowledge-grounding` — `scripts/scan_ungrounded_sql.py --path sql`

```
[2/3] Cryptic / Coded Column Candidates (7):
  attended_flg, plan_cd, acq_src_id, delivery_mode_cd, prior_exp_lvl, late_flg, employment_stat
[3/3] Hardcoded Magic-Value Filters Requiring Semantic Verification (6):
  attended_flg = 'N' | 'R' | 'Y' | IN ('Y','R') ;  late_flg = 'Y'
```
**Action:** every one of the 7 coded columns and 6 magic values is defined in the OKF v0.2
context set `.dataplex/nimbus-dropout-context/` (format from the skill's
`references/okf_v02_template_guide.md`):

| Flagged | Grounded in |
|---|---|
| `attended_flg` 'Y'/'R'/'N', `IN ('Y','R')` | `documents/concepts/engaged-session.md`, `assets/.../session_attendance.md` |
| `late_flg = 'Y'` (and why not `'X'`) | `documents/concepts/late-submission.md`, `assets/.../assignment_submissions.md` |
| `plan_cd`, `acq_src_id`, `employment_stat`, `prior_exp_lvl` | `assets/.../learners.md` |
| `delivery_mode_cd` | `assets/.../cohorts.md` |

The measured effect of that grounding is in [`grounding_eval.md`](grounding_eval.md):
**3/8 correct without the context set, 8/8 with it.**

## 3. `gcp-adk-mcp-data-agent` — `scripts/validate_tools_yaml.py --config toolbox/tools.template.yaml`

```
Audited toolbox/tools.template.yaml: 2 source(s), 9 tool(s), 4 toolset(s).
  [WARN]  Tool 'run_readonly_sql' (bigquery-execute-sql) exposes arbitrary SQL on non-readOnly source
          'nimbus-bq-readonly'. Prefer parameterized ... tools or set `readOnly: true`.
[PASS] MCP Toolbox configuration passed all schema & least-privilege checks!
```
**About the warning:** `readOnly: true` is the AlloyDB/Postgres source flag. For a BigQuery
source the equivalent is `writeMode: blocked`, which `nimbus-bq-readonly` sets. We verified it
against MCP Toolbox v1.19.0 directly:
```
$ toolbox invoke run_readonly_sql '{"sql":"DELETE FROM ...interventions WHERE FALSE"}'
ERROR "tool execution failed: write mode is 'blocked', only SELECT statements are allowed"
```
The ad-hoc tool is kept on purpose (it powers the grounded `data_explorer_agent`), and is only
given to that one agent. Every other tool is parameterized `bigquery-sql`.

Other patterns taken from this skill: one persistent asyncio loop for ADK inside Streamlit
(`dropout_radar_agent/runtime.py`), `GOOGLE_CLOUD_LOCATION=global` for Gemini 3.x, `root_agent`
exported for `adk web`, `width="stretch"`, `python -m streamlit`, single-container Cloud Run with
Toolbox on loopback and a dedicated least-privilege service account.

## 4. Our new skill, validated by the official validator

`gcp-bqml-risk-rescue/scripts/render_risk_kit.py` rendered a kit from
`examples/nimbus_dropout.spec.json`, and the official validator passed its `tools.yaml`:
```
Audited risk_kit/tools.yaml: 2 source(s), 5 tool(s), 2 toolset(s).
[PASS] MCP Toolbox configuration passed all schema & least-privilege checks!
```
The end-to-end run of that kit is recorded in [`risk_kit_run.md`](risk_kit_run.md).
