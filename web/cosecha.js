// AeonCrop Web · Calendario de cosecha (= cosecha.py y ui/cosecha_ui.py de la app): el día que
// pasa la máquina por cada ensayo y cuándo le toca de nuevo (cada 2 a 3 días). Los mismos
// archivos de la app: «AeonCrop/PhenoRubus/Calendario de cosecha/<uid>.json». Al guardar se
// junta con lo que haya en Drive (pasadas por uid; gana la edición más reciente).
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const DIR = "Calendario de cosecha", MODULE = "PhenoRubus";
export const COLORS = ["#C0392B", "#2E86C1", "#27AE60", "#D68910", "#8E44AD", "#16A085", "#D35400", "#C2185B", "#5D6D7E", "#7D6608"];
const DAYS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"];
const MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
const KIND_COL = { late: "#C0392B", due: "#B9770E", soon: "#2E7D5B", wait: "#6E7E75", none: "#9AA39A" };

let X = null;                 // Drive (de app.js)
let sites = [];               // [{ s, id }]
let month = null;             // [año, mes 1-12]
let open_ = null;             // uid del ensayo desplegado
let loaded = null;

// ------------------------------------------------------------------ fechas (sin husos: «2026-12-09»)
const iso = (d) => d.toISOString().slice(0, 10);
const parse = (s) => new Date(`${String(s).slice(0, 10)}T00:00:00Z`);
const addDays = (s, n) => { const d = parse(s); d.setUTCDate(d.getUTCDate() + n); return iso(d); };
const diff = (a, b) => Math.round((parse(a) - parse(b)) / 86400000);
const todayIso = () => { const t = new Date(); return iso(new Date(Date.UTC(t.getFullYear(), t.getMonth(), t.getDate()))); };
const wday = (s) => (parse(s).getUTCDay() + 6) % 7;
const short = (s) => `${DAYS[wday(s)]} ${parse(s).getUTCDate()}`;
const long = (s) => `${DAYS[wday(s)]} ${parse(s).getUTCDate()} de ${MONTHS[parse(s).getUTCMonth()]}`;
let lastTs = "";
export function now() {
  let t = Date.now(), ts = new Date(t).toISOString().replace("Z", "");
  while (ts <= lastTs) ts = new Date(++t).toISOString().replace("Z", "");
  return (lastTs = ts);
}
const uid = () => Math.random().toString(16).slice(2, 14).padEnd(12, "0");

// ------------------------------------------------------------------ modelo (= cosecha.py)
export function normalize(s, i = 0) {
  s = { ...(s || {}) };
  s.uid ||= uid();
  s.name = String(s.name || "Ensayo").trim();
  s.color ||= COLORS[i % COLORS.length];
  for (const k of ["rows", "place", "sector", "riego", "notes", "design"]) s[k] = String(s[k] ?? "").trim();
  const lo = parseInt(s.every_min) || 2, hi = parseInt(s.every_max) || 3;
  s.every_min = Math.max(1, Math.min(lo, hi)); s.every_max = Math.max(1, lo, hi);
  s.passes = (s.passes || []).filter((p) => p && p.date).map((p) => ({ uid: p.uid || uid(), date: String(p.date).slice(0, 10),
    note: String(p.note || ""), updated: p.updated || "", deleted: !!p.deleted }))
    .sort((a, b) => (a.date + a.updated).localeCompare(b.date + b.updated));
  s.updated ||= "";
  s.deleted = !!s.deleted;
  return s;
}
export const passDates = (s) => [...new Set(s.passes.filter((p) => !p.deleted).map((p) => p.date))].sort();
export function nextWindow(s) {
  const d = passDates(s);
  if (!d.length) return null;
  const last = d[d.length - 1];
  return [addDays(last, s.every_min), addDays(last, s.every_max)];
}
export function status(s, today = todayIso()) {
  const w = nextWindow(s);
  if (!w) return { kind: "none", text: "Sin pasadas anotadas" };
  const [a, b] = w, d = passDates(s), ago = diff(today, d[d.length - 1]);
  const since = ago === 0 ? "hoy" : ago === 1 ? "ayer" : `hace ${ago} días`;
  if (today > b) return { kind: "late", text: `Atrasada: debía pasar ${short(a)}–${short(b)} (última ${since})` };
  if (today >= a) return { kind: "due", text: `Toca pasar hoy${today < b ? " o mañana" : ""} (última ${since})` };
  const n = diff(a, today);
  return { kind: n <= 1 ? "soon" : "wait", text: `Próxima: ${short(a)}–${short(b)} (${n === 1 ? "mañana" : `en ${n} días`}) · última ${since}` };
}
export function addPass(s, date) {
  if (s.passes.some((p) => p.date === date && !p.deleted)) return;
  s.passes.push({ uid: uid(), date, note: "", updated: now(), deleted: false });
  s.passes.sort((a, b) => (a.date + a.updated).localeCompare(b.date + b.updated));
  s.updated = now();
}
export function removePass(s, puid) {
  for (const p of s.passes) if (p.uid === puid) { p.deleted = true; p.updated = now(); }
  s.updated = now();
}
export function merge(a, b) {
  if (!a) return normalize(b);
  if (!b) return normalize(a);
  a = normalize(a); b = normalize(b);
  const base = { ...(a.updated >= b.updated ? a : b) };
  const ps = new Map();
  for (const p of [...a.passes, ...b.passes]) { const c = ps.get(p.uid); if (!c || p.updated > c.updated) ps.set(p.uid, p); }
  base.passes = [...ps.values()].sort((x, y) => (x.date + x.updated).localeCompare(y.date + y.updated));
  base.updated = a.updated > b.updated ? a.updated : b.updated;
  delete base.dirty;
  return base;
}
// Recordatorios del mapa: la máquina llega mañana, toca hoy o va atrasada.
export function reminders(list, today = todayIso()) {
  const order = { late: 0, due: 1, soon: 2 };
  return list.map((s) => [s, status(s, today)]).filter(([, st]) => st.kind in order)
    .sort((x, y) => order[x[1].kind] - order[y[1].kind] || x[0].name.localeCompare(y[0].name));
}
export const reminderLabel = (s, st) => s.name + { late: " · atrasada", due: " · toca hoy", soon: " · mañana" }[st.kind];

