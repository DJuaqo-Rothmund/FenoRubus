// AeonCrop Web · Mapa de ensayos: la imagen satelital del predio con SOLO los ensayos encima,
// cada uno dibujado en su lugar real (parcelas con el color de su tratamiento). Tocar un ensayo
// acerca el mapa a él; tocar una parcela muestra sus datos y los de su tratamiento. «Ubicar»
// deja mover y girar el plano sobre las hileras del satélite (queda guardado en el diseño,
// y la app lo ve igual). La geometría sale de trial_design.footprint (Python, vía Pyodide);
// mover y girar se calcula aquí en vivo (= trial_design.offset / to_latlon).
import { py } from "./pdf.js";
import { satMap } from "./maps.js";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const fmt = (v) => (Math.round(v * 100) / 100).toString().replace(".", ",");
const M_LAT = 111320;
const KIND = { borde: ["#E6E9DF", "#8E9A82", "Borde (fuera del estudio)"], sinplanta: ["#FFFFFF", "#9AA39A", "Sin planta"],
  libre: ["#F7F2E7", "#D8CBB2", "Libre"], vacio: ["#EDE3D0", "#D8CBB2", "Vacío"], chicote: ["#D9CDB5", "#B9AA8E", "Chicote"],
  drain: ["#B6D5F2", "#4F86C6", "Drenaje"] };

let X = null;            // {entries, save, predios, harvest, openDesign, back}
let L = null, map = null;
let predios = [], predio = null;
let layers = new Map();  // uid -> {group, shapes, entry}
let fps = new Map();     // uid -> footprint (metros) de Python
let sel = null;          // uid elegido
let placing = null;      // {entry, geo} mientras se ubica
let rbk = {};            // hileras reales del predio (por clave), con lo corregido en Plantas
let pstate = null;       // datos de Plantas (de sus paquetes en Drive): {rows(entidad)}
let extra = [];          // ensayos de Plantas como diseños [{d, id: null}]

// ------------------------------------------------------------------ hileras reales (= field_link.py)
const rowNumber = (name) => { const m = String(name || "").match(/\d+/); return m ? +m[0] : null; };
export function segmentOptions(d, rows) {
  const nums = d.rows.map((r) => rowNumber(r.name));
  if (!nums.length || nums.some((n) => n === null)) return [];
  const groups = new Map();
  for (const r of rows) {
    if (r.hidden) continue;
    const k = `${r.s}|${r.e}|${r.ns || ""}`;
    if (!groups.has(k)) groups.set(k, new Map());
    if (!groups.get(k).has(r.n)) groups.get(k).set(r.n, r);
  }
  const w = where(d), out = [];
  for (const [k, byN] of groups) {
    if (!nums.every((n) => byN.has(n))) continue;
    const [s, e, ns] = k.split("|");
    const rs = nums.map((n) => byN.get(n));
    const Lm = rs.reduce((a, r) => a + (+r.L || 0), 0) / rs.length;
    out.push({ s: +s, e: +e, ns, keys: rs.map((r) => r.key), L: Lm, match: (+s === w.sector) + (+e === w.equipo),
      label: `Sector ${s} · Equipo ${e}${ns ? ` · tramo ${ns}` : ""} · ${Math.round(Lm)} m` });
  }
  out.sort((a, b) => b.match - a.match || a.e - b.e || a.s - b.s || a.ns.localeCompare(b.ns));
  // hileras con su propio sector o equipo (= field_link.segment_options): cada una en el suyo
  if (d.rows.some((r) => r.sector || r.riego)) {
    const tramos = [...new Set([...groups.keys()].map((k) => k.split("|")[2]))].sort();
    for (const ns of tramos.length ? tramos : [""]) {
      const keys = [], Ls = [], ps = [];
      let ok = true;
      d.rows.forEach((row, i) => {
        if (!ok) return;
        const rw = where({ riego: row.riego || d.riego, sector: row.sector || d.sector });
        let hit = null;
        for (const [k, byN] of groups) {
          const [s, e, ns_] = k.split("|");
          const r = byN.get(nums[i]);
          if (r && ns_ === ns && (rw.sector == null || +s === rw.sector) && (rw.equipo == null || +e === rw.equipo)) { hit = r; break; }
        }
        if (!hit) { ok = false; return; }
        keys.push(hit.key); Ls.push(+hit.L || 0);
        if (!ps.some((p) => p.s === rw.sector && p.e === rw.equipo)) ps.push({ s: rw.sector, e: rw.equipo });
      });
      if (!ok) continue;
      const Lm = Ls.reduce((a, b) => a + b, 0) / Ls.length;
      out.unshift({ s: ps[0].s, e: ps[0].e, ns, keys, L: Lm, match: 3,
        label: ps.map((p) => `Sector ${p.s} · Equipo ${p.e}`).join(" / ") + (ns ? ` · tramo ${ns}` : "") + ` · ${Math.round(Lm)} m` });
    }
  }
  return out;
}
// = field_link.auto_option: la opción que calza con su sector y equipo (la de largo más parecido)
export function autoOption(d, rows, designLen) {
  const opts = segmentOptions(d, rows);
  if (!opts.length || opts[0].match < 2) return null;
  const top = opts.filter((o) => o.match === opts[0].match);
  return top.reduce((a, b) => (Math.abs(b.L - designLen) < Math.abs(a.L - designLen) ? b : a));
}
const rowShift = (d, i) => (+((d.field || {}).shift) || 0) + (+(((d.field || {}).shifts || {})[String(i)]) || 0);
function ends(r, head) {
  const a = [r.x0, r.y0], b = [r.x1, r.y1];
  const key = { N: (p) => p[1], S: (p) => -p[1], E: (p) => p[0], O: (p) => -p[0] }[head || "N"];
  return key(a) >= key(b) ? [a, b] : [b, a];
}
function fieldLines(d) {
  const f = d.field || {}, keys = f.keys || [];
  if (keys.length !== d.rows.length || keys.some((k) => !rbk[k])) return null;
  return keys.map((k) => {
    const [[cx, cy], [px, py]] = ends(rbk[k], f.head);
    const Lr = Math.hypot(px - cx, py - cy) || 1;
    return [cx, cy, (px - cx) / Lr, (py - cy) / Lr, Lr];
  });
}
function halfWidth(ls) {
  const gaps = [];
  for (let i = 1; i < ls.length; i++) {
    const [ax, ay, ux, uy] = ls[i - 1], [bx, by] = ls[i];
    gaps.push(Math.abs((bx - ax) * uy - (by - ay) * ux));
  }
  const g = gaps.filter((x) => x > .5 && x < 20).sort((a, b) => a - b);
  return (g.length ? g[Math.floor(g.length / 2)] : 3) * .62 / 2;
}
// = field_link.row_scales: si el diseño es más largo que la hilera real, se ajusta a ella
function rowScales(ls, fp, d) {
  const len = {}, f = d?.field || {};
  for (const sh of fp?.shapes || []) len[sh.row] = Math.max(len[sh.row] || 0, sh.u1);
  return ls.map((l, i) => (len[i] > 0 ? Math.min(1, l[4] / len[i]) : 1) * rowSize(f, i));
}
// = field_link.row_size: tamaño a mano (1 = sin cambio), de todo el ensayo y de cada hilera
const rowSize = (f, i) => (+f.size || 1) * (+(f.sizes || {})[i] || 1);
function fieldPolys(d, fp) {
  const ls = fieldLines(d);
  if (!ls) return null;
  const w = halfWidth(ls), ks = rowScales(ls, fp, d);
  return fp.shapes.map((sh) => {
    const [cx, cy, ux, uy] = ls[sh.row], px = uy, py = -ux, f = ks[sh.row], mv = rowShift(d, sh.row);
    const p = (u, k) => ll(predio.plan, cx + ux * (u * f + mv) + px * w * k, cy + uy * (u * f + mv) + py * w * k);
    return { sh: { ...sh, field_key: d.field.keys[sh.row] }, poly: [p(sh.u0, -1), p(sh.u1, -1), p(sh.u1, 1), p(sh.u0, 1)] };
  });
}
function fromSouth(d, rowI, a, b) {
  const ls = fieldLines(d);
  if (ls) { const f = rowScales(ls, fps.get(d.uid), d)[rowI], mv = rowShift(d, rowI); a = a * f + mv; b = b * f + mv; }
  const r = rbk[d.field.keys[rowI]];
  const [[cx, cy], [px, py]] = ends(r, d.field.head);
  const south = r.y0 <= r.y1 ? [r.x0, r.y0] : [r.x1, r.y1];
  const Lr = Math.hypot(px - cx, py - cy);
  return Math.hypot(cx - south[0], cy - south[1]) < 1e-6 ? [a, b] : [Math.max(0, Lr - b), Math.max(0, Lr - a)];
}

