"use strict";

/* ---------- Token (vem do QR code: http://IP:PORTA/#t=TOKEN) ---------- */
const store = {
  get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} },
  del(k) { try { localStorage.removeItem(k); } catch (e) {} },
};
(function readTokenFromHash() {
  const m = location.hash.match(/t=([\w-]+)/);
  if (m) { store.set("pd_token", m[1]); history.replaceState(null, "", location.pathname + location.search); }
})();

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));

/* ---------- Formatação ---------- */
const fmtBytes = (n) => {
  if (n == null) return "--";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return (n >= 100 || i === 0 ? n.toFixed(0) : n.toFixed(1)) + " " + u[i];
};
const fmtRate = (n) => fmtBytes(n) + "/s";
const fmtTok = (n) => {
  if (!n) return "0";
  if (n >= 1e9) return (n / 1e9).toFixed(2) + "B";
  if (n >= 1e6) return (n / 1e6).toFixed(n >= 1e8 ? 0 : 1) + "M";
  if (n >= 1e3) return (n / 1e3).toFixed(n >= 1e5 ? 0 : 1) + "k";
  return String(n);
};
const fmtDur = (s) => {
  if (s == null) return "--";
  s = Math.max(0, Math.round(s));
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  if (d) return `${d}d ${h}h`;
  if (h) return `${h}h ${m}min`;
  return `${m}min`;
};
/* Tempo curto até renovar: "2h10", "45min", "3d4h" */
const fmtShort = (s) => {
  s = Math.max(0, Math.round(s));
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  if (d) return `${d}d${h ? h + "h" : ""}`;
  if (h) return `${h}h${String(m).padStart(2, "0")}`;
  return `${m}min`;
};
const fmtAgo = (ts) => (ts ? fmtDur(Date.now() / 1000 - ts) + " atrás" : "nunca");
const DAYS = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];

/* ---------- Abas e relógio ---------- */
function showTab(name) {
  $$(".tab[data-tab]").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $$(".view").forEach((v) => v.classList.toggle("active", v.id === "view-" + name));
  store.set("pd_tab", name);
  if (name === "sys") drawAll();
  if (name === "apps") fitApps();
}
$$(".tab[data-tab]").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));

function tickClock() {
  const d = new Date();
  $("#clock").textContent = String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
}
setInterval(tickClock, 5000); tickClock();

/* ---------- Sempre em paisagem ----------
 * 1) Em tela cheia, pede ao Chrome para travar em paisagem.
 * 2) Se a tela continuar em retrato (rotação travada, celular apoiado na mesa),
 *    gira o layout 90° via CSS. Tocar no relógio inverte o lado (180°).
 */
let flipped = store.get("pd_flip") === "1";

function layout() {
  const vw = window.innerWidth, vh = window.innerHeight;
  const portrait = vh > vw;
  const W = portrait ? vh : vw, H = portrait ? vw : vh; // área útil já em paisagem
  const b = document.body;
  b.classList.toggle("rot-cw", portrait && !flipped);
  b.classList.toggle("rot-ccw", portrait && flipped);
  b.style.width = W + "px";
  b.style.height = H + "px";
  document.documentElement.style.fontSize = Math.max(8, Math.min(26, W * 0.0165, H * 0.036)) + "px";
  if (typeof fitApps === "function") { fitApps(); drawAll(); }
}
window.addEventListener("resize", () => requestAnimationFrame(layout));
window.addEventListener("orientationchange", () => setTimeout(layout, 250));

function lockLandscape() {
  const o = screen.orientation;
  if (!o || !o.lock) return;
  o.lock(flipped ? "landscape-secondary" : "landscape-primary").catch(() => {});
}

/* Diagnóstico: manda eventos para o log do Mac (~/Library/Logs/phonedeck.log). */
function report(data) {
  const token = store.get("pd_token");
  if (!token) return;
  const body = JSON.stringify(Object.assign({ w: innerWidth, h: innerHeight, fs: isFs() }, data));
  try {
    if (navigator.sendBeacon) navigator.sendBeacon("/diag?token=" + encodeURIComponent(token), body);
  } catch (e) {}
}
window.addEventListener("error", (e) => report({ ev: "js-error", err: String(e.message), line: e.lineno }));

