"""Dropout Radar ADK package. Exports `root_agent` so `adk web` / `adk run` work too."""

from .agent import root_agent

__all__ = ["root_agent"]