// ------------------------------------------------------------------ Drive
async function dirId() {
  return X.folder(DIR, await X.moduleRoot(MODULE, true), true);
}
async function loadAll() {
  X.status("Leyendo el calendario de cosecha…");
  const dir = await dirId();
  const files = await X.list(`'${dir}' in parents and trashed=false`, "files(id,name)");
  const out = [];
  await Promise.all(files.filter((f) => f.name.endsWith(".json")).map(async (f) => {
    try {
      const s = JSON.parse(await (await X.download(f.id)).text());
      if (!s.deleted) out.push({ s: normalize(s), id: f.id });
    } catch { /* dañado: se ignora */ }
  }));
  out.sort((a, b) => a.s.name.localeCompare(b.s.name));
  sites = out;
  X.status("");
}
// Guarda juntando con lo que haya en Drive (la app pudo anotar otra pasada mientras tanto).
async function save(entry) {
  $("comsg").textContent = "Guardando…";
  try {
    if (entry.id) {
      try { entry.s = merge(entry.s, JSON.parse(await (await X.download(entry.id)).text())); } catch { /* sin copia: va la nuestra */ }
    }
    const blob = new Blob([JSON.stringify(entry.s)], { type: "application/json" });
    if (entry.id) await X.updateFile(entry.id, blob, "application/json");
    else entry.id = await X.upload(await dirId(), `${entry.s.uid}.json`, blob, "application/json");
    $("comsg").textContent = "Guardado en Drive ✓";
  } catch (e) { $("comsg").textContent = `No se pudo guardar: ${e.message}`; }
}
// Para el mapa del predio (app.js): los ensayos, leídos una vez por sesión.
export async function all(ctx) {
  X ||= ctx;
  loaded ||= loadAll().catch((e) => { loaded = null; throw e; });
  await loaded;
  return sites.map((e) => e.s);
}
export const cached = () => sites.map((e) => e.s);

// ------------------------------------------------------------------ páginas
export async function open(ctx) {
  X = ctx;
  for (const id of ["crops", "app", "scout", "designs"]) if ($(id)) $(id).hidden = true;
  $("cosecha").hidden = false;
  if (!month) { const t = parse(todayIso()); month = [t.getUTCFullYear(), t.getUTCMonth() + 1]; }
  render();
  try { await loadAll(); loaded = Promise.resolve(); } catch (e) { $("cotoday").innerHTML = `<p class="warn">${esc(e.message)}</p>`; return; }
  render();
}

