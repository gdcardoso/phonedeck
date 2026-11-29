"""Utilidades compartilhadas entre os sistemas."""

from __future__ import annotations

import shutil
import subprocess
import sys

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Windows: não piscar janela de console


def run(cmd: list[str], timeout: float = 5) -> str | None:
    try:
        res = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if res.returncode != 0:
        return None
    return res.stdout.decode("utf-8", "replace")


_nvidia = shutil.which("nvidia-smi")


def nvidia_gpu() -> tuple[float | None, str | None]:
    if not _nvidia:
        return None, None
    out = run([_nvidia, "--query-gpu=utilization.gpu,name", "--format=csv,noheader,nounits"], timeout=3)
    if not out:
        return None, None
    first = out.strip().splitlines()[0]
    util, _, name = first.partition(",")
    try:
        return float(util.strip()), name.strip()
    except ValueError:
        return None, name.strip() or None


def detach_kwargs() -> dict:
    """Abre o app desvinculado do agente (não fecha junto se o agente reiniciar)."""
    if sys.platform == "win32":
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        return {"creationflags": flags, "close_fds": True}
    return {"start_new_session": True}
