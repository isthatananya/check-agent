"""Small helpers around Relate stores."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def relate_cli() -> str | None:
    """Path to the relate CLI binary, if installed."""
    found = shutil.which("relate")
    if found:
        return found
    for cand in (
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "relate" / "relate.exe",
        Path.home() / ".local" / "bin" / "relate",
    ):
        if cand.is_file():
            return str(cand)
    return None


def compact(path: Path) -> bool:
    """Rewrite a .rl bundle as a fresh checkpointed snapshot (drops the embedded WAL).

    Uses `relate clone`, which copies the store at its visible LSN. The store
    is ~10-20x smaller afterwards with identical contents. No-op without the CLI.
    """
    cli = relate_cli()
    if not cli:
        return False
    path = Path(path)
    tmp = path.with_suffix(".compact.rl")
    if tmp.exists():
        tmp.unlink()
    r = subprocess.run([cli, "clone", str(path), str(tmp)], capture_output=True, text=True)
    if r.returncode != 0 or not tmp.exists():
        if tmp.exists():
            tmp.unlink()
        return False
    os.replace(tmp, path)
    return True
