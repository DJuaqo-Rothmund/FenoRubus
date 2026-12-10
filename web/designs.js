// AeonCrop Web · Diseño de ensayos (= ui/design_ui.py de la app): hileras con sus tramos —parcelas de
// cada tratamiento y repetición, libres, vacíos, chicotes y drenajes— y el plano «Mapeo en metros».
// Los diseños son los mismos de la app: «AeonCrop/Diseños de ensayos/<uid>.json» en Drive. El plano
// lo dibuja el mismo código Python (trial_design.py) con Pyodide, así sale idéntico al del celular.
import { py } from "./pdf.js";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const PALETTE = ["#2E9E7A", "#C0563B", "#D08A2E", "#5B6FB8", "#C0457A", "#6E9A3A", "#4E7894", "#8A5BB0",
  "#B5893A", "#3A8F9E", "#A34E4E", "#5C8A5C"];
const REP_COLORS = ["#2E9E7A", "#C0563B", "#5B5FC7", "#D08A2E", "#C0457A", "#3A8F9E"];
const REP_NAMES = ["Rep. I", "Rep. II", "Rep. III", "Rep. IV", "Rep. V", "Rep. VI"];
const GAP = { borde: "Borde (fuera del estudio)", sinplanta: "Sin planta", vacio: "Vacío", libre: "Libre", chicote: "Chicote" };
const TERMS = { trat: ["Tratamiento", "Tratamientos"], var: ["Variedad", "Variedades"] };
const term = (d, pl = false) => TERMS[d.term || "trat"][pl ? 1 : 0];
const usePol = (d) => d.unit === "polines";
// Lo anotado (hoyos, o polines con decimales) ↔ hoyos guardados.
const toHoles = (d, v) => (usePol(d) ? Math.max(0, Math.round(num(v) * d.per_polin)) : Math.max(0, Math.round(num(v))));
const fromHoles = (d, h) => (usePol(d) ? fmt(Math.round((parseInt(h) || 0) / d.per_polin * 100) / 100) : String(parseInt(h) || 0));
const unitName = (d) => (usePol(d) ? "polines" : "hoyos");
const DIR = "Diseños de ensayos";

let X = null;                // {api, list, folder, download, upload, updateFile, status}
let designs = [];            // [{d, id (archivo en Drive)}]
let cur = null;              // diseño abierto
let rowI = 0;
let drawTimer = null, saveTimer = null, drawSeq = 0;

const now = () => new Date().toISOString().replace("Z", "").slice(0, 23);
const uid = () => Math.random().toString(16).slice(2, 14);
const fmt = (v) => (Math.round(v * 100) / 100).toString().replace(".", ",");
const num = (s) => { const v = parseFloat(String(s ?? "").replace(",", ".")); return Number.isFinite(v) ? v : 0; };

