"""Adapters: agent logs -> one Step schema. See TEMPLATE.md to add an agent."""
from __future__ import annotations

from pathlib import Path

from .base import Adapter, Step, state_keys, tokens
from .claude_code import ClaudeCodeAdapter
from .swe_agent import SWEAgentAdapter

ADAPTERS: list[Adapter] = [ClaudeCodeAdapter(), SWEAgentAdapter()]


def detect(path) -> Adapter:
    for a in ADAPTERS:
        if a.detect(Path(path)):
            return a
    raise ValueError(f"no adapter recognises {path}; supported: {', '.join(a.name for a in ADAPTERS)}")


def parse(path) -> list[Step]:
    return detect(path).parse(Path(path))


__all__ = ["ADAPTERS", "Adapter", "Step", "detect", "parse", "state_keys", "tokens"]
