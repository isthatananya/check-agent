"""Adapters: one Step schema for SWE-agent and Claude Code logs."""
import gzip
import json
from pathlib import Path

import pytest

from checkagent import adapters
from checkagent.adapters.base import Step, error_signature, relative_target
from checkagent.adapters.claude_code import ClaudeCodeAdapter, latest_session, parse_events, project_slug
from checkagent.adapters.swe_agent import SWEAgentAdapter, steps_from_messages, steps_from_obj
from checkagent.grammar import walk_actions, walk_messages

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"


def test_claude_code_session_fixture():
    steps = ClaudeCodeAdapter().parse(FIX / "claude_code_session.jsonl")
    assert [s.token for s in steps] == ["search", "view", "create", "run_repro!", "edit!", "edit", "run_tests", "submit"]
    # targets are repo-relative, never absolute
    assert [s.target for s in steps][1:4] == ["src/text.py", "repro.py", "python repro.py"]
    assert all(not s.target.startswith("/") for s in steps)
    assert steps[3].error_sig and steps[4].error_sig and steps[0].error_sig is None
    assert steps[0].tokens == 12 and steps[-1].tokens is None
    # sidechain (subagent) steps, TodoWrite/Task and the agent's own checks are skipped
    _, stats = parse_events((FIX / "claude_code_session.jsonl").read_text().splitlines())
    assert stats["checks"] == 1 and stats["cwd"] == "/home/dev/proj"


def test_detect_picks_the_right_adapter(tmp_path):
    assert adapters.detect(FIX / "claude_code_session.jsonl").name == "claude-code"
    assert adapters.detect(ROOT / "site" / "samples" / "swe_failed.traj").name == "swe-agent"
    with pytest.raises(ValueError):
        adapters.detect(Path(__file__))


def test_swe_agent_adapter_matches_dataset_walker():
    """Same actions and errors as grammar.walk_messages, the parser the graphs were built with."""
    with gzip.open(FIX / "swe_runs.jsonl.gz", "rt", encoding="utf-8") as fh:
        rows = [json.loads(l) for l in fh]
    for r in rows:
        ref = walk_messages(r["trajectory"])
        got = steps_from_messages(r["trajectory"])
        assert [(s.action, s.error) for s in got] == [(s.action, s.error) for s in ref], r["id"]
        assert walk_actions([s.token for s in got]) == [s.key for s in ref]
        assert all(not s.target.startswith("/") for s in got)


def test_swe_agent_traj_forms_agree():
    d = json.loads((ROOT / "site" / "samples" / "swe_failed.traj").read_text(encoding="utf-8"))
    a = SWEAgentAdapter().parse(ROOT / "site" / "samples" / "swe_failed.traj")
    # the same run as SWE-agent's own {action, observation} trajectory form
    from checkagent.grammar import extract_command
    msgs = [m for m in d["trajectory"] if m["role"] in ("ai", "user")]
    pairs = [{"action": extract_command(m["text"]), "observation": msgs[i + 1]["text"] if i + 1 < len(msgs) else ""}
             for i, m in enumerate(msgs) if m["role"] == "ai"]
    b = steps_from_obj({"trajectory": pairs})
    assert [s.token for s in a] == [s.token for s in b]
    assert a[3].token == "edit!" and a[3].target == "pip_install_privates/install.py"


def test_error_signature_is_stable():
    a = error_signature('Traceback (most recent call last):\n  File "/a/b.py", line 3\nKeyError: \'x\'')
    b = error_signature('Traceback (most recent call last):\n  File "/c/d.py", line 9\nKeyError: \'y\'')
    c = error_signature("ValueError: bad")
    assert a == b and a != c and error_signature("") is None


def test_relative_target():
    assert relative_target("/repo/pkg/mod.py") == "pkg/mod.py"
    assert relative_target("C:/Users/x/proj/src/a.py", "C:/Users/x/proj") == "src/a.py"
    assert relative_target("C:/Users/x/elsewhere/a.py", "C:/Users/x/proj") == "elsewhere/a.py"
    assert relative_target("src/a.py") == "src/a.py"


def test_step_rejects_unknown_action():
    with pytest.raises(ValueError):
        Step(action="dance")


def test_latest_session(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    proj = tmp_path / "work" / "my proj"
    proj.mkdir(parents=True)
    d = tmp_path / "projects" / project_slug(proj)
    d.mkdir(parents=True)
    (d / "old.jsonl").write_text("{}")
    import os, time
    (d / "new.jsonl").write_text("{}")
    os.utime(d / "old.jsonl", (time.time() - 100, time.time() - 100))
    assert latest_session(proj).name == "new.jsonl"
    assert latest_session(tmp_path / "nowhere") is None
