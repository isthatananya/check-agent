# A process reward from the graph

`checkagent/rl/reward.py` turns the state graphs into a dense, per-step reward for coding-agent RL. No model is involved: the reward is a count from 28,165 real runs.

## Definition

Potential of a state, in resolve-rate units:

```
Phi(s) = adv(s) * n / (n + K)        K = 20
```

- `adv(s)`: resolve rate of runs that reached `s` minus their task's base rate. From the task's own graph (`data/tasks/<task>.rl`) when you pass a task id and the state is there, else the atlas's cross-task mean.
- `n`: runs behind that number. Shrinkage pulls rare states toward 0.
- A state seen nowhere has `Phi = 0`.

Shaping (Ng, Harada and Russell, 1999):

```
F_t = gamma * Phi(s_{t+1}) - Phi(s_t),    s_0 = start,   Phi(terminal) = 0
R   = outcome + LAMBDA * sum_t F_t        LAMBDA = 1.0
```

Because it is potential-based, it cannot change which policy is optimal. With `gamma = 1`, `sum_t F_t = -Phi(s_0)` for every episode (`tests/test_rl_reward.py` checks this). The shaping does not add reward. It moves credit to the steps that changed the odds: a rejected edit gets a negative `F_t` right away, not 30 steps later.

```python
from checkagent.rl.reward import potential, shaped_rewards, episode_rewards

shaped_rewards(["search", "view", "edit!", "edit!"], terminal=False)   # per-step F_t, run still going
episode_rewards(steps, outcome=1.0, task="ByteInternet__pip-install-privates-20")
```

`steps` can be tokens (`"edit!"` = an edit whose output was an error) or `Step`s from any adapter (`checkagent.adapters.parse(path)`).

## Does the signal arrive early? (offline, held-out tasks)

`python -m checkagent.rl.evaluate_reward` writes `results/rl_reward.json`. For each held-out run still going after `k` steps, the score is the shaping collected so far, `Phi(s_k) - Phi(s_0)`. The table shows AUROC for "this run will resolve". The outcome reward alone is 0 until the end, so it scores 0.5 at every `k`.

| k | atlas potential, within task | task potential (5-fold cross-fitted), within task | runs |
|---|---|---|---|
| 1 | 0.514 [0.502, 0.527] | 0.513 [0.498, 0.527] | 5,334 |
| 3 | 0.523 [0.504, 0.540] | 0.538 [0.520, 0.557] | 5,311 |
| 5 | 0.552 [0.527, 0.580] | 0.553 [0.524, 0.582] | 5,107 |
| 10 | 0.592 [0.560, 0.622] | 0.588 [0.546, 0.630] | 3,630 |
| 20 | 0.629 [0.576, 0.681] | 0.605 [0.537, 0.670] | 1,495 |

95% CIs from a cluster bootstrap over the 124 held-out tasks. The atlas was built on train tasks only; the task potential scores each run with a graph built without its fold.

**Reading it honestly:**
- **The signal is real and small.** It shows up by step 3 to 5 and grows with `k`.
- **This is the early-warning metric delivered as a reward.** It is not a new predictor.
- **No RL training was run.** There is no claim here that it improves training.

## The environment: `checkagent/rl/env.py`

`CheckAgentEnv` wraps the reward in a reset/step loop you can train against.

```python
from checkagent.rl.env import CheckAgentEnv, bench_v2_spec, swebench_spec

env = CheckAgentEnv({"retry_backoff": bench_v2_spec("retry_backoff")})   # or a dict/callable of swebench_spec(row)
obs = env.reset("retry_backoff", start="beginning")
obs, reward, done, info = env.step("find_file retry.py")
# info: state, action, error, shaping (F_t), light, rules_hit; on the last step also tests_pass
```

- **Actions** are SWE-agent commands (`open`, `goto`, `scroll_up`, `scroll_down`, `create`, `edit N:M ... end_of_edit`, `find_file`, `search_dir`, `search_file`, `submit`) or plain shell commands. `edit` on a `.py` file is rejected with SWE-agent's syntax-error message when the result doesn't compile, so the error flag means what it meant in the data.
- **Each step** goes through the dataset's grammar (`Walker`), so `info["state"]` is the state key the graphs use, `info["light"]` is `check_me`'s light and `info["rules_hit"]` lists rules firing at that step.
- **Reward per step** = `LAMBDA * F_t`, with `Phi(terminal) = 0`. On the last step (`submit` or `max_steps`) the env runs the task's tests and adds 1 if they pass. Episode return = `tests_pass + LAMBDA * sum_t F_t`; `tests/test_rl_env.py` checks this.
- **Sandboxes**: `LocalSandbox` (a directory, bash: bench v2 tasks and tests), `DockerSandbox` (the docker CLI, e.g. an SWE-bench or SWE-rebench eval image at `/testbed`), `ModalSandbox` (the same image in a Modal sandbox).
- **Tasks**: `bench_v2_spec(name)` (hidden tests, no history) or `swebench_spec(row)` for an SWE-bench-style row (`instance_id`, `problem_statement`, `test_patch`, `FAIL_TO_PASS`, `PASS_TO_PASS`). The tests-pass check there runs the listed tests after applying the test patch, an approximation of the official harness.

### The wrong-turn curriculum: `start="wrong_turn"`

Most failed runs die at their task's wrong turn, the state where winners' and losers' next steps split with non-overlapping CIs. `reset(task, start="wrong_turn")` puts the policy right there:

