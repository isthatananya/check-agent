"""Run the SWE-bench harness on Modal with prebuilt eval images.

swebench 5.0.2's Modal runtime still builds each image from `setup_env_script` / `install_repo_script`, which
TestSpec no longer has (marked TODO upstream), so every Modal evaluation fails before it starts. The harness
runs that code inside a Modal function that ships the local swebench source, so a runtime monkeypatch never
reaches it. It also writes files with `sandbox.open`, which Modal 1.x removed, and writes a cgroup file (a pylint tweak)
that Modal sandboxes now refuse; that write becomes best-effort. And it returns a PosixPath, which Windows can't
unpickle; it goes back as a str. This script patches both spots in
the installed copy (work/swe-venv, not part of the repo),
idempotently: `get_instance_image` pulls the task's prebuilt image (`TestSpec.image`, the same image local
Docker evaluation uses) instead of building one. Grading logic, eval script and log parsing are the harness's own.

    python bench/swebench/grade_modal.py <the usual swebench.harness.run_evaluation arguments> --modal true
"""
import runpy
import sys
from pathlib import Path

import importlib.util

# Locate the module without importing it: it must be patched on disk before anything imports it.
REM_FILE = Path(importlib.util.find_spec("swebench").submodule_search_locations[0]) / "harness" / "modal_eval" / \
    "run_evaluation_modal.py"

MARK = "# checkagent: prebuilt image"
NEW = f'''    def get_instance_image(test_spec: TestSpec) -> modal.Image:
        {MARK}
        return modal.Image.from_registry(test_spec.image, add_python="3.11")

    @staticmethod
    def _unused_build_instance_image(test_spec: TestSpec) -> modal.Image:
'''


WRITE_OLD = '        self.sandbox.open(file_path, "w").write(content)\n'
WRITE_NEW = ('        # checkagent: Modal 1.x moved file writes to sandbox.filesystem\n'
             '        if hasattr(self.sandbox, "open"):\n'
             '            self.sandbox.open(file_path, "w").write(content)\n'
             '        else:\n'
             '            self.sandbox.filesystem.write_text(content, file_path)\n')


CG_OLD = '        self.write_file("/sys/fs/cgroup/cpu/cpu.shares", "2048")\n'
CG_NEW = ('        try:  # checkagent: a pylint tweak; Modal sandboxes no longer allow writing cgroup files\n'
          '            self.write_file("/sys/fs/cgroup/cpu/cpu.shares", "2048")\n'
          '        except Exception:\n'
          '            pass\n')


# The remote function returns log_dir as a PosixPath, which can't be unpickled on Windows: send a str back.
LOGDIR_REMOTE = ("            log_dir=log_dir,\n", "            log_dir=str(log_dir),  # checkagent: str crosses OSes\n")
LOGDIR_LOCAL = ("                    log_dir = result.log_dir\n",
                "                    log_dir = Path(result.log_dir)  # checkagent: str crosses OSes\n")


def ensure_patched() -> None:
    f = REM_FILE
    s = f.read_text(encoding="utf-8")
    old = "    def get_instance_image(test_spec: TestSpec) -> modal.Image:\n"
    if MARK not in s:
        assert s.count(old) == 1, "swebench changed; check get_instance_image before patching"
        s = s.replace(old, NEW)
    if "checkagent: Modal 1.x moved file writes" not in s:
        assert s.count(WRITE_OLD) == 1, "swebench changed; check write_file before patching"
        s = s.replace(WRITE_OLD, WRITE_NEW)
    if CG_OLD in s and "checkagent: a pylint tweak" not in s:
        s = s.replace(CG_OLD, CG_NEW)
    if "checkagent: str crosses OSes" not in s:
        assert s.count(LOGDIR_REMOTE[0]) == 3 and s.count(LOGDIR_LOCAL[0]) == 1, "swebench changed; check log_dir"
        s = s.replace(LOGDIR_REMOTE[0], LOGDIR_REMOTE[1]).replace(LOGDIR_LOCAL[0], LOGDIR_LOCAL[1])
    if s != f.read_text(encoding="utf-8"):
        f.write_text(s, encoding="utf-8")
        print(f"patched {f}", flush=True)


if __name__ == "__main__":
    ensure_patched()
    sys.argv[0] = "run_evaluation"
    runpy.run_module("swebench.harness.run_evaluation", run_name="__main__", alter_sys=True)
