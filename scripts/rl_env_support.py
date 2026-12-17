"""Which tasks the RL environment can start at their wrong turn: graph with a wrong turn, raw run that
reaches it, and a public eval image (registry metadata only, nothing is pulled).

    python scripts/rl_env_support.py      -> results/rl_env_support.json
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from checkagent.rl.env import RAW, recorded_pairs, wrong_turn  # noqa: E402
from checkagent.grammar import Walker  # noqa: E402

OUT = ROOT / "results" / "rl_env_support.json"


def image_for(iid: str) -> str | None:
    tag = iid.replace("__", "_1776_").lower()
    for ns in ("swerebench", "swebench"):
        img = f"{ns}/sweb.eval.x86_64.{tag}"
        try:
            ok = subprocess.run(["docker", "manifest", "inspect", img], capture_output=True, timeout=60).returncode == 0
        except subprocess.TimeoutExpired:
            ok = False
        if ok:
            return img
    return None


def main():
    tasks = [t["id"] for t in json.loads((ROOT / "site" / "data" / "tasks.json").read_text(encoding="utf-8"))]
    done = {}
    if OUT.exists():
        done = {r["task"]: r for r in json.loads(OUT.read_text(encoding="utf-8"))["tasks"]}
    rows = []
    for i, t in enumerate(tasks):
        if t in done:
            rows.append(done[t])
            continue
        wt = wrong_turn(t)
        r = {"task": t, "wrong_turn": wt and wt["state"], "runs_reaching": len(wt["runs"]) if wt else 0}
        if wt and RAW.exists():
            run_id, step = wt["runs"][0]
            w = Walker()
            keys = [w.key(w.step(c, o)[0]) for c, o in recorded_pairs(run_id)[:step]]
            r["raw_prefix_matches"] = bool(keys) and keys[-1] == wt["state"]
            r["replay_steps"] = step
        r["image"] = image_for(t)
        r["status"] = ("candidate (replay not yet verified in a sandbox)" if r["image"] and r.get("raw_prefix_matches")
                       else "unsupported: " + ("no image" if not r["image"] else "recorded prefix does not reach the wrong turn"))
        rows.append(r)
        if i % 20 == 0:
            print(i, t, r["status"], flush=True)
            OUT.write_text(json.dumps({"tasks": rows}, indent=0), encoding="utf-8")
    summary = {"tasks_with_wrong_turn": len(rows), "with_image": sum(bool(r["image"]) for r in rows),
               "candidates": sum(r["status"].startswith("candidate") for r in rows)}
    OUT.write_text(json.dumps({"summary": summary, "tasks": rows}, indent=0), encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()
