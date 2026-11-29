"""Linux: apps via arquivos .desktop (inclui Flatpak e Snap), ícones do tema e GPU NVIDIA/AMD."""

from __future__ import annotations

import configparser
import glob
import os
import shlex
import shutil
import subprocess
from pathlib import Path

from .common import detach_kwargs, nvidia_gpu

KEY = "linux"
LABEL = "Linux"

HOME = Path.home()


def _data_dirs() -> list[Path]:
    dirs = [Path(os.environ.get("XDG_DATA_HOME", HOME / ".local" / "share"))]
    dirs += [Path(p) for p in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":") if p]
    dirs += [
        Path("/var/lib/flatpak/exports/share"),
        HOME / ".local/share/flatpak/exports/share",
        Path("/var/lib/snapd/desktop"),
    ]
    out, seen = [], set()
    for d in dirs:
        if str(d) not in seen:
            seen.add(str(d))
            out.append(d)
    return out


def gpu() -> tuple[float | None, str | None]:
    util, name = nvidia_gpu()
    if util is not None:
        return util, name
    for f in sorted(glob.glob("/sys/class/drm/card*/device/gpu_busy_percent")):  # AMD
        try:
            return float(Path(f).read_text().strip()), "AMD"
        except (OSError, ValueError):
            continue
    return None, name


def disk_root() -> str:
    return "/"


def _read_desktop(path: Path) -> dict | None:
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str  # mantém maiúsculas das chaves
    try:
        cp.read(path, encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError, OSError):
        return None
    if "Desktop Entry" not in cp:
        return None
    e = cp["Desktop Entry"]
    if e.get("Type") != "Application" or e.get("NoDisplay", "").lower() == "true" or e.get("Hidden", "").lower() == "true":
        return None
    if not e.get("Exec") or not e.get("Name"):
        return None
    return {"name": e["Name"], "exec": e["Exec"], "icon": e.get("Icon", "")}


def inventory() -> list[dict]:
    items, seen = [], set()
    for d in _data_dirs():
        app_dir = d / "applications"
        if not app_dir.is_dir():
            continue
        for f in sorted(app_dir.rglob("*.desktop")):
            if f.name in seen:  # o primeiro encontrado (usuário) tem prioridade
                continue
            info = _read_desktop(f)
            if not info:
                continue
            seen.add(f.name)
            items.append({"key": str(f), "name": info["name"], "target": {"kind": "desktop", "path": str(f)}})
    return items


def exists(target: dict) -> bool:
    return Path(target.get("path", "")).exists()


def _exec_argv(exec_line: str) -> list[str]:
    # Remove os códigos de campo do padrão freedesktop (%f, %U, %i...)
    parts = shlex.split(exec_line)
    return [p for p in parts if not (len(p) == 2 and p.startswith("%"))]


def launch(target: dict, args: list[str]) -> None:
    info = _read_desktop(Path(target["path"]))
    if not info:
        raise OSError("atalho .desktop inválido")
    argv = _exec_argv(info["exec"]) + list(args)
    if not argv or not shutil.which(argv[0]) and not Path(argv[0]).exists():
        raise OSError(f"comando não encontrado: {argv[0] if argv else '?'}")
    subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **detach_kwargs())


def _find_icon(name: str) -> Path | None:
    if not name:
        return None
    p = Path(name)
    if p.is_absolute():
        return p if p.exists() else None
    roots = [HOME / ".icons"] + [d / "icons" for d in _data_dirs()]
    sizes = ["512x512", "256x256", "192x192", "128x128", "96x96", "64x64", "48x48"]
    themes = ["hicolor", "Adwaita", "breeze", "Papirus"]
    for root in roots:
        for theme in themes:
            for size in sizes:
                f = root / theme / size / "apps" / f"{name}.png"
                if f.exists():
                    return f
            f = root / theme / "scalable" / "apps" / f"{name}.svg"
            if f.exists():
                return f
    for ext in (".png", ".svg", ".xpm"):
        f = Path("/usr/share/pixmaps") / f"{name}{ext}"
        if f.exists() and ext != ".xpm":
            return f
    return None


def extract_icon(target: dict, out_base: Path) -> Path | None:
    info = _read_desktop(Path(target["path"]))
    src = _find_icon(info["icon"]) if info else None
    if not src:
        return None
    out = out_base.with_suffix(src.suffix)
    try:
        shutil.copyfile(src, out)
    except OSError:
        return None
    return out
