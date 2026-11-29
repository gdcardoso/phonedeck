"""Coleta de métricas do computador (CPU, RAM, GPU, disco, rede, bateria, processos). Funciona em macOS, Windows e Linux."""

from __future__ import annotations

import sys
import time
from collections import defaultdict

import psutil

from .platforms import current as platform


class Metrics:
    def __init__(self) -> None:
        psutil.cpu_percent(percpu=True)
        self._t = time.monotonic()
        self._net = psutil.net_io_counters()
        self._disk = psutil.disk_io_counters()
        self._boot = psutil.boot_time()
        list(psutil.process_iter(["cpu_percent"]))  # inicializa a medição por processo

    def _top_processes(self, limit: int = 7) -> list[dict]:
        cpu: dict[str, float] = defaultdict(float)
        mem: dict[str, int] = defaultdict(int)
        for p in psutil.process_iter(["name", "cpu_percent", "memory_info"]):
            info = p.info
            name = info.get("name") or "?"
            if sys.platform == "win32" and name.lower().endswith(".exe"):
                name = name[:-4]
            cpu[name] += info.get("cpu_percent") or 0.0
            mi = info.get("memory_info")
            if mi is not None:
                mem[name] += mi.rss
        top = sorted(cpu, key=cpu.get, reverse=True)[:limit]
        return [{"name": n, "cpu": round(cpu[n], 1), "mem": mem[n]} for n in top]

    def sample(self) -> dict:
        now = time.monotonic()
        dt = max(now - self._t, 1e-3)
        self._t = now

        cores = psutil.cpu_percent(percpu=True)
        vm = psutil.virtual_memory()
        sw = psutil.swap_memory()
        du = psutil.disk_usage(platform.disk_root())

        net = psutil.net_io_counters()
        up = (net.bytes_sent - self._net.bytes_sent) / dt
        down = (net.bytes_recv - self._net.bytes_recv) / dt
        self._net = net

        disk = psutil.disk_io_counters()
        rd = wr = 0.0
        if disk and self._disk:
            rd = (disk.read_bytes - self._disk.read_bytes) / dt
            wr = (disk.write_bytes - self._disk.write_bytes) / dt
        self._disk = disk

        try:
            bat = psutil.sensors_battery()
        except Exception:
            bat = None
        battery = None
        if bat is not None:
            secs = bat.secsleft if bat.secsleft not in (psutil.POWER_TIME_UNLIMITED, psutil.POWER_TIME_UNKNOWN) else None
            battery = {"percent": round(bat.percent), "plugged": bool(bat.power_plugged), "secs_left": secs}

        gpu, gpu_name = platform.gpu()
        return {
            "t": time.time(),
            "cpu": {"total": round(sum(cores) / len(cores), 1), "cores": [round(c) for c in cores]},
            "mem": {"percent": vm.percent, "used": vm.total - vm.available, "total": vm.total, "swap_used": sw.used},
            "gpu": gpu,
            "gpu_name": gpu_name,
            "disk": {"percent": du.percent, "used": du.used, "total": du.total, "read_bps": max(rd, 0), "write_bps": max(wr, 0)},
            "net": {"up_bps": max(up, 0), "down_bps": max(down, 0)},
            "battery": battery,
            "load": [round(x, 2) for x in psutil.getloadavg()],
            "uptime": time.time() - self._boot,
            "procs": self._top_processes(),
        }
