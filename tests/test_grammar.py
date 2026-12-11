"""Grammar unit tests on real SWE-agent snippets (nebius/SWE-agent-trajectories)."""
from checkagent.grammar import (
    Walker, extract_command, has_error, tests_passed as passed, walk_messages, describe_key, parse_key, run_features,
)

AI_FIND = 'DISCUSSION\nFirst, I\'ll locate the file.\n```\nfind_file "__main__.py"\n```'
OBS_NOMATCH = 'No matches found for "__main__.py" in /lexicon\n\n(Open file: n/a)\n(Current directory: /lexicon)\nbash-$'
OBS_TRACE = ('Traceback (most recent call last):\n  File "/lexicon/reproduce.py", line 3, in <module>\n'
             "TypeError: string indices must be integers\n\n(Open file: /lexicon/reproduce.py)\n(Current directory: /lexicon)\nbash-$")
OBS_EDIT = "[File: /lexicon/lexicon/providers/memset.py (145 lines total)]\n1:from __future__ import absolute_import\n(Open file: /lexicon/lexicon/providers/memset.py)\n(Current directory: /lexicon)\nbash-$"
OBS_PYTEST_ERR = "collected 0 items / 1 error\n\n==================================== ERRORS ====================================\n1 error in 0.12s"
OBS_PYTEST_OK = "============================== 12 passed in 0.31s ==============================="


def test_extract_command_last_block():
    assert extract_command(AI_FIND) == 'find_file "__main__.py"'
    assert extract_command("no block") == ""


def test_classify_real_commands():
    w = Walker()
    assert w.classify('search_dir "main.py" src lib') == "search"
    assert w.classify('find. -name "*.py"') == "other"          # agent typo, shell says not found
    assert w.classify("open lexicon/__main__.py 75") == "view"
    assert w.classify("scroll_down") == "view"
    assert w.classify("create reproduce.py") == "create"
    assert w.classify("python reproduce.py") == "run_repro"
    assert w.classify("pytest tests/providers/test_memset.py") == "run_tests"
    assert w.classify("python -m unittest tests/unittests/test_dispatcher.py") == "run_tests"
    assert w.classify("python -m pytest -x") == "run_tests"
    assert w.classify("submit") == "submit"
    assert w.classify("rm reproduce.py") == "other"


def test_edit_target_uses_open_file():
    w = Walker()
    w.step("open lexicon/providers/memset.py", OBS_EDIT)
    assert w.classify("edit 20:24\n    pass\nend_of_edit") == "edit"
    w.step("create reproduce.py", "[File: /lexicon/reproduce.py (1 lines total)]\n(Open file: /lexicon/reproduce.py)")
    assert w.classify("edit 1:1\nimport x\nend_of_edit") == "edit_test"
    w.step("open tests/test_output.py", "(Open file: /lexicon/tests/test_output.py)")
    assert w.classify("edit 1:1\nx\nend_of_edit") == "edit_test"


def test_errors_and_passes():
    assert has_error(OBS_TRACE)
    assert has_error("/bin/bash: line 400: find.: command not found")
    assert has_error("Your proposed edit has introduced new syntax error(s). Please read this error message carefully")
    assert not has_error(OBS_NOMATCH)
    assert has_error(OBS_PYTEST_ERR)
    assert passed(OBS_PYTEST_OK) and not passed(OBS_PYTEST_ERR)


def test_milestones_reproduce_then_fix():
    w = Walker()
    w.step("create reproduce.py", "[File: /lexicon/reproduce.py]\n(Open file: /lexicon/reproduce.py)")
    a, _ = w.step("python reproduce.py", OBS_TRACE)
    assert a == "run_repro" and w.R == 1 and w.X == 1
    assert w.key(a) == "R1E0T0P0|run_repro|X1"
    w.step("open lexicon/providers/memset.py", OBS_EDIT)
    a, _ = w.step("edit 20:24\n    x\nend_of_edit", OBS_EDIT)
    assert a == "edit" and w.E == 1 and w.P == 0
    a, _ = w.step("python reproduce.py", "Script completed successfully, no errors.\n(Open file: /lexicon/lexicon/providers/memset.py)")
    assert w.key(a) == "R1E1T0P1|run_repro|X0"
    a, _ = w.step("pytest tests", OBS_PYTEST_OK)
    assert w.key(a) == "R1E1T1P1|run_tests|X0"
    w.step("edit 1:1\ny\nend_of_edit", OBS_EDIT)
    assert w.P == 0  # new source edit resets passing


def test_repro_after_edit_does_not_set_R():
    w = Walker()
    w.step("open a.py", "(Open file: /r/a.py)")
    w.step("edit 1:1\nx\nend_of_edit", "[File: /r/a.py]\n(Open file: /r/a.py)")
    w.step("python reproduce.py", OBS_TRACE)
    assert w.R == 0 and w.E == 1


def test_walk_messages_and_features():
    msgs = [
        {"role": "system", "text": "sys"}, {"role": "user", "text": "ISSUE"},
        {"role": "ai", "text": "```\ncreate reproduce.py\n```"}, {"role": "user", "text": "(Open file: /r/reproduce.py)"},
        {"role": "ai", "text": "```\npython reproduce.py\n```"}, {"role": "user", "text": OBS_TRACE},
        {"role": "ai", "text": "```\nopen src/m.py\n```"}, {"role": "user", "text": "(Open file: /r/src/m.py)"},
        {"role": "ai", "text": "```\nedit 1:1\nfix\nend_of_edit\n```"}, {"role": "user", "text": "[File: /r/src/m.py]\n(Open file: /r/src/m.py)"},
        {"role": "ai", "text": "```\nsubmit\n```"}, {"role": "user", "text": "diff"},
    ]
    steps = walk_messages(msgs)
    assert [s.action for s in steps] == ["create", "run_repro", "view", "edit", "submit"]
    assert steps[-1].key == "R1E1T0P0|submit|X0"
    f = run_features(steps)
    assert f["reproduced_before_edit"] == 1 and f["edited_before_reproducing"] == 0


def test_keys_roundtrip_and_describe():
    k = "R1E1T0P1|run_repro|X0"
    assert parse_key(k) == {"R": 1, "E": 1, "T": 0, "P": 1, "action": "run_repro", "X": 0}
    assert "ran a script" in describe_key(k)
    assert describe_key("start") == "start of run"


def test_walk_actions_matches_walker_on_real_runs():
    """The compact action walker must reproduce the full grammar's keys."""
    import gzip, json, pathlib
    from checkagent.grammar import walk_actions
    p = pathlib.Path(__file__).resolve().parent.parent / "work" / "runs.jsonl.gz"
    if not p.exists():
        import pytest
        pytest.skip("needs work/runs.jsonl.gz (make data)")
    n = 0
    with gzip.open(p, "rt") as f:
        for line in f:
            r = json.loads(line)
            toks = [a + ("!" if e else "") for a, e, *_ in r["steps"]]
            assert walk_actions(toks) == [s[2] for s in r["steps"]], r["id"]
            n += 1
            if n >= 3000:
                break


def test_walk_actions_simple():
    from checkagent.grammar import walk_actions
    assert walk_actions("search view create run_repro! edit run_repro")[-1] == "R1E1T0P1|run_repro|X0"
    assert walk_actions("view edit run_tests!")[-1] == "R0E1T1P0|run_tests|X1"
