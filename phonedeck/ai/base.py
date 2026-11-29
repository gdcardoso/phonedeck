"""Base dos leitores de consumo de IA.

Cada provedor lê arquivos locais de forma incremental (só as linhas novas),
gera UsageEvent e herda a agregação (hoje, janela de 5h, últimos 7 dias...).
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator

KEEP_DAYS = 8
ACTIVE_SECONDS = 5 * 60


@dataclass(slots=True)
class UsageEvent:
    ts: float
    model: str
    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0

    @property
    def total(self) -> int:
        return self.input + self.output + self.cache_read + self.cache_write


class JsonlTail:
    """Lê arquivos .jsonl incrementalmente, guardando o offset de cada um."""

    def __init__(self) -> None:
        self.offsets: dict[str, int] = {}

    CHUNK = 1 << 20  # lê em blocos de 1 MB: os logs podem ter centenas de MB

    def read_new(self, path: Path, must_contain: tuple[bytes, ...] = ()) -> Iterator[dict]:
        key = str(path)
        try:
            size = os.stat(key).st_size
        except FileNotFoundError:
            self.offsets.pop(key, None)
            return
        off = self.offsets.get(key, 0)
        if size < off:  # arquivo truncado/reescrito
            off = 0
        if size == off:
            return
        with open(key, "rb") as f:
            f.seek(off)
            pos, buf = off, b""
            while pos < size:
                chunk = f.read(min(self.CHUNK, size - pos))
                if not chunk:
                    break
                pos += len(chunk)
                buf += chunk
                end = buf.rfind(b"\n")
                if end == -1:
                    continue  # linha maior que o bloco: continua juntando
                lines, buf = buf[:end], buf[end + 1:]
                self.offsets[key] = pos - len(buf)
                for line in lines.split(b"\n"):
                    if must_contain and not any(s in line for s in must_contain):
                        continue
                    try:
                        yield json.loads(line)
                    except ValueError:
                        continue


def parse_ts(value) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def recent_files(root: Path, pattern: str = "*.jsonl") -> list[Path]:
    if not root.exists():
        return []
    cutoff = time.time() - KEEP_DAYS * 86400
    out = []
    for p in root.rglob(pattern):
        try:
            if p.stat().st_mtime >= cutoff:
                out.append(p)
        except OSError:
            continue
    return out


class Provider:
    type = "base"

    def __init__(self, cfg: dict) -> None:
        self.id = cfg["id"]
        self.name = cfg.get("name", self.id)
        self.path = Path(os.path.expanduser(cfg["path"]))
        self.events: list[UsageEvent] = []
        self.tail = JsonlTail()
        self.error: str | None = None
        self.group: str = cfg.get("group") or "Pessoal"
        self.account: str = cfg.get("account") or ""  # conta digitada pelo usuário (opcional)

    # Subclasses podem devolver o e-mail da conta logada (lido de arquivos locais).
    def email(self) -> str | None:
        return None

    # Subclasses implementam: lê o que há de novo e chama self.events.append(...)
    def collect(self) -> None:
        raise NotImplementedError

    def extra(self) -> dict:
        return {}

    def refresh(self) -> None:
        try:
            self.collect()
            self.error = None
        except Exception as e:  # um provedor com problema não derruba os outros
            self.error = f"{type(e).__name__}: {e}"
        cutoff = time.time() - KEEP_DAYS * 86400
        if self.events and self.events[0].ts < cutoff:
            self.events = [e for e in self.events if e.ts >= cutoff]

    def summary(self) -> dict:
        now = time.time()
        today0 = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        today_ts = today0.timestamp()
        day_starts = [(today0 - timedelta(days=i)).timestamp() for i in range(6, -1, -1)]

        today = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "total": 0, "requests": 0}
        window5h = 0
        days = [0] * 7
        hours = [0] * 24
        models: dict[str, int] = {}
        last_ts = 0.0

        for e in self.events:
            last_ts = max(last_ts, e.ts)
            if e.ts >= now - 5 * 3600:
                window5h += e.total
            for i in range(6, -1, -1):
                if e.ts >= day_starts[i]:
                    days[i] += e.total
                    break
            if e.ts >= today_ts:
                today["input"] += e.input
                today["output"] += e.output
                today["cache_read"] += e.cache_read
                today["cache_write"] += e.cache_write
                today["total"] += e.total
                today["requests"] += 1
                hours[datetime.fromtimestamp(e.ts).hour] += e.total
                models[e.model] = models.get(e.model, 0) + e.total

        try:
            email = self.email()
        except Exception:
            email = None
        return {
            "id": self.id,
            "email": email,
            "account": self.account or email or "",
            "group": self.group,
            "type": self.type,
            "name": self.name,
            "today": today,
            "window5h": window5h,
            "days": days,
            "day_labels": [datetime.fromtimestamp(t).strftime("%a")[:3] for t in day_starts],
            "hours": hours,
            "models": sorted(models.items(), key=lambda kv: kv[1], reverse=True)[:4],
            "last_ts": last_ts or None,
            "active": bool(last_ts and now - last_ts < ACTIVE_SECONDS),
            "error": self.error,
            "available": self.path.exists(),
            **self.extra(),
        }
