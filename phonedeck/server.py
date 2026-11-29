"""Servidor HTTP/WebSocket: painel do celular (rede local, com token) e tela de configuração (só no próprio computador)."""

from __future__ import annotations

import asyncio
import hmac
import ipaddress
import json
import os
import platform as pyplatform
import shlex
import socket
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path

import psutil
import qrcode
import qrcode.image.svg
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from . import ai as ai_mod
from . import statusline
from .config import GROUPS, get_token, load_config, save_config
from .launcher import Inventory, Launcher, safe_id
from .metrics import Metrics
from .platforms import catalog
from .platforms import current as platform

WEB_DIR = Path(__file__).parent / "web"
LOCAL_CLIENTS = {"127.0.0.1", "::1", "::ffff:127.0.0.1"}
LOCAL_HOSTNAMES = {"127.0.0.1", "localhost", "::1"}
_SKIP_IFACES = ("docker", "br-", "veth", "virbr", "vmnet", "vboxnet", "utun", "awdl", "llw", "bridge", "vethernet", "zt", "tailscale")


# --------------------------------------------------------------------------- rede

def primary_ip() -> str | None:
    """IP usado para sair para a rede (nenhum pacote é enviado; só consulta a rota)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return None


def lan_ips() -> list[str]:
    first = primary_ip()
    ips = [first] if first and not first.startswith("127.") else []
    for name, addrs in psutil.net_if_addrs().items():
        if name.lower().startswith(_SKIP_IFACES):
            continue
        for a in addrs:
            if a.family != socket.AF_INET or a.address in ips:
                continue
            ip = ipaddress.ip_address(a.address)
            if ip.is_loopback or ip.is_link_local or not ip.is_private:
                continue
            ips.append(a.address)
    return ips


def pair_urls(port: int, token: str) -> list[str]:
    return [f"http://{ip}:{port}/#t={token}" for ip in lan_ips()]


def qr_svg(data: str) -> str:
    return qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage, box_size=10).to_string(encoding="unicode")


# --------------------------------------------------------------------------- segurança da tela de configuração

def _hostname(host_header: str) -> str:
    if host_header.startswith("["):
        return host_header[1:host_header.find("]")]
    return host_header.rsplit(":", 1)[0] if host_header.count(":") == 1 else host_header


def is_local(request: Request) -> bool:
    """Pedido feito no próprio computador, por um endereço local (bloqueia DNS rebinding)."""
    if request.client is None or request.client.host not in LOCAL_CLIENTS:
        return False
    return _hostname(request.headers.get("host", "")) in LOCAL_HOSTNAMES


def can_write(request: Request) -> bool:
    """Alterações exigem cabeçalho próprio + origem local: sites de terceiros não conseguem forjar."""
    if not is_local(request) or request.headers.get("x-phonedeck") != "1":
        return False
    origin = request.headers.get("origin")
    if origin:
        host = origin.split("://", 1)[-1]
        return _hostname(host) in LOCAL_HOSTNAMES
    return True


def forbidden() -> Response:
    return JSONResponse({"error": "Disponível apenas no próprio computador."}, status_code=403)


def badge_for(args: list[str]) -> str | None:
    a = " ".join(args).lower()
    if "--incognito" in a or "-inprivate" in a:
        return "anônimo"
    if "--private-window" in a:
        return "privado"
    return None


# --------------------------------------------------------------------------- estado

class Hub:
    def __init__(self, cfg: dict, token: str) -> None:
        self.cfg = cfg
        self.token = token
        self.clients: set[WebSocket] = set()
        self.metrics = Metrics()
        self.inventory = Inventory()
        self.launcher = Launcher(cfg["apps"] or [])
        self.providers = ai_mod.build_providers(cfg["ai"])
        self.history: deque[dict] = deque(maxlen=150)
        self.last_metrics: dict | None = None
        self.last_ai: list[dict] = []
        self.ai_wakeup = asyncio.Event()

    def check(self, token: str | None) -> bool:
        return bool(token) and hmac.compare_digest(token.encode(), self.token.encode())

    def host_info(self) -> dict:
        return {"os": platform.KEY, "label": platform.LABEL, "hostname": socket.gethostname().split(".")[0]}

    async def send_all(self, ws: WebSocket) -> None:
        await ws.send_text(json.dumps({"type": "host", "data": self.host_info()}))
        await ws.send_text(json.dumps({"type": "apps", "data": await asyncio.to_thread(self.launcher.public_list)}))
        await ws.send_text(json.dumps({"type": "history", "data": list(self.history)}))
        if self.last_metrics:
            await ws.send_text(json.dumps({"type": "metrics", "data": self.last_metrics}))
        if self.last_ai:
            await ws.send_text(json.dumps({"type": "ai", "data": self.last_ai}))

    async def broadcast(self, msg: dict) -> None:
        if not self.clients:
            return
        data = json.dumps(msg)
        for ws in list(self.clients):
            try:
                await ws.send_text(data)
            except Exception:
                self.clients.discard(ws)

    async def apply_config(self) -> None:
        """Salva e aplica a configuração na hora (o celular atualiza sozinho)."""
        save_config(self.cfg)
        self.launcher = await asyncio.to_thread(Launcher, self.cfg["apps"] or [])
        self.providers = ai_mod.build_providers(self.cfg["ai"], self.providers)
        await self.broadcast({"type": "apps", "data": await asyncio.to_thread(self.launcher.public_list)})
        self.ai_wakeup.set()

    async def metrics_loop(self) -> None:
        while True:
            try:
                m = await asyncio.to_thread(self.metrics.sample)
                self.last_metrics = m
                self.history.append({
                    "t": m["t"], "cpu": m["cpu"]["total"], "mem": m["mem"]["percent"], "gpu": m["gpu"],
                    "up": m["net"]["up_bps"], "down": m["net"]["down_bps"],
                })
                await self.broadcast({"type": "metrics", "data": m})
            except Exception as e:
                print(f"[metrics] erro: {e}")
            await asyncio.sleep(self.cfg["metrics_interval"])

    def _ai_refresh(self) -> list[dict]:
        providers = list(self.providers.values())
        for p in providers:
            p.refresh()
        out = [p.summary() for p in providers]
        order = {g: i for i, g in enumerate(GROUPS)}
        out.sort(key=lambda s: order.get(s["group"], len(GROUPS)))
        return out

    async def ai_loop(self) -> None:
        while True:
            try:
                self.last_ai = await asyncio.to_thread(self._ai_refresh)
                await self.broadcast({"type": "ai", "data": self.last_ai})
            except Exception as e:
                print(f"[ai] erro: {e}")
            self.ai_wakeup.clear()
            try:
                await asyncio.wait_for(self.ai_wakeup.wait(), timeout=self.cfg["ai_interval"])
            except asyncio.TimeoutError:
                pass


# --------------------------------------------------------------------------- app

def create_app() -> FastAPI:
    cfg = load_config()
    changed = ai_mod.sync_accounts(cfg)
    if cfg["apps"] is None:  # primeira execução: sugere apps comuns que estejam instalados
        cfg["apps"] = catalog.suggest(Inventory().get())
        changed = True
    if changed:
        save_config(cfg)
    for e in cfg["ai"]:  # se o PhoneDeck mudou de pasta, corrige o comando da status line
        d = Path(os.path.expanduser(e["path"]))
        if e["type"] == "claude" and statusline.is_enabled(d):
            try:
                statusline.enable(d)
            except Exception as err:
                print(f"[statusline] {d}: {err}")

    state: dict = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        hub = Hub(cfg, get_token())
        state["hub"] = hub
        tasks = [asyncio.create_task(hub.metrics_loop()), asyncio.create_task(hub.ai_loop())]
        asyncio.get_running_loop().run_in_executor(None, hub.inventory.get)  # aquece a lista de apps
        yield
        for t in tasks:
            t.cancel()

    def H() -> Hub:
        return state["hub"]

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    def asset_version() -> str:
        return str(int(max(f.stat().st_mtime for f in WEB_DIR.iterdir() if f.is_file())))

    def page(name: str) -> HTMLResponse:
        v = asset_version()
        html = (WEB_DIR / name).read_text(encoding="utf-8")
        for asset in ("style.css", "app.js", "setup.css", "setup.js"):
            html = html.replace(f"/static/{asset}", f"/static/{asset}?v={v}")
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})

    # ---------------- painel do celular

    @app.get("/")
    async def index():
        return page("index.html")

    @app.get("/manifest.json")
    async def manifest():
        return FileResponse(WEB_DIR / "manifest.json")

    @app.get("/icons/{app_id}")
    async def icon(app_id: str):
        path = H().launcher.icons.get(app_id)
        if not path or not path.exists():
            return Response(status_code=404)
        return FileResponse(path, headers={"Cache-Control": "max-age=86400"})

    @app.post("/diag")
    async def diag(request: Request):
        if not H().check(request.query_params.get("token")):
            return Response(status_code=401)
        body = (await request.body())[:2000].decode("utf-8", "replace")
        print(f"[diag {request.client.host if request.client else '?'}] {body}")
        return Response(status_code=204)

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket):
        hub = H()
        await ws.accept()
        if not hub.check(ws.query_params.get("token")):
            await ws.close(code=4401)  # o celular entende 4401 como "parear de novo"
            return
        hub.clients.add(ws)
        try:
            await hub.send_all(ws)
            while True:
                raw = await ws.receive_text()
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                if msg.get("type") == "launch" and isinstance(msg.get("id"), str):
                    ok, detail = await asyncio.to_thread(H().launcher.launch, msg["id"])
                    await ws.send_text(json.dumps({"type": "launched", "id": msg["id"], "ok": ok, "detail": detail}))
                elif msg.get("type") == "ping":
                    await ws.send_text('{"type":"pong"}')
        except WebSocketDisconnect:
            pass
        finally:
            hub.clients.discard(ws)

    # ---------------- tela de configuração (só no próprio computador)

    @app.get("/pair")
    async def pair_redirect():
        return RedirectResponse("/setup")

    @app.get("/setup")
    async def setup_page(request: Request):
        if not is_local(request):
            return Response("Abra esta página no próprio computador: http://127.0.0.1:%d/setup" % cfg["port"], status_code=403)
        return page("setup.html")

    @app.get("/api/setup")
    async def api_setup(request: Request):
        if not is_local(request):
            return forbidden()
        hub = H()
        if ai_mod.sync_accounts(hub.cfg):  # pega contas novas (ex.: login feito depois)
            await hub.apply_config()
        ai_list = []
        for e in hub.cfg["ai"]:
            found = Path(os.path.expanduser(e["path"])).is_dir()
            limits_on = None
            if e["type"] == "claude" and found:
                limits_on = statusline.is_enabled(Path(os.path.expanduser(e["path"])))
            ai_list.append({**e, "email": ai_mod.detect_email(e["type"], e["path"]) if found else None,
                            "found": found, "type_label": ai_mod.LABELS.get(e["type"], e["type"]),
                            "limits_on": limits_on})
        apps = await asyncio.to_thread(hub.launcher.public_list)
        for a in apps:
            a["args"] = " ".join(shlex.quote(x) for x in hub.launcher.apps[a["id"]].get("args") or [])
        return {
            "host": {**hub.host_info(), "system": f"{pyplatform.system()} {pyplatform.release()}"},
            "port": hub.cfg["port"],
            "pair": [{"url": u, "ip": u.split("//")[1].split("/")[0], "svg": qr_svg(u)} for u in pair_urls(hub.cfg["port"], hub.token)],
            "groups": GROUPS,
            "ai_types": ai_mod.LABELS,
            "ai": ai_list,
            "apps": apps,
            "phones": len(hub.clients),
        }

    @app.get("/api/status")
    async def api_status(request: Request):
        if not is_local(request):
            return forbidden()
        return {"phones": len(H().clients)}

    @app.get("/api/inventory")
    async def api_inventory(request: Request):
        if not is_local(request):
            return forbidden()
        items = await asyncio.to_thread(H().inventory.get, request.query_params.get("refresh") == "1")
        return [{"key": i["key"], "name": i["name"]} for i in items]

    @app.put("/api/ai")
    async def api_ai_update(request: Request):
        if not can_write(request):
            return forbidden()
        hub = H()
        body = await request.json()
        by_id = {e["id"]: e for e in hub.cfg["ai"]}
        for item in body if isinstance(body, list) else []:
            e = by_id.get(item.get("id"))
            if e is None:
                continue
            if isinstance(item.get("name"), str) and item["name"].strip():
                e["name"] = item["name"].strip()[:40]
            if isinstance(item.get("account"), str):
                e["account"] = item["account"].strip()[:120]
            if item.get("group") in GROUPS:
                e["group"] = item["group"]
            if isinstance(item.get("enabled"), bool):
                e["enabled"] = item["enabled"]
        await hub.apply_config()
        return {"ok": True}

    @app.post("/api/ai")
    async def api_ai_add(request: Request):
        if not can_write(request):
            return forbidden()
        hub = H()
        b = await request.json()
        type_ = b.get("type")
        if type_ not in ai_mod.PROVIDERS:
            return JSONResponse({"error": "Tipo de IA inválido."}, status_code=400)
        raw = (b.get("path") or "").strip()
        if not raw:
            return JSONResponse({"error": "Informe a pasta da conta."}, status_code=400)
        d = Path(os.path.expanduser(raw))
        if not d.is_dir():
            return JSONResponse({"error": f"Pasta não encontrada: {raw}"}, status_code=400)
        path = ai_mod.short_path(d)
        aid = f"{type_}:{path}"
        if any(e["id"] == aid for e in hub.cfg["ai"]):
            return JSONResponse({"error": "Essa conta já está na lista."}, status_code=400)
        email = ai_mod.detect_email(type_, path)
        group = b.get("group") if b.get("group") in GROUPS else ai_mod.suggest_group(b.get("account") or email)
        hub.cfg["ai"].append({
            "id": aid, "type": type_, "path": path,
            "name": (b.get("name") or ai_mod.LABELS[type_]).strip()[:40],
            "account": (b.get("account") or "").strip()[:120],
            "group": group, "enabled": True, "manual": True,
        })
        await hub.apply_config()
        return {"ok": True}

    @app.post("/api/ai/limits")
    async def api_ai_limits(request: Request):
        """Liga/desliga a captura dos limites (5h / 7 dias) via status line numa conta Claude."""
        if not can_write(request):
            return forbidden()
        hub = H()
        b = await request.json()
        e = next((x for x in hub.cfg["ai"] if x["id"] == b.get("id")), None)
        if e is None or e["type"] != "claude":
            return JSONResponse({"error": "Disponível só para contas do Claude."}, status_code=400)
        d = Path(os.path.expanduser(e["path"]))
        try:
            if b.get("enabled"):
                await asyncio.to_thread(statusline.enable, d)
            else:
                await asyncio.to_thread(statusline.disable, d)
        except Exception as err:
            return JSONResponse({"error": str(err)}, status_code=400)
        hub.ai_wakeup.set()
        return {"ok": True, "limits_on": statusline.is_enabled(d)}

    @app.delete("/api/ai")
    async def api_ai_delete(request: Request):
        if not can_write(request):
            return forbidden()
        hub = H()
        aid = request.query_params.get("id")
        before = len(hub.cfg["ai"])
        hub.cfg["ai"] = [e for e in hub.cfg["ai"] if not (e["id"] == aid and e.get("manual"))]
        if len(hub.cfg["ai"]) == before:
            return JSONResponse({"error": "Só contas adicionadas manualmente podem ser removidas; as detectadas podem ser desativadas."}, status_code=400)
        await hub.apply_config()
        return {"ok": True}

    @app.put("/api/apps")
    async def api_apps(request: Request):
        """Recebe a lista final, na ordem: [{id} para existentes ou {key} para novos (da lista de instalados), name, args]."""
        if not can_write(request):
            return forbidden()
        hub = H()
        body = await request.json()
        if not isinstance(body, list):
            return JSONResponse({"error": "Formato inválido."}, status_code=400)
        current = {a["id"]: a for a in hub.cfg["apps"] or []}
        inventory = {i["key"]: i for i in await asyncio.to_thread(hub.inventory.get)}
        new_apps, used = [], set()
        for item in body[:40]:
            name = str(item.get("name") or "").strip()[:30]
            try:
                args = shlex.split(str(item.get("args") or ""), posix=os.name != "nt")[:10]
            except ValueError:
                return JSONResponse({"error": f"Argumentos inválidos em {name or 'app'}."}, status_code=400)
            if item.get("id") in current:
                app_ = dict(current[item["id"]])
            elif item.get("key") in inventory:
                inv = inventory[item["key"]]
                base = safe_id(name or inv["name"])
                app_id, n = base, 2
                while app_id in current or app_id in used:
                    app_id, n = f"{base}-{n}", n + 1
                app_ = {"id": app_id, "name": inv["name"], "target": inv["target"]}
            else:
                continue
            if app_["id"] in used:
                continue
            used.add(app_["id"])
            app_["name"] = name or app_["name"]
            app_["args"] = args
            app_["badge"] = badge_for(args)
            new_apps.append(app_)
        hub.cfg["apps"] = new_apps
        await hub.apply_config()
        return {"ok": True}

    @app.post("/api/token/reset")
    async def api_token_reset(request: Request):
        if not can_write(request):
            return forbidden()
        hub = H()
        hub.token = get_token(reset=True)
        for ws in list(hub.clients):  # derruba os celulares pareados com o código antigo
            try:
                await ws.close(code=4401)
            except Exception:
                pass
            hub.clients.discard(ws)
        return {"ok": True}

    return app
