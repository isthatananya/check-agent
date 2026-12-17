"""An RL environment over the state graphs: reset / step with the shaped process reward.

    env = CheckAgentEnv(spec, sandbox)
    obs = env.reset(task_id, start="beginning" | "wrong_turn")
    obs, reward, done, info = env.step("open src/foo.py")

Actions are SWE-agent commands (open, goto, scroll_up, scroll_down, create, edit N:M ... end_of_edit,
find_file, search_dir, search_file, submit) or plain shell commands. Each step goes through the same
grammar as the dataset (checkagent.grammar.Walker), so its state key, light and rule hits are the ones
check_me would give.

Reward per step = LAMBDA * F_t, F_t = gamma * Phi(s_{t+1}) - Phi(s_t)  (checkagent/rl/reward.py),
with Phi(terminal) = 0. On the final step the environment adds the outcome: 1 if the task's tests pass,
else 0. So the episode return is  tests_pass + LAMBDA * sum_t F_t.

start="wrong_turn" replays the recorded commands of a historical run of the task (raw/data, the
nebius/SWE-agent-trajectories rows the graphs were built from) up to the task's wrong-turn state, so the
episode starts where winners and losers split. The replay is accepted only if every replayed step gives
the same state key as the recorded run; otherwise the task is unsupported (Unsupported is raised).

Sandboxes: LocalSandbox (a directory, bash), DockerSandbox (docker CLI, e.g. a SWE-bench image),
ModalSandbox (a Modal sandbox from a registry image). No model is involved anywhere in the reward.
"""
from __future__ import annotations

import json
import os
import py_compile
import shlex
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..grammar import START, Walker, extract_command, has_error
from .reward import LAMBDA, Potential

ROOT = Path(__file__).resolve().parent.parent.parent
RAW = ROOT / "raw" / "data"
TASKS = ROOT / "data" / "tasks"
WINDOW = 100


class Unsupported(Exception):
    """The task can't be started this way deterministically (no graph, no wrong turn, or replay drift)."""


