"""Codex CLI: lê <path>/sessions/**/*.jsonl (eventos token_count e limites de uso)."""

from __future__ import annotations

import base64
import json
import time

from .base import Provider, UsageEvent, parse_ts, recent_files


class CodexProvider(Provider):
    type = "codex"

    def __init__(self, cfg: dict) -> None:
        super().__init__(cfg)
        self.prev_total: dict[str, dict] = {}  # arquivo -> último total_token_usage
        self.model: dict[str, str] = {}        # arquivo -> modelo atual
        self.rate_limits: dict | None = None
        self.rate_limits_ts = 0.0
        self.sessions_active = 0

    def collect(self) -> None:
        files = recent_files(self.path / "sessions")
        now = time.time()
        self.sessions_active = sum(1 for f in files if now - f.stat().st_mtime < 300)
        for f in files:
            key = str(f)
            for rec in self.tail.read_new(f, must_contain=(b"token_count", b"turn_context")):
                payload = rec.get("payload") or {}
                if rec.get("type") == "turn_context":
                    if payload.get("model"):
                        self.model[key] = payload["model"]
                    continue
                if payload.get("type") != "token_count":
                    continue
                ts = parse_ts(rec.get("timestamp"))
                if ts is None:
                    continue
                rl = payload.get("rate_limits")
                if isinstance(rl, dict) and ts >= self.rate_limits_ts:
                    self.rate_limits, self.rate_limits_ts = rl, ts
                info = payload.get("info") or {}
                total = info.get("total_token_usage")
                if not isinstance(total, dict):
                    continue
                prev = self.prev_total.get(key, {})
                d = {k: (total.get(k) or 0) - (prev.get(k) or 0) for k in ("input_tokens", "cached_input_tokens", "output_tokens")}
                self.prev_total[key] = total
                if all(v <= 0 for v in d.values()):
                    continue  # evento repetido (só atualização de limites)
                cached = max(d["cached_input_tokens"], 0)
                self.events.append(UsageEvent(
                    ts=ts,
                    model=self.model.get(key, "?"),
                    input=max(d["input_tokens"] - cached, 0),
                    output=max(d["output_tokens"], 0),
                    cache_read=cached,
                ))
        self.events.sort(key=lambda e: e.ts)

    def email(self) -> str | None:
        # Login via ChatGPT: o e-mail está no id_token (JWT) do auth.json. Só decodifica, não valida nem envia.
        f = self.path / "auth.json"
        if not f.exists():
            return None
        with open(f) as fh:
            token = ((json.load(fh).get("tokens") or {}).get("id_token")) or ""
        parts = token.split(".")
        if len(parts) < 2:
            return None
        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        return json.loads(base64.urlsafe_b64decode(payload)).get("email")

    def extra(self) -> dict:
        limits = []
        rl = self.rate_limits or {}
        for key, label in (("primary", "5h"), ("secondary", "semana")):
            w = rl.get(key)
            if isinstance(w, dict) and w.get("used_percent") is not None:
                mins = w.get("window_minutes")
                if mins == 300:
                    label = "5h"
                elif mins == 10080:
                    label = "semana"
                limits.append({"label": label, "percent": w["used_percent"], "resets_at": w.get("resets_at")})
        return {
            "sessions_active": self.sessions_active,
            "limits": limits,
            "limits_ts": self.rate_limits_ts or None,
            "limits_enabled": True,
        }
