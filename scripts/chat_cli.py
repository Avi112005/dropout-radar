#!/usr/bin/env python3
"""Talk to the Dropout Radar agent team from the terminal (MCP Toolbox must be running).

  python scripts/chat_cli.py "Which cohort needs help most?"
  python scripts/chat_cli.py            # interactive

Prints the reply plus a trace of agents and tool calls (write calls marked).
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dropout_radar_agent.runtime import AgentBridge  # noqa: E402


def show(result) -> None:
    print(f"\n{result.reply}\n")
    print(f"  agents: {' -> '.join(result.agents)}")
    for c in result.tool_calls:
        flag = "WRITE " if c.is_write else ""
        print(f"  {flag}tool {c.tool}({c.args}) by {c.agent}")
        if c.result:
            print(f"     -> {c.result[:300]}")
    print()


def main() -> None:
    bridge = AgentBridge()
    session = f"cli-{uuid.uuid4().hex[:8]}"
    prompts = sys.argv[1:]
    if prompts:
        for p in prompts:
            print(f">>> {p}")
            show(bridge.chat(p, session_id=session))
        return
    while True:
        try:
            p = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if p:
            show(bridge.chat(p, session_id=session))


if __name__ == "__main__":
    main()