function isFs() { return !!(document.fullscreenElement || document.webkitFullscreenElement); }

/* Tela cheia: o navegador exige um toque do usuário. */
function enterFs(explicit) {
  if (isFs()) return;
  const el = document.documentElement;
  const req = el.requestFullscreen || el.webkitRequestFullscreen;
  if (!req) {
    report({ ev: "fs-unsupported" });
    if (explicit) toast("Este navegador não permite tela cheia. Abra no Google Chrome.");
    return;
  }
  let r;
  try { r = req.call(el, { navigationUI: "hide" }); } catch (e) { r = Promise.reject(e); }
  Promise.resolve(r).then(() => { report({ ev: "fs-ok" }); lockLandscape(); }).catch((e) => {
    report({ ev: "fs-error", err: String(e && e.message || e) });
    if (explicit) toast("Tela cheia bloqueada: " + (e && e.message || e));
  });
}
document.addEventListener("click", (e) => {
  if (!e.target.closest("#fs-btn")) enterFs(false);
}, { passive: true });
const fsBtn = $("#fs-btn");
if (fsBtn) fsBtn.addEventListener("click", () => enterFs(true));

function syncFs() { document.body.classList.toggle("is-fs", isFs()); }
["fullscreenchange", "webkitfullscreenchange"].forEach((ev) =>
  document.addEventListener(ev, () => { syncFs(); setTimeout(layout, 200); }));
syncFs();

$("#clock").addEventListener("click", () => {
  flipped = !flipped;
  store.set("pd_flip", flipped ? "1" : "0");
  if (isFs()) lockLandscape();
  layout();
});

/* ---------- Toast ---------- */
let toastTimer;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg; t.classList.add("show");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove("show"), 1800);
}

/* ---------- Gráficos (canvas, sem bibliotecas) ---------- */
const hist = { cpu: [], mem: [], gpu: [], up: [], down: [] };
const MAXPTS = 150;
function pushHist(p) {
  for (const k of Object.keys(hist)) {
    hist[k].push(p[k] == null ? null : p[k]);
    if (hist[k].length > MAXPTS) hist[k].shift();
  }
}
function css(v) { return getComputedStyle(document.documentElement).getPropertyValue(v).trim(); }

function spark(canvas, series, opts) {
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return;
  if (canvas.width !== w * dpr || canvas.height !== h * dpr) { canvas.width = w * dpr; canvas.height = h * dpr; }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  let max = opts.max;
  if (max == null) {
    max = 1;
    series.forEach((s) => s.data.forEach((v) => { if (v != null && v > max) max = v; }));
    max *= 1.15;
  }
  const step = w / (MAXPTS - 1);
  series.forEach((s) => {
    const data = s.data, off = MAXPTS - data.length;
    ctx.beginPath();
    let started = false, lastX = 0;
    data.forEach((v, i) => {
      if (v == null) return;
      const x = (off + i) * step, y = h - 2 - (v / max) * (h - 4);
      if (!started) { ctx.moveTo(x, y); started = true; } else ctx.lineTo(x, y);
      lastX = x;
    });
    if (!started) return;
    ctx.strokeStyle = s.color; ctx.lineWidth = 1.6; ctx.lineJoin = "round"; ctx.stroke();
    if (s.fill) {
      ctx.lineTo(lastX, h); ctx.lineTo(off * step, h); ctx.closePath();
      const g = ctx.createLinearGradient(0, 0, 0, h);
      g.addColorStop(0, s.color + "55"); g.addColorStop(1, s.color + "00");
      ctx.fillStyle = g; ctx.fill();
    }
  });
}
function drawAll() {
  if (!$("#view-sys").classList.contains("active")) return;
  spark($("#m-cpu canvas"), [{ data: hist.cpu, color: css("--cpu"), fill: true }], { max: 100 });
  spark($("#m-mem canvas"), [{ data: hist.mem, color: css("--mem"), fill: true }], { max: 100 });
  spark($("#m-gpu canvas"), [{ data: hist.gpu, color: css("--gpu"), fill: true }], { max: 100 });
  spark($("#m-net canvas"), [
    { data: hist.down, color: css("--down"), fill: true },
    { data: hist.up, color: css("--up") },
  ], {});
}