// ------------------------------------------------------------------ Plantas (= field_link.summarize)
const MEASURES = [["canas", "Cañas"], ["primocanas", "Primocañas"], ["lat_arriba", "Laterales arriba"],
  ["lat_abajo", "Laterales abajo"], ["largo_lat", "Largo laterales"], ["rend", "Rendimiento"]];
const KIND_NAME = { enfermedad: "Enfermedad", plaga: "Plaga", dano: "Daño mecánico", muerta: "Planta muerta",
  replante: "Replante", poda: "Poda", nota: "Nota" };
function plantsData(fieldKey, lo, hi) {
  if (!pstate) return null;
  const rows = new Set(pstate.rows("plant_rows").filter((r) => r.field_key === fieldKey).map((r) => r.uid));
  if (!rows.size) return null;
  const plants = pstate.rows("plants").filter((p) => rows.has(p.row_id) && p.pos >= lo - .05 && p.pos <= hi + .05);
  if (!plants.length) return null;
  const ids = new Set(plants.map((p) => p.uid));
  const ev = new Map();
  for (const e of pstate.rows("plant_events").filter((x) => ids.has(x.plant_id))) {
    const k = `${e.kind}|${e.name || ""}`;
    const c = ev.get(k) || { kind: e.kind, name: e.name || "", n: 0, last: "", plants: new Set() };
    c.n++; c.plants.add(e.plant_id); if (e.day > c.last) c.last = e.day;
    ev.set(k, c);
  }
  const last = new Map();
  for (const m of pstate.rows("plant_measures").filter((x) => ids.has(x.plant_id))) {
    if (!last.has(m.plant_id) || m.day > last.get(m.plant_id).day) last.set(m.plant_id, m);
  }
  const avg = {};
  for (const [k] of MEASURES) {
    const v = [...last.values()].map((m) => m[k]).filter((x) => x !== null && x !== undefined && x !== "");
    if (v.length) avg[k] = Math.round(v.reduce((a, x) => a + +x, 0) / v.length * 10) / 10;
  }
  return { plants: plants.filter((p) => ["planta", "muerta", "replante"].includes(p.kind)).length,
    alive: plants.filter((p) => p.kind === "planta" && p.status !== "muerta").length,
    dead: plants.filter((p) => p.status === "muerta" || p.kind === "muerta").length,
    fails: plants.filter((p) => p.kind === "falla").length,
    events: [...ev.values()].map((v) => ({ ...v, plants: v.plants.size })).sort((a, b) => b.n - a.n), avg };
}

// Los ensayos de Plantas del predio como diseños (field_link.design_json, en Python).
async function plantasTrials(code) {
  if (!pstate) return [];
  const out = [];
  for (const t of pstate.rows("plant_trials").filter((x) => String(x.predio || "").toUpperCase() === code.toUpperCase())) {
    const rows = pstate.rows("plant_rows").filter((r) => r.trial_id === t.uid).sort((a, b) => (a.ord || 0) - (b.ord || 0));
    if (!rows.length || rows.some((r) => !rbk[r.field_key])) continue;
    const plants = pstate.rows("plants");
    const trial = { name: t.name, code: t.code, predio: t.predio, spacing: t.spacing || .7,
      rows: rows.map((r) => ({ label: r.label, holes: plants.filter((p) => p.row_id === r.uid).sort((a, b) => a.pos - b.pos)
        .map((p) => [p.hoyo, p.pos, p.kind, p.variety || "", p.bloque || 0, p.num || 0]) })) };
    try {
      const res = await py("plants_design", [JSON.stringify({ trial, meta: rows.map((r) => ({ field_key: r.field_key, field_n: r.field_n })),
        uid: `plantas-${t.code}` })]);
      const x = typeof res === "string" ? JSON.parse(res) : res;
      fps.set(x.design.uid, x.footprint);
      out.push({ d: x.design, id: null });
    } catch (e) { console.log("ensayo de Plantas", t.code, e.message); }
  }
  return out;
}
const allEntries = () => [...X.entries(), ...extra];

// ------------------------------------------------------------------ geometría (= trial_design.py)
export function offset(geo, u, v) {
  const t = geo.bearing * Math.PI / 180, s = Math.sin(t), c = Math.cos(t), side = geo.side || 1;
  u *= geo.k || 1;                       // largo real / largo del diseño (lo mide el GPS)
  return [u * s + v * side * c, u * c - v * side * s];
}
export function toLatLon(geo, u, v) {
  const [e, n] = offset(geo, u, v);
  return [geo.lat + n / M_LAT, geo.lon + e / (M_LAT * Math.cos(geo.lat * Math.PI / 180))];
}
function centered(fp, lat, lon, bearing, side) {
  const [u0, v0, u1, v1] = fp.extent;
  const geo = { lat, lon, bearing, side, ...(fp.geo?.k ? { k: fp.geo.k } : {}) };
  const [e, n] = offset(geo, (u0 + u1) / 2, (v0 + v1) / 2);
  return { ...geo, lat: lat - n / M_LAT, lon: lon - e / (M_LAT * Math.cos(lat * Math.PI / 180)) };
}
const ll = (plan, x, y) => [(y + plan.geo.y0) / plan.geo.ky, (x + plan.geo.x0) / plan.geo.kx];
function sectorCenter(plan, w) {
  const s = plan.sectors.find((x) => x.equipo === w.equipo && x.sector === w.sector);
  if (!s) return null;
  const big = s.parts.reduce((a, b) => (b.length > a.length ? b : a));
  let x = 0, y = 0;
  for (let i = 0; i < big.length; i += 2) { x += big[i]; y += big[i + 1]; }
  return ll(plan, x / (big.length / 2), y / (big.length / 2));
}
const where = (d) => {
  const n = (s) => { const m = String(s ?? "").match(/\d+/); return m ? parseInt(m[0], 10) : null; };
  return { equipo: n(d.riego), sector: n(d.sector) };
};
const norm = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();

