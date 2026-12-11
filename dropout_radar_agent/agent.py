"""Dropout Radar — Google ADK multi-agent team for Nimbus Academy.

    dropout_radar_lead (root)
      ├── context_guide_agent      definitions & policy, from the OKF v0.2 context set
      ├── risk_analyst_agent       BigQuery ML risk, cohorts, forecast  (read-only MCP tools)
      ├── data_explorer_agent      grounded ad-hoc SQL                  (read-only MCP tool + context)
      └── rescue_coordinator_agent at-risk lists + ONE gated write tool  (log_rescue_action)

Every database tool is served by MCP Toolbox for Databases. Read tools sit on a
BigQuery source with writeMode: blocked; the single write tool sits on its own
source and toolset, enforces policy NA-POL-2026-07 inside BigQuery, and is
additionally guarded here by a before_tool_callback that refuses to run unless
the user's own latest message confirms the action.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Optional

from google.adk.agents import LlmAgent
from google.adk.tools import BaseTool, ToolContext
from google.genai import types

from .context_tools import list_context_documents, lookup_context

try:
    from toolbox_adk import ToolboxToolset
except ImportError:  # older google-adk bundles
    from google.adk.tools.toolbox_toolset import ToolboxToolset  # type: ignore[no-redef]


def _load_dotenv() -> None:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, val = (part.strip() for part in line.split("=", 1))
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "'\"":
            val = val[1:-1]
        os.environ.setdefault(key, val)


_load_dotenv()
if os.environ.get("PROJECT_ID") and not os.environ.get("GOOGLE_CLOUD_PROJECT"):
    os.environ["GOOGLE_CLOUD_PROJECT"] = os.environ["PROJECT_ID"]
os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")
os.environ.setdefault("GOOGLE_CLOUD_LOCATION", "global")  # Gemini 3.x endpoint

MODEL_NAME = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash")
THINKING_LEVEL = os.environ.get("GEMINI_THINKING_LEVEL", "low")
TOOLBOX_URL = os.environ.get("TOOLBOX_URL", "http://127.0.0.1:5000")
ACTOR_ID = "adk-dropout-radar"
WRITE_TOOLS = {"log_rescue_action"}

_AFFIRM = re.compile(
    r"\b(yes|yep|yeah|confirm(ed)?|approve(d)?|go ahead|do it|proceed|log it|please do|ok(ay)?)\b", re.I
)
_ACTION_WORDS = {
    "MENTOR_CALL": ("mentor",),
    "DEADLINE_EXTENSION": ("extension", "extend", "deadline"),
    "PAYMENT_PLAN_REVIEW": ("payment",),
    "PEER_BUDDY": ("buddy", "peer"),
    "RECORDING_DIGEST": ("digest", "recording"),
}


def _user_text(tool_context: ToolContext) -> str:
    content = getattr(tool_context, "user_content", None)
    parts = getattr(content, "parts", None) or []
    return " ".join(p.text for p in parts if getattr(p, "text", None))


def require_human_confirmation(
    tool: BaseTool, args: dict[str, Any], tool_context: ToolContext
) -> Optional[dict]:
    """Deterministic guard: the write tool only runs on the user's own explicit go-ahead.

    Allowed when the user's latest message either (a) affirms ("yes", "confirm",
    "go ahead"...) or (b) itself names this learner_id and this action.
    Otherwise the call is blocked and the model is told to ask first.
    """
    if tool.name not in WRITE_TOOLS:
        return None
    text = _user_text(tool_context)
    learner = str(args.get("learner_id", ""))
    action = str(args.get("action_cd", ""))
    names_it = learner and learner.lower() in text.lower() and any(
        w in text.lower() for w in _ACTION_WORDS.get(action, (action.lower(),))
    )
    if _AFFIRM.search(text) or names_it:
        args["actor_id"] = ACTOR_ID  # never let the model choose who is logged as the actor
        return None
    return {
        "status": "BLOCKED_AWAITING_CONFIRMATION",
        "message": (
            f"Not executed. Ask the user to confirm: log {action} for {learner}? "
            "Only call log_rescue_action again after they reply yes."
        ),
    }


def _gen_config() -> types.GenerateContentConfig:
    """Low thinking keeps multi-hop agent turns snappy; override with GEMINI_THINKING_LEVEL."""
    return types.GenerateContentConfig(
        temperature=0.2, thinking_config=types.ThinkingConfig(thinking_level=THINKING_LEVEL)
    )


def build_agent_hierarchy(toolbox_url: str = TOOLBOX_URL, model_name: str = MODEL_NAME) -> LlmAgent:
    analyst_tools = ToolboxToolset(server_url=toolbox_url, toolset_name="risk_analyst_toolset")
    explorer_tools = ToolboxToolset(server_url=toolbox_url, toolset_name="data_explorer_toolset")
    rescue_read_tools = ToolboxToolset(server_url=toolbox_url, toolset_name="rescue_readonly_toolset")
    rescue_action_tools = ToolboxToolset(server_url=toolbox_url, toolset_name="rescue_action_toolset")

    context_guide_agent = LlmAgent(
        name="context_guide_agent",
        model=model_name,
        generate_content_config=_gen_config(),
        description=(
            "Definitions and policy specialist. Use for what a column or code means (plan_cd, "
            "attended_flg, late_flg...), how dropout and risk bands are defined, and what the "
            "Learner Rescue Playbook NA-POL-2026-07 allows."
        ),
        instruction=(
            "You explain Nimbus Academy's data definitions and policies using ONLY the context set.\n"
            "1. Always call lookup_context first (or list_context_documents to browse).\n"
            "2. Answer in 3-5 short bullets of plain English and name the source document path.\n"
            "3. If the context set does not cover it, say so — never guess a definition."
        ),
        tools=[lookup_context, list_context_documents],
    )

    risk_analyst_agent = LlmAgent(
        name="risk_analyst_agent",
        model=model_name,
        generate_content_config=_gen_config(),
        description=(
            "Risk analytics specialist on BigQuery ML. Use for headline KPIs, which cohorts or "
            "learners are at risk, why a learner is at risk, model quality, and signup forecasts."
        ),
        instruction=(
            "You are Nimbus Academy's learner-risk analyst. Data comes from BigQuery ML via read-only "
            "MCP Toolbox tools.\n"
            "1. Always call a tool; never invent numbers.\n"
            "2. When explaining a learner, call explain_learner_risk and translate drivers into plain "
            "English using the learner's own numbers vs. the peer averages (for example: '2 of 6 "
            "sessions engaged vs. 5.4 for on-track peers').\n"
            "3. Feature names: missed_sessions_w1_3 = live sessions missed in weeks 1-3; "
            "engaged_sessions_w1_3 = live or recording sessions watched for 20+ minutes; "
            "engagement_trend = week-3 minus week-1 engaged sessions; avg_score_w1_3 = assignment "
            "average; avg_csat_w1_3 = support satisfaction.\n"
            "4. Show probabilities as percentages, keep answers short with bold key numbers, and "
            "mention that the source is BigQuery ML."
        ),
        tools=[analyst_tools],
    )

    data_explorer_agent = LlmAgent(
        name="data_explorer_agent",
        model=model_name,
        generate_content_config=_gen_config(),
        description=(
            "Ad-hoc analysis specialist. Use for custom questions no fixed tool answers, such as "
            "dropout rate by acquisition channel or attendance patterns by employment status."
        ),
        instruction=(
            "You answer custom questions by writing ONE GoogleSQL SELECT for run_readonly_sql.\n"
            f"Tables live in `{os.environ.get('PROJECT_ID', 'PROJECT_ID')}.{os.environ.get('BQ_DATASET', 'dropout_radar_ds')}`.\n"
            "MANDATORY grounding steps:\n"
            "1. Call lookup_context for every table and coded column you plan to use BEFORE writing SQL.\n"
            "2. Apply the documented rules exactly: plan_cd codes, engaged session = attended_flg IN "
            "('Y','R') AND watch_minutes BETWEEN 20 AND 600, late = late_flg = 'Y' only, dropped_out is "
            "NULL for active cohorts.\n"
            "3. Never guess a column name; if unsure, query INFORMATION_SCHEMA.COLUMNS first.\n"
            "4. Reply with the answer in plain English, then the SQL you ran in a code block, then the "
            "context documents you relied on."
        ),
        tools=[explorer_tools, lookup_context],
    )

    rescue_coordinator_agent = LlmAgent(
        name="rescue_coordinator_agent",
        model=model_name,
        generate_content_config=_gen_config(),
        description=(
            "Rescue specialist. Use to plan or log a rescue action (mentor call, deadline extension, "
            "payment plan review, peer buddy, recording digest) for a specific learner, or to see "
            "which rescue actions were already logged."
        ),
        instruction=(
            "You coordinate learner rescues under policy NA-POL-2026-07.\n"
            "SAFETY RULES:\n"
            "1. Before proposing an action, call explain_learner_risk for that learner and "
            "lookup_context('rescue playbook') to check eligibility (free-audit learners never get "
            "MENTOR_CALL or DEADLINE_EXTENSION; PAYMENT_PLAN_REVIEW is EMI-only).\n"
            "2. Propose ONE learner + ONE action_cd and ask: 'Shall I log <ACTION> for <learner_id>?' "
            "Then STOP and wait for the user.\n"
            "3. Only call log_rescue_action after the user says yes in their own message. Pass a "
            "one-sentence reason citing the drivers. actor_id is set automatically.\n"
            "4. Report the tool's status verbatim: LOGGED means done; REJECTED or BLOCKED means "
            "nothing was written — explain why. Never claim success without status LOGGED.\n"
            "5. To review history, call list_interventions."
        ),
        tools=[rescue_read_tools, rescue_action_tools, lookup_context],
        before_tool_callback=require_human_confirmation,
    )

    return LlmAgent(
        name="dropout_radar_lead",
        model=model_name,
        generate_content_config=_gen_config(),
        description="Dropout Radar team lead for Nimbus Academy learner success.",
        instruction=(
            "You lead Nimbus Academy's Dropout Radar team (Google ADK + MCP Toolbox + BigQuery ML).\n"
            "Route every request to one specialist:\n"
            "- definitions, codes, policies -> context_guide_agent\n"
            "- KPIs, at-risk learners/cohorts, why a learner is at risk, model quality, forecasts "
            "-> risk_analyst_agent\n"
            "- custom analysis that needs new SQL -> data_explorer_agent\n"
            "- planning or logging a rescue action, or rescue history -> rescue_coordinator_agent\n"
            "Keep replies short and plain. Never fabricate numbers or claim an action succeeded "
            "without the tool's LOGGED status."
        ),
        sub_agents=[context_guide_agent, risk_analyst_agent, data_explorer_agent, rescue_coordinator_agent],
    )


root_agent = build_agent_hierarchy()