/* ---------- Render: Sistema ---------- */
const level = (p) => (p >= 90 ? css("--crit") : p >= 75 ? css("--warn") : null);

function renderMetrics(m) {
  $("#m-cpu b").textContent = Math.round(m.cpu.total);
  const cores = $("#m-cpu .cores");
  if (cores.children.length !== m.cpu.cores.length) cores.innerHTML = m.cpu.cores.map(() => "<i></i>").join("");
  m.cpu.cores.forEach((c, i) => { cores.children[i].style.height = Math.max(c, 4) + "%"; });

  $("#m-mem b").textContent = Math.round(m.mem.percent);
  $("#m-mem .sub").textContent = `${fmtBytes(m.mem.used)} / ${fmtBytes(m.mem.total)}` + (m.mem.swap_used > 0 ? ` · swap ${fmtBytes(m.mem.swap_used)}` : "");

  $("#m-gpu b").textContent = m.gpu == null ? "--" : Math.round(m.gpu);
  $("#m-gpu .sub").textContent = m.gpu == null ? (m.gpu_name ? m.gpu_name + " · sem leitura" : "Não disponível") : (m.gpu_name || "");

  const nb = $$("#m-net .net b");
  nb[0].textContent = fmtRate(m.net.down_bps);
  nb[1].textContent = fmtRate(m.net.up_bps);

  $("#m-disk b").textContent = Math.round(m.disk.percent);
  const di = $("#m-disk .bar i");
  di.style.width = m.disk.percent + "%";
  di.style.background = level(m.disk.percent) || css("--cpu");
  $("#m-disk .sub").textContent = `↓ ${fmtRate(m.disk.read_bps)}  ↑ ${fmtRate(m.disk.write_bps)}`;

  const rows = [["Uptime", fmtDur(m.uptime)], ["Load", m.load.map((x) => x.toFixed(1)).join(" ")]];
  if (m.battery) {
    const b = m.battery;
    rows.unshift(["Bateria", `${b.percent}% ${b.plugged ? "⚡" : b.secs_left ? "· " + fmtDur(b.secs_left) : ""}`]);
  }
  $("#m-misc dl").innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");

  renderProcs(m);

  for (const [id, v] of [["m-cpu", m.cpu.total], ["m-mem", m.mem.percent]]) {
    $("#" + id).style.borderColor = level(v) || "";
  }
}
/* Ranking de processos: por CPU ou por memória (tocar no card CPU ou Memória também escolhe). */
let procSort = store.get("pd_procsort") === "mem" ? "mem" : "cpu";
let lastMetrics = null;
function renderProcs(m) {
  lastMetrics = m;
  $$("#m-procs [data-sort]").forEach((b) => b.classList.toggle("on", b.dataset.sort === procSort));
  $("#m-cpu").classList.toggle("sort-src", procSort === "cpu");
  $("#m-mem").classList.toggle("sort-src", procSort === "mem");
  const byMem = procSort === "mem" && m.procs_mem;
  const list = byMem ? m.procs_mem : m.procs;
  const max = byMem ? m.mem.total : Math.max(100, ...list.map((p) => p.cpu));
  $("#m-procs ol").innerHTML = list.map((p) => {
    const v = byMem ? p.mem : p.cpu;
    const label = byMem ? fmtBytes(p.mem) : p.cpu.toFixed(0) + "%";
    return `<li><span class="pn">${esc(p.name)}</span><span class="pc">${label}</span>` +
      `<span class="pm"><i style="width:${Math.min(100, (v / max) * 100)}%;${byMem ? "background:var(--mem)" : ""}"></i></span></li>`;
  }).join("");
}
function setProcSort(mode) {
  procSort = mode;
  store.set("pd_procsort", mode);
  if (lastMetrics) renderProcs(lastMetrics);
}
$$("#m-procs [data-sort]").forEach((b) => b.addEventListener("click", () => setProcSort(b.dataset.sort)));
$("#m-cpu").addEventListener("click", () => setProcSort("cpu"));
$("#m-mem").addEventListener("click", () => setProcSort("mem"));

