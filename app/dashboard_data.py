"""Dashboard data loader: reads through the same read-only MCP Toolbox tools the agents use.

Kept separate from the ADK runtime so the page can render without importing ADK.
"""

from __future__ import annotations

import json
import os
from typing import Any

from toolbox_core import ToolboxSyncClient

DEFAULT_TOOLBOX_URL = "http://127.0.0.1:5000"


def _rows(raw: Any) -> list[dict]:
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = raw.strip()
        if not raw or raw == "null":
            return []
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return []
    if isinstance(raw, dict):
        return _rows(raw["result"]) if "result" in raw else [raw]
    if isinstance(raw, list):
        return [r for r in raw if isinstance(r, dict)]
    return []


def fetch_dashboard(toolbox_url: str | None = None) -> dict[str, Any]:
    url = toolbox_url or os.environ.get("TOOLBOX_URL", DEFAULT_TOOLBOX_URL)
    snap: dict[str, Any] = {"connected": False, "error": None}
    try:
        with ToolboxSyncClient(url) as client:
            kpis = _rows(client.load_tool("get_radar_kpis")())
            snap["kpis"] = kpis[0] if kpis else {}
            snap["cohorts"] = _rows(client.load_tool("cohort_risk_summary")())
            snap["at_risk"] = _rows(client.load_tool("list_at_risk_learners")(risk_band="HIGH", max_rows=50))
            snap["interventions"] = _rows(client.load_tool("list_interventions")())
            snap["forecast"] = _rows(client.load_tool("get_signup_forecast")())
            health = _rows(client.load_tool("get_model_health")())
            snap["model"] = health[0] if health else {}
            snap["connected"] = True
    except Exception as exc:  # surfaced in the UI
        snap["error"] = f"{type(exc).__name__}: {exc}"
    return snap
