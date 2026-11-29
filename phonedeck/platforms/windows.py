"""Windows: apps do Menu Iniciar (atalhos .lnk e apps da Store), ícones via PowerShell e GPU NVIDIA."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from .common import detach_kwargs, nvidia_gpu, run

KEY = "windows"
LABEL = "Windows"

_SKIP_WORDS = ("uninstall", "desinstalar", "readme", "leia-me", "help", "ajuda", "website", "documentation")

# Lista atalhos do Menu Iniciar (com o .exe de destino) e os apps da Store (Get-StartApps).
_INVENTORY_PS = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$ErrorActionPreference = 'SilentlyContinue'
$sh = New-Object -ComObject WScript.Shell
$out = New-Object System.Collections.ArrayList
$dirs = @("$env:ProgramData\Microsoft\Windows\Start Menu\Programs", "$env:APPDATA\Microsoft\Windows\Start Menu\Programs")
foreach ($d in $dirs) {
  Get-ChildItem -LiteralPath $d -Recurse -Filter *.lnk | ForEach-Object {
    $l = $sh.CreateShortcut($_.FullName)
    if ($l.TargetPath -and $l.TargetPath.ToLower().EndsWith('.exe')) {
      [void]$out.Add([pscustomobject]@{ kind = 'lnk'; name = $_.BaseName; lnk = $_.FullName; exe = $l.TargetPath })
    }
  }
}
Get-StartApps | ForEach-Object { [void]$out.Add([pscustomobject]@{ kind = 'appid'; name = $_.Name; appid = $_.AppID }) }
$out | ConvertTo-Json -Compress
"""

_ICON_PS = r"""
Add-Type -AssemblyName System.Drawing
$i = [System.Drawing.Icon]::ExtractAssociatedIcon('{src}')
$i.ToBitmap().Save('{out}', [System.Drawing.Imaging.ImageFormat]::Png)
"""


def _ps(script: str, timeout: float = 30) -> str | None:
    return run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script], timeout=timeout)


def _ps_quote(s: str) -> str:
    return s.replace("'", "''")


def gpu() -> tuple[float | None, str | None]:
    return nvidia_gpu()


def disk_root() -> str:
    return os.environ.get("SystemDrive", "C:") + "\\"


def inventory() -> list[dict]:
    raw = _ps(_INVENTORY_PS, timeout=60)
    if not raw or not raw.strip():
        return []
    try:
        data = json.loads(raw)
    except ValueError:
        return []
    if isinstance(data, dict):
        data = [data]
    items, names = [], set()
    for e in data:  # atalhos primeiro: têm .exe (ícone e argumentos funcionam)
        if e.get("kind") != "lnk":
            continue
        name = e.get("name") or ""
        if not name or name.lower() in names or any(w in name.lower() for w in _SKIP_WORDS):
            continue
        names.add(name.lower())
        items.append({"key": e["lnk"], "name": name, "target": {"kind": "win-lnk", "lnk": e["lnk"], "exe": e.get("exe", "")}})
    for e in data:  # apps da Store que não têm atalho
        if e.get("kind") != "appid":
            continue
        name = e.get("name") or ""
        if not name or name.lower() in names or any(w in name.lower() for w in _SKIP_WORDS):
            continue
        names.add(name.lower())
        items.append({"key": "appid:" + e["appid"], "name": name, "target": {"kind": "win-appid", "appid": e["appid"]}})
    items.sort(key=lambda i: i["name"].lower())
    return items


def exists(target: dict) -> bool:
    if target.get("kind") == "win-lnk":
        return Path(target.get("lnk", "")).exists() or Path(target.get("exe", "")).exists()
    return bool(target.get("appid"))


def launch(target: dict, args: list[str]) -> None:
    kind = target.get("kind")
    if kind == "win-lnk":
        exe = target.get("exe", "")
        if args and exe and Path(exe).exists():
            subprocess.Popen([exe, *args], **detach_kwargs())
        else:
            os.startfile(target["lnk"])  # type: ignore[attr-defined]
    elif kind == "win-appid":
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + target["appid"]], **detach_kwargs())
    else:
        raise OSError("tipo de app desconhecido")


def extract_icon(target: dict, out_base: Path) -> Path | None:
    if target.get("kind") != "win-lnk":
        return None  # apps da Store: o painel mostra a inicial do nome
    src = target.get("exe") or target.get("lnk")
    if not src or not Path(src).exists():
        return None
    out = out_base.with_suffix(".png")
    if out.exists():
        return out
    _ps(_ICON_PS.replace("{src}", _ps_quote(src)).replace("{out}", _ps_quote(str(out))), timeout=15)
    return out if out.exists() else None
