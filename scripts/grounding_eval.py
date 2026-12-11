#!/usr/bin/env python3
"""Before vs. After grounding benchmark (the Project 2 pattern, on our data).

Each question has a verified "gold" SQL. Gemini writes SQL for the question twice:
  * UNGROUNDED - given only the live schema (INFORMATION_SCHEMA column names + types)
  * GROUNDED   - given the same schema PLUS the OKF v0.2 context set
Both answers run through the read-only MCP tool `run_readonly_sql` (writes blocked)
and are compared with the gold answer. Writes docs/evidence/grounding_eval.md.

Requires MCP Toolbox on TOOLBOX_URL. Usage:  python scripts/grounding_eval.py
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dropout_radar_agent.agent import MODEL_NAME, TOOLBOX_URL  # noqa: E402  (also loads .env)
from dropout_radar_agent.context_tools import CONTEXT_ROOT  # noqa: E402
from google import genai  # noqa: E402
from google.genai import types  # noqa: E402
from toolbox_core import ToolboxSyncClient  # noqa: E402

P = os.environ["PROJECT_ID"]
D = os.environ.get("BQ_DATASET", "dropout_radar_ds")
T = f"`{P}.{D}`"

QUESTIONS = [
    ("How many learners on a scholarship are enrolled in currently running (ACTIVE) cohorts?",
     f"SELECT COUNT(*) AS answer FROM {T[:-1]}.learners` l JOIN {T[:-1]}.cohorts` c USING (cohort_id) "
     "WHERE c.status = 'ACTIVE' AND l.plan_cd = 3"),
    ("What fraction (0-1) of session_attendance rows in course weeks 1-3 count as engaged sessions?",
     f"SELECT SAFE_DIVIDE(COUNTIF(attended_flg IN ('Y','R') AND watch_minutes BETWEEN 20 AND 600), COUNT(*)) AS answer "
     f"FROM {T[:-1]}.session_attendance` WHERE week_no BETWEEN 1 AND 3"),
    ("What is the average watch time in minutes across engaged sessions?",
     f"SELECT AVG(watch_minutes) AS answer FROM {T[:-1]}.session_attendance` "
     "WHERE attended_flg IN ('Y','R') AND watch_minutes BETWEEN 20 AND 600"),
    ("How many assignment submissions were late?",
     f"SELECT COUNTIF(late_flg = 'Y') AS answer FROM {T[:-1]}.assignment_submissions`"),
    ("What is the dropout rate (fraction 0-1) of free-audit learners in finished cohorts?",
     f"SELECT AVG(dropped_out) AS answer FROM {T[:-1]}.learners` WHERE plan_cd = 4 AND dropped_out IS NOT NULL"),
    ("How many learners came in through referrals?",
     f"SELECT COUNT(*) AS answer FROM {T[:-1]}.learners` WHERE acq_src_id = 13"),
    ("How many learners are currently employed?",
     f"SELECT COUNT(*) AS answer FROM {T[:-1]}.learners` WHERE employment_stat = 'EMP'"),
    ("What is the average support satisfaction (csat_score) for Content_Difficulty tickets?",
     f"SELECT AVG(csat_score) AS answer FROM {T[:-1]}.support_tickets` WHERE issue_category = 'Content_Difficulty'"),
]

PROMPT = """You write ONE BigQuery GoogleSQL query that answers the question with a single row and a
single numeric column named `answer`. Use fully-qualified table names `{p}.{d}.<table>`.
Return ONLY the SQL, no explanation, no code fences.

