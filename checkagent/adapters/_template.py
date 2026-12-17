"""Skeleton adapter. Copy to <agent>.py, fill in the two methods, register it in
__init__.py, add a fixture and a test. See TEMPLATE.md.
"""
from __future__ import annotations

import json
from pathlib import Path

from .base import Adapter, Step, error_signature, relative_target  # noqa: F401


class MyAgentAdapter(Adapter):
    name = "my-agent"

    def detect(self, path: Path) -> bool:
        # Cheap and specific: file suffix plus one field only this agent writes.
        path = Path(path)
        return path.suffix == ".jsonl" and '"my_agent_version"' in path.read_text(encoding="utf-8")[:4000]

    def parse(self, path: Path) -> list[Step]:
        steps: list[Step] = []
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            ev = json.loads(line)
            # 1. Map each tool call / command to one action in checkagent.grammar.ACTIONS.
            # 2. Pair it with its output and set error=True on tracebacks, failing tests,
            #    rejected edits or tool errors (checkagent.grammar.has_error helps).
            # 3. target: repo-relative path or script; never absolute (use relative_target).
            # 4. error_sig: error_signature(output) when error, else None.
            raise NotImplementedError(ev)
        steps.append(Step(action="submit", raw="(end of session)"))
        return steps
