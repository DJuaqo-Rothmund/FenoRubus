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
const GAP = { vacio: "Vacío", libre: "Libre", chicote: "Chicote" };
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
  d.treatments ||= []; d.reps = (d.reps && d.reps.length ? d.reps : [{}]);
  d.reps.forEach((r, i) => { r.name ||= REP_NAMES[i] || `Rep. ${i + 1}`; r.style ||= ["solid", "dashed", "dotted"][i % 3]; r.color ||= REP_COLORS[i % REP_COLORS.length]; });
  d.treatments.forEach((t, i) => { t.color ||= PALETTE[i % PALETTE.length]; t.name ??= ""; });
  d.rows ||= [];
  return d;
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

// ------------------------------------------------------------------ páginas
export async function open(ctx) {
  X = ctx;
  for (const id of ["crops", "app", "scout"]) $(id).hidden = true;
  $("designs").hidden = false;
  cur = null;
  renderList();
  try { await loadAll(); } catch (e) { $("dslist").innerHTML = `<p class="warn">${esc(e.message)}</p>`; return; }
  renderList();
}

function renderList() {
  $("dsedit").hidden = true;
  $("dshome").hidden = false;
  const box = $("dslist");
  box.innerHTML = designs.length ? "" : `<p class="muted">Todavía no hay diseños. Cree uno con «＋ Nuevo ensayo» o en la app (AeonCrop › Diseño de ensayos).</p>`;
  for (const e of designs) {
    const d = e.d, sp = d.spacing;
    const longest = Math.max(1, ...d.rows.map((r) => rowLen(r, sp)));
    const b = document.createElement("button");
    b.className = "dscard";
    b.innerHTML = `<b>${esc(d.name)}</b><span class="muted small">${esc([d.place, `${d.rows.length} hileras`,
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
    } else s.className = it.t === "drain" ? "dr" : it.kind === "chicote" ? "ch" : "gp";
    if (i === sel) s.classList.add("sel");
    s.title = it.t === "plot" ? `${it.code} · ${it.plants} plantas` : it.t === "drain" ? `Drenaje ${fmt(num(it.m))} m` : `${GAP[it.kind]} · ${it.holes} hoyos`;
    el.appendChild(s);
  });
  return el;
}

function newDesign() {
  const name = prompt("Nombre del ensayo (p. ej. «La Esperanza LE2»):");
  if (!name) return;
  const n = Math.max(1, Math.min(30, parseInt(prompt("¿Cuántas hileras?", "2")) || 2));
  const sp = num(prompt("Distancia entre hoyos (m):", "0,35")) || 0.35;
  const reps = Math.max(1, Math.min(6, parseInt(prompt("¿Cuántas repeticiones?", "2")) || 1));
  const d = normalize({ uid: uid(), name: name.trim(), place: "", spacing: sp, color_by: "trat", notes: "",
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
  renderEditor();
  draw();
}

function changed() { renderEditor(); saveSoon(); drawSoon(); }

function renderEditor() {
  const d = cur;
  $("dsname").value = d.name; $("dsplace").value = d.place || ""; $("dssp").value = fmt(d.spacing);
  $("dsnotes").value = d.notes || "";
  $("dscolor").value = d.color_by;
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
      changed();
    };
    nm.onchange = () => { t.name = nm.value.trim(); changed(); };
    del.onclick = () => {
      if (d.rows.some((row) => row.items.some((it) => it.t === "plot" && it.code === t.code))) { alert("Ese tratamiento tiene parcelas: cámbielas primero."); return; }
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
    b.onclick = () => { rowI = i; renderEditor(); };
    tabs.appendChild(b);
  });
  const add = document.createElement("button");
  add.className = "chip add"; add.textContent = "＋ Hilera";
  add.onclick = () => { d.rows.push({ name: `Hilera ${d.rows.length + 1}`, items: [] }); rowI = d.rows.length - 1; changed(); };
  tabs.appendChild(add);
  const row = d.rows[rowI];
  $("dsrow").hidden = !row;
  if (!row) return;
  $("dsrowname").value = row.name;
  $("dsrowinfo").textContent = `${fmt(rowLen(row, d.spacing))} m · ${rowPlants(row)} plantas · cabecera a la izquierda`;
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
        <label>hoyos <input class="holes" type="number" min="0" value="${it.holes}"></label>
        <label>plantas <input class="plants" type="number" min="0" value="${it.plants}"></label>`;
    } else if (it.t === "drain") {
      col = "#4F86C6";
      el.innerHTML = `<i style="background:${col}"></i><b>Drenaje</b><label>ancho (m) <input class="m" value="${fmt(num(it.m))}"></label>
        <label class="chk"><input type="checkbox" class="small" ${it.small ? "checked" : ""}> chico</label>`;
    } else {
      col = it.kind === "chicote" ? "#B9AA8E" : "#D8CBB2";
      el.innerHTML = `<i style="background:${col}"></i><select class="kind">${Object.entries(GAP).map(([k, n]) => `<option value="${k}" ${k === it.kind ? "selected" : ""}>${n}</option>`).join("")}</select>
        <label>hoyos <input class="holes" type="number" min="0" value="${it.holes}"></label>`;
    }
    el.insertAdjacentHTML("beforeend", `<span class="muted small where">${fmt(a)}–${fmt(y)} m</span>
      <button class="ghost up" title="Subir">▲</button><button class="ghost down" title="Bajar">▼</button><button class="ghost del" title="Quitar">✕</button>`);
    const q = (s) => el.querySelector(s);
    if (q(".code")) q(".code").onchange = (ev) => { it.code = ev.target.value; changed(); };
    if (q(".rep")) q(".rep").onchange = (ev) => { it.rep = parseInt(ev.target.value); changed(); };
    if (q(".holes")) q(".holes").onchange = (ev) => {
      const h = parseInt(ev.target.value) || 0;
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
    if (!d.treatments.length) { alert("Primero agregue un tratamiento (arriba, «＋ Tratamiento»)."); return; }
    const last = [...row.items].reverse().find((x) => x.t === "plot");
    const h = parseInt(prompt("¿Cuántos hoyos tiene la parcela?", last?.holes || "")) || 0;
    if (!h) return;
    row.items.push({ t: "plot", code: last?.code || d.treatments[0].code, rep: last?.rep || 0, holes: h, plants: h });
  } else if (kind === "drain") row.items.push({ t: "drain", m: 2, small: false });
  else row.items.push({ t: "gap", kind: kind === "chicote" ? "chicote" : "vacio", holes: 2 });
  changed();
}

