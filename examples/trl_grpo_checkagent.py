"""Minimal TRL example: GRPO with CheckAgentEnv as the reward. UNTESTED against TRL (written to the
GRPOTrainer reward-function interface, never run here). The tested loop is checkagent/rl/smoke_grpo.py.

Single-turn simplification: the model writes a whole fix script in one completion; the env runs it as one
step, then submits. With one scalar per completion, the shaping is a constant within a group and cancels
(docs/rl.md), so here the reward is effectively tests-pass. For the shaping to matter, use a multi-turn
trainer with per-turn credit (smoke_grpo.py, or verl token-level rewards).
"""
from datasets import Dataset
from trl import GRPOConfig, GRPOTrainer

from checkagent.grammar import extract_command
from checkagent.rl.env import CheckAgentEnv, bench_v2_spec

TASKS = ["retry_backoff", "misedit_formats"]
specs = {t: bench_v2_spec(t) for t in TASKS}
train = Dataset.from_list([{"prompt": [{"role": "user", "content": "Fix this bug with one bash script in a "
                                        "```bash``` block:\n" + specs[t].problem}], "task": t} for t in TASKS * 32])


def checkagent_reward(completions, task, **kwargs):
    out = []
    for comp, t in zip(completions, task):
        env = CheckAgentEnv(specs, max_steps=2)
        env.reset(t)
        text = comp[0]["content"] if isinstance(comp, list) else comp
        _, r1, done, _ = env.step(extract_command(text) or "true")
        r2 = 0.0 if done else env.step("submit")[1]
        env.close()
        out.append(r1 + r2)        # tests pass + LAMBDA * summed shaping
    return out


trainer = GRPOTrainer(model="Qwen/Qwen2.5-0.5B-Instruct", reward_funcs=checkagent_reward, train_dataset=train,
                      args=GRPOConfig(output_dir="out-checkagent-grpo", num_generations=4, max_completion_length=256,
                                      per_device_train_batch_size=4, max_steps=10, logging_steps=1))
trainer.train()
