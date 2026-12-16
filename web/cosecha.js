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
let offEntry = null;          // { s, id }: los días sin cosecha (lluvia, orden de jefatura…)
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
  s.plants_ha = +s.plants_ha || PLANTS_HA;
  s.plants = parseInt(s.plants) || 0;
  s.no_kg = !!s.no_kg;                                     // no se pesa: solo importan las pasadas
  s.trats = (s.trats || []).map((t) => ({ code: String(t.code || "").trim(), name: String(t.name || "").trim() })).filter((t) => t.code);
  s.nreps = Math.max(0, parseInt(s.nreps) || 0);
  s.pparc = Object.fromEntries(Object.entries(s.pparc || {}).filter(([, v]) => /^\d+$/.test(String(v).trim())).map(([k, v]) => [String(k), parseInt(v)]));
  s.passes = (s.passes || []).filter((p) => p && p.date).map((p) => ({ uid: p.uid || uid(), date: String(p.date).slice(0, 10),
    note: String(p.note || ""), updated: p.updated || "", deleted: !!p.deleted, maybe: !!p.maybe,
    level: LEVELS.includes(p.level) ? p.level : "total", kg: kg(p.kg),
    kg_by: Object.fromEntries(Object.entries(p.kg_by || {}).map(([k, v]) => [k, kg(v)]).filter(([, v]) => v !== null)) }))
    .sort((a, b) => (a.date + a.updated).localeCompare(b.date + b.updated));
  s.updated ||= "";
  s.deleted = !!s.deleted;
  return s;
}
// ------------------------------------------------------------------ días sin cosecha (= cosecha.py)
export const OFF_UID = "sin-cosecha";
const OFF = { days: new Map(), weekdays: new Set() };       // days: fecha → motivo
export const isOffSite = (s) => !!s && (s.uid === OFF_UID || s.kind === "off");
export function setOff(off) {
  OFF.days = new Map(off && !off.deleted ? (off.passes || []).filter((p) => !p.deleted).map((p) => [String(p.date).slice(0, 10), p.note || ""]) : []);
  OFF.weekdays = new Set(off && !off.deleted ? (off.weekdays || []).map(Number) : []);
}
export const isOff = (d) => OFF.days.has(d) || OFF.weekdays.has(wday(d));
export const offReason = (d) => OFF.days.get(d) || "";
export function addWorkDays(d, n) {
  if (OFF.weekdays.size >= 7) return addDays(d, n);
  let k = 0;
  while (k < n) { d = addDays(d, 1); if (!isOff(d)) k++; }
  return d;
}
export function toggleOffDay(off, d, reason = "") {
  const had = off.passes.filter((p) => !p.deleted && p.date === d);
  if (had.length) { for (const p of had) { p.deleted = true; p.updated = now(); } off.updated = now(); return false; }
  off.passes.push({ uid: uid(), date: d, note: reason, updated: now(), deleted: false, maybe: false, level: "total", kg: null, kg_by: {} });
  off.passes.sort((a, b) => (a.date + a.updated).localeCompare(b.date + b.updated));
  off.updated = now();
  return true;
}
export const passDates = (s) => [...new Set(s.passes.filter((p) => !p.deleted && !p.maybe).map((p) => p.date))].sort();
// = cosecha.maybe_dates: días de la posible pasada vigente (después de la última confirmada)
export function maybeDates(s) {
  const d = passDates(s), last = d[d.length - 1];
  return [...new Set(s.passes.filter((p) => p.maybe && !p.deleted && (!last || p.date > last)).map((p) => p.date))].sort();
}
export function nextWindow(s) {
  const mb = maybeDates(s);
  if (mb.length) return [addWorkDays(mb[0], s.every_min), addWorkDays(mb[mb.length - 1], s.every_max)];
  const d = passDates(s);
  if (!d.length) return null;
  const last = d[d.length - 1];
  return [addWorkDays(last, s.every_min), addWorkDays(last, s.every_max)];
}
export function status(s, today = todayIso()) {
  const st = status0(s, today);
  if (isOff(today) && ["due", "late", "soon"].includes(st.kind)) {
    const why = offReason(today);
    return { ...st, off: true, text: `Hoy sin cosecha${why ? ` (${why.toLowerCase()})` : ""} · ${st.text}` };
  }
  return st;
}
function status0(s, today) {
  const mb = maybeDates(s);
  if (mb.length && today <= mb[mb.length - 1]) {
    const days = mb.map(short).join(" o ");
    if (today >= mb[0]) return { kind: "due", maybe: mb, text: `Posible pasada ${days}: confirme cuando pase` };
    const n = diff(mb[0], today);
    return { kind: n <= 1 ? "soon" : "wait", maybe: mb, text: `Posible pasada ${days} (${n === 1 ? "mañana" : `en ${n} días`})` };
  }
  const w = nextWindow(s);
  if (!w) return { kind: "none", text: "Sin pasadas anotadas" };
  const d = passDates(s);
  const [a, b] = w, ago = diff(today, mb.length ? mb[mb.length - 1] : d[d.length - 1]);
  const since = (mb.length ? "posible " : "") + (ago === 0 ? "hoy" : ago === 1 ? "ayer" : `hace ${ago} días`);
  if (today > b) return { kind: "late", text: `Atrasada: debía pasar ${short(a)}–${short(b)} (última ${since})` };
  if (today >= a) return { kind: "due", text: `Toca pasar hoy${today < b ? " o mañana" : ""} (última ${since})` };
  const n = diff(a, today);
  return { kind: n <= 1 ? "soon" : "wait", text: `Próxima: ${short(a)}–${short(b)} (${n === 1 ? "mañana" : `en ${n} días`}) · última ${since}` };
}
export function addPass(s, date) {
  for (const p of s.passes) {             // confirmar: se borran las posibles de esa vuelta
    if (p.deleted || !p.maybe) continue;
    if (p.date >= addDays(date, -s.every_max) && p.date < addDays(date, s.every_min)) { p.deleted = true; p.updated = now(); }
  }
  const had = s.passes.find((p) => p.date === date && !p.deleted);
  if (had) return had;
  const p = { uid: uid(), date, note: "", updated: now(), deleted: false, level: "total", kg: null, kg_by: {} };
  s.passes.push(p);
  s.passes.sort((a, b) => (a.date + a.updated).localeCompare(b.date + b.updated));
  s.updated = now();
  return p;
}
export function addMaybe(s, dates) {
  const out = [];
  for (const date of dates) {
    const had = s.passes.find((p) => p.date === date && !p.deleted);
    if (had) { out.push(had); continue; }
    const p = { uid: uid(), date, note: "", updated: now(), deleted: false, maybe: true, level: "total", kg: null, kg_by: {} };
    s.passes.push(p); out.push(p);
  }
  s.passes.sort((a, b) => (a.date + a.updated).localeCompare(b.date + b.updated));
  s.updated = now();
  return out;
}
export function movePass(s, puid, date) {           // = cosecha.move_pass
  if (s.passes.some((p) => p.date === date && !p.deleted && !p.maybe && p.uid !== puid)) return false;
  for (const p of s.passes) if (p.uid === puid) { p.date = date; p.updated = now(); }
  s.passes.sort((a, b) => (a.date + a.updated).localeCompare(b.date + b.updated));
  s.updated = now();
  return true;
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
// ------------------------------------------------------------------ kilos y rendimiento (= cosecha.py)
export const PLANTS_HA = 4666;
const LEVELS = ["total", "trat", "parcela"];
function kg(v) {
  if (v === null || v === undefined || v === "") return null;
  const x = parseFloat(String(v).replace(",", "."));
  return Number.isFinite(x) && x >= 0 ? Math.round(x * 1000) / 1000 : null;
}
// = trial_design._infer_reps: tratamientos sin repeticiones marcadas → la n.ª vez que aparece es la Rep. n
function repsOf(design) {
  const out = new Map();
  const plots = (design.rows || []).flatMap((r) => (r.items || []).filter((it) => it.t === "plot"));
  const marked = plots.some((it) => parseInt(it.rep) > 0);
  if ((design.term || "trat") !== "trat" || marked) { for (const it of plots) out.set(it, parseInt(it.rep) || 0); return out; }
  const seen = {};
  for (const r of design.rows || []) {
    let cur = null, between = [];
    for (const it of r.items || []) {
      if (it.t === "plot") {
        if (!(cur && cur.code === it.code && between !== null && (cur.note || "") === (it.note || ""))) {
          seen[it.code] = (seen[it.code] ?? -1) + 1; cur = { code: it.code, note: it.note || "", rep: seen[it.code] };
        }
        out.set(it, cur.rep); between = [];
      } else if (it.t === "drain" || (it.t === "gap" && it.kind === "chicote")) { if (between !== null) between.push(it); }
      else { between = null; cur = null; }
    }
  }
  return out;
}
export function plantsOf(site, design) {
  if (design) {
    const trat = {}, parc = {}, reps = repsOf(design);
    for (const r of design.rows || []) for (const it of r.items || []) {
      if (it.t !== "plot") continue;
      const n = parseInt(it.plants !== undefined && it.plants !== "" && it.plants !== null ? it.plants : it.holes) || 0;
      const rp = reps.get(it) || 0;
      trat[it.code] = (trat[it.code] || 0) + n;
      parc[`${it.code}|${rp}`] = (parc[`${it.code}|${rp}`] || 0) + n;
    }
    // diseño por sectores: cada sector completo (plantas = ha × plantas por ha)
    for (const b of design.blocks || []) {
      const n = b.plants !== undefined && b.plants !== null && b.plants !== "" ? parseInt(b.plants) || 0
        : Math.round((parseFloat(b.ha) || 0) * (parseFloat(design.density) || 4666));
      const rp = parseInt(b.rep) || 0;
      trat[b.code] = (trat[b.code] || 0) + n;
      parc[`${b.code}|${rp}`] = (parc[`${b.code}|${rp}`] || 0) + n;
    }
    const order = (design.treatments || []).map((t) => t.code).filter((c) => c in trat);
    return { total: Object.values(trat).reduce((a, b) => a + b, 0), trat: Object.fromEntries(order.map((c) => [c, trat[c]])), parcela: parc,
      names: Object.fromEntries((design.treatments || []).map((t) => [t.code, t.name || ""])),
      colors: Object.fromEntries((design.treatments || []).map((t) => [t.code, t.color || ""])),
      reps: Array.from({ length: Math.max((design.reps || []).length, ...[...repsOf(design).values()].map((x) => x + 1)) },
        (_, i) => (design.reps || [])[i]?.name || ["Rep. I", "Rep. II", "Rep. III", "Rep. IV", "Rep. V", "Rep. VI"][i] || `Rep. ${i + 1}`) };
  }
  if ((site.trats || []).length && site.nreps) {
    const parc = {}, trat = {};
    for (const t of site.trats) for (let r = 0; r < site.nreps; r++) parc[`${t.code}|${r}`] = parseInt((site.pparc || {})[`${t.code}|${r}`]) || 0;
    for (const t of site.trats) { trat[t.code] = 0; for (let r = 0; r < site.nreps; r++) trat[t.code] += parc[`${t.code}|${r}`]; }
    const total = Object.values(trat).reduce((a, b) => a + b, 0);
    return { total: total || site.plants || 0, trat, parcela: parc, names: Object.fromEntries(site.trats.map((t) => [t.code, t.name])),
      colors: Object.fromEntries(site.trats.map((t, i) => [t.code, COLORS[i % COLORS.length]])),
      reps: Array.from({ length: site.nreps }, (_, r) => `Rep. ${r + 1}`) };
  }
  return { total: site.plants || 0, trat: {}, parcela: {}, names: {}, colors: {}, reps: [] };
}
export function parseTrats(text) {
  const out = [], seen = new Set();
  for (let line of String(text || "").split(/[;\n]+/)) {
    line = line.trim();
    if (!line) continue;
    const m = line.match(/^([^\s:=·]+)\s*[-·:=]?\s*(.*)$/);
    if (!seen.has(m[1].toUpperCase())) { seen.add(m[1].toUpperCase()); out.push({ code: m[1].trim(), name: m[2].trim() }); }
  }
  return out;
}
export const tratsText = (ts) => (ts || []).map((t) => `${t.code} ${t.name}`.trim()).join("\n");
const repName = (ri, pl) => pl.reps[+ri] || `Rep. ${+ri + 1}`;
export function unitLabel(key, pl) {
  if (!key.includes("|")) return key;
  const [c, r] = key.split("|");
  return `${c} · ${pl.reps[+r] || `Rep. ${+r + 1}`}`;
}
export const passKg = (p) => (["trat", "parcela"].includes(p.level) && Object.keys(p.kg_by || {}).length
  ? Math.round(Object.values(p.kg_by).reduce((a, b) => a + b, 0) * 1000) / 1000 : p.kg);
export const kgHa = (k, plants, pha) => (k === null || k === undefined || !plants ? null : Math.round(k / plants * pha * 10) / 10);
function passTratKg(p) {
  if (p.level === "trat") return { ...p.kg_by };
  const out = {};
  if (p.level === "parcela") for (const [k, v] of Object.entries(p.kg_by || {})) { const c = k.split("|")[0]; out[c] = Math.round(((out[c] || 0) + v) * 1000) / 1000; }
  return out;
}
// = cosecha.pass_plants: plantas de lo que se pesó (solo Regina → las plantas de Regina)
export function passPlants(p, pl) {
  const kb = Object.keys(p.kg_by || {});
  if (p.level === "trat" && kb.length) return kb.reduce((a, c) => a + (pl.trat[c] || 0), 0);
  if (p.level === "parcela" && kb.length) return kb.reduce((a, k) => a + (pl.parcela[k] || 0), 0);
  return pl.total;
}
export function series(site, design) {
  const pl = plantsOf(site, design), pha = site.plants_ha || PLANTS_HA;
  let acc = 0, accHa = 0, anyHa = false; const accT = {}, accP = {}, out = [];
  for (const p of site.passes.filter((x) => !x.deleted).sort((a, b) => a.date.localeCompare(b.date))) {
    const k = passKg(p);
    if (k === null || k === undefined) continue;
    acc += k;
    const trat = passTratKg(p), parc = p.level === "parcela" ? { ...p.kg_by } : {};
    for (const [c, v] of Object.entries(trat)) accT[c] = (accT[c] || 0) + v;
    for (const [c, v] of Object.entries(parc)) accP[c] = (accP[c] || 0) + v;
    const n = passPlants(p, pl);
    if (n) { accHa += k / n * pha; anyHa = true; }
    out.push({ date: p.date, level: p.level, kg: k, plants: n, kg_ha: kgHa(k, n, pha), acc_kg: Math.round(acc * 1000) / 1000,
      acc_kg_ha: anyHa ? Math.round(accHa * 10) / 10 : null,
      trat: Object.fromEntries(Object.entries(trat).map(([c, v]) => [c, { kg: v, kg_ha: kgHa(v, pl.trat[c], pha),
        acc_kg: Math.round(accT[c] * 1000) / 1000, acc_kg_ha: kgHa(accT[c], pl.trat[c], pha) }])),
      parcela: Object.fromEntries(Object.entries(parc).map(([c, v]) => [c, { kg: v, kg_ha: kgHa(v, pl.parcela[c], pha),
        acc_kg: Math.round(accP[c] * 1000) / 1000, acc_kg_ha: kgHa(accP[c], pl.parcela[c], pha) }])) });
  }
  return out;
}
export function parcelsCsv(site, design) {
  const pl = plantsOf(site, design), pha = site.plants_ha || PLANTS_HA;
  const kgP = {}, kgT = {};
  for (const p of site.passes.filter((x) => !x.deleted)) {
    if (p.level === "parcela") for (const [k, v] of Object.entries(p.kg_by || {})) kgP[k] = (kgP[k] || 0) + v;
    for (const [c, v] of Object.entries(passTratKg(p))) kgT[c] = (kgT[c] || 0) + v;
  }
  const f = (v) => (v === null || v === undefined ? "" : String(Math.round(v * 1000) / 1000).replace(".", ","));
  const rows = [["Ensayo", "Tratamiento", "Nombre", "Repetición", "Plantas", "Kg cosechados (por parcela)", "Kg/ha (por parcela)",
    "Kg cosechados (tratamiento)", "Kg/ha (tratamiento)", "Plantas por hectárea"]];
  const order = Object.keys(pl.trat).length ? Object.keys(pl.trat) : [...new Set(Object.keys(pl.parcela).map((k) => k.split("|")[0]))].sort();
  for (const c of order) {
    const keys = Object.keys(pl.parcela).filter((k) => k.split("|")[0] === c).sort((a, b) => +a.split("|")[1] - +b.split("|")[1]);
    for (const k of keys) rows.push([site.name, c, pl.names[c] || "", repName(k.split("|")[1], pl), pl.parcela[k], f(kgP[k]),
      f(kgHa(kgP[k], pl.parcela[k], pha)), f(kgT[c]), f(kgHa(kgT[c], pl.trat[c] || 0, pha)), String(Math.round(pha))]);
  }
  return toCsv(rows);
}
export function csv(site, design) {
  const pl = plantsOf(site, design);
  const f = (v) => (v === null || v === undefined ? "" : String(v).replace(".", ","));
  const rows = [["Ensayo", "Fecha", "Nivel", "Tratamiento", "Nombre", "Repetición", "Plantas", "Kg", "Kg/ha", "Kg acumulado", "Kg/ha acumulado"]];
  for (const r of series(site, design)) {
    rows.push([site.name, r.date, "ensayo", "", "", "", r.plants, f(r.kg), f(r.kg_ha), f(r.acc_kg), f(r.acc_kg_ha)]);
    for (const [c, v] of Object.entries(r.trat)) rows.push([site.name, r.date, "tratamiento", c, pl.names[c] || "", "", pl.trat[c] ?? "", f(v.kg), f(v.kg_ha), f(v.acc_kg), f(v.acc_kg_ha)]);
    for (const [k, v] of Object.entries(r.parcela)) { const [c, ri] = k.split("|"); rows.push([site.name, r.date, "parcela", c, pl.names[c] || "", repName(ri, pl), pl.parcela[k] ?? "", f(v.kg), f(v.kg_ha), f(v.acc_kg), f(v.acc_kg_ha)]); }
  }
  return toCsv(rows);
}
const toCsv = (rows) => rows.map((r) => r.map((x) => (/[;"\n]/.test(String(x)) ? `"${String(x).replace(/"/g, '""')}"` : x)).join(";")).join("\r\n") + "\r\n";
function designOf(s) {
  const ds = X?.designsCached?.() || [];
  return ds.find((d) => d.uid === s.design) || ds.find((d) => norm(d.name) === norm(s.name)) || null;
}
const norm = (t) => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
const fkg = (v) => (Math.round(v * 100) / 100).toString().replace(".", ",");
const fmil = (v) => Math.round(v).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".");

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
  const out = [], gone = new Set();             // gone: todos los uid que hay en Drive (también borrados)
  await Promise.all(files.filter((f) => f.name.endsWith(".json")).map(async (f) => {
    try {
      const s = JSON.parse(await (await X.download(f.id)).text());
      gone.add(s.uid);
      if (isOffSite(s)) { offEntry = { s: normalize({ ...s, kind: "off" }), id: f.id }; return; }
      if (!s.deleted) out.push({ s: normalize(s), id: f.id });
    } catch { /* dañado: se ignora */ }
  }));
  out.sort((a, b) => a.s.name.localeCompare(b.s.name));
  sites = out;
  setOff(offEntry?.s);
  X.status("");
  // los ensayos ya creados (no los predios) entran solos al calendario (= cosecha.preload)
  const wss = (X.workspaces?.() || []).filter((w) => w.profile !== "predio" && w.kind !== "predio");
  const names = new Set(out.map((e) => norm(e.s.name)));
  for (const w of wss) {
    const id = `ws-${String(w.code || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "")}`;
    if (gone.has(id) || names.has(norm(w.name))) continue;
    const des = (X.designsCached?.() || []).find((d) => d.ws === w.code);        // creado desde un diseño
    const nums = des ? des.rows.map((r) => (String(r.name).match(/\d+/) || [""])[0]).filter(Boolean) : [];
    const entry = { s: normalize({ uid: id, name: w.name || w.code, ws: w.code, color: COLORS[sites.length % COLORS.length], updated: now(),
      ...(des ? { design: des.uid, rows: nums.length > 1 ? `${nums[0]}-${nums[nums.length - 1]}` : nums[0] || "",
        place: des.place || "", sector: des.sector || "", riego: des.riego || "" } : {}) }), id: null };
    sites.push(entry); names.add(norm(w.name));
    try { await save(entry); } catch { /* se intenta la próxima vez */ }
  }
  sites.sort((a, b) => a.s.name.localeCompare(b.s.name));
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
  for (const id of ["crops", "app", "scout", "designs", "rowfix"]) if ($(id)) $(id).hidden = true;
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
        <label class="codate" title="Anotar que pasó otro día">Otro día <input type="date"></label>
        <button class="ghost comaybe" title="Marcar los días en que posiblemente pase la máquina">Posible…</button></div>`;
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
    row.querySelector(".comaybe").onclick = () => maybeDialog(e);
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
  const ps = s.passes.filter((p) => !p.deleted && !p.maybe);
  const des = designOf(s), pl = plantsOf(s, des);
  d.innerHTML = `<div class="muted small">La máquina vuelve cada ${s.every_min} a ${s.every_max} días.</div>`
    + (ps.length ? "" : `<p class="muted small">Aún no hay pasadas anotadas.</p>`);
  let prev = null;
  for (const p of ps) {
    const r = document.createElement("div");
    r.className = "copass";
    const k = passKg(p), kh = kgHa(k, passPlants(p, pl), s.plants_ha);
    r.innerHTML = `<span><b></b> <small class="muted"></small><br><em class="cokg"></em></span>
      <span><button class="ghost cokgbtn">Kilos</button> <label class="codate" title="Cambiar la fecha de esta pasada">Fecha <input type="date" class="comove"></label> <button class="ghost codel">Quitar</button></span>`;
    r.querySelector("b").textContent = long(p.date);
    r.querySelector("small").textContent = prev ? `· ${diff(p.date, prev)} día${diff(p.date, prev) === 1 ? "" : "s"} después` : "";
    if (s.no_kg) r.querySelector(".cokgbtn").remove();
    r.querySelector(".cokg").textContent = s.no_kg ? "pasó la máquina" : k !== null && k !== undefined
      ? `${fkg(k)} kg${kh !== null ? ` · ${fkg(kh)} kg/ha` : ""}${{ trat: " · por tratamiento", parcela: " · por parcela" }[p.level] || ""}` : "sin pesar";
    prev = p.date;
    if (!s.no_kg) r.querySelector(".cokgbtn").onclick = () => weightDialog(e, p.uid);
    const mv = r.querySelector(".comove");
    mv.value = p.date; mv.max = todayIso();
    mv.onchange = async () => {
      if (!mv.value || mv.value === p.date) return;
      if (!movePass(s, p.uid, mv.value)) { alert("Ese día ya tiene una pasada anotada."); mv.value = p.date; return; }
      render(); await save(e); render();
    };
    r.querySelector(".codel").onclick = async () => {
      if (!confirm(`¿Quitar la pasada del ${long(p.date)}?`)) return;
      removePass(s, p.uid); render(); await save(e); render();
    };
    d.appendChild(r);
  }
  if (!s.no_kg) d.appendChild(yieldBlock(s, des, pl));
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

// Posible pasada: uno o varios días (p. ej. jue o vie); la próxima se calcula desde ellos.
function maybeDialog(e, preset = null) {
  const s = e.s, dlg = $("coday"), today = todayIso();
  $("codaytitle").textContent = `Posible pasada · ${s.name}`;
  $("codayhint").hidden = true;
  const have = new Set(maybeDates(s));
  const sel = new Set(preset ? [preset, ...have] : have);
  const body = $("codaybody");
  const paint = () => {
    body.innerHTML = `<p class="muted small" style="width:100%">Marque los días en que posiblemente pase la máquina. Se ven con un círculo tenue y punteado; al confirmar el día real, los otros se borran.</p>`;
    for (let i = -1; i < 9; i++) {
      const d = addDays(today, i), b = document.createElement("button");
      b.className = "chip" + (sel.has(d) ? " on" : "");
      b.style.setProperty("--c", s.color);
      b.innerHTML = `<i></i><span></span>`;
      b.querySelector("span").textContent = i === 0 ? `hoy (${short(d)})` : i === 1 ? `mañana (${short(d)})` : long(d);
      b.onclick = () => { sel.has(d) ? sel.delete(d) : sel.add(d); paint(); };
      body.appendChild(b);
    }
    const bar = document.createElement("div");
    bar.className = "dsadd"; bar.style.width = "100%";
    bar.innerHTML = `<button class="primary">Guardar posibles</button>`;
    bar.querySelector("button").onclick = async () => {
      for (const p of s.passes) if (p.maybe && !p.deleted && have.has(p.date) && !sel.has(p.date)) { p.deleted = true; p.updated = now(); }
      addMaybe(s, [...sel].filter((d) => !have.has(d)));
      dlg.close(); render(); await save(e); render();
    };
    body.appendChild(bar);
  };
  paint();
  dlg.showModal();
}

async function mark(e, date) {
  const p = addPass(e.s, date);
  $("comsg").textContent = `Pasada anotada: ${e.s.name} · ${long(date)}`;
  render();
  await save(e);
  render();
  if (!e.s.no_kg) weightDialog(e, p.uid);       // ensayo sin kilos: solo la pasada
}

// Kilos de una pasada: de todo el ensayo, por tratamiento o por parcela.
let chartMode = "pass";
// Kilos por parcela: una tabla tratamientos × repeticiones (las plantas de cada parcela, abajo del casillero).
function parcelGrid(pl, vals) {
  const trats = Object.keys(pl.trat).length ? Object.keys(pl.trat) : [...new Set(Object.keys(pl.parcela).map((k) => k.split("|")[0]))];
  const reps = [...new Set(Object.keys(pl.parcela).map((k) => +k.split("|")[1]))].sort((a, b) => a - b);
  let h = `<div class="cogrid cokgrid" style="grid-template-columns:auto repeat(${reps.length}, minmax(58px, 1fr))"><b></b>${reps.map((r) => `<b>${esc(pl.reps[r] || `Rep. ${r + 1}`)}</b>`).join("")}`;
  for (const c of trats) {
    h += `<span title="${esc(pl.names[c] || "")}">${esc(c)}<small>${esc(pl.names[c] || "")}</small></span>`;
    for (const r of reps) {
      const k = `${c}|${r}`;
      if (!(k in pl.parcela)) { h += "<i></i>"; continue; }
      const v = vals[k] === null || vals[k] === undefined ? "" : String(vals[k]).replace(".", ",");
      h += `<label><input data-k="${esc(k)}" inputmode="decimal" placeholder="kg" value="${esc(v)}"><small>${pl.parcela[k]} pl.</small></label>`;
    }
  }
  return h + "</div>";
}

function weightDialog(e, puid) {
  const s = e.s, p = s.passes.find((x) => x.uid === puid);
  if (!p) return;
  const des = designOf(s), pl = plantsOf(s, des);
  let level = p.level || "total";
  const vals = level === "total" ? { total: p.kg } : { ...p.kg_by };
  const dlg = $("coweight");
  const keep = () => dlg.querySelectorAll("input[data-k]").forEach((i) => { vals[i.dataset.k] = i.value; });
  const paint = () => {
    const isVar = (des && des.term === "var"), blk = (pl.reps || []).some((r) => /bloque/i.test(r || ""));
    const levels = [["total", "Todo el ensayo"], ...(Object.keys(pl.trat).length ? [["trat", isVar ? "Por variedad" : "Por tratamiento"],
      ["parcela", `${isVar ? "Variedad" : "Tratamiento"} × ${blk ? "bloque" : "repetición"}`]] : [])];
    let keys;
    if (level === "total") keys = [["total", `Todo el ensayo (${pl.total} plantas)`]];
    else if (level === "trat") keys = Object.entries(pl.trat).map(([c, n]) => [c, `${c} ${pl.names[c] || ""} (${n} plantas)`]);
    else keys = Object.entries(pl.parcela).sort((a, b) => Object.keys(pl.trat).indexOf(a[0].split("|")[0]) - Object.keys(pl.trat).indexOf(b[0].split("|")[0])
      || +a[0].split("|")[1] - +b[0].split("|")[1]).map(([k, n]) => [k, `${unitLabel(k, pl)} (${n} plantas)`]);
    $("coweightbody").innerHTML = `<div class="muted small">${esc(long(p.date))} · ${esc(s.name)}${pl.total ? "" : " · sin plantas para el kg/ha: enlace el ensayo a su diseño o anote sus plantas"}</div>
      ${Object.keys(pl.trat).length ? "" : `<p class="muted small">Para pesar por tratamiento y repetición: <b>Editar ensayo</b> › elija su diseño o anote sus tratamientos y repeticiones.</p>`}
      <div class="cochips">${levels.map(([k, n]) => `<button type="button" class="chip${k === level ? " on" : ""}" style="--c:#1F3B2D" data-l="${k}"><span>${n}</span></button>`).join("")}</div>
      ${level === "parcela" ? parcelGrid(pl, vals) : `<div class="cokgs">${keys.map(([k, n]) => `<label>${esc(n)}<input data-k="${esc(k)}" inputmode="decimal" placeholder="kg"
        value="${vals[k] === null || vals[k] === undefined ? "" : esc(String(vals[k]).replace(".", ","))}"></label>`).join("")}</div>`}`;
    dlg.querySelectorAll("[data-l]").forEach((b) => (b.onclick = () => { keep(); level = b.dataset.l; paint(); }));
  };
  paint();
  $("coweightform").onsubmit = async (ev) => {
    ev.preventDefault();
    keep();
    const want = level === "total" ? null : new Set(Object.keys(level === "trat" ? pl.trat : pl.parcela));
    p.level = level;
    p.kg = level === "total" ? kg(vals.total) : null;
    p.kg_by = level === "total" ? {} : Object.fromEntries(Object.entries(vals).filter(([k]) => want.has(k)).map(([k, v]) => [k, kg(v)]).filter(([, v]) => v !== null));
    p.updated = now(); s.updated = now();
    dlg.close();
    open_ = s.uid;
    render();
    await save(e);
    render();
  };
  $("coweightskip").onclick = () => dlg.close();
  $("coweightnokg").onclick = async () => {        // no se pesa: solo importan las pasadas
    s.no_kg = true; s.updated = now();
    dlg.close();
    $("comsg").textContent = `${s.name}: sin kilos, solo las pasadas (se cambia al editar el ensayo)`;
    render(); await save(e); render();
  };
  dlg.showModal();
}

// Rendimiento: acumulado del ensayo y de cada tratamiento, la curva por fecha y la planilla.
function yieldBlock(s, des, pl) {
  const box = document.createElement("div");
  box.className = "coyield";
  const ser = series(s, des);
  box.innerHTML = `<div class="label">RENDIMIENTO</div><div class="muted small">${pl.total} plantas (${des ? `diseño «${esc(des.name)}»` : Object.keys(pl.trat).length ? `${Object.keys(pl.trat).length} tratamientos × ${pl.reps.length} repeticiones` : s.plants ? "anotadas" : "sin plantas"}) · ${fmil(s.plants_ha)} plantas/ha</div>`;
  const exp = () => {
    const bar = document.createElement("div");
    bar.className = "dsadd";
    bar.innerHTML = (ser.length ? `<button class="ghost" data-x="c">⬇ Cosecha por fecha (CSV)</button>` : "")
      + (Object.keys(pl.parcela).length ? `<button class="ghost" data-x="p">⬇ Ensayo: tratamientos, repeticiones y plantas (CSV)</button>` : "");
    bar.querySelectorAll("button").forEach((b) => (b.onclick = () => {
      const p = b.dataset.x === "p";
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob(["\ufeff" + (p ? parcelsCsv(s, des) : csv(s, des))], { type: "text/csv" }));
      a.download = `${s.name} · ${p ? "parcelas" : "cosecha"}.csv`;
      document.body.appendChild(a); a.click(); a.remove();
    }));
    return bar;
  };
  if (!ser.length) {
    box.insertAdjacentHTML("beforeend", `<p class="muted small">Anote los kilos de cada pasada para ver la curva de cosecha.</p>`);
    box.appendChild(exp());
    return box;
  }
  const last = ser[ser.length - 1], acc = {};
  for (const r of ser) Object.assign(acc, r.trat);
  box.insertAdjacentHTML("beforeend", `<div class="coacc">Acumulado: <b>${fkg(last.acc_kg)} kg</b>${last.acc_kg_ha !== null ? ` · <b>${fkg(last.acc_kg_ha)} kg/ha</b>` : ""}</div>`
    + Object.entries(acc).map(([c, v]) => `<div class="maptr"><i style="background:${pl.colors[c] || "#6E7E75"}"></i><b>${esc(c)}</b><span>${esc(pl.names[c] || "")}</span>
      <em>${fkg(v.acc_kg)} kg${v.acc_kg_ha !== null ? ` · ${fkg(v.acc_kg_ha)} kg/ha` : ""}</em></div>`).join("")
    + `<div class="cochips" style="margin-top:8px"><button class="chip${chartMode === "pass" ? " on" : ""}" style="--c:#1F3B2D" data-m="pass"><span>Por pasada</span></button>
      <button class="chip${chartMode === "acc" ? " on" : ""}" style="--c:#1F3B2D" data-m="acc"><span>Acumulado</span></button></div>`
    + chartSvg(ser, pl));
  box.querySelectorAll("[data-m]").forEach((b) => (b.onclick = () => { chartMode = b.dataset.m; open_ = s.uid; render(); }));
  box.appendChild(exp());
  return box;
}

function chartSvg(ser, pl) {
  const key = chartMode === "acc" ? "acc_kg_ha" : "kg_ha";
  const lines = [["Ensayo", "#1F3B2D", ser.filter((r) => r[key] !== null).map((r) => [r.date, r[key]]), 2.6]];
  for (const c of Object.keys(pl.trat)) {
    const pts = ser.filter((r) => r.trat[c] && r.trat[c][key] !== null).map((r) => [r.date, r.trat[c][key]]);
    if (pts.length) lines.push([c, pl.colors[c] || "#6E7E75", pts, 1.6]);
  }
  const all = lines.flatMap((l) => l[2]);
  if (!all.length) return "";
  const W = 520, H = 220, Lm = 48, B = 26, T = 12, R = 10;
  const dates = [...new Set(all.map((p) => p[0]))].sort();
  const d0 = parse(dates[0]), span = Math.max(1, diff(dates[dates.length - 1], dates[0]));
  const vmax = Math.max(...all.map((p) => p[1])) || 1;
  const x = (d) => Lm + (parse(d) - d0) / 86400000 / span * (W - Lm - R), y = (v) => H - B - v / vmax * (H - B - T) * .95;
  let g = "";
  for (let i = 0; i <= 4; i++) {
    const v = vmax * i / 4, yy = y(v);
    g += `<line x1="${Lm}" x2="${W - R}" y1="${yy}" y2="${yy}" stroke="#1F3B2D" stroke-opacity=".1"/><text x="${Lm - 6}" y="${yy + 4}" text-anchor="end" font-size="10" fill="#6E7E75">${fmil(v)}</text>`;
  }
  for (const d of dates) g += `<text x="${x(d)}" y="${H - 8}" text-anchor="middle" font-size="10" fill="#6E7E75">${+d.slice(8)}/${+d.slice(5, 7)}</text>`;
  for (const [name, col, pts, w] of lines) {
    g += `<polyline fill="none" stroke="${col}" stroke-width="${w}" points="${pts.map(([d, v]) => `${x(d)},${y(v)}`).join(" ")}"><title>${esc(name)}</title></polyline>`;
    g += pts.map(([d, v]) => `<circle cx="${x(d)}" cy="${y(v)}" r="3.2" fill="${col}"><title>${esc(name)} · ${esc(d)} · ${fkg(v)} kg/ha</title></circle>`).join("");
  }
  return `<svg class="cochart" viewBox="0 0 ${W} ${H}"><text x="${Lm}" y="10" font-size="10" fill="#6E7E75">kg/ha${chartMode === "acc" ? " acumulado" : ""} · línea gruesa = todo el ensayo</text>${g}</svg>`;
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
    for (const d of maybeDates(s)) put(d, s, "maybe");
    const w = nextWindow(s);
    if (w) for (let d = w[0]; d <= w[1]; d = addDays(d, 1)) if (!isOff(d)) put(d, s, "next");
  }
  const cal = $("cocal");
  cal.innerHTML = DAYS.map((d) => `<div class="codow">${d}</div>`).join("");
  for (let d = start; ; d = addDays(d, 1)) {
    const inMonth = parse(d).getUTCMonth() + 1 === m;
    if (!inMonth && d > first && wday(d) === 0) break;
    const cell = document.createElement("button");
    cell.className = "coday" + (inMonth ? "" : " out") + (d === today ? " today" : "") + (isOff(d) ? " off" : "");
    if (isOff(d)) cell.title = `Sin cosecha${offReason(d) ? `: ${offReason(d)}` : ""}`;
    const ms = marks.get(d) || [];
    const nexts = ms.filter(([, k]) => k === "next"), done = ms.filter(([, k]) => k === "pass" || k === "maybe");
    cell.innerHTML = `<span>${parse(d).getUTCDate()}</span>`
      + (isOff(d) ? `<small class="cooff">${offReason(d) === "Lluvia" ? "🌧" : "⛔"} sin cosecha</small>` : "")
      + (nexts.length ? `<div class="conext">${nexts.map(([s]) => `<i style="background:${s.color}" title="Le toca: ${esc(s.name)}"></i>`).join("")}</div>` : "")
      + (done.length ? `<div class="codone">${done.map(([s, k]) => k === "maybe"
        ? `<b class="maybe" style="background:${s.color}40;border-color:${s.color}" title="Posible pasada: ${esc(s.name)}"></b>`
        : `<b style="background:${s.color}" title="Pasó: ${esc(s.name)}"></b>`).join("")}</div>` : "");
    cell.onclick = () => dayDialog(d);
    cal.appendChild(cell);
  }
  $("coleg").innerHTML = `<span class="muted small"><b class="dot"></b> pasó la máquina · <b class="dot maybe"></b> posible pasada · <i class="band"></i> le toca (2 a 3 días después) · <i class="offsq"></i> sin cosecha (no cuenta)</span>`
    + sites.map(({ s }) => `<span><i style="background:${s.color}"></i>${esc(s.name)}</span>`).join("");
}

function dayDialog(d) {
  const dlg = $("coday");
  $("codaytitle").textContent = long(d)[0].toUpperCase() + long(d).slice(1);
  $("codayhint").hidden = false;
  const body = $("codaybody");
  body.innerHTML = "";
  // día sin cosecha: lluvia, orden de jefatura… (vale para todos los ensayos)
  const offBox = document.createElement("div");
  offBox.className = "cooffbox";
  if (isOff(d)) {
    offBox.innerHTML = `<b>Sin cosecha${offReason(d) ? ` · ${esc(offReason(d))}` : ""}</b> <span class="muted small">no cuenta para la próxima pasada</span> <button class="ghost">Quitar</button>`;
    offBox.querySelector("button").onclick = () => setOffDay(d, "", dlg);
  } else {
    offBox.innerHTML = `<span class="muted small">¿No trabajan las máquinas este día?</span>`
      + ["Lluvia", "Orden de jefatura", "Otro"].map((r) => `<button class="ghost" data-r="${r}">${r === "Lluvia" ? "🌧 " : r === "Orden de jefatura" ? "⛔ " : ""}${r}</button>`).join("");
    offBox.querySelectorAll("button").forEach((b) => (b.onclick = () => setOffDay(d, b.dataset.r, dlg)));
  }
  body.appendChild(offBox);
  for (const e of sites) {
    const s = e.s, did = passDates(s).includes(d), w = nextWindow(s), due = w && w[0] <= d && d <= w[1];
    const b = document.createElement("button");
    b.className = did ? "chip on" : "chip";
    b.style.setProperty("--c", s.color);
    b.innerHTML = `<i></i><span></span>`;
    b.querySelector("span").textContent = `${s.name}${did ? " · pasó ✓" : due ? " · le toca" : ""}`;
    b.title = did ? "Kilos, cambiar fecha o quitar esta pasada" : "Anotar que pasó la máquina este día";
    b.disabled = !did && d > todayIso();
    b.onclick = async () => {
      if (did) { passMenu(e, s.passes.find((p) => !p.deleted && !p.maybe && p.date === d), b.parentElement); return; }
      dlg.close(); await mark(e, d);
    };
    const wrap = document.createElement("div");
    wrap.className = "codayrow";
    wrap.appendChild(b);
    if (!did) {
      const isMaybe = maybeDates(s).includes(d);
      const m = document.createElement("button");
      m.className = "chip maybe" + (isMaybe ? " on" : "");
      m.style.setProperty("--c", s.color);
      m.innerHTML = `<i></i><span>${isMaybe ? "posible ✓" : "posible"}</span>`;
      m.title = "Posiblemente pase la máquina este día";
      m.onclick = async () => {
        if (isMaybe) { for (const p of s.passes) if (p.maybe && !p.deleted && p.date === d) { p.deleted = true; p.updated = now(); } s.updated = now(); }
        else addMaybe(s, [d]);
        dlg.close(); render(); await save(e); render();
      };
      wrap.appendChild(m);
    }
    body.appendChild(wrap);
  }
  if (!sites.length) body.innerHTML = `<p class="muted">Sin ensayos.</p>`;
  dlg.showModal();
}

// Una pasada ya anotada: kilos, otra fecha o quitarla (se abre debajo de su botón).
function passMenu(e, p, host) {
  if (!p) return;
  host.parentElement.querySelectorAll(".copassmenu").forEach((x) => x.remove());
  const m = document.createElement("div");
  m.className = "copassmenu";
  m.innerHTML = `<button class="ghost" data-a="kg">Kilos</button>
    <label class="codate">Cambiar fecha <input type="date" value="${p.date}" max="${todayIso()}"></label>
    <button class="ghost danger" data-a="rm">Quitar pasada</button>`;
  if (e.s.no_kg) m.querySelector('[data-a="kg"]').remove();
  else m.querySelector('[data-a="kg"]').onclick = () => { $("coday").close(); weightDialog(e, p.uid); };
  m.querySelector('[data-a="rm"]').onclick = async () => {
    $("coday").close(); removePass(e.s, p.uid); render(); await save(e); render();
  };
  m.querySelector("input").onchange = async (ev) => {
    const nd = ev.target.value;
    if (!nd || nd === p.date) return;
    if (!movePass(e.s, p.uid, nd)) { alert("Ese día ya tiene una pasada anotada."); return; }
    $("coday").close(); render(); await save(e); render();
  };
  host.after(m);
}

async function setOffDay(d, reason, dlg) {
  offEntry ||= { s: normalize({ uid: OFF_UID, kind: "off", name: "Días sin cosecha", weekdays: [], passes: [] }), id: null };
  const on = toggleOffDay(offEntry.s, d, reason);
  setOff(offEntry.s);
  dlg?.close();
  $("comsg").textContent = on ? `${long(d)}: sin cosecha (${reason.toLowerCase()}) · se corrió la próxima pasada` : `${long(d)}: vuelve a contar`;
  render();
  await save(offEntry);
  setOff(offEntry.s);
  render();
}

function editSite(e) {
  const s = e ? e.s : normalize({ name: "", color: COLORS[sites.length % COLORS.length] });
  const dlg = $("coedit");
  $("coedittitle").textContent = e ? "Ensayo" : "Nuevo ensayo";
  for (const k of ["name", "rows", "place", "sector", "riego", "every_min", "every_max", "plants_ha", "plants"]) $(`co_${k}`).value = s[k] || (k === "plants" ? "" : s[k] ?? "");
  // diseño enlazado, o tratamientos × repeticiones con las plantas de cada parcela
  const ds = (X?.designsCached?.() || []).filter((d) => !d.deleted);
  const auto = ds.find((d) => norm(d.name) === norm(s.name));
  $("co_design").innerHTML = `<option value="">${auto ? `Automático: «${esc(auto.name)}» (mismo nombre)` : "Sin diseño"}</option>`
    + ds.map((d) => `<option value="${esc(d.uid)}"${d.uid === s.design ? " selected" : ""}>${esc(d.name)}</option>`).join("");
  $("co_trats").value = tratsText(s.trats);
  $("co_no_kg").checked = !!s.no_kg;
  $("co_nreps").value = s.nreps || "";
  $("co_pp").value = "";
  let pp = { ...(s.pparc || {}) };
  const grid = () => {
    const box = $("co_grid"), ts = parseTrats($("co_trats").value), n = Math.min(30, parseInt($("co_nreps").value) || 0);
    for (const inp of box.querySelectorAll("input")) if (inp.value.trim() !== "") pp[inp.dataset.k] = parseInt(inp.value) || 0;
    if (!ts.length || !n) { box.innerHTML = ""; return; }
    box.style.gridTemplateColumns = `auto repeat(${n}, minmax(44px, 1fr)) auto`;
    let h = `<b></b>${Array.from({ length: n }, (_, r) => `<b>R${r + 1}</b>`).join("")}<b>Total</b>`;
    for (const t of ts) {
      let tot = 0;
      h += `<span title="${esc(t.name)}">${esc(t.code)}</span>`;
      for (let r = 0; r < n; r++) { const k = `${t.code}|${r}`, v = pp[k] ?? ""; tot += parseInt(v) || 0; h += `<input data-k="${esc(k)}" type="number" min="0" value="${v}">`; }
      h += `<em>${tot}</em>`;
    }
    box.innerHTML = h;
    box.querySelectorAll("input").forEach((i) => (i.oninput = () => { pp[i.dataset.k] = parseInt(i.value) || 0; }));
    box.querySelectorAll("input").forEach((i) => (i.onchange = grid));
  };
  const showStruct = () => { $("co_struct").hidden = !!($("co_design").value || auto); };
  $("co_design").onchange = showStruct;
  $("co_trats").onchange = grid; $("co_nreps").onchange = grid;
  $("co_ppall").onclick = () => {
    const v = parseInt($("co_pp").value);
    if (!(v >= 0)) return;
    for (const t of parseTrats($("co_trats").value)) for (let r = 0; r < (parseInt($("co_nreps").value) || 0); r++) pp[`${t.code}|${r}`] = v;
    $("co_grid").innerHTML = ""; grid();
  };
  grid(); showStruct();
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
      every_min: parseInt(v("every_min")) || 2, every_max: parseInt(v("every_max")) || 3, color, updated: now(),
      plants_ha: parseFloat(v("plants_ha").replace(",", ".")) || PLANTS_HA, plants: parseInt(v("plants")) || 0, no_kg: $("co_no_kg").checked });
    grid();
    const ts = parseTrats($("co_trats").value), nr = parseInt(v("nreps")) || 0;
    const keep = new Set(ts.flatMap((t) => Array.from({ length: nr }, (_, r) => `${t.code}|${r}`)));
    Object.assign(s, { design: $("co_design").value, trats: ts, nreps: nr,
      pparc: Object.fromEntries(Object.entries(pp).filter(([k]) => keep.has(k))) });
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

export function refresh() { if (!$("cosecha").hidden) render(); }

export function init() {
  $("conew").onclick = () => editSite(null);
  $("cosync").onclick = async () => { try { await loadAll(); render(); $("comsg").textContent = "Al día ✓"; } catch (e) { $("comsg").textContent = e.message; } };
  $("coprev").onclick = () => { let [y, m] = month; m--; if (m < 1) { y--; m = 12; } month = [y, m]; renderMonth(); };
  $("conext").onclick = () => { let [y, m] = month; m++; if (m > 12) { y++; m = 1; } month = [y, m]; renderMonth(); };
  $("codayclose").onclick = () => $("coday").close();
  $("coeditclose").onclick = () => $("coedit").close();
}
