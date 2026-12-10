// AeonCrop Web · Ajuste de hileras: la numeración oficial de las hileras del predio sobre el
// satélite, para corregir los errores. Tocar una hilera deja cambiar su número; las siguientes
// hacia el este (del mismo sector, o todas) se renumeran correlativas. Lo corregido se guarda
// como corrección del módulo Plantas (tabla field_row_edits, en «<módulo>/Plantas/Sincronización»):
// la app lo recibe al sincronizar y lo usan Plantas, el mapa del predio, el Mapa de ensayos y la
// ubicación de los diseños por hileras (en el teléfono y en la web).
import { satMap } from "./maps.js";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const SECTOR_COLORS = ["#E8C02A", "#5B9BD5", "#E07B39", "#8E5BB8", "#2E9E7A", "#D9487E", "#7FB800", "#3BB3C3", "#C0563B", "#9C8C6E"];

let X = null;                 // {predios, plantas, writePlantas, status, back}
let L = null, map = null, layer = null;
let predio = null;            // {code, name, plan}
let base = [];                // hileras del plano (sin correcciones)
let edits = new Map();        // row_key -> corrección (de Plantas), con su uid
let rows = [];                // hileras con lo corregido encima
let sel = null;               // clave elegida
let lastSaved = null;         // para deshacer el último cambio
let lastMode = "seq";         // correlativas o misma diferencia (se recuerda en la sesión)

// ------------------------------------------------------------------ datos
const cx = (r) => (r.x0 + r.x1) / 2;
const yr = (r) => [Math.min(r.y0, r.y1), Math.max(r.y0, r.y1)];
function overlap(a, b) {                       // fracción del más corto que se superpone en y
  const [a0, a1] = yr(a), [b0, b1] = yr(b);
  const o = Math.min(a1, b1) - Math.max(a0, b0);
  return o / Math.max(1, Math.min(a1 - a0, b1 - b0));
}
function merged() {
  const keys = new Set(base.map((b) => b.key));
  const added = [...edits.values()].filter((e) => !keys.has(e.row_key) && e.x0 != null && e.x1 != null)
    .map((e) => ({ key: e.row_key, n: e.n, ns: e.ns || "", s: e.sector, e: e.equipo, L: +e.largo || Math.hypot(e.x1 - e.x0, e.y1 - e.y0),
      x0: e.x0, y0: e.y0, x1: e.x1, y1: e.y1, added: true, estado: e.estado || "", hidden: ["dup", "no", "unida"].includes(e.estado) }));
  rows = base.map((b) => {
    const r = { ...b }, e = edits.get(b.key);
    r.edited = false;
    if (e) {
      for (const [col, k] of [["n", "n"], ["ns", "ns"], ["sector", "s"], ["equipo", "e"], ["largo", "L"]]) {
        if (e[col] !== null && e[col] !== undefined && e[col] !== "") r[k] = e[col];
      }
      r.estado = e.estado || "";
      r.edited = e.n !== null && e.n !== undefined && e.n !== "" && Number(e.n) !== Number(b.n);
    }
    r.hidden = ["dup", "no", "unida"].includes(r.estado);
    return r;
  }).concat(added);
}
// Las hileras al este de r en su misma franja (se superponen en y), ordenadas de oeste a este.
export function eastOf(all, r, sameSector) {
  return all.filter((o) => !o.hidden && o.key !== r.key && cx(o) > cx(r) && overlap(o, r) > .5
    && (!sameSector || (o.s === r.s && o.e === r.e)))
    .sort((a, b) => cx(a) - cx(b));
}
// Lo que cambia: [{row, from, to}] (= la hilera elegida con su número nuevo y las siguientes correlativas).
// mode «seq»: las siguientes quedan correlativas (n+1, n+2…); «shift»: suman la misma diferencia
// (conservan los saltos que haya).
export function plan(all, r, n, scope, mode = "seq") {
  if (!n || Number(n) === Number(r.n)) return [];        // sin cambio en la elegida: nada se renumera
  const out = [{ row: r, from: r.n, to: n }];
  if (scope !== "one") {
    let k = n;
    const d = n - Number(r.n);
    for (const o of eastOf(all, r, scope === "sector")) out.push({ row: o, from: o.n, to: mode === "shift" ? Number(o.n) + d : ++k });
  }
  return out.filter((x) => Number(x.from) !== Number(x.to));
}

