"""Synchronous bridge from Streamlit (or a CLI) to the async ADK Runner.

Pattern from the gcp-adk-mcp-data-agent skill: toolbox-adk binds its HTTP
session to the running asyncio loop, so the Runner lives on ONE persistent
background event loop. A fresh asyncio.run() per Streamlit rerun would close
the loop and break the next turn ("Event loop is closed").
"""

from __future__ import annotations

import asyncio
import json
import threading
from dataclasses import dataclass, field
from typing import Any

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from .agent import WRITE_TOOLS, root_agent

APP_NAME = "dropout_radar"


@dataclass
class ToolCall:
    agent: str
    tool: str
    args: dict[str, Any]
    is_write: bool = False
    result: str = ""


@dataclass
class TurnResult:
    reply: str
    agents: list[str] = field(default_factory=list)
    tool_calls: list[ToolCall] = field(default_factory=list)


class AgentBridge:
    """Runs the ADK Runner on one long-lived daemon event loop."""

    def __init__(self) -> None:
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, name="adk-loop", daemon=True).start()
        self._sessions = InMemorySessionService()
        self._runner = Runner(agent=root_agent, app_name=APP_NAME, session_service=self._sessions)
        self._ready: set[str] = set()

    async def _ensure(self, user_id: str, session_id: str) -> None:
        key = f"{user_id}:{session_id}"
        if key in self._ready:
            return
        if await self._sessions.get_session(app_name=APP_NAME, user_id=user_id, session_id=session_id) is None:
            await self._sessions.create_session(app_name=APP_NAME, user_id=user_id, session_id=session_id)
        self._ready.add(key)

    async def _chat(self, user_id: str, session_id: str, prompt: str) -> TurnResult:
        await self._ensure(user_id, session_id)
        msg = types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
        agents: list[str] = []
        calls: list[ToolCall] = []
        by_id: dict[str, ToolCall] = {}
        final: list[str] = []
        async for event in self._runner.run_async(user_id=user_id, session_id=session_id, new_message=msg):
            author = getattr(event, "author", "") or ""
            if author and author != "user" and author not in agents:
                agents.append(author)
            for fc in event.get_function_calls() or []:
                if fc.name == "transfer_to_agent":
                    continue
                call = ToolCall(author, fc.name, dict(fc.args or {}), fc.name in WRITE_TOOLS)
                calls.append(call)
                if getattr(fc, "id", None):
                    by_id[fc.id] = call
            for fr in event.get_function_responses() or []:
                if getattr(fr, "id", None) in by_id:
                    by_id[fr.id].result = json.dumps(fr.response, default=str)[:1500]
            content = getattr(event, "content", None)
            if content and content.parts and event.is_final_response():
                text = "\n".join(p.text for p in content.parts if getattr(p, "text", None))
                if text.strip():
                    final.append(text.strip())
        reply = "\n\n".join(final) or "No text reply was returned — see the tool trace."
        return TurnResult(reply=reply, agents=agents, tool_calls=calls)

    def chat(self, prompt: str, session_id: str = "default", user_id: str = "staff", timeout: float = 180) -> TurnResult:
        fut = asyncio.run_coroutine_threadsafe(self._chat(user_id, session_id, prompt), self._loop)
        return fut.result(timeout=timeout)