// ------------------------------------------------------------------ página
export async function open(ctx) {
  X = ctx;
  $("dshome").hidden = true;
  $("dsedit").hidden = true;
  $("dsmapview").hidden = false;
  if ($("dslegend")) $("dslegend").hidden = true;
  $("dsmapinfo").innerHTML = `<p class="muted">Cargando el mapa…</p>`;
  predios = (await X.predios()).filter((p) => p.plan?.geo);
  const sel_ = $("dsmappredio");
  sel_.innerHTML = predios.map((p, i) => `<option value="${i}">${esc(p.name)}</option>`).join("");
  sel_.onchange = () => showPredio(predios[+sel_.value]);
  if (!predios.length) { $("dsmapinfo").innerHTML = `<p class="warn">No hay predios con mapa satelital.</p>`; return; }
  // el predio con más ensayos
  const score = (p) => X.entries().filter((e) => inPredio(e.d, p)).length;
  const best = predios.reduce((a, b) => (score(b) > score(a) ? b : a));
  sel_.value = String(predios.indexOf(best));
  await showPredio(best);
}

function inPredio(d, p) {
  if ((d.field || {}).predio === p.code) return true;
  if (d.geo && p.plan.geo) {
    const [lat0, lon0] = ll(p.plan, 0, 0), [lat1, lon1] = ll(p.plan, p.plan.w, p.plan.h);
    const [a, b] = [Math.min(lat0, lat1), Math.max(lat0, lat1)], [c, e] = [Math.min(lon0, lon1), Math.max(lon0, lon1)];
    return d.geo.lat >= a && d.geo.lat <= b && d.geo.lon >= c && d.geo.lon <= e;
  }
  const pl = norm(d.place), names = [p.plan.name, p.name, p.code].map(norm);
  return !!pl && names.some((n) => n === pl || n.includes(pl) || pl.includes(n));
}

async function showPredio(p) {
  predio = p;
  sel = null; placing = null;
  const c = ll(p.plan, p.plan.w / 2, p.plan.h / 2);
  ({ L, map } = await satMap($("dsmap"), c, 16));
  // el contorno del predio, apenas (para ubicarse), sin colores de sectores
  for (const s of p.plan.sectors) {
    const rings = s.parts.map((pt) => { const r = []; for (let i = 0; i < pt.length; i += 2) r.push(ll(p.plan, pt[i], pt[i + 1])); return r; });
    L.polygon(rings, { color: "#ffffff", weight: .6, opacity: .35, fill: false, interactive: false }).addTo(map);
  }
  map.on("zoomend", () => $("dsmap").classList.toggle("zhi", map.getZoom() >= 19));
  map.on("click", () => { if (!placing && sel) { sel = null; paintAll(); info(); } });
  layers = new Map();
  // hileras reales (con lo corregido en Plantas) y los ensayos de Plantas
  $("dsmapinfo").innerHTML = `<p class="muted">Leyendo las hileras y el módulo Plantas…</p>`;
  try { pstate = await X.plantas(); } catch { pstate = null; }
  try { rbk = await X.fieldRows(p.code, pstate); } catch { rbk = {}; }
  extra = await plantasTrials(p.code);
  // los diseños sin ubicar con sector y equipo anotados se ubican solos sobre sus hileras
  for (const e of X.entries()) {
    const d = e.d;
    if (d.geo || d.field || d.map_off || d.source === "plantas" || !Object.keys(rbk).length) continue;
    if (!inPredio(d, p) && d.place) continue;
    if (!((d.sector && d.riego) || (d.rows || []).some((r) => r.sector || r.riego))) continue;   // sin dónde: a mano
    if (!segmentOptions(d, Object.values(rbk)).length) continue;
    const fp = await footprint(d);
    fps.set(d.uid, fp);
    const len = Math.max(0, ...fp.shapes.map((sh) => sh.u1));
    const o = autoOption(d, Object.values(rbk), len);
    if (!o) continue;
    d.field = { predio: p.code, keys: [...o.keys], head: d.head || "N", shift: 0, shifts: {}, auto: true };
    try { await X.save(e); } catch { /* se intenta al guardar de nuevo */ }
  }
  const mine = allEntries().filter((e) => inPredio(e.d, p));
  await Promise.all(mine.filter((e) => !fps.has(e.d.uid) || e.d.source !== "plantas")
    .map(async (e) => { fps.set(e.d.uid, await footprint(e.d)); }));
  for (const e of mine) draw(e);
  fitAll();
  info();
}

async function footprint(d) {
  const out = await py("design_footprint", [JSON.stringify(d)]);
  return typeof out === "string" ? JSON.parse(out) : out;
}

function fitAll() {
  const b = [];
  for (const { group } of layers.values()) group.eachLayer((l) => l.getBounds && b.push(l.getBounds()));
  if (b.length) map.fitBounds(b.reduce((a, x) => a.extend(x), L.latLngBounds(b[0].getSouthWest(), b[0].getNorthEast())).pad(.4), { maxZoom: 19 });
  else map.fitBounds(L.latLngBounds(ll(predio.plan, 0, 0), ll(predio.plan, predio.plan.w, predio.plan.h)));
}

function colorOf(d, code) { return (d.treatments.find((t) => t.code === code) || {}).color || "#888888"; }

// Dibuja un ensayo: ubicado, sus parcelas; sin ubicar, un pin en su sector.
function draw(e) {
  const d = e.d, fp = fps.get(d.uid);
  const old = layers.get(d.uid);
  if (old) old.group.remove();
  const group = L.layerGroup().addTo(map);
  const mine = placing?.entry === e;
  const geo = mine ? placing.geo : d.geo;
  const shapes = [];
  const polys = d.layout === "sectores" ? sectorPolys(d) : fp && (!mine && d.field ? fieldPolys(d, fp) : null)
    || (geo && fp ? fp.shapes.map((sh) => ({ sh, poly: [[sh.u0, sh.v0], [sh.u1, sh.v0], [sh.u1, sh.v1], [sh.u0, sh.v1]]
      .map(([u, v]) => toLatLon(geo, u, v)) })) : null);
  if (polys && polys.length) {
    const focus = sel === d.uid || mine;
    let head = null;
    for (const { sh, poly } of polys) {
      if (sh.row === 0 && sh.item === 0) head = poly[0];
      const plot = sh.kind === "plot";
      const [fill, stroke] = plot ? [colorOf(d, sh.code), colorOf(d, sh.code)] : KIND[sh.kind] || ["#ddd", "#aaa"];
      const pl = L.polygon(poly, { color: stroke, weight: plot ? 1.4 : .8, fillColor: fill,
        fillOpacity: plot ? (focus ? .75 : .6) : (focus ? .55 : .35), opacity: .95 }).addTo(group);
      pl.on("click", (ev) => { L.DomEvent.stopPropagation(ev); if (!placing) pick(e, sh); });
      pl.on("mousedown", (ev) => placing?.entry === e && startDrag(ev));
      if (plot) pl.bindTooltip(`${esc(sh.code)}${repTag(d, sh.rep)}`, { permanent: true, direction: "center", className: "plotlbl" });
      shapes.push({ sh, pl });
    }
    // el nombre del ensayo junto a su primera cabecera
    L.marker(head || polys[0].poly[0], { interactive: true, icon: L.divIcon({ className: "trialname",
      html: `<span style="border-color:${(d.treatments[0] || {}).color || "#2E7D5B"}">${esc(d.name)}</span>`, iconSize: null }) })
      .on("click", () => !placing && select(e)).addTo(group);
  } else {
    const c = sectorCenter(predio.plan, where(d));
    if (c) {
      L.marker(c, { icon: L.divIcon({ className: "trialname unplaced", html: `<span>📍 ${esc(d.name)} · sin ubicar</span>`, iconSize: null }) })
        .on("click", () => select(e)).addTo(group);
    }
  }
  // marcas tomadas con el GPS en terreno (Seguimiento GPS de la app)
  for (const m of d.gps?.marks || []) {
    const [i, end] = String(m.key).split(":");
    const col = (m.acc || 9) <= 1.5 ? "#2E9E5B" : (m.acc || 9) <= 3 ? "#D08A2E" : "#C0392B";
    L.circleMarker([m.lat, m.lon], { radius: 6, color: "#fff", weight: 1.5, fillColor: col, fillOpacity: 1 })
      .bindTooltip(`GPS · ${end === "head" ? "Inicio" : "Fin"} ${esc((d.rows[+i] || {}).name || "")} · ±${(+m.acc || 0).toFixed(2)} m`)
      .addTo(group);
  }
  layers.set(d.uid, { group, shapes, entry: e });
}
const repTag = (d, r) => (d.reps.length > 1 ? `R${r + 1}` : "");
// Diseño por sectores: cada parcela es el sector completo del mapa del predio.
function sectorPolys(d) {
  const out = [];
  (d.blocks || []).forEach((b, i) => {
    const sec = (predio.plan.sectors || []).find((s) => s.id === b.sid);
    if (!sec || !sec.parts?.length) return;
    const ring = sec.parts.reduce((a, x) => (x.length > a.length ? x : a));
    const poly = [];
    for (let k = 0; k + 1 < ring.length; k += 2) poly.push(ll(predio.plan, ring[k], ring[k + 1]));
    out.push({ sh: { kind: "plot", code: b.code, rep: b.rep, row: i, item: 0, block: b, plants: b.plants, row_name: b.name }, poly });
  });
  return out;
}
function paintAll() { for (const { entry } of layers.values()) draw(entry); }

