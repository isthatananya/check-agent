"""The RL environment: reset/step on a local task, reward = tests pass + lambda * shaping, and the replay source."""
import json
import sys
from pathlib import Path

import pytest

from checkagent.grammar import START, Walker
from checkagent.rl import env as E
from checkagent.rl.reward import LAMBDA, potential

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bench" / "v2"))
from tasks import TASKS  # noqa: E402


def _fix_cmds(name):
    out = []
    for rel, text in TASKS[name]["fix"].items():
        out.append(f"cat > {rel} <<'CHECKAGENT_EOF'\n{text}CHECKAGENT_EOF")
    return out


@pytest.mark.parametrize("fixed", [True, False])
def test_episode_return_is_outcome_plus_telescoped_shaping(fixed):
    name = "retry_backoff"
    env = E.CheckAgentEnv({name: E.bench_v2_spec(name)})
    obs = env.reset(name)
    assert "ISSUE" in obs and "(Open file: n/a)" in obs
    rewards, infos = [], []
    acts = ["find_file retry.py", "open netutil/retry.py", "search_file factor"]
    acts += _fix_cmds(name) if fixed else []
    acts += ["submit"]
    for a in acts:
        o, r, done, info = env.step(a)
        rewards.append(r)
        infos.append(info)
    assert done and infos[-1]["tests_pass"] == (1.0 if fixed else 0.0)
    assert [i["action"] for i in infos[:3]] == ["search", "view", "search"]
    assert all(i["light"] in ("green", "amber", "red", "unknown") for i in infos)
    # gamma = 1 and Phi(terminal) = 0: shaping telescopes to -Phi(start)
    assert sum(rewards) == pytest.approx(infos[-1]["tests_pass"] - LAMBDA * potential(START))
    with pytest.raises(RuntimeError):
        env.step("ls")
    env.close()


def test_swe_agent_edit_rejects_syntax_errors_like_swe_agent():
    sb = E.LocalSandbox()
    sb.write("a.py", "x = 1\ny = 2\n")
    t = E.SWEAgentTools(sb)
    t.execute("open a.py")
    obs, _ = t.execute("edit 1:1\nx = (\nend_of_edit")
    w = Walker()
    assert w.step("edit 1:1", obs) == ("edit", True) and sb.read("a.py") == "x = 1\ny = 2\n"
    obs, _ = t.execute("edit 2:2\ny = 3\nend_of_edit")
    assert "y = 3" in sb.read("a.py") and "(Open file: a.py)" in obs and not w.step("edit 2:2", obs)[1]
    sb.close()


def test_wrong_turn_without_a_graph_is_unsupported():
    env = E.CheckAgentEnv({"retry_backoff": E.bench_v2_spec("retry_backoff")})
    with pytest.raises(E.Unsupported):
        env.reset("retry_backoff", start="wrong_turn")
    env.close()


@pytest.mark.skipif(not E.RAW.exists(), reason="raw trajectories not downloaded")
def test_recorded_runs_reach_the_wrong_turn_in_their_own_keys():
    task = "ByteInternet__pip-install-privates-20"
    wt = E.wrong_turn(task)
    assert wt and wt["runs"]
    run_id, step = wt["runs"][0]
    pairs = E.recorded_pairs(run_id)[:step]
    w = Walker()
    keys = [w.key(w.step(c, o)[0]) for c, o in pairs]
    assert keys[-1] == wt["state"]


def test_malformed_commands_do_not_crash_the_env():
    env = E.CheckAgentEnv({"retry_backoff": E.bench_v2_spec("retry_backoff")}, max_steps=3)
    env.reset("retry_backoff")
    for a in ['open "netutil/retry.py', "search_dir 'unclosed", "echo 'half"]:
        obs, r, done, info = env.step(a)
        assert isinstance(obs, str) and info["state"]
    assert done
    env.close()
