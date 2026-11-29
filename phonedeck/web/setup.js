"use strict";

const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

let data = null;        // resposta de /api/setup
let apps = [];          // lista editável de apps
let inventory = null;   // apps instalados (carregado sob demanda)

/* ---------- API ---------- */
async function api(method, url, body) {
  const res = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json", "X-PhoneDeck": "1" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const json = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(json.error || `Erro ${res.status}`);
  return json;
}

let toastTimer;
function toast(msg, err) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast show" + (err ? " err" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.className = "toast"), 2600);
}

function stateLabel(id, state) {
  const el = $(id);
  el.className = "save-state" + (state === "ok" ? " ok" : state === "err" ? " err" : "");
  el.textContent = state === "saving" ? "Salvando…" : state === "ok" ? "Salvo ✓" : state === "err" ? "Erro ao salvar" : "";
}

function debounce(fn, ms) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

/* ---------- Carregar ---------- */
async function load() {
  data = await api("GET", "/api/setup");
  apps = data.apps.map((a) => ({ id: a.id, name: a.name, args: a.args || "", icon: a.icon, installed: a.installed }));
  render();
}

function render() {
  const h = data.host;
  $("#host").textContent = `${h.hostname} · ${h.system}`;
  const ph = $("#phones");
  ph.textContent = data.phones ? `${data.phones} celular${data.phones > 1 ? "es" : ""} conectado${data.phones > 1 ? "s" : ""}` : "Nenhum celular conectado";
  ph.className = "phones" + (data.phones ? " on" : "");
  renderPair();
  renderAI();
  renderApps();
}

/* ---------- Pareamento ---------- */
function renderPair() {
  $("#qrs").innerHTML = data.pair.length
    ? data.pair.map((p) => `<div class="qr">${p.svg}<p>${esc(p.ip)}</p></div>`).join("")
    : '<p class="warn">Nenhuma rede encontrada. Conecte este computador a um Wi-Fi e recarregue a página.</p>';
}

$("#reset-token").addEventListener("click", async () => {
  if (!confirm("Gerar um novo código desconecta os celulares pareados; eles vão precisar escanear o QR de novo. Continuar?")) return;
  try {
    await api("POST", "/api/token/reset");
    toast("Novo código gerado");
    load();
  } catch (e) { toast(e.message, true); }
});

/* ---------- IAs ---------- */
function renderAI() {
  const list = $("#ai-list");
  if (!data.ai.length) {
    list.innerHTML = '<p class="muted">Nenhuma IA encontrada neste computador. Faça login no Claude Code ou no Codex e recarregue, ou adicione manualmente abaixo.</p>';
  } else {
    list.innerHTML = data.ai.map((a, i) => `
      <div class="ai-row ${a.enabled ? "" : "off"}" data-i="${i}">
        <label class="switch" title="Exibir no celular"><input type="checkbox" data-f="enabled" ${a.enabled ? "checked" : ""}><span></span></label>
        <div class="meta">
          <span class="type-tag">${esc(a.type_label)}${a.manual ? " · manual" : ""}</span>
          <input data-f="name" value="${esc(a.name)}" placeholder="Nome no painel">
          <small title="${esc(a.path)}">${esc(a.path)}</small>
          ${a.found ? "" : '<span class="warn">Pasta não encontrada</span>'}
          ${a.limits_on === null || a.limits_on === undefined ? "" : `<label class="mini" title="Usa a status line do Claude Code para ler os limites; a sua status line atual continua aparecendo."><input type="checkbox" data-limits ${a.limits_on ? "checked" : ""}> Mostrar limites (5h e semana)</label>`}
        </div>
        <label>Conta
          <input data-f="account" value="${esc(a.account)}" placeholder="${esc(a.email || "voce@empresa.com")}">
          <small class="muted">${a.email ? "Detectada: " + esc(a.email) : "Não detectada, digite a conta"}</small>
        </label>
        <div class="seg">${data.groups.map((g) => `<button type="button" data-g="${esc(g)}" class="${a.group === g ? "on" : ""}">${esc(g)}</button>`).join("")}</div>
        ${a.manual ? '<button class="icon-btn danger" data-del title="Remover">✕</button>' : "<span></span>"}
      </div>`).join("");
  }
  const sel = $("#ai-add-type");
  if (!sel.options.length) {
    sel.innerHTML = Object.entries(data.ai_types).map(([k, v]) => `<option value="${esc(k)}">${esc(v)}</option>`).join("");
  }
}