function normalize(d) {
  d.spacing = num(d.spacing) || 0.35;
  d.color_by = d.color_by === "rep" ? "rep" : "trat";
  d.term = d.term === "var" ? "var" : "trat";
  d.unit = d.unit === "polines" ? "polines" : "plantas";
  d.per_polin = Math.max(1, parseInt(d.per_polin) || 13);
  d.head = ["N", "S", "E", "O"].includes(d.head) ? d.head : "";
  d.flip = !!d.flip;
  d.sector = String(d.sector ?? "").trim(); d.riego = String(d.riego ?? "").trim();
  d.treatments ||= []; d.reps = (d.reps && d.reps.length ? d.reps : [{}]);
  d.reps.forEach((r, i) => { r.name ||= REP_NAMES[i] || `Rep. ${i + 1}`; r.style ||= ["solid", "dashed", "dotted"][i % 3]; r.color ||= REP_COLORS[i % REP_COLORS.length]; });
  d.treatments.forEach((t, i) => { t.color ||= PALETTE[i % PALETTE.length]; t.name ??= ""; });
  d.rows ||= [];
  // por sectores: cada parcela es un sector completo (= trial_design.normalize)
  d.layout = d.layout === "sectores" ? "sectores" : "hileras";
  d.density = num(d.density) || 4666;
  d.blocks = (d.blocks || []).filter((b) => b && b.sid).map((b) => ({ ...b, sid: String(b.sid), code: String(b.code || ""),
    rep: Math.max(0, parseInt(b.rep) || 0), ha: Math.max(0, num(b.ha) || 0), name: String(b.name || b.sid),
    plants: b.plants !== undefined && b.plants !== null && b.plants !== "" ? parseInt(b.plants) : Math.round((num(b.ha) || 0) * d.density) }));
  return d;
}
const isSectors = (d) => d && d.layout === "sectores";
const secKey = (sid) => { const m = /E(\d+)-S(\d+)/.exec(sid || ""); return m ? [+m[1], +m[2]] : [0, 0]; };
function setBlock(d, sec, code, rep) {
  d.blocks = d.blocks.filter((b) => b.sid !== sec.id);
  d.blocks.push({ sid: sec.id, name: sec.nombre || sec.id, ha: +sec.ha || 0, code, rep });
  d.blocks.sort((a, b) => { const [ea, sa] = secKey(a.sid), [eb, sb] = secKey(b.sid); return ea - eb || sa - sb; });
  normalize(d);
}
const planCache = new Map();
async function predioPlan(code) {
  code = String(code || "AM").toUpperCase();
  if (!planCache.has(code)) {
    const r = await fetch(`maps/${code}.json`).catch(() => null);
    planCache.set(code, r && r.ok ? await r.json() : null);
  }
  return planCache.get(code);
}
let secSel = null;
// El mapa de sectores del predio con los del ensayo pintados (en vez del plano de hileras).
async function drawSectors() {
  const d = cur, plan = await predioPlan(d.place);
  const box = $("dsplan");
  if (!plan) { box.innerHTML = `<p class="warn small">No hay mapa de sectores del predio «${esc(d.place || "")}». Anote el código del predio (p. ej. AM) en «Lugar o predio».</p>`; return; }
  const H = plan.h, cols = Object.fromEntries(d.treatments.map((t) => [t.code, t.color]));
  const byId = Object.fromEntries(d.blocks.map((b) => [b.sid, b]));
  let [x0, y0, x1, y1] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const s of plan.sectors) for (const part of s.parts) for (let i = 0; i < part.length; i += 2) {
    x0 = Math.min(x0, part[i]); x1 = Math.max(x1, part[i]); y0 = Math.min(y0, part[i + 1]); y1 = Math.max(y1, part[i + 1]);
  }
  const pad = Math.max(x1 - x0, y1 - y0) * 0.03, fs = Math.max(x1 - x0, y1 - y0) / 45;
  let svg = `<svg viewBox="${x0 - pad} ${H - y1 - pad} ${x1 - x0 + 2 * pad} ${y1 - y0 + 2 * pad}" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;cursor:pointer">`;
  for (const s of plan.sectors) {
    const b = byId[s.id];
    let big = s.parts[0];
    for (const part of s.parts) {
      if (part.length > big.length) big = part;
      const p = part.reduce((acc, v, i) => acc + (i % 2 ? `,${(H - v).toFixed(1)}` : `${i ? "L" : "M"}${v.toFixed(1)}`), "") + "Z";
      svg += `<path d="${p}" fill="${b ? cols[b.code] || "#888" : "#E6E8E3"}" stroke="${secSel === s.id ? "#A8184A" : "#FFFFFF"}"
        stroke-width="${secSel === s.id ? fs / 3 : fs / 10}" data-id="${s.id}"><title>${esc(s.nombre)}</title></path>`;
    }
    let cx = 0, cy = 0;
    for (let i = 0; i < big.length; i += 2) { cx += big[i]; cy += big[i + 1]; }
    cx /= big.length / 2; cy /= big.length / 2;
    const multi = d.reps.length > 1;
    const t = b ? `${b.code}${multi ? " R" + (b.rep + 1) : ""}` : `${s.equipo}-${s.sector}`;
    svg += `<text x="${cx}" y="${H - cy}" text-anchor="middle" dominant-baseline="middle" font-size="${fs * .75}"
      font-weight="${b ? 700 : 400}" fill="${b ? "#fff" : "#6E7E75"}" pointer-events="none">${esc(t)}</text>`;
  }
  box.innerHTML = svg + "</svg>";
  box.querySelectorAll("path").forEach((p) => (p.onclick = () => { secSel = p.dataset.id; renderSectorsPanel(); drawSectors(); }));
}
async function renderSectorsPanel() {
  const d = cur, plan = await predioPlan(d.place);
  const sec = plan && plan.sectors.find((s) => s.id === secSel);
  const pick = $("dssecpick");
  if (!sec) { pick.innerHTML = ""; }
  else if (!d.treatments.length) { pick.innerHTML = `<p class="warn small">Primero agregue los ${esc(term(d, true).toLowerCase())}.</p>`; }
  else {
    const b = d.blocks.find((x) => x.sid === sec.id);
    const st = { code: b ? b.code : d.treatments[0].code, rep: b ? b.rep : 0 };
    const paint = () => {
      pick.innerHTML = `<div class="sepbox"><div class="sephead"><b>${esc(sec.nombre)}</b> · ${String(sec.ha ?? "?").replace(".", ",")} ha · ${sec.hileras ?? "?"} hileras</div>
        <div class="cochips">${d.treatments.map((t) => `<button class="chip${t.code === st.code ? " on" : ""}" style="--c:${t.color}" data-c="${esc(t.code)}"><span>${esc(t.code)}${t.name ? " · " + esc(t.name) : ""}</span></button>`).join("")}</div>
        ${d.reps.length > 1 ? `<div class="cochips">${d.reps.map((r, i) => `<button class="chip${i === st.rep ? " on" : ""}" style="--c:#1F3B2D" data-r="${i}"><span>${esc(r.name)}</span></button>`).join("")}</div>` : ""}
        <div class="dsadd">${b ? `<button class="ghost danger" id="dssecdel">Quitar del ensayo</button>` : ""}<button class="primary" id="dssecok">Guardar</button></div></div>`;
      pick.querySelectorAll("[data-c]").forEach((x) => (x.onclick = () => { st.code = x.dataset.c; paint(); }));
      pick.querySelectorAll("[data-r]").forEach((x) => (x.onclick = () => { st.rep = +x.dataset.r; paint(); }));
      $("dssecok").onclick = () => { setBlock(d, sec, st.code, st.rep); secSel = null; changed(); };
      if ($("dssecdel")) $("dssecdel").onclick = () => { d.blocks = d.blocks.filter((x) => x.sid !== sec.id); secSel = null; changed(); };
    };
    paint();
  }
  const multi = d.reps.length > 1;
  const ha = {};
  for (const x of d.blocks) ha[x.code] = (ha[x.code] || 0) + x.ha;
  $("dsseclist").innerHTML = d.blocks.length ? d.blocks.map((x) => {
    const t = trat(x.code) || { color: "#888" };
    return `<div class="maptr"><i style="background:${t.color}"></i><b>${esc(x.code)}</b><span>${multi ? esc((d.reps[x.rep] || {}).name || "") + " · " : ""}${esc(x.name)}</span><em>${fmt(x.ha)} ha</em></div>`;
  }).join("") + `<p class="muted small">${Object.entries(ha).map(([c, v]) => `${esc(c)}: ${fmt(v)} ha`).join(" · ")} · ${fmt(d.density)} plantas/ha</p>`
    : `<p class="muted small">Todavía no hay sectores en el ensayo.</p>`;
}
const itemLen = (it, sp) => (it.t === "drain" ? num(it.m) : (parseInt(it.holes) || 0) * sp);
const rowLen = (r, sp) => r.items.reduce((a, it) => a + itemLen(it, sp), 0);
const rowPlants = (r) => r.items.filter((it) => it.t === "plot").reduce((a, it) => a + (parseInt(it.plants) || 0), 0);
const trat = (code) => cur.treatments.find((t) => t.code === code);

// ------------------------------------------------------------------ Drive
async function dirId() {
  const top = await X.folder("AeonCrop", null, true);
  return X.folder(DIR, top, true);
}