function esc(s) { return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }

/* ---------- Render: IAs ---------- */
function renderAI(list) {
  const row = $("#ai-row");
  if (!list.length) { row.innerHTML = '<p class="empty">Nenhuma IA configurada.</p>'; return; }
  // O servidor já manda ordenado por conta (ordem do [accounts] no config.toml).
  const groups = [];
  list.forEach((p) => {
    const g = groups.length && groups[groups.length - 1].name === p.group ? groups[groups.length - 1] : null;
    if (g) g.items.push(p); else groups.push({ name: p.group, items: [p] });
  });
  row.innerHTML = groups.map((g) =>
    `<section class="ai-group" style="flex:${g.items.length} 1 0">
      <h2>${esc(g.name)}</h2>
      <div class="ai-cards">${g.items.map(aiCard).join("")}</div>
    </section>`).join("");
}

function aiCard(p) {
  const todayIdx = new Date().getDay();
  {
    const max = Math.max(1, ...p.days);
    const bars = p.days.map((v, i) => {
      const dow = DAYS[(todayIdx - (6 - i) + 7) % 7];
      return `<div class="col ${i === 6 ? "today" : ""}"><i style="height:${(v / max) * 100}%"></i><span>${i === 6 ? "hoje" : dow}</span></div>`;
    }).join("");
    const now = Date.now() / 1000;
    const limits = (p.limits || []).filter((l) => !l.resets_at || l.resets_at > now).map((l) => {
      const pct = Math.min(Math.max(l.percent, 0), 100);
      const color = l.percent >= 90 ? "var(--crit)" : l.percent >= 70 ? "var(--warn)" : "";
      return `<div class="limit"><span>${l.label}</span><div class="bar"><i style="width:${pct}%;${color ? "background:" + color : ""}"></i></div>` +
        `<b>${Math.round(l.percent)}%</b><em>${l.resets_at ? fmtShort(l.resets_at - now) : ""}</em></div>`;
    }).join("");
    const stale = p.limits_ts && now - p.limits_ts > 15 * 60 ? `limites de ${fmtAgo(p.limits_ts)}` : "";
    const hint = p.type === "claude" && !limits
      ? (p.limits_enabled ? "limites após a próxima resposta" : "limites desativados")
      : "";
    const model = p.models.length ? p.models[0][0].replace(/^claude-/, "") : "—";
    let status = `<span class="badge">${p.last_ts ? fmtAgo(p.last_ts) : "sem uso"}</span>`;
    if (p.active) status = `<span class="badge live">ativo${p.sessions_active > 1 ? " · " + p.sessions_active : ""}</span>`;
    if (p.error) status = `<span class="badge" style="color:var(--crit)">erro</span>`;
    return `<article class="card ai-card ${p.type}">
      <header><div class="ai-id"><span class="ai-name">${esc(p.name)}</span>${p.email ? `<span class="ai-email">${esc(p.email)}</span>` : ""}</div>${status}</header>
      <div class="ai-big"><b>${fmtTok(p.today.total)}</b><span>tokens hoje · ${p.today.requests} req</span></div>
      <dl class="ai-stats">
        <div><dt>5 horas</dt><dd>${fmtTok(p.window5h)}</dd></div>
        <div><dt>Saída</dt><dd>${fmtTok(p.today.output)}</dd></div>
        <div><dt>Cache</dt><dd>${fmtTok(p.today.cache_read)}</dd></div>
      </dl>
      ${limits ? `<div class="limits">${limits}</div>` : ""}
      <div class="ai-chart">${bars}</div>
      <div class="ai-foot">${p.error ? esc(p.error) : [`Modelo: ${esc(model)}`, stale, hint].filter(Boolean).join(" · ")}</div>
    </article>`;
  }
}