// ------------------------------------------------------------------ pantalla
export async function open(ctx) {
  X = ctx;
  for (const id of ["crops", "app", "scout", "designs", "cosecha"]) if ($(id)) $(id).hidden = true;
  $("rowfix").hidden = false;
  const ps = await X.predios();
  const pick = $("rfpredio");
  pick.innerHTML = ps.map((p) => `<option value="${esc(p.code)}">${esc(p.name)}</option>`).join("");
  pick.onchange = () => loadPredio(ps.find((p) => p.code === pick.value));
  $("rfsearch").onchange = () => find($("rfsearch").value);
  $("rfundo").onclick = () => undo();
  $("rfadd").onclick = () => startAdd();
  $("rfshowgone").onchange = () => draw();
  $("rfback").onclick = () => X.back();
  if (ps.length) await loadPredio(ps[0]);
}

async function loadPredio(p) {
  predio = p;
  X.status("Leyendo las hileras del predio…");
  const r = await fetch(`maps/${p.code}_hileras.json`).catch(() => null);
  if (!r || !r.ok) { $("rfinfo").innerHTML = `<p class="warn">Este predio no tiene hileras cargadas.</p>`; X.status(""); return; }
  const raw = await r.json();
  base = raw.rows.map((x) => Object.fromEntries(raw.fields.map((f, i) => [f, x[i]])));
  const pst = await X.plantas();
  edits = new Map(pst.rows("field_row_edits").filter((e) => String(e.predio || "").toUpperCase() === p.code.toUpperCase())
    .map((e) => [e.row_key, e]));
  merged();
  X.status("");
  ({ L, map } = await satMap($("rfmap"), null, 17));
  layer = L.layerGroup().addTo(map);
  map.on("zoomend", draw);
  map.on("click", onMapClick);
  draw();
  const pts = base.flatMap((b) => [ll(b.x0, b.y0), ll(b.x1, b.y1)]);
  if (pts.length) map.fitBounds(pts, { padding: [20, 20] });
  side();
}

const ll = (x, y) => [(y + predio.plan.geo.y0) / predio.plan.geo.ky, (x + predio.plan.geo.x0) / predio.plan.geo.kx];
const colorOf = (r) => SECTOR_COLORS[((r.e || 0) * 7 + (r.s || 0)) % SECTOR_COLORS.length];

function draw() {
  if (!layer) return;
  layer.clearLayers();
  const z = map.getZoom(), labels = z >= 18;
  const preview = sel ? new Map(plan(rows, rows.find((r) => r.key === sel), Number($("rfnew")?.value || 0) || null, $("rfscope")?.value || "sector", $("rfmode")?.value || "seq")
    .filter((x) => x.to).map((x) => [x.row.key, x.to])) : new Map();
  const gone = $("rfshowgone")?.checked;
  for (const r of rows) {
    if (r.hidden && !gone) continue;
    const on = r.key === sel, will = preview.has(r.key);
    const line = L.polyline([ll(r.x0, r.y0), ll(r.x1, r.y1)], {
      color: r.hidden ? "#FF3B30" : on ? "#FFFFFF" : will ? "#FF4FA3" : r.added ? "#00E5FF" : r.edited ? "#FFD400" : colorOf(r),
      weight: on ? 6 : will ? 5 : 3, opacity: .95, dashArray: r.hidden ? "6 6" : null });
    line.on("click", () => choose(r.key));
    line.bindTooltip(`Hilera ${r.n}${r.ns ? " " + r.ns : ""} · sector ${r.s} · equipo ${r.e}`, { sticky: true });
    line.addTo(layer);
    if (labels || on || will) {
      const [a, b] = [ll(r.x0, r.y0), ll(r.x1, r.y1)];
      const top = a[0] > b[0] ? a : b;                       // el extremo norte
      const txt = will ? `${r.n}→${preview.get(r.key)}` : `${r.n}${r.ns ? r.ns : ""}`;
      L.marker(top, { interactive: false, icon: L.divIcon({ className: "rflabel" + (on ? " on" : will ? " will" : r.edited ? " ed" : ""),
        html: `<span>${esc(txt)}</span>`, iconSize: null }) }).addTo(layer);
    }
  }
}

function choose(key) {
  sel = key;
  side();
  draw();
}

function find(q) {
  const [n, ns] = String(q).trim().toUpperCase().split(/\s+/);
  const hits = rows.filter((r) => !r.hidden && String(r.n) === n && (!ns || (r.ns || "") === ns));
  if (!hits.length) { X.status(`No hay una hilera ${q}`); return; }
  sel = hits[0].key;
  const r = hits[0];
  map.fitBounds([ll(r.x0, r.y0), ll(r.x1, r.y1)], { maxZoom: 19, padding: [80, 80] });
  side();
  draw();
}

