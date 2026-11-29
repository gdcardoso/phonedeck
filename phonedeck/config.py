"""Configuração do usuário (JSON editado pela tela /setup) e token de pareamento.

Os arquivos ficam fora do repositório, em uma pasta por usuário:
  macOS / Linux: ~/.config/phonedeck/      (respeita XDG_CONFIG_HOME)
  Windows:       %APPDATA%\\PhoneDeck\\
"""

from __future__ import annotations

import copy
import json
import os
import secrets
import sys
import tempfile
import threading
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent

if sys.platform == "win32":
    DATA_DIR = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "PhoneDeck"
else:
    DATA_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "phonedeck"

CONFIG_FILE = Path(os.environ.get("PHONEDECK_CONFIG", DATA_DIR / "config.json"))
TOKEN_FILE = DATA_DIR / "token"
ICON_DIR = DATA_DIR / "icons"
LOG_FILE = DATA_DIR / "phonedeck.log"

GROUPS = ["Trabalho", "Pessoal"]

DEFAULTS: dict = {
    "version": 1,
    "port": 8765,
    "metrics_interval": 2.0,
    "ai_interval": 15.0,
    "ai": [],     # [{id, type, path, name, account, group, enabled, manual}]
    "apps": None,  # None = ainda não configurado (o agente sugere apps instalados)
}

_lock = threading.Lock()


def ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32":
        os.chmod(DATA_DIR, 0o700)


def load_config() -> dict:
    ensure_data_dir()
    cfg = copy.deepcopy(DEFAULTS)
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, encoding="utf-8") as f:
            cfg.update(json.load(f))
    else:
        legacy = PROJECT_DIR / "config.toml"
        if legacy.exists():
            cfg.update(_migrate_toml(legacy))
            save_config(cfg)
    return cfg


def save_config(cfg: dict) -> None:
    """Grava de forma atômica (arquivo temporário + rename)."""
    ensure_data_dir()
    with _lock:
        fd, tmp = tempfile.mkstemp(dir=DATA_DIR, prefix=".config-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CONFIG_FILE)


def get_token(reset: bool = False) -> str:
    ensure_data_dir()
    if reset or not TOKEN_FILE.exists():
        token = secrets.token_urlsafe(24)
        fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(token)
        return token
    return TOKEN_FILE.read_text().strip()


def _migrate_toml(path: Path) -> dict:
    """Importa o config.toml da primeira versão (só macOS)."""
    import tomllib

    with open(path, "rb") as f:
        old = tomllib.load(f)
    out: dict = {}
    server = old.get("server", {})
    for k in ("port", "metrics_interval", "ai_interval"):
        if k in server:
            out[k] = server[k]

    rules = old.get("accounts", {})

    def group_for(email: str | None, override: str | None) -> str | None:
        if override:
            return override
        if not email:
            return None
        e = email.lower()
        for g, pats in rules.items():
            for p in pats:
                p = p.lower()
                if e == p or (p.startswith("@") and e.endswith(p)):
                    return g
        return None

    from .ai import detect_email

    ais = []
    for a in old.get("ai", []):
        email = detect_email(a["type"], a["path"])
        ais.append({
            "id": f'{a["type"]}:{a["path"]}',
            "type": a["type"],
            "path": a["path"],
            "name": a.get("name", a["type"].title()),
            "account": "",  # vazio = usa o e-mail detectado automaticamente
            "group": group_for(email, a.get("account")) or "Pessoal",
            "enabled": True,
            "manual": False,
        })
    out["ai"] = ais

    apps = []
    for a in old.get("apps", []):
        cmd = a.get("command", [])
        args = cmd[cmd.index("--args") + 1:] if "--args" in cmd else []
        if not a.get("app"):
            continue
        apps.append({
            "id": a["id"],
            "name": a["name"],
            "target": {"kind": "mac-app", "path": a["app"]},
            "args": args,
            "badge": a.get("badge"),
        })
    out["apps"] = apps
    return out
