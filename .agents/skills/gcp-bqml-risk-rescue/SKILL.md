---
name: gcp-bqml-risk-rescue
description: >-
  Turns any BigQuery table of entities (learners, customers, patients, accounts,
  devices) into an explainable BigQuery ML risk model plus a governed "rescue"
  loop that AI agents can act on safely. Profiles the table schema-first, flags
  coded columns, categorical INT64 codes and leakage suspects, renders a
  BOOSTED_TREE classifier with ENABLE_GLOBAL_EXPLAIN + AUTO_CLASS_WEIGHTS and a
  time-based split, per-entity Shapley drivers, an append-only action ledger,
  and an MCP Toolbox tools.yaml whose single write tool enforces your action
  policy inside BigQuery. Use this skill whenever a developer wants to predict
  churn, dropout, default, no-show or any binary risk in BigQuery and let a
  Google ADK agent explain it and log interventions under a policy.
---

# BigQuery ML Risk + Rescue Kit

Build the pattern from Dropout Radar on **any** BigQuery feature table in the user's own
Google Cloud project:

```
feature table ──► BQML classifier (explainable) ──► risk scores + top drivers
                                                     │
              MCP Toolbox: read-only tools ◄─────────┤
              MCP Toolbox: ONE gated write tool ─────► append-only action ledger
                         (policy compiled into BigQuery SQL)
```

## Operating Rules
1. **Read-only first.** Profiling and rendering never write to BigQuery. Ask for explicit
   confirmation before training a model or creating tables (training is billed).
2. **Schema-First & No-Improvised-SQL.** Column names come only from `INFORMATION_SCHEMA`
   (via `scripts/profile_table.py`) or files in the repo. Never guess identifiers from prose.
3. **No leakage.** Every feature must be known *before* the moment of prediction. Ask the user
   what the prediction moment is, and drop or rebuild any column that is measured after it.
4. **Explainability and imbalance on by default.** `ENABLE_GLOBAL_EXPLAIN = TRUE`,
   `AUTO_CLASS_WEIGHTS = TRUE`, and a time-based `CUSTOM` split when rows have a time order.
5. **One gated write path.** Agents get read tools on a `writeMode: blocked` source. The only
   write tool sits on a separate source and toolset, re-checks eligibility in SQL, returns
   `LOGGED` / `REJECTED: <reason>`, and runs only after a human confirms entity + action.
6. **Never commit secrets** or real project IDs; keep them in `.env` (gitignored).
7. **Progressive disclosure.** Read [`references/policy_gating_patterns.md`](references/policy_gating_patterns.md)
   when designing the action policy and [`references/troubleshooting.md`](references/troubleshooting.md) on errors.

---

## Step 1 — Profile the table (read-only)
Ask for the fully-qualified table or view, the binary label column, and the entity id. Then:
```bash
python <skill-dir>/scripts/profile_table.py \
  --table <PROJECT_ID>.<DATASET>.<TABLE> --label <LABEL_COL> --entity-id <ID_COL> \
  --location US --spec-out risk.spec.json
```
It runs two SELECTs (metadata + one aggregate scan) and reports NULL rates, distinct counts,
coded columns without descriptions, coded INT64 columns to cast to STRING, identifier-like
columns to exclude, label balance and leakage suspects. Summarise the findings for the user.

If undocumented coded columns appear, recommend grounding them first with the
**`gcp-knowledge-grounding`** skill (OKF v0.2 context set) so agents decode them correctly.

## Step 2 — Write the spec with the user
Open the draft `risk.spec.json` and fill it in together (example:
[`examples/nimbus_dropout.spec.json`](examples/nimbus_dropout.spec.json)):

| Field | Meaning |
|---|---|
| `train_filter` / `score_filter` | rows with a known outcome vs. rows to score now |
| `eval_split_expr` | boolean SQL; `TRUE` = evaluation row (use the most recent period) |
| `exclude`, `categorical` | identifiers/lifecycle columns to drop; coded INT64 to cast |
| `bands` | probability thresholds, `0 < MEDIUM < HIGH < 1` |
| `segment_col` | column the policy keys on (plan, tier, region...) |
| `actions[]` | `code`, allowed `bands`, allowed `segments` (null = any) |
| `cooldown_days`, `policy_ref` | duplicate window and the policy id written to every row |

## Step 3 — Render and dry-run (zero cost)
```bash
python <skill-dir>/scripts/render_risk_kit.py --spec risk.spec.json --out ./risk_kit
bq query --use_legacy_sql=false --dry_run < ./risk_kit/04_actions_ledger.sql
```
If the `gcp-adk-mcp-data-agent` skill is installed, also run its validator:
`python <that-skill>/scripts/validate_tools_yaml.py --config ./risk_kit/tools.yaml`.

## Step 4 — Train, evaluate, score (billed — confirm first)
Follow `risk_kit/README.md`. After `02_evaluate.sql`, report precision, recall, F1 and ROC AUC
on the **held-out recent period**, plus the top global drivers, in plain English. If ROC AUC is
near 0.5 or suspiciously near 1.0, stop and look for missing signal or leakage.

## Step 5 — Serve to agents
Run `toolbox --config risk_kit/tools.yaml`. Wire `risk_readonly_toolset` and
`risk_action_toolset` into **separate** Google ADK agents (see `gcp-adk-mcp-data-agent`), and
add a `before_tool_callback` that blocks `log_risk_action` unless the user's own latest message
confirms it (pattern in [`references/policy_gating_patterns.md`](references/policy_gating_patterns.md)).

## Step 6 — Prove the gate
Invoke the write tool directly with one allowed and several disallowed requests:
```bash
toolbox invoke log_risk_action '{"entity_id":"<ID>","action_cd":"<CODE>","reason":"test","actor_id":"smoke-test"}' --config risk_kit/tools.yaml
```
Expect `LOGGED` once, then `REJECTED` for a wrong band/segment, an unknown code and a repeat
inside the cooldown. Delete the `smoke-test` rows afterwards.