function render() {
  const today = todayIso();
  const box = $("cotoday");
  box.innerHTML = `<div class="label">HOY · ${esc(long(today).toUpperCase())}</div>`;
  if (!sites.length) box.insertAdjacentHTML("beforeend", `<p class="muted">Todavía no hay ensayos. Agregue uno con «＋ Ensayo».</p>`);
  const order = { late: 0, due: 1, soon: 2, wait: 3, none: 4 };
  for (const e of [...sites].sort((a, b) => order[status(a.s).kind] - order[status(b.s).kind] || a.s.name.localeCompare(b.s.name))) {
    const s = e.s, st = status(s, today);
    const row = document.createElement("div");
    row.className = "corow";
    row.style.setProperty("--c", s.color);
    row.innerHTML = `<button class="coname"><i></i><span><b></b><small></small><em></em></span></button>
      <div class="coact"><button class="primary cotoday">Pasó hoy</button>
        <label class="codate" title="Anotar que pasó otro día">Otro día <input type="date"></label></div>`;
    row.querySelector("b").textContent = s.name;
    row.querySelector("small").textContent = [s.rows && `hileras ${s.rows}`, s.place, s.sector && `sector ${s.sector}`,
      s.riego && `equipo ${s.riego}`].filter(Boolean).join(" · ");
    const em = row.querySelector("em");
    em.textContent = st.text; em.style.color = KIND_COL[st.kind];
    if (!["due", "late"].includes(st.kind)) row.querySelector(".cotoday").classList.replace("primary", "ghost");
    row.querySelector(".cotoday").onclick = () => mark(e, today);
    const inp = row.querySelector("input");
    inp.max = today;
    inp.onchange = () => inp.value && mark(e, inp.value);
    row.querySelector(".coname").onclick = () => { open_ = open_ === s.uid ? null : s.uid; render(); };
    box.appendChild(row);
    if (open_ === s.uid) box.appendChild(detail(e));
  }
  renderMonth();
}

function detail(e) {
  const s = e.s;
  const d = document.createElement("div");
  d.className = "codetail";
  const ps = s.passes.filter((p) => !p.deleted);
  d.innerHTML = `<div class="muted small">La máquina vuelve cada ${s.every_min} a ${s.every_max} días.</div>`
    + (ps.length ? "" : `<p class="muted small">Aún no hay pasadas anotadas.</p>`);
  let prev = null;
  for (const p of ps) {
    const r = document.createElement("div");
    r.className = "copass";
    r.innerHTML = `<span><b></b> <small class="muted"></small></span><button class="ghost">Quitar</button>`;
    r.querySelector("b").textContent = long(p.date);
    r.querySelector("small").textContent = prev ? `· ${diff(p.date, prev)} días después` : "";
    prev = p.date;
    r.querySelector("button").onclick = async () => {
      if (!confirm(`¿Quitar la pasada del ${long(p.date)}?`)) return;
      removePass(s, p.uid); render(); await save(e); render();
    };
    d.appendChild(r);
  }
  const bar = document.createElement("div");
  bar.className = "dsadd";
  bar.innerHTML = `<button class="ghost">Editar ensayo</button><button class="ghost danger">Eliminar</button>`;
  bar.children[0].onclick = () => editSite(e);
  bar.children[1].onclick = async () => {
    if (!confirm(`¿Eliminar «${s.name}» y sus pasadas? Se borra también de la app.`)) return;
    e.s = { uid: s.uid, deleted: true, passes: [], updated: now() };
    const blob = new Blob([JSON.stringify(e.s)], { type: "application/json" });
    try { if (e.id) await X.updateFile(e.id, blob, "application/json"); } catch (er) { $("comsg").textContent = er.message; }
    sites = sites.filter((x) => x !== e); render();
  };
  d.appendChild(bar);
  return d;
}

async function mark(e, date) {
  addPass(e.s, date);
  $("comsg").textContent = `Pasada anotada: ${e.s.name} · ${long(date)}`;
  render();
  await save(e);
  render();
}

