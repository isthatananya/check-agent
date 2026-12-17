"""A `verifiers`-style multi-turn environment around CheckAgentEnv. UNTESTED against the verifiers library:
written to its documented MultiTurnEnv shape (is_completed / env_response / rubric) but never run here.

    import verifiers as vf
    env = load_environment(tasks=["retry_backoff"])          # bench v2 tasks, local sandboxes

Each assistant turn's command goes to CheckAgentEnv.step; the observation comes back as the user turn.
The rubric returns the episode's tests-pass outcome plus LAMBDA * summed shaping (the env's reward),
and logs the shaping separately. For per-turn credit, read state["turn_rewards"] in your trainer
(summed into one scalar, the shaping telescopes to a constant and cancels in GRPO: docs/rl.md).
"""
from __future__ import annotations

from ..grammar import extract_command
from .env import CheckAgentEnv, bench_v2_spec

SYSTEM = ("You fix bugs in a Python repository. Each turn, reply with exactly one shell command in a ```bash``` "
          "block (SWE-agent commands open, find_file, search_dir, edit N:M ... end_of_edit also work). "
          "Reply `submit` when done.")


def load_environment(tasks=("retry_backoff",), max_turns: int = 20, **kw):
    import verifiers as vf
    from datasets import Dataset

    specs = {t: bench_v2_spec(t) for t in tasks}
    ds = Dataset.from_list([{"question": specs[t].problem, "answer": "", "info": {"task": t}} for t in tasks])

    class CheckAgentVFEnv(vf.MultiTurnEnv):
        async def setup_state(self, state, **kwargs):
            env = CheckAgentEnv(specs, max_steps=max_turns)
            env.reset(state["info"]["task"])
            state.update(ca_env=env, turn_rewards=[], done=False)
            return state

        async def is_completed(self, messages, state, **kwargs):
            return state.get("done", False)

        async def env_response(self, messages, state, **kwargs):
            cmd = extract_command(messages[-1]["content"]) or "submit"
            obs, r, done, info = state["ca_env"].step(cmd)
            state["turn_rewards"].append(r)
            state["done"] = done
            if done:
                state["tests_pass"] = info.get("tests_pass", 0.0)
                state["ca_env"].close()
            return [{"role": "user", "content": obs[-4000:]}], state

    def episode_return(completion, state, **kwargs):
        return float(sum(state.get("turn_rewards", [])))

    def tests_pass(completion, state, **kwargs):
        return float(state.get("tests_pass", 0.0))

    rubric = vf.Rubric(funcs=[episode_return, tests_pass], weights=[1.0, 0.0])
    return CheckAgentVFEnv(dataset=ds, system_prompt=SYSTEM, rubric=rubric, max_turns=max_turns, **kw)