function select(e) {
  sel = e.d.uid;
  paintAll();
  const l = layers.get(sel);
  const b = [];
  l.group.eachLayer((x) => x.getBounds && b.push(x.getBounds()));
  if (b.length) map.fitBounds(b.reduce((a, x) => a.extend(x), L.latLngBounds(b[0].getSouthWest(), b[0].getNorthEast())).pad(.15), { maxZoom: 21 });
  info(e);
}

function pick(e, sh) {
  if (sel !== e.d.uid) { select(e); }
  const l = layers.get(e.d.uid);
  for (const { sh: s, pl } of l.shapes) {
    const same = sh.kind === "plot" && s.kind === "plot" && s.code === sh.code;
    pl.setStyle({ weight: s === sh ? 4 : same ? 2.2 : (s.kind === "plot" ? 1.4 : .8), color: s === sh ? "#FFFFFF" : pl.options.fillColor });
  }
  info(e, sh);
}

// ------------------------------------------------------------------ panel
function harvestOf(d) {
  return (X.harvestCached?.() || []).find((s) => s.design === d.uid || norm(s.name) === norm(d.name));
}

function info(e = null, sh = null) {
  const box = $("dsmapinfo");
  if (placing) return placeUi();
  if (!e) {
    const mine = allEntries().filter((x) => inPredio(x.d, predio));
    const others = X.entries().filter((x) => !inPredio(x.d, predio));
    box.innerHTML = `<div class="label">ENSAYOS EN ${esc(predio.name.toUpperCase())}</div>`
      + (mine.length ? "" : `<p class="muted small">Ningún diseño está en este predio todavía.</p>`);
    for (const x of mine) box.appendChild(trialRow(x));
    if (others.length) {
      box.insertAdjacentHTML("beforeend", `<div class="label" style="margin-top:12px">OTROS DISEÑOS (UBICAR AQUÍ)</div>`);
      for (const x of others) box.appendChild(trialRow(x, true));
    }
    box.insertAdjacentHTML("beforeend", `<p class="muted small" style="margin-top:10px">Toque un ensayo para acercarse; toque una parcela para ver sus datos.</p>`);
    return;
  }
  const d = e.d;
  const hv = harvestOf(d);
  const tot = {};
  for (const s of (d.layout === "sectores" ? d.blocks : fps.get(d.uid)?.shapes) || []) {
    if (d.layout === "sectores" || s.kind === "plot") (tot[s.code] ||= { plants: 0, n: 0 }).plants += s.plants;
  }
  let h = `<div class="dsmapback"><button class="ghost" id="dsmapall">‹ Todos</button></div>
    <h3>${esc(d.name)}</h3><div class="muted small">${esc([d.place, d.sector && `sector ${d.sector}`, d.riego && `equipo ${d.riego}`,
      d.layout === "sectores" ? `${d.blocks.length} sectores completos` : `${d.rows.length} hileras`].filter(Boolean).join(" · "))}</div>`;
  if (hv) h += `<div class="mapharv">🚜 Cosecha: ${esc(harvestText(hv))}</div>`;
  if (d.gps?.fit && d.geo) h += `<div class="mapharv">📡 Ubicado con GPS en terreno · ${(d.gps.marks || []).length} marcas · ±${(+d.gps.fit.rms).toFixed(2)} m</div>`;
  if (sh && sh.block) {
    const b = sh.block, t = d.treatments.find((x) => x.code === b.code) || { color: "#888", name: "" };
    const same = d.blocks.filter((x) => x.code === b.code);
    h += `<div class="plotcard" style="--c:${t.color}"><div class="pc-head"><b>${esc(b.code)}</b> ${esc(t.name || "")}<span>${esc((d.reps[b.rep] || {}).name || "")}</span></div>
      <div class="pc-grid"><div><small>Sector</small><b>${esc(b.name)}</b></div><div><small>Superficie</small><b>${fmt(b.ha)} ha</b></div>
        <div><small>Plantas (aprox.)</small><b>${b.plants}</b></div></div>
      <div class="pc-sub">Todo ${esc(b.code)}: ${same.length} sector(es) · ${fmt(same.reduce((a, x) => a + x.ha, 0))} ha · ${fmt(d.density || 4666)} plantas/ha</div></div>`;
  } else if (sh && sh.kind === "plot") {
    const i = plotInfo(d, sh);
    h += `<div class="plotcard" style="--c:${i.color}"><div class="pc-head"><b>${esc(i.code)}</b> ${esc(i.name)}<span>${esc(i.rep)}</span></div>
      <div class="pc-grid">
        <div><small>Hilera</small><b>${esc(i.row)}</b></div>
        <div><small>Plantas</small><b>${i.plants}</b></div>
        <div><small>Desde la cabecera</small><b>${fmt(i.from)} – ${fmt(i.to)} m</b></div>
        ${i.polines ? `<div><small>Largo</small><b>${esc(i.polines)}</b></div>` : ""}
      </div>
      <div class="pc-sub">Todo el ${esc(i.term)} ${esc(i.code)}: <b>${i.total_plants}</b> plantas en <b>${i.total_plots}</b> parcelas
        (${i.reps} repeticiones) · hileras ${esc(i.rows.join(", ").replace(/Hilera /g, ""))}</div></div>`;
    h += plantsCard(d, sh);
  } else if (sh) {
    h += `<div class="plotcard" style="--c:${(KIND[sh.kind] || [])[1] || "#999"}"><div class="pc-head"><b>${esc((KIND[sh.kind] || [])[2] || sh.kind)}</b>
      <span>${esc(sh.row_name)}</span></div><div class="pc-grid"><div><small>Desde la cabecera</small><b>${fmt(sh.a)} – ${fmt(sh.b)} m</b></div>
      ${sh.holes ? `<div><small>Hoyos</small><b>${sh.holes}</b></div>` : ""}</div></div>`;
  } else {
    h += `<div class="muted small" style="margin:8px 0">Toque una parcela para ver sus datos.</div>`;
  }
  h += `<div class="label" style="margin-top:10px">${esc((d.term === "var" ? "Variedades" : "Tratamientos").toUpperCase())}</div>`
    + d.treatments.filter((t) => tot[t.code]).map((t) => `<div class="maptr"><i style="background:${t.color}"></i><b>${esc(t.code)}</b>
      <span>${esc(t.name)}</span><em>${tot[t.code].plants}</em></div>`).join("");
  const opts = d.source === "plantas" ? [] : segmentOptions(d, Object.values(rbk));
  if (d.source === "plantas") h += `<p class="muted small">Ensayo del módulo Plantas (se edita en la app: Plantas).</p>`;
  else if (d.layout === "sectores") h += `<p class="muted small">Ensayo por sectores completos: se marca en el diseño, tocando cada sector.</p>
    <div class="dsadd"><button class="primary" id="dsmapopen">Abrir el diseño</button></div>`;
  else h += `<div class="dsadd">${opts.length ? `<button class="primary" id="dsmapfield">${d.field ? "Cambiar hileras" : "Ubicar por hileras"}</button>` : ""}
    <button class="${opts.length ? "ghost" : "primary"}" id="dsmappick">Elegir sus hileras reales…</button>
    <button class="ghost" id="dsmapplace">${d.geo || d.field ? "✥ Ajustar a mano" : "📍 Ubicar a mano"}</button>
    <button class="ghost" id="dsmapopen">Abrir plano</button></div>
    <div class="dsadd"><button class="ghost" id="dsmapauto">Reposicionar por sector y equipo</button>
    ${d.geo || d.field ? `<button class="ghost danger" id="dsmapoff">Quitar del mapa</button>` : ""}</div>`;
  if (d.field && d.source !== "plantas") {
    h += `<div class="label" style="margin-top:10px">AJUSTAR SOBRE LAS HILERAS</div>
      <p class="muted small">${d.field.auto ? "Se ubicó solo por su sector y equipo. " : ""}Corrido ${fmt(+d.field.shift || 0)} m hacia el pie.
        Si no calza, córralo a lo largo o ponga cada hilera donde corresponde.</p>
      <div class="cochips">${[["‹ 5 m", -5], ["‹ 1 m", -1], ["1 m ›", 1], ["5 m ›", 5]].map(([t, m]) =>
        `<button class="chip" style="--c:#1F3B2D" data-sh="${m}"><span>${t}</span></button>`).join("")}
        <button class="chip" style="--c:#1F3B2D" id="dsmaprows"><span>Separar hileras (hilera por hilera)…</span></button></div>
      <p class="muted small" style="margin-top:8px">Tamaño de todo el ensayo: <b>${Math.round((+d.field.size || 1) * 100)} %</b>
        (cada hilera se ajusta en «Separar hileras»)</p>
      <div class="cochips">${[["− 5 %", .95], ["− 1 %", .99], ["+ 1 %", 1.01], ["+ 5 %", 1.05]].map(([t, k]) =>
        `<button class="chip" style="--c:#1F3B2D" data-sz="${k}"><span>${t}</span></button>`).join("")}
        <button class="chip" style="--c:#1F3B2D" data-sz="1"><span>100 %</span></button></div>`;
  } else if (d.geo && d.source !== "plantas") {
    h += `<p class="muted small">¿Alguna hilera está en otra parte del predio? Ubíquelo primero con «Ubicar por hileras»;
      después «Separar hileras» le deja poner cada una sobre su hilera real.</p>`;
  }
  $("dsmapinfo").innerHTML = h;
  document.querySelectorAll("#dsmapinfo [data-sh]").forEach((b) => (b.onclick = async () => {
    d.field.shift = Math.round(((+d.field.shift || 0) + +b.dataset.sh) * 100) / 100;
    delete d.field.auto;
    draw(e); paintAll();
    try { await X.save(e); } catch (er) { $("dsmapmsg").textContent = er.message; }
    info(e);
  }));
  document.querySelectorAll("#dsmapinfo [data-sz]").forEach((b) => (b.onclick = async () => {
    const k = +b.dataset.sz;
    d.field.size = k === 1 ? 1 : Math.round((+d.field.size || 1) * k * 1000) / 1000;
    if (d.field.size === 1) delete d.field.size;
    delete d.field.auto;
    draw(e); paintAll();
    try { await X.save(e); } catch (er) { $("dsmapmsg").textContent = er.message; }
    info(e);
  }));
  if ($("dsmaprows")) $("dsmaprows").onclick = () => rowsUi(e);
  if ($("dsmapauto")) $("dsmapauto").onclick = async () => {
    const fp = fps.get(d.uid) || await footprint(d);
    const o = autoOption(d, Object.values(rbk), Math.max(0, ...fp.shapes.map((sh) => sh.u1)));
    if (!o) { $("dsmapmsg").textContent = "Anote su sector y equipo de riego (en el diseño) para ubicarlo solo"; return; }
    delete d.geo; delete d.map_off;
    d.field = { predio: predio.code, keys: [...o.keys], head: d.head || "N", shift: 0, shifts: {}, auto: true };
    draw(e); paintAll();
    try { await X.save(e); $("dsmapmsg").textContent = "Ubicado de nuevo según su sector y equipo ✓"; } catch (er) { $("dsmapmsg").textContent = er.message; }
    select(e);
  };
  if ($("dsmapoff")) $("dsmapoff").onclick = async () => {
    if (!confirm(`¿Quitar «${d.name}» del mapa? El diseño no se borra; queda sin ubicar.`)) return;
    delete d.geo; d.field = null; d.map_off = true;
    const l = layers.get(d.uid);
    if (l) { l.group.remove(); layers.delete(d.uid); }
    try { await X.save(e); $("dsmapmsg").textContent = "Quitado del mapa"; } catch (er) { $("dsmapmsg").textContent = er.message; }
    sel = null; draw(e); paintAll(); info();
  };
  $("dsmapall").onclick = () => { sel = null; paintAll(); fitAll(); info(); };
  if ($("dsmapfield")) $("dsmapfield").onclick = () => fieldUi(e);
  if ($("dsmappick")) $("dsmappick").onclick = () => pickRowsUi(e);
  if ($("dsmapplace")) $("dsmapplace").onclick = () => startPlace(e);
  if ($("dsmapopen")) $("dsmapopen").onclick = () => X.openDesign(d.uid);
}