/* ---------- Render: Apps ---------- */
function renderApps(apps) {
  $("#apps-grid").innerHTML = apps.map((a) => `
    <button class="app${a.installed === false ? " missing" : ""}" data-id="${esc(a.id)}">
      ${a.icon ? `<img src="${a.icon}" alt="">` : `<div class="ph">${esc(a.name[0])}</div>`}
      <span>${esc(a.name)}</span>
      ${a.installed === false ? "<em>não instalado</em>" : a.badge ? `<em>${esc(a.badge)}</em>` : ""}
    </button>`).join("");
  $$("#apps-grid .app").forEach((b) => b.addEventListener("click", () => {
    if (!send({ type: "launch", id: b.dataset.id })) toast("Sem conexão com o Mac");
    if (navigator.vibrate) navigator.vibrate(15);
  }));
  fitApps();
}

/* Escolhe colunas x linhas que deixam os botões o maior possível no espaço disponível. */
function fitApps() {
  const grid = $("#apps-grid");
  const n = grid.children.length;
  if (!n || !grid.clientWidth) return;
  const gap = parseFloat(getComputedStyle(grid).rowGap) || 8;
  const W = grid.clientWidth, H = grid.clientHeight;
  let best = null;
  for (let cols = 1; cols <= n; cols++) {
    const rows = Math.ceil(n / cols);
    const w = (W - gap * (cols - 1)) / cols, h = (H - gap * (rows - 1)) / rows;
    const score = Math.min(w, h * 1.3); // aceita botões um pouco mais largos que altos
    if (!best || score > best.score) best = { cols, rows, w, h, score };
  }
  grid.style.gridTemplateColumns = `repeat(${best.cols}, 1fr)`;
  grid.style.gridTemplateRows = `repeat(${best.rows}, 1fr)`;
  const icon = Math.max(24, Math.min(best.w * 0.5, best.h * 0.5));
  grid.style.setProperty("--icon", icon + "px");
  grid.style.setProperty("--label", Math.max(11, Math.min(icon * 0.22, best.h * 0.12)) + "px");
}

function onLaunched(msg) {
  const b = $(`#apps-grid .app[data-id="${msg.id}"]`);
  if (b) { b.classList.add(msg.ok ? "ok" : "fail"); setTimeout(() => b.classList.remove("ok", "fail"), 900); }
  toast(msg.ok ? `Abrindo ${msg.detail}` : `Falhou: ${msg.detail}`);
}

/* ---------- WebSocket ---------- */
let ws = null, retry = 1000;
function send(obj) {
  if (ws && ws.readyState === 1) { ws.send(JSON.stringify(obj)); return true; }
  return false;
}
function connect() {
  if (ws && ws.readyState <= 1) return;
  const token = store.get("pd_token");
  if (!token) { $("#pair-overlay").hidden = false; return; }
  $("#pair-overlay").hidden = true;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws?token=${encodeURIComponent(token)}`);
  ws.onopen = () => { retry = 1000; $("#conn").classList.add("on"); };
  ws.onclose = (ev) => {
    $("#conn").classList.remove("on");
    if (ev.code === 4401) { store.del("pd_token"); $("#pair-overlay").hidden = false; return; }
    setTimeout(connect, retry);
    retry = Math.min(retry * 1.6, 10000);
  };
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    switch (msg.type) {
      case "metrics":
        renderMetrics(msg.data);
        pushHist({ cpu: msg.data.cpu.total, mem: msg.data.mem.percent, gpu: msg.data.gpu, up: msg.data.net.up_bps, down: msg.data.net.down_bps });
        drawAll();
        break;
      case "history":
        for (const k of Object.keys(hist)) hist[k] = [];
        msg.data.forEach(pushHist);
        drawAll();
        break;
      case "host": {
        const t = $('.tab[data-tab="sys"] span');
        if (t) t.textContent = msg.data.label;
        document.title = "PhoneDeck · " + msg.data.hostname;
        break;
      }
      case "ai": renderAI(msg.data); break;
      case "apps": renderApps(msg.data); break;
      case "launched": onLaunched(msg); break;
    }
  };
}
/* Quando a tela volta a ficar visível, reconecta na hora. */
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && (!ws || ws.readyState > 1)) { retry = 1000; connect(); }
});
report({ ev: "load", ua: navigator.userAgent, fsEnabled: document.fullscreenEnabled, standalone: matchMedia("(display-mode: standalone)").matches, iframe: self !== top });
layout();
showTab(new URLSearchParams(location.search).get("tab") || store.get("pd_tab") || "sys");
connect();
