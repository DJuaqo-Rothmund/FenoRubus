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
  });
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
  for (const r of rows) {
    if (r.hidden) continue;
    const on = r.key === sel, will = preview.has(r.key);
    const line = L.polyline([ll(r.x0, r.y0), ll(r.x1, r.y1)], {
      color: on ? "#FFFFFF" : will ? "#FF4FA3" : r.edited ? "#FFD400" : colorOf(r), weight: on ? 6 : will ? 5 : 3, opacity: .95 });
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
  const b = base.find((x) => x.key === r.key);
  box.innerHTML = `<div class="label">HILERA ELEGIDA</div>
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
    <div class="dsadd"><button class="primary" id="rfsave">Guardar</button>
      ${r.edited ? `<button class="ghost" id="rfreset">Volver al número del plano (${esc(b.n)})</button>` : ""}
      <button class="ghost" id="rfclose">Cerrar</button></div>`;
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
  for (const { key, edit } of lastSaved) {
    const cur = edits.get(key);
    const b = base.find((x) => x.key === key);
    const data = { ...(edit || cur), n: edit ? edit.n : b.n, updated_at: ts };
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