function side() {
  const box = $("rfinfo");
  const nEd = rows.filter((r) => r.edited).length;
  $("rfcount").textContent = `${rows.filter((r) => !r.hidden).length} hileras · ${nEd} con número corregido`;
  $("rfundo").hidden = !lastSaved;
  const r = rows.find((x) => x.key === sel);
  if (!r) {
    box.innerHTML = `<p class="muted">Toque una hilera en el mapa (o búsquela por su número) para corregir su número.
      Las corregidas se ven en amarillo. Con zoom se ven todos los números.</p>`;
    return;
  }
  const b = base.find((x) => x.key === r.key) || { n: r.n };
  if (r.hidden) {
    box.innerHTML = `<div class="label">HILERA QUITADA</div><h3>Hilera ${esc(r.n)}${r.ns ? " " + esc(r.ns) : ""}</h3>
      <p class="muted small">No cuenta en la app ni en la web (no es hilera, repetida o unida a otra).</p>
      <div class="dsadd"><button class="primary" id="rfrestore">Restaurar</button><button class="ghost" id="rfclose">Cerrar</button></div>`;
    $("rfrestore").onclick = () => setFields(r, { estado: "" }, "Hilera restaurada");
    $("rfclose").onclick = () => { sel = null; side(); draw(); };
    return;
  }
  box.innerHTML = `<div class="label">${r.added ? "HILERA AGREGADA (NO ESTABA EN EL PLANO)" : "HILERA ELEGIDA"}</div>
    <h3>Hilera ${esc(r.n)}${r.ns ? " " + esc(r.ns) : ""}</h3>
    <p class="muted small">Sector ${esc(r.s)} · equipo ${esc(r.e)} · ${Math.round(r.L || 0)} m${r.var ? ` · ${esc(r.var)}` : ""}
      ${r.edited ? `<br>Número del plano original: <b>${esc(b.n)}</b>` : ""}</p>
    <label>Número correcto <input id="rfnew" type="number" min="1" value="${esc(r.n)}"></label>
    <label>Renumerar también
      <select id="rfscope">
        <option value="sector">las siguientes al este del mismo sector y equipo</option>
        <option value="all">todas las siguientes al este (toda la franja)</option>
        <option value="one">solo esta hilera</option>
      </select></label>
    <label>Cómo
      <select id="rfmode">
        <option value="seq">correlativas desde este número (n+1, n+2…)</option>
        <option value="shift">sumarles la misma diferencia (conserva los saltos)</option>
      </select></label>
    <div id="rfprev" class="rfprev"></div>
    <div class="dsadd"><button class="primary" id="rfsave">Guardar número</button>
      ${r.edited && !r.added ? `<button class="ghost" id="rfreset">Volver al número del plano (${esc(b.n)})</button>` : ""}
      <button class="ghost" id="rfclose">Cerrar</button></div>
    <div class="label" style="margin-top:12px">TRAMO, SECTOR Y EQUIPO DE ESTA HILERA</div>
    <div class="dsline"><label>Tramo <select id="rfns">${["", "N", "S", "A", "B"].map((x) => `<option value="${x}"${(r.ns || "") === x ? " selected" : ""}>${x || "—"}</option>`).join("")}</select></label>
      <label>Sector <input id="rfs" type="number" min="0" class="short" value="${esc(r.s ?? "")}"></label>
      <label>Equipo <input id="rfe" type="number" min="0" class="short" value="${esc(r.e ?? "")}"></label>
      <button class="ghost" id="rfsetse">Guardar</button></div>
    <div class="dsadd" style="margin-top:12px"><button class="ghost danger" id="rfdel">Quitar hilera (no es hilera / repetida)</button></div>`;
  const prev = () => {
    const n = Number($("rfnew").value);
    const ch = n ? plan(rows, r, n, $("rfscope").value, $("rfmode").value) : [];
    $("rfprev").innerHTML = ch.length
      ? `<b>${ch.length} hilera${ch.length === 1 ? "" : "s"} cambia${ch.length === 1 ? "" : "n"}:</b> `
        + ch.slice(0, 12).map((x) => `${esc(x.from)}→${esc(x.to)}`).join(" · ") + (ch.length > 12 ? ` · … hasta ${esc(ch[ch.length - 1].to)}` : "")
      : `<span class="muted">Sin cambios.</span>`;
    draw();
  };
  $("rfnew").oninput = prev;
  $("rfscope").onchange = prev;
  $("rfmode").value = lastMode;
  $("rfmode").onchange = () => { lastMode = $("rfmode").value; prev(); };
  prev();
  $("rfsave").onclick = () => save(r, Number($("rfnew").value), $("rfscope").value, $("rfmode").value);
  if ($("rfreset")) $("rfreset").onclick = () => save(r, Number(b.n), "one");
  $("rfclose").onclick = () => { sel = null; side(); draw(); };
  $("rfsetse").onclick = () => setFields(r, { ns: $("rfns").value, sector: +$("rfs").value || null, equipo: +$("rfe").value || null },
    "Tramo, sector y equipo guardados");
  $("rfdel").onclick = () => { if (confirm(`¿Quitar la hilera ${r.n}${r.ns ? " " + r.ns : ""}? Deja de contar en la app y en la web (se puede restaurar).`)) setFields(r, { estado: "no" }, "Hilera quitada"); };
}

