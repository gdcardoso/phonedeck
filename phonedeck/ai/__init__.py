"""Provedores de IA: registro, descoberta automática de contas e montagem a partir da configuração.

Para adicionar uma IA nova:
  1. crie phonedeck/ai/<tipo>.py com uma classe herdando de Provider;
  2. registre em PROVIDERS e, se der para achar sozinho, em _candidates().
"""

from __future__ import annotations

import os
from pathlib import Path

from .base import Provider
from .claude import ClaudeProvider
from .codex import CodexProvider

PROVIDERS: dict[str, type[Provider]] = {
    "claude": ClaudeProvider,
    "codex": CodexProvider,
}
LABELS = {"claude": "Claude", "codex": "Codex"}

PERSONAL_DOMAINS = {
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "msn.com",
    "icloud.com", "me.com", "mac.com", "yahoo.com", "yahoo.com.br", "proton.me", "protonmail.com",
    "uol.com.br", "bol.com.br", "terra.com.br", "ig.com.br",
}


def short_path(p: Path) -> str:
    """Guarda caminhos dentro da home como ~/..., para o config ser legível."""
    try:
        return "~/" + p.resolve().relative_to(Path.home().resolve()).as_posix()
    except ValueError:
        return str(p)


def _candidates() -> list[tuple[str, Path]]:
    home = Path.home()
    out: list[tuple[str, Path]] = []
    # Claude Code: ~/.claude, contas extras via CLAUDE_CONFIG_DIR (ex.: ~/.claude-pessoal)
    claude_dirs = [home / ".claude", *sorted(home.glob(".claude-*"))]
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        claude_dirs.append(Path(os.environ["CLAUDE_CONFIG_DIR"]).expanduser())
    for d in claude_dirs:
        if d.is_dir() and (d / "projects").is_dir():
            out.append(("claude", d))
    # Codex CLI: ~/.codex ou CODEX_HOME
    codex_dirs = [home / ".codex"]
    if os.environ.get("CODEX_HOME"):
        codex_dirs.append(Path(os.environ["CODEX_HOME"]).expanduser())
    for d in codex_dirs:
        if d.is_dir() and ((d / "sessions").is_dir() or (d / "auth.json").exists()):
            out.append(("codex", d))
    seen, uniq = set(), []
    for t, d in out:
        key = (t, str(d.resolve()))
        if key not in seen:
            seen.add(key)
            uniq.append((t, d))
    return uniq


def detect_email(type_: str, path: str) -> str | None:
    cls = PROVIDERS.get(type_)
    if cls is None:
        return None
    try:
        return cls({"id": "probe", "path": path}).email()
    except Exception:
        return None


def suggest_group(email: str | None) -> str:
    if email and "@" in email:
        return "Pessoal" if email.rsplit("@", 1)[1].lower() in PERSONAL_DOMAINS else "Trabalho"
    return "Pessoal"


def sync_accounts(cfg: dict) -> bool:
    """Acrescenta ao config as contas encontradas no computador. Retorna True se mudou algo."""
    known = {a["id"] for a in cfg["ai"]}
    changed = False
    for type_, d in _candidates():
        path = short_path(d)
        aid = f"{type_}:{path}"
        if aid in known:
            continue
        email = detect_email(type_, path)
        cfg["ai"].append({
            "id": aid, "type": type_, "path": path, "name": LABELS.get(type_, type_),
            "account": "", "group": suggest_group(email), "enabled": True, "manual": False,
        })
        changed = True
    return changed


def build_providers(entries: list[dict], previous: dict[str, Provider] | None = None) -> dict[str, Provider]:
    """Cria os provedores ativos; reaproveita os que já existiam (evita reler todos os logs)."""
    previous = previous or {}
    out: dict[str, Provider] = {}
    for e in entries:
        if not e.get("enabled", True):
            continue
        cls = PROVIDERS.get(e.get("type", ""))
        if cls is None:
            continue
        prov = previous.get(e["id"])
        if prov is None or str(prov.path) != str(Path(os.path.expanduser(e["path"]))):
            prov = cls(e)
        prov.name = e.get("name") or LABELS.get(e["type"], e["type"])
        prov.group = e.get("group") or "Pessoal"
        prov.account = e.get("account") or ""
        out[e["id"]] = prov
    return out
