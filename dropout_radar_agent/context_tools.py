"""Grounding tools that serve the OKF v0.2 context set to the agents.

The context set lives in `.dataplex/nimbus-dropout-context/` (Open Knowledge
Format v0.2, the same layout Knowledge Catalog ingests via `kcmd push`). These
plain-Python ADK function tools let agents read it locally, so grounding works
with or without a published Knowledge Catalog Context Set.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

CONTEXT_ROOT = Path(__file__).resolve().parent.parent / ".dataplex" / "nimbus-dropout-context"
_FRONT_MATTER = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)


@lru_cache(maxsize=1)
def _load_docs() -> list[dict]:
    docs = []
    for path in sorted(CONTEXT_ROOT.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        meta: dict[str, str] = {}
        m = _FRONT_MATTER.match(text)
        if m:
            for line in m.group(1).splitlines():
                if ":" in line and not line.startswith(" "):
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip().strip('"')
        docs.append(
            {
                "path": path.relative_to(CONTEXT_ROOT).as_posix(),
                "type": meta.get("type", ""),
                "title": meta.get("title", path.stem),
                "description": meta.get("description", ""),
                "body": text[m.end():] if m else text,
            }
        )
    return docs


def list_context_documents() -> list[dict]:
    """Lists every document in the Nimbus Academy context set (title, type, path, description).

    Returns:
        A list of documents you can read with lookup_context.
    """
    return [{k: d[k] for k in ("path", "type", "title", "description")} for d in _load_docs()]


def lookup_context(topic: str) -> dict:
    """Returns verified business context for a topic, table, column or policy.

    Use BEFORE writing SQL or answering definition questions. Examples of topic:
    'plan_cd', 'attended_flg', 'late_flg', 'dropout definition', 'risk band',
    'rescue playbook', 'learner_risk_scores', 'session_attendance'.

    Args:
        topic: A table name, column name, KPI or policy to look up.

    Returns:
        The best-matching context documents (up to 3), each with its source path.
    """
    terms = [t for t in re.split(r"[^a-z0-9_]+", topic.lower()) if len(t) > 1]
    scored = []
    for d in _load_docs():
        hay_head = f"{d['path']} {d['title']} {d['description']}".lower()
        hay_body = d["body"].lower()
        score = sum(5 * hay_head.count(t) + hay_body.count(t) for t in terms)
        if d["path"] == "agents.md":
            score += 1  # the root guardrails are always worth a look
        if score:
            scored.append((score, d))
    scored.sort(key=lambda x: -x[0])
    hits = [
        {"source": f".dataplex/nimbus-dropout-context/{d['path']}", "title": d["title"], "content": d["body"].strip()[:3500]}
        for _, d in scored[:3]
    ]
    if not hits:
        return {"topic": topic, "matches": [], "note": "No context found. Call list_context_documents."}
    return {"topic": topic, "matches": hits}