async function loadAll() {
  X.status("Leyendo los diseños de Drive…");
  const dir = await dirId();
  const files = await X.list(`'${dir}' in parents and trashed=false`, "files(id,name)");
  const out = [];
  await Promise.all(files.filter((f) => f.name.endsWith(".json")).map(async (f) => {
    try {
      const d = JSON.parse(await (await X.download(f.id)).text());
      if (!d.deleted) out.push({ d: normalize(d), id: f.id });
    } catch { /* archivo dañado: se ignora */ }
  }));
  // diseños incluidos con la app (web/disenos): se suben a Drive una vez, como hace la app. Si
  // ya están en Drive (aunque se hayan borrado: queda la marca), no se tocan.
  try {
    const have = new Set(files.map((f) => f.name));
    const idx = await (await fetch("disenos/index.json", { cache: "no-cache" })).json();
    for (const name of idx) {
      const d = await (await fetch(`disenos/${name}`, { cache: "no-cache" })).json();
      if (!d.uid || have.has(`${d.uid}.json`)) continue;
      const entry = { d: normalize(d), id: null };
      await save(entry, true);
      out.push(entry);
    }
  } catch { /* sin incluidos (o sin conexión): no pasa nada */ }
  out.sort((a, b) => String(b.d.updated || "").localeCompare(String(a.d.updated || "")));
  designs = out;
  X.status("");
}

async function save(entry, quiet = false) {
  entry.d.updated = now();
  const blob = new Blob([JSON.stringify(entry.d)], { type: "application/json" });
  if (entry.id) await X.updateFile(entry.id, blob, "application/json");
  else entry.id = await X.upload(await dirId(), `${entry.d.uid}.json`, blob, "application/json");
  if (!quiet) $("dsmsg").textContent = "Guardado en Drive ✓";
}
function saveSoon() {
  clearTimeout(saveTimer);
  $("dsmsg").textContent = "Guardando…";
  const e = designs.find((x) => x.d === cur);
  saveTimer = setTimeout(() => save(e).catch((er) => { $("dsmsg").textContent = `No se pudo guardar: ${er.message}`; }), 900);
}

// ------------------------------------------------------------------ para el mapa del predio
// Los diseños (una vez por sesión) y dónde están: predio, equipo de riego y sector (números).
let loadedOnce = null;
export async function all(ctx) {
  X ||= ctx;
  loadedOnce ||= loadAll().catch((e) => { loadedOnce = null; throw e; });
  await loadedOnce;
  return designs.map((e) => e.d);
}
export const cached = () => designs.map((e) => e.d);
export const entries = () => designs;                     // para el Mapa de ensayos
export const saveEntry = (e) => save(e, true);
export function showHome() { cur = null; renderList(); }   // los que hay ahora (con los recién creados)
export function where(d) {
  const n = (s) => { const m = String(s ?? "").match(/\d+/); return m ? parseInt(m[0], 10) : null; };
  return { place: String(d.place || "").trim(), equipo: n(d.riego), sector: n(d.sector) };
}
// = trial_design.places: los (equipo, sector) que ocupa el ensayo (sus hileras pueden tener los suyos)
export function places(d) {
  const out = [], seen = new Set();
  for (const r of d.rows || []) {
    const w = where({ riego: r.riego || d.riego, sector: r.sector || d.sector });
    const k = `${w.equipo}|${w.sector}`;
    if (w.equipo != null && w.sector != null && !seen.has(k)) { seen.add(k); out.push(w); }
  }
  const w = where(d);
  if (!out.length && w.equipo != null && w.sector != null) out.push(w);
  return out;
}
export async function openUid(ctx, uid) {
  await open(ctx);
  const e = designs.find((x) => x.d.uid === uid);
  if (e) edit(e);
}

// ------------------------------------------------------------------ páginas
export async function open(ctx) {
  X = ctx;
  for (const id of ["crops", "app", "scout", "cosecha", "rowfix"]) if ($(id)) $(id).hidden = true;
  $("designs").hidden = false;
  cur = null;
  renderList();
  try { await loadAll(); loadedOnce = Promise.resolve(); } catch (e) { $("dslist").innerHTML = `<p class="warn">${esc(e.message)}</p>`; return; }
  renderList();
}

function renderList() {
  $("dsedit").hidden = true;
  if ($("dsmapview")) $("dsmapview").hidden = true;
  if ($("dslegend")) $("dslegend").hidden = true;
  $("dshome").hidden = false;
  const box = $("dslist");
  box.innerHTML = designs.length ? "" : `<p class="muted">Todavía no hay diseños. Cree uno con «＋ Nuevo ensayo» o en la app (AeonCrop › Diseño de ensayos).</p>`;
  for (const e of designs) {
    const d = e.d, sp = d.spacing;
    const longest = Math.max(1, ...d.rows.map((r) => rowLen(r, sp)));
    const b = document.createElement("button");
    b.className = "dscard";
    b.innerHTML = `<b>${esc(d.name)}</b><span class="muted small">${esc([d.place, d.sector && `Sector ${d.sector}`, d.riego && `Equipo de riego ${d.riego}`, `${d.rows.length} hileras`,
      `${d.rows.reduce((a, r) => a + rowPlants(r), 0)} plantas`].filter(Boolean).join(" · "))}</span><div class="dsmini"></div>`;
    const mini = b.querySelector(".dsmini");
    d.rows.slice(0, 6).forEach((r) => mini.appendChild(strip(d, r, rowLen(r, sp) / longest)));
    b.onclick = () => edit(e);
    box.appendChild(b);
  }
}

// La hilera como franja horizontal (cabecera a la izquierda), con los colores de sus tramos.
function strip(d, r, frac = 1, sel = -1) {
  const el = document.createElement("div");
  el.className = "dsstrip";
  el.style.width = `${Math.max(6, frac * 100)}%`;
  const total = Math.max(0.01, rowLen(r, d.spacing));
  r.items.forEach((it, i) => {
    const s = document.createElement("i");
    s.style.flex = `${itemLen(it, d.spacing) / total}`;
    if (it.t === "plot") {
      const rep = d.reps[Math.min(it.rep || 0, d.reps.length - 1)];
      s.style.background = d.color_by === "rep" ? rep.color : (d.treatments.find((t) => t.code === it.code)?.color || "#888");
    } else s.className = it.t === "drain" ? "dr" : it.kind === "chicote" ? "ch" : it.kind === "borde" ? "bd" : it.kind === "sinplanta" ? "sp" : "gp";
    if (i === sel) s.classList.add("sel");
    s.title = it.t === "plot" ? `${it.code} · ${it.plants} plantas` : it.t === "drain" ? `Drenaje ${fmt(num(it.m))} m` : `${GAP[it.kind]} · ${it.holes} hoyos`;
    el.appendChild(s);
  });
  return el;
}

