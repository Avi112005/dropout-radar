"""Dropout Radar — Streamlit dashboard + chat with the ADK agent team.

Run (MCP Toolbox must be listening on TOOLBOX_URL):
    python -m streamlit run app/dashboard.py
"""

from __future__ import annotations

import html
import os
import sys
import uuid
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "app"))
from dashboard_data import fetch_dashboard  # noqa: E402  (light: toolbox_core only)


def _load_env() -> None:
    env = ROOT / ".env"
    if env.is_file():
        for raw in env.read_text(encoding="utf-8").splitlines():
            line = raw.strip().removeprefix("export ").strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = (x.strip() for x in line.split("=", 1))
                os.environ.setdefault(k, v.strip("'\""))


_load_env()
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash")
SNAPSHOT = os.environ.get("AS_OF", "2026-12-11")

# --- Design tokens ----------------------------------------------------------
INK, BODY, MUTED, LINE, CARD, BG = "#0f172a", "#334155", "#64748b", "#e2e8f0", "#ffffff", "#f5f6f8"
HIGH, MEDIUM, LOW, ACCENT, SEAT = "#d9534f", "#f0a13a", "#cbd5e1", "#3651d4", "#94a3b8"
FONT = "Inter, system-ui, -apple-system, Segoe UI, sans-serif"

TRACKS = {"AI_ENG": "AI Engineering", "DATA_AN": "Data Analytics", "WEB_DEV": "Web Development", "CLOUD_OPS": "Cloud Ops"}
PLAN_ORDER = ["Scholarship", "EMI", "Paid upfront", "Free audit"]
FEATURES = {
    "missed_sessions_w1_3": "missed sessions",
    "engaged_sessions_w1_3": "low engagement",
    "live_sessions_w1_3": "few live sessions",
    "recording_views_w1_3": "recording views",
    "engagement_trend": "falling engagement",
    "avg_score_w1_3": "low scores",
    "submissions_w1_3": "missing assignments",
    "late_submissions_w1_3": "late work",
    "avg_csat_w1_3": "poor support experience",
    "tickets_w1_3": "support tickets",
    "payment_tickets_w1_3": "payment issues",
    "difficulty_tickets_w1_3": "finds content hard",
    "refund_requests_w1_3": "refund request",
    "plan_cd": "plan type",
    "acq_src_id": "signup channel",
    "avg_watch_minutes": "short watch time",
}
ACTIONS = {
    "MENTOR_CALL": "Mentor call",
    "DEADLINE_EXTENSION": "Deadline extension",
    "PAYMENT_PLAN_REVIEW": "Payment plan review",
    "PEER_BUDDY": "Peer buddy",
    "RECORDING_DIGEST": "Recording digest",
}
AGENTS = {
    "dropout_radar_lead": "Lead",
    "context_guide_agent": "Context guide",
    "risk_analyst_agent": "Risk analyst",
    "data_explorer_agent": "Data explorer",
    "rescue_coordinator_agent": "Rescue coordinator",
}

