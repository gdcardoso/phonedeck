"""Claude Code: lê <path>/projects/**/*.jsonl (campo message.usage das respostas)."""

from __future__ import annotations

import json
import time
from pathlib import Path

from .base import KEEP_DAYS, Provider, UsageEvent, parse_ts, recent_files


class ClaudeProvider(Provider):
    type = "claude"

    def __init__(self, cfg: dict) -> None:
        super().__init__(cfg)
        self.seen: dict[str, float] = {}  # id da mensagem -> ts (a mesma resposta aparece em várias linhas)
        self.sessions_active = 0

    def collect(self) -> None:
        files = recent_files(self.path / "projects")
        now = time.time()
        self.sessions_active = sum(1 for f in files if now - f.stat().st_mtime < 300 and "subagents" not in f.parts)
        for f in files:
            for rec in self.tail.read_new(f, must_contain=(b'"usage"',)):
                msg = rec.get("message")
                if not isinstance(msg, dict) or not isinstance(msg.get("usage"), dict):
                    continue
                key = f"{msg.get('id')}:{rec.get('requestId')}"
                if key in self.seen:
                    continue
                ts = parse_ts(rec.get("timestamp"))
                if ts is None:
                    continue
                self.seen[key] = ts
                u = msg["usage"]
                self.events.append(UsageEvent(
                    ts=ts,
                    model=msg.get("model") or "?",
                    input=u.get("input_tokens") or 0,
                    output=u.get("output_tokens") or 0,
                    cache_read=u.get("cache_read_input_tokens") or 0,
                    cache_write=u.get("cache_creation_input_tokens") or 0,
                ))
        self.events.sort(key=lambda e: e.ts)
        cutoff = now - KEEP_DAYS * 86400
        if len(self.seen) > 50_000:
            self.seen = {k: v for k, v in self.seen.items() if v >= cutoff}

    def email(self) -> str | None:
        # Com CLAUDE_CONFIG_DIR o arquivo fica em <dir>/.claude.json; no padrão (~/.claude) fica em ~/.claude.json.
        candidates = [self.path / ".claude.json"]
        if self.path.resolve() == (Path.home() / ".claude").resolve():
            candidates.append(Path.home() / ".claude.json")
        for f in candidates:
            if f.exists():
                with open(f) as fh:
                    acct = json.load(fh).get("oauthAccount") or {}
                if acct.get("emailAddress"):
                    return acct["emailAddress"]
        return None

    def extra(self) -> dict:
        return {"sessions_active": self.sessions_active}