function newDesign() {
  const name = prompt("Nombre del ensayo (p. ej. «La Esperanza LE2»):");
  if (!name) return;
  if (confirm("¿El ensayo es POR SECTORES COMPLETOS (cada sector y equipo de riego es una parcela)?\n\nAceptar = por sectores · Cancelar = por hileras")) {
    const place = (prompt("Código del predio (p. ej. AM = El Amanecer):", "AM") || "AM").trim().toUpperCase();
    const reps = Math.max(1, Math.min(6, parseInt(prompt("¿Cuántas repeticiones?", "2")) || 1));
    const d = normalize({ uid: uid(), name: name.trim(), place, spacing: .7, color_by: "trat", notes: "", term: "trat", unit: "plantas",
      per_polin: 13, treatments: [], reps: Array.from({ length: reps }, () => ({})), rows: [], layout: "sectores", blocks: [] });
    const e = { d, id: null };
    designs.unshift(e);
    save(e, true).catch(() => {});
    edit(e);
    return;
  }
  const n = Math.max(1, Math.min(30, parseInt(prompt("¿Cuántas hileras?", "2")) || 2));
  const sp = num(prompt("Distancia entre hoyos (m):", "0,35")) || 0.35;
  const reps = Math.max(1, Math.min(6, parseInt(prompt("¿Cuántas repeticiones?", "2")) || 1));
  const isVar = confirm("¿El ensayo compara VARIEDADES?\n\nAceptar = variedades · Cancelar = tratamientos");
  const isPol = confirm("¿Anotar los largos en POLINES (13 plantas aprox.)?\n\nAceptar = polines · Cancelar = plantas/hoyos");
  const d = normalize({ uid: uid(), name: name.trim(), place: "", spacing: sp, color_by: "trat", notes: "",
    term: isVar ? "var" : "trat", unit: isPol ? "polines" : "plantas", per_polin: 13,
    treatments: [], reps: Array.from({ length: reps }, () => ({})),
    rows: Array.from({ length: n }, (_, i) => ({ name: `Hilera ${i + 1}`, items: [] })) });
  const e = { d, id: null };
  designs.unshift(e);
  save(e, true).catch(() => {});
  edit(e);
}

// ------------------------------------------------------------------ editor
function edit(e) {
  cur = e.d; rowI = 0;
  $("dshome").hidden = true;
  $("dsedit").hidden = false;
  if ($("dsmapview")) $("dsmapview").hidden = true;
  $("dsplan").innerHTML = "";
  applyView();
  renderEditor();
  draw();
}

function changed() { renderEditor(); saveSoon(); drawSoon(); }

