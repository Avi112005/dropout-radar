#!/usr/bin/env python3
"""Renders a complete, explainable BigQuery ML "risk + rescue" kit from one JSON spec.

Outputs (in --out):
  01_train_model.sql      BOOSTED_TREE_CLASSIFIER with ENABLE_GLOBAL_EXPLAIN + AUTO_CLASS_WEIGHTS
                          and a time-based CUSTOM split when eval_split_expr is set
  02_evaluate.sql         ML.EVALUATE + ML.GLOBAL_EXPLAIN
  03_score_and_explain.sql  scores table: probability, band, top-3 Shapley drivers
  04_actions_ledger.sql   append-only ledger for rescue actions
  tools.yaml              MCP Toolbox v1 config: read-only source (writeMode: blocked)
                          + KPI/list/explain/ledger tools, and ONE gated write tool whose
                          eligibility policy is compiled from the spec into BigQuery SQL
  README.md               the exact run order

Zero dependencies. Identifiers in the spec are validated; nothing is executed.

Usage:
  python render_risk_kit.py --spec spec.json --out ./risk_kit
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
PROJECT = re.compile(r"^[a-z][a-z0-9\-]{4,61}[a-z0-9]$")
CODE = re.compile(r"^[A-Z][A-Z0-9_]{1,40}$")


def fail(msg: str) -> None:
    sys.exit(f"spec error: {msg}")


def check_spec(s: dict) -> None:
    for key in ("project", "dataset", "features_table", "entity_id", "label", "model_name", "scores_table",
                "ledger_table", "bands", "actions", "policy_ref"):
        if key not in s or s[key] in (None, ""):
            fail(f"missing `{key}`")
    if not PROJECT.match(s["project"]):
        fail("project id looks invalid")
    for key in ("dataset", "features_table", "entity_id", "label", "model_name", "scores_table", "ledger_table"):
        if not IDENT.match(s[key]):
            fail(f"`{key}` must be a plain identifier")
    for col in s.get("exclude", []) + s.get("categorical", []) + ([s["segment_col"]] if s.get("segment_col") else []):
        if not IDENT.match(col):
            fail(f"bad column name `{col}`")
    b = s["bands"]
    if not (0 < b.get("MEDIUM", 0) < b.get("HIGH", 0) < 1):
        fail("bands must satisfy 0 < MEDIUM < HIGH < 1")
    if not s["actions"]:
        fail("define at least one action")
    for a in s["actions"]:
        if not CODE.match(a.get("code", "")):
            fail(f"action code `{a.get('code')}` must be UPPER_SNAKE_CASE")
        for band in a.get("bands") or []:
            if band not in ("HIGH", "MEDIUM", "LOW"):
                fail(f"unknown band `{band}`")
        if a.get("segments") and not s.get("segment_col"):
            fail(f"action {a['code']} restricts segments but spec has no segment_col")


def q(s: dict, obj: str) -> str:
    return f"`{s['project']}.{s['dataset']}.{obj}`"


def sql_list(values: list[str]) -> str:
    return ", ".join("'" + str(v).replace("'", "") + "'" for v in values)


def render(s: dict) -> dict[str, str]:
    feats, ent, label = q(s, s["features_table"]), s["entity_id"], s["label"]
    exclude = [c for c in s.get("exclude", []) if c not in (label,)]
    if ent not in exclude:
        exclude.insert(0, ent)
    casts = ", ".join(f"CAST({c} AS STRING) AS {c}" for c in s.get("categorical", []))
    replace = f" REPLACE ({casts})" if casts else ""
    split_expr = s.get("eval_split_expr")
    split_opts = (
        "  data_split_method = 'CUSTOM',\n  data_split_col = 'is_eval',\n" if split_expr
        else "  data_split_method = 'RANDOM',\n  data_split_eval_fraction = 0.2,\n"
    )
    split_col = f",\n  ({split_expr}) AS is_eval" if split_expr else ""
    hi, med = s["bands"]["HIGH"], s["bands"]["MEDIUM"]
    seg = s.get("segment_col")

    train = f"""-- Rendered by gcp-bqml-risk-rescue/render_risk_kit.py — review before running.
-- Guardrails: explainability on, class weights on, identifiers excluded{", time-based split" if split_expr else ""}.
CREATE OR REPLACE MODEL {q(s, s['model_name'])}
OPTIONS (
  model_type = 'BOOSTED_TREE_CLASSIFIER',
  input_label_cols = ['{label}'],
  enable_global_explain = TRUE,
  auto_class_weights = TRUE,
{split_opts}  max_iterations = 60,
  early_stop = TRUE
) AS
SELECT
  * EXCEPT ({", ".join(exclude)}){replace}{split_col}
FROM {feats}
WHERE {s.get('train_filter') or f'{label} IS NOT NULL'};
"""

    evaluate = f"""SELECT * FROM ML.EVALUATE(MODEL {q(s, s['model_name'])});

