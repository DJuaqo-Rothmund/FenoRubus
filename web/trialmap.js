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

// ------------------------------------------------------------------ geometría (= trial_design.py)
export function offset(geo, u, v) {
  const t = geo.bearing * Math.PI / 180, s = Math.sin(t), c = Math.cos(t), side = geo.side || 1;
  return [u * s + v * side * c, u * c - v * side * s];
}
export function toLatLon(geo, u, v) {
  const [e, n] = offset(geo, u, v);
  return [geo.lat + n / M_LAT, geo.lon + e / (M_LAT * Math.cos(geo.lat * Math.PI / 180))];
}
function centered(fp, lat, lon, bearing, side) {
  const [u0, v0, u1, v1] = fp.extent;
  const geo = { lat, lon, bearing, side };
  const [e, n] = offset(geo, (u0 + u1) / 2, (v0 + v1) / 2);
  return { lat: lat - n / M_LAT, lon: lon - e / (M_LAT * Math.cos(lat * Math.PI / 180)), bearing, side };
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
  const mine = X.entries().filter((e) => inPredio(e.d, p));
  await Promise.all(mine.map(async (e) => { fps.set(e.d.uid, await footprint(e.d)); }));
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
  const geo = placing?.entry === e ? placing.geo : d.geo;
  const shapes = [];
  if (geo && fp) {
    const focus = sel === d.uid || placing?.entry === e;
    for (const sh of fp.shapes) {
      const poly = [[sh.u0, sh.v0], [sh.u1, sh.v0], [sh.u1, sh.v1], [sh.u0, sh.v1]].map(([u, v]) => toLatLon(geo, u, v));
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
    const [u0, v0] = fp.extent;
    L.marker(toLatLon(geo, u0 - 4, v0), { interactive: true, icon: L.divIcon({ className: "trialname",
      html: `<span style="border-color:${(d.treatments[0] || {}).color || "#2E7D5B"}">${esc(d.name)}</span>`, iconSize: null }) })
      .on("click", () => !placing && select(e)).addTo(group);
  } else {
    const c = sectorCenter(predio.plan, where(d));
    if (c) {
      L.marker(c, { icon: L.divIcon({ className: "trialname unplaced", html: `<span>📍 ${esc(d.name)} · sin ubicar</span>`, iconSize: null }) })
        .on("click", () => select(e)).addTo(group);
    }
  }
  layers.set(d.uid, { group, shapes, entry: e });
}
const repTag = (d, r) => (d.reps.length > 1 ? `R${r + 1}` : "");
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
    const mine = X.entries().filter((x) => inPredio(x.d, predio));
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
  for (const s of fps.get(d.uid)?.shapes || []) if (s.kind === "plot") (tot[s.code] ||= { plants: 0, n: 0 }).plants += s.plants;
  let h = `<div class="dsmapback"><button class="ghost" id="dsmapall">‹ Todos</button></div>
    <h3>${esc(d.name)}</h3><div class="muted small">${esc([d.place, d.sector && `sector ${d.sector}`, d.riego && `equipo ${d.riego}`,
      `${d.rows.length} hileras`].filter(Boolean).join(" · "))}</div>`;
  if (hv) h += `<div class="mapharv">🚜 Cosecha: ${esc(harvestText(hv))}</div>`;
  if (sh && sh.kind === "plot") {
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
  h += `<div class="dsadd"><button class="ghost" id="dsmapplace">${d.geo ? "✥ Ajustar ubicación" : "📍 Ubicar en el mapa"}</button>
    <button class="ghost" id="dsmapopen">Abrir plano</button></div>`;
  $("dsmapinfo").innerHTML = h;
  $("dsmapall").onclick = () => { sel = null; paintAll(); fitAll(); info(); };
  $("dsmapplace").onclick = () => startPlace(e);
  $("dsmapopen").onclick = () => X.openDesign(d.uid);
}

function trialRow(x, other = false) {
  const b = document.createElement("button");
  b.className = "maptrial";
  const col = (x.d.treatments[0] || {}).color || "#2E7D5B";
  b.innerHTML = `<i style="background:${col}"></i><span><b>${esc(x.d.name)}</b><small>${esc(other ? (x.d.place || "sin predio")
    : x.d.geo ? "en el mapa" : "sin ubicar")}</small></span>`;
  b.onclick = () => (other ? startPlace(x) : select(x));
  return b;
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