function renderEditor() {
  const d = cur;
  $("dssecbox").hidden = !isSectors(d); $("dsrowbox").hidden = isSectors(d);
  if (isSectors(d)) renderSectorsPanel();
  $("dsname").value = d.name; $("dsplace").value = d.place || "";
  $("dssector").value = d.sector || ""; $("dsriego").value = d.riego || ""; $("dssp").value = fmt(d.spacing);
  $("dsnotes").value = d.notes || "";
  $("dscolor").value = d.color_by;
  $("dsterm").value = d.term; $("dsunit").value = d.unit; $("dsperpol").value = d.per_polin;
  $("dshead").value = d.head;
  const H = { N: "norte", S: "sur", E: "este", O: "oeste" }, OPP = { N: "S", S: "N", E: "O", O: "E" };
  $("dsflip").textContent = d.head ? `⟲ Ver desde ${d.flip ? "la cabecera (" + H[d.head] : "el pie (" + H[OPP[d.head]]})`
    : "⟲ Dar vuelta";
  $("dsperpolbox").hidden = !usePol(d);
  $("dscolor").options[0].textContent = `por ${term(d).toLowerCase()}`;
  $("dstratlabel").textContent = term(d, true).toUpperCase();
  $("dsaddtrat").textContent = `＋ ${term(d)}`;
  // tratamientos
  const tb = $("dstrats");
  tb.innerHTML = "";
  d.treatments.forEach((t, i) => {
    const r = document.createElement("div");
    r.className = "dstrat";
    r.innerHTML = `<input type="color" value="${t.color}" title="Color"><input class="code" value="${esc(t.code)}" placeholder="Código">
      <input class="nm" value="${esc(t.name)}" placeholder="Nombre (p. ej. Santa Eduvina)"><button class="ghost" title="Quitar">✕</button>`;
    const [col, code, nm, del] = r.children;
    col.oninput = () => { t.color = col.value; changed(); };
    code.onchange = () => {
      const old = t.code; t.code = code.value.trim() || old;
      d.rows.forEach((row) => row.items.forEach((it) => { if (it.t === "plot" && it.code === old) it.code = t.code; }));
      d.blocks.forEach((b) => { if (b.code === old) b.code = t.code; });
      changed();
    };
    nm.onchange = () => { t.name = nm.value.trim(); changed(); };
    del.onclick = () => {
      if (d.blocks.some((b) => b.code === t.code) || d.rows.some((row) => row.items.some((it) => it.t === "plot" && it.code === t.code))) { alert("Ese tratamiento tiene parcelas: cámbielas primero."); return; }
      d.treatments.splice(i, 1); changed();
    };
    tb.appendChild(r);
  });
  // repeticiones
  const rb = $("dsreps");
  rb.innerHTML = "";
  d.reps.forEach((rep, i) => {
    const r = document.createElement("div");
    r.className = "dstrat";
    r.innerHTML = `<input type="color" value="${rep.color}"><input class="nm" value="${esc(rep.name)}">
      <select><option value="solid">Borde continuo</option><option value="dashed">Trazos</option><option value="dotted">Puntos</option></select>
      <button class="ghost" title="Quitar">✕</button>`;
    const [col, nm, st, del] = r.children;
    st.value = rep.style;
    col.oninput = () => { rep.color = col.value; changed(); };
    nm.onchange = () => { rep.name = nm.value.trim() || rep.name; changed(); };
    st.onchange = () => { rep.style = st.value; changed(); };
    del.disabled = d.reps.length < 2;
    del.onclick = () => {
      if (d.rows.some((row) => row.items.some((it) => it.t === "plot" && (it.rep || 0) === i))) { alert("Hay parcelas en esta repetición: cámbielas primero."); return; }
      d.reps.splice(i, 1);
      d.rows.forEach((row) => row.items.forEach((it) => { if (it.t === "plot" && it.rep > i) it.rep--; }));
      changed();
    };
    rb.appendChild(r);
  });
  // hileras
  const tabs = $("dsrowtabs");
  tabs.innerHTML = "";
  d.rows.forEach((r, i) => {
    const b = document.createElement("button");
    b.className = "chip" + (i === rowI ? " on" : "");
    b.textContent = r.name;
    b.title = "Arrastre para cambiarla de lugar";
    b.onclick = () => { rowI = i; renderEditor(); };
    // Arrastrar una hilera y soltarla sobre otra: queda en ese lugar.
    b.draggable = true;
    b.ondragstart = (e) => { e.dataTransfer.setData("text/plain", String(i)); b.classList.add("drag"); };
    b.ondragend = () => b.classList.remove("drag");
    b.ondragover = (e) => { e.preventDefault(); b.classList.add("over"); };
    b.ondragleave = () => b.classList.remove("over");
    b.ondrop = (e) => {
      e.preventDefault();
      const from = parseInt(e.dataTransfer.getData("text/plain"));
      if (Number.isNaN(from) || from === i) return;
      const [r2] = d.rows.splice(from, 1);
      d.rows.splice(i, 0, r2);
      rowI = i;
      changed();
    };
    tabs.appendChild(b);
  });
  const add = document.createElement("button");
  add.className = "chip add"; add.textContent = "＋ Hilera";
  add.onclick = () => { d.rows.push({ name: `Hilera ${d.rows.length + 1}`, items: [] }); rowI = d.rows.length - 1; changed(); };
  tabs.appendChild(add);
  // hilera borde completa (fuera del estudio), del largo de la más larga o del que se anote (= trial_design.border_row)
  const addB = document.createElement("button");
  addB.className = "chip add"; addB.textContent = "＋ Borde";
  addB.title = "Agregar una hilera borde (fuera del estudio)";
  addB.onclick = () => {
    const longest = Math.max(0, ...d.rows.map((r) => rowLen(r, d.spacing)));
    const pol = usePol(d), cur = d.rows[rowI];
    const n0 = cur ? +(String(cur.name).match(/\d+/) || [0])[0] : 0;
    const name = prompt(`Nombre de la hilera borde, con su número real (p. ej. Hilera ${n0 ? n0 - 1 : 668}):`, "Borde");
    if (name === null) return;
    const def = pol ? fmt(longest / (d.spacing * (d.per_polin || 13))) : fmt(longest);
    const v = prompt(`Largo en ${pol ? "polines" : "metros"} (vacío = ${def}):`, def);
    if (v === null) return;
    const x = parseFloat(String(v).replace(",", "."));
    const meters = Number.isFinite(x) && x > 0 ? (pol ? x * d.spacing * (d.per_polin || 13) : x) : longest;
    const side = cur ? confirm("¿A la DERECHA de la hilera elegida? (Cancelar = a la izquierda)") : true;
    const row = { name: name.trim() || "Borde", border: true,
      items: [{ t: "gap", kind: "borde", holes: Math.max(1, Math.round(meters / d.spacing)) }] };
    const i = cur ? rowI + (side ? 1 : 0) : d.rows.length;
    d.rows.splice(i, 0, row);
    rowI = i;
    changed();
  };
  tabs.appendChild(addB);
  const row = d.rows[rowI];
  $("dsrow").hidden = !row;
  if (!row) return;
  $("dsrowname").value = row.name;
  $("dsrowsector").value = row.sector || "";
  $("dsrowriego").value = row.riego || "";
  const holes = row.items.filter((x) => x.t !== "drain").reduce((a, x) => a + (parseInt(x.holes) || 0), 0);
  $("dsrowinfo").textContent = `${fmt(rowLen(row, d.spacing))} m · ${rowPlants(row)} plantas · `
    + (usePol(d) ? `${fromHoles(d, holes)} polines` : `${holes} hoyos`) + " · cabecera a la izquierda";
  const sh = $("dsrowstrip"); sh.innerHTML = ""; sh.appendChild(strip(d, row));
  const list = $("dsitems");
  list.innerHTML = "";
  let y = 0;
  row.items.forEach((it, i) => {
    const a = y; y += itemLen(it, d.spacing);
    const el = document.createElement("div");
    el.className = "dsitem " + it.t;
    let col = "#D8CBB2";
    if (it.t === "plot") {
      const rep = d.reps[Math.min(it.rep || 0, d.reps.length - 1)];
      col = d.color_by === "rep" ? rep.color : (trat(it.code)?.color || "#888");
      el.innerHTML = `<i style="background:${col}"></i><select class="code">${d.treatments.map((t) => `<option ${t.code === it.code ? "selected" : ""}>${esc(t.code)}</option>`).join("")}</select>
        ${d.reps.length > 1 ? `<select class="rep">${d.reps.map((r, k) => `<option value="${k}" ${k === (it.rep || 0) ? "selected" : ""}>${esc(r.name)}</option>`).join("")}</select>` : ""}
        <label>${unitName(d)} <input class="holes" value="${fromHoles(d, it.holes)}"></label>
        <label>plantas <input class="plants" type="number" min="0" value="${it.plants}"></label>`;
    } else if (it.t === "drain") {
      col = "#4F86C6";
      el.innerHTML = `<i style="background:${col}"></i><b>Drenaje</b><label>ancho (m) <input class="m" value="${fmt(num(it.m))}"></label>
        <label class="chk"><input type="checkbox" class="small" ${it.small ? "checked" : ""}> chico</label>`;
    } else {
      col = { chicote: "#B9AA8E", borde: "#8E9A82", sinplanta: "#FFFFFF" }[it.kind] || "#D8CBB2";
      const pol = usePol(d) && !["vacio", "chicote"].includes(it.kind);
      el.innerHTML = `<i style="background:${col};border:1px solid #CFC4AE"></i><select class="kind">${Object.entries(GAP).map(([k, n]) => `<option value="${k}" ${k === it.kind ? "selected" : ""}>${n}</option>`).join("")}</select>
        <label>${pol ? "polines" : it.kind === "borde" ? "plantas" : "hoyos"} <input class="holes" data-hol="${pol ? "p" : "h"}" value="${pol ? fromHoles(d, it.holes) : it.holes}"></label>`;
    }
    el.insertAdjacentHTML("beforeend", `<span class="muted small where">${fmt(a)}–${fmt(y)} m</span>
      <button class="ghost up" title="Subir">▲</button><button class="ghost down" title="Bajar">▼</button><button class="ghost del" title="Quitar">✕</button>`);
    const q = (s) => el.querySelector(s);
    if (q(".code")) q(".code").onchange = (ev) => { it.code = ev.target.value; changed(); };
    if (q(".rep")) q(".rep").onchange = (ev) => { it.rep = parseInt(ev.target.value); changed(); };
    if (q(".holes")) q(".holes").onchange = (ev) => {
      const h = ev.target.dataset.hol === "h" ? Math.max(0, parseInt(ev.target.value) || 0) : toHoles(d, ev.target.value);
      if (it.t === "plot" && (parseInt(it.plants) || 0) === (parseInt(it.holes) || 0)) it.plants = h;   // seguía a los hoyos
      it.holes = h; changed();
    };
    if (q(".plants")) q(".plants").onchange = (ev) => { it.plants = Math.min(parseInt(ev.target.value) || 0, parseInt(it.holes) || 0); changed(); };
    if (q(".m")) q(".m").onchange = (ev) => { it.m = num(ev.target.value); changed(); };
    if (q(".small")) q(".small").onchange = (ev) => { it.small = ev.target.checked; changed(); };
    if (q(".kind")) q(".kind").onchange = (ev) => { it.kind = ev.target.value; changed(); };
    q(".up").onclick = () => { if (i > 0) { [row.items[i - 1], row.items[i]] = [row.items[i], row.items[i - 1]]; changed(); } };
    q(".down").onclick = () => { if (i < row.items.length - 1) { [row.items[i + 1], row.items[i]] = [row.items[i], row.items[i + 1]]; changed(); } };
    q(".del").onclick = () => { row.items.splice(i, 1); changed(); };
    list.appendChild(el);
  });
  if (!row.items.length) list.innerHTML = `<p class="muted small">Sin tramos. Agréguelos en orden desde la cabecera con los botones de abajo.</p>`;
}