function trialRow(x, other = false) {
  const b = document.createElement("button");
  b.className = "maptrial";
  const col = (x.d.treatments[0] || {}).color || "#2E7D5B";
  const placed = x.d.geo || x.d.field;
  b.innerHTML = `<i style="background:${col}"></i><span><b>${esc(x.d.name)}</b><small>${esc(other ? (x.d.place || "sin predio")
    : x.d.source === "plantas" ? "ensayo de Plantas · sobre sus hileras" : x.d.field ? "sobre sus hileras reales"
      : placed ? "en el mapa" : "sin ubicar")}</small></span>`;
  b.onclick = () => (other || !placed ? locate(x) : select(x));
  return b;
}
function locate(x) {
  if (segmentOptions(x.d, Object.values(rbk)).length) fieldUi(x);
  else startPlace(x);
}

// Hilera por hilera: sobre qué hilera real va cada una (las que están en otro lugar) y cuánto se corre.
function rowsUi(e) {
  const d = e.d, f = d.field;
  const keys = [...f.keys], shifts = { ...(f.shifts || {}) }, sizes = { ...(f.sizes || {}) };
  const pct = (i) => Math.round((+f.size || 1) * (+sizes[i] || 1) * 100);
  // «Al largo real»: el tamaño con que la hilera del diseño ocupa justo su hilera real
  const fit = (i) => {
    const r = rbk[keys[i]], fp = fps.get(d.uid);
    let len = 0;
    for (const sh of fp?.shapes || []) if (sh.row === i) len = Math.max(len, sh.u1);
    if (!r || !(len > 0)) return;
    const L = +r.L || 0, auto = Math.min(1, L / len);
    sizes[i] = Math.round(L / (len * auto * (+f.size || 1)) * 1000) / 1000;
  };
  const label = (k) => { const r = rbk[k] || {}; return `${r.n ?? "?"}${r.ns ? " " + r.ns : ""} · S${r.s ?? "?"} E${r.e ?? "?"}`; };
  const paint = () => {
    $("dsmapinfo").innerHTML = `<h3>«${esc(d.name)}» · hilera por hilera</h3>
      <p class="muted small">Si una hilera está en otra parte del predio, escriba en «Otra hilera» el número de su hilera
        real y elija cuál (sector, equipo y tramo). «Correr» la mueve a lo largo; «Tamaño» la agranda o achica, y
        «Al largo real» hace que ocupe toda su hilera.</p>
      <div class="rfrows">${d.rows.map((r, i) => `<div class="sepbox">
        <div class="sephead"><b>${esc(r.name.replace("Hilera ", "H"))}</b> → ${esc(label(keys[i]))}${+shifts[i] ? ` (${+shifts[i] > 0 ? "+" : ""}${fmt(+shifts[i])} m)` : ""}</div>
        <div class="sepctl"><span>Otra hilera</span><input type="number" placeholder="n.º" data-n="${i}" class="short">
          <span>Correr</span><button class="ghost" data-m="${i}:-1">‹ 1 m</button><button class="ghost" data-m="${i}:1">1 m ›</button></div>
        <div class="sepctl"><span>Tamaño <b>${pct(i)} %</b></span><button class="ghost" data-z="${i}:0.95">−</button><button class="ghost" data-z="${i}:1.05">+</button>
          <button class="ghost" data-fit="${i}" title="Que ocupe todo el largo de su hilera real">Al largo real</button></div>
        <div class="cochips" data-pick="${i}"></div></div>`).join("")}</div>
      <div class="dsadd"><button class="ghost" id="dsrcancel">Cancelar</button><button class="primary" id="dsrok">Guardar</button></div>`;
    document.querySelectorAll("#dsmapinfo [data-m]").forEach((b) => (b.onclick = () => {
      const [i, m] = b.dataset.m.split(":").map(Number);
      shifts[i] = Math.round(((+shifts[i] || 0) + m) * 100) / 100; paint();
    }));
    document.querySelectorAll("#dsmapinfo [data-z]").forEach((b) => (b.onclick = () => {
      const [i, k] = b.dataset.z.split(":").map(Number);
      sizes[i] = Math.round((+sizes[i] || 1) * k * 1000) / 1000; paint();
    }));
    document.querySelectorAll("#dsmapinfo [data-fit]").forEach((b) => (b.onclick = () => { fit(+b.dataset.fit); paint(); }));
    document.querySelectorAll("#dsmapinfo [data-n]").forEach((inp) => (inp.oninput = inp.onchange = () => {
      const i = +inp.dataset.n, n = +inp.value;
      const hits = Object.values(rbk).filter((r) => r.n === n).slice(0, 8);
      const box = document.querySelector(`#dsmapinfo [data-pick="${i}"]`);
      box.innerHTML = hits.length ? hits.map((r) => `<button class="chip" style="--c:#1F3B2D" data-k="${esc(r.key)}"><span>${esc(d.rows[i].name)} → ${esc(label(r.key))} · ${Math.round(+r.L || 0)} m</span></button>`).join("")
        : `<span class="muted small">No hay una hilera ${n} en este predio.</span>`;
      box.querySelectorAll("[data-k]").forEach((b) => (b.onclick = () => { keys[i] = b.dataset.k; paint(); }));
    }));
    $("dsrcancel").onclick = () => info(e);
    $("dsrok").onclick = async () => {
      d.field.keys = keys;
      d.field.shifts = Object.fromEntries(Object.entries(shifts).filter(([, v]) => +v));
      d.field.sizes = Object.fromEntries(Object.entries(sizes).filter(([, v]) => +v && +v !== 1));
      delete d.field.auto;
      draw(e); paintAll();
      try { await X.save(e); $("dsmapmsg").textContent = "Guardado ✓"; } catch (er) { $("dsmapmsg").textContent = er.message; }
      info(e);
    };
  };
  paint();
}