// Cambia campos de UNA hilera (tramo, sector, equipo, estado) y lo guarda como corrección.
async function setFields(r, fields, msg) {
  const ts = X.nowTs();
  const cur = edits.get(r.key);
  const data = { predio: predio.code.toUpperCase(), row_key: r.key, n: null, ns: null, sector: null, equipo: null, largo: null,
    plantas: null, variedad: null, anio: null, estado: "", unida_a: "", nota: "", ...(cur || {}), ...fields, updated_at: ts };
  delete data.id;
  data.uid = cur?.uid || hex();
  lastSaved = [{ key: r.key, edit: cur ? { ...cur } : null }];
  edits.set(r.key, { ...data });
  merged(); draw();
  try { await X.writePlantas([{ entity: "field_row_edits", uid: data.uid, ts, deleted: 0, data }]); X.status(`${msg} · la app lo recibe al sincronizar`); }
  catch (e) { X.status(`No se pudo guardar: ${e.message}`); }
  side();
}

// Agregar una hilera que no está en el plano: tocar sus dos extremos en el mapa.
let adding = null;
function startAdd() {
  adding = { pts: [] };
  sel = null;
  $("rfinfo").innerHTML = `<div class="label">AGREGAR HILERA</div><p>Toque en el mapa el <b>primer extremo</b> de la hilera y después el <b>otro</b>
    (acerque el mapa para hacerlo justo).</p><div class="dsadd"><button class="ghost" id="rfaddcancel">Cancelar</button></div>`;
  $("rfaddcancel").onclick = () => { adding = null; if (addLayer) addLayer.remove(); side(); };
  map.getContainer().style.cursor = "crosshair";
}
let addLayer = null;
const toPlan = (lat, lon) => [lon * predio.plan.geo.kx - predio.plan.geo.x0, lat * predio.plan.geo.ky - predio.plan.geo.y0];
function onMapClick(ev) {
  if (!adding) return;
  adding.pts.push(toPlan(ev.latlng.lat, ev.latlng.lng));
  if (addLayer) addLayer.remove();
  addLayer = L.layerGroup().addTo(map);
  for (const [x, y] of adding.pts) L.circleMarker(ll(x, y), { radius: 6, color: "#00E5FF", weight: 3 }).addTo(addLayer);
  if (adding.pts.length < 2) return;
  map.getContainer().style.cursor = "";
  const [[x0, y0], [x1, y1]] = adding.pts;
  L.polyline([ll(x0, y0), ll(x1, y1)], { color: "#00E5FF", weight: 5 }).addTo(addLayer);
  // número, sector y equipo sugeridos: los de la hilera más cercana (al oeste, +1)
  const mx = (x0 + x1) / 2, my = (y0 + y1) / 2;
  const near = rows.filter((r) => !r.hidden).map((r) => ({ r, d: Math.abs(cx(r) - mx) + (my < Math.min(r.y0, r.y1) || my > Math.max(r.y0, r.y1) ? 50 : 0) }))
    .sort((a, b) => a.d - b.d)[0]?.r;
  const west = near && cx(near) < mx;
  const L_ = Math.hypot(x1 - x0, y1 - y0);
  $("rfinfo").innerHTML = `<div class="label">HILERA NUEVA · ${Math.round(L_)} m</div>
    <label>Número <input id="rfan" type="number" min="1" value="${near ? esc(Number(near.n) + (west ? 1 : -1)) : ""}"></label>
    <div class="dsline"><label>Tramo <select id="rfans">${["", "N", "S", "A", "B"].map((x) => `<option value="${x}"${near && (near.ns || "") === x ? " selected" : ""}>${x || "—"}</option>`).join("")}</select></label>
      <label>Sector <input id="rfas" type="number" class="short" value="${esc(near?.s ?? "")}"></label>
      <label>Equipo <input id="rfae" type="number" class="short" value="${esc(near?.e ?? "")}"></label></div>
    <div class="dsadd"><button class="primary" id="rfaok">Agregar</button><button class="ghost" id="rfaredo">Volver a marcar</button>
      <button class="ghost" id="rfaddcancel">Cancelar</button></div>`;
  $("rfaddcancel").onclick = () => { adding = null; addLayer.remove(); side(); };
  $("rfaredo").onclick = () => { addLayer.remove(); startAdd(); };
  $("rfaok").onclick = async () => {
    const n = +$("rfan").value;
    if (!n) { alert("Anote el número de la hilera."); return; }
    const key = `nueva-${hex().slice(0, 10)}`, ts = X.nowTs(), uid = hex();
    const data = { predio: predio.code.toUpperCase(), row_key: key, n, ns: $("rfans").value || null, sector: +$("rfas").value || null,
      equipo: +$("rfae").value || null, largo: Math.round(L_ * 10) / 10, plantas: Math.round(L_ / .7), variedad: null, anio: null,
      estado: "", unida_a: "", nota: "Agregada en Ajuste de hileras (web)", x0, y0, x1, y1, updated_at: ts, uid };
    edits.set(key, { ...data });
    lastSaved = [{ key, edit: null, added: true }];
    adding = null; addLayer.remove();
    merged(); sel = key; draw();
    try { await X.writePlantas([{ entity: "field_row_edits", uid, ts, deleted: 0, data }]); X.status(`Hilera ${n} agregada · la app la recibe al sincronizar`); }
    catch (e) { X.status(`No se pudo guardar: ${e.message}`); }
    side();
  };
}

