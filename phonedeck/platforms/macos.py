"""macOS: apps .app, ícones .icns (sips) e GPU via ioreg."""

from __future__ import annotations

import plistlib
import re
import subprocess
from pathlib import Path

from .common import detach_kwargs, run

KEY = "macos"
LABEL = "Mac"

_GPU_RE = re.compile(r'"Device Utilization %"=(\d+)')
_APP_DIRS = [
    Path("/Applications"), Path("/Applications/Utilities"),
    Path("/System/Applications"), Path("/System/Applications/Utilities"),
    Path.home() / "Applications",
]


def gpu() -> tuple[float | None, str | None]:
    out = run(["ioreg", "-r", "-d", "1", "-c", "IOAccelerator"], timeout=2)
    m = _GPU_RE.search(out or "")
    return (float(m.group(1)) if m else None), "Apple Silicon"


def disk_root() -> str:
    return "/"


def inventory() -> list[dict]:
    items, seen = [], set()
    for d in _APP_DIRS:
        if not d.is_dir():
            continue
        for app in sorted(d.glob("*.app")):
            name = app.stem
            if name in seen:
                continue
            seen.add(name)
            items.append({"key": str(app), "name": name, "target": {"kind": "mac-app", "path": str(app)}})
    return items


def exists(target: dict) -> bool:
    return Path(target.get("path", "")).exists()


def launch(target: dict, args: list[str]) -> None:
    path = target["path"]
    cmd = ["open", "-na", path, "--args", *args] if args else ["open", "-a", path]
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **detach_kwargs())


def extract_icon(target: dict, out_base: Path) -> Path | None:
    bundle = Path(target["path"])
    out = out_base.with_suffix(".png")
    if out.exists() and out.stat().st_mtime >= bundle.stat().st_mtime:
        return out
    try:
        with open(bundle / "Contents" / "Info.plist", "rb") as f:
            info = plistlib.load(f)
    except (OSError, plistlib.InvalidFileException):
        return None
    name = info.get("CFBundleIconFile") or info.get("CFBundleIconName")
    if not name:
        return None
    if not name.endswith(".icns"):
        name += ".icns"
    src = bundle / "Contents" / "Resources" / name
    if not src.exists():
        return None
    if run(["sips", "-s", "format", "png", "-Z", "256", str(src), "--out", str(out)], timeout=10) is None:
        return None
    return out if out.exists() else None
