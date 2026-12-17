"""Process reward: potential-based shaping properties."""
import random

import pytest

from checkagent.grammar import ACTIONS, START
from checkagent.rl.reward import K_SHRINK, LAMBDA, episode_rewards, potential, shaped_rewards, shrink

TASK = "ByteInternet__pip-install-privates-20"


def rand_run(rng, n):
    return [rng.choice(ACTIONS) + ("!" if rng.random() < 0.3 else "") for _ in range(n)]


@pytest.mark.parametrize("task", [None, TASK])
def test_gamma_one_telescopes_to_minus_phi_start(task):
    rng = random.Random(5)
    for _ in range(50):
        run = rand_run(rng, rng.randint(1, 30))
        f = shaped_rewards(run, task)
        assert len(f) == len(run)
        assert sum(f) == pytest.approx(-potential(START, task), abs=1e-12)


def test_deterministic_and_episode_reward():
    run = ["search", "view", "edit!", "edit!", "run_tests", "submit"]
    a, b = shaped_rewards(run), shaped_rewards(run)
    assert a == b
    r = episode_rewards(run, outcome=1.0)
    assert sum(r) == pytest.approx(1.0 - LAMBDA * potential(START))
    assert r[:-1] == pytest.approx([LAMBDA * x for x in a[:-1]])


def test_shaping_points_the_right_way():
    # a rejected edit lowers the potential; in the task graph it is a point of no return
    assert shaped_rewards(["search", "view", "edit!"], TASK, terminal=False)[-1] < 0
    assert potential("R0E1T0P0|edit|X1", TASK) < potential("R0E1T0P0|edit|X1") < 0


def test_shrinkage_and_unknown_states():
    assert shrink(0.5, K_SHRINK) == pytest.approx(0.25)
    assert shrink(None, 10) == 0.0 and shrink(0.3, 0) == 0.0
    assert potential("R1E1T1P1|other|X1", "no_such_task") == potential("R1E1T1P1|other|X1")


def test_gamma_below_one_is_still_potential_based():
    run = ["view", "edit", "run_tests"]
    g = 0.9
    f = shaped_rewards(run, gamma=g)
    phis = [potential(START), *[potential(k) for k in __import__("checkagent.grammar", fromlist=["walk_actions"]).walk_actions(run)]]
    phis[-1] = 0.0
    assert f == pytest.approx([g * phis[t + 1] - phis[t] for t in range(3)])