const saveAI = debounce(async () => {
  stateLabel("#ai-state", "saving");
  try {
    await api("PUT", "/api/ai", data.ai.map((a) => ({ id: a.id, name: a.name, account: a.account, group: a.group, enabled: a.enabled })));
    stateLabel("#ai-state", "ok");
  } catch (e) { stateLabel("#ai-state", "err"); toast(e.message, true); }
}, 500);

$("#ai-list").addEventListener("change", async (ev) => {
  if (!ev.target.matches("[data-limits]")) return;
  const row = ev.target.closest(".ai-row");
  const a = data.ai[+row.dataset.i];
  const want = ev.target.checked;
  ev.target.disabled = true;
  try {
    const r = await api("POST", "/api/ai/limits", { id: a.id, enabled: want });
    a.limits_on = r.limits_on;
    toast(want ? "Limites ativados: aparecem após a próxima resposta do Claude Code" : "Status line original restaurada");
  } catch (e) {
    ev.target.checked = !want;
    toast(e.message, true);
  } finally { ev.target.disabled = false; }
});

$("#ai-list").addEventListener("input", (ev) => {
  if (ev.target.matches("[data-limits]")) return;
  const row = ev.target.closest(".ai-row");
  const f = ev.target.dataset.f;
  if (!row || !f) return;
  const a = data.ai[+row.dataset.i];
  a[f] = ev.target.type === "checkbox" ? ev.target.checked : ev.target.value;
  if (f === "enabled") row.classList.toggle("off", !a.enabled);
  saveAI();
});

$("#ai-list").addEventListener("click", async (ev) => {
  const row = ev.target.closest(".ai-row");
  if (!row) return;
  const a = data.ai[+row.dataset.i];
  const gBtn = ev.target.closest("[data-g]");
  if (gBtn) {
    a.group = gBtn.dataset.g;
    row.querySelectorAll("[data-g]").forEach((b) => b.classList.toggle("on", b === gBtn));
    saveAI();
  }
  if (ev.target.closest("[data-del]")) {
    if (!confirm(`Remover ${a.name} (${a.path})?`)) return;
    try { await api("DELETE", "/api/ai?id=" + encodeURIComponent(a.id)); toast("Conta removida"); load(); }
    catch (e) { toast(e.message, true); }
  }
});

$("#ai-add-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const body = Object.fromEntries(new FormData(ev.target).entries());
  try {
    await api("POST", "/api/ai", body);
    ev.target.reset();
    toast("Conta adicionada");
    load();
  } catch (e) { toast(e.message, true); }
});

/* ---------- Apps ---------- */
function renderApps() {
  const list = $("#app-list");
  if (!apps.length) {
    list.innerHTML = '<p class="muted">Nenhum app ainda. Use a busca abaixo para adicionar.</p>';
    return;
  }
  list.innerHTML = apps.map((a, i) => `
    <div class="app-row ${a.installed === false ? "missing" : ""}" data-i="${i}">
      ${a.icon ? `<img src="${esc(a.icon)}" alt="">` : `<div class="ph">${esc((a.name || "?")[0])}</div>`}
      <input data-f="name" value="${esc(a.name)}" placeholder="Nome no botão">
      <input class="args" data-f="args" value="${esc(a.args)}" placeholder="Argumentos (opcional)">
      <div class="actions">
        <button class="icon-btn" data-move="-1" title="Subir" ${i === 0 ? "disabled" : ""}>↑</button>
        <button class="icon-btn" data-move="1" title="Descer" ${i === apps.length - 1 ? "disabled" : ""}>↓</button>
        <button class="icon-btn danger" data-del title="Remover">✕</button>
      </div>
    </div>`).join("");
}