// Elegir a mano la hilera real de cada hilera del diseño (sirve aunque sus nombres no sean los
// números reales, p. ej. «Hilera 1…4»): al elegir una, las siguientes sin elegir se llenan con las
// correlativas del mismo sector, equipo y tramo.
function pickRowsUi(e) {
  const d = e.d, f = d.field || {};
  const keys = d.rows.map((_, i) => (f.keys || [])[i] || null);
  let head = f.head || d.head || "N";
  const manual = new Set();
  const all = Object.values(rbk).filter((r) => !r.hidden);
  const label = (k) => { const r = rbk[k]; return r ? `${r.n}${r.ns ? " " + r.ns : ""} · S${r.s} E${r.e} · ${Math.round(+r.L || 0)} m` : "sin elegir"; };
  const paint = (msg = "") => {
    $("dsmapinfo").innerHTML = `<h3>«${esc(d.name)}» · sus hileras reales</h3>
      <p class="muted small">Escriba el número de la hilera real de cada hilera del diseño y elija cuál (sector, equipo y tramo).
        Al elegir una, las siguientes se llenan con las correlativas; cámbielas si alguna está en otra parte.</p>
      <div class="rfrows">${d.rows.map((r, i) => `<div class="sepbox">
        <div class="sephead"><b>${esc(r.name)}</b> → ${esc(label(keys[i]))}</div>
        <div class="sepctl"><span>Hilera real n.º</span><input type="number" placeholder="n.º" data-n="${i}" class="short"></div>
        <div class="cochips" data-pick="${i}"></div></div>`).join("")}</div>
      <div class="label" style="margin-top:10px">LA CABECERA QUEDA AL</div>
      <div class="cochips">${[["N", "Norte"], ["S", "Sur"], ["E", "Este"], ["O", "Oeste"]].map(([k, n]) =>
        `<button class="chip${k === head ? " on" : ""}" style="--c:#1F3B2D" data-h="${k}"><span>${n}</span></button>`).join("")}</div>
      ${msg ? `<p class="small" style="color:#A8184A">${esc(msg)}</p>` : ""}
      <div class="dsadd"><button class="ghost" id="dspcancel">Cancelar</button><button class="primary" id="dspok">Ubicar</button></div>`;
    document.querySelectorAll("#dsmapinfo [data-h]").forEach((b) => (b.onclick = () => { head = b.dataset.h; paint(); }));
    document.querySelectorAll("#dsmapinfo [data-n]").forEach((inp) => (inp.oninput = () => {
      const i = +inp.dataset.n, n = +inp.value, box = document.querySelector(`#dsmapinfo [data-pick="${i}"]`);
      const hits = all.filter((r) => r.n === n).slice(0, 8);
      box.innerHTML = hits.length ? hits.map((r) => `<button class="chip" style="--c:#1F3B2D" data-k="${esc(r.key)}"><span>${esc(label(r.key))}</span></button>`).join("")
        : (inp.value ? `<span class="muted small">No hay una hilera ${n} en este predio.</span>` : "");
      box.querySelectorAll("[data-k]").forEach((b) => (b.onclick = () => {
        const r0 = rbk[b.dataset.k];
        keys[i] = r0.key; manual.add(i);
        const step = (r0.n >= ((rbk[keys[i - 1]] || {}).n ?? -Infinity)) ? 1 : -1;
        for (let j = i + 1, n2 = r0.n + step; j < keys.length; j++, n2 += step) {
          if (manual.has(j)) break;                                  // ya elegida a mano en esta ventana
          const nx = all.find((r) => r.n === n2 && r.s === r0.s && r.e === r0.e && (r.ns || "") === (r0.ns || ""));
          if (!nx) break;
          keys[j] = nx.key;
        }
        paint();
      }));
    }));
    $("dspcancel").onclick = () => info(d.geo || d.field ? e : null);
    $("dspok").onclick = async () => {
      if (keys.some((k) => !k)) { paint("Falta elegir la hilera real de: " + d.rows.filter((_, i) => !keys[i]).map((r) => r.name).join(", ")); return; }
      const same = JSON.stringify(f.keys) === JSON.stringify(keys);
      delete d.geo; delete d.map_off;
      d.field = { predio: predio.code, keys: [...keys], head, shift: same ? +f.shift || 0 : 0, shifts: same ? { ...(f.shifts || {}) } : {},
        ...(f.size ? { size: f.size } : {}), ...(same && f.sizes ? { sizes: { ...f.sizes } } : {}) };
      if (!d.head) d.head = head;
      if (!fps.has(d.uid)) fps.set(d.uid, await footprint(d));
      const l = layers.get(d.uid);
      if (l) { l.group.remove(); layers.delete(d.uid); }
      try { await X.save(e); $("dsmapmsg").textContent = "Ubicado sobre sus hileras ✓"; } catch (er) { $("dsmapmsg").textContent = er.message; }
      draw(e); paintAll();
      select(e);
    };
  };
  paint();
}