1. read the task's wrong-turn state and the runs that reached it from `data/tasks/<task>.rl`;
2. load one of those runs' full commands and observations from the raw dataset (`raw/data`, `make data`);
3. replay its commands in a fresh sandbox and walk them through the grammar;
4. accept the replay only if **every** replayed step gives the same state key as the recorded run. If a run drifts, try the next one (up to 5); if none replays exactly, raise `Unsupported`.

So an episode that starts at the wrong turn starts from a state that really happened, reached the way it happened. Training mostly at wrong turns spends rollouts on the decision that separates winners from losers, instead of on the steps every run gets right.

Which tasks qualify: `python scripts/rl_env_support.py` writes `results/rl_env_support.json`. A task is a candidate when it has a wrong turn, a recorded run whose own keys reach it, and a public eval image (SWE-rebench publishes images for many of the dataset's tasks; nothing is pulled to check). Candidates still have to pass the exact-replay check in a sandbox before they count as supported.

### Smoke test and integrations

- `modal run checkagent/rl/smoke_grpo.py`: a few GRPO steps of Qwen2.5-0.5B-Instruct against the env on 3 bench v2 tasks (start at the beginning), with a per-turn group-relative advantage so the shaping is credited per turn. It only proves the loop runs end to end; `results/rl_smoke.json` logs cost and output. **No claim of a training gain.** Run on 2026-12-17: 3 iterations, 36 episodes, 217.6 GPU seconds on an L4 (about $0.05 at list price). Every step returned an observation, a state and a reward, and the optimizer stepped each iteration. No episode passed the tests (0 of 36), which is expected for a 0.5B model in 4 turns. The first attempt crashed on a model command with an unclosed quote; the env now falls back to splitting on spaces, with a test.
- `checkagent/rl/verifiers_env.py`: a `verifiers` `MultiTurnEnv` around the env. **Untested** against the library.
- `examples/trl_grpo_checkagent.py`: a single-turn TRL `GRPOTrainer` example. **Untested** against TRL, and with one scalar per completion the shaping cancels (below).

## Wiring the reward into other trainers

The shaping only helps if your trainer credits rewards **per turn**. If a framework takes one scalar per rollout, the shaping sums to `-LAMBDA * Phi(s_0)`, a constant. In group-relative methods like GRPO, every completion in a group starts from the same state, so that constant cancels exactly. Adding it to a scalar reward changes nothing. All snippets below are **untested against the framework**.

### verl (token-level rewards, the useful path), untested against the framework

verl reward managers return a token-level reward tensor. Put each turn's `F_t` on the last token of that turn.

```python
# my_reward_manager.py -- untested against the framework
import torch
from checkagent.adapters.base import Step
from checkagent.rl.reward import shaped_rewards

def turn_rewards(data, tokenizer, turn_steps, turn_end_positions, outcome):
    """turn_steps[i]: list of Step for sample i (one per tool call);
    turn_end_positions[i]: response-token index where each tool call's turn ends."""
    reward = torch.zeros_like(data.batch["responses"], dtype=torch.float32)
    for i, steps in enumerate(turn_steps):
        f = shaped_rewards(steps, task=data.non_tensor_batch["task_id"][i])
        for pos, ft in zip(turn_end_positions[i], f):
            reward[i, pos] += ft
        reward[i, turn_end_positions[i][-1]] += outcome[i]
    return reward
```

### TRL (GRPOTrainer), untested against the framework

`GRPOTrainer` takes one scalar per completion, so the shaping cancels (see above). Log it as a metric to see where rollouts go wrong. Keep the outcome as the reward.

```python
# untested against the framework
from checkagent.rl.reward import shaped_rewards

def outcome_reward(completions, resolved, **kwargs):
    return [1.0 if r else 0.0 for r in resolved]

def first_bad_turn(completions, steps, **kwargs):
    """Diagnostic, not a reward: index of the most negative shaping term per rollout."""
    out = []
    for s in steps:
        f = shaped_rewards(s)
        out.append(float(min(range(len(f)), key=f.__getitem__)) if f else -1.0)
    return out

# trainer = GRPOTrainer(model=..., reward_funcs=[outcome_reward], ...)   # log first_bad_turn separately
```

### verifiers (Rubric), untested against the framework

Rubric functions return one float per rollout, so the same caveat applies. Use the shaping as a zero-weight diagnostic next to the outcome. If your environment assigns per-turn rewards, call `shaped_rewards(steps_so_far, terminal=False)[-1]` after each tool call instead.

```python
# untested against the framework
import verifiers as vf
from checkagent.rl.reward import shaped_rewards

def resolved(completion, answer, **kwargs) -> float:
    return float(kwargs["state"]["tests_passed"])

def min_shaping(completion, answer, **kwargs) -> float:
    f = shaped_rewards(kwargs["state"]["steps"])      # steps your env recorded, as tokens or Steps
    return min(f) if f else 0.0

rubric = vf.Rubric(funcs=[resolved, min_shaping], weights=[1.0, 0.0])   # weight 0: logged, not optimized
```

## Limits

- The potential comes from SWE-agent runs (Llama 3.1 8B/70B/405B). Other agents and models may reach different states with different odds.
- States are coarse (milestones plus last action). The reward cannot see what an edit changed, only that one happened and whether it errored.
- With a task graph, use tasks the policy is trained on, not tasks you evaluate on: the graph contains those tasks' outcomes.
- The environment's tests-pass check for SWE-bench-style rows is an approximation of the official harness. Use the harness to report results.
- Wrong-turn replay needs the raw trajectories and the task's eval image, and it fails closed: a task whose replay drifts is unsupported, not approximated.
- The SWE-agent command emulation is ours, not SWE-agent's code. Observations look the same where the grammar reads them (`[File: ...]`, `(Open file: ...)`, the syntax-error message); other text differs.