async function saveAppsNow() {
  stateLabel("#apps-state", "saving");
  try {
    await api("PUT", "/api/apps", apps.map((a) => (a.id ? { id: a.id, name: a.name, args: a.args } : { key: a.key, name: a.name, args: a.args })));
    stateLabel("#apps-state", "ok");
    const fresh = await api("GET", "/api/setup"); // pega ids e ícones dos apps novos
    data = fresh;
    apps = fresh.apps.map((a) => ({ id: a.id, name: a.name, args: a.args || "", icon: a.icon, installed: a.installed }));
    renderApps();
  } catch (e) { stateLabel("#apps-state", "err"); toast(e.message, true); }
}
const saveApps = debounce(saveAppsNow, 600);

$("#app-list").addEventListener("input", (ev) => {
  const row = ev.target.closest(".app-row");
  const f = ev.target.dataset.f;
  if (!row || !f) return;
  apps[+row.dataset.i][f] = ev.target.value;
  saveApps();
});

$("#app-list").addEventListener("click", (ev) => {
  const row = ev.target.closest(".app-row");
  if (!row) return;
  const i = +row.dataset.i;
  const mv = ev.target.closest("[data-move]");
  if (mv) {
    const j = i + +mv.dataset.move;
    [apps[i], apps[j]] = [apps[j], apps[i]];
    renderApps();
    saveAppsNow();
  }
  if (ev.target.closest("[data-del]")) {
    apps.splice(i, 1);
    renderApps();
    saveAppsNow();
  }
});

/* Busca nos apps instalados */
const search = $("#app-search");
const results = $("#app-results");
let selIdx = 0;

async function ensureInventory() {
  if (inventory) return inventory;
  results.hidden = false;
  results.innerHTML = '<div class="empty">Procurando apps instalados…</div>';
  inventory = await api("GET", "/api/inventory");
  return inventory;
}

function norm(s) { return s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, ""); }

async function showResults() {
  const inv = await ensureInventory();
  const q = norm(search.value.trim());
  const found = inv.filter((i) => !q || norm(i.name).includes(q)).slice(0, 30);
  selIdx = 0;
  results.hidden = false;
  results.innerHTML = found.length
    ? found.map((i, n) => `<button type="button" data-key="${esc(i.key)}" class="${n === 0 ? "sel" : ""}">${esc(i.name)}</button>`).join("")
    : '<div class="empty">Nenhum app encontrado com esse nome.</div>';
}

function addApp(key) {
  const inv = inventory.find((i) => i.key === key);
  if (!inv) return;
  apps.push({ key, name: inv.name, args: "" });
  search.value = "";
  results.hidden = true;
  renderApps();
  saveAppsNow();
  toast(`${inv.name} adicionado`);
}

search.addEventListener("focus", showResults);
search.addEventListener("input", showResults);
search.addEventListener("keydown", (ev) => {
  const btns = results.querySelectorAll("button");
  if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
    ev.preventDefault();
    selIdx = Math.max(0, Math.min(btns.length - 1, selIdx + (ev.key === "ArrowDown" ? 1 : -1)));
    btns.forEach((b, n) => b.classList.toggle("sel", n === selIdx));
    if (btns[selIdx]) btns[selIdx].scrollIntoView({ block: "nearest" });
  } else if (ev.key === "Enter" && btns[selIdx]) {
    ev.preventDefault();
    addApp(btns[selIdx].dataset.key);
  } else if (ev.key === "Escape") {
    results.hidden = true;
  }
});
results.addEventListener("mousedown", (ev) => {
  const b = ev.target.closest("button[data-key]");
  if (b) { ev.preventDefault(); addApp(b.dataset.key); }
});
search.addEventListener("blur", () => setTimeout(() => (results.hidden = true), 150));

/* Atualiza o contador de celulares de tempos em tempos (sem mexer no que está sendo editado). */
setInterval(async () => {
  try {
    const fresh = await api("GET", "/api/status");
    data.phones = fresh.phones;
    const ph = $("#phones");
    ph.textContent = fresh.phones ? `${fresh.phones} celular${fresh.phones > 1 ? "es" : ""} conectado${fresh.phones > 1 ? "s" : ""}` : "Nenhum celular conectado";
    ph.className = "phones" + (fresh.phones ? " on" : "");
  } catch (e) {}
}, 5000);

load().catch((e) => { $("#host").textContent = e.message; });