function addItem(kind) {
  const d = cur, row = d.rows[rowI];
  if (!row) return;
  if (kind === "plot") {
    if (!d.treatments.length) { alert(`Primero agregue ${d.term === "var" ? "una variedad" : "un tratamiento"} (arriba).`); return; }
    const last = [...row.items].reverse().find((x) => x.t === "plot");
    const h = toHoles(d, prompt(usePol(d) ? `¿Cuántos polines tiene la parcela? (1 polín = ${d.per_polin} plantas)` : "¿Cuántos hoyos tiene la parcela?",
      last ? fromHoles(d, last.holes) : (usePol(d) ? "1" : "")));
    if (!h) return;
    row.items.push({ t: "plot", code: last?.code || d.treatments[0].code, rep: last?.rep || 0, holes: h, plants: h });
  } else if (kind === "drain") row.items.push({ t: "drain", m: 2, small: false });
  else row.items.push({ t: "gap", kind: ["chicote", "borde", "sinplanta"].includes(kind) ? kind : "vacio",
    holes: usePol(d) ? d.per_polin : 2 });                  // en polines: 1 polín (se cambia después)
  changed();
}

// ------------------------------------------------------------------ plano (Python de la app)
function drawSoon() { clearTimeout(drawTimer); drawTimer = setTimeout(draw, 500); }
async function draw() {
  if (!cur) return;
  if (isSectors(cur)) { await drawSectors(); if ($("dslegend")) $("dslegend").hidden = true; return; }
  const seq = ++drawSeq;
  const box = $("dsplan");
  if (!box.innerHTML) box.innerHTML = `<p class="muted small">Preparando el dibujo (la primera vez tarda un poco)…</p>`;
  try {
    const out = await py("design_svg", [JSON.stringify(cur), JSON.stringify({ horizontal: !!viewOf().horiz })]);
    if (seq !== drawSeq) return;
    const sl = box.scrollLeft, st = box.scrollTop;
    box.innerHTML = out.svg;
    applyView();
    box.scrollLeft = sl; box.scrollTop = st;
    legend(out.legend);
  } catch (e) {
    box.innerHTML = `<p class="warn small">No se pudo dibujar: ${esc(e.message)}</p>`;
  }
}

