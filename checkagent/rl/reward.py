"""A process reward for coding-agent RL, from the state graphs. No model involved.

Potential of a state = its advantage over the task's base rate (resolve rate of
runs that reached it minus the task's resolve rate), shrunk toward 0 when few
runs back it:

    Phi(s) = adv(s) * n / (n + K)            K = 20 runs (K_SHRINK)

  * with a task graph (data/tasks/<task>.rl) and the state seen there: the
    within-task advantage of that task;
  * otherwise: the atlas's cross-task mean advantage (n = runs across tasks);
  * a state seen nowhere: 0.

Shaping is potential-based (Ng, Harada and Russell, 1999):

    F_t = gamma * Phi(s_{t+1}) - Phi(s_t),   s_0 = start,  Phi(terminal) = 0

so it cannot change which policy is optimal. With gamma = 1 the terms sum to
-Phi(s_0) for every episode: the shaping only moves credit earlier, toward the
steps that changed the odds. The episode reward is

    R = outcome + LAMBDA * sum_t F_t         LAMBDA = 1.0

(Phi is in resolve-rate units, the same scale as a 0/1 outcome.)
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import relate

from ..grammar import START, walk_actions

ROOT = Path(__file__).resolve().parent.parent.parent
ATLAS = ROOT / "data" / "atlas.rl"
TASKS = ROOT / "data" / "tasks"
K_SHRINK = 20
LAMBDA = 1.0

_ATLAS_Q = "MATCH (p:Pattern {kind: 'state'}) RETURN p.key AS key, p.mean_adv AS adv, p.n_runs AS n"
_TASK_Q = "MATCH (t:Task) MATCH (s:State) RETURN s.key AS key, s.n_runs AS n, s.rate AS rate, t.base_rate AS base"


def shrink(adv: float | None, n: int | None, k: float = K_SHRINK) -> float:
    if adv is None or not n:
        return 0.0
    return float(adv) * n / (n + k)


class Potential:
    def __init__(self, atlas: Path = ATLAS, tasks_dir: Path = TASKS, k: float = K_SHRINK):
        self.k = k
        self.tasks_dir = Path(tasks_dir)
        with relate.connect(str(atlas), read_only=True) as c:
            self.atlas = {r["key"]: shrink(r["adv"], r["n"], k) for r in (x.data() for x in c.execute(_ATLAS_Q).fetchall())}
        self._tasks: dict[str, dict | None] = {}

    def task(self, task_id: str) -> dict | None:
        if task_id not in self._tasks:
            p = self.tasks_dir / f"{task_id}.rl"
            if not p.exists():
                self._tasks[task_id] = None
            else:
                with relate.connect(str(p), read_only=True) as c:
                    rows = [x.data() for x in c.execute(_TASK_Q).fetchall()]
                self._tasks[task_id] = {r["key"]: shrink(r["rate"] - r["base"], r["n"], self.k) for r in rows}
        return self._tasks[task_id]

    def __call__(self, state: str, task: str | None = None) -> float:
        if task:
            t = self.task(task)
            if t is not None and state in t:
                return t[state]
        return self.atlas.get(state, 0.0)


@lru_cache(maxsize=1)
def _default() -> Potential:
    return Potential()


def potential(state: str, task: str | None = None) -> float:
    """Phi(state): within-task advantage if the task graph has the state, else the atlas advantage; shrunk."""
    return _default()(state, task)


def _keys(steps) -> list[str]:
    toks = [s if isinstance(s, str) else s.token for s in steps]
    return [START] + (walk_actions(toks) if toks else [])


def shaped_rewards(steps, task: str | None = None, gamma: float = 1.0, phi=None, terminal: bool = True) -> list[float]:
    """Per-step shaping F_t = gamma * Phi(s_{t+1}) - Phi(s_t).

    `steps`: Steps or tokens ("edit!"). With `terminal=True` the last step ends the
    episode, so Phi(s_T) = 0 there. Set `terminal=False` for a run still in progress.
    """
    phi = phi or (lambda k: potential(k, task))
    keys = _keys(steps)
    vals = [phi(k) for k in keys]
    if terminal and len(vals) > 1:
        vals[-1] = 0.0
    return [gamma * vals[t + 1] - vals[t] for t in range(len(keys) - 1)]


def episode_rewards(steps, outcome: float, task: str | None = None, gamma: float = 1.0, lam: float = LAMBDA,
                    phi=None) -> list[float]:
    """Per-step rewards for one finished episode: lam * F_t, plus the environment outcome on the last step."""
    f = shaped_rewards(steps, task, gamma, phi)
    r = [lam * x for x in f]
    if r:
        r[-1] += outcome
    return r