SELECT feature, ROUND(attribution, 4) AS attribution
FROM ML.GLOBAL_EXPLAIN(MODEL {q(s, s['model_name'])})
ORDER BY attribution DESC
LIMIT 10;
"""

    prob = f"IF(s.predicted_{label} = 1, s.probability, 1 - s.probability)"
    seg_select = f"  CAST(s.{seg} AS STRING) AS segment,\n" if seg else "  CAST(NULL AS STRING) AS segment,\n"
    score_input = f"SELECT * EXCEPT ({label}){replace} FROM {feats} WHERE {s.get('score_filter') or f'{label} IS NULL'}"
    score = f"""CREATE OR REPLACE TABLE {q(s, s['scores_table'])} AS
WITH scored AS (
  SELECT * FROM ML.EXPLAIN_PREDICT(
    MODEL {q(s, s['model_name'])},
    ({score_input}),
    STRUCT(5 AS top_k_features))
)
SELECT
  s.{ent} AS entity_id,
{seg_select}  ROUND({prob}, 4) AS risk_probability,
  CASE WHEN {prob} >= {hi} THEN 'HIGH' WHEN {prob} >= {med} THEN 'MEDIUM' ELSE 'LOW' END AS risk_band,
  ARRAY(SELECT AS STRUCT a.feature, ROUND(a.attribution, 4) AS attribution
        FROM UNNEST(s.top_feature_attributions) a ORDER BY ABS(a.attribution) DESC LIMIT 3) AS top_drivers,
  CURRENT_TIMESTAMP() AS scored_at
FROM scored s;
"""

    ledger = f"""CREATE TABLE IF NOT EXISTS {q(s, s['ledger_table'])} (
  action_id STRING NOT NULL,
  entity_id STRING NOT NULL,
  action_cd STRING NOT NULL,
  reason STRING,
  policy_ref STRING,
  actor_id STRING NOT NULL,
  created_at TIMESTAMP NOT NULL
) OPTIONS (description = 'Append-only ledger written only by the gated MCP tool log_risk_action ({s["policy_ref"]}).');
"""

    # Compile the action policy into a CASE expression evaluated inside BigQuery.
    codes = [a["code"] for a in s["actions"]]
    rules = [
        "      WHEN band IS NULL THEN 'REJECTED: entity is not in the scored population'",
        f"      WHEN @action_cd NOT IN ({sql_list(codes)}) THEN 'REJECTED: unknown action_cd'",
    ]
    for a in s["actions"]:
        if a.get("bands"):
            rules.append(f"      WHEN @action_cd = '{a['code']}' AND band NOT IN ({sql_list(a['bands'])}) "
                         f"THEN 'REJECTED: {a['code']} requires risk band {'/'.join(a['bands'])}'")
        if a.get("segments"):
            rules.append(f"      WHEN @action_cd = '{a['code']}' AND IFNULL(seg, '') NOT IN ({sql_list(a['segments'])}) "
                         f"THEN 'REJECTED: {a['code']} is only for {seg} in ({', '.join(map(str, a['segments']))})'")
    cooldown = int(s.get("cooldown_days", 7))
    rules.append(f"      WHEN recent > 0 THEN 'REJECTED: same action already logged in the last {cooldown} days'")
    rules.append("      ELSE 'LOGGED'")
    rules_sql = "\n".join(rules)
    scores, led = q(s, s["scores_table"]), q(s, s["ledger_table"])

    tools = f"""# Rendered by gcp-bqml-risk-rescue/render_risk_kit.py — MCP Toolbox v1 multi-document config.
kind: source
name: risk-bq-readonly
type: bigquery
project: "{s['project']}"
location: "{s.get('location', 'US')}"
writeMode: blocked
---
kind: source
name: risk-bq-action
type: bigquery
project: "{s['project']}"
location: "{s.get('location', 'US')}"
---
kind: tool
name: get_risk_kpis
type: bigquery-sql
source: risk-bq-readonly
description: Counts of scored entities per risk band, average risk, and actions logged in the last 7 days.
annotations:
  readOnlyHint: true
  idempotentHint: true
statement: |
  SELECT
    COUNT(*) AS scored,
    COUNTIF(risk_band = 'HIGH') AS high_risk,
    COUNTIF(risk_band = 'MEDIUM') AS medium_risk,
    ROUND(AVG(risk_probability), 3) AS avg_risk,
    (SELECT COUNT(*) FROM {led} WHERE created_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY)) AS actions_last_7d
  FROM {scores}
---
kind: tool
name: list_at_risk
type: bigquery-sql
source: risk-bq-readonly
description: Highest-risk entities first, with segment, band and top model drivers. risk_band HIGH, MEDIUM, LOW or ALL.
annotations:
  readOnlyHint: true
  idempotentHint: true
parameters:
  - name: risk_band
    type: string
    description: HIGH, MEDIUM, LOW or ALL.
    default: "ALL"
  - name: max_rows
    type: integer
    description: Maximum rows (1-50).
    default: 15