// Tamaño del plano: ajustar a la pantalla, al ancho, al alto o a mano (−/+, rueda con Ctrl).
// Se guarda por diseño (en este navegador) y se puede arrastrar el plano para recorrerlo.
const VKEY = "ac_design_view";
let views = null;                // copia en memoria (sirve aunque el navegador no deje guardar)
function allViews() {
  if (!views) {
    try { views = JSON.parse(localStorage.getItem(VKEY) || "{}") || {}; } catch { views = {}; }
  }
  return views;
}
function viewOf() {
  return { mode: "fit", z: 1, wide: false, horiz: false, ...(cur && allViews()[cur.uid]) };
}
function saveView(v) {
  if (!cur) return;
  allViews()[cur.uid] = v;
  try { localStorage.setItem(VKEY, JSON.stringify(views)); } catch { /* solo en memoria */ }
}
function svgSize() {
  const svg = $("dsplan").querySelector("svg");
  if (!svg) return null;
  const vb = svg.viewBox.baseVal;
  return { svg, w: vb.width || svg.width.baseVal.value, h: vb.height || svg.height.baseVal.value };
}
function fitScale(mode) {
  const s = svgSize(), box = $("dsplan");
  if (!s) return 1;
  const bw = box.clientWidth - 4, bh = Math.max(200, innerHeight - box.getBoundingClientRect().top - 24);
  if (mode === "width") return bw / s.w;
  if (mode === "height") return bh / s.h;
  return Math.min(bw / s.w, bh / s.h);
}
function applyView(v = viewOf()) {
  $("dsedit").querySelector(".dscols").classList.toggle("wide", !!v.wide);
  const s = svgSize();
  const k = v.mode === "zoom" ? v.z : fitScale(v.mode);
  if (s) { s.svg.style.width = `${Math.round(s.w * k)}px`; s.svg.style.height = `${Math.round(s.h * k)}px`; }
  $("dszr").value = Math.round(k * 100);
  $("dszl").textContent = `${Math.round(k * 100)} %`;
  document.querySelectorAll("#dszoom [data-zm]").forEach((b) =>
    b.classList.toggle("on", b.dataset.zm === v.mode || (b.dataset.zm === "wide" && v.wide)
      || (b.dataset.zm === "horiz" && v.horiz)));
  return k;
}
function setView(change) {
  const v = viewOf();
  const k = v.mode === "zoom" ? v.z : fitScale(v.mode);
  const nv = { ...v, ...change(v, k) };
  saveView(nv);
  applyView(nv);
}
function zoomTo(k, anchor) {
  const box = $("dsplan"), old = viewOf();
  const k0 = old.mode === "zoom" ? old.z : fitScale(old.mode);
  k = Math.max(0.1, Math.min(4, k));
  // conserva el punto bajo el cursor (o el centro) al cambiar el tamaño
  const r = box.getBoundingClientRect();
  const ax = anchor ? anchor.x - r.left : box.clientWidth / 2, ay = anchor ? anchor.y - r.top : box.clientHeight / 2;
  const px = (box.scrollLeft + ax) / k0, py = (box.scrollTop + ay) / k0;
  setView(() => ({ mode: "zoom", z: k }));
  box.scrollLeft = px * k - ax; box.scrollTop = py * k - ay;
}
function initZoom() {
  const box = $("dsplan");
  document.querySelectorAll("#dszoom [data-zm]").forEach((b) => (b.onclick = () => {
    const m = b.dataset.zm;
    if (m === "in" || m === "out") {
      const v = viewOf(), k = v.mode === "zoom" ? v.z : fitScale(v.mode);
      zoomTo(k * (m === "in" ? 1.25 : 0.8));
    } else if (m === "wide") setView((v) => ({ wide: !v.wide }));
    else if (m === "horiz") { setView((v) => ({ horiz: !v.horiz })); draw(); }
    else setView(() => ({ mode: m }));
  }));
  $("dszr").oninput = (e) => zoomTo(e.target.value / 100);
  box.addEventListener("wheel", (e) => {
    if (!e.ctrlKey) return;
    e.preventDefault();
    const v = viewOf(), k = v.mode === "zoom" ? v.z : fitScale(v.mode);
    zoomTo(k * (e.deltaY < 0 ? 1.12 : 0.89), { x: e.clientX, y: e.clientY });
  }, { passive: false });
  let pan = null;
  box.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || e.pointerType === "touch") return;
    pan = { x: e.clientX, y: e.clientY, l: box.scrollLeft, t: box.scrollTop };
    box.classList.add("pan"); box.setPointerCapture(e.pointerId);
  });
  box.addEventListener("pointermove", (e) => {
    if (!pan) return;
    box.scrollLeft = pan.l - (e.clientX - pan.x); box.scrollTop = pan.t - (e.clientY - pan.y);
  });
  const end = () => { pan = null; box.classList.remove("pan"); };
  box.addEventListener("pointerup", end); box.addEventListener("pointercancel", end);
  let rt = null;
  addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => { if (cur) applyView(); }, 150); });
}

// Leyenda flotante: se despliega o recoge con un toque en su título y se arrastra donde se quiera.
const LKEY = "ac_design_legend";
function legend(L) {
  let el = $("dslegend");
  if (!el) {
    el = document.createElement("div");
    el.id = "dslegend"; el.className = "dslegend";
    $("designs").appendChild(el);          // dentro de la página: se oculta con ella
    let st = {};
    try { st = JSON.parse(localStorage.getItem(LKEY) || "{}"); } catch { /* sin datos */ }
    if (st.x != null) { el.style.left = `${Math.min(st.x, innerWidth - 80)}px`; el.style.top = `${Math.min(st.y, innerHeight - 40)}px`; }
    if (st.closed) el.classList.add("closed");
    let drag = null;
    el.addEventListener("pointerdown", (e) => {
      if (!e.target.closest(".lhead")) return;
      const r = el.getBoundingClientRect();
      drag = { x: e.clientX, y: e.clientY, l: r.left, t: r.top, moved: false };
      el.setPointerCapture(e.pointerId);
    });
    el.addEventListener("pointermove", (e) => {
      if (!drag) return;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (!drag.moved && Math.abs(dx) + Math.abs(dy) < 6) return;
      drag.moved = true;
      el.style.left = `${Math.max(0, Math.min(innerWidth - 60, drag.l + dx))}px`;
      el.style.top = `${Math.max(0, Math.min(innerHeight - 30, drag.t + dy))}px`;
      el.style.right = "auto"; el.style.bottom = "auto";
    });
    el.addEventListener("pointerup", () => {
      if (!drag) return;
      if (!drag.moved) el.classList.toggle("closed");
      const r = el.getBoundingClientRect();
      try { localStorage.setItem(LKEY, JSON.stringify({ x: r.left, y: r.top, closed: el.classList.contains("closed") })); } catch { /* sin guardar */ }
      drag = null;
    });
  }
  el.hidden = $("designs").hidden || $("dsedit").hidden;
  const sw = (fill, stroke, style = "solid") => `<i style="background:${fill};border:1.5px ${style} ${stroke}"></i>`;
  const mix = (hex) => `color-mix(in srgb, ${hex} 22%, white)`;
  const MARK = { borde: ["#E6E9DF", "#8E9A82"], sinplanta: ["#fff", "#9AA39A", "dashed"], drain: ["#B6D5F2", "#4F86C6"],
    chicote: ["#D9CDB5", "#B9AA8E"], libre: ["#F7F2E7", "#D8CBB2", "dashed"], vacio: ["#EDE3D0", "#D8CBB2"], polin: ["#6B5A3E", "#6B5A3E"] };
  el.innerHTML = `<div class="lhead"><b>Leyenda</b> · ${esc(L.title.toLowerCase())}<span>▾</span></div><div class="lbody">`
    + L.items.map((t) => { const c = L.color_by === "trat" ? t.color : "#6F7B5E"; return `<div>${sw(mix(c), c)}<b>${esc(t.code)}</b>${t.name ? ` · ${esc(t.name)}` : ""} <em>${t.plants}</em></div>`; }).join("")
    + ((L.reps.length > 1 || L.color_by === "rep") ? L.reps.map((r) => { const c = L.color_by === "rep" ? r.color : "#7D8272";
      return `<div>${sw(L.color_by === "rep" ? mix(c) : "#fff", c, { solid: "solid", dashed: "dashed", dotted: "dotted" }[r.style])}${esc(r.name)}</div>`; }).join("") : "")
    + L.marks.map(([k, n]) => `<div>${sw(...(MARK[k] || ["#eee", "#ccc"]))}${esc(n)}</div>`).join("") + "</div>";
}