# ---------------------------------------------------------------- sandboxes
class LocalSandbox:
    """A working directory on this machine; commands run in bash. For tests and small local tasks."""

    def __init__(self, root: Path | None = None):
        self.root = Path(root or tempfile.mkdtemp(prefix="checkagent-env-"))
        self.root.mkdir(parents=True, exist_ok=True)
        self.workdir = str(self.root)
        git_bash = Path(r"C:\Program Files\Git\bin\bash.exe")
        self._bash = str(git_bash) if os.name == "nt" and git_bash.exists() else shutil.which("bash") or "bash"

    def run(self, cmd: str, timeout: int = 120) -> tuple[str, int]:
        try:
            p = subprocess.run([self._bash, "-lc", cmd], cwd=self.root, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)
            return (p.stdout + p.stderr), p.returncode
        except subprocess.TimeoutExpired:
            return f"command timed out after {timeout}s", 124

    def path(self, p: str) -> Path:
        q = Path(p)
        return q if q.is_absolute() else self.root / q

    def read(self, p: str) -> str:
        return self.path(p).read_text(encoding="utf-8", errors="replace")

    def write(self, p: str, text: str) -> None:
        q = self.path(p)
        q.parent.mkdir(parents=True, exist_ok=True)
        q.write_text(text, encoding="utf-8")

    def exists(self, p: str) -> bool:
        return self.path(p).exists()

    def close(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


class DockerSandbox:
    """A container from `image` (e.g. swebench/sweb.eval.x86_64.<id>), kept alive with sleep; docker exec per command."""

    def __init__(self, image: str, workdir: str = "/testbed", setup: str = ""):
        self.workdir, self.setup = workdir, setup
        out = subprocess.run(["docker", "run", "-d", "--rm", "-w", workdir, image, "sleep", "infinity"],
                             capture_output=True, text=True)
        if out.returncode:
            raise Unsupported(f"docker run {image}: {out.stderr.strip()[:300]}")
        self.cid = out.stdout.strip()

    def run(self, cmd: str, timeout: int = 120) -> tuple[str, int]:
        full = f"{self.setup}\n{cmd}" if self.setup else cmd
        try:
            p = subprocess.run(["docker", "exec", "-w", self.workdir, self.cid, "bash", "-lc", full],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
            return (p.stdout + p.stderr), p.returncode
        except subprocess.TimeoutExpired:
            return f"command timed out after {timeout}s", 124

    def read(self, p: str) -> str:
        return self.run(f"cat {shlex.quote(p)}")[0]

    def write(self, p: str, text: str) -> None:
        subprocess.run(["docker", "exec", "-i", "-w", self.workdir, self.cid, "bash", "-c",
                        f"mkdir -p \"$(dirname {shlex.quote(p)})\" && cat > {shlex.quote(p)}"],
                       input=text, text=True, encoding="utf-8", capture_output=True)

    def exists(self, p: str) -> bool:
        return self.run(f"test -e {shlex.quote(p)}")[1] == 0

    def close(self) -> None:
        subprocess.run(["docker", "rm", "-f", self.cid], capture_output=True)


class ModalSandbox(DockerSandbox):
    """Same interface on a Modal sandbox built from a registry image (needs `modal` and a Modal token)."""

    def __init__(self, image: str, workdir: str = "/testbed", setup: str = "", app_name: str = "checkagent-env",
                 timeout: int = 3600):
        import modal
        self.workdir, self.setup = workdir, setup
        app = modal.App.lookup(app_name, create_if_missing=True)
        self.sb = modal.Sandbox.create("sleep", "infinity", image=modal.Image.from_registry(image), app=app,
                                       workdir=workdir, timeout=timeout)

    def run(self, cmd: str, timeout: int = 120) -> tuple[str, int]:
        full = f"{self.setup}\n{cmd}" if self.setup else cmd
        p = self.sb.exec("bash", "-lc", full, timeout=timeout, workdir=self.workdir)
        out = p.stdout.read() + p.stderr.read()
        return out, p.wait()

    def write(self, p: str, text: str) -> None:
        self.run(f"mkdir -p \"$(dirname {shlex.quote(p)})\"")
        with self.sb.open(p if p.startswith("/") else f"{self.workdir}/{p}", "w") as f:
            f.write(text)

    def close(self) -> None:
        self.sb.terminate()


# ---------------------------------------------------------------- SWE-agent commands
class SWEAgentTools:
    """The SWE-agent command set over a sandbox, with SWE-agent-style observations
    ("[File: ...]" headers and the "(Open file: ...)" footer the grammar reads)."""

    def __init__(self, sb):
        self.sb = sb
        self.open_file = ""
        self.first = 1

    def _footer(self) -> str:
        return f"\n(Open file: {self.open_file or 'n/a'})\n(Current directory: {self.sb.workdir})\nbash-$"

    def _window(self) -> str:
        try:
            lines = self.sb.read(self.open_file).split("\n")
        except OSError:
            return f"File {self.open_file} not found"
        n = len(lines)
        self.first = max(1, min(self.first, max(1, n - WINDOW + 1)))
        last = min(n, self.first + WINDOW - 1)
        body = "\n".join(f"{i}:{lines[i - 1]}" for i in range(self.first, last + 1))
        above = f"({self.first - 1} more lines above)\n" if self.first > 1 else ""
        below = f"\n({n - last} more lines below)" if last < n else ""
        return f"[File: {self.open_file} ({n} lines total)]\n{above}{body}{below}"

    def execute(self, cmd: str) -> tuple[str, bool]:
        """Returns (observation, submitted)."""
        c = cmd.strip()
        first = c.split("\n", 1)[0].strip()
        verb, _, rest = first.partition(" ")
        try:
            args = shlex.split(rest) if rest else []
        except ValueError:          # unbalanced quotes in a model's command: fall back to plain words
            args = rest.split()
        if verb == "submit":
            return "submitted" + self._footer(), True
        if verb == "open" and args:
            if not self.sb.exists(args[0]):
                return f"File {args[0]} not found" + self._footer(), False
            self.open_file = args[0]
            line = int(args[1]) if len(args) > 1 and args[1].isdigit() else 1
            self.first = max(1, line - WINDOW // 2) if len(args) > 1 else 1
            return self._window() + self._footer(), False
        if verb == "goto" and args and self.open_file:
            self.first = max(1, int(args[0]) - WINDOW // 2)
            return self._window() + self._footer(), False
        if verb in ("scroll_down", "scroll_up") and self.open_file:
            self.first += WINDOW if verb == "scroll_down" else -WINDOW
            return self._window() + self._footer(), False
        if verb == "create" and args:
            if self.sb.exists(args[0]):
                return f"Error: File '{args[0]}' already exists." + self._footer(), False
            self.sb.write(args[0], "\n")
            self.open_file, self.first = args[0], 1
            return self._window() + self._footer(), False
        if verb == "edit" and self.open_file and ":" in rest:
            return self._edit(c) + self._footer(), False
        if verb == "find_file" and args:
            where = args[1] if len(args) > 1 else "."
            out, _ = self.sb.run(f"find {shlex.quote(where)} -name {shlex.quote(args[0])} -not -path '*/.git/*'")
            hits = [l for l in out.splitlines() if l.strip()]
            msg = (f"Found {len(hits)} matches for \"{args[0]}\" in {where}:\n" + "\n".join(hits)) if hits else \
                f"No matches found for \"{args[0]}\" in {where}"
            return msg + self._footer(), False
        if verb in ("search_dir", "search_file") and args:
            where = args[1] if len(args) > 1 else ("." if verb == "search_dir" else self.open_file)
            out, _ = self.sb.run(f"grep -rn --exclude-dir=.git -F {shlex.quote(args[0])} {shlex.quote(where)} | head -200")
            hits = [l for l in out.splitlines() if l.strip()]
            msg = (f"Found {len(hits)} matches for \"{args[0]}\" in {where}:\n" + "\n".join(hits)) if hits else \
                f"No matches found for \"{args[0]}\" in {where}"
            return msg + self._footer(), False
        out, _ = self.sb.run(c)
        return out + self._footer(), False

    def _edit(self, c: str) -> str:
        head, _, body = c.partition("\n")
        span = head.split(None, 1)[1].strip()
        try:
            a, b = (int(x) for x in span.split(":"))
        except ValueError:
            return "Usage: edit <start_line>:<end_line>"
        text = body.rsplit("end_of_edit", 1)[0]
        if text.endswith("\n"):
            text = text[:-1]
        old = self.sb.read(self.open_file)
        lines = old.split("\n")
        new = "\n".join(lines[:a - 1] + text.split("\n") + lines[b:])
        if self.open_file.endswith(".py") and not _compiles(new):
            return ("Your proposed edit has introduced new syntax error(s). Please read this error message carefully "
                    "and then retry editing the file.\nERRORS:\n- E999 SyntaxError")
        self.sb.write(self.open_file, new)
        self.first = max(1, a - WINDOW // 2)
        return self._window() + "\nFile updated. Please review the changes and make sure they are correct."


def _compiles(src: str) -> bool:
    fd, p = tempfile.mkstemp(suffix=".py")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(src)
        py_compile.compile(p, doraise=True)
        return True
    except py_compile.PyCompileError:
        return False
    finally:
        os.unlink(p)


# ---------------------------------------------------------------- tasks
@dataclass
class TaskSpec:
    """What the env needs to run one task.

    make_sandbox(): a fresh sandbox at the task's starting code.
    test_cmd: run inside the sandbox at the end; exit code 0 = tests pass. prepare_tests(sb), if set, runs first
    (e.g. write hidden tests or apply a test patch).
    """
    task_id: str
    problem: str
    make_sandbox: Callable[[], object]
    test_cmd: str
    prepare_tests: Callable[[object], None] | None = None
    graph_task: str | None = None       # data/tasks/<id>.rl used for the potential and the wrong turn
    meta: dict = field(default_factory=dict)


def bench_v2_spec(name: str) -> TaskSpec:
    """A bench v2 task (bench/v2/tasks.py) in a LocalSandbox; graded by its hidden test. No historical runs."""
    import sys
    sys.path.insert(0, str(ROOT / "bench" / "v2"))
    from tasks import TASKS as BT  # noqa: E402
    t = BT[name]

    def make():
        sb = LocalSandbox()
        for rel, text in t["files"].items():
            sb.write(rel, text)
        return sb

    def prep(sb):
        for rel, text in t["files"].items():
            if rel.startswith("tests/"):
                sb.write(rel, text)
        sb.write("tests/test_hidden.py", t["hidden"])

    py = shlex.quote(Path(os.sys.executable).as_posix())
    return TaskSpec(name, t["issue"], make, f"{py} -m pytest -q -x tests", prep)


def swebench_spec(row: dict, sandbox: str = "docker", namespace: str = "swebench") -> TaskSpec:
    """A SWE-bench-style row (instance_id, problem_statement, test_patch, FAIL_TO_PASS, PASS_TO_PASS) in its
    eval image. Tests pass = the FAIL_TO_PASS and PASS_TO_PASS tests exit 0 after the test patch is applied
    (pytest-style ids; an approximation of the official harness, which stays the reference)."""
    iid = row["instance_id"]
    image = row.get("image") or f"{namespace}/sweb.eval.x86_64.{iid.replace('__', '_1776_')}:latest".lower()
    setup = "source /opt/miniconda3/bin/activate testbed 2>/dev/null || true"
    tests = [*json.loads(row.get("FAIL_TO_PASS") or "[]"), *json.loads(row.get("PASS_TO_PASS") or "[]")]

    def make():
        return (ModalSandbox if sandbox == "modal" else DockerSandbox)(image, "/testbed", setup)

    def prep(sb):
        if row.get("test_patch"):
            sb.write("/tmp/test.patch", row["test_patch"])
            sb.run("git apply -v /tmp/test.patch")

    cmd = "python -m pytest -q " + " ".join(shlex.quote(t) for t in tests) if tests else "python -m pytest -q"
    return TaskSpec(iid, row.get("problem_statement", ""), make, cmd, prep,
                    graph_task=iid if (TASKS / f"{iid}.rl").exists() else None, meta={"image": image})


# ---------------------------------------------------------------- history (for start="wrong_turn")
def wrong_turn(task_id: str) -> dict | None:
    import relate
    p = TASKS / f"{task_id}.rl"
    if not p.exists():
        return None
    with relate.connect(str(p), read_only=True) as c:
        rec = c.execute("MATCH (s:State)-[w:WRONG_TURN]->(:Task) RETURN s.key AS state, w{.*} AS w").single()
        if rec is None:
            return None
        runs = c.execute("MATCH (r:Run)-[v:VISITS]->(s:State {key: $k}) RETURN r.id AS id, min(v.step) AS step "
                         "ORDER BY id", {"k": rec["state"]}).fetchall()
    return {"state": rec["state"], **rec["w"], "runs": [(r["id"], r["step"]) for r in runs]}


def recorded_pairs(run_id: str) -> list[tuple[str, str]]:
    """(command, observation) pairs of one historical run, from raw/data (id = <task>#<shard>-<row>)."""
    import pyarrow.parquet as pq
    task, loc = run_id.split("#")
    shard, row = loc.split("-")
    f = next(RAW.glob(f"train-{shard}-of-*.parquet"), None)
    if f is None:
        raise Unsupported(f"raw shard {shard} not found in {RAW}")
    t = pq.read_table(f, columns=["instance_id", "trajectory"]).slice(int(row), 1).to_pylist()[0]
    if t["instance_id"] != task:
        raise Unsupported(f"raw row {run_id} is {t['instance_id']}")
    msgs = [m for m in t["trajectory"] if m.get("role") in ("ai", "user")]
    out = []
    for i, m in enumerate(msgs):
        if m["role"] == "ai":
            obs = msgs[i + 1]["text"] if i + 1 < len(msgs) and msgs[i + 1]["role"] == "user" else ""
            out.append((extract_command(m.get("text") or ""), obs or ""))
    return out


# ---------------------------------------------------------------- the environment
class CheckAgentEnv:
    def __init__(self, specs: dict[str, TaskSpec] | Callable[[str], TaskSpec], lam: float = LAMBDA,
                 gamma: float = 1.0, max_steps: int = 30, potential: Potential | None = None, test_timeout: int = 900):
        self.specs, self.lam, self.gamma, self.max_steps = specs, lam, gamma, max_steps
        self.phi = potential or Potential()
        self.test_timeout = test_timeout
        self.sb = None

    def _spec(self, task_id: str) -> TaskSpec:
        return self.specs[task_id] if isinstance(self.specs, dict) else self.specs(task_id)

    def reset(self, task_id: str, start: str = "beginning") -> str:
        if start not in ("beginning", "wrong_turn"):
            raise ValueError("start must be 'beginning' or 'wrong_turn'")
        self.close()
        self.spec = self._spec(task_id)
        self.sb = self.spec.make_sandbox()
        self.tools = SWEAgentTools(self.sb)
        self.walker = Walker()
        self.key, self.t, self.done, self.history = START, 0, False, []
        self.replayed = 0
        if start == "wrong_turn":
            self._replay_to_wrong_turn(self.spec.graph_task or task_id)
        intro = f"ISSUE:\n{self.spec.problem}\n"
        if self.replayed:
            intro += f"\n(The episode starts after {self.replayed} recorded steps; state {self.key}.)\n"
        return intro + self.tools._footer()

    def _replay_to_wrong_turn(self, gtask: str) -> None:
        wt = wrong_turn(gtask)
        if not wt:
            raise Unsupported(f"{gtask}: no task graph or no wrong turn")
        tried = []
        for run_id, step in wt["runs"]:
            pairs = recorded_pairs(run_id)[:step]
            rec = Walker()
            want = [rec.key(rec.step(c, o)[0]) for c, o in pairs]
            ok = True
            for i, (cmd, _) in enumerate(pairs):
                obs, _ = self.tools.execute(cmd)
                key = self.walker.key(self.walker.step(cmd, obs)[0])
                if key != want[i]:
                    tried.append(f"{run_id}: step {i + 1} gave {key}, recorded {want[i]}")
                    ok = False
                    break
            if ok and want and want[-1] == wt["state"]:
                self.key, self.replayed = want[-1], len(pairs)
                return
            # drifted: start over from a fresh sandbox and try the next recorded run
            self.sb.close()
            self.sb = self.spec.make_sandbox()
            self.tools, self.walker = SWEAgentTools(self.sb), Walker()
            if len(tried) >= 5:
                break
        raise Unsupported(f"{gtask}: no recorded run replays deterministically to {wt['state']} ({'; '.join(tried[:3])})")

    def _phi(self, key: str) -> float:
        return self.phi(key, self.spec.graph_task)

    def step(self, action: str):
        if self.done:
            raise RuntimeError("episode is over; call reset()")
        obs, submitted = self.tools.execute(action)
        act, err = self.walker.step(action, obs)
        new_key = self.walker.key(act)
        self.t += 1
        self.done = submitted or self.t >= self.max_steps
        phi_next = 0.0 if self.done else self._phi(new_key)
        f = self.gamma * phi_next - self._phi(self.key)
        reward = self.lam * f
        info = {"state": new_key, "action": act, "error": err, "shaping": f}
        tok = act + ("!" if err else "")
        self.history.append(tok)
        from ..check import check
        from ..rules import fire
        from ..adapters.base import Step
        info["light"] = check(self.history)["light"] if not self.replayed else None
        info["rules_hit"] = [h["id"] for h in fire([Step(action=x.rstrip("!"), error=x.endswith("!")) for x in self.history])
                             if h["active"]]
        if self.done:
            if self.spec.prepare_tests:
                self.spec.prepare_tests(self.sb)
            out, code = self.sb.run(self.spec.test_cmd, timeout=self.test_timeout)
            passed = float(code == 0)
            reward += passed
            info.update(tests_pass=passed, test_output=out[-2000:])
        self.key = new_key
        return obs, reward, self.done, info

    def close(self) -> None:
        if self.sb is not None:
            self.sb.close()
            self.sb = None
