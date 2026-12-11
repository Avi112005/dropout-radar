#!/usr/bin/env python3
"""Read-only profiler for a BigQuery feature table before building a BQML risk model.

Schema-first: every column name comes from INFORMATION_SCHEMA, never from prose.
Runs exactly two SELECT queries through the `bq` CLI (one metadata, one aggregate
scan of the table) and prints:

  * column types, NULL rates, approximate distinct counts
  * coded/cryptic columns (*_cd, *_flg, *_stat, *_ind, *_typ, *_lvl, *_src_id) and
    whether they have a BigQuery column description (undocumented = ground them first)
  * INT64 columns that look categorical (few distinct values) -> cast to STRING
  * identifier-like columns (distinct ~= rows) -> exclude from training
  * label balance -> AUTO_CLASS_WEIGHTS recommendation
  * name-based leakage suspects (columns that look like outcomes or post-period data)

and writes a draft spec JSON for render_risk_kit.py.

Usage:
  python profile_table.py --table my-proj.my_ds.v_features --label churned \
      --entity-id customer_id [--location US] [--spec-out spec.draft.json]
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys

CODED = re.compile(r"(_cd|_code|_flg|_flag|_ind|_stat|_status|_typ|_type|_lvl|_src_id|_type_id)$", re.I)
LEAKY = re.compile(r"(after|final|outcome|result|future|post_|_post|cancel|churn_date|end_date|completed_at)", re.I)
IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def bq_json(sql: str, project: str, location: str) -> list[dict]:
    exe = shutil.which("bq") or shutil.which("bq.cmd")
    if not exe:
        sys.exit("The `bq` CLI was not found. Install the Google Cloud SDK or use Cloud Shell.")
    proc = subprocess.run(
        [exe, f"--project_id={project}", f"--location={location}", "query", "--quiet",
         "--use_legacy_sql=false", "--format=json", "--max_rows=10000"],
        input=sql, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        sys.exit(f"bq query failed:\n{proc.stderr or proc.stdout}")
    out = proc.stdout.strip()
    return json.loads(out) if out else []


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--table", required=True, help="project.dataset.table (table or view)")
    ap.add_argument("--label", required=True, help="Binary label column (0/1 or BOOL)")
    ap.add_argument("--entity-id", required=True, help="Primary key column (excluded from training)")
    ap.add_argument("--location", default="US")
    ap.add_argument("--max-categorical-distinct", type=int, default=20)
    ap.add_argument("--spec-out", help="Write a draft spec JSON for render_risk_kit.py")
    args = ap.parse_args()

    parts = args.table.split(".")
    if len(parts) != 3 or not all(IDENT.match(p.replace("-", "_")) for p in parts):
        sys.exit("--table must be project.dataset.table")
    project, dataset, table = parts

    cols = bq_json(
        f"""SELECT c.column_name, c.data_type, COALESCE(f.description, '') AS description
        FROM `{project}.{dataset}.INFORMATION_SCHEMA.COLUMNS` c
        LEFT JOIN `{project}.{dataset}.INFORMATION_SCHEMA.COLUMN_FIELD_PATHS` f
          ON f.table_name = c.table_name AND f.column_name = c.column_name AND f.field_path = c.column_name
        WHERE c.table_name = '{table}' ORDER BY c.ordinal_position""",
        project, args.location,
    )
    if not cols:
        sys.exit(f"No columns found for {args.table} (check name and --location).")
    names = [c["column_name"] for c in cols]
    for required in (args.label, args.entity_id):
        if required not in names:
            sys.exit(f"Column `{required}` is not in {args.table}. Columns: {', '.join(names)}")

    simple = [c for c in cols if c["data_type"] in ("STRING", "INT64", "FLOAT64", "NUMERIC", "BOOL", "DATE", "TIMESTAMP")]
    aggs = ["COUNT(*) AS n_rows", f"COUNTIF({args.label} IS NOT NULL) AS n_labeled",
            f"AVG(CAST({args.label} AS FLOAT64)) AS label_rate"]
    for c in simple:
        n = c["column_name"]
        aggs.append(f"COUNTIF(`{n}` IS NULL) AS `null__{n}`")
        aggs.append(f"APPROX_COUNT_DISTINCT(`{n}`) AS `nd__{n}`")
    stats = bq_json(f"SELECT {', '.join(aggs)} FROM `{project}.{dataset}.{table}`", project, args.location)[0]
    n_rows = int(stats["n_rows"])
    label_rate = float(stats["label_rate"] or 0)

    report, categorical, exclude, undocumented, leaky = [], [], [args.entity_id], [], []
    for c in cols:
        n, t = c["column_name"], c["data_type"]
        nulls = int(stats.get(f"null__{n}", 0) or 0)
        nd = int(stats.get(f"nd__{n}", 0) or 0)
        notes = []
        if n == args.label:
            notes.append("LABEL")
        elif n == args.entity_id:
            notes.append("entity id -> exclude")
        else:
            if CODED.search(n):
                notes.append("coded")
                if not c["description"]:
                    undocumented.append(n)
                    notes.append("UNDOCUMENTED")
            if t == "INT64" and CODED.search(n) and 0 < nd <= args.max_categorical_distinct:
                categorical.append(n)
                notes.append("coded INT64 -> CAST AS STRING")
            elif t == "INT64" and 0 < nd <= 3:
                notes.append("low-cardinality count/flag (keep numeric unless it is a code)")
            if t == "STRING" and nd > 0.9 * n_rows:
                exclude.append(n)
                notes.append("identifier-like -> exclude")
            if LEAKY.search(n):
                leaky.append(n)
                notes.append("LEAKAGE SUSPECT")
        report.append((n, t, f"{nulls / max(n_rows, 1):.1%}", nd, ", ".join(notes)))

    print(f"\n# Profile: {args.table}  ({n_rows:,} rows, {int(stats['n_labeled']):,} labeled)\n")
    print(f"{'column':<32}{'type':<11}{'null%':>7}{'distinct':>10}  notes")
    for row in report:
        print(f"{row[0]:<32}{row[1]:<11}{row[2]:>7}{row[3]:>10}  {row[4]}")
    print("\n## Recommendations")
    print(f"- Label positive rate {label_rate:.1%}: "
          + ("use AUTO_CLASS_WEIGHTS = TRUE (imbalanced)." if label_rate < 0.35 or label_rate > 0.65 else "classes roughly balanced."))
    if categorical:
        print(f"- Cast to STRING so BQML treats them as categories: {', '.join(categorical)}")
    if undocumented:
        print(f"- Undocumented coded columns - ground them before letting an agent query them "
              f"(gcp-knowledge-grounding skill): {', '.join(undocumented)}")
    if leaky:
        print(f"- Check these for target leakage (must be known BEFORE the prediction date): {', '.join(leaky)}")
    print("- Use a time-based split (data_split_method = 'CUSTOM') if rows have a natural time order.")

    if args.spec_out:
        spec = {
            "project": project, "dataset": dataset, "location": args.location,
            "features_table": table, "entity_id": args.entity_id, "label": args.label,
            "exclude": sorted(set(exclude) - {args.label}), "categorical": categorical,
            "train_filter": f"{args.label} IS NOT NULL", "score_filter": f"{args.label} IS NULL",
            "eval_split_expr": None, "model_name": "risk_model", "scores_table": "risk_scores",
            "ledger_table": "risk_actions", "bands": {"HIGH": 0.6, "MEDIUM": 0.35},
            "segment_col": None, "policy_ref": "POLICY-REF", "cooldown_days": 7,
            "actions": [{"code": "OUTREACH", "bands": ["HIGH", "MEDIUM"], "segments": None}],
            "_todo": "Review every field. Set eval_split_expr (e.g. \"signup_date >= '2026-06-01'\"), "
                     "segment_col and per-action eligibility before rendering.",
        }
        with open(args.spec_out, "w", encoding="utf-8") as fh:
            json.dump(spec, fh, indent=2)
        print(f"\nDraft spec written to {args.spec_out} - review it, then run render_risk_kit.py.")


if __name__ == "__main__":
    main()