function download(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}
const fileName = () => (cur.name || "ensayo").replace(/[^0-9A-Za-zÁÉÍÓÚÑáéíóúñü ,._-]+/g, "-").trim();

async function exportPng() {
  const svg = $("dsplan").querySelector("svg");
  if (!svg) return;
  const w = svg.viewBox.baseVal.width, h = svg.viewBox.baseVal.height;
  const img = new Image();
  img.src = URL.createObjectURL(new Blob([svg.outerHTML], { type: "image/svg+xml" }));
  await img.decode();
  const cv = document.createElement("canvas");
  cv.width = w * 2; cv.height = h * 2;
  cv.getContext("2d").drawImage(img, 0, 0, cv.width, cv.height);
  cv.toBlob((b) => download(b, `${fileName()} · plano.png`), "image/png");
}

async function exportPdf() {
  if (isSectors(cur)) { $("dsmsg").textContent = "En los ensayos por sectores use «⬇ Imagen»"; return; }
  $("dsmsg").textContent = "Armando el PDF…";
  try {
    const b64 = await py("design_pdf", [JSON.stringify(cur)]);
    const bin = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    download(new Blob([bin], { type: "application/pdf" }), `${fileName()} · plano.pdf`);
    $("dsmsg").textContent = "PDF listo (en Descargas).";
  } catch (e) { $("dsmsg").textContent = `No se pudo armar el PDF: ${e.message}`; }
}

async function removeDesign() {
  if (!confirm(`¿Eliminar «${cur.name}»? Se borra también en la app.`)) return;
  const e = designs.find((x) => x.d === cur);
  e.d = { uid: cur.uid, deleted: true };
  await save(e, true);
  designs = designs.filter((x) => x !== e);
  cur = null;
  renderList();
}

export function init() {
  $("dsnew").onclick = newDesign;
  $("dsmapbtn").onclick = () => X?.openMap?.();
  $("dsback").onclick = () => { cur = null; renderList(); };
  $("dsname").onchange = (e) => { cur.name = e.target.value.trim() || cur.name; changed(); };
  $("dsplace").onchange = (e) => { cur.place = e.target.value.trim(); changed(); };
  $("dssector").onchange = (e) => { cur.sector = e.target.value.trim(); changed(); };
  $("dsriego").onchange = (e) => { cur.riego = e.target.value.trim(); changed(); };
  $("dssp").onchange = (e) => { cur.spacing = num(e.target.value) || cur.spacing; changed(); };
  $("dsnotes").onchange = (e) => { cur.notes = e.target.value; changed(); };
  $("dscolor").onchange = (e) => { cur.color_by = e.target.value; changed(); };
  $("dsterm").onchange = (e) => { cur.term = e.target.value; changed(); };
  $("dshead").onchange = (e) => { cur.head = e.target.value; changed(); };
  $("dsflip").onclick = () => { cur.flip = !cur.flip; changed(); };
  $("dsunit").onchange = (e) => { cur.unit = e.target.value; changed(); };
  $("dsperpol").onchange = (e) => { cur.per_polin = Math.max(1, parseInt(e.target.value) || 13); changed(); };
  $("dsaddtrat").onclick = () => {
    const code = (prompt(`Código corto ${cur.term === "var" ? "de la variedad" : "del tratamiento"} (p. ej. «B11»):`) || "").trim();
    if (!code) return;
    if (trat(code)) { alert("Ese código ya existe."); return; }
    cur.treatments.push({ code, name: (prompt("Nombre completo (opcional):") || "").trim(), color: PALETTE[cur.treatments.length % PALETTE.length] });
    changed();
  };
  $("dsaddrep").onclick = () => { cur.reps.push({}); normalize(cur); changed(); };
  $("dsrowname").onchange = (e) => { cur.rows[rowI].name = e.target.value.trim() || cur.rows[rowI].name; changed(); };
  // sector y equipo propios de la hilera (el ensayo cruza sectores); vacío = los del ensayo
  $("dsrowsector").onchange = (e) => { cur.rows[rowI].sector = e.target.value.trim(); changed(); };
  $("dsrowriego").onchange = (e) => { cur.rows[rowI].riego = e.target.value.trim(); changed(); };
  $("dsrowplaceall").onclick = () => {
    const r0 = cur.rows[rowI];
    for (const r of cur.rows.slice(rowI + 1)) { r.sector = r0.sector || ""; r.riego = r0.riego || ""; }
    changed();
  };
  const moveRow = (step) => {
    const j = rowI + step;
    if (j < 0 || j >= cur.rows.length) return;
    [cur.rows[rowI], cur.rows[j]] = [cur.rows[j], cur.rows[rowI]];
    rowI = j; changed();
  };
  $("dsrowleft").onclick = () => moveRow(-1);
  $("dsrowright").onclick = () => moveRow(1);
  $("dsrowdup").onclick = () => {
    const r = JSON.parse(JSON.stringify(cur.rows[rowI])); r.name = `Hilera ${cur.rows.length + 1}`;
    cur.rows.splice(rowI + 1, 0, r); rowI++; changed();
  };
  $("dsrowdel").onclick = () => {
    if (!confirm(`¿Eliminar «${cur.rows[rowI].name}»?`)) return;
    cur.rows.splice(rowI, 1); rowI = Math.max(0, rowI - 1); changed();
  };
  document.querySelectorAll("[data-dsadd]").forEach((b) => (b.onclick = () => addItem(b.dataset.dsadd)));
  $("dspng").onclick = () => exportPng().catch((e) => { $("dsmsg").textContent = e.message; });
  $("dspdf").onclick = exportPdf;
  $("dsdel").onclick = () => removeDesign().catch((e) => { $("dsmsg").textContent = e.message; });
  initZoom();
}