// Ubicar por hileras: dónde están en el predio las hileras del diseño y hacia dónde la cabecera.
function fieldUi(e) {
  const d = e.d, opts = segmentOptions(d, Object.values(rbk));
  let pick_ = opts.find((o) => JSON.stringify(o.keys) === JSON.stringify((d.field || {}).keys)) || opts[0];
  let head = (d.field || {}).head || d.head || "N";
  const nums = d.rows.map((r) => rowNumber(r.name)).join(", ");
  const paint = () => {
    $("dsmapinfo").innerHTML = `<h3>Ubicar «${esc(d.name)}» por hileras</h3>
      <p class="muted small">Las hileras ${esc(nums)} están en estos lugares del predio. Elija el del ensayo y hacia dónde queda su cabecera.</p>
      <div class="cochips">${opts.map((o, i) => `<button class="chip${o === pick_ ? " on" : ""}" style="--c:#1F3B2D" data-o="${i}"><span>${esc(o.label)}</span></button>`).join("")}</div>
      <div class="label" style="margin-top:10px">LA CABECERA QUEDA AL</div>
      <div class="cochips">${[["N", "Norte"], ["S", "Sur"], ["E", "Este"], ["O", "Oeste"]].map(([k, n]) =>
        `<button class="chip${k === head ? " on" : ""}" style="--c:#1F3B2D" data-h="${k}"><span>${n}</span></button>`).join("")}</div>
      <div class="dsadd"><button class="ghost" id="dsfcancel">Cancelar</button><button class="primary" id="dsfok">Ubicar</button></div>`;
    document.querySelectorAll("#dsmapinfo [data-o]").forEach((b) => (b.onclick = () => { pick_ = opts[+b.dataset.o]; paint(); }));
    document.querySelectorAll("#dsmapinfo [data-h]").forEach((b) => (b.onclick = () => { head = b.dataset.h; paint(); }));
    $("dsfcancel").onclick = () => info(d.geo || d.field ? e : null);
    $("dsfok").onclick = async () => {
      const same = JSON.stringify((d.field || {}).keys) === JSON.stringify(pick_.keys);
      delete d.map_off;
      d.field = { predio: predio.code, keys: [...pick_.keys], head, shift: same ? +d.field.shift || 0 : 0, shifts: same ? { ...(d.field.shifts || {}) } : {},
        ...(same && d.field.size ? { size: d.field.size } : {}), ...(same && d.field.sizes ? { sizes: { ...d.field.sizes } } : {}) };
      if (!d.rows.some((r) => r.sector || r.riego)) { d.sector = String(pick_.s); d.riego = String(pick_.e); }
      if (!d.head) d.head = head;
      if (!fps.has(d.uid)) fps.set(d.uid, await footprint(d));
      try { await X.save(e); $("dsmapmsg").textContent = "Ubicado sobre sus hileras ✓"; } catch (er) { $("dsmapmsg").textContent = er.message; }
      if (!layers.has(d.uid)) draw(e);
      select(e);
    };
  };
  paint();
}

function plantsCard(d, sh) {
  if (!sh.field_key) return "";
  const [lo, hi] = fromSouth(d, sh.row, sh.group_a ?? sh.a, sh.group_b ?? sh.b);
  const x = plantsData(sh.field_key, lo, hi);
  if (!pstate) return `<div class="plantscard"><div class="label">EN PLANTAS</div><p class="muted small">No se pudieron leer los datos del módulo Plantas.</p></div>`;
  if (!x) return `<div class="plantscard"><div class="label">EN PLANTAS</div><p class="muted small">Esta parcela no tiene plantas registradas en Plantas.</p></div>`;
  const names = Object.fromEntries(MEASURES);
  return `<div class="plantscard"><div class="label">EN PLANTAS</div>
    <div><b>${x.plants}</b> plantas · ${x.alive} vivas${x.dead ? ` · ${x.dead} muertas` : ""}${x.fails ? ` · ${x.fails} fallas` : ""}</div>
    ${x.events.length ? x.events.slice(0, 6).map((v) => `<div class="pev">⚠ <b>${esc(v.name || KIND_NAME[v.kind] || v.kind)}</b> · ${v.plants} planta${v.plants !== 1 ? "s" : ""}
      · último ${esc(v.last.slice(8, 10))}/${esc(v.last.slice(5, 7))}</div>`).join("") : `<div class="muted small">Sin enfermedades, plagas ni daños anotados.</div>`}
    ${Object.keys(x.avg).length ? `<div class="muted small">Promedio (última medición): ${Object.entries(x.avg).map(([k, v]) => `${names[k]} ${fmt(v)}`).join(" · ")}</div>` : ""}
  </div>`;
}

function harvestText(s) {
  const p = (s.passes || []).filter((x) => !x.deleted).map((x) => x.date).sort();
  if (!p.length) return "sin pasadas anotadas";
  const last = p[p.length - 1];
  const add = (iso, n) => { const t = new Date(`${iso}T00:00:00Z`); t.setUTCDate(t.getUTCDate() + n); return t.toISOString().slice(5, 10).split("-").reverse().join("/"); };
  return `última pasada ${last.slice(5).split("-").reverse().join("/")} · próxima ${add(last, s.every_min || 2)}–${add(last, s.every_max || 3)}`;
}