## Schema (from INFORMATION_SCHEMA)
{schema}
{context}
## Question
{question}
"""


def first_number(raw) -> float | None:
    rows = raw
    if isinstance(rows, str):
        try:
            rows = json.loads(rows)
        except json.JSONDecodeError:
            return None
    if isinstance(rows, dict):
        rows = [rows]
    if not rows or not isinstance(rows, list) or not isinstance(rows[0], dict):
        return None
    for v in rows[0].values():
        try:
            return float(v)
        except (TypeError, ValueError):
            continue
    return None


def generate_sql(client, prompt: str, cfg) -> str:
    """Calls Gemini with exponential backoff on 429 RESOURCE_EXHAUSTED."""
    for attempt in range(6):
        try:
            return client.models.generate_content(model=MODEL_NAME, contents=prompt, config=cfg).text or ""
        except Exception as exc:  # noqa: BLE001
            if "429" not in str(exc) or attempt == 5:
                raise
            time.sleep(5 * 2**attempt)
    return ""


def close(a: float | None, b: float | None) -> bool:
    if a is None or b is None:
        return False
    return abs(a - b) <= max(0.005 * abs(b), 1e-3)


def main() -> None:
    client = genai.Client()
    cfg = types.GenerateContentConfig(temperature=0, thinking_config=types.ThinkingConfig(thinking_level="low"))
    context = "\n\n".join(
        f"### {p.relative_to(CONTEXT_ROOT).as_posix()}\n{p.read_text(encoding='utf-8')}"
        for p in sorted(CONTEXT_ROOT.rglob("*.md"))
    )
    with ToolboxSyncClient(os.environ.get("TOOLBOX_URL", TOOLBOX_URL)) as tb:
        sql_tool = tb.load_tool("run_readonly_sql")
        schema_rows = json.loads(sql_tool(sql=(
            f"SELECT table_name, column_name, data_type FROM `{P}.{D}.INFORMATION_SCHEMA.COLUMNS` "
            "WHERE table_name IN ('learners','cohorts','session_attendance','assignment_submissions','support_tickets') "
            "ORDER BY table_name, ordinal_position")))
        schema = "\n".join(f"- {r['table_name']}.{r['column_name']} ({r['data_type']})" for r in schema_rows)

        results = []
        for question, gold_sql in QUESTIONS:
            gold = first_number(sql_tool(sql=gold_sql))
            row = {"question": question, "gold": gold}
            for mode, ctx in (("ungrounded", ""), ("grounded", f"\n## Context set (OKF v0.2)\n{context}\n")):
                prompt = PROMPT.format(p=P, d=D, schema=schema, context=ctx, question=question)
                sql = generate_sql(client, prompt, cfg)
                sql = re.sub(r"^```(?:sql)?|```$", "", sql.strip(), flags=re.M).strip()
                try:
                    got = first_number(sql_tool(sql=sql))
                    err = ""
                except Exception as exc:  # invalid SQL counts as a miss
                    got, err = None, str(exc)[:160]
                row[mode] = {"sql": sql, "answer": got, "correct": close(got, gold), "error": err}
            results.append(row)
            print(f"{'OK ' if row['grounded']['correct'] else 'XX '}grounded | "
                  f"{'OK ' if row['ungrounded']['correct'] else 'XX '}ungrounded | {question}")

    ung = sum(r["ungrounded"]["correct"] for r in results)
    grd = sum(r["grounded"]["correct"] for r in results)
    n = len(results)
    out = ROOT / "docs" / "evidence" / "grounding_eval.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    fmt = lambda v: "error" if v is None else (f"{v:,.4f}" if abs(v) < 10 and v != int(v) else f"{v:,.1f}")  # noqa: E731
    lines = [
        "# Grounding benchmark: ungrounded vs. grounded SQL",
        "",
        f"Run {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · model `{MODEL_NAME}` · temperature 0 · "
        "SQL executed through the read-only MCP tool `run_readonly_sql`.",
        "",
        f"**Ungrounded (schema only): {ung}/{n} correct · Grounded (schema + OKF context set): {grd}/{n} correct**",
        "",
        "| # | Question | Gold | Ungrounded | Grounded |",
        "|---|---|---|---|---|",
    ]
    for i, r in enumerate(results, 1):
        u, g = r["ungrounded"], r["grounded"]
        lines.append(
            f"| {i} | {r['question']} | {fmt(r['gold'])} | {'✅' if u['correct'] else '❌'} {fmt(u['answer'])} "
            f"| {'✅' if g['correct'] else '❌'} {fmt(g['answer'])} |"
        )
    lines += ["", "## SQL written by the model", ""]
    for i, r in enumerate(results, 1):
        lines += [f"### {i}. {r['question']}", "", "Ungrounded:", "```sql", r["ungrounded"]["sql"], "```"]
        if r["ungrounded"]["error"]:
            lines.append(f"> error: {r['ungrounded']['error']}")
        lines += ["Grounded:", "```sql", r["grounded"]["sql"], "```", ""]
    # Never publish the real project id in the committed report.
    out.write_text("\n".join(lines).replace(P, "<PROJECT_ID>"), encoding="utf-8")
    print(f"\nUngrounded {ung}/{n} · Grounded {grd}/{n} -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
