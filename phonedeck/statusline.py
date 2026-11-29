"""Status line do Claude Code que captura os limites de uso (janelas de 5h e 7 dias).

O Claude Code entrega à status line um JSON com `rate_limits` (documentado em
https://code.claude.com/docs/en/statusline). Este script:
  1. grava esses números em <pasta da conta>/phonedeck-limits.json, que o PhoneDeck lê;
  2. repassa a mesma entrada para a status line que a pessoa já usava e imprime a saída dela,
     então a barra do Claude Code continua igual.

Ativar/desativar (feito pela tela /setup) troca o `statusLine` do settings.json da conta,
guardando o original em <pasta da conta>/phonedeck-statusline.json.

Este módulo é executado a cada atualização da status line: só usa a biblioteca padrão.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

LIMITS_FILE = "phonedeck-limits.json"
STATE_FILE = "phonedeck-statusline.json"
MARK = "phonedeck.statusline"


# --------------------------------------------------------------------------- utilidades

def _write_json(path: Path, data) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".phonedeck-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def _read_json(path: Path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _shell() -> list[str]:
    """O Claude Code roda status lines num shell bash (no Windows, o Git Bash)."""
    bash = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH") or shutil.which("bash")
    if bash:
        return [bash, "-c"]
    return ["/bin/sh", "-c"] if os.name != "nt" else ["cmd", "/c"]


# --------------------------------------------------------------------------- execução (chamado pelo Claude Code)

def run() -> int:
    raw = sys.stdin.buffer.read()
    config_dir = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser()

    try:
        data = json.loads(raw or b"{}")
        rl = data.get("rate_limits")
        if isinstance(rl, dict) and rl:
            _write_json(config_dir / LIMITS_FILE, {"ts": time.time(), "rate_limits": rl})
    except Exception:
        pass  # nunca atrapalha a status line

    state = _read_json(config_dir / STATE_FILE) or {}
    original = state.get("original") or {}
    cmd = original.get("command") if isinstance(original, dict) else None
    if cmd:
        try:
            res = subprocess.run([*_shell(), cmd], input=raw, capture_output=True, timeout=10)
            sys.stdout.buffer.write(res.stdout)
            sys.stdout.flush()
        except Exception:
            pass
    return 0  # sempre 0: o comando tem "|| original" como plano B, que não deve rodar duas vezes


# --------------------------------------------------------------------------- ativar / desativar

def _tap_command(original_cmd: str | None) -> str:
    py = sys.executable
    cmd = f'"{py}" -m {MARK} 2>/dev/null'
    # Se o Python do PhoneDeck sumir (desinstalado/movido), cai direto na status line original.
    return f"{cmd} || {original_cmd}" if original_cmd else cmd


def is_enabled(config_dir: Path) -> bool:
    settings = _read_json(config_dir / "settings.json") or {}
    sl = settings.get("statusLine")
    return isinstance(sl, dict) and MARK in str(sl.get("command", ""))


def enable(config_dir: Path) -> None:
    settings_path = config_dir / "settings.json"
    settings = _read_json(settings_path)
    if settings is None:
        if settings_path.exists():
            raise ValueError(f"Não consegui ler {settings_path} (JSON inválido).")
        settings = {}
    current = settings.get("statusLine")
    state = _read_json(config_dir / STATE_FILE) or {}
    if isinstance(current, dict) and MARK in str(current.get("command", "")):
        original = state.get("original")  # já ativo: só atualiza o caminho do Python
    else:
        original = current if isinstance(current, dict) else None
        if settings_path.exists():
            shutil.copy2(settings_path, config_dir / "settings.json.phonedeck-bak")
        _write_json(config_dir / STATE_FILE, {"original": original, "enabled_at": time.time()})
    new = dict(original or {})
    new["type"] = "command"
    new["command"] = _tap_command((original or {}).get("command"))
    settings["statusLine"] = new
    _write_json(settings_path, settings)


def disable(config_dir: Path) -> None:
    settings_path = config_dir / "settings.json"
    settings = _read_json(settings_path)
    if settings is None or not is_enabled(config_dir):
        return
    state = _read_json(config_dir / STATE_FILE) or {}
    original = state.get("original")
    if original:
        settings["statusLine"] = original
    else:
        settings.pop("statusLine", None)
    _write_json(settings_path, settings)
    for name in (STATE_FILE, LIMITS_FILE):
        try:
            (config_dir / name).unlink()
        except OSError:
            pass


def read_limits(config_dir: Path) -> dict | None:
    return _read_json(config_dir / LIMITS_FILE)


def _configured_claude_dirs() -> list[Path]:
    from .config import CONFIG_FILE

    cfg = _read_json(CONFIG_FILE) or {}
    return [Path(os.path.expanduser(e["path"])) for e in cfg.get("ai", []) if e.get("type") == "claude"]


if __name__ == "__main__":
    if "--disable-all" in sys.argv:  # usado pelo desinstalador
        for d in _configured_claude_dirs():
            try:
                disable(d)
            except Exception as e:
                print(f"{d}: {e}")
        sys.exit(0)
    sys.exit(run())