// = trial_design.plot_info
function plotInfo(d, sh) {
  const tr = d.treatments.find((t) => t.code === sh.code) || {};
  const rep = d.reps[Math.min(sh.rep, d.reps.length - 1)] || {};
  const shapes = (fps.get(d.uid)?.shapes || []).filter((s) => s.kind === "plot" && s.code === sh.code);
  const groups = new Set(shapes.map((s) => `${s.row}:${s.group_a}`));
  const reps = new Set(shapes.map((s) => s.rep));
  const rows = [...new Set(shapes.map((s) => s.row_name))];
  const np = Math.round(sh.holes / (d.per_polin || 13) * 10) / 10;
  const pol = d.unit === "polines" ? `${fmt(np)} ${np === 1 ? "polín" : "polines"}` : "";
  return { code: sh.code, name: tr.name || "", color: tr.color || "#888", rep: rep.name || "", row: sh.row_name,
    plants: sh.group_plants ?? sh.plants, from: sh.group_a ?? sh.a, to: sh.group_b ?? sh.b, polines: pol,
    total_plants: shapes.reduce((a, s) => a + s.plants, 0), total_plots: groups.size, reps: reps.size, rows,
    term: d.term === "var" ? "variedad" : "tratamiento" };
}

// ------------------------------------------------------------------ ubicar (mover y girar)
async function startPlace(e) {
  const d = e.d;
  if (!fps.has(d.uid)) fps.set(d.uid, await footprint(d));
  const fp = fps.get(d.uid);
  let geo = d.geo ? { ...d.geo } : null;
  if (!geo && d.field) {                       // parte desde donde está sobre sus hileras
    const ps = fieldPolys(d, fp);
    if (ps) {
      const pts = ps.flatMap((x) => x.poly);
      const lat = pts.reduce((a, p) => a + p[0], 0) / pts.length, lon = pts.reduce((a, p) => a + p[1], 0) / pts.length;
      geo = centered(fp, lat, lon, fp.bearing, fp.side);
    }
  }
  if (!geo) {
    const c = sectorCenter(predio.plan, where(d)) || [map.getCenter().lat, map.getCenter().lng];
    geo = centered(fp, c[0], c[1], fp.bearing, fp.side);
  }
  placing = { entry: e, geo, rowGap: d.row_gap || fp.row_gap };
  sel = d.uid;
  if (!layers.has(d.uid)) draw(e);
  paintAll();
  const ctr = toLatLon(geo, (fp.extent[0] + fp.extent[2]) / 2, (fp.extent[1] + fp.extent[3]) / 2);
  map.setView(ctr, Math.max(map.getZoom(), 18));
  placeUi();
}

function placeUi() {
  const p = placing, g = p.geo;
  $("dsmapinfo").innerHTML = `<h3>Ubicar «${esc(p.entry.d.name)}»</h3>
    <p class="muted small">Arrastre el ensayo sobre sus hileras en la imagen y gírelo hasta que calce. La cabecera es el
      extremo donde está el nombre.</p>
    <div class="label">GIRAR</div>
    <div class="dsadd"><button class="ghost" data-rot="-5">↺ 5°</button><button class="ghost" data-rot="-1">↺ 1°</button>
      <b id="dsmaprot">${Math.round(g.bearing)}°</b><button class="ghost" data-rot="1">↻ 1°</button><button class="ghost" data-rot="5">↻ 5°</button></div>
    <input id="dsmaprotr" type="range" min="0" max="359" step="1" value="${Math.round(g.bearing)}" style="width:100%">
    <div class="label">MOVER UN POCO</div>
    <div class="dsadd"><button class="ghost" data-mv="0,1">↑</button><button class="ghost" data-mv="0,-1">↓</button>
      <button class="ghost" data-mv="-1,0">←</button><button class="ghost" data-mv="1,0">→</button><span class="muted small">1 m</span></div>
    <div class="dsadd"><label class="muted small">Entre hileras <input id="dsmapgap" class="short" value="${fmt(p.rowGap)}"> m</label>
      <button class="ghost" id="dsmapside">⇄ Hileras al otro lado</button></div>
    <div class="dsadd"><button class="ghost" id="dsmapcancel">Cancelar</button><button class="primary" id="dsmapsave">Guardar ubicación</button></div>`;
  const redraw = () => { draw(p.entry); $("dsmaprot").textContent = `${Math.round(p.geo.bearing)}°`; $("dsmaprotr").value = Math.round(p.geo.bearing); };
  document.querySelectorAll("#dsmapinfo [data-rot]").forEach((b) => (b.onclick = () => rotate(+b.dataset.rot, redraw)));
  $("dsmaprotr").oninput = (ev) => rotate(+ev.target.value - p.geo.bearing, redraw);
  document.querySelectorAll("#dsmapinfo [data-mv]").forEach((b) => (b.onclick = () => {
    const [de, dn] = b.dataset.mv.split(",").map(Number);
    p.geo.lat += dn / M_LAT; p.geo.lon += de / (M_LAT * Math.cos(p.geo.lat * Math.PI / 180)); redraw();
  }));
  $("dsmapside").onclick = () => { p.geo.side = -(p.geo.side || 1); redraw(); };
  $("dsmapgap").onchange = async (ev) => {
    const v = parseFloat(String(ev.target.value).replace(",", "."));
    if (!(v > 0)) return;
    p.rowGap = v; p.entry.d.row_gap = v;
    fps.set(p.entry.d.uid, await footprint(p.entry.d));
    redraw();
  };
  $("dsmapcancel").onclick = () => { placing = null; paintAll(); info(p.entry.d.geo ? p.entry : null); };
  $("dsmapsave").onclick = async () => {
    p.entry.d.geo = { ...p.geo, bearing: (p.geo.bearing + 360) % 360 };
    delete p.entry.d.field;                   // a mano: ya no sigue las hileras reales
    delete p.entry.d.map_off;
    p.entry.d.row_gap = p.rowGap;
    placing = null;
    try { await X.save(p.entry); $("dsmapmsg").textContent = "Ubicación guardada ✓"; } catch (er) { $("dsmapmsg").textContent = er.message; }
    paintAll();
    select(p.entry);
  };
}

// girar alrededor del centro del ensayo (no de la cabecera)
function rotate(deg, redraw) {
  const p = placing, fp = fps.get(p.entry.d.uid);
  const cu = (fp.extent[0] + fp.extent[2]) / 2, cv = (fp.extent[1] + fp.extent[3]) / 2;
  const [cLat, cLon] = toLatLon(p.geo, cu, cv);
  p.geo = centered(fp, cLat, cLon, ((p.geo.bearing + deg) % 360 + 360) % 360, p.geo.side);
  redraw();
}

function startDrag(ev) {
  const p = placing;
  L.DomEvent.stopPropagation(ev);
  map.dragging.disable();
  let last = ev.latlng;
  const move = (m) => {
    p.geo.lat += m.latlng.lat - last.lat; p.geo.lon += m.latlng.lng - last.lng; last = m.latlng;
    draw(p.entry);
  };
  const up = () => { map.off("mousemove", move); map.off("mouseup", up); map.dragging.enable(); };
  map.on("mousemove", move); map.on("mouseup", up);
}

export function init(ctx) {
  X = ctx;
  $("dsmapback").onclick = () => { $("dsmapview").hidden = true; placing = null; X.back(); };
  $("dsmapfit").onclick = () => { sel = null; placing = null; paintAll(); fitAll(); info(); };
}