// ------------------------------------------------------------------ guardar
const hex = () => [...crypto.getRandomValues(new Uint8Array(16))].map((x) => x.toString(16).padStart(2, "0")).join("");

async function save(r, n, scope, mode = "seq") {
  if (!n) return;
  const ch = plan(rows, r, n, scope, mode);
  if (!ch.length) return;
  if (ch.length > 1 && !confirm(`Se cambian ${ch.length} hileras (${ch[0].from}→${ch[0].to} … ${ch[ch.length - 1].from}→${ch[ch.length - 1].to}). ¿Seguir?`)) return;
  const ts = X.nowTs();
  const changes = [], before = [];
  for (const { row, to } of ch) {
    const cur = edits.get(row.key);
    before.push({ key: row.key, edit: cur ? { ...cur } : null });
    const data = { predio: predio.code.toUpperCase(), row_key: row.key, n: to, ns: null, sector: null, equipo: null, largo: null,
      plantas: null, variedad: null, anio: null, estado: "", unida_a: "", nota: "", ...(cur || {}), updated_at: ts };
    data.n = to;
    delete data.id;
    const uid = cur?.uid || hex();
    delete data.uid;
    data.uid = uid;
    changes.push({ entity: "field_row_edits", uid, ts, deleted: 0, data });
    edits.set(row.key, { ...data });
  }
  merged();
  draw();
  try {
    await X.writePlantas(changes);
    lastSaved = before;
    X.status(`Guardado: ${ch.length} hilera${ch.length === 1 ? "" : "s"} · la app lo recibe al sincronizar`);
  } catch (e) { X.status(`No se pudo guardar: ${e.message}`); }
  side();
}

async function undo() {
  if (!lastSaved) return;
  const ts = X.nowTs(), changes = [];
  for (const { key, edit, added } of lastSaved) {
    const cur = edits.get(key);
    const b = base.find((x) => x.key === key) || cur;
    const data = added ? { ...cur, estado: "no", updated_at: ts } : edit ? { ...edit, updated_at: ts } : { ...cur, n: b.n, estado: "", updated_at: ts };
    delete data.id;
    changes.push({ entity: "field_row_edits", uid: data.uid, ts, deleted: 0, data });
    edits.set(key, data);
  }
  lastSaved = null;
  merged();
  draw();
  await X.writePlantas(changes);
  X.status("Deshecho el último cambio");
  side();
}