statement: |
  SELECT entity_id, segment, risk_probability, risk_band,
         (SELECT STRING_AGG(d.feature, ', ') FROM UNNEST(top_drivers) d) AS top_drivers
  FROM {scores}
  WHERE @risk_band = 'ALL' OR risk_band = @risk_band
  ORDER BY risk_probability DESC
  LIMIT @max_rows
---
kind: tool
name: explain_risk
type: bigquery-sql
source: risk-bq-readonly
description: One entity's risk, band, top Shapley drivers and raw feature values.
annotations:
  readOnlyHint: true
  idempotentHint: true
parameters:
  - name: entity_id
    type: string
    description: Exact {ent}.
statement: |
  SELECT r.risk_probability, r.risk_band, TO_JSON_STRING(r.top_drivers) AS top_drivers_json,
         TO_JSON_STRING(f) AS features_json
  FROM {scores} r
  JOIN {feats} f ON f.{ent} = r.entity_id
  WHERE r.entity_id = @entity_id
---
kind: tool
name: list_actions
type: bigquery-sql
source: risk-bq-readonly
description: Most recent rows of the append-only action ledger (entity_id or ALL).
annotations:
  readOnlyHint: true
  idempotentHint: true
parameters:
  - name: entity_id
    type: string
    description: Exact entity id or ALL.
    default: "ALL"
statement: |
  SELECT action_id, entity_id, action_cd, reason, policy_ref, actor_id, created_at
  FROM {led}
  WHERE @entity_id = 'ALL' OR entity_id = @entity_id
  ORDER BY created_at DESC
  LIMIT 25
---
kind: tool
name: log_risk_action
type: bigquery-sql
source: risk-bq-action
description: >
  Logs ONE action for ONE entity, enforcing policy {s['policy_ref']} inside BigQuery. Returns LOGGED or
  REJECTED with a reason. Only call after the user explicitly confirmed this entity and action.
  action_cd: {', '.join(codes)}.
annotations:
  readOnlyHint: false
  destructiveHint: false
  idempotentHint: false
parameters:
  - name: entity_id
    type: string
    description: Exact entity id confirmed by the user.
  - name: action_cd
    type: string
    description: One of {', '.join(codes)}.
  - name: reason
    type: string
    description: One sentence citing the risk drivers.
  - name: actor_id
    type: string
    description: Who is logging it.
statement: |
  DECLARE band STRING DEFAULT (SELECT risk_band FROM {scores} WHERE entity_id = @entity_id);
  DECLARE seg STRING DEFAULT (SELECT segment FROM {scores} WHERE entity_id = @entity_id);
  DECLARE recent INT64 DEFAULT (
    SELECT COUNT(*) FROM {led}
    WHERE entity_id = @entity_id AND action_cd = @action_cd
      AND created_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {cooldown} DAY));
  DECLARE verdict STRING DEFAULT (
    CASE
{rules_sql}
    END);
  IF verdict = 'LOGGED' THEN
    INSERT INTO {led} (action_id, entity_id, action_cd, reason, policy_ref, actor_id, created_at)
    VALUES (GENERATE_UUID(), @entity_id, @action_cd, @reason, '{s['policy_ref']}', @actor_id, CURRENT_TIMESTAMP());
  END IF;
  SELECT @entity_id AS entity_id, @action_cd AS action_cd, verdict AS status, band AS risk_band, seg AS segment;
---
kind: toolset
name: risk_readonly_toolset
tools:
  - get_risk_kpis
  - list_at_risk
  - explain_risk
  - list_actions
---
kind: toolset
name: risk_action_toolset
tools:
  - log_risk_action
"""

    readme = f"""# Risk kit for `{s['project']}.{s['dataset']}.{s['features_table']}`

1. Review every file. Then dry-run (zero cost):
   `bq query --use_legacy_sql=false --dry_run < 03_score_and_explain.sql` (after training) and
   `bq query --use_legacy_sql=false --dry_run < 04_actions_ledger.sql`
2. Train (billed): `bq query --use_legacy_sql=false < 01_train_model.sql`
3. Check quality: `bq query --use_legacy_sql=false < 02_evaluate.sql`
4. Score: `bq query --use_legacy_sql=false < 03_score_and_explain.sql`
5. Ledger: `bq query --use_legacy_sql=false < 04_actions_ledger.sql`
6. Serve: `toolbox --config tools.yaml` and wire `risk_readonly_toolset` / `risk_action_toolset`
   into separate ADK agents (see the gcp-adk-mcp-data-agent skill). Keep a human confirmation
   step in front of `log_risk_action`.
"""
    return {
        "01_train_model.sql": train,
        "02_evaluate.sql": evaluate,
        "03_score_and_explain.sql": score,
        "04_actions_ledger.sql": ledger,
        "tools.yaml": tools,
        "README.md": readme,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    check_spec(spec)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, text in render(spec).items():
        (out / name).write_text(text, encoding="utf-8")
        print(f"  wrote {out / name}")
    print("\nNext: review, dry-run, then follow README.md in that folder.")


if __name__ == "__main__":
    main()