// ------------------------------------------------------------------ plano (Python de la app)
function drawSoon() { clearTimeout(drawTimer); drawTimer = setTimeout(draw, 500); }
async function draw() {
  if (!cur) return;
  const seq = ++drawSeq;
  const box = $("dsplan");
  if (!box.innerHTML) box.innerHTML = `<p class="muted small">Preparando el dibujo (la primera vez tarda un poco)…</p>`;
  try {
    const out = await py("design_svg", [JSON.stringify(cur)]);
    if (seq !== drawSeq) return;
    box.innerHTML = out.svg;
  } catch (e) {
    box.innerHTML = `<p class="warn small">No se pudo dibujar: ${esc(e.message)}</p>`;
  }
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
  $("dsback").onclick = () => { cur = null; renderList(); };
  $("dsname").onchange = (e) => { cur.name = e.target.value.trim() || cur.name; changed(); };
  $("dsplace").onchange = (e) => { cur.place = e.target.value.trim(); changed(); };
  $("dssp").onchange = (e) => { cur.spacing = num(e.target.value) || cur.spacing; changed(); };
  $("dsnotes").onchange = (e) => { cur.notes = e.target.value; changed(); };
  $("dscolor").onchange = (e) => { cur.color_by = e.target.value; changed(); };
  $("dsaddtrat").onclick = () => {
    const code = (prompt("Código corto del tratamiento (p. ej. «B11»):") || "").trim();
    if (!code) return;
    if (trat(code)) { alert("Ese código ya existe."); return; }
    cur.treatments.push({ code, name: (prompt("Nombre completo (opcional):") || "").trim(), color: PALETTE[cur.treatments.length % PALETTE.length] });
    changed();
  };
  $("dsaddrep").onclick = () => { cur.reps.push({}); normalize(cur); changed(); };
  $("dsrowname").onchange = (e) => { cur.rows[rowI].name = e.target.value.trim() || cur.rows[rowI].name; changed(); };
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
}