function renderMonth() {
  const [y, m] = month;
  $("comonth").textContent = `${MONTHS[m - 1][0].toUpperCase()}${MONTHS[m - 1].slice(1)} ${y}`;
  const first = `${y}-${String(m).padStart(2, "0")}-01`;
  const start = addDays(first, -wday(first));
  const today = todayIso();
  const marks = new Map();
  const put = (d, s, kind) => { if (!marks.has(d)) marks.set(d, []); marks.get(d).push([s, kind]); };
  for (const { s } of sites) {
    for (const d of passDates(s)) put(d, s, "pass");
    const w = nextWindow(s);
    if (w) for (let d = w[0]; d <= w[1]; d = addDays(d, 1)) put(d, s, "next");
  }
  const cal = $("cocal");
  cal.innerHTML = DAYS.map((d) => `<div class="codow">${d}</div>`).join("");
  for (let d = start; ; d = addDays(d, 1)) {
    const inMonth = parse(d).getUTCMonth() + 1 === m;
    if (!inMonth && d > first && wday(d) === 0) break;
    const cell = document.createElement("button");
    cell.className = "coday" + (inMonth ? "" : " out") + (d === today ? " today" : "");
    const ms = marks.get(d) || [];
    const nexts = ms.filter(([, k]) => k === "next"), done = ms.filter(([, k]) => k === "pass");
    cell.innerHTML = `<span>${parse(d).getUTCDate()}</span>`
      + (nexts.length ? `<div class="conext">${nexts.map(([s]) => `<i style="background:${s.color}" title="Le toca: ${esc(s.name)}"></i>`).join("")}</div>` : "")
      + (done.length ? `<div class="codone">${done.map(([s]) => `<b style="background:${s.color}" title="Pasó: ${esc(s.name)}"></b>`).join("")}</div>` : "");
    cell.onclick = () => dayDialog(d);
    cal.appendChild(cell);
  }
  $("coleg").innerHTML = `<span class="muted small"><b class="dot"></b> pasó la máquina · <i class="band"></i> le toca (2 a 3 días después)</span>`
    + sites.map(({ s }) => `<span><i style="background:${s.color}"></i>${esc(s.name)}</span>`).join("");
}

function dayDialog(d) {
  const dlg = $("coday");
  $("codaytitle").textContent = long(d)[0].toUpperCase() + long(d).slice(1);
  const body = $("codaybody");
  body.innerHTML = "";
  for (const e of sites) {
    const s = e.s, did = passDates(s).includes(d), w = nextWindow(s), due = w && w[0] <= d && d <= w[1];
    const b = document.createElement("button");
    b.className = did ? "chip on" : "chip";
    b.style.setProperty("--c", s.color);
    b.innerHTML = `<i></i><span></span>`;
    b.querySelector("span").textContent = `${s.name}${did ? " · pasó ✓" : due ? " · le toca" : ""}`;
    b.title = did ? "Ya anotada" : "Anotar que pasó la máquina este día";
    b.disabled = did || d > todayIso();
    b.onclick = async () => { dlg.close(); await mark(e, d); };
    body.appendChild(b);
  }
  if (!sites.length) body.innerHTML = `<p class="muted">Sin ensayos.</p>`;
  dlg.showModal();
}

function editSite(e) {
  const s = e ? e.s : normalize({ name: "", color: COLORS[sites.length % COLORS.length] });
  const dlg = $("coedit");
  $("coedittitle").textContent = e ? "Ensayo" : "Nuevo ensayo";
  for (const k of ["name", "rows", "place", "sector", "riego", "every_min", "every_max"]) $(`co_${k}`).value = s[k] ?? "";
  let color = s.color;
  const sw = $("co_colors");
  const paint = () => {
    sw.innerHTML = "";
    for (const c of COLORS) {
      const b = document.createElement("button");
      b.type = "button"; b.className = c === color ? "on" : ""; b.style.background = c;
      b.onclick = () => { color = c; paint(); };
      sw.appendChild(b);
    }
  };
  paint();
  $("coform").onsubmit = async (ev) => {
    ev.preventDefault();
    const name = $("co_name").value.trim();
    if (!name) return;
    const v = (k) => $(`co_${k}`).value.trim();
    Object.assign(s, { name, rows: v("rows"), place: v("place"), sector: v("sector"), riego: v("riego"),
      every_min: parseInt(v("every_min")) || 2, every_max: parseInt(v("every_max")) || 3, color, updated: now() });
    const entry = e || { s: normalize(s), id: null };
    entry.s = normalize(s);
    if (!e) sites.push(entry);
    dlg.close();
    render();
    await save(entry);
    render();
  };
  dlg.showModal();
}

export function init() {
  $("conew").onclick = () => editSite(null);
  $("cosync").onclick = async () => { try { await loadAll(); render(); $("comsg").textContent = "Al día ✓"; } catch (e) { $("comsg").textContent = e.message; } };
  $("coprev").onclick = () => { let [y, m] = month; m--; if (m < 1) { y--; m = 12; } month = [y, m]; renderMonth(); };
  $("conext").onclick = () => { let [y, m] = month; m++; if (m > 12) { y++; m = 1; } month = [y, m]; renderMonth(); };
  $("codayclose").onclick = () => $("coday").close();
  $("coeditclose").onclick = () => $("coedit").close();
}