st.set_page_config(page_title="Dropout Radar · Nimbus Academy", page_icon="📡", layout="wide")
st.markdown(
    f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, .stApp, .stMarkdown, p, li, label, button, input, textarea, [data-testid="stTab"] {{ font-family: {FONT} !important; }}
[data-testid="stIconMaterial"], .material-symbols-rounded {{ font-family: "Material Symbols Rounded" !important; }}
.stApp {{ background: {BG}; }}
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"], #MainMenu, footer {{ display: none !important; }}
.block-container {{ padding: 1.4rem 2.2rem 2rem; max-width: 1560px; }}

.topbar {{ display:flex; align-items:center; justify-content:space-between; gap:16px; margin-bottom:18px; }}
.brand {{ display:flex; align-items:center; gap:12px; }}
.brand .name {{ font-size:1.35rem; font-weight:700; color:{INK}; letter-spacing:-0.02em; line-height:1.1; }}
.brand .sub {{ font-size:0.82rem; color:{MUTED}; margin-top:2px; }}
.meta {{ display:flex; gap:8px; flex-wrap:wrap; justify-content:flex-end; }}
.pill {{ font-size:0.74rem; color:{BODY}; background:{CARD}; border:1px solid {LINE}; border-radius:999px; padding:5px 11px; white-space:nowrap; }}
.pill .dot {{ display:inline-block; width:7px; height:7px; border-radius:50%; background:#16a34a; margin-right:6px; box-shadow:0 0 0 3px #16a34a22; }}

.kpis {{ display:grid; grid-template-columns: repeat(6, minmax(0,1fr)); gap:12px; margin-bottom:18px; }}
.kpi {{ background:{CARD}; border:1px solid {LINE}; border-radius:12px; padding:14px 16px 13px; position:relative; overflow:hidden; }}
.kpi.alert::before {{ content:""; position:absolute; left:0; top:0; bottom:0; width:3px; background:{HIGH}; }}
.kpi .label {{ font-size:0.72rem; font-weight:600; color:{MUTED}; text-transform:uppercase; letter-spacing:.05em; }}
.kpi .value {{ font-size:1.75rem; font-weight:700; color:{INK}; letter-spacing:-0.02em; margin-top:4px; line-height:1.15; }}
.kpi.alert .value {{ color:{HIGH}; }}
.kpi .note {{ font-size:0.74rem; color:{MUTED}; margin-top:3px; }}

.panel-title {{ font-size:1rem; font-weight:650; color:{INK}; margin:0 0 2px; letter-spacing:-0.01em; }}
.panel-sub {{ font-size:0.78rem; color:{MUTED}; margin-bottom:6px; }}
.source {{ font-size:0.72rem; color:{MUTED}; margin-top:4px; }}
.source code {{ font-size:0.7rem; background:#eef1f5; padding:1px 5px; border-radius:4px; color:{BODY}; }}

div[data-testid="stVerticalBlockBorderWrapper"] {{ background:{CARD}; border-color:{LINE} !important; border-radius:12px !important; }}
button[data-baseweb="tab"] {{ font-size:0.85rem; font-weight:500; }}
div[data-testid="stButton"] button {{ border-radius:999px; font-size:0.8rem; padding:4px 12px; min-height:0; border-color:{LINE}; color:{BODY}; background:#fafbfc; text-align:left; }}
div[data-testid="stButton"] button:hover {{ border-color:{ACCENT}; color:{ACCENT}; }}
div[data-testid="stButton"] button p {{ font-size:0.78rem !important; white-space:normal !important; line-height:1.3; }}
[data-testid="stChatMessage"] {{ background:transparent; padding:0.4rem 0.2rem; }}
[data-testid="stChatMessage"] h1, [data-testid="stChatMessage"] h2, [data-testid="stChatMessage"] h3, [data-testid="stChatMessage"] h4 {{ font-size:0.98rem !important; font-weight:650; margin:0.6rem 0 0.3rem; padding:0; }}
[data-testid="stChatMessage"] p, [data-testid="stChatMessage"] li {{ font-size:0.88rem; line-height:1.5; }}

.trace {{ border-left:2px solid {LINE}; margin:2px 0 4px 6px; padding-left:12px; }}
.trace .step {{ font-size:0.76rem; color:{BODY}; padding:3px 0; }}
.trace .chip {{ display:inline-block; font-size:0.7rem; font-weight:600; color:{ACCENT}; background:#eef1ff; border-radius:6px; padding:1px 7px; }}
.trace code {{ font-size:0.72rem; background:#f1f5f9; padding:1px 5px; border-radius:4px; color:{INK}; }}
.trace .args {{ color:{MUTED}; font-size:0.72rem; }}
.trace .write code {{ background:#fdecec; color:{HIGH}; }}
.trace .badge {{ font-size:0.64rem; font-weight:700; color:#fff; background:{HIGH}; border-radius:4px; padding:1px 5px; margin-right:6px; letter-spacing:.04em; }}
.foot {{ font-size:0.72rem; color:{MUTED}; margin-top:18px; text-align:center; }}
</style>""",
    unsafe_allow_html=True,
)

RADAR_SVG = f"""<svg width="38" height="38" viewBox="0 0 38 38" fill="none" xmlns="http://www.w3.org/2000/svg">
<rect width="38" height="38" rx="10" fill="{INK}"/>
<circle cx="19" cy="19" r="11" stroke="#475569" stroke-width="1.4"/>
<circle cx="19" cy="19" r="6" stroke="#475569" stroke-width="1.4"/>
<path d="M19 19 L28.5 13.5 A11 11 0 0 1 30 19 Z" fill="{HIGH}" fill-opacity=".85"/>
<circle cx="25.5" cy="15.8" r="1.9" fill="#fff"/><circle cx="19" cy="19" r="1.6" fill="#e2e8f0"/></svg>"""

st.markdown(
    f"""<div class="topbar">
  <div class="brand">{RADAR_SVG}<div><div class="name">Dropout Radar</div>
  <div class="sub">Nimbus Academy · early warning for learners likely to drop out</div></div></div>
  <div class="meta">
    <span class="pill"><span class="dot"></span>Live · BigQuery ML</span>
    <span class="pill">Snapshot {SNAPSHOT}</span>
    <span class="pill">Google ADK · {html.escape(MODEL)}</span>
    <span class="pill">MCP Toolbox for Databases</span>
  </div></div>""",
    unsafe_allow_html=True,
)


@st.cache_data(ttl=60, show_spinner=False)
def load_snapshot() -> dict:
    return fetch_dashboard()


@st.cache_resource(show_spinner=False)
def get_bridge():
    from dropout_radar_agent.runtime import AgentBridge  # heavy import (ADK), done once

    return AgentBridge()


def drivers_text(raw: str | None) -> str:
    if not raw:
        return ""
    return ", ".join(FEATURES.get(f.strip(), f.strip().replace("_", " ")) for f in raw.split(","))


def style_fig(fig: go.Figure, height: int) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=4, r=8, t=8, b=4),
        font=dict(family=FONT, size=12, color=BODY),
        plot_bgcolor=CARD,
        paper_bgcolor=CARD,
        legend=dict(orientation="h", y=1.1, x=0, font=dict(size=11), traceorder="normal"),
        barcornerradius=4,
        bargap=0.35,
    )
    fig.update_xaxes(gridcolor="#eef1f5", zeroline=False, tickfont=dict(color=MUTED))
    fig.update_yaxes(gridcolor="#eef1f5", zeroline=False, tickfont=dict(color=BODY))
    return fig


def trace_html(result) -> str:
    rows = []
    hops = [AGENTS.get(a, a) for a in result.agents]
    if hops:
        rows.append('<div class="step">' + " → ".join(f'<span class="chip">{html.escape(h)}</span>' for h in hops) + "</div>")
    for c in result.tool_calls:
        args = ", ".join(f"{k}={v}" for k, v in c.args.items() if k != "reason")
        badge = '<span class="badge">WRITE</span>' if c.is_write else ""
        cls = "step write" if c.is_write else "step"
        rows.append(
            f'<div class="{cls}">{badge}<code>{html.escape(c.tool)}</code> '
            f'<span class="args">{html.escape(args)}</span></div>'
        )
    return f'<div class="trace">{"".join(rows)}</div>'


snap = load_snapshot()
if not snap.get("connected"):
    st.error(
        "Cannot reach MCP Toolbox. Start it with `bash infra/04_run_local.sh`.\n\n"
        f"Details: `{snap.get('error')}`"
    )
    st.stop()

k, m = snap.get("kpis", {}), snap.get("model", {})
waiting = int(k.get("scholarship_awaiting_mentor_call", 0) or 0)
cards = [
    ("Learners scored", f"{k.get('learners_scored', 0):,}", "active cohorts · weeks 1-3", False),
    ("High risk", k.get("high_risk", 0), "dropout probability ≥ 60%", True),
    ("Medium risk", k.get("medium_risk", 0), "35 – 60%", False),
    ("Awaiting mentor call", waiting, "scholarship · HIGH risk · 48h SLA", waiting > 0),
    ("Rescues logged", k.get("learners_actioned", 0), f"{k.get('actions_last_7d', 0)} in the last 7 days", False),
    ("Model ROC AUC", m.get("roc_auc", "–"), f"F1 {m.get('f1', '–')} · held-out cohorts", False),
]
st.markdown(
    '<div class="kpis">'
    + "".join(
        f'<div class="kpi{" alert" if alert else ""}"><div class="label">{label}</div>'
        f'<div class="value">{value}</div><div class="note">{note}</div></div>'
        for label, value, note, alert in cards
    )
    + "</div>",
    unsafe_allow_html=True,
)

left, right = st.columns([1.55, 1], gap="medium")

with left, st.container(border=True):
    tab_cohorts, tab_learners, tab_outlook, tab_ledger = st.tabs(
        ["Risk by cohort", "High-risk learners", "Signup outlook", "Rescue ledger"]
    )

    with tab_cohorts:
        cohorts = pd.DataFrame(snap.get("cohorts", []))
        if not cohorts.empty:
            cohorts["low_risk"] = cohorts["learners_scored"] - cohorts["high_risk"] - cohorts["medium_risk"]
            cohorts["label"] = (
                cohorts["track"].map(TRACKS).fillna(cohorts["track"])
                + " · " + cohorts["cohort_id"].str[-6:].str.replace(r"(\d\d)(\d\d)(\d\d)", r"\3/\2", regex=True)
                + " · wk " + cohorts["weeks_completed"].astype(str)
            )
            fig = go.Figure()
            for col, name, color in (("high_risk", "High", HIGH), ("medium_risk", "Medium", MEDIUM), ("low_risk", "Low", LOW)):
                fig.add_bar(
                    y=cohorts["label"], x=cohorts[col], name=name, orientation="h", marker_color=color,
                    hovertemplate="%{y}<br>" + name + ": %{x} learners<extra></extra>",
                )
            fig.update_layout(barmode="stack", yaxis=dict(autorange="reversed"), xaxis_title=None)
            st.plotly_chart(style_fig(fig, 590), width="stretch", config={"displayModeBar": False})
            st.markdown(
                '<div class="source">Learners per risk band in each running cohort (start date · week). '
                "Source: BigQuery ML <code>learner_risk_scores</code> via MCP Toolbox.</div>",
                unsafe_allow_html=True,
            )

    with tab_learners:
        learners = pd.DataFrame(snap.get("at_risk", []))
        if not learners.empty:
            plans = st.multiselect("Plan", PLAN_ORDER, default=PLAN_ORDER, label_visibility="collapsed")
            view = learners[learners["plan"].isin(plans)].copy()
            view["risk"] = (view["dropout_probability"] * 100).round(1)
            view["why"] = view["top_drivers"].map(drivers_text)
            view["track"] = view["track"].map(TRACKS).fillna(view["track"])
            view["actioned"] = view["already_actioned"].map({True: "✓ logged", False: "—"})
            st.dataframe(
                view[["learner_id", "track", "plan", "risk", "why", "actioned"]],
                width="stretch",
                hide_index=True,
                height=600,
                column_config={
                    "learner_id": "Learner",
                    "track": "Track",
                    "plan": "Plan",
                    "risk": st.column_config.ProgressColumn("Dropout risk", min_value=0, max_value=100, format="%.0f%%"),
                    "why": st.column_config.TextColumn("Why (top model drivers)", width="large"),
                    "actioned": "Rescue",
                },
            )
            st.markdown(
                '<div class="source">Top 50 HIGH-risk learners. Ask the team “why is LRN-… at risk?” for the full picture.</div>',
                unsafe_allow_html=True,
            )

    with tab_outlook:
        fc = pd.DataFrame(snap.get("forecast", []))
        if not fc.empty:
            fc["name"] = fc["track"].map(TRACKS).fillna(fc["track"])
            fig = go.Figure()
            fig.add_bar(
                x=fc["name"], y=fc["forecast_signups_next_12w"], name="Forecast signups · next 12 weeks", marker_color=ACCENT,
                error_y=dict(type="data", symmetric=False, color="#94a3b8", thickness=1.2,
                             array=fc["upper_90"] - fc["forecast_signups_next_12w"],
                             arrayminus=fc["forecast_signups_next_12w"] - fc["lower_90"]),
            )
            fig.add_bar(x=fc["name"], y=fc["upcoming_seats"], name="Seats in upcoming cohorts", marker_color=SEAT)
            fig.add_bar(x=fc["name"], y=fc["enrolled_so_far"], name="Enrolled so far", marker_color=INK)
            fig.update_layout(barmode="group")
            st.plotly_chart(style_fig(fig, 590), width="stretch", config={"displayModeBar": False})
            st.markdown(
                '<div class="source">Weekly ARIMA_PLUS forecast with 90% interval. '
                "Source: BigQuery ML <code>signup_forecast</code>.</div>",
                unsafe_allow_html=True,
            )

    with tab_ledger:
        ledger = pd.DataFrame(snap.get("interventions", []))
        if ledger.empty:
            st.info("No rescue actions logged yet. Ask the team to plan one.")
        else:
            ledger["when"] = pd.to_datetime(ledger["created_at"]).dt.strftime("%d %b %H:%M UTC")
            ledger["action"] = ledger["action_cd"].map(ACTIONS).fillna(ledger["action_cd"])
            st.dataframe(
                ledger[["when", "learner_id", "action", "reason", "actor_id", "policy_ref"]],
                width="stretch", hide_index=True, height=600,
                column_config={
                    "when": "Logged", "learner_id": "Learner", "action": "Action",
                    "reason": st.column_config.TextColumn("Reason", width="large"),
                    "actor_id": "By", "policy_ref": "Policy",
                },
            )
            st.markdown(
                '<div class="source">Append-only. Written only by the gated tool <code>log_rescue_action</code> '
                "after a human confirms.</div>",
                unsafe_allow_html=True,
            )

with right, st.container(border=True):
    st.markdown(
        '<div class="panel-title">Ask the Dropout Radar team</div>'
        '<div class="panel-sub">4 specialist agents · read-only data access · rescues need your “yes”</div>',
        unsafe_allow_html=True,
    )
    if "session_id" not in st.session_state:
        st.session_state.session_id = f"ui-{uuid.uuid4().hex[:8]}"
        st.session_state.history = []

    suggestions = [  # (button label, full question sent to the agents)
        ("Which cohort needs help most?", "Which cohort needs help most this week, and why?"),
        ("Why is LRN-002954 at risk?", "Why is LRN-002954 at risk?"),
        ("Plan a scholarship rescue", "Plan a rescue for the riskiest scholarship learner who has not been actioned yet"),
        ("What does attended_flg 'R' mean?", "What does attended_flg = 'R' mean?"),
    ]
    picked = None
    s1, s2 = st.columns(2)
    for i, (label, question) in enumerate(suggestions):
        if (s1 if i % 2 == 0 else s2).button(label, key=f"sugg{i}", width="stretch"):
            picked = question

    chat_box = st.container(height=400, border=False)
    with chat_box:
        if not st.session_state.history:
            st.caption("Try a suggestion above, or ask about a cohort, a learner, a definition, or plan a rescue.")
        for turn in st.session_state.history:
            avatar = ":material/person:" if turn["role"] == "user" else ":material/radar:"
            with st.chat_message(turn["role"], avatar=avatar):
                st.markdown(turn["text"])
                if turn.get("trace"):
                    with st.expander("How the team answered", expanded=False):
                        st.markdown(turn["trace"], unsafe_allow_html=True)

    prompt = st.chat_input("Ask the team…") or picked
    if prompt:
        st.session_state.history.append({"role": "user", "text": prompt})
        with chat_box:
            with st.chat_message("user", avatar=":material/person:"):
                st.markdown(prompt)
            with st.chat_message("assistant", avatar=":material/radar:"):
                with st.spinner("The team is working…"):
                    try:
                        result = get_bridge().chat(prompt, session_id=st.session_state.session_id)
                        reply, trace = result.reply, trace_html(result)
                        wrote = any(c.is_write for c in result.tool_calls)
                    except Exception as exc:  # show, don't crash the UI
                        reply, trace, wrote = f"Something went wrong: `{type(exc).__name__}: {exc}`", "", False
                st.markdown(reply)
        st.session_state.history.append({"role": "assistant", "text": reply, "trace": trace})
        if wrote:
            load_snapshot.clear()  # KPIs and ledger reflect the new rescue immediately
        st.rerun()

    if st.session_state.history and st.button("New conversation", key="reset", width="stretch"):
        st.session_state.session_id = f"ui-{uuid.uuid4().hex[:8]}"
        st.session_state.history = []
        st.rerun()

st.markdown(
    '<div class="foot">Nimbus Academy and all data are synthetic · Built for Code Vipassana S17 · Skill Ville · '
    "BigQuery ML · MCP Toolbox for Databases · Google ADK</div>",
    unsafe_allow_html=True,
)

# Warm the agent runtime after the page has rendered, so the first question is fast.
get_bridge()
