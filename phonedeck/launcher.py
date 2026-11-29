"""Abre os apps configurados. O celular só envia o id; o alvo e os argumentos ficam no config local."""

from __future__ import annotations

import re
import threading
import time
from pathlib import Path

from .config import ICON_DIR
from .platforms import current as platform


def safe_id(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", s).strip("-").lower() or "app"


class Inventory:
    """Lista de apps instalados (cacheada: no Windows a consulta leva alguns segundos)."""

    def __init__(self, ttl: float = 300) -> None:
        self.ttl = ttl
        self._items: list[dict] | None = None
        self._ts = 0.0
        self._lock = threading.Lock()

    def get(self, refresh: bool = False) -> list[dict]:
        with self._lock:
            if refresh or self._items is None or time.time() - self._ts > self.ttl:
                try:
                    self._items = platform.inventory()
                except Exception as e:  # nunca derruba o agente por causa da listagem
                    print(f"[inventory] erro: {e}")
                    self._items = self._items or []
                self._ts = time.time()
            return self._items


class Launcher:
    def __init__(self, apps: list[dict]) -> None:
        self.apps = {a["id"]: a for a in apps}
        self.order = [a["id"] for a in apps]
        ICON_DIR.mkdir(parents=True, exist_ok=True)
        self.icons: dict[str, Path | None] = {}
        for app_id in self.order:
            self.icons[app_id] = self._icon(self.apps[app_id])

    def _icon(self, app: dict) -> Path | None:
        target = app.get("target") or {}
        if not platform.exists(target):
            return None
        try:
            return platform.extract_icon(target, ICON_DIR / safe_id(app["id"]))
        except Exception:
            return None

    def installed(self, app_id: str) -> bool:
        return platform.exists(self.apps[app_id].get("target") or {})

    def public_list(self) -> list[dict]:
        out = []
        for app_id in self.order:
            a = self.apps[app_id]
            ok = self.installed(app_id)
            if ok and not self.icons.get(app_id):
                self.icons[app_id] = self._icon(a)
            out.append({
                "id": app_id,
                "name": a["name"],
                "badge": a.get("badge"),
                "installed": ok,
                "icon": f"/icons/{app_id}?v={int(self.icons[app_id].stat().st_mtime)}" if self.icons.get(app_id) else None,
            })
        return out

    def launch(self, app_id: str) -> tuple[bool, str]:
        app = self.apps.get(app_id)
        if app is None:
            return False, "app desconhecido"
        if not self.installed(app_id):
            return False, f"{app['name']} não está instalado"
        try:
            platform.launch(app["target"], list(app.get("args") or []))
        except Exception as e:
            return False, str(e)
        return True, app["name"]
