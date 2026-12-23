// AeonCrop Web: inicio de sesión con Google, lectura/escritura de los paquetes de
// sincronización en Drive (los mismos de la app AeonCrop) y pantallas de muestreo semanal,
// para cada cultivo (frambuesa, arándano, cranberry) y el visor de AeonScout.
import * as C from "./core.js";
import * as NB from "./notebook.js";
import * as TR from "./train.js";
import { CLIENT_ID } from "./config.js";
import { makeReports } from "./reports.js";
import * as RC from "./reportcfg.js";
import { warm as warmPdf, makePdf, py as callPy } from "./pdf.js";
import { weekCompleted } from "./celebrate.js";
import { photoHeat, pickPoint, sectorMap } from "./maps.js";
import * as SC from "./scout.js";
import * as DS from "./designs.js";
import * as HV from "./cosecha.js";
import * as RF from "./rowfix.js";
import * as TM from "./trialmap.js";
import * as YD from "./yield.js";
import * as SH from "./sheet.js";
import * as VO from "./voice.js";
import * as TL from "./timeline.js";

const SCOPE = "https://www.googleapis.com/auth/drive.file";
const API = "https://www.googleapis.com/drive/v3/files";
const UPLOAD = "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id";
// Carpeta del módulo en Drive: «AeonCrop/<módulo>» (como la app AeonCrop). Se encuentra
// también con el nombre anterior del módulo (`old`), dentro de «App Fenología» o, para
// Frambuesa, en la carpeta antigua LEGACY_ROOT. La web no la renombra: eso lo hace la app.
const TOP = "AeonCrop", TOP_OLD = "App Fenología", MODULE = "Frambuesa", LEGACY_ROOT = "PhenoRubus · Imágenes de Fenología";
// Cultivos (= crops.py): módulo, su nombre anterior, nombre, logo y color.
export const CROPS = [
  { mod: "Frambuesa", old: "PhenoRubus", name: "Frambuesa", logo: "crops/fenologia-frambuesa.png", color: "#B5174B" },
  { mod: "Arándano", old: "PhenoBlue", name: "Arándano", logo: "crops/fenologia-arandano.png", color: "#3F51B5" },
  { mod: "Cranberry", old: "PhenoCran", name: "Cranberry", logo: "crops/fenologia-cranberry.png", color: "#A3122B" },
];
// Cultivo abierto (cambia en la pantalla de cultivos). Lo guardado en el navegador (ensayos,
// paquetes, fotos, pendientes) va por cultivo: Frambuesa con las claves de siempre.
// Lo guardado con el nombre anterior del módulo pasa al nuevo (sobre todo los pendientes por subir).
const newKey = (k) => CROPS.reduce((s, c) => s.split(c.old).join(c.mod), k);
try {
  for (const k of Object.keys(localStorage)) {
    const to = newKey(k);
    if (to === k) continue;
    if (localStorage.getItem(to) === null) localStorage.setItem(to, localStorage.getItem(k));
    localStorage.removeItem(k);
  }
  for (const k of ["ac_crop", "ac_iaplus_crop"]) {
    const v = localStorage.getItem(k);
    if (v && newKey(v) !== v) localStorage.setItem(k, newKey(v));
  }
} catch { /* sin almacenamiento */ }
let CROP = MODULE;
const K = (key) => (CROP === MODULE ? key : `${CROP}:${key}`);
// IA+ entrena cada cultivo por separado: el módulo elegido en su página (train.js).
let trainMod = MODULE;
const SYNC = "Sincronización";
const FOLDER = "application/vnd.google-apps.folder";
const PROFILES = { id: "I+D", predio: "Predio" };
const $ = (id) => document.getElementById(id);

const S = {
  token: null, tokenClient: null, bbch: null, device: null,
  root: null, sync: null, workspaces: [], ws: null, wsFolder: null,
  state: C.emptyState(), bundles: [], week: C.iso(C.mondayOf(C.todayUTC())),
  folders: new Map(), photoUrls: new Map(), photoIds: new Map(), photoErr: new Map(), current: null,
  tab: "sampling", mSeason: null, mMonth: null, maps: new Map(), mapSel: null, mapEq: 0,
};

// ================================================================== Google
function device() {
  let d = localStorage.getItem("ac_device");
  if (!d) { d = "web" + C.newUid().slice(0, 9); localStorage.setItem("ac_device", d); }
  return d;
}

// Sesión recordada: el permiso de Google dura 1 hora y se guarda en este navegador; al
// vencer basta un clic («Continuar como …», sin elegir cuenta ni volver a aceptar permisos).
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* sin almacenamiento */ } },
};
function savedToken() {
  try { const o = JSON.parse(store.get("ac_token") || "null"); return o && o.exp > Date.now() ? o.t : null; } catch { return null; }
}

function signIn(prompt = "") {
  return new Promise((resolve, reject) => {
    if (window.__PR_TOKEN__) { S.token = window.__PR_TOKEN__; return resolve(S.token); }   // pruebas
    if (!CLIENT_ID) return reject(new Error("Falta configurar el ID de cliente de Google (web/config.js)."));
    if (!window.google?.accounts?.oauth2) return reject(new Error("No se pudo cargar el inicio de sesión de Google."));
    S.tokenClient ||= google.accounts.oauth2.initTokenClient({ client_id: CLIENT_ID, scope: SCOPE, callback: () => {} });
    S.tokenClient.callback = (r) => {
      if (r.error) return reject(new Error(r.error_description || r.error));
      S.token = r.access_token;
      store.set("ac_token", JSON.stringify({ t: r.access_token, exp: Date.now() + (Number(r.expires_in || 3600) - 120) * 1000 }));
      $("relogin").hidden = true;
      resolve(S.token);
    };
    S.tokenClient.error_callback = (e) => reject(new Error(e.message || e.type || "inicio de sesión cancelado"));
    const hint = store.get("ac_email");
    S.tokenClient.requestAccessToken({ prompt, ...(hint ? { login_hint: hint } : {}) });
  });
}

async function rememberUser() {
  try {
    const r = await api("GET", "https://www.googleapis.com/drive/v3/about?fields=user(emailAddress)");
    if (r.user?.emailAddress) store.set("ac_email", r.user.emailAddress);
  } catch { /* no es indispensable */ }
}

function loginLabel() {
  const hint = store.get("ac_email");
  $("signin").textContent = hint ? `Continuar como ${hint}` : "Iniciar sesión con Google";
}

async function api(method, url, body, ctype, raw = false) {
  for (let attempt = 0; attempt < 2; attempt++) {
    const headers = { Authorization: `Bearer ${S.token}` };
    if (ctype) headers["Content-Type"] = ctype;
    const r = await fetch(url, { method, headers, body });
    if (r.status === 401) {                 // venció la sesión: un clic en «Reconectar»
      store.set("ac_token", null);
      if (!window.__PR_TOKEN__) $("relogin").hidden = false;
      throw new Error("La sesión de Google venció: pulse «Reconectar».");
    }
    if (!r.ok) throw new Error(`Drive ${r.status}: ${(await r.text()).slice(0, 160)}`);
    return raw ? r : r.json();
  }
}
const q = (s) => s.replace(/\\/g, "\\\\").replace(/'/g, "\\'");

async function list(query, fields = "files(id,name,mimeType)", orderBy = "name") {
  const out = [];
  let token = "";
  do {
    const p = new URLSearchParams({ q: query, fields: `nextPageToken,${fields}`, pageSize: "1000",
      orderBy, spaces: "drive" });
    if (token) p.set("pageToken", token);
    const r = await api("GET", `${API}?${p}`);
    out.push(...(r.files || []));
    token = r.nextPageToken || "";
  } while (token);
  return out;
}

async function folder(name, parent, create = true) {
  const key = `${parent || "root"}/${name}`;
  if (S.folders.has(key)) return S.folders.get(key);
  let query = `name='${q(name)}' and mimeType='${FOLDER}' and trashed=false`;
  if (parent) query += ` and '${parent}' in parents`;
  // si hay carpetas repetidas, la más antigua (la misma que elige la app: drive_backup._find_folder)
  const found = await list(query, "files(id,name)", "createdTime");
  let id = found[0]?.id || null;
  if (!id && create) {
    const meta = { name, mimeType: FOLDER, ...(parent ? { parents: [parent] } : {}) };
    id = (await api("POST", `${API}?fields=id`, JSON.stringify(meta), "application/json")).id;
  }
  if (id) S.folders.set(key, id);
  return id;
}

// Carpeta de un módulo (cultivo) en Drive, esté donde esté: «AeonCrop/<módulo>»,
// «App Fenología/<módulo>» (con el nombre de ahora o el anterior) o, para Frambuesa, la antigua. Si no existe, se crea en
// «AeonCrop». No mueve nada.
async function moduleRoot(mod = CROP, create = true) {
  const key = `module/${mod}`;
  if (S.folders.has(key)) return S.folders.get(key);
  let id = null;
  for (const top of [TOP, TOP_OLD]) {
    const t = await folder(top, null, false);
    for (const name of [mod, CROPS.find((c) => c.mod === mod)?.old]) {
      id = t && name && await folder(name, t, false);
      if (id) break;
    }
    if (id) break;
  }
  if (!id && mod === MODULE) id = await folder(LEGACY_ROOT, null, false);
  if (!id && create) id = await folder(mod, await folder(TOP, null, true), true);
  if (id) S.folders.set(key, id);
  return id;
}
const rootFolder = (create = true) => moduleRoot(CROP, create);

async function upload(parent, name, blob, mime) {
  const b = "pr" + C.newUid();
  const meta = JSON.stringify({ name, parents: [parent] });
  const body = new Blob([`--${b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n`, meta,
    `\r\n--${b}\r\nContent-Type: ${mime}\r\n\r\n`, blob, `\r\n--${b}--\r\n`]);
  return (await api("POST", UPLOAD, body, `multipart/related; boundary=${b}`)).id;
}

async function updateFile(id, blob, mime) {
  const b = "pr" + C.newUid();
  const body = new Blob([`--${b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{}`,
    `\r\n--${b}\r\nContent-Type: ${mime}\r\n\r\n`, blob, `\r\n--${b}--\r\n`]);
  return api("PATCH", `https://www.googleapis.com/upload/drive/v3/files/${id}?uploadType=multipart&fields=id`, body,
    `multipart/related; boundary=${b}`);
}

// Marcas para entrenar el detector (web/train.js): UN archivo para todos los ensayos y
// predios (es la misma especie), «AeonCrop/Frambuesa/Entrenamiento IA/
// marcas.json», aparte de los registros. Los archivos por ensayo de la primera versión
// (<código>.json) se suman al leer.
const TRAIN_DIR = "Entrenamiento IA", TRAIN_FILE = "marcas.json";
const trainKey = () => (trainMod === MODULE ? "train/all" : `train/${trainMod}`);
async function trainDir(create) {
  const root = await moduleRoot(trainMod, create);
  return root && await folder(TRAIN_DIR, root, create);
}
async function loadLabels() {
  const dir = await trainDir(false);
  if (!dir) return (await cacheGet(trainKey())) || null;
  const files = (await list(`'${dir}' in parents and trashed=false`, "files(id,name)")).filter((f) => f.name.endsWith(".json"));
  const main = files.find((f) => f.name === TRAIN_FILE);
  const out = main ? await (await download(main.id)).json() : { version: 1, photos: {} };
  out.photos ||= {};
  for (const f of files) {
    if (f === main) continue;
    const old = await (await download(f.id)).json().catch(() => null);
    for (const [k, v] of Object.entries(old?.photos || {})) if (!out.photos[k] || (v.ts || "") > (out.photos[k].ts || "")) out.photos[k] = v;
  }
  cachePut(trainKey(), out);
  return out;
}
// Antes de escribir se suma lo que otro equipo (teléfono o PC) guardó entretanto: por foto
// gana la marca más reciente, así se puede marcar en ambos a la vez sin perder nada.
async function saveLabels(data) {
  const dir = await trainDir(true);
  const f = await list(`'${dir}' in parents and name='${TRAIN_FILE}' and trashed=false`, "files(id,name)");
  if (f[0]) {
    const remote = await (await download(f[0].id)).json().catch(() => null);
    for (const [k, v] of Object.entries(remote?.photos || {})) {
      if (!data.photos[k] || (v.ts || "") > (data.photos[k].ts || "")) data.photos[k] = v;
    }
  }
  cachePut(trainKey(), data);
  const blob = new Blob([JSON.stringify(data)], { type: "application/json" });
  if (f[0]) await updateFile(f[0].id, blob, "application/json");
  else await upload(dir, TRAIN_FILE, blob, "application/json");
}

// Aeon IA (la IA interna, web/aeon_ai.js): el modelo más reciente de «Entrenamiento IA/modelos/
// <versión>/» (model.json + detector_<versión>.onnx, los deja el cuaderno de Colab). El .onnx se
// baja una sola vez por versión y queda en el navegador. Devuelve {meta, bytes} o null.
async function aeonModel(progress = () => {}) {
  const dir = await trainDir(false);
  const mdir = dir && await folder("modelos", dir, false);
  if (!mdir) return null;
  let best = null;
  for (const f of await list(`'${mdir}' in parents and mimeType='${FOLDER}' and trashed=false`, "files(id,name)")) {
    const files = await list(`'${f.id}' in parents and trashed=false`, "files(id,name,modifiedTime)");
    const mj = files.find((x) => x.name === "model.json"), ox = files.find((x) => x.name.endsWith(".onnx"));
    if (!mj || !ox) continue;
    const meta = await (await download(mj.id)).json().catch(() => null);
    if (meta && (!best || (meta.trained_at || "") > (best.meta.trained_at || ""))) best = { meta, onnx: ox };
  }
  if (!best) return null;
  const key = `aeon/${best.onnx.id}/${best.onnx.modifiedTime}`;
  let bytes = await cacheGet(key);
  if (!bytes) {
    progress(`Bajando Aeon IA ${best.meta.version} (una sola vez)…`);
    bytes = await (await download(best.onnx.id)).arrayBuffer();
    cachePut(key, bytes);
  }
  return { meta: best.meta, bytes };
}

// Fotos extra para IA+ (= extra_photos.py): fotos que no son de un ensayo ni de un predio,
// solo para entrenar, en «AeonCrop/Frambuesa/IA+ Conocimiento ampliado» (con subcarpetas). La
// clave de cada foto en marcas.json es «ext/<subcarpetas>/<nombre>».
const EXTRA_DIR = "IA+ Conocimiento ampliado";
async function extraDir(create) {
  const root = await moduleRoot(trainMod, create);
  return root && await folder(EXTRA_DIR, root, create);
}
async function extraList() {
  const top = await extraDir(false);
  if (!top) return [];
  const out = [], todo = [[top, ""]];
  while (todo.length) {
    const [id, prefix] = todo.shift();
    for (const f of await list(`'${id}' in parents and trashed=false`, "files(id,name,mimeType)")) {
      if (f.mimeType === FOLDER) todo.push([f.id, `${prefix}${f.name}/`]);
      else if ((f.mimeType || "").startsWith("image/")) {
        out.push({ id: f.id, name: f.name, rel: prefix + f.name, key: `ext/${prefix}${f.name}`, folder: prefix.replace(/\/$/, "") });
      }
    }
  }
  return out.sort((a, b) => a.folder.localeCompare(b.folder) || a.name.localeCompare(b.name));
}
// Fotos de las estimaciones de rendimiento de la app (= rendimiento.py): «<módulo>/
// Estimaciones de rendimiento/<fecha · lugar · sector>/foto.jpg». En marcas.json van con su
// nombre de archivo (como en la app), así lo marcado aquí se cuenta solo en la estimación.
const YIELD_DIR = "Estimaciones de rendimiento";
async function yieldList() {
  const root = await moduleRoot(trainMod, false);
  const top = root && await folder(YIELD_DIR, root, false);
  if (!top) return [];
  const out = [];
  for (const d of (await list(`'${top}' in parents and trashed=false`, "files(id,name,mimeType)")).filter((f) => f.mimeType === FOLDER)) {
    for (const f of await list(`'${d.id}' in parents and trashed=false`, "files(id,name,mimeType)")) {
      if ((f.mimeType || "").startsWith("image/")) out.push({ id: f.id, name: f.name, key: `rend/${f.name}`, folder: d.name });
    }
  }
  return out.sort((a, b) => b.folder.localeCompare(a.folder) || a.name.localeCompare(b.name));
}

async function extraUrl(p) {
  const ck = trainMod === MODULE ? p.key : `${trainMod}:${p.key}`;   // «ext/…» se repite entre cultivos
  if (S.photoUrls.has(ck)) return S.photoUrls.get(ck);
  let blob = await cacheGet(ck, "photos");
  if (!blob) { blob = await (await download(p.id)).blob(); cachePut(ck, blob, "photos"); }
  const url = URL.createObjectURL(blob);
  S.photoUrls.set(ck, url);
  return url;
}
// Sube fotos (o carpetas enteras, con sus subcarpetas) a la carpeta de fotos extra. Las que
// ya están (mismo nombre en la misma carpeta) se saltan. reduce: lado mayor ≤ 2400 px.
async function extraUpload(files, progress = () => {}, reduce = true) {
  const top = await extraDir(true);
  const dirs = new Map(), names = new Map();
  const dirFor = (parts) => {
    const key = parts.join("/");
    if (!dirs.has(key)) {
      dirs.set(key, parts.length ? dirFor(parts.slice(0, -1)).then((parent) => folder(parts[parts.length - 1], parent, true))
        : Promise.resolve(top));
    }
    return dirs.get(key);
  };
  const namesIn = (id) => {
    if (!names.has(id)) names.set(id, list(`'${id}' in parents and trashed=false`).then((fs) => new Set(fs.map((f) => f.name))));
    return names.get(id);
  };
  const imgs = [...files].filter((f) => (f.type || "").startsWith("image/") || /\.(jpe?g|png|heic|webp)$/i.test(f.name));
  let done = 0, skipped = 0, failed = 0;
  await pool(imgs, 3, async (file) => {
    const parts = (file.webkitRelativePath || file.name).split("/");
    let name = parts.pop();
    try {
      const parent = await dirFor(parts);
      let blob = file, mime = file.type || "image/jpeg";
      if (reduce) {
        try {
          blob = await resizeTo(file, 2400, 0.88);
          mime = "image/jpeg";
          name = name.replace(/\.(png|heic|webp|jpeg)$/i, ".jpg");
        } catch { blob = file; }               // formato que el navegador no abre: tal cual
      }
      const have = await namesIn(parent);
      if (have.has(name)) { skipped++; return; }
      have.add(name);
      await upload(parent, name, blob, mime);
      done++;
    } catch { failed++; }
    progress(done + skipped + failed, imgs.length, { done, skipped, failed });
  });
  return { total: imgs.length, done, skipped, failed };
}
async function resizeTo(file, side, quality) {
  const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
  const k = Math.min(1, side / Math.max(bmp.width, bmp.height));
  const cv = document.createElement("canvas");
  cv.width = Math.round(bmp.width * k); cv.height = Math.round(bmp.height * k);
  cv.getContext("2d").drawImage(bmp, 0, 0, cv.width, cv.height);
  return new Promise((res, rej) => cv.toBlob((b) => (b ? res(b) : rej(new Error("toBlob"))), "image/jpeg", quality));
}

// Registros de TODOS los ensayos y predios (para entrenar con las fotos de todos): lo
// guardado en el navegador y, si hay conexión, lo nuevo de Drive.
async function allStates(progress = () => {}) {
  if (trainMod !== CROP) return moduleStates(trainMod, progress);
  const out = [];
  let i = 0;
  for (const ws of S.workspaces) {
    progress(`Leyendo ${ws.name || ws.code} (${++i}/${S.workspaces.length})…`);
    if (S.ws && ws.code === S.ws.code) { out.push({ ws, state: S.state }); continue; }
    const st = C.emptyState();
    const names = (await cacheGet(`${ws.code}/__index`)) || [];
    for (const n of names) { const b = await cacheGet(`${ws.code}/${n}`); if (b) C.applyBundle(st, n, b); }
    try {
      const dir = S.sync && await folder(ws.code, S.sync, false);
      if (dir) {
        const files = (await list(`'${dir}' in parents and trashed=false`))
          .filter((f) => f.name.endsWith(".json")).sort((a, b) => a.name.localeCompare(b.name));
        const todo = files.filter((f) => !st.seen.has(f.name));
        const got = new Array(todo.length);
        await pool(todo, 8, async (f, k) => {
          let b = await cacheGet(`${ws.code}/${f.name}`);
          if (!b) { b = await (await download(f.id)).json(); cachePut(`${ws.code}/${f.name}`, b); }
          got[k] = b;
        });
        todo.forEach((f, k) => C.applyBundle(st, f.name, got[k]));
        cachePut(`${ws.code}/__index`, files.map((f) => f.name));
      }
    } catch { /* sin conexión: lo guardado */ }
    out.push({ ws, state: st });
  }
  return out;
}

// Registros de otro cultivo (para IA+): sus paquetes de sincronización.
async function moduleStates(mod, progress) {
  const out = [];
  const root = await moduleRoot(mod, false);
  const sync = root && await folder(SYNC, root, false);
  if (!sync) return out;
  const items = await list(`'${sync}' in parents and trashed=false`);
  const dirs = items.filter((f) => f.mimeType === FOLDER);
  let i = 0;
  for (const d of dirs) {
    progress(`Leyendo ${mod} · ${d.name} (${++i}/${dirs.length})…`);
    const ws = { code: d.name, name: d.name, profile: "" };
    const st = C.emptyState();
    const files = (await list(`'${d.id}' in parents and trashed=false`))
      .filter((f) => f.name.endsWith(".json")).sort((a, b) => a.name.localeCompare(b.name));
    const got = new Array(files.length);
    await pool(files, 8, async (f, k) => {
      const key = `${mod}:${d.name}/${f.name}`;
      let b = await cacheGet(key);
      if (!b) { b = await (await download(f.id)).json(); cachePut(key, b); }
      got[k] = b;
    });
    files.forEach((f, k) => C.applyBundle(st, f.name, got[k]));
    out.push({ ws, state: st });
  }
  return out;
}

async function download(id) {
  return api("GET", `${API}/${id}?alt=media`, undefined, undefined, true);
}

// ================================================================== caché (IndexedDB)
// «bundles»: paquetes ya leídos; «photos»: fotos ya bajadas (no se vuelven a pedir a Drive).
const idb = new Promise((resolve) => {
  try {
    const r = indexedDB.open("aeoncrop", 2);
    r.onupgradeneeded = () => {
      for (const st of ["bundles", "photos"]) if (!r.result.objectStoreNames.contains(st)) r.result.createObjectStore(st);
    };
    r.onsuccess = () => migrateKeys(r.result).then(() => resolve(r.result));
    r.onerror = () => resolve(null);
  } catch { resolve(null); }
});
// Claves con el nombre anterior del módulo -> el nuevo (una vez; luego no encuentra ninguna).
async function migrateKeys(db) {
  try {
    if (localStorage.getItem("ac_modnames")) return;
    for (const name of ["bundles", "photos"]) {
      await new Promise((res, rej) => {
        const tx = db.transaction(name, "readwrite"), st = tx.objectStore(name);
        const rk = st.getAllKeys();
        rk.onsuccess = () => {
          for (const k of rk.result) {
            const to = typeof k === "string" ? newKey(k) : k;
            if (to === k) continue;
            const g = st.get(k);
            g.onsuccess = () => { st.put(g.result, to); st.delete(k); };
          }
        };
        tx.oncomplete = res; tx.onerror = tx.onabort = () => rej(tx.error);
      });
    }
    localStorage.setItem("ac_modnames", "1");
  } catch { /* la caché se vuelve a llenar desde Drive */ }
}
async function cacheGet(key, store = "bundles") {
  const db = await idb; if (!db) return null;
  return new Promise((res) => {
    try {
      const r = db.transaction(store).objectStore(store).get(K(key));
      r.onsuccess = () => res(r.result || null); r.onerror = () => res(null);
    } catch { res(null); }
  });
}
async function cachePut(key, val, store = "bundles") {
  const db = await idb; if (!db) return;
  try { db.transaction(store, "readwrite").objectStore(store).put(val, K(key)); } catch { /* caché llena: se ignora */ }
}

async function pool(items, n, fn) {        // fn(item, i) con n en paralelo
  let next = 0;
  const run = async () => { while (next < items.length) { const i = next++; await fn(items[i], i); } };
  await Promise.all(Array.from({ length: Math.min(n, items.length) }, run));
}

// ================================================================== sincronización
function status(t) { $("status").textContent = t || ""; }

async function loadWorkspaces() {
  S.root = await rootFolder(false);
  S.sync = S.root && await folder(SYNC, S.root, false);
  if (!S.sync) throw new Error("Aún no hay datos en Drive: abra la app del celular con Google Drive conectado y pulse «Sincronizar».");
  const files = await list(`'${S.sync}' in parents and trashed=false`);
  const byCode = new Map();
  const lists = new Array(files.length);
  await pool(files, 6, async (f, i) => {
    if (f.mimeType !== FOLDER && /^ensayos-.*\.json$/.test(f.name)) lists[i] = await (await download(f.id)).json();
  });
  for (const l of lists) for (const ws of l || []) byCode.set(ws.code, ws);
  for (const f of files) if (f.mimeType === FOLDER && !byCode.has(f.name)) byCode.set(f.name, { code: f.name, name: f.name, profile: "" });
  S.workspaces = [...byCode.values()];
  for (const f of files) if (f.mimeType === FOLDER) S.folders.set(`${S.sync}/${f.name}`, f.id);
}

// Abre el ensayo al instante con lo guardado en el navegador; Drive se consulta después.
async function openCached(code) {
  S.ws = S.workspaces.find((w) => w.code === code) || S.workspaces[0];
  store.set(K("ac_ws"), S.ws.code);
  store.set(K(`ac_ws_${profileOf(S.ws)}`), S.ws.code);
  fillWorkspaces();
  S.state = C.emptyState();
  S.bundles = [];
  S.photoIds.clear();
  S.wsFolder = null;
  const names = (await cacheGet(`${S.ws.code}/__index`)) || [];
  const got = await Promise.all(names.map((n) => cacheGet(`${S.ws.code}/${n}`)));
  // lo guardado en el navegador: solo los paquetes de este ensayo (limpia mezclas anteriores)
  names.forEach((n, i) => { if (got[i] && ownBundle(got[i], S.ws.code)) { C.applyBundle(S.state, n, got[i]); S.bundles.push([n, got[i]]); } });
  for (const p of pending()) {
    if (ownBundle(p.bundle, S.ws.code)) { C.applyBundle(S.state, p.name, p.bundle); S.bundles.push([p.name, p.bundle]); }
  }
}

async function loadWorkspace(code) {
  await openCached(code);
  if (S.bundles.length) render();
  else { $("rows").innerHTML = `<p class="muted">Cargando desde Google Drive…</p>`; $("mlist").innerHTML = ""; }
  const ws = S.ws;
  const fid = await folder(ws.code, S.sync);
  if (S.ws !== ws) return;          // se cambió de ensayo mientras tanto: no mezclar carpetas
  S.wsFolder = fid;
  await pull();
}

// Un paquete es de este ensayo si dice serlo (o no dice nada: versiones antiguas). Así, aunque
// alguno haya quedado en la carpeta equivocada, no se mezclan los datos de otro ensayo o predio.
const ownBundle = (bundle, code) => !bundle?.workspace || bundle.workspace === code;

async function pull() {
  const ws = S.ws, fid = S.wsFolder;            // si se cambia de ensayo a mitad, se descarta
  const same = () => S.ws === ws && S.wsFolder === fid;
  status("Sincronizando…");
  const files = (await list(`'${fid}' in parents and trashed=false`))
    .filter((f) => f.name.endsWith(".json")).sort((a, b) => a.name.localeCompare(b.name));
  if (!same()) return 0;
  let n = 0, done = 0;
  const todo = files.filter((f) => !S.state.seen.has(f.name));
  const got = new Array(todo.length);
  await pool(todo, 8, async (f, i) => {      // en paralelo; se aplican después en orden
    const key = `${ws.code}/${f.name}`;
    let bundle = await cacheGet(key);
    if (!bundle) {
      bundle = await (await download(f.id)).json();
      cachePut(key, bundle);
    }
    got[i] = bundle;
    if (todo.length > 8) status(`Sincronizando ${++done}/${todo.length}…`);
  });
  if (!same()) return 0;
  todo.forEach((f, i) => {
    if (!ownBundle(got[i], ws.code)) { S.state.seen.add(f.name); return; }
    n += C.applyBundle(S.state, f.name, got[i]);
    S.bundles.push([f.name, got[i]]);
  });
  cachePut(`${ws.code}/__index`, files.map((f) => f.name));
  await pushPending();
  status(`Sincronizado ${new Date().toLocaleTimeString("es", { hour: "2-digit", minute: "2-digit" })}`);
  return n;
}

function pending() { return JSON.parse(localStorage.getItem(K(`ac_pending_${S.ws.code}`)) || "[]"); }
function setPending(list_) { localStorage.setItem(K(`ac_pending_${S.ws.code}`), JSON.stringify(list_)); }

async function send(changes, settings = {}) {
  const name = `${C.stamp()}-${S.device}.json`;
  const bundle = C.bundle(S.device, S.ws.code, changes, settings);
  C.applyBundle(S.state, name, bundle);            // se ve al instante
  S.bundles.push([name, bundle]);
  setPending([...pending(), { name, bundle }]);
  await pushPending();
}

async function pushPending() {
  if (!S.wsFolder) return;                 // aún conectando con Drive: se envía al sincronizar
  const ws = S.ws, fid = S.wsFolder, code = ws.code;
  const key = K(`ac_pending_${code}`);
  const left = [];
  for (const p of JSON.parse(localStorage.getItem(key) || "[]")) {
    if (!ownBundle(p.bundle, code)) continue;        // de otro ensayo: nunca a esta carpeta
    try {
      await upload(fid, p.name, new Blob([JSON.stringify(p.bundle)], { type: "application/json" }), "application/json");
      cachePut(`${code}/${p.name}`, p.bundle);
      if (S.ws === ws) C.applyBundle(S.state, p.name, p.bundle);
    } catch (e) { left.push(p); status("Sin conexión: se enviará después"); }
  }
  localStorage.setItem(key, JSON.stringify(left));
}

// ================================================================== fotos
function base(path) { return (path || "").split(/[\\/]/).pop(); }

// Búsqueda de fotos en Drive por nombre, de a varias por consulta (una por cada 40 fotos).
const lookups = new Map();
let lookupTimer = null;
function findId(name) {
  return new Promise((resolve, reject) => {
    if (!lookups.has(name)) lookups.set(name, []);
    lookups.get(name).push([resolve, reject]);
    lookupTimer ||= setTimeout(flushLookups, 0);
  });
}
async function flushLookups() {
  lookupTimer = null;
  const batch = [...lookups];
  lookups.clear();
  const parts = [];
  for (let i = 0; i < batch.length; i += 40) parts.push(batch.slice(i, i + 40));
  await pool(parts, 4, async (part) => {
    try {
      const found = await list(`(${part.map(([n]) => `name='${q(n)}'`).join(" or ")}) and trashed=false`, "files(id,name)");
      const ids = new Map(found.map((f) => [f.name, f.id]));
      for (const [n, waiters] of part) waiters.forEach(([res]) => res(ids.get(n) || null));
    } catch (e) {
      for (const [, waiters] of part) waiters.forEach(([, rej]) => rej(e));
    }
  });
}

const inflight = new Map();
function photoUrl(path) {
  const name = base(path);
  if (S.photoUrls.has(name)) return Promise.resolve(S.photoUrls.get(name));
  if (!inflight.has(name)) inflight.set(name, fetchPhoto(name).finally(() => inflight.delete(name)));
  return inflight.get(name);
}

async function fetchPhoto(name) {
  const cached = await cacheGet(name, "photos");
  if (cached) { const url = URL.createObjectURL(cached); S.photoUrls.set(name, url); return url; }
  try {
    let id = S.photoIds.get(name);
    if (id === undefined) { id = await findId(name); S.photoIds.set(name, id); }
    if (!id) { S.photoErr.set(name, "missing"); return null; }   // aún no está en Drive
    const blob = await (await download(id)).blob();
    cachePut(name, blob, "photos");
    const url = URL.createObjectURL(blob);
    S.photoUrls.set(name, url);
    S.photoErr.delete(name);
    return url;
  } catch (e) {
    S.photoErr.set(name, e.message);
    return null;
  }
}

async function firstUrl(photos) {         // la principal o, si aún no está en Drive, otra
  for (const p of photos) { const u = await photoUrl(p.path); if (u) return u; }
  return null;
}

async function resize(file) {
  const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
  const k = Math.min(1, 1600 / Math.max(bmp.width, bmp.height));
  const cv = document.createElement("canvas");
  cv.width = Math.round(bmp.width * k); cv.height = Math.round(bmp.height * k);
  cv.getContext("2d").drawImage(bmp, 0, 0, cv.width, cv.height);
  return new Promise((res) => cv.toBlob(res, "image/jpeg", 0.78));
}

// En I+D, la subcarpeta de la variedad, parcela o punto de fenología dentro de la semana
// (= DriveBackup._unit_folder); en los predios, ninguna.
function unitFolder(v) {
  return S.ws?.profile === "id" && v ? (v.name || "").replace(/\//g, "-").trim() : "";
}

async function weekFolderId(week = S.week, sub = "") {
  const prefix = `${PROFILES[S.ws.profile] || "Otros"}/${(S.ws.name || S.ws.code).replace(/\//g, "-").trim()}`;
  let parent = await rootFolder(true);
  for (const part of `${prefix}/${C.weekFolder(week)}${sub ? `/${sub}` : ""}`.split("/")) parent = await folder(part, parent, true);
  return parent;
}

// Foto del cuaderno: carpeta exclusiva «AeonCrop/Frambuesa/Cuaderno de campo» (= notebook_export).
async function uploadNotePhoto(day, name, blob) {
  const dir = await folder("Cuaderno de campo", await rootFolder(true), true);
  const id = await upload(dir, name, blob, "image/jpeg");
  S.photoIds.set(name, id);
  S.photoUrls.set(name, URL.createObjectURL(blob));
  cachePut(name, blob, "photos");
}

async function addPhotos(v, files, kind) {
  const changes = [];
  let obs = C.observationFor(S.state, v.uid, S.week);
  if (!obs) {
    const r = C.observationChanges(S.state, v.uid, S.week, {}, "");
    changes.push(...r.changes);
    C.applyBundle(S.state, `local-${C.newUid()}`, { changes: r.changes });
    obs = C.observationFor(S.state, v.uid, S.week);
  }
  const taken = new Set(C.rows(S.state, "photos").map((p) => base(p.path)));
  const dir = await weekFolderId(S.week, unitFolder(v));
  const season = C.seasonOf(C.parseDate(S.week));
  // Sin ubicación: la toma del GPS de la primera foto que lo traiga (como la app).
  if (obs.latitude == null || obs.longitude == null) {
    for (const f of files) {
      const gps = C.exifGps(await f.arrayBuffer().catch(() => new ArrayBuffer(0)));
      if (gps) {
        const r = C.observationChanges(S.state, v.uid, S.week, { latitude: gps[0], longitude: gps[1], gps_accuracy: null, gps_source: "foto" });
        changes.push(...r.changes);
        C.applyBundle(S.state, `local-${C.newUid()}`, { changes: r.changes });
        break;
      }
    }
  }
  for (const f of files) {
    let seq = 1, name;
    do { name = `${C.photoBasename(v, S.week, kind, seq++, S.ws.code)}.jpg`; } while (taken.has(name));
    taken.add(name);
    $("dmsg").textContent = `Subiendo ${name}…`;
    const blob = await resize(f);
    const id = await upload(dir, name, blob, "image/jpeg");
    S.photoIds.set(name, id);
    S.photoUrls.set(name, URL.createObjectURL(blob));
    cachePut(name, blob, "photos");
    const ch = C.photoChange(S.state, obs.uid, kind, `photos/T${season}/web/${name}`);
    changes.push(ch);
    C.applyBundle(S.state, `local-${C.newUid()}`, { changes: [ch] });
  }
  await send(changes);
  $("dmsg").textContent = `${files.length} foto(s) subida(s). El celular las descarga en su próxima sincronización.`;
}

// ================================================================== pantalla
function stageLabel(code) {
  const s = S.bbch.stages.find((x) => x.code === code);
  return s ? s.label : "";
}

function stageText(obs) {                 // nombre actual de la escala (no el guardado antes)
  return stageLabel(obs.bbch_code) || (obs.bbch_label || "").replace(/^BBCH\s*[\d-]+\s*[:·-]\s*/i, "");
}

function seasonOptions(sel, current) {
  sel.innerHTML = "";
  for (const s of C.seasons(S.state)) {
    const o = document.createElement("option");
    o.value = s; o.textContent = C.seasonTitle(s);
    sel.appendChild(o);
  }
  if (![...sel.options].some((o) => Number(o.value) === current)) {
    const o = document.createElement("option"); o.value = current; o.textContent = C.seasonTitle(current); sel.appendChild(o);
  }
  sel.value = current;
}

function goSeason(season) {                 // la semana actual o la última con datos
  if (season === C.seasonOf(C.todayUTC())) S.week = C.iso(C.mondayOf(C.todayUTC()));
  else { const ws = C.seasonWeeks(S.state, season); S.week = ws.length ? ws[ws.length - 1] : C.iso(C.seasonFirstMonday(season)); }
}

function renderWeek() {
  const season = C.seasonOf(C.parseDate(S.week));
  seasonOptions($("season"), season);
  const extra = C.isExtra(S.week);
  document.querySelector(".weekbar").classList.toggle("extra", extra);
  $("extraweek").textContent = extra ? `‹ Volver a la ${C.weekTitle(C.regularOf(S.week)).split(",")[0]}`
    : (C.extraOf(S.week) ? "Muestreo extra ›" : "+ Muestreo extra");
  $("kicker").textContent = C.weekTitle(S.week).toUpperCase() + (C.isExtra(S.week) ? " · MUESTREO EXTRA" : "");
  $("wtitle").textContent = C.weekLabel(S.week);
  $("wrange").textContent = C.weekRange(S.week);
}

// Dashboard: solo el ensayo y su línea de tiempo, sin la barra ni la marca de la app (para
// presentar). Se entra con el botón «Dashboard» o abriendo la web con «#dashboard».
let appIcon = null;
function enterDash() {
  if (!S.ws) return;
  S.dash = true;
  document.body.classList.add("dash");
  $("tab-timeline").innerHTML = "";                   // un solo juego de controles en la página
  $("app").hidden = true;
  $("dash").hidden = false;
  if (location.hash !== "#dashboard") history.replaceState(null, "", "#dashboard");
  const ic = document.querySelector('link[rel="icon"]');
  if (ic) { appIcon ??= ic.getAttribute("href"); ic.setAttribute("href", "data:,"); }
  render();
}
function exitDash() {
  S.dash = false;
  document.body.classList.remove("dash");
  $("dash").hidden = true;
  $("dashbody").innerHTML = "";
  $("app").hidden = false;
  document.title = "AeonCrop Web";
  const ic = document.querySelector('link[rel="icon"]');
  if (ic && appIcon) ic.setAttribute("href", appIcon);
  history.replaceState(null, "", location.pathname + location.search);
  render();
}
function renderDash() {
  const name = S.ws?.name || S.ws?.code || "";
  $("dashtitle").textContent = name;
  document.title = name || "Dashboard";
  const sel = $("dashws");
  sel.replaceChildren(...S.workspaces.filter((w) => profileOf(w) === profileOf(S.ws)).map((w) => {
    const o = document.createElement("option");
    o.value = w.code; o.textContent = w.name || w.code; o.selected = w.code === S.ws?.code;
    return o;
  }));
  sel.hidden = sel.options.length < 2;
  TL.render($("dashbody"));
}

function render() {
  C.setExtras(S.state);                   // muestreos extra («Semana 42.5»)
  if (S.dash) { renderDash(); return; }
  if (location.hash === "#dashboard" && S.ws && !$("app").hidden) { enterDash(); return; }
  if (S.tab === "matrix") renderMatrix();
  if (S.tab === "reports") renderReports();
  if (S.tab === "settings") renderSettings();
  if (S.tab === "notebook") NB.renderNotebook();
  if (S.tab === "timeline") TL.render($("tab-timeline"));

  renderSampling();
}

async function setSkipped(on) {
  try {
    await send(C.weekSkipChanges(S.state, S.week, on));
    status(on ? `${C.weekTitle(S.week)} marcada como no muestreada: no aparecerá en los informes`
      : `${C.weekTitle(S.week)} vuelve a incluirse en los informes`);
    render();
  } catch (e) { status(`No se pudo guardar: ${e.message}`); $("skipweek").checked = !on; }
}

async function clearWeek() {
  const r = C.weekClearChanges(S.state, S.week);
  if (!r.changes.length) { status(`${C.weekTitle(S.week)} no tiene registros.`); return; }
  const parts = [r.observations && `${r.observations} registro(s) BBCH/notas`, r.photos && `${r.photos} foto(s)`,
    r.entries && `${r.entries} dato(s) de mediciones`].filter(Boolean).join(", ");
  if (!confirm(`¿Vaciar ${C.weekTitle(S.week)} (${C.weekLabel(S.week)})?\n\nSe borrarán ${parts || "los registros vacíos"}.\n` +
    "También se borran en el celular al sincronizar. Los archivos de fotos quedan en Drive.\n\nEsto no se puede deshacer.")) return;
  try { await send(r.changes); status(`${C.weekTitle(S.week)} vaciada.`); render(); }
  catch (e) { status(`No se pudo vaciar: ${e.message}`); }
}

// Ensayo «Solo imágenes» (= Database.images_only de la app): cada semana, solo fotos generales de
// cada parcela y una nota; sin estado BBCH, sin foto de detalle ni primocaña.
const imagesOnly = () => S.ws?.kind === "imagenes";

function renderSampling() {
  renderWeek();
  const wk = C.weekRow(S.state, S.week);
  const skipped = !!wk?.skipped;
  $("skipweek").checked = skipped;
  if (skipped) $("kicker").textContent += " · NO MUESTREADA";
  $("rows").classList.toggle("faded", skipped);
  const vs = C.phenoUnits(S.state);
  const box = $("rows");
  box.innerHTML = "";
  let done = 0;
  const isPredio = S.ws.profile === "predio";
  const imgs = imagesOnly();
  $("listlabel").textContent = imgs ? "PARCELAS · TOQUE PARA AGREGAR FOTOS"
    : (isPredio ? "SECTORES" : C.unified(S.state) ? "FENOLOGÍA UNIFICADA" : "VARIEDADES") + " · TOQUE PARA REGISTRAR";
  if (!vs.length) {
    box.innerHTML = `<p class="muted">Este ${isPredio ? "predio" : "ensayo"} aún no tiene registros en Drive. Ábralo en el celular y sincronice.</p>`;
  }
  for (const v of vs) {
    const obs = C.observationFor(S.state, v.uid, S.week);
    const photos = obs ? C.photosFor(S.state, obs.uid) : [];
    if (imgs ? photos.length > 0 : obs && obs.bbch_code !== null && obs.bbch_code !== undefined) done++;
    const el = document.createElement("button");
    el.className = "card row";
    const sub = imgs ? (photos.length ? "Lista: fotos generales de la semana" : "Falta: fotos generales")
      : obs?.bbch_code != null ? `BBCH ${C.codeStr(obs.bbch_code)}: ${stageText(obs)}` : "Pendiente de registro";
    el.innerHTML = `<div class="thumb">${imgs ? "📷" : "🌱"}</div>
      <div><div class="place"></div><div class="name"></div><div class="sub"></div></div>
      <div class="badges"><span class="badge${imgs && photos.length ? " bbch" : ""}">${photos.length ? photos.length + " FOTO" + (photos.length > 1 ? "S" : "") : "SIN FOTOS"}</span>
      ${imgs ? "" : `<span class="badge ${obs?.bbch_code != null ? "bbch" : "none"}">BBCH ${obs?.bbch_code != null ? C.codeStr(obs.bbch_code) : "—"}</span>${primoBadge(v)}`}</div>`;
    const plantsPick = C.phenoPick(S.state)[v.uid];
    el.querySelector(".place").textContent = [C.unitPlace(v), plantsPick ? `plantas ${plantsPick}` : ""].filter(Boolean).join(" · ");
    el.querySelector(".name").textContent = C.unitMain(v);
    el.querySelector(".sub").textContent = sub + (obs?.notes ? ` · ${obs.notes}` : "");
    el.onclick = () => { if (longFired) { longFired = false; return; } openDetail(v); };
    if (v.pheno_unit) longPress(el, 3000, () => renameUnit(v));   // mantener 3 s: nombre del punto
    box.appendChild(el);
    if (photos.length) firstUrl(photos).then((u) => {
      if (u) { const t = el.querySelector(".thumb"); t.style.backgroundImage = `url(${u})`; t.textContent = ""; }
    }).catch(() => {});
  }
  $("pbar").style.width = vs.length ? `${(100 * done) / vs.length}%` : "0";
  $("ptext").textContent = skipped ? "omitida" : `${done}/${vs.length} completas`;
  // Semana recién completada (pasó de incompleta a completa mientras se miraba): confeti,
  // como en la app. Abrir una semana que ya estaba completa no lo repite.
  const full = vs.length > 0 && done === vs.length && !skipped;
  const key = `${S.ws.code}|${S.week}`;
  S.weekDone ||= new Map();
  if (full && S.weekDone.get(key) === false) setTimeout(() => weekCompleted(String(C.isoWeek(C.parseDate(S.week))[0])), 250);
  S.weekDone.set(key, full);
  renderMeasures();
}

function fillBbch(sel, code, min = null) {
  sel.innerHTML = `<option value="">— Sin estado —</option>`;
  for (const [m, title] of Object.entries(S.bbch.macros)) {
    const stages = S.bbch.stages.filter((x) => String(x.macro) === m && (min === null || x.code >= min));
    if (!stages.length) continue;
    const g = document.createElement("optgroup");
    g.label = `${m} · ${title}`;
    for (const s of stages) {
      const o = document.createElement("option");
      o.value = s.code; o.textContent = `${s.text} · ${s.label}`;
      if (s.code === code) o.selected = true;
      g.appendChild(o);
    }
    sel.appendChild(g);
  }
  // Un código ya registrado que no está en la escala (otro teléfono, escala antigua) no se pierde.
  if (code !== null && code !== undefined && ![...sel.options].some((o) => Number(o.value) === code && o.value !== "")) {
    const o = document.createElement("option");
    o.value = code; o.textContent = `BBCH ${C.codeStr(code)} (registrado)`; o.selected = true;
    sel.appendChild(o);
  }
}

// Casilla que recibe fotos arrastradas o elegidas con un clic (fuera de las miniaturas).
function dropZone(el, input, onFiles, { click = true, msg = "dmsg" } = {}) {
  const take = (list) => {
    const files = [...list].filter((f) => f.type.startsWith("image/") || /\.(jpe?g|png|heic|webp)$/i.test(f.name));
    // En el orden del nombre original (IMG_2 antes que IMG_10), antes de renombrarlas.
    files.sort((a, b) => a.name.localeCompare(b.name, "es", { numeric: true, sensitivity: "base" }));
    if (files.length) onFiles(files);
    else if (list.length) $(msg).textContent = "Solo se pueden subir imágenes.";
  };
  if (click) {
    el.onclick = (e) => { if (!e.target.closest(".ph:not(.pending)")) input.click(); };
    input.onclick = (e) => e.stopPropagation();
  }
  input.onchange = () => { const l = [...input.files]; input.value = ""; take(l); };
  el.ondragover = (e) => { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; el.classList.add("over"); };
  el.ondragleave = (e) => { if (!el.contains(e.relatedTarget)) el.classList.remove("over"); };
  el.ondrop = (e) => { e.preventDefault(); el.classList.remove("over"); take(e.dataTransfer.files); };
}

async function uploadTo(kind, files) {
  const zone = document.querySelector(`#detail .drop[data-kind="${kind}"]`);
  zone.classList.add("busy");
  try { await addPhotos(S.current, files, kind); renderPhotos(S.current); renderLocation(); render(); }
  catch (er) { $("dmsg").textContent = `No se pudieron subir: ${er.message}`; }
  finally { zone.classList.remove("busy"); }
}

async function deletePhotos(uids) {
  if (!uids.length) return;
  const what = uids.length === 1 ? "esta foto" : `estas ${uids.length} fotos`;
  if (!confirm(`¿Eliminar ${what} del registro?\n(Se quita también en el celular al sincronizar; el archivo queda en Drive.)`)) return;
  try {
    await send(C.photoDeleteChanges(S.state, uids));
    S.photoSel.clear();
    $("dmsg").textContent = uids.length === 1 ? "Foto eliminada." : `${uids.length} fotos eliminadas.`;
    renderPhotos(S.current);
    render();
  } catch (e) { $("dmsg").textContent = `No se pudo eliminar: ${e.message}`; }
}

function selBar() {
  const n = S.photoSel.size;
  $("dselbar").hidden = !n;
  $("dseltext").textContent = n === 1 ? "1 foto seleccionada" : `${n} fotos seleccionadas`;
}

function renderPhotos(v) {
  const obs = C.observationFor(S.state, v.uid, S.week);
  S.photoSel ||= new Set();
  const live = new Set((obs ? C.photosFor(S.state, obs.uid) : []).map((p) => p.uid));
  for (const u of [...S.photoSel]) if (!live.has(u)) S.photoSel.delete(u);
  selBar();
  const boxes = {};
  document.querySelectorAll("#detail .drop").forEach((z) => {
    boxes[z.dataset.kind] = z.querySelector(".photos");
    boxes[z.dataset.kind].innerHTML = "";
  });
  const photos = obs ? C.photosFor(S.state, obs.uid) : [];
  const jobs = photos.map((p) => {
    const d = document.createElement("div");
    d.className = "ph pending";
    d.innerHTML = `<span>${p.is_primary ? "★ Principal" : ""}</span><em>Buscando…</em>`;
    if (!p.is_primary) d.querySelector("span").remove();
    const pick = document.createElement("button");
    pick.type = "button"; pick.className = "pick"; pick.title = "Seleccionar";
    const del = document.createElement("button");
    del.type = "button"; del.className = "pdel"; del.textContent = "✕"; del.title = "Eliminar esta foto";
    if (!p.is_primary) {
      const star = document.createElement("button");
      star.type = "button"; star.className = "pstar"; star.textContent = "★"; star.title = "Hacer principal";
      star.onclick = async (e) => {
        e.stopPropagation();
        try { await send(C.photoPrimaryChanges(S.state, p.uid)); renderPhotos(S.current); render(); }
        catch (er) { $("dmsg").textContent = `No se pudo cambiar: ${er.message}`; }
      };
      d.append(star);
    }
    const mark = () => { pick.textContent = S.photoSel.has(p.uid) ? "✓" : ""; d.classList.toggle("selected", S.photoSel.has(p.uid)); };
    pick.onclick = (e) => { e.stopPropagation(); S.photoSel.has(p.uid) ? S.photoSel.delete(p.uid) : S.photoSel.add(p.uid); mark(); selBar(); };
    del.onclick = (e) => { e.stopPropagation(); deletePhotos([p.uid]); };
    d.append(pick, del);
    mark();
    (boxes[p.kind] || boxes.detail).appendChild(d);
    return photoUrl(p.path).then((u) => {
      const em = d.querySelector("em");
      if (!u) {
        const err = S.photoErr.get(base(p.path));
        em.textContent = err === "missing" ? "No está en Drive" : "Error al bajar";
        d.title = `${base(p.path)}${err && err !== "missing" ? " · " + err : ""}`;
        return err === "missing" ? "missing" : "error";
      }
      em.remove();
      d.classList.remove("pending");
      d.style.backgroundImage = `url(${u})`;
      d.onclick = (e) => { e.stopPropagation(); $("vimg").src = u; $("viewer").showModal(); };
      return "ok";
    }).catch(() => "error");
  });
  Promise.all(jobs).then((res) => {
    const missing = res.filter((r) => r === "missing").length, errors = res.filter((r) => r === "error").length;
    const msg = [];
    if (missing) msg.push(`${missing} foto(s) aún no están en Google Drive: en el celular, Ajustes › Respaldo en ` +
      "Google Drive › «Subir anteriores» (con Wi-Fi si está activado «Subir solo con Wi-Fi»).");
    if (errors) msg.push(`${errors} foto(s) no se pudieron descargar (pase el mouse sobre la foto para ver el detalle).`);
    if (msg.length && !$("dmsg").textContent) $("dmsg").textContent = msg.join(" ");
  });
}

// ------------------------------------------------------------ ubicación del registro
const GPS_SOURCES = { gps: "GPS del equipo", foto: "desde la foto", mapa: "marcada en el mapa" };
function renderLocation() {
  const obs = C.observationFor(S.state, S.current.uid, S.week);
  const has = obs && obs.latitude != null && obs.longitude != null;
  $("dloc").textContent = has
    ? `${Number(obs.latitude).toFixed(6)}, ${Number(obs.longitude).toFixed(6)} · ${GPS_SOURCES[obs.gps_source] || obs.gps_source || ""}`
      + (obs.gps_accuracy ? ` · ±${Math.round(obs.gps_accuracy)} m` : "")
    : "Sin ubicación (opcional; se completa sola si la foto trae GPS)";
  $("dlocdel").hidden = !has;
}
async function setLocation(lat, lon, accuracy, source) {
  const { changes } = C.observationChanges(S.state, S.current.uid, S.week,
    { latitude: lat, longitude: lon, gps_accuracy: accuracy ?? null, gps_source: source });
  await send(changes);
  renderLocation();
  render();
}
function locateMe() {
  if (!navigator.geolocation) { $("dmsg").textContent = "Este navegador no entrega la ubicación."; return; }
  $("dmsg").textContent = "Buscando ubicación…";
  navigator.geolocation.getCurrentPosition(
    (p) => setLocation(p.coords.latitude, p.coords.longitude, p.coords.accuracy, "gps")
      .then(() => { $("dmsg").textContent = "Ubicación guardada."; }),
    (e) => { $("dmsg").textContent = `No se pudo obtener la ubicación: ${e.code === 1 ? "permiso denegado" : e.message}`; },
    { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 });
}

function openDetail(v) {
  S.current = v;
  const obs = C.observationFor(S.state, v.uid, S.week);
  $("dplace").textContent = C.unitPlace(v);
  $("dname").textContent = C.unitMain(v);
  $("dweek").textContent = `${C.weekTitle(S.week)} · ${C.weekLabel(S.week)}`;
  fillBbch($("dbbch"), obs?.bbch_code ?? null);
  // «Solo imágenes»: sin BBCH ni foto de detalle; la casilla de canopia es «Fotos generales»
  const imgs = imagesOnly();
  $("dbbch").closest("label").hidden = imgs;
  document.querySelector('#detail .drop[data-kind="detail"]').hidden = imgs;
  const head = document.querySelector('#detail .drop[data-kind="canopy"] .drophead');
  head.innerHTML = imgs ? `<b>Fotos generales</b><span class="muted small">Cómo se ve la parcela esta semana</span>`
    : `<b>Canopia</b><span class="muted small">Vista general</span>`;
  document.querySelector("#detail .drops").classList.toggle("single", imgs);
  $("dnotes").value = obs?.notes || "";
  $("dmsg").textContent = "";
  S.photoSel = new Set();
  renderPhotos(v);
  renderLocation();
  S.primoOpen = false;
  renderPrimo(v);
  $("detail").showModal();
}

// ------------------------------------------------------------ primocaña (opcional, frambuesa)
const isRubus = () => CROP === MODULE;
const lenStr = (x) => C.numEs ? C.numEs(Math.round(x * 10) / 10) : String(Math.round(x * 10) / 10).replace(".", ",");

function primoBadge(v) {
  if (!isRubus() || imagesOnly()) return "";
  const p = C.primoFor(S.state, v.uid, S.week);
  return p && p.bbch_code != null ? `<span class="badge primo">P ${C.codeStr(p.bbch_code)}</span>` : "";
}

function renderPrimo(v) {
  const box = $("dprimo");
  box.innerHTML = "";
  if (!isRubus() || imagesOnly()) return;
  const p = C.primoFor(S.state, v.uid, S.week);
  if (!p && !S.primoOpen) {
    const b = document.createElement("button");
    b.type = "button"; b.className = "primo-add"; b.textContent = "+ Agregar primocaña (opcional)";
    b.onclick = () => { S.primoOpen = true; renderPrimo(v); };
    box.appendChild(b);
    return;
  }
  const card = document.createElement("div");
  card.className = "primo-card";
  card.innerHTML = `<div class="phead">PRIMOCAÑA · BROTES DEL AÑO (DESDE BBCH 30) · OPCIONAL<button type="button" class="x" title="Quitar primocaña">✕</button></div>
    <div class="primo-grid">
      <div class="pdrop"><b class="t">PRIMOCAÑA · FOTO</b><div class="photos"></div><div class="drophint">+ Arrastre la foto aquí o haga clic</div><input type="file" accept="image/*" multiple hidden></div>
      <div class="plen"><b class="t">LARGO DE PRIMOCAÑAS</b><textarea rows="2" placeholder="cm, ej.: 120 135 98,5"></textarea><div class="pstats"></div><div class="muted small pmax"></div></div>
    </div>
    <label class="field">Estado BBCH de la primocaña (desde 30)<select></select></label>
    <label class="field">Notas de la primocaña<textarea rows="2" placeholder="Opcional"></textarea></label>`;
  box.appendChild(card);
  const [lens, notes] = card.querySelectorAll("textarea");
  const sel = card.querySelector("select");
  fillBbch(sel, p?.bbch_code ?? null, C.PRIMO_MIN);
  lens.value = C.primoLengths(p).map(lenStr).join(" ");
  notes.value = p?.notes || "";
  const stats = () => {
    const out = card.querySelector(".pstats");
    try {
      const st = C.lengthStats(C.parseLengths(lens.value));
      out.innerHTML = st ? `<b>n = ${st.n}</b><br>Promedio <b>${lenStr(st.mean)} cm</b><br>Máximo <b>${lenStr(st.max)} cm</b>`
        : `<span class="muted">Escriba el largo de cada primocaña medida.</span>`;
    } catch (e) { out.innerHTML = `<span class="err"></span>`; out.firstChild.textContent = e.message; }
    const mx = C.primoSeasonMax(S.state, v.uid, C.seasonOf(C.parseDate(S.week)));
    card.querySelector(".pmax").textContent = mx != null ? `Máximo de la temporada: ${lenStr(mx)} cm` : "";
  };
  lens.oninput = stats;
  stats();
  S.primoForm = { lens, notes, sel };
  card.querySelector(".x").onclick = async () => {
    if (!p) { S.primoOpen = false; S.primoForm = null; renderPrimo(v); return; }
    if (!confirm("¿Quitar la primocaña de esta semana? (Las fotos quedan en Drive.)")) return;
    try { await send(C.primoDeleteChanges(S.state, p.uid)); S.primoOpen = false; S.primoForm = null; renderPrimo(v); render(); }
    catch (e) { $("dmsg").textContent = `No se pudo quitar: ${e.message}`; }
  };
  const drop = card.querySelector(".pdrop");
  dropZone(drop, drop.querySelector("input"), (files) => uploadPrimo(v, files, drop));
  const photos = p ? C.primoPhotos(S.state, p.uid) : [];
  const pbox = drop.querySelector(".photos");
  for (const ph of photos) {
    const d = document.createElement("div");
    d.className = "ph pending";
    d.innerHTML = `${ph.is_primary ? "<span>★ Principal</span>" : ""}<em>Buscando…</em>`;
    const del = document.createElement("button");
    del.type = "button"; del.className = "pdel"; del.textContent = "✕"; del.title = "Quitar esta foto";
    del.onclick = async (e) => {
      e.stopPropagation();
      if (!confirm("¿Quitar esta foto de la primocaña? (El archivo queda en Drive.)")) return;
      try { await send([{ entity: "primo_photos", uid: ph.uid, ts: C.nowTs(), deleted: 1 }]); renderPrimo(v); }
      catch (er) { $("dmsg").textContent = `No se pudo quitar: ${er.message}`; }
    };
    d.append(del);
    pbox.appendChild(d);
    photoUrl(ph.path).then((u) => {
      const em = d.querySelector("em");
      if (!u) { em.textContent = "No está en Drive"; return; }
      em.remove(); d.classList.remove("pending");
      d.style.backgroundImage = `url(${u})`;
      d.onclick = (e) => { e.stopPropagation(); $("vimg").src = u; $("viewer").showModal(); };
    }).catch(() => {});
  }
}

// Valores del formulario de primocaña (null si no está abierto). Error si algo no sirve.
function primoFields() {
  const f = S.primoForm;
  if (!f || !document.body.contains(f.lens)) return null;
  const lengths = C.parseLengths(f.lens.value);
  const raw = f.sel.value;
  const code = raw === "" ? null : Number(raw);
  return { bbch_code: code, bbch_label: code === null ? "" : stageLabel(code), notes: f.notes.value.trim(),
    lengths: lengths.length ? JSON.stringify(lengths) : "" };
}

async function ensurePrimo(v) {
  let p = C.primoFor(S.state, v.uid, S.week);
  if (p) return { p, changes: [] };
  let fields = {};
  try { fields = primoFields() || {}; } catch { fields = {}; }
  const r = C.primoChanges(S.state, v.uid, S.week, fields);
  C.applyBundle(S.state, `local-${C.newUid()}`, { changes: r.changes });
  return { p: C.primoFor(S.state, v.uid, S.week), changes: r.changes };
}

async function uploadPrimo(v, files, zone) {
  zone.classList.add("busy");
  try {
    const { p, changes } = await ensurePrimo(v);
    const taken = new Set([...C.rows(S.state, "photos"), ...C.rows(S.state, "primo_photos")].map((x) => base(x.path)));
    const dir = await weekFolderId(S.week, [unitFolder(v), "Primocaña"].filter(Boolean).join("/"));
    const season = C.seasonOf(C.parseDate(S.week));
    for (const f of files) {
      let seq = 1, name;
      do { name = `${C.photoBasename(v, S.week, "canopy", seq++, S.ws.code)}-PRIMO.jpg`; } while (taken.has(name));
      taken.add(name);
      $("dmsg").textContent = `Subiendo ${name}…`;
      const blob = await resize(f);
      const id = await upload(dir, name, blob, "image/jpeg");
      S.photoIds.set(name, id);
      S.photoUrls.set(name, URL.createObjectURL(blob));
      cachePut(name, blob, "photos");
      const ch = C.primoPhotoChange(S.state, p.uid, "canopy", `photos/T${season}/web/${name}`);
      changes.push(ch);
      C.applyBundle(S.state, `local-${C.newUid()}`, { changes: [ch] });
    }
    await send(changes);
    $("dmsg").textContent = `${files.length} foto(s) de primocaña subida(s).`;
    const keep = S.primoForm ? { l: S.primoForm.lens.value, n: S.primoForm.notes.value, s: S.primoForm.sel.value } : null;
    renderPrimo(v);
    if (keep) { S.primoForm.lens.value = keep.l; S.primoForm.notes.value = keep.n; S.primoForm.sel.value = keep.s; S.primoForm.lens.oninput(); }
    render();
  } catch (er) { $("dmsg").textContent = `No se pudo subir: ${er.message}`; }
  finally { zone.classList.remove("busy"); }
}

// Al guardar el registro: crea, actualiza o (si quedó vacía) quita la primocaña.
function primoSaveChanges(v) {
  const fields = primoFields();
  if (!fields) return [];
  const cur = C.primoFor(S.state, v.uid, S.week);
  const empty = fields.bbch_code === null && !fields.notes && !fields.lengths
    && !(cur && C.primoPhotos(S.state, cur.uid).length);
  if (empty) return cur ? C.primoDeleteChanges(S.state, cur.uid) : [];
  if (cur && (cur.bbch_code ?? null) === fields.bbch_code && (cur.notes || "") === fields.notes
    && (cur.lengths || "") === fields.lengths) return [];
  return C.primoChanges(S.state, v.uid, S.week, fields).changes;
}

async function saveDetail(ev) {
  ev.preventDefault();
  const v = S.current;
  const raw = imagesOnly() ? "" : $("dbbch").value;
  const code = raw === "" ? null : Number(raw);
  const obs = C.observationFor(S.state, v.uid, S.week);
  const notes = $("dnotes").value.trim();
  let pch;
  try { pch = primoSaveChanges(v); } catch (e) { $("dmsg").textContent = `Primocaña: ${e.message}`; return; }
  const same = (obs?.bbch_code ?? null) === code && (obs?.notes || "") === notes;
  if (same && !pch.length) { $("detail").close(); return; }
  $("dsave").disabled = true;
  try {
    const changes = same ? [] : C.observationChanges(S.state, v.uid, S.week, { bbch_code: code, notes }, code === null ? "" : stageLabel(code)).changes;
    await send([...changes, ...pch]);
    $("detail").close();
    render();
  } catch (e) {
    $("dmsg").textContent = `No se pudo guardar: ${e.message}`;
  } finally { $("dsave").disabled = false; }
}

function shift(dir) {                     // pasa por el muestreo extra: 42 → 42.5 → 43
  const w = C.nextWeek(S.week, dir);
  const y = C.parseDate(w).getUTCFullYear();
  if (y < 2020 || y > 2050) return;
  S.week = w;
  render();
}

// Muestreo extra (segundo muestreo de la semana): se elige su día con el calendario.
function extraWeek() {
  if (C.isExtra(S.week)) { S.week = C.regularOf(S.week); render(); return; }
  if (C.extraOf(S.week)) { S.week = C.extraOf(S.week); render(); return; }
  const i = $("extrapick"), mon = C.parseDate(S.week);
  i.min = C.iso(C.addDays(mon, 1)); i.max = C.iso(C.addDays(mon, 6));
  const today = C.iso(C.todayUTC());
  i.value = today >= i.min && today <= i.max ? today : i.min;
  try { i.showPicker(); } catch { i.focus(); i.click(); }
}
async function extraPicked() {
  const day = $("extrapick").value, mon = S.week;
  if (!day || day <= mon || day > C.iso(C.addDays(C.parseDate(mon), 6))) return;
  try {
    await send(C.extraWeekChange(mon, day));
    S.week = day;
    render();
    status(`${C.weekTitle(day)}: muestreo extra creado.`);
  } catch (e) { status(`No se pudo crear el muestreo extra: ${e.message}`); }
}

// ================================================================== mediciones
const KIND_NAME = { table: "Planilla de datos", images: "Registro de imágenes" };

// Frecuencia de una medición (= Database.measure_schedule / measure_due): todas las semanas, una
// sola vez o semanas elegidas; ajuste sincronizado «measure_schedule:<uid>».
function schedOf(m) {
  const s = C.setting(S.state, `measure_schedule:${m.uid}`, null);
  return s && ["weekly", "once", "weeks"].includes(s.mode) ? { mode: s.mode, weeks: [...(s.weeks || [])].map((w) => String(w).slice(0, 10)).sort() } : { mode: "weekly", weeks: [] };
}
// Leyenda de colores de las planillas (la crea la persona en la app): {uid fila: {columna: id}}.
function sheetPaints(m) {
  const legend = C.setting(S.state, "sheet_legend", []);
  const marks = C.setting(S.state, `sheet_marks:${m.uid}`, {}) || {};
  const byId = new Map((Array.isArray(legend) ? legend : []).map((x) => [x.id, x]));
  const out = new Map();
  for (const [uid, row] of Object.entries(marks)) {
    for (const [col, lid] of Object.entries(row || {})) if (byId.has(lid)) out.set(`${uid}|${col}`, byId.get(lid));
  }
  return out;
}
function measureDue(m) {
  const s = schedOf(m);
  return s.mode === "weekly" || s.weeks.includes(S.week) || C.entriesFor(S.state, m.uid, S.week).some(C.entryFilled);
}
function schedText(m) {
  const s = schedOf(m);
  if (s.mode === "weekly") return "";
  const nums = s.weeks.map((w) => C.weekTitle(w).match(/\d+/)?.[0]).filter(Boolean);
  return s.mode === "once" ? `Una sola vez · semana ${nums[0] || ""}` : `Semanas ${nums.join(", ")}`;
}
const addDays = (iso, d) => { const x = C.parseDate(iso); x.setUTCDate(x.getUTCDate() + d); return x.toISOString().slice(0, 10); };
// Casillas de semanas (12 atrás y 30 adelante de la semana abierta).
function weekPicker(box, selected) {
  box.innerHTML = "";
  for (let k = -12; k <= 30; k++) {
    const w = addDays(S.week, 7 * k);
    const l = document.createElement("label");
    l.innerHTML = `<input type="checkbox" value="${w}"> <span></span>`;
    l.querySelector("input").checked = selected.includes(w);
    l.querySelector("span").textContent = `${C.weekTitle(w).replace(", año", " ·")}${k === 0 ? " (esta)" : ""}`;
    box.appendChild(l);
  }
  setTimeout(() => box.querySelector(`input[value="${S.week}"]`)?.parentElement.scrollIntoView({ block: "center" }), 50);
}
const pickedWeeks = (box) => [...box.querySelectorAll("input:checked")].map((i) => i.value).sort();
function schedSettings(m, mode, weeks) {
  if (mode === "weekly") weeks = [];
  else if (!weeks.length) throw new Error("Elija al menos una semana.");
  if (mode === "once") weeks = weeks.slice(0, 1);
  const cur = schedOf(m);
  if (cur.mode === mode && JSON.stringify(cur.weeks) === JSON.stringify(weeks)) return null;
  return { [`measure_schedule:${m.uid}`]: JSON.stringify({ mode, weeks }) };
}

function renderMeasures() {
  const box = $("mlist");
  box.innerHTML = "";
  const all = C.measures(S.state);
  const rest = all.filter((m) => !measureDue(m));
  for (const m of all.filter(measureDue)) {
    const n = C.entriesFor(S.state, m.uid, S.week).filter(C.entryFilled).length;
    const el = document.createElement("button");
    el.className = "card row mrow";
    el.innerHTML = `<div class="thumb">${m.kind === "images" ? "📷" : "📋"}</div>
      <div><div class="place"></div><div class="name"></div><div class="sub"></div></div>
      <div class="badges"><span class="badge ${n ? "bbch" : "none"}">${n ? n + (m.kind === "images" ? " FOTO" : " FILA") + (n > 1 ? "S" : "") : "SIN DATOS"}</span></div>`;
    el.querySelector(".place").textContent = KIND_NAME[m.kind] || m.kind;
    el.querySelector(".name").textContent = m.name;
    el.querySelector(".sub").textContent = (m.kind === "table" ? (SH.isGrouped(m.columns) ? SH.describe(m.columns) : m.columns.join(" · ")) : "Fotos con descripción")
      + (schedText(m) ? ` · ${schedText(m)}` : "");
    el.onclick = () => openMeasure(m.uid);
    box.appendChild(el);
  }
  if (rest.length) {      // una sola vez o en otras semanas: aparte, plegadas
    const d = document.createElement("details");
    d.className = "card mrest";
    d.innerHTML = `<summary>Otras mediciones (${rest.length}) · no tocan esta semana</summary>`;
    for (const m of rest) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "ghost";
      b.textContent = `${m.kind === "images" ? "📷" : "📋"} ${m.name} · ${schedText(m)}`;
      b.onclick = () => openMeasure(m.uid);
      d.appendChild(b);
    }
    box.appendChild(d);
  }
  const add = document.createElement("button");
  add.className = "card row mrow add";
  add.textContent = "＋ Nueva medición";
  add.onclick = () => {
    $("nname").value = ""; $("nmsg").textContent = ""; $("nvars").value = ""; $("nsamples").value = "1"; $("nreps").value = "1";
    $("nfreq").value = "weekly"; $("nweeks").hidden = true;
    structPreview(); $("newmeasure").showModal();
  };
  box.appendChild(add);
}

function varietySelect(value) {
  const sel = document.createElement("select");
  sel.innerHTML = `<option value="">— Sin variedad —</option>`;
  for (const v of C.varieties(S.state)) {
    const o = document.createElement("option");
    o.value = v.uid; o.textContent = C.unitMain(v) + (C.unitPlace(v) ? ` · ${C.unitPlace(v)}` : "");
    sel.appendChild(o);
  }
  sel.value = value || "";
  return sel;
}

// Lo que va en cada fila de una planilla: las parcelas del ensayo o las variedades (= Database.sheet_units).
function sheetUnits() {
  const trial = C.isTrial(S.state);
  return C.varieties(S.state).filter((v) => (trial ? C.isParcel(v) : true));
}

// Fotos de la medición en esta semana en un ZIP (= photo_zip.py de la app): tal cual o con los
// cuadros marcados (IA+ / «Contar estructuras») dibujados encima y el conteo en una franja abajo.
async function boxedJpeg(blob, rec) {
  const bmp = await createImageBitmap(blob, { imageOrientation: "from-image" });
  const k = Math.min(1, 2400 / Math.max(bmp.width, bmp.height));
  const W = Math.round(bmp.width * k), H = Math.round(bmp.height * k);
  const fs = Math.max(14, Math.round(Math.min(W, H) / 48)), lw = Math.max(2, Math.round(Math.min(W, H) / 320));
  const boxes = (rec.boxes || []).filter((b) => b.c);
  const name = Object.fromEntries(TR.CLASSES.map(([k2, n]) => [k2, n]));
  const color = Object.fromEntries(TR.CLASSES.map(([k2, , c]) => [k2, c]));
  const bh = fs + 16;
  const cv = document.createElement("canvas");
  cv.width = W; cv.height = H + bh;
  const g = cv.getContext("2d");
  g.fillStyle = "#181818"; g.fillRect(0, 0, W, H + bh);
  g.drawImage(bmp, 0, 0, W, H);
  g.font = `bold ${fs}px Roboto, Arial, sans-serif`; g.textBaseline = "top";
  for (const b of boxes) {
    const col = color[b.c] || "#FFFFFF", x0 = b.x * W, y0 = b.y * H, w = b.w * W, h = b.h * H;
    g.globalAlpha = .16; g.fillStyle = col; g.fillRect(x0, y0, w, h);
    g.globalAlpha = 1; g.strokeStyle = col; g.lineWidth = lw; g.strokeRect(x0, y0, w, h);
    const t = name[b.c] || b.c, tw = g.measureText(t).width, th = fs + 6;
    const ty = y0 - th >= 0 ? y0 - th : y0, tx = Math.min(x0, W - tw - 10);
    g.fillRect(tx, ty, tw + 10, th);
    g.fillStyle = "#fff"; g.fillText(t, tx + 5, ty + 3);
  }
  const n = {};
  for (const b of boxes) n[b.c] = (n[b.c] || 0) + 1;
  g.fillStyle = "#fff";
  g.fillText(TR.CLASSES.filter(([k2]) => n[k2]).map(([k2, nm]) => `${nm}: ${n[k2]}`).join(" · "), 10, H + 8);
  return new Promise((ok) => cv.toBlob(ok, "image/jpeg", .9));
}

async function zipMeasurePhotos(paths, marked) {
  if (!paths.length) { $("mmsg").textContent = "Esta semana no hay fotos en esta medición."; return; }
  const btn = $("mzip");
  btn.disabled = true;
  try {
    if (marked) await TR.ensureLabels(CROP);
    const labels = TR.labelsData()?.photos || {};
    const files = [], used = new Set();
    let drawn = 0, missing = 0;
    for (let i = 0; i < paths.length; i++) {
      $("mmsg").textContent = `Armando el ZIP… ${i + 1} de ${paths.length}`;
      const nm = base(paths[i]);
      const u = await photoUrl(paths[i]).catch(() => null);
      if (!u) { missing++; continue; }
      let blob = await (await fetch(u)).blob();
      const rec = labels[nm];
      let out = nm;
      if (marked && rec && (rec.boxes || []).length) {
        blob = await boxedJpeg(blob, rec);
        out = nm.replace(/\.[^.]+$/, "") + ".jpg";
        drawn++;
      }
      let arc = out, j = 2;
      while (used.has(arc.toLowerCase())) arc = out.replace(/(\.[^.]+)?$/, ` (${j++})$1`);
      used.add(arc.toLowerCase());
      files.push([arc, new Uint8Array(await blob.arrayBuffer())]);
    }
    if (!files.length) { $("mmsg").textContent = "Las fotos aún no están en Google Drive."; return; }
    const title = `${S.ws.code || "ensayo"} ${S.meas.m.name} ${C.weekLabel(S.week)}${marked ? " con cuadros" : ""}`
      .replace(/[^0-9A-Za-zÁÉÍÓÚÑáéíóúñü ,._-]+/g, "-").replace(/\s+/g, " ").trim();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([C.zipStore(files)], { type: "application/zip" }));
    a.download = `${title}.zip`;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    $("mmsg").textContent = `ZIP listo: ${files.length} foto(s)` + (marked ? `, ${drawn} con cuadros` : "")
      + (missing ? ` · ${missing} aún no están en Drive` : "") + " (en Descargas).";
  } finally { btn.disabled = false; }
}

// Asistente de la planilla nueva (= _structure_box de la app).
function structPlan() {
  const trial = C.isTrial(S.state);
  const vars = SH.parseVars($("nvars").value);
  if (!vars.length) return null;
  const reps = trial ? null : Math.max(1, parseInt($("nreps").value, 10) || 1);
  return { cols: SH.build(vars, $("nsamples").value, $("nsname").value, !!(reps && reps > 1)), reps };
}
function structPreview() {
  const trial = C.isTrial(S.state), table = $("nkind").value === "table";
  $("nstruct").hidden = !table;
  $("nrepsf").hidden = trial;
  if (trial) {
    const parcels = sheetUnits();
    const nt = C.setting(S.state, "trial_treatments", 0) || new Set(parcels.map((v) => Number(v.treatment))).size;
    const nr = C.setting(S.state, "trial_reps", 0) || Math.max(0, ...parcels.map((v) => Number(v.rep)));
    $("nrows").textContent = `Filas: ${nt} tratamiento(s) × ${nr} repetición(es) = ${parcels.length} parcelas (las del ensayo).`;
  } else $("nrows").textContent = `Filas: una por variedad (${sheetUnits().length}).`;
  try {
    const p = structPlan();
    $("nprev").textContent = p ? (p.reps > 1 ? `${sheetUnits().length} × ${p.reps} filas · ` : "") + SH.describe(p.cols.filter((c) => c !== SH.REP_COL)) : "";
  } catch (e) { $("nprev").textContent = e.message; }
}

async function createMeasure(ev) {
  ev.preventDefault();
  const name = $("nname").value.trim(), kind = $("nkind").value;
  if (!name) { $("nmsg").textContent = "Póngale un nombre a la medición."; return; }
  const order = Math.max(0, ...C.measures(S.state).map((m) => Number(m.sort_order) || 0)) + 1;
  let plan = null;
  try { plan = kind === "table" ? structPlan() : null; } catch (e) { $("nmsg").textContent = e.message; return; }
  const ch = C.measureChange(null, { name, kind, sort_order: order, columns: kind === "table" ? (plan ? plan.cols : ["Columna 1", "Columna 2", "Columna 3"]) : [] });
  let sched = null;
  try {
    const mode = $("nfreq").value;
    sched = schedSettings({ uid: ch.uid }, mode, mode === "once" ? [S.week] : pickedWeeks($("nweeks")));
  } catch (e) { $("nmsg").textContent = e.message; return; }
  try {
    await send([ch], sched || {});
    $("newmeasure").close();
    render();
    openMeasure(ch.uid, plan ? plan.reps : null);
  } catch (e) { $("nmsg").textContent = `No se pudo crear: ${e.message}`; }
}

// Filas que faltan en la semana: una por parcela / variedad (y repetición si hay «Rep.»). Quedan sin
// guardar hasta que se escriba algo en ellas (= Database.fill_sheet_rows).
function sheetRows(M, reps) {
  const withRep = M.cols.some((c) => c.orig === SH.REP_COL) && !C.isTrial(S.state);
  if (withRep && !reps) {
    reps = 1;
    for (const e of C.entriesFor(S.state, M.m.uid)) reps = Math.max(reps, parseInt(String(e.data?.[SH.REP_COL] ?? "").replace(",", "."), 10) || 0);
  }
  const live = M.rows.filter((r) => !r.gone);
  const have = new Set(live.map((r) => `${r.variety_id}|${withRep ? String(r.data[SH.REP_COL] ?? "") : ""}`));
  let n = 0;
  for (const v of sheetUnits()) {
    for (const r of withRep ? Array.from({ length: reps }, (_, i) => i + 1) : [null]) {
      if (have.has(`${v.uid}|${withRep ? String(r) : ""}`)) continue;
      M.rows.push({ e: null, variety_id: v.uid, data: withRep ? { [SH.REP_COL]: String(r) } : {}, caption: "", gone: false, auto: true });
      n++;
    }
  }
  // la fila vacía de cortesía (sin variedad) sobra si se agregaron las de las parcelas
  if (n) M.rows = M.rows.filter((r) => r.e || r.variety_id || Object.keys(r.data).length);
  return n;
}

function openMeasure(uid, reps = null) {
  const m = C.measures(S.state).find((x) => x.uid === uid);
  if (!m) return;
  const entries = C.entriesFor(S.state, m.uid, S.week);
  S.meas = { m, cols: m.columns.map((c) => ({ orig: c, name: c })), opts: JSON.parse(JSON.stringify(m.options || {})),
    rows: entries.map((e) => ({ e, variety_id: e.variety_id || "", data: { ...e.data }, caption: e.caption || "", gone: false })) };
  if (m.kind === "table" && !S.meas.rows.length && (reps || SH.isGrouped(m.columns))) sheetRows(S.meas, reps);
  if (m.kind === "table" && !S.meas.rows.length) S.meas.rows.push({ e: null, variety_id: "", data: {}, caption: "", gone: false });
  $("mkind").textContent = KIND_NAME[m.kind] || m.kind;
  const sc = schedOf(m);
  $("mfreq").value = sc.mode;
  $("mfreqtxt").textContent = schedText(m);
  $("mweeks").hidden = sc.mode !== "weeks";
  if (sc.mode === "weeks") weekPicker($("mweeks"), sc.weeks);
  S.meas.sched = sc;
  $("mname").value = m.name;
  $("mweek").textContent = `${C.weekTitle(S.week)} · ${C.weekLabel(S.week)}`;
  $("mmsg").textContent = "";
  renderMeasureBody();
  $("mdelweek").hidden = !entries.length;
  if (!$("measure").open) $("measure").showModal();
}

function renderMeasureBody() {
  const M = S.meas, box = $("mbody");
  box.innerHTML = "";
  box.className = "";
  if (M.m.kind === "table") {
    const t = document.createElement("table");
    const grouped = SH.isGrouped(M.cols.map((c) => c.name));
    t.className = "mgrid" + (grouped ? " grouped" : "");
    const thead = document.createElement("thead");
    if (grouped) {     // fila de arriba: «Planta 1», «Planta 2»… sobre sus evaluaciones
      const gr = document.createElement("tr");
      gr.className = "ghead";
      gr.innerHTML = `<th class="fix0"></th><th class="fix1"></th>`;
      for (const [g, cs] of SH.groups(M.cols.map((c) => c.name))) {
        const th = document.createElement("th");
        th.colSpan = cs.length;
        if (g) {
          const hc = document.createElement("div");
          hc.className = "hcol"; th.appendChild(hc);
          const inp = document.createElement("input");
          inp.value = g; inp.title = "Nombre del grupo (se cambia en todas sus columnas)";
          inp.onchange = () => {
            const nv = inp.value.replaceAll(SH.SEP.trim(), " ").trim();
            if (!nv || M.cols.some((c) => SH.split(c.name)[0] === nv)) { inp.value = g; return; }
            for (const c of M.cols) if (SH.split(c.name)[0] === g) c.name = SH.join(nv, SH.split(c.name)[1]);
            renderMeasureBody();
          };
          hc.appendChild(inp);
          const del = document.createElement("button");
          del.type = "button"; del.className = "del"; del.textContent = "✕"; del.title = `Eliminar «${g}» (y sus datos en todas las semanas)`;
          del.onclick = () => { if (confirm(`¿Eliminar «${g}» y sus datos en todas las semanas?`)) { M.cols = M.cols.filter((c) => SH.split(c.name)[0] !== g); renderMeasureBody(); } };
          hc.appendChild(del);
        }
        gr.appendChild(th);
      }
      gr.insertAdjacentHTML("beforeend", `<th class="x"></th>`);
      thead.appendChild(gr);
    }
    const hr = document.createElement("tr");
    hr.innerHTML = `<th class="fix0">#</th><th class="fix1">Variedad / sector</th>`;
    M.cols.forEach((c, i) => {
      const th = document.createElement("th");
      const hc = document.createElement("div");
      hc.className = "hcol"; th.appendChild(hc);
      const inp = document.createElement("input");
      const [g, sub] = SH.split(c.name);
      inp.value = g ? sub : c.name; inp.title = g ? "Nombre de la evaluación (se cambia en todas las columnas del mismo nombre)" : "Nombre de la columna";
      inp.oninput = () => { if (!g) c.name = inp.value; };
      if (g) inp.onchange = () => {
        const nv = inp.value.replaceAll(SH.SEP.trim(), " ").trim();
        if (!nv) { inp.value = sub; return; }
        for (const x of M.cols) { const [gx, sx] = SH.split(x.name); if (gx !== null && sx === sub) x.name = SH.join(gx, nv); }
        renderMeasureBody();
      };
      hc.appendChild(inp);
      const lst = document.createElement("button");
      lst.type = "button"; lst.className = "del" + (M.opts[c.orig]?.length ? " on" : "");
      lst.textContent = "☰";
      lst.title = M.opts[c.orig]?.length ? `Lista: ${M.opts[c.orig].join(", ")}` : "Lista de opciones (desplegable)";
      lst.onclick = () => {
        const v = prompt(`Opciones de «${g ? sub : c.name}», separadas por coma (vacío = escribir libre):`, (M.opts[c.orig] || []).join(", "));
        if (v === null) return;
        const vals = [...new Set(v.split(/[,;\n]+/).map((x) => x.trim()).filter(Boolean))];
        const same = g ? M.cols.filter((x) => SH.split(x.name)[1] === sub) : [c];
        for (const x of same) { if (vals.length) M.opts[x.orig] = vals; else delete M.opts[x.orig]; }
        renderMeasureBody();
      };
      hc.appendChild(lst);
      if (M.cols.length > 1) {
        const del = document.createElement("button");
        del.type = "button"; del.className = "del"; del.textContent = "✕"; del.title = "Eliminar la columna (y sus datos en todas las semanas)";
        del.onclick = () => { if (confirm(`¿Eliminar la columna «${c.name}» y sus datos en todas las semanas?`)) { M.cols.splice(i, 1); renderMeasureBody(); } };
        hc.appendChild(del);
      }
      hr.appendChild(th);
    });
    hr.insertAdjacentHTML("beforeend", `<th class="x"></th>`);
    thead.appendChild(hr); t.appendChild(thead);
    const tb = document.createElement("tbody");
    const cells = [];
    const paints = sheetPaints(M.m);
    M.rows.filter((r) => !r.gone).forEach((r, i) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td class="n fix0">${i + 1}</td>`;
      const tdv = document.createElement("td");
      tdv.className = "fix1";
      const sel = varietySelect(r.variety_id);
      sel.onchange = () => { r.variety_id = sel.value; };
      tdv.appendChild(sel); tr.appendChild(tdv);
      const rowCells = [];
      for (const c of M.cols) {
        const td = document.createElement("td");
        const list = M.opts[c.orig];
        const inp = document.createElement(list?.length ? "select" : "input");
        if (list?.length) {         // columna con lista: se elige del desplegable
          const cur = String(r.data[c.orig] ?? "");
          for (const o of ["", ...list, ...(cur && !list.includes(cur) ? [cur] : [])]) {
            const op = document.createElement("option"); op.value = o; op.textContent = o || "—"; inp.appendChild(op);
          }
          inp.className = "mselect";
        } else inp.inputMode = "decimal";
        inp.value = r.data[c.orig] ?? "";
        inp.oninput = inp.onchange = () => { r.data[c.orig] = inp.value; };
        inp._set = (v) => { inp.value = v; r.data[c.orig] = v; };
        inp._key = `${i}|${c.orig}`;
        if (M.ia?.has(inp._key)) inp.classList.add("mia");
        const paint = r.e && paints.get(`${r.e.uid}|${c.orig}`);
        if (paint && /^#[0-9a-f]{6}$/i.test(paint.color)) {   // pintada en la app (leyenda)
          inp.style.color = paint.color; inp.style.fontWeight = "700";
          inp.style.background = `color-mix(in srgb, ${paint.color} 10%, white)`;
          inp.title = paint.name;
        }
        inp.addEventListener("focus", () => {                 // número del dictado elegido -> esta celda
          const pk = M.dict?.pick;
          if (pk == null) return;
          inp._set(M.dict.nums[pk][2]);
          M.dict.used.add(pk); M.dict.pick = null;
          inp.blur(); renderMeasureBody();
        });
        td.appendChild(inp); tr.appendChild(td);
        rowCells.push(inp);
      }
      cells.push(rowCells);
      const tdx = document.createElement("td");
      tdx.className = "x";
      const del = document.createElement("button");
      del.type = "button"; del.className = "del"; del.textContent = "🗑"; del.title = "Eliminar la fila";
      del.onclick = () => { r.gone = true; renderMeasureBody(); };
      tdx.appendChild(del); tr.appendChild(tdx);
      tb.appendChild(tr);
    });
    // Enter: a la derecha en planillas por plantas (si no, abajo) · pegar un bloque de Excel / Sheets.
    cells.forEach((row, ri) => row.forEach((inp, ci) => {
      inp.onkeydown = (ev) => {
        if (ev.key !== "Enter") return;
        ev.preventDefault();
        const flat = cells.flat(), k = flat.indexOf(inp);
        const nxt = grouped ? flat[k + 1] : cells[ri + 1]?.[ci];
        if (nxt) { nxt.focus(); nxt.select(); }
      };
      inp.onpaste = (ev) => {
        const block = SH.table(ev.clipboardData?.getData("text/plain"));
        if (block.length < 2 && (block[0] || []).length < 2) return;   // un solo valor: pegado normal
        ev.preventDefault();
        let n = 0;
        block.forEach((vals, dr) => vals.forEach((v, dc) => {
          const cell = cells[ri + dr]?.[ci + dc];
          if (cell) { cell._set(v.trim()); n++; }
        }));
        $("mmsg").textContent = `${n} valor(es) pegado(s) desde Excel / Sheets. Pulse Guardar.`;
      };
    }));
    t.appendChild(tb);
    const usedPaints = [...new Map([...paints.values()].map((x) => [x.id, x])).values()];
    if (usedPaints.length) {                           // la leyenda bajo la planilla
      const lg = document.createElement("div");
      lg.className = "sheetlegend";
      const bt = document.createElement("b"); bt.textContent = "Leyenda:"; lg.appendChild(bt);
      for (const x of usedPaints) {                    // texto como texto (nombres escritos por la persona)
        const sp = document.createElement("span"); sp.className = "chip";
        const dot = document.createElement("i"); dot.style.background = /^#[0-9a-f]{6}$/i.test(x.color) ? x.color : "#999";
        sp.append(dot, document.createTextNode(x.name)); lg.appendChild(sp);
      }
      queueMicrotask(() => t.parentNode?.insertBefore(lg, t.nextSibling));
    }
    if (M.dict) box.appendChild(dictationCard(M));
    const wrap = document.createElement("div"); wrap.className = "heatwrap"; wrap.appendChild(t);
    box.appendChild(wrap);
    const tools = document.createElement("div");
    tools.className = "mtools";
    const au = document.createElement("label");
    au.className = "ghost upload gold"; au.title = "Un audio dictando los datos: la IA lo transcribe y usted ubica cada número";
    au.innerHTML = `🎙 Subir audio<input type="file" accept="audio/*,.m4a,.mp3,.wav,.ogg,.opus,.aac,.webm" hidden>`;
    au.querySelector("input").onchange = (ev) => { const f = ev.target.files?.[0]; ev.target.value = ""; if (f) uploadDictation(M, f); };
    tools.appendChild(au);
    const word = grouped ? SH.unitWord(M.cols.map((c) => c.name)) : "";
    tools.insertAdjacentHTML("beforeend", `<button type="button" class="ghost" id="maddrow">＋ Fila</button>`
      + (grouped ? `<button type="button" class="ghost" id="maddgrp"></button><button type="button" class="ghost" id="maddsub"></button>` : "")
      + `<button type="button" class="ghost" id="maddcol">＋ Columna</button>`
      + `<button type="button" class="ghost" id="mfill" title="Agrega las filas que falten esta semana">＋ Una fila por ${C.isTrial(S.state) ? "parcela" : "variedad"}</button>`);
    box.appendChild(tools);
    $("maddrow").onclick = () => {
      const last = M.rows.filter((r) => !r.gone).pop();
      M.rows.push({ e: null, variety_id: last ? last.variety_id : "", data: {}, caption: "", gone: false });
      renderMeasureBody();
    };
    $("maddcol").onclick = () => {
      let n = M.cols.length + 1;
      while (M.cols.some((c) => c.name === `Columna ${n}`)) n++;
      M.cols.push({ orig: `Columna ${n}`, name: `Columna ${n}`, added: true });
      renderMeasureBody();
    };
    $("mfill").onclick = () => {
      const n = sheetRows(M);
      $("mmsg").textContent = n ? `${n} fila(s) agregada(s): se guardan las que tengan datos.` : "Ya hay una fila por cada una.";
      renderMeasureBody();
    };
    if (grouped) {
      const names = () => M.cols.map((c) => c.name);
      const nxt = SH.nextGroup(names());
      $("maddgrp").textContent = `＋ ${nxt[0]}`;
      $("maddsub").textContent = `＋ Evaluación en todas las ${word}`;
      $("maddgrp").onclick = () => { for (const c of SH.nextGroup(names())[1]) M.cols.push({ orig: c, name: c, added: true }); renderMeasureBody(); };
      $("maddsub").onclick = () => {
        const name = SH.parseVars(prompt("Nombre de la nueva evaluación (ej.: Diámetro (mm))") || "")[0];
        if (!name) return;
        if (M.cols.some((c) => SH.split(c.name)[1] === name)) { alert(`Ya existe «${name}»`); return; }
        const want = SH.addSub(names(), name);
        const byName = new Map(M.cols.map((c) => [c.name, c]));
        M.cols = want.map((n) => byName.get(n) || { orig: n, name: n, added: true });
        renderMeasureBody();
      };
    }
  } else {
    const head = document.createElement("div");
    head.className = "photohead";
    head.innerHTML = `<span class="muted small">Arrastre fotos aquí o use «Subir fotos»; luego agregue la descripción y, si corresponde, la variedad.</span><span class="spacer"></span>
      <button type="button" class="ghost" id="mautocount" title="La IA (Gemini) cuenta botones, flores y frutos por estadio en las fotos sin contar; quedan por confirmar">✨ Contar con IA</button>
      <button type="button" class="ghost" id="mtotable" title="Una fila por foto de esta semana con su tratamiento, descripción y cada estructura contada">📋 Conteos a planilla</button>
      <button type="button" class="ghost" id="mzip" title="Las fotos de esta semana en un ZIP, tal cual o con los cuadros marcados dibujados">⬇ Descargar fotos</button>
      <button type="button" class="ghost" id="mcaplist" title="Descripciones que se eligen de una lista (ej.: Arriba 1, Arriba 2, Abajo 1…)">☰ Descripciones${(M.opts[""] || []).length ? ` (${M.opts[""].length})` : ""}</button>
      <label class="ghost upload">＋ Subir fotos<input id="mfiles" type="file" accept="image/*" multiple hidden></label>
      <div id="mzipmenu" class="mzipmenu" hidden>
        <button type="button" class="ghost" data-zip="1"><b>Con cuadros</b><span class="muted small">Los estados marcados dibujados, con su conteo</span></button>
        <button type="button" class="ghost" data-zip="0"><b>Sin cuadros</b><span class="muted small">Las fotos originales, tal cual</span></button>
      </div>`;
    box.appendChild(head);
    $("mzip").onclick = () => { $("mzipmenu").hidden = !$("mzipmenu").hidden; };
    $("mcaplist").onclick = () => {
      const v = prompt("Descripciones de las fotos, separadas por coma (vacío = escribir libre):", (M.opts[""] || []).join(", "));
      if (v === null) return;
      const vals = [...new Set(v.split(/[,;\n]+/).map((x) => x.trim()).filter(Boolean))];
      if (vals.length) M.opts[""] = vals; else delete M.opts[""];
      renderMeasureBody();
      $("mmsg").textContent = "Lista guardada al pulsar Guardar.";
    };
    const dl = document.createElement("datalist");
    dl.id = "mcapopts";
    for (const o of M.opts[""] || []) { const op = document.createElement("option"); op.value = o; dl.appendChild(op); }
    box.appendChild(dl);
    head.querySelectorAll("[data-zip]").forEach((b) => (b.onclick = () => {
      $("mzipmenu").hidden = true;
      const items = M.rows.filter((r) => !r.gone && r.e && r.e.path).map((r) => r.e.path);
      zipMeasurePhotos(items, b.dataset.zip === "1").catch((er) => { $("mmsg").textContent = `No se pudo armar el ZIP: ${er.message}`; });
    }));
    $("mtotable").onclick = () => countsToTable().catch((er) => { $("mmsg").textContent = `No se pudo: ${er.message}`; });
    $("mautocount").onclick = () => {
      const items = M.rows.filter((r) => !r.gone && r.e && r.e.path).map((r) => ({ name: base(r.e.path), path: r.e.path }));
      autoCountPhotos(items, true);
    };
    const grid = document.createElement("div");
    grid.className = "mimgs";
    const live = M.rows.filter((r) => !r.gone);
    if (!live.length) grid.innerHTML = `<p class="muted small">Sin fotos esta semana.</p>`;
    for (const r of live) {
      const card = document.createElement("div");
      card.className = "mimg";
      card.innerHTML = `<div class="ph"><em>Buscando…</em></div>`;
      const cap = document.createElement("input");
      cap.placeholder = (M.opts[""] || []).length ? "Descripción (elija de la lista)" : "Descripción"; cap.value = r.caption;
      cap.setAttribute("list", "mcapopts");
      cap.oninput = () => { r.caption = cap.value; };
      const sel = varietySelect(r.variety_id);
      sel.onchange = () => { r.variety_id = sel.value; };
      const del = document.createElement("button");
      del.type = "button"; del.className = "del"; del.textContent = "Quitar del registro";
      del.onclick = () => { r.gone = true; renderMeasureBody(); };
      // Contar estructuras con cajas (IA+): botones, flores y frutos por estadio; sale en el Excel.
      const cnt = document.createElement("div");
      cnt.className = "mcount small";
      const cbtn = document.createElement("button");
      cbtn.type = "button"; cbtn.className = "ghost mcountbtn"; cbtn.textContent = "🔢 Contar estructuras";
      cbtn.title = "Marcar con cajas botones, flores y frutos (✨ la IA puede sugerirlas)";
      const name = base(r.e.path);
      const showCount = () => { cnt.innerHTML = TR.countText(name); };
      TR.ensureLabels(CROP).then(showCount).catch(() => {});
      cbtn.onclick = () => {
        // Todas las fotos de la medición en esta semana: ‹ › pasan de una a otra en el editor.
        const items = live.filter((x) => x.e && x.e.path).map((x) => ({ name: base(x.e.path), path: x.e.path, code: S.ws.code,
          wsName: S.ws.name || S.ws.code, week: S.week, variety: [M.m.name, x.caption].filter(Boolean).join(" · ") }));
        TR.countPhoto(items, Math.max(0, items.findIndex((x) => x.name === name)), CROP, () => renderMeasureBody());
      };
      card.append(cap, sel, cnt, cbtn, del);
      grid.appendChild(card);
      const ph = card.querySelector(".ph");
      photoUrl(r.e.path).then((u) => {
        if (!u) { ph.querySelector("em").textContent = S.photoErr.get(base(r.e.path)) === "missing" ? "No está en Drive" : "Error al bajar"; return; }
        ph.innerHTML = ""; ph.style.backgroundImage = `url(${u})`;
        ph.onclick = () => { $("vimg").src = u; $("viewer").showModal(); };
      }).catch(() => {});
    }
    box.appendChild(grid);
    box.classList.add("drop", "mdrop");
    dropZone(box, $("mfiles"), async (files) => {
      try {
        const vid = C.varieties(S.state).length ? await askUnit(files.length) : "";
        if (vid === null) return;
        const added = await addMeasureImages(files, vid);
        renderMeasureBody(); render();
        if (added.length && confirm(`¿Contar estructuras con IA en ${added.length === 1 ? "esta foto" : `estas ${added.length} fotos`}?\n\n`
          + "La IA cuenta botones, flores y frutos por estadio (desde el botón floral). Quedan «por confirmar»: revíselas con 🔢.")) {
          autoCountPhotos(added, false);
        }
      }
      catch (er) { $("mmsg").textContent = `No se pudieron subir: ${er.message}`; }
    }, { click: false, msg: "mmsg" });
  }
}

// ------------------------------------------------ dictado (audio subido)
async function uploadDictation(M, file) {
  M.dict = { name: file.name, text: "", nums: [], used: new Set(), pick: null, status: "Transcribiendo con IA…" };
  renderMeasureBody();
  try {                                     // el audio queda en Drive, junto a las fotos de la semana
    let dir = await weekFolderId();
    dir = await folder(M.m.name.replace(/\//g, "-").trim() || "Otras", dir, true);
    upload(dir, file.name, file, file.type || "audio/mp4").catch(() => {});
  } catch { /* sin Drive: igual se transcribe */ }
  try {
    const text = await VO.transcribe(file, (t) => { M.dict.status = t; });
    Object.assign(M.dict, { text, nums: VO.numbers(text), status: "" });
  } catch (e) { M.dict.status = `No se pudo transcribir: ${e.message}`; }
  if (S.meas === M) renderMeasureBody();
}

function rowLabels(M) {
  const vs = new Map(C.allVarieties(S.state).map((v) => [v.uid, v]));
  const out = new Map();
  M.rows.filter((r) => !r.gone).forEach((r, i) => {
    const v = vs.get(r.variety_id);
    let lab = v ? (v.code || C.unitMain(v) || v.name) : `Fila ${i + 1}`, k = 2;
    const base0 = lab;
    while (out.has(lab)) lab = `${base0} (${k++})`;
    out.set(lab, i);
  });
  return out;
}

async function arrangeDictation(M) {
  const D = M.dict;
  const rows = rowLabels(M), live = M.rows.filter((r) => !r.gone);
  const cols = M.cols.map((c) => c.name);
  D.status = "La IA está ordenando los datos…"; renderMeasureBody();
  try {
    const got = await VO.arrange(D.text, [...rows.keys()], cols);
    M.ia ||= new Map();
    for (const it of got) {
      const ri = rows.get(it.row), col = M.cols[cols.indexOf(it.col)];
      const r = live[ri];
      const k = `${ri}|${col.orig}`;
      if (!M.ia.has(k)) M.ia.set(k, r.data[col.orig] ?? "");
      r.data[col.orig] = it.value;
    }
    const pool = got.map((g) => g.value);
    D.nums.forEach(([, , v], i) => { const j = pool.indexOf(v); if (j >= 0) { D.used.add(i); pool.splice(j, 1); } });
    D.status = got.length ? `La IA ubicó ${got.length} dato(s): revise los amarillos, «Confirmar» y luego Guardar.` : "La IA no encontró dónde ubicar los datos.";
  } catch (e) { D.status = `IA: ${e.message}`; }
  renderMeasureBody();
}

function dictationCard(M) {
  const D = M.dict;
  const card = document.createElement("div");
  card.className = "dcard";
  const head = document.createElement("div");
  head.className = "dhead2";
  head.innerHTML = `<b></b><span class="muted small"></span>`;
  head.querySelector("b").textContent = `🎙 ${D.name}`;
  head.querySelector("span").textContent = D.status || "Toque un número y luego la celda donde va · o «Ordenar con IA».";
  card.appendChild(head);
  if (D.text) {
    const p = document.createElement("p");
    p.className = "dtext";
    let pos = 0;
    D.nums.forEach(([a, b, v], i) => {
      p.appendChild(document.createTextNode(D.text.slice(pos, a)));
      const ch = document.createElement("button");
      ch.type = "button"; ch.textContent = v;
      ch.className = "dnum" + (D.used.has(i) ? " used" : "") + (D.pick === i ? " sel" : "");
      ch.onclick = () => { D.pick = D.pick === i ? null : i; renderMeasureBody(); };
      p.appendChild(ch);
      pos = b;
    });
    p.appendChild(document.createTextNode(D.text.slice(pos)));
    card.appendChild(p);
  }
  const acts = document.createElement("div");
  acts.className = "mtools";
  if (D.text && !(M.ia && M.ia.size)) acts.insertAdjacentHTML("beforeend", `<button type="button" class="ghost gold" data-a="ia">✨ Ordenar con IA</button>`);
  if (M.ia && M.ia.size) acts.insertAdjacentHTML("beforeend", `<button type="button" class="primary" data-a="ok">✓ Confirmar</button><button type="button" class="ghost" data-a="undo">Deshacer</button>`);
  acts.insertAdjacentHTML("beforeend", `<button type="button" class="ghost" data-a="close">Cerrar</button>`);
  acts.querySelectorAll("button").forEach((b) => (b.onclick = () => {
    const a = b.dataset.a;
    if (a === "ia") arrangeDictation(M);
    else if (a === "ok") { M.ia = new Map(); D.status = "Confirmado: pulse Guardar."; renderMeasureBody(); }
    else if (a === "undo") {
      const live = M.rows.filter((r) => !r.gone);
      for (const [k, old] of M.ia) { const [ri, col] = [Number(k.split("|")[0]), k.slice(k.indexOf("|") + 1)]; if (old === "") delete live[ri].data[col]; else live[ri].data[col] = old; }
      M.ia = new Map(); D.status = "Se deshizo lo que puso la IA."; renderMeasureBody();
    } else { M.dict = null; M.ia = new Map(); renderMeasureBody(); }
  }));
  card.appendChild(acts);
  return card;
}

// Conteos con cajas de las fotos de esta semana -> planilla «<medición> · conteos» (= Database.counts_to_table):
// una fila por foto con su tratamiento (1.ª columna), «Detalle», cada estructura, «Total estructuras» y «Foto».
// Se vuelve a pasar: se actualiza la fila de esa parcela y detalle (aunque la foto cambie de nombre).
async function countsToTable() {
  const M = S.meas;
  await TR.ensureLabels(CROP);
  const classes = TR.cropClasses(CROP);
  const vmap = new Map(C.rows(S.state, "varieties").map((v) => [v.uid, v]));
  const rows = [];
  for (const r of M.rows.filter((x) => !x.gone && x.e && x.e.path)) {
    const name = base(r.e.path);
    const n = TR.countsOf(name);
    if (n) rows.push({ r, name, n, det: (r.caption || "").trim(), vid: r.variety_id || null });
  }
  if (!rows.length) { $("mmsg").textContent = "Ninguna foto de esta semana tiene conteo: use «Contar estructuras» primero."; return; }
  const ord = (vid) => { const v = vmap.get(vid) || {}; return [Number(v.sort_order) || 0, v.name || ""]; };
  rows.sort((a, b) => ord(a.vid)[0] - ord(b.vid)[0] || ord(a.vid)[1].localeCompare(ord(b.vid)[1]) || a.det.localeCompare(b.det));
  const keys = classes.map(([k]) => k).filter((k) => rows.some((x) => x.n[k]));
  const nameOf = Object.fromEntries(classes.map(([k, n]) => [k, n]));
  const want = ["Detalle", ...keys.map((k) => nameOf[k]), "Total estructuras", "Foto"];
  const tname = `${M.m.name} · conteos`;
  let t = C.measures(S.state).find((m) => m.kind === "table" && m.name === tname);
  const changes = [...C.weekChange(S.state, S.week)];
  if (!t) {
    const sortOrder = Math.max(0, ...C.measures(S.state).map((m) => Number(m.sort_order) || 0)) + 1;
    const ch = C.measureChange(null, { name: tname, kind: "table", sort_order: sortOrder, columns: want });
    changes.push(ch);
    t = { uid: ch.uid, columns: want };
  } else {
    const missing = want.filter((c) => !t.columns.includes(c));
    if (missing.length) changes.push(C.measureChange(t, { columns: [...t.columns, ...missing] }));
  }
  const old = C.entriesFor(S.state, t.uid, S.week);
  const mine = new Map(old.map((e) => [`${e.variety_id || ""}\u0001${e.data.Detalle || ""}`, e]));
  const byPhoto = new Map(old.map((e) => [e.data.Foto, e]));
  for (const { name, n, det, vid } of rows) {
    const data = { Detalle: det };
    for (const k of keys) data[nameOf[k]] = n[k] || 0;
    data["Total estructuras"] = Object.values(n).reduce((a, b) => a + b, 0);
    data.Foto = name;
    const cur = (det && mine.get(`${vid || ""}\u0001${det}`)) || byPhoto.get(name);
    changes.push(C.entryChange({ ...(cur || {}), measure_id: t.uid, week_id: S.week, variety_id: vid, caption: "",
      data: { ...(cur ? cur.data : {}), ...data } }));
  }
  await send(changes);
  $("mmsg").textContent = `${rows.length} fila(s) en la planilla «${tname}»: una por foto, con su tratamiento.`;
  render();
}

// Antes de subir un set de fotos: ¿de qué variedad / tratamiento son? (quedan marcadas).
// Devuelve el uid elegido, "" (sin marcar) o null (cancelar).
function askUnit(n) {
  return new Promise((resolve) => {
    const word = C.isTrial(S.state) ? "tratamiento" : "variedad";
    const dlg = document.createElement("dialog");
    dlg.className = "askunit";
    dlg.innerHTML = `<h3>¿De qué ${word} ${n === 1 ? "es esta foto" : `son estas ${n} fotos`}?</h3>
      <p class="muted small">Quedan marcadas con ${word === "tratamiento" ? "ese tratamiento" : "esa variedad"}; después se puede cambiar en cada foto.</p>
      <input type="search" placeholder="Buscar…" class="askfind"><div class="askgrid"></div>
      <div class="askfoot"><button type="button" class="ghost" data-k="none">Cargar sin seleccionar ${word}</button>
      <button type="button" class="ghost" data-k="cancel">Cancelar</button></div>`;
    const grid = dlg.querySelector(".askgrid");
    let done = false;
    const end = (v) => { if (done) return; done = true; dlg.close(); dlg.remove(); resolve(v); };
    const units = C.varieties(S.state);
    const draw = (q) => {
      grid.innerHTML = "";
      const k = (q || "").toLowerCase();
      for (const v of units) {
        const label = C.unitMain(v) + (C.unitPlace(v) ? ` · ${C.unitPlace(v)}` : "");
        if (k && !label.toLowerCase().includes(k)) continue;
        const b = document.createElement("button");
        b.type = "button"; b.className = "ghost"; b.textContent = label;
        b.onclick = () => end(v.uid);
        grid.appendChild(b);
      }
      if (!grid.children.length) grid.innerHTML = `<p class="muted small">Nada coincide.</p>`;
    };
    draw("");
    dlg.querySelector(".askfind").oninput = (e) => draw(e.target.value);
    dlg.querySelector('[data-k="none"]').onclick = () => end("");
    dlg.querySelector('[data-k="cancel"]').onclick = () => end(null);
    dlg.oncancel = (e) => { e.preventDefault(); end(null); };
    document.body.appendChild(dlg);
    dlg.showModal();
  });
}

async function addMeasureImages(files, vid = "") {
  const M = S.meas;
  const season = C.seasonOf(C.parseDate(S.week));
  const stem = `${S.week.replaceAll("-", "")}-${S.ws.code ? S.ws.code + "-" : ""}${C.slugify(M.m.name).slice(0, 40) || "medicion"}`;
  const taken = new Set([...C.rows(S.state, "measure_entries"), ...C.rows(S.state, "photos")].map((r) => base(r.path)).filter(Boolean));
  let dir = await weekFolderId();
  dir = await folder(M.m.name.replace(/\//g, "-").trim() || "Otras", dir, true);
  const changes = C.weekChange(S.state, S.week);
  const added = [];
  let seq = 1;
  for (const f of files) {
    let name;
    do { name = `${stem}${seq > 1 ? "-" + seq : ""}.jpg`; seq++; } while (taken.has(name));
    taken.add(name);
    $("mmsg").textContent = `Subiendo ${name}…`;
    const blob = await resize(f);
    const id = await upload(dir, name, blob, "image/jpeg");
    S.photoIds.set(name, id);
    S.photoUrls.set(name, URL.createObjectURL(blob));
    added.push({ name, blob });
    const ch = C.entryChange({ measure_id: M.m.uid, week_id: S.week, variety_id: vid || null, path: `photos/T${season}/mediciones/${name}`, data: {} });
    changes.push(ch);
    M.rows.push({ e: { uid: ch.uid, path: ch.data.path, created_at: ch.data.created_at, variety_id: vid || null, data: {} }, variety_id: vid || "", data: {}, caption: "", gone: false });
  }
  await send(changes);
  $("mmsg").textContent = `${files.length} foto(s) subida(s). Agregue la descripción y pulse Guardar.`;
  return added;
}

// Conteo automático con IA de fotos de la medición (las ya contadas se saltan).
async function autoCountPhotos(items, askFirst) {
  await TR.ensureLabels(CROP);
  const todo = items.filter((it) => !TR.countsOf(it.name));
  if (!todo.length) { $("mmsg").textContent = "Todas las fotos ya están contadas."; return; }
  if (askFirst && !confirm(`¿Contar con IA las ${todo.length} foto(s) sin contar de esta semana?\nUnos ${Math.max(1, Math.round(todo.length * 15 / 60))} min; quedan «por confirmar».`)) return;
  try {
    const res = await TR.autoCount(todo, CROP, (t) => { $("mmsg").textContent = t; });
    $("mmsg").textContent = `Conteo con IA listo: ${res.done} foto(s)` + (res.failed ? ` · ${res.failed} con error` : "")
      + (res.why ? ` · se detuvo: ${res.why}` : "") + (res.done ? " · revise y confirme cada una con 🔢." : "");
  } catch (e) { $("mmsg").textContent = `IA: ${e.message}`; }
  if ($("measure").open) renderMeasureBody();
}

function measureChanges() {
  const M = S.meas, m = M.m;
  const name = $("mname").value.trim();
  if (!name) throw new Error("Póngale un nombre a la medición.");
  const changes = [];
  const cols = M.cols.map((c) => ({ ...c, name: c.name.trim() }));
  if (m.kind === "table") {
    if (cols.some((c) => !c.name)) throw new Error("Hay una columna sin nombre.");
    if (new Set(cols.map((c) => c.name)).size !== cols.length) throw new Error("Hay dos columnas con el mismo nombre.");
  }
  const newCols = cols.map((c) => c.name);
  // Listas: siguen a su columna si se renombró; las de columnas quitadas se van.
  const newOpts = {};
  for (const c of cols) if (M.opts[c.orig]?.length) newOpts[c.name] = M.opts[c.orig];
  if (M.opts[""]?.length) newOpts[""] = M.opts[""];
  const optsChanged = JSON.stringify(newOpts) !== JSON.stringify(m.options || {});
  if (name !== m.name || optsChanged || JSON.stringify(newCols) !== JSON.stringify(m.columns)) changes.push(C.measureChange(m, { name, columns: newCols, options: newOpts }));
  // Columnas renombradas o eliminadas: los datos se mueven en todas las semanas (= rename/delete_measure_column).
  const keep = new Map(cols.filter((c) => !c.added).map((c) => [c.orig, c.name]));
  const added = new Set(M.cols.filter((c) => c.added).map((c) => c.orig));
  const clean = (d) => Object.fromEntries(Object.entries(d || {}).map(([k, v]) => [k, String(v ?? "").trim()]).filter(([, v]) => v !== ""));
  const remap = (data) => {
    const out = {};
    for (const [k, v] of Object.entries(data || {})) {
      if (keep.has(k)) out[keep.get(k)] = v;
      else if (!m.columns.includes(k) && !added.has(k)) out[k] = v;   // claves ajenas a la planilla: se respetan
    }
    for (const c of cols) if (c.added && data && data[c.orig] !== undefined) out[c.name] = data[c.orig];
    return out;
  };
  const colsChanged = m.kind === "table" && m.columns.some((c) => keep.get(c) !== c);
  if (colsChanged) {
    for (const e of C.entriesFor(S.state, m.uid)) {
      if (e.week_id === S.week) continue;
      const data = remap(e.data);
      if (JSON.stringify(data) !== JSON.stringify(e.data)) changes.push(C.entryChange({ ...e, data }));
    }
  }
  let touched = false;
  for (const r of M.rows) {
    if (r.gone) { if (r.e) { changes.push(C.entryDelete(r.e.uid)); } continue; }
    const data = m.kind === "table" ? remap(clean(r.data)) : (r.e?.data || {});
    const entry = { ...(r.e || {}), measure_id: m.uid, week_id: S.week, variety_id: r.variety_id || null, caption: r.caption, data };
    if (!r.e) { if (C.entryFilled(entry)) { changes.push(C.entryChange(entry)); touched = true; } continue; }
    const same = (r.e.variety_id || "") === (r.variety_id || "") && (r.e.caption || "") === r.caption.trim()
      && JSON.stringify(m.kind === "table" ? clean(r.e.data) : r.e.data || {}) === JSON.stringify(data);
    if (!same) { changes.push(C.entryChange(entry)); touched = true; }
  }
  if (touched) changes.unshift(...C.weekChange(S.state, S.week));
  return changes;
}

async function deleteMeasure(all) {
  const m = S.meas.m;
  const nWeek = C.entriesFor(S.state, m.uid, S.week).length, nAll = C.entriesFor(S.state, m.uid).length;
  const text = all ? `¿Eliminar la medición «${m.name}» y sus ${nAll} registro(s) de todas las semanas?`
    : `¿Borrar los ${nWeek} registro(s) de «${m.name}» de ${C.weekTitle(S.week)}? La medición sigue para las demás semanas.`;
  if (!confirm(text + "\n\nTambién se borra en el celular al sincronizar. Las fotos quedan en Drive.")) return;
  try {
    await send(C.measureDeleteChanges(S.state, m.uid, all ? null : S.week));
    $("measure").close();
    status(all ? `Medición «${m.name}» eliminada` : `«${m.name}»: ${nWeek} registro(s) de esta semana eliminados`);
    render();
  } catch (e) { $("mmsg").textContent = `No se pudo eliminar: ${e.message}`; }
}

async function saveMeasure(ev) {
  ev.preventDefault();
  let changes, sched = null;
  try {
    changes = measureChanges();
    const mode = $("mfreq").value;
    const weeks = mode === "weeks" ? pickedWeeks($("mweeks")) : mode === "once" ? (S.meas.sched.mode === "once" ? S.meas.sched.weeks : [S.week]) : [];
    sched = schedSettings(S.meas.m, mode, weeks);
  } catch (e) { $("mmsg").textContent = e.message; return; }
  if (!changes.length && !sched) { $("measure").close(); return; }
  $("msave").disabled = true;
  try {
    await send(changes, sched || {});
    $("measure").close();
    render();
  } catch (e) {
    $("mmsg").textContent = `No se pudo guardar: ${e.message}`;
  } finally { $("msave").disabled = false; }
}

// ================================================================== ajustes
function isPredio() { return S.ws?.profile === "predio"; }

function renderSettings() {
  const predio = isPredio();
  $("vlabel").textContent = predio ? "SECTORES DEL PREDIO" : "VARIEDADES Y PARCELAS";
  $("vadd").textContent = predio ? "＋ Nuevo sector" : "＋ Nueva variedad";
  const show = $("vshowarch").checked;
  const box = $("vlist");
  box.innerHTML = "";
  const list = C.allVarieties(S.state).filter((v) => show || v.active !== 0);
  if (!list.length) box.innerHTML = `<p class="muted small">Aún no hay ${predio ? "sectores" : "variedades"}.</p>`;
  for (const v of list) {
    const b = document.createElement("button");
    b.className = "vrow" + (v.active === 0 ? " arch" : "");
    b.innerHTML = `<div><div class="place"></div><b></b><div class="tag"></div></div><span class="badge"></span>`;
    b.querySelector(".place").textContent = C.unitPlace(v);
    b.querySelector("b").textContent = C.unitMain(v);
    b.querySelector(".tag").textContent = v.pheno_unit ? "Punto de la fenología unificada (se configura abajo)"
      : [v.code && `Código ${v.code}`, C.isParcel(v) && `Tratamiento ${v.treatment} · repetición ${v.rep}`,
        v.notes].filter(Boolean).join(" · ");
    b.querySelector(".badge").textContent = v.active === 0 ? "ARCHIVADA" : v.pheno_unit ? "FENOLOGÍA" : "EDITAR";
    if (v.pheno_unit) b.disabled = true;
    b.onclick = () => openVariety(v);
    box.appendChild(b);
  }
  // Ensayo de tratamientos (solo I+D)
  $("trialcard").hidden = predio;
  if (!predio) {
    const parcels = C.allVarieties(S.state).filter((v) => v.active !== 0 && C.isParcel(v));
    const hasT0 = !!C.setting(S.state, "trial_t0", parcels.some((v) => Number(v.treatment) === 0));
    const nt = C.setting(S.state, "trial_treatments", 0) || new Set(parcels.map((v) => Number(v.treatment))).size;
    const nr = C.setting(S.state, "trial_reps", 0) || Math.max(0, ...parcels.map((v) => Number(v.rep)));
    if (document.activeElement !== $("tnum")) $("tnum").value = nt || "";
    if (document.activeElement !== $("trep")) $("trep").value = nr || "";
    $("tt0").checked = hasT0;
    const tl = $("tlist");
    tl.innerHTML = "";
    const meta = new Map(C.rows(S.state, "treatments").map((t) => [Number(t.num), t]));
    for (let t = hasT0 ? 0 : 1; t <= (hasT0 ? nt - 1 : nt); t++) {
      const m = meta.get(t) || {};
      const row = document.createElement("div");
      row.className = "trow";
      row.innerHTML = `<b>T${t}</b><input placeholder="Nombre (ej. Testigo)"><input placeholder="Descripción"><input placeholder="Variedad (opcional)"><button class="ghost">Guardar</button>`;
      const [n, d, cv] = row.querySelectorAll("input");
      n.value = m.name || ""; d.value = m.description || ""; cv.value = m.cultivar || "";
      row.querySelector("button").onclick = async () => {
        try {
          await send([C.treatmentChange(S.state, t, { name: n.value, description: d.value, cultivar: cv.value })]);
          $("tmsg").textContent = `T${t} guardado.`;
        } catch (e) { $("tmsg").textContent = e.message; }
      };
      tl.appendChild(row);
    }
    renderUnified(nt > 0 || parcels.length > 0);
  }
  // Primera semana
  const season = C.seasonOf(C.parseDate(S.week));
  $("fwseason").textContent = C.seasonTitle(season).replace("Temporada", "temporada");
  const sel = $("fweek");
  const fixed = C.setting(S.state, `first_week:${season}`);
  sel.innerHTML = `<option value="">Automática (la primera con registros)</option>`;
  for (let d = C.seasonFirstMonday(season), i = 0; i < 53 && C.seasonOf(d) === season; d = C.addDays(d, 7), i++) {
    const o = document.createElement("option");
    o.value = C.iso(d); o.textContent = `${C.weekTitle(C.iso(d))} · ${C.weekLabel(C.iso(d))}`;
    sel.appendChild(o);
  }
  sel.value = fixed || "";
  sel.dataset.season = season;
}

const RIEGO = [1, 2, 3, 4];
function openVariety(v) {
  S.editV = v || null;
  const predio = isPredio();
  $("vtitle").textContent = v ? (predio ? "Editar sector" : "Editar variedad") : (predio ? "Nuevo sector" : "Nueva variedad");
  const f = $("vfields");
  const field = (label, html, full = false) => `<label class="field${full ? " full" : ""}">${label}${html}</label>`;
  f.innerHTML = predio
    ? field("Variedad", `<input id="fcult" placeholder="Ej. Tulameen">`, true)
      + field("Equipo de riego", `<select id="firr"><option value="">—</option>${RIEGO.map((n) => `<option value="${n}">Equipo ${n}</option>`).join("")}</select>`)
      + field("Sector", `<input id="fsec" type="number" min="1" max="99">`)
      + field("Año de plantación", `<input id="fyear" type="number" min="1950" max="2100" placeholder="Opcional">`)
      + field("Código", `<input id="fcode" placeholder="Opcional">`)
    : field("Nombre", `<input id="fname" placeholder="Ej. Glen Ample">`, true)
      + field("Código", `<input id="fcode" placeholder="Opcional (va en el nombre de las fotos)">`)
      + field("Notas", `<input id="fnotes" placeholder="Opcional">`, true);
  const set = (id, val) => { if ($(id)) $(id).value = val ?? ""; };
  if (v) {
    set("fcult", v.cultivar); set("firr", v.irrigation); set("fsec", v.sector); set("fyear", v.plant_year);
    set("fcode", v.code); set("fname", v.name); set("fnotes", v.notes);
  }
  $("vmsg").textContent = "";
  $("varchive").hidden = !v;
  $("varchive").textContent = v && v.active === 0 ? "Restaurar" : "Archivar";
  $("vdialog").showModal();
}

async function saveVariety(ev) {
  ev.preventDefault();
  const v = S.editV;
  try {
    const ch = isPredio()
      ? C.unitChange(S.state, v, { cultivar: $("fcult").value, code: $("fcode").value.trim(), sector: $("fsec").value,
        irrigation: $("firr").value, plant_year: $("fyear").value })
      : C.varietyChange(S.state, v, { name: $("fname").value, code: $("fcode").value.trim(), notes: $("fnotes").value.trim() });
    await send([ch]);
    $("vdialog").close();
    render();
  } catch (e) { $("vmsg").textContent = e.message; }
}

async function toggleArchive() {
  const v = S.editV;
  if (!v) return;
  const archive = v.active !== 0;
  if (archive && !confirm(`¿Archivar «${C.unitMain(v)}»?\nDeja de aparecer en el muestreo; sus registros se conservan y se puede restaurar.`)) return;
  try {
    await send([C.varietyChange(S.state, v, { active: archive ? 0 : 1 })]);
    $("vdialog").close();
    render();
  } catch (e) { $("vmsg").textContent = e.message; }
}

// Fenología unificada (= unified_dialog de la app): puntos del ensayo o por tratamiento.
function renderUnified(isTrial) {
  $("unicard").hidden = !isTrial;
  if (!isTrial) return;
  const on = C.unified(S.state), cfg = C.phenoConfig(S.state);
  if (document.activeElement?.closest?.("#unicard")) return;      // no pisar lo que se está escribiendo
  $("uon").checked = on;
  document.querySelectorAll("input[name=uscope]").forEach((r) => (r.checked = r.value === cfg.scope));
  $("unames").value = cfg.names.filter(Boolean).join(", ");
  $("uopts").classList.toggle("off", !$("uon").checked);
  renderUnitCounts(C.unitCounts(S.state, cfg));
  const units = C.phenoUnits(S.state);
  $("uprev").textContent = on ? `Puntos: ${units.map((u) => u.name).join(" · ")}` : "La fenología se registra en cada parcela.";
}

// «Puntos en cada tratamiento»: cuántos lleva CADA uno (p. ej. 3 en el de más cañas, 3 en el
// de menos y 0 en el intermedio).
function renderUnitCounts(counts) {
  const scope = document.querySelector("input[name=uscope]:checked")?.value || "trial";
  $("ucounts").hidden = scope !== "treatment";
  const grid = $("ucountsgrid");
  const labels = Object.fromEntries(C.treatments(S.state).map((t) => [t.num, t.label || `T${t.num}`]));
  grid.innerHTML = "";
  for (const t of C.trialNums(S.state)) {
    const l = document.createElement("label");
    l.textContent = labels[t] || `T${t}`;
    const i = document.createElement("input");
    i.type = "number"; i.min = "0"; i.max = String(C.MAX_REPS); i.dataset.t = String(t);
    i.value = String(counts?.[t] ?? 1);
    l.appendChild(i); grid.appendChild(l);
  }
}
function readUnitCounts() {
  const out = {};
  for (const i of $("ucountsgrid").querySelectorAll("input")) out[i.dataset.t] = Math.max(0, Math.min(parseInt(i.value, 10) || 0, C.MAX_REPS));
  return out;
}

async function applyUnified() {
  const on = $("uon").checked;
  const scope = document.querySelector("input[name=uscope]:checked")?.value || "trial";
  const names = $("unames").value.split(/[,;\n]/).map((x) => x.trim()).filter(Boolean);
  const counts = scope === "treatment" ? readUnitCounts() : null;
  if (on && counts && !Object.values(counts).some(Boolean)) { $("umsg").textContent = "Ponga al menos un punto en algún tratamiento."; return; }
  try {
    const r = C.phenoUnitChanges(S.state, on, scope, names.length ? names : [""], counts);
    await send(r.changes, r.settings);
    $("umsg").textContent = on ? "Fenología unificada guardada. Las parcelas siguen para las mediciones." : "La fenología vuelve a registrarse por parcela (no se borra nada).";
    render();
  } catch (e) { $("umsg").textContent = e.message; }
}

async function applyTrial() {
  try {
    const r = C.trialSetup(S.state, $("tnum").value, $("trep").value, $("tt0").checked);
    if (r.archived && !confirm(`Se archivarán ${r.archived} parcela(s) que sobran (sus registros se conservan). ¿Continuar?`)) return;
    await send(r.changes, r.settings);
    $("tmsg").textContent = `Listo: ${r.added} parcela(s) nuevas, ${r.restored} restaurada(s), ${r.archived} archivada(s).`;
    render();
  } catch (e) { $("tmsg").textContent = e.message; }
}

async function setFirstWeek() {
  const sel = $("fweek");
  try {
    await send([], C.firstWeekSettings(Number(sel.dataset.season), sel.value || null));
    status(sel.value ? `Primera semana: ${C.weekLabel(sel.value)}` : "Primera semana automática");
    render();
  } catch (e) { status(e.message); }
}

// ================================================================== mover datos de semana
// Mantener presionado 3 s «Semana del …» (= la app): mover todo a otra semana.
let longFired = false;
function longPress(el, ms, fn) {
  let timer = null;
  const stop = () => { clearTimeout(timer); timer = null; el.classList.remove("holding"); };
  el.addEventListener("pointerdown", () => {
    stop();
    el.classList.add("holding");
    timer = setTimeout(() => { stop(); longFired = true; fn(); }, ms);
  });
  for (const ev of ["pointerup", "pointerleave", "pointercancel"]) el.addEventListener(ev, stop);
  el.addEventListener("contextmenu", (e) => e.preventDefault());
}

// Nombre propio de un punto de la fenología unificada (= rename_unit_dialog de la app).
async function renameUnit(v) {
  const auto = C.unitAutoName(S.state, v);
  const name = prompt(`Nombre del punto (vacío = automático: «${auto}»). Los registros y fotos siguen en el punto.`, v.name);
  if (name === null) return;
  try {
    const r = C.unitRenameChanges(S.state, v, name);
    await send(r.changes, r.settings);
    render();
  } catch (e) { alert(e.message); }
}

function moveText(sum) {
  return [sum.records && `${sum.records} registro(s)`, sum.photos && `${sum.photos} foto(s)`,
    sum.entries && `${sum.entries} dato(s) de mediciones`, sum.attachments && `${sum.attachments} adjunta(s)`]
    .filter(Boolean).join(", ");
}

// Lo de una medición en una semana (para «Mover a otra semana» desde la medición).
function measureSum(uid, week) {
  const es = C.entriesFor(S.state, uid, week)
    .filter((e) => e.path || Object.entries(e.data || {}).some(([k, v]) => k !== "Rep." && String(v ?? "").trim()));
  return { records: 0, photos: 0, entries: es.length, attachments: 0 };
}

function openMoveWeek(measure = null) {
  S.moveMeasure = measure;              // null: toda la semana · uid: solo esa medición
  const sum = measure ? measureSum(measure, S.week) : C.weekSummary(S.state, S.week);
  if (!sum.records && !sum.photos && !sum.entries && !sum.attachments) {
    status(`${C.weekTitle(S.week)} no tiene datos que mover.`);
    if (measure) $("mmsg").textContent = "Esta semana no hay nada guardado que mover en esta medición.";
    return;
  }
  S.moveTo = null;
  const mname = measure ? C.measures(S.state).find((x) => x.uid === measure)?.name : "";
  $("movedlg").querySelector("h2").textContent = measure ? `Mover «${mname}» a otra semana` : "Mover datos de semana";
  $("mvintro").hidden = !!measure;
  $("mvfrom").textContent = `${C.weekTitle(S.week)} · ${C.weekLabel(S.week)}: ${moveText(sum)}`;
  $("mvto").textContent = "Elija la semana de destino.";
  $("mvmsg").textContent = "";
  $("mvdate").value = "";
  $("mvgo").disabled = true;
  document.querySelectorAll("#mvchips button").forEach((x) => x.classList.remove("on"));
  $("movedlg").showModal();
}

function pickMoveTarget(dst) {
  S.moveTo = dst;
  const sum = S.moveMeasure ? measureSum(S.moveMeasure, dst) : C.weekSummary(S.state, dst);
  const has = sum.records || sum.photos || sum.entries || sum.attachments;
  $("mvto").textContent = `Destino: ${C.weekTitle(dst)} · ${C.weekLabel(dst)}` + (has ? ` (ya tiene ${moveText(sum)})` : " (vacía)");
  $("mvmsg").textContent = dst === S.week ? "Es la misma semana." : has
    ? (S.moveMeasure ? "El destino ya tiene datos de esta medición: se suman (no se pierde nada)."
      : "El destino ya tiene datos: los registros de la misma variedad se juntarán (no se pierde nada).") : "";
  $("mvgo").disabled = dst === S.week;
}

async function doMoveWeek() {
  const src = S.week, dst = S.moveTo;
  if (!dst || dst === src) return;
  const dsum = S.moveMeasure ? { records: 0, photos: 0, entries: 0 } : C.weekSummary(S.state, dst);
  if ((dsum.records || dsum.photos || dsum.entries) && !confirm(`${C.weekTitle(dst)} ya tiene datos (${moveText(dsum)}).\n\n¿Está seguro? Los registros de la misma variedad se juntan; nada se sobrescribe.`)) return;
  $("mvgo").disabled = true;
  try {
    // 1) Los archivos de la semana que ya están en Drive (se renombran y mueven allá).
    const mm = S.moveMeasure;
    const names = (mm ? C.rows(S.state, "measure_entries").filter((e) => e.week_id === src && e.measure_id === mm)
      : [...C.rows(S.state, "photos").filter((p) => C.rows(S.state, "observations").some((o) => o.uid === p.observation_id && o.week_id === src)),
        ...C.rows(S.state, "measure_entries").filter((e) => e.week_id === src),
        ...C.rows(S.state, "variety_attachments").filter((a) => a.week_id === src)]).map((r) => base(r.path)).filter(Boolean);
    $("mvmsg").textContent = "Buscando las fotos en Drive…";
    const ids = new Map();
    await Promise.all(names.map(async (n) => { const id = S.photoIds.get(n) ?? await findId(n).catch(() => null); if (id) ids.set(n, id); }));
    const r = mm ? C.measureMoveChanges(S.state, mm, src, dst, (n) => ids.has(n))
      : C.weekMoveChanges(S.state, src, dst, (n) => ids.has(n));
    // 2) Drive: nombre nuevo y carpeta de la nueva semana (y de su variedad/parcela en I+D).
    const failed = new Map();
    let k = 0;
    for (const rn of r.renames) {
      $("mvmsg").textContent = `Moviendo en Drive ${++k}/${r.renames.length}…`;
      try {
        let sub = unitFolder(rn.variety);
        if (rn.kind === "attachment") sub = [sub, "Adjuntas"].filter(Boolean).join("/");
        if (rn.kind === "entry") sub = [sub, (rn.measure || "Otras").replace(/\//g, "-").trim()].filter(Boolean).join("/");
        const dir = await weekFolderId(dst, sub);
        const id = ids.get(rn.from);
        const cur = await api("GET", `${API}/${id}?fields=parents`);
        const qs = new URLSearchParams({ fields: "id", addParents: dir });
        if (cur.parents?.length) qs.set("removeParents", cur.parents.join(","));
        await api("PATCH", `${API}/${id}?${qs}`, JSON.stringify({ name: rn.to }), "application/json");
        S.photoIds.set(rn.to, id);
        if (S.photoUrls.has(rn.from)) S.photoUrls.set(rn.to, S.photoUrls.get(rn.from));
      } catch (e) { failed.set(rn.to, rn.from); }
    }
    // Lo que no se pudo mover en Drive conserva su nombre (el orden de Drive lo corrige después).
    if (failed.size) {
      for (const ch of r.changes) {
        const p = ch.data?.path, b = base(p);
        if (p && failed.has(b)) ch.data.path = p.slice(0, p.length - b.length) + failed.get(b);
      }
    }
    await send(r.changes);
    $("movedlg").close();
    if (mm && $("measure").open) $("measure").close();
    S.week = dst;
    render();
    status(`Movido a ${C.weekTitle(dst)}: ${moveText({ records: r.records + r.merged, photos: r.photos, entries: r.entries, attachments: r.attachments })}`
      + (r.merged ? ` (${r.merged} juntado(s) con lo que ya había)` : "") + (failed.size ? ` · ${failed.size} archivo(s) quedan con su nombre en Drive` : ""));
  } catch (e) {
    $("mvmsg").textContent = `No se pudo mover: ${e.message}`;
    $("mvgo").disabled = false;
  }
}

// ================================================================== matriz y plano
function renderMatrix() {
  const season = S.mSeason ?? C.seasonOf(C.parseDate(S.week));
  seasonOptions($("mseason"), season);
  const all = C.seasonWeeks(S.state, season);
  const months = [...new Set(all.map((w) => w.slice(0, 7)))];
  if (S.mMonth && !months.includes(S.mMonth)) S.mMonth = null;
  const mbox = $("mmonths");
  mbox.innerHTML = "";
  for (const m of [null, ...months]) {
    const b = document.createElement("button");
    b.textContent = m ? `${C.MESES[Number(m.slice(5)) - 1][0].toUpperCase()}${C.MESES[Number(m.slice(5)) - 1].slice(1)} ${m.slice(0, 4)}` : "Toda la temporada";
    b.className = S.mMonth === m ? "on" : "";
    b.onclick = () => { S.mMonth = m; renderMatrix(); };
    mbox.appendChild(b);
  }
  const weeks = S.mMonth ? all.filter((w) => w.startsWith(S.mMonth)) : all;
  const box = $("mheat");
  if (!weeks.length) { box.innerHTML = `<p class="muted">Sin registros en la ${C.seasonTitle(season)}.</p>`; }
  else {
    const all = C.matrix(S.state, weeks);
    const heat = all.filter((r) => r.pts.length);
    const t = document.createElement("table");
    t.className = "hm";
    t.innerHTML = `<thead><tr><th></th>${weeks.map((w) => `<th title="${C.weekLabel(w)}">${C.weekShort(w)}</th>`).join("")}</tr></thead>`;
    const tb = document.createElement("tbody");
    for (const r of heat) {
      const tr = document.createElement("tr");
      const n = document.createElement("td");
      n.className = "n"; n.textContent = C.unitMain(r.variety);
      if (C.unitPlace(r.variety)) { const sm = document.createElement("small"); sm.textContent = C.unitPlace(r.variety); n.appendChild(sm); }
      tr.appendChild(n);
      r.cells.forEach((c) => {
        const td = document.createElement("td");
        td.className = "c" + (c.code === null ? " na" : "");
        td.textContent = c.code === null ? "·" : C.codeStr(c.code);
        if (c.code !== null) { const [bg, fg] = C.seqColor(c.code); td.style.background = bg; td.style.color = fg; td.title = stageLabel(c.code); }
        td.onclick = () => { S.week = c.week; openDetail(r.variety); };
        tr.appendChild(td);
      });
      tb.appendChild(tr);
    }
    t.appendChild(tb);
    box.innerHTML = "";
    const wrap = document.createElement("div"); wrap.className = "heatwrap"; wrap.appendChild(t);
    box.appendChild(wrap);
    if (all.length > heat.length) box.insertAdjacentHTML("beforeend", `<p class="muted small">${all.length - heat.length} sin registros en estas semanas (no se muestran).</p>`);
  }
  renderMap(season);
  renderHeat(season);
}

// Mapa de calor de las fotos (= «Mapa de fotos» de la app).
async function renderHeat(season) {
  const week = S.hScope === "week" ? S.week : null;
  const { rows, missing } = C.photoLocations(S.state, season, week);
  const n = rows.reduce((a, r) => a + r.weight, 0);
  const where = week ? C.weekTitle(week) : C.seasonTitle(season);
  $("hinfo").textContent = rows.length
    ? `${where} · ${n} foto${n !== 1 ? "s" : ""} en ${rows.length} punto${rows.length !== 1 ? "s" : ""}${missing ? ` · ${missing} sin ubicación` : ""}`
    : `${where}: aún no hay fotos con ubicación. Al registrar, use «Mi ubicación», márquela en el mapa o suba fotos con GPS.`;
  const vs = new Map(C.rows(S.state, "varieties").map((v) => [v.uid, v]));
  // Sin fotos: encuadra el predio (su plano georreferenciado) o los registros con ubicación.
  let fallback = null;
  const plan = S.ws.profile === "predio" ? await mapFor(S.ws.code) : null;
  if (plan?.geo) {
    const g = plan.geo;
    fallback = [[g.y0 / g.ky, g.x0 / g.kx], [(plan.h + g.y0) / g.ky, (plan.w + g.x0) / g.kx]];
  } else {
    const all = C.rows(S.state, "observations").filter((o) => o.latitude != null && o.longitude != null);
    if (all.length) fallback = all.map((o) => [Number(o.latitude), Number(o.longitude)]);
  }
  const keepView = S.hKeep === true;
  S.hKeep = false;
  try {
    await photoHeat($("hmap"), rows, (p) => {
      const v = vs.get(p.variety_id) || {};
      const d = document.createElement("div");
      d.className = "hpop";
      d.innerHTML = `<b></b><div class="muted small"></div><div class="small"></div><button class="primary">Abrir registro</button>`;
      d.querySelector("b").textContent = C.unitMain(v);
      d.querySelector(".muted").textContent = C.unitPlace(v);
      d.querySelector(".small:not(.muted)").textContent = [C.weekLabel(p.week_id), `${p.weight} foto${p.weight !== 1 ? "s" : ""}`,
        p.bbch_code != null ? `BBCH ${C.codeStr(p.bbch_code)}` : ""].filter(Boolean).join(" · ");
      d.querySelector("button").onclick = () => { S.week = p.week_id; openDetail(v); };
      return d;
    }, { fallback, keepView });
  } catch (e) { $("hinfo").textContent = e.message; }
}

async function openPickMap() {
  const obs = C.observationFor(S.state, S.current.uid, S.week);
  let start = obs && obs.latitude != null ? [Number(obs.latitude), Number(obs.longitude)] : null;
  if (!start) {   // si no tiene, cerca de los otros registros con ubicación
    const any = C.rows(S.state, "observations").find((o) => o.latitude != null && o.longitude != null);
    if (any) start = [Number(any.latitude), Number(any.longitude)];
  }
  $("pmsg").textContent = "";
  $("pickmap").showModal();
  try { S.pickGet = await pickPoint($("pmap"), start); } catch (e) { $("pmsg").textContent = e.message; }
}

async function savePickMap(ev) {
  ev.preventDefault();
  const pt = S.pickGet && S.pickGet();
  if (!pt) { $("pmsg").textContent = "Toque el mapa para marcar el lugar."; return; }
  try { await setLocation(pt[0], pt[1], null, "mapa"); $("pickmap").close(); $("dmsg").textContent = "Ubicación guardada."; }
  catch (e) { $("pmsg").textContent = e.message; }
}

async function mapFor(code) {
  if (!S.maps.has(code)) {
    const r = await fetch(`maps/${code}.json`).catch(() => null);
    S.maps.set(code, r && r.ok ? await r.json() : null);
  }
  return S.maps.get(code);
}

async function renderMap(season) {
  const plan = S.ws.profile === "predio" ? await mapFor(S.ws.code) : null;
  $("mapcard").hidden = !plan;
  if (!plan) return;
  const vs = C.varieties(S.state);
  const weeks = new Set(C.seasonWeeks(S.state, season));
  const obs = C.rows(S.state, "observations").filter((o) => weeks.has(o.week_id) && o.bbch_code != null);
  const inSector = (s) => vs.filter((v) => Number(v.irrigation) === s.equipo && Number(v.sector) === s.sector);
  const hasData = (s) => inSector(s).some((v) => obs.some((o) => o.variety_id === v.uid));
  const chips = $("mapchips");
  chips.innerHTML = "";
  for (const eq of [0, ...new Set(plan.sectors.map((s) => s.equipo))].sort()) {
    const b = document.createElement("button");
    b.textContent = eq ? `Equipo ${eq}` : "Todo";
    b.className = S.mapEq === eq ? "on" : "";
    if (eq) b.style.borderColor = C.equipoDark(eq);
    b.onclick = () => { S.mapEq = eq; renderMap(season); };
    chips.appendChild(b);
  }
  if (plan.geo) {                 // sobre la imagen satelital (Leaflet)
    $("map").classList.add("leaf");
    try {
      await sectorMap($("map"), plan, { color: (s) => C.sectorColor(s.equipo, s.sector, false)[0], hasData,
        selected: S.mapSel, eq: S.mapEq, onSelect: (id) => { S.mapSel = id; renderMap(season); },
        marks: mapMarks(plan) });
    } catch {                     // sin conexión al mapa: el plano dibujado de siempre
      $("map")._sector = null;
      drawPlanSvg(plan, hasData, season);
    }
  } else drawPlanSvg(plan, hasData, season);
  sectorInfo(plan, obs, inSector);
  loadMapDesigns(season);
}

// Diseños de ensayos ubicados en este predio (por su predio, equipo de riego y sector). Se leen
// de Drive una vez; cuando llegan, el mapa se vuelve a dibujar con sus banderitas.
function loadMapDesigns(season) {
  if (S.mapHarvest) S.mapHarvest = HV.cached();
  else if (!S.mapHarvestLoading) {
    S.mapHarvestLoading = HV.all({ api, list, folder, download, upload, updateFile, status, moduleRoot })
      .then((hs) => { S.mapHarvest = hs; renderMap(season); })
      .catch(() => { S.mapHarvest = []; })
      .finally(() => { S.mapHarvestLoading = null; });
  }
  if (S.mapDesigns) { S.mapDesigns = DS.cached(); return; }
  if (S.mapDesignsLoading) return;
  S.mapDesignsLoading = DS.all({ api, list, folder, download, upload, updateFile, status })
    .then((ds) => { S.mapDesigns = ds; renderMap(season); })
    .catch(() => { S.mapDesigns = []; })
    .finally(() => { S.mapDesignsLoading = null; });
}
// Banderitas del mapa: recordatorios de cosecha (la máquina llega pronto) y diseños de ensayos.
function mapMarks(plan) {
  const out = {};
  const sitesBy = designsBySector(plan, HV.reminders(S.mapHarvest || []).map(([s]) => s));
  const st = new Map(HV.reminders(S.mapHarvest || []).map(([s, x]) => [s.uid, x]));
  for (const [id, ss] of sitesBy) out[id] = ss.map((s) => ({ text: `Cosecha: ${HV.reminderLabel(s, st.get(s.uid))}`, color: s.color }));
  for (const [id, ds] of designsBySector(plan)) (out[id] ||= []).push(...ds.map((d) => d.name));
  return out;
}

function designsBySector(plan, items = S.mapDesigns || []) {
  const out = new Map();
  const norm = (s) => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
  const names = [plan.name, S.ws?.name, S.ws?.code].map(norm).filter(Boolean);
  for (const d of items) {
    const p = norm(DS.where(d).place);
    if (p && !names.some((n) => n === p || n.includes(p) || p.includes(n))) continue;
    for (const w of DS.places(d)) {             // un ensayo que cruza sectores va en cada uno
      const s = plan.sectors.find((x) => x.equipo === w.equipo && x.sector === w.sector);
      if (!s) continue;
      if (!out.has(s.id)) out.set(s.id, []);
      if (!out.get(s.id).includes(d)) out.get(s.id).push(d);
    }
  }
  return out;
}

function drawPlanSvg(plan, hasData, season) {
  const shown = plan.sectors.filter((s) => !S.mapEq || s.equipo === S.mapEq);
  let [x0, y0, x1, y1] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const s of shown) for (const part of s.parts) for (let i = 0; i < part.length; i += 2) {
    x0 = Math.min(x0, part[i]); x1 = Math.max(x1, part[i]); y0 = Math.min(y0, part[i + 1]); y1 = Math.max(y1, part[i + 1]);
  }
  const pad = Math.max(x1 - x0, y1 - y0) * 0.03;
  const H = plan.h;
  const vb = `${x0 - pad} ${H - y1 - pad} ${x1 - x0 + 2 * pad} ${y1 - y0 + 2 * pad}`;
  let svg = `<svg viewBox="${vb}" xmlns="http://www.w3.org/2000/svg">`;
  for (const s of plan.sectors) {
    const [fill, light] = C.sectorColor(s.equipo, s.sector, !hasData(s));
    let big = s.parts[0];
    for (const part of s.parts) {
      if (part.length > big.length) big = part;
      const d = part.reduce((acc, v, i) => acc + (i % 2 ? `,${(H - v).toFixed(1)}` : `${i ? "L" : "M"}${v.toFixed(1)}`), "") + "Z";
      svg += `<path d="${d}" fill="${fill}" data-id="${s.id}" class="${S.mapSel === s.id ? "sel" : ""}"><title>${s.nombre}</title></path>`;
    }
    let cx = 0, cy = 0;
    for (let i = 0; i < big.length; i += 2) { cx += big[i]; cy += big[i + 1]; }
    cx /= big.length / 2; cy /= big.length / 2;
    const fs = Math.max(x1 - x0, y1 - y0) / 32;
    svg += `<text x="${cx}" y="${H - cy}" text-anchor="middle" dominant-baseline="middle" font-size="${fs}" fill="${light ? "#fff" : "#1B2A23"}">${s.sector}</text>`;
  }
  $("map").innerHTML = svg + "</svg>";
  $("map").classList.remove("leaf");
  $("map").querySelectorAll("path").forEach((p) => (p.onclick = () => { S.mapSel = p.dataset.id; renderMap(season); }));
}

function sectorInfo(plan, obs, inSector) {
  const sel = plan.sectors.find((s) => s.id === S.mapSel);
  const info = $("mapinfo");
  info.innerHTML = "";
  if (!sel) { info.innerHTML = `<p class="muted small">Toque un sector para ver sus variedades.</p>`; return; }
  const head = document.createElement("div");
  head.innerHTML = `<b>${sel.nombre}</b> <span class="muted small">· ${sel.ha ?? "?"} ha · ${sel.hileras ?? "?"} hileras · ${(sel.variedades || []).join(", ")}</span>`;
  info.appendChild(head);
  for (const d of designsBySector(plan).get(sel.id) || []) {     // ensayos diseñados en este sector
    const b = document.createElement("div");
    b.className = "unit dsunit";
    b.innerHTML = `<span><b></b><br><span class="muted small">Diseño de ensayo · ${d.rows.length} hileras</span></span><span class="badge">Abrir plano ›</span>`;
    b.querySelector("b").textContent = `🧪 ${d.name}`;
    b.onclick = () => openDesign(d.uid);
    info.appendChild(b);
  }
  const units = inSector(sel);
  if (!units.length) info.insertAdjacentHTML("beforeend", `<p class="muted small">Sin registros creados en este sector (se crean en Ajustes › Nuevo sector).</p>`);
  for (const v of units) {
    const mine = obs.filter((o) => o.variety_id === v.uid).sort((a, b) => a.week_id.localeCompare(b.week_id));
    const last = mine[mine.length - 1];
    const d = document.createElement("div");
    d.className = "unit";
    d.innerHTML = `<span><b></b><br><span class="muted small"></span></span><span class="badge bbch">BBCH ${last ? C.codeStr(last.bbch_code) : "—"}</span>`;
    d.querySelector("b").textContent = C.unitMain(v);
    d.querySelector(".muted").textContent = last ? `Último registro: ${C.weekTitle(last.week_id)}` : "Sin registros esta temporada";
    d.onclick = () => { if (last) S.week = last.week_id; openDetail(v); };
    info.appendChild(d);
  }
}

// ================================================================== informes
function renderReports() {
  const season = S.rSeason ?? C.seasonOf(C.parseDate(S.week));
  seasonOptions($("rseason"), season);
  const weeks = C.seasonWeeks(S.state, season);
  const fill = (sel, items) => {
    const keep = sel.value; sel.innerHTML = "";
    for (const [v, t] of items) { const o = document.createElement("option"); o.value = v; o.textContent = t; sel.appendChild(o); }
    if ([...sel.options].some((o) => o.value === keep)) sel.value = keep;
  };
  fill($("rweek"), [...weeks].reverse().map((w) => [w, `${C.weekTitle(w)} · ${C.weekLabel(w)}`]));
  const nz = C.dataWeeks(S.state, season).length;
  $("rzipn").textContent = nz ? `${nz} semana(s)` : "sin semanas con datos";
  $("rzip").disabled = !nz;
  if (weeks.includes(S.week) && !$("rweek").dataset.touched) $("rweek").value = S.week;
  const wopts = weeks.map((w) => [w, `${C.weekTitle(w)} · ${C.weekLabel(w)}`]);
  const hadFrom = $("rfrom").value;
  fill($("rfrom"), wopts); fill($("rto"), wopts);
  if (!hadFrom && weeks.length) { $("rfrom").value = weeks[Math.max(0, weeks.length - 4)]; $("rto").value = weeks[weeks.length - 1]; }
  $("rxls").hidden = !C.measures(S.state).length;
  fill($("rmonth"), [...new Set(weeks.map((w) => w.slice(0, 7)))].map((m) => [m, `${C.MESES[Number(m.slice(5)) - 1]} ${m.slice(0, 4)}`]));
  $("rtrt").hidden = !C.treatments(S.state).length;
  $("rcfgsum").textContent = RC.summary(rcfg());
  fill($("rvar"), C.phenoUnits(S.state).map((v) => [v.uid, C.unitMain(v) + (C.unitPlace(v) ? ` · ${C.unitPlace(v)}` : "")]));
}

async function runReport(kind) {
  const season = Number($("rseason").value);
  const win = window.open("", "_blank");       // en el mismo clic: así no lo bloquea el navegador
  if (win) win.document.write("<p style='font:16px system-ui;padding:24px'>Preparando informe…</p>");
  const rep = makeReports({ state: S.state, ws: S.ws, bbch: S.bbch, photoUrl, win, crop: CROP, plain: rcfg().plain, noDate: rcfg().no_date, cfg: rcfg(),
    progress: (t) => { $("rmsg").textContent = t; } });
  try {
    if (kind === "weekly") await rep.weekly($("rweek").value);
    else if (kind === "matrix") await rep.matrix(season, C.seasonWeeks(S.state, season), "Matriz comparativa inter-varietal");
    else if (kind === "month") {
      const m = $("rmonth").value;
      await rep.matrix(season, C.seasonWeeks(S.state, season).filter((w) => w.startsWith(m)),
        `Reporte mensual · ${C.MESES[Number(m.slice(5)) - 1]} ${m.slice(0, 4)}`, true);
    } else if (kind === "variety") {
      await rep.variety(C.phenoUnits(S.state).find((v) => v.uid === $("rvar").value), season);
    } else if (kind === "treatments") await rep.treatments(season);
    else if (kind === "period") {
      const [a, b] = [$("rfrom").value, $("rto").value].sort();
      await rep.matrix(season, C.seasonWeeks(S.state, season).filter((w) => w >= a && w <= b),
        `Evolución · Semanas ${C.isoWeek(C.parseDate(a))[0]}–${C.isoWeek(C.parseDate(b))[0]}`, true);
    }
    $("rmsg").textContent = "Informe listo (pestaña nueva).";
  } catch (e) {
    $("rmsg").textContent = e.message;
    if (win) win.close();
  }
}

// Fotos para los PDF: reducidas a 1600 px (las originales de varios MB agotaban la memoria del
// generador en el semanal, el informe con más fotos, y la descarga nunca llegaba).
async function photoBlob(path) {
  const u = await photoUrl(path);
  if (!u) return null;
  const blob = await (await fetch(u)).blob();
  if (/png/.test(blob.type) || blob.size < 400 * 1024) return blob;      // dibujos con transparencia o ya livianas
  try { return (await resize(blob)) || blob; } catch { return blob; }
}

async function runPdf(kind) {
  const season = Number($("rseason").value);
  const temps = ["degree_days", "season_compare"].includes(kind);
  const pr = temps ? predioWs() : null;
  const arg = { weekly: $("rweek").value, month: $("rmonth").value, variety: $("rvar").value,
    period: `${$("rfrom").value}|${$("rto").value}`, degree_days: pr?.code || "",
    season_compare: `${pr?.code || ""}|${$("rcmp").value}` }[kind] || "";
  const btns = document.querySelectorAll("[data-pdf]");
  btns.forEach((b) => (b.disabled = true));
  try {
    if (temps && !pr) throw new Error("No hay predio: cree uno en la app (perfil Predio) y elíjalo en el ensayo.");
    const extra = temps && pr.code !== S.ws.code ? [{ ws: pr, bundles: await bundlesOf(pr.code, (t) => { $("rmsg").textContent = t; }) }] : [];
    let labels = null;
    if (kind === "excel") {           // conteos con cajas de las fotos de mediciones
      $("rmsg").textContent = "Leyendo los conteos (cajas)…";
      labels = await TR.ensureLabels(CROP).catch(() => null);
    }
    const { name, blob } = await makePdf({ ws: S.ws, bundles: S.bundles, extra, photoBlob, crop: CROP, plain: rcfg().plain, cfg: rcfg(), labels,
      progress: (t) => { $("rmsg").textContent = t; } }, kind, arg, season);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    $("rmsg").textContent = `${name.endsWith(".xlsx") ? "Excel" : "PDF"} listo: ${name} (${Math.max(1, Math.round(blob.size / 1024))} KB, en Descargas).`;
  } catch (e) {
    console.error(e);
    $("rmsg").textContent = `No se pudo generar ${kind === "excel" ? "el Excel" : "el PDF"}: ${String(e.message || e).split("\n").filter(Boolean).pop()}`;
  } finally { btns.forEach((b) => (b.disabled = false)); }
}

// ================================================================== temperaturas del predio
// El predio del ensayo (ajuste «trial_predio», el mismo de la app); un predio usa las suyas.
function predioWs() {
  if (!S.ws) return null;
  if (S.ws.profile === "predio") return S.ws;
  const predios = S.workspaces.filter((w) => w.profile === "predio");
  const code = C.setting(S.state, "trial_predio", "");
  return predios.find((w) => w.code === code) || predios[0] || null;
}

// Paquetes de sincronización de otro ensayo/predio (lo guardado en el navegador + lo nuevo de Drive).
async function bundlesOf(code, progress = () => {}) {
  if (S.ws && code === S.ws.code) return S.bundles;
  progress("Leyendo las temperaturas del predio…");
  const out = [];
  const names = (await cacheGet(`${code}/__index`)) || [];
  const seen = new Set();
  for (const n of names) { const b = await cacheGet(`${code}/${n}`); if (b) { out.push([n, b]); seen.add(n); } }
  try {
    const dir = S.sync && await folder(code, S.sync, false);
    if (dir) {
      const files = (await list(`'${dir}' in parents and trashed=false`))
        .filter((f) => f.name.endsWith(".json")).sort((a, b) => a.name.localeCompare(b.name));
      const todo = files.filter((f) => !seen.has(f.name));
      const got = new Array(todo.length);
      await pool(todo, 8, async (f, k) => {
        let b = await cacheGet(`${code}/${f.name}`);
        if (!b) { b = await (await download(f.id)).json(); cachePut(`${code}/${f.name}`, b); }
        got[k] = b;
      });
      todo.forEach((f, k) => out.push([f.name, got[k]]));
      cachePut(`${code}/__index`, files.map((f) => f.name));
    }
  } catch { /* sin conexión: lo guardado */ }
  out.sort((a, b) => a[0].localeCompare(b[0]));
  return out;
}

// Paquete hacia OTRO ensayo/predio (las temperaturas van al predio, no al ensayo abierto).
async function sendTo(code, changes, settings = {}) {
  if (S.ws && code === S.ws.code) return send(changes, settings);
  const name = `${C.stamp()}-${S.device}.json`;
  const bundle = C.bundle(S.device, code, changes, settings);
  const dir = await folder(code, S.sync);
  await upload(dir, name, new Blob([JSON.stringify(bundle)], { type: "application/json" }), "application/json");
  cachePut(`${code}/${name}`, bundle);
  const idx = (await cacheGet(`${code}/__index`)) || [];
  cachePut(`${code}/__index`, [...idx, name]);
}

let wParsed = null;
async function weatherExtra(pr) {
  const out = [{ ws: S.ws, bundles: S.bundles }];
  if (pr.code !== S.ws.code) out.push({ ws: pr, bundles: await bundlesOf(pr.code, (t) => { $("winfo").textContent = t; }) });
  return out;
}
const fmt1 = (x) => (x === null || x === undefined ? "–" : Number(x).toLocaleString("es", { maximumFractionDigits: 1 }));

async function renderWeather() {
  const pr = predioWs();
  const info = $("winfo");
  if (!pr) { info.textContent = "No hay predios: cree uno en la app (perfil Predio) para cargar sus temperaturas."; $("wcard").classList.add("off"); return; }
  info.textContent = `Predio ${pr.name || pr.code}: leyendo…`;
  try {
    const season = Number($("rseason").value) || C.seasonOf(C.parseDate(S.week));
    const r = await callPy("weather_info", [S.ws.code, season, pr.code], { extra: await weatherExtra(pr), crop: CROP,
      progress: (t) => { info.textContent = t; } });
    if (r.error) { info.textContent = r.error; return; }
    document.querySelectorAll('input[name="wmode"]').forEach((x) => (x.checked = x.value === r.mode));
    const own = r.own ? `${r.own} día(s) de la estación, del ${r.first} al ${r.last}.` : "Aún sin datos de la estación.";
    info.innerHTML = `Predio <b>${pr.name || pr.code}</b> · fuente: <b>${r.mode === "openmeteo" ? "Open-Meteo" : "estación del predio"}</b>. ${own}`
      + (r.recent?.length ? `<table><tr><th>Día</th><th>T media</th><th>mín</th><th>máx</th><th>lluvia</th></tr>${r.recent.map((d) =>
        `<tr><td>${d.day}</td><td>${fmt1(d.tmean)}</td><td>${fmt1(d.tmin)}</td><td>${fmt1(d.tmax)}</td><td>${fmt1(d.rain)}</td></tr>`).join("")}</table>` : "");
  } catch (e) { info.textContent = `No se pudo leer: ${e.message}`; }
}

async function weatherCheck() {
  const out = $("wpreview");
  const f = $("wfile").files[0];
  const text = $("wpaste").value.trim();
  if (!f && !text) { out.textContent = "Elija un archivo o pegue los datos."; return; }
  const pr = predioWs();
  out.textContent = "Leyendo…";
  try {
    const file = f ? { name: f.name.replace(/[^\w.-]+/g, "_"), buf: await f.arrayBuffer() } : null;
    const r = await callPy("parse_weather", [], { file, text: f ? "" : text, crop: CROP, progress: (t) => { out.textContent = t; } });
    wParsed = r.days.filter((d) => d.tmean !== null || d.tmin !== null || d.tmax !== null || d.rain !== null);
    $("wsave").disabled = !wParsed.length || !pr;
    out.innerHTML = wParsed.length
      ? `<b>${wParsed.length} día(s)</b> del ${wParsed[0].day} al ${wParsed[wParsed.length - 1].day}. Revise y toque «Guardar en el predio ${pr?.name || ""}».`
        + `<table><tr><th>Día</th><th>T media</th><th>mín</th><th>máx</th><th>lluvia</th></tr>${[...wParsed.slice(0, 3), ...(wParsed.length > 6 ? [null] : []), ...wParsed.slice(Math.max(3, wParsed.length - 3))].map((d) => d
          ? `<tr><td>${d.day}</td><td>${fmt1(d.tmean)}</td><td>${fmt1(d.tmin)}</td><td>${fmt1(d.tmax)}</td><td>${fmt1(d.rain)}</td></tr>` : `<tr><td>…</td><td></td><td></td><td></td><td></td></tr>`).join("")}</table>`
      : "No se encontraron días con fecha y temperatura.";
    if (r.warnings?.length) out.innerHTML += `<p>Avisos: ${r.warnings.slice(0, 5).map((w) => String(w).replace(/</g, "&lt;")).join(" · ")}</p>`;
  } catch (e) { out.textContent = `No se pudo leer: ${e.message}`; }
}

async function weatherSave() {
  const pr = predioWs();
  if (!pr || !wParsed?.length) return;
  const out = $("wpreview");
  $("wsave").disabled = true;
  try {
    const ts = C.nowTs();
    const changes = wParsed.map((d) => ({ entity: "weather_days", uid: d.day, ts, deleted: 0,
      data: { day: d.day, tmean: d.tmean, tmin: d.tmin, tmax: d.tmax, rain: d.rain, source: "estación (web)", updated_at: ts } }));
    out.textContent = "Guardando en el predio…";
    await sendTo(pr.code, changes, { trial_weather_mode: JSON.stringify("propios") });
    out.textContent = `Listo: ${changes.length} día(s) guardados en ${pr.name || pr.code}. La app los recibe al sincronizar.`;
    wParsed = null; $("wfile").value = ""; $("wpaste").value = "";
    renderWeather();
  } catch (e) { out.textContent = `No se pudo guardar: ${e.message}`; $("wsave").disabled = false; }
}

async function weatherMode(mode) {
  const pr = predioWs();
  if (!pr) return;
  try {
    await sendTo(pr.code, [], { trial_weather_mode: JSON.stringify(mode) });
    $("winfo").textContent = `Fuente cambiada a ${mode === "openmeteo" ? "Open-Meteo" : "la estación del predio"}.`;
    renderWeather();
  } catch (e) { $("winfo").textContent = `No se pudo cambiar: ${e.message}`; }
}

// Todos los informes semanales de la temporada (cada semana con datos, hasta hoy) en un ZIP.
async function runZip() {
  const season = Number($("rseason").value);
  const weeks = C.dataWeeks(S.state, season);
  if (!weeks.length) { $("rmsg").textContent = "No hay semanas con datos en esta temporada."; return; }
  const btns = document.querySelectorAll("[data-pdf], [data-pdf-zip]");
  btns.forEach((b) => (b.disabled = true));
  const files = [];
  try {
    const errors = [];
    for (const [i, w] of weeks.entries()) {
      const tag = `Semana ${i + 1} de ${weeks.length} (${C.weekTitle(w)})`;
      $("rmsg").textContent = `${tag}…`;
      try {
        const { name, blob } = await makePdf({ ws: S.ws, bundles: S.bundles, photoBlob, crop: CROP, plain: rcfg().plain, cfg: rcfg(),
          progress: (t) => { $("rmsg").textContent = `${tag}: ${t}`; } }, "weekly", w, season);
        files.push([name, new Uint8Array(await blob.arrayBuffer())]);
      } catch (e) {            // una semana con problemas no detiene las demás
        console.error(e);
        errors.push(`${C.weekTitle(w)} (${C.weekLabel(w)}): ${String(e.message || e).split("\n").filter(Boolean).pop()}`);
        if (!files.length && errors.length >= 2 && errors.length === i + 1) throw e;   // falla todo: se avisa
      }
    }
    if (!files.length) throw new Error(errors[0] || "sin informes");
    if (errors.length) files.push(["errores.txt", new TextEncoder().encode(`No se pudieron generar estas semanas:\n\n${errors.join("\n")}\n`)]);
    $("rmsg").textContent = "Armando el ZIP…";
    const zip = new Blob([C.zipStore(files)], { type: "application/zip" });
    const name = `${S.ws.code || "ensayo"}-informes-semanales-${C.seasonTitle(season).replace(/[^0-9A-Za-z]+/g, "-").replace(/^-|-$/g, "")}.zip`;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(zip); a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    const nerr = files.some(([n]) => n === "errores.txt") ? 1 : 0;
    $("rmsg").textContent = `ZIP listo: ${name} · ${files.length - nerr} informe(s), ${Math.max(1, Math.round(zip.size / 1048576))} MB (en Descargas).`
      + (nerr ? " Algunas semanas fallaron: ver «errores.txt» dentro del ZIP." : "");
  } catch (e) {
    console.error(e);
    $("rmsg").textContent = `No se pudo armar el ZIP (${files.length} de ${weeks.length} listos): ${String(e.message || e).split("\n").filter(Boolean).pop()}`;
  } finally { btns.forEach((b) => (b.disabled = false)); refreshZipBtn(); }
}

// ------------------------------------------------ configuración de informes
const rget = (k, d) => C.setting(S.state, k, d);
function rcfg() { return RC.load(rget); }

function openReportConfig() {
  const dlg = $("rcfgdlg");
  if (!S.tpls) { try { S.tpls = JSON.parse(localStorage.getItem(tplCacheKey()) || "[]"); } catch { S.tpls = []; } }
  const draw = () => {
    const cfg = rcfg();
    const saved = RC.visible(S.tpls || []);
    const body = $("rcfgbody");
    body.innerHTML = "";
    const h = (t) => { const e = document.createElement("h3"); e.textContent = t; body.appendChild(e); };
    const gl = (t) => { const e = document.createElement("div"); e.className = "gl"; e.textContent = t; body.appendChild(e); };
    const row = () => { const e = document.createElement("div"); e.className = "chips"; body.appendChild(e); return e; };
    const tog = (box, text, on, fn, isNew = false) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "tog" + (on ? " on" : ""); b.textContent = text;
      b.setAttribute("aria-pressed", on ? "true" : "false");
      if (isNew) { const n = document.createElement("span"); n.className = "new"; n.textContent = "NUEVO"; b.appendChild(n); }
      b.onclick = fn; box.appendChild(b);
    };
    h("Plantilla");
    let r = row();
    for (const [k, t] of Object.entries(RC.TEMPLATES)) tog(r, t.name, cfg.template === k, () => save(RC.applyTemplate(cfg, k, saved)));
    // Plantillas de la cuenta: las mismas en todos los cultivos, ensayos y en la app.
    for (const t of saved) tog(r, t.name, cfg.template === `u:${t.name}`, () => save(RC.applyTemplate(cfg, `u:${t.name}`, saved)));
    tog(r, "+ Guardar la actual", false, () => {
      const name = (prompt("Nombre de la plantilla (ej.: Gerencia)") || "").trim();
      if (!name) return;
      S.tpls = RC.merge(S.tpls || [], [RC.templateOf(name, cfg)]);
      save({ ...cfg, template: `u:${name}` });
      pushTemplates();
    });
    if (saved.length) tog(r, "Borrar guardada…", false, () => {
      const name = (prompt(`¿Qué plantilla borrar? (${saved.map((t) => t.name).join(", ")})`) || "").trim();
      if (!saved.some((t) => t.name === name)) return;
      S.tpls = RC.merge(S.tpls || [], [{ name, deleted: true, ts: RC.nowTs() }]);
      save({ ...cfg, template: cfg.template === `u:${name}` ? "" : cfg.template });
      pushTemplates();
    });
    h("Formato");
    r = row();
    tog(r, "PDF simple (sin logo ni marca)", cfg.plain, () => save({ ...cfg, plain: !cfg.plain, template: "" }));
    tog(r, "Todas las fotos (no solo la principal)", cfg.all_photos, () => save({ ...cfg, all_photos: !cfg.all_photos, template: "" }));
    tog(r, "Sin fecha de generación", cfg.no_date, () => save({ ...cfg, no_date: !cfg.no_date, template: "" }));
    gl("FOTOS DE CADA VARIEDAD");
    r = row();
    for (const [k, t] of Object.entries(RC.PHOTO_MODES)) tog(r, t, cfg.photo_mode === k, () => save({ ...cfg, photo_mode: k, template: "" }));
    gl("TAMAÑO DE LAS FOTOS");
    r = row();
    for (const [k, t] of Object.entries(RC.PHOTO_SIZES)) tog(r, t, cfg.photo_size === k, () => save({ ...cfg, photo_size: k, template: "" }));
    h("Secciones del informe semanal");
    const note = document.createElement("div"); note.className = "muted small";
    note.textContent = "Las secciones sin datos esa semana no salen en el informe. Valen para los PDF (y el ZIP), iguales a los de la app.";
    body.appendChild(note);
    for (const g of RC.GROUPS) {
      gl(g.toUpperCase());
      r = row();
      for (const [k, name, gg] of RC.SECTIONS) if (gg === g) tog(r, name, cfg.sections.includes(k), () => save(RC.toggle(cfg, k)), RC.NEW.has(k));
    }
    r = row();
    tog(r, "Todas las secciones", false, () => save({ ...cfg, sections: [...RC.SECTION_KEYS], template: "" }));
    tog(r, "Ninguna", false, () => save({ ...cfg, sections: [], template: "" }));
    $("rcfgfoot").textContent = RC.summary(cfg);
  };
  const save = (cfg, extra = {}) => {
    const scroll = $("rcfgbody").scrollTop;
    const set = { ...RC.settingsFor(RC.normalize(cfg)), ...extra };
    Object.assign(S.state.settings, set);                   // se ve al instante…
    S.rcfgSend = { ...(S.rcfgSend || {}), ...set };         // …y se sube junto, al dejar de tocar
    clearTimeout(S.rcfgTimer);
    S.rcfgTimer = setTimeout(flushReportConfig, 1500);
    draw();
    $("rcfgbody").scrollTop = scroll;
    $("rcfgsum").textContent = RC.summary(rcfg());
  };
  draw();
  dlg.onclose = flushReportConfig;
  dlg.showModal();
  S.redrawRcfg = () => dlg.open && draw();
  pullTemplates().then(() => S.redrawRcfg?.()).catch((e) => console.warn("plantillas:", e));
}

// ------------------------------------- plantillas de informes de la cuenta (Drive)
const tplCacheKey = () => `ac_report_templates@${(store.get("ac_email") || "").toLowerCase()}`;   // por cuenta, todos los cultivos
async function tplFile(create) {
  const top = await folder(TOP, null, create);
  if (!top) return { top: null, file: null };
  const f = (await list(`'${top}' in parents and name='${q(RC.DRIVE_FILE)}' and trashed=false`, "files(id,name)"))[0];
  return { top, file: f || null };
}
async function pullTemplates() {
  let local = [];
  try { local = JSON.parse(localStorage.getItem(tplCacheKey()) || "[]"); } catch { local = []; }
  // Las que quedaron guardadas en el ensayo (versión anterior) pasan a la cuenta.
  const legacy = RC.savedTemplates(rget).map((t) => ({ ...t, ts: t.ts || RC.nowTs() }));
  S.tpls = RC.merge(RC.merge(S.tpls || [], local), legacy);
  const { file } = await tplFile(false);
  const remote = file ? ((await (await download(file.id)).json().catch(() => ({}))).templates || []) : [];
  const merged = RC.merge(S.tpls, remote);
  S.tpls = merged;
  try { localStorage.setItem(tplCacheKey(), JSON.stringify(merged)); } catch { /* sin espacio */ }
  if (legacy.length) send([], { [RC.TEMPLATES_KEY]: JSON.stringify([]) }).catch(() => {});
  if (JSON.stringify(merged) !== JSON.stringify(RC.merge(remote, []))) await pushTemplates();
  return merged;
}
async function pushTemplates() {
  try { localStorage.setItem(tplCacheKey(), JSON.stringify(S.tpls || [])); } catch { /* sin espacio */ }
  try {
    const { top, file } = await tplFile(true);
    if (file) {     // antes de escribir se suma lo que otro equipo guardó entretanto
      const remote = (await (await download(file.id)).json().catch(() => ({}))).templates || [];
      S.tpls = RC.merge(S.tpls || [], remote);
    }
    const blob = new Blob([JSON.stringify({ version: 1, templates: S.tpls }, null, 1)], { type: "application/json" });
    if (file) await updateFile(file.id, blob, "application/json");
    else await upload(top, RC.DRIVE_FILE, blob, "application/json");
    try { localStorage.setItem(tplCacheKey(), JSON.stringify(S.tpls)); } catch { /* sin espacio */ }
  } catch (e) {
    console.warn("plantillas:", e);
    $("rmsg").textContent = "No se pudo guardar la plantilla en Drive (se intentará de nuevo al abrir la configuración).";
  }
}

function flushReportConfig() {
  clearTimeout(S.rcfgTimer);
  const set = S.rcfgSend;
  S.rcfgSend = null;
  if (set) send([], set).catch((e) => console.error(e));
}

function refreshZipBtn() {
  const n = C.dataWeeks(S.state, Number($("rseason").value)).length;
  $("rzip").disabled = !n;
}

async function start() {
  $("login").hidden = true;
  ["logout"].forEach((id) => ($(id).hidden = false));
  rememberUser();
  setInterval(() => S.wsFolder && pull().then((n) => n && render()).catch(() => {}), 5 * 60 * 1000);
  const saved = store.get("ac_crop");
  if (saved && CROPS.some((c) => c.mod === saved)) await openCrop(saved);
  else showCrops();
}

// ------------------------------------------------------------------ cultivos
// Pantalla de inicio de AeonCrop: un botón por cultivo (cada uno con sus ensayos y predios,
// su escala BBCH y su carpeta en Drive) y AeonScout.
function showCrops() {
  if ($("cosecha")) $("cosecha").hidden = true;      // el calendario de cosecha también se cierra
  if ($("rowfix")) $("rowfix").hidden = true;
  $("designs").hidden = true;
  $("app").hidden = true;
  $("scout").hidden = true;
  $("crops").hidden = false;
  ["sync", "ws", "profiles", "cropbtn", "dashbtn"].forEach((id) => ($(id).hidden = true));
  const box = $("cropgrid");
  box.innerHTML = "";
  for (const c of CROPS) {
    const b = document.createElement("button");
    b.className = "cropcard" + (c.mod === CROP && !$("app").dataset.fresh ? " on" : "");
    b.style.setProperty("--crop", c.color);
    b.innerHTML = `<img alt=""><b></b><span></span>`;
    b.querySelector("img").src = c.logo;
    b.querySelector("b").textContent = c.name;
    b.querySelector("span").textContent = "Fenología y mediciones";
    b.onclick = () => openCrop(c.mod).catch((e) => status(e.message));
    box.appendChild(b);
  }
  const ib = document.createElement("button");
  ib.className = "cropcard iacard";
  ib.innerHTML = `<img src="iaplus.png" alt=""><b>IA+</b><span>Entrenar: marcar yemas, flores y frutos</span>`;
  ib.onclick = () => TR.openPage();
  box.appendChild(ib);
  const sb = document.createElement("button");
  sb.className = "cropcard scoutcard";
  sb.innerHTML = `<img src="scout/scout_logo.png" alt=""><b>AeonScout</b><span>Plagas, malezas y enfermedades</span>`;
  sb.onclick = () => openScout();
  box.appendChild(sb);
  const db = document.createElement("button");
  db.className = "cropcard dscropcard";
  db.innerHTML = `<img src="diseno.png" alt=""><b>Diseño de ensayos</b><span>Hileras, tratamientos y el plano en metros</span>`;
  db.onclick = () => openDesigns();
  box.appendChild(db);
  const hb = document.createElement("button");
  hb.className = "cropcard dscropcard";
  hb.innerHTML = `<img src="cosecha.png" alt=""><b>Calendario de cosecha</b><span>Cuándo pasa la máquina por cada ensayo</span>`;
  hb.onclick = () => openCosecha();
  box.appendChild(hb);
  const rb = document.createElement("button");
  rb.className = "cropcard dscropcard";
  rb.innerHTML = `<img src="hileras.svg" alt=""><b>Ajuste de hileras</b><span>Corregir la numeración oficial de las hileras</span>`;
  rb.onclick = () => openRowFix().catch((e) => status(e.message));
  box.appendChild(rb);
}

// Ajuste de hileras (solo web): corrige la numeración oficial; se guarda como corrección de Plantas.
async function openRowFix() {
  ["sync", "ws", "profiles", "dashbtn"].forEach((id) => ($(id).hidden = true));
  $("cropbtn").textContent = "Ajuste de hileras ▾";
  $("cropbtn").hidden = false;
  await RF.open({ predios: predioMaps, plantas: plantasState, status, nowTs: C.nowTs, back: showCrops,
    writePlantas: async (changes) => {
      const root = await moduleRoot(MODULE, true);
      const base = await folder("Plantas", root, true);
      const dir = await folder("Sincronización", base, true);
      const name = `${C.stamp()}-${S.device}.json`;
      const bundle = C.bundle(S.device, "", changes, {});
      await upload(dir, name, new Blob([JSON.stringify(bundle)], { type: "application/json" }), "application/json");
      if (S.plantasSt) C.applyBundle(S.plantasSt, name, bundle);
      cachePut(`plantas/${name}`, bundle);
    } });
}

async function openCosecha() {
  ["sync", "ws", "profiles", "dashbtn"].forEach((id) => ($(id).hidden = true));
  $("cropbtn").textContent = "Calendario de cosecha ▾";
  $("cropbtn").hidden = false;
  DS.all(dsCtx()).then(() => HV.refresh()).catch(() => []);   // las plantas de cada diseño (para el kg/ha)
  const wss = () => (CROP !== MODULE ? [] : S.workspaces.length ? S.workspaces : (() => { try { return JSON.parse(store.get(K("ac_wslist")) || "[]"); } catch { return []; } })());
  await HV.open({ api, list, folder, download, upload, updateFile, status, moduleRoot, designsCached: DS.cached, workspaces: wss });
}

async function openDesign(uid) {
  ["sync", "ws", "profiles", "dashbtn"].forEach((id) => ($(id).hidden = true));
  $("cropbtn").textContent = "Diseño de ensayos ▾";
  $("cropbtn").hidden = false;
  await DS.openUid(dsCtx(), uid);
}

const dsCtx = () => ({ api, list, folder, download, upload, updateFile, status, openMap: openTrialMap });

async function openDesigns() {
  ["sync", "ws", "profiles", "dashbtn"].forEach((id) => ($(id).hidden = true));
  $("cropbtn").textContent = "Diseño de ensayos ▾";
  $("cropbtn").hidden = false;
  await DS.open(dsCtx());
}

// Mapa de ensayos: el satélite del predio con los diseños en su lugar real (web/trialmap.js).
async function predioMaps() {
  if (!S.workspaces.length) {
    try { const c = JSON.parse(store.get(K("ac_wslist")) || "[]"); if (c.length) S.workspaces = c; } catch { /* sin lista */ }
  }
  const out = [];
  for (const w of S.workspaces.filter((x) => x.profile === "predio")) {
    const plan = await mapFor(w.code);
    if (plan) out.push({ code: w.code, name: w.name || plan.name, plan });
  }
  if (!out.length) { const plan = await mapFor("AM"); if (plan) out.push({ code: "AM", name: plan.name, plan }); }
  return out;
}
// Módulo Plantas (de la app): sus datos llegan a Drive como paquetes de sincronización
// («<módulo>/Plantas/Sincronización»); se leen una vez por sesión en un estado propio.
async function plantasState() {
  if (S.plantas) return S.plantas;
  const root = await moduleRoot(MODULE, false);
  const base = root && await folder("Plantas", root, false);
  const dir = base && await folder("Sincronización", base, false);
  const st = C.emptyState();
  if (dir) {
    const files = (await list(`'${dir}' in parents and trashed=false`)).filter((f) => f.name.endsWith(".json"))
      .sort((a, b) => a.name.localeCompare(b.name));
    const got = new Array(files.length);
    status("Leyendo el módulo Plantas…");
    await pool(files, 8, async (f, i) => {
      const key = `plantas/${f.name}`;
      got[i] = (await cacheGet(key)) || await (await download(f.id)).json();
      cachePut(key, got[i]);
    });
    files.forEach((f, i) => C.applyBundle(st, f.name, got[i]));
    status("");
  }
  S.plantasSt = st;
  S.plantas = { rows: (entity) => C.rows(st, entity) };
  return S.plantas;
}

// Hileras reales del predio (maps/<código>_hileras.json) con lo corregido en Plantas.
async function fieldRowsOf(code, pst) {
  const r = await fetch(`maps/${code}_hileras.json`).catch(() => null);
  if (!r || !r.ok) return {};
  const raw = await r.json();
  const rows = raw.rows.map((x) => Object.fromEntries(raw.fields.map((f, i) => [f, x[i]])));
  const edits = new Map((pst ? pst.rows("field_row_edits") : []).filter((e) => String(e.predio || "").toUpperCase() === code.toUpperCase())
    .map((e) => [e.row_key, e]));
  const out = {};
  for (const row of rows) {
    const e = edits.get(row.key);
    if (e) {
      for (const [col, k] of [["n", "n"], ["ns", "ns"], ["sector", "s"], ["equipo", "e"], ["largo", "L"], ["plantas", "pl"], ["variedad", "var"]]) {
        if (e[col] !== null && e[col] !== undefined) row[k] = e[col];
      }
      if (["dup", "no", "unida"].includes(e.estado)) continue;
    }
    out[row.key] = row;
  }
  // hileras que no están en el plano (agregadas en Ajuste de hileras), con su trazo (= PlantDB.field_rows)
  const have = new Set(rows.map((r) => r.key));
  for (const [k, e] of edits) {
    if (have.has(k) || e.x0 == null || e.x1 == null || ["dup", "no", "unida"].includes(e.estado)) continue;
    const L = +e.largo || Math.hypot(e.x1 - e.x0, e.y1 - e.y0);
    out[k] = { key: k, n: e.n, ns: e.ns || "", s: e.sector, e: e.equipo, L, pl: e.plantas || Math.round(L / .7), var: e.variedad || "",
      x0: e.x0, y0: e.y0, x1: e.x1, y1: e.y1, flag: 0, L_plano: L, added: true };
  }
  return out;
}

async function openTrialMap() {
  const hctx = { api, list, folder, download, upload, updateFile, status, moduleRoot };
  HV.all(hctx).catch(() => []);                         // la cosecha de cada ensayo (si hay)
  const ctx = { entries: DS.entries, save: DS.saveEntry, predios: predioMaps, harvestCached: HV.cached,
    plantas: plantasState, fieldRows: fieldRowsOf,
    openDesign: (uid) => { $("dsmapview").hidden = true; DS.openUid(dsCtx(), uid); },
    back: () => DS.showHome() };
  TM.init(ctx);
  await TM.open(ctx);
}

function resetCropState() {
  S.state = C.emptyState(); S.bundles = []; S.workspaces = []; S.ws = null; S.wsFolder = null;
  S.root = null; S.sync = null; S.photoIds.clear(); S.photoErr.clear(); S.maps.clear?.();
  for (const u of S.photoUrls.values()) { try { URL.revokeObjectURL(u); } catch { /* nada */ } }
  S.photoUrls.clear();
  S.weekDone = new Map();
}

async function openCrop(mod) {
  const crop = CROPS.find((c) => c.mod === mod) || CROPS[0];
  if (crop.mod !== CROP || !S.workspaces.length) resetCropState();
  CROP = crop.mod;
  store.set("ac_crop", CROP);
  S.bbch = BBCH.crops?.[CROP] || BBCH;
  document.documentElement.style.setProperty("--crop", crop.color);
  $("cropbtn").textContent = `${crop.name} ▾`;
  $("cropbtn").hidden = false;
  if ($("cosecha")) $("cosecha").hidden = true;      // el calendario de cosecha también se cierra
  if ($("rowfix")) $("rowfix").hidden = true;
  $("crops").hidden = true;
  $("scout").hidden = true;
  $("designs").hidden = true;
  $("app").hidden = false;
  $("app").classList.remove("empty");
  ["sync", "ws", "dashbtn"].forEach((id) => ($(id).hidden = false));
  let cached = null;
  try { cached = JSON.parse(store.get(K("ac_wslist")) || "null"); } catch { /* sin caché */ }
  if (cached?.length) {                    // se muestra al instante lo guardado; Drive, en segundo plano
    S.workspaces = cached;
    fillWorkspaces();
    await openCached($("ws").value);
    render();
    status("Sincronizando…");
    try {
      await loadWorkspaces();
      store.set(K("ac_wslist"), JSON.stringify(S.workspaces));
      fillWorkspaces();
      if (S.workspaces.some((w) => w.code === S.ws.code)) {
        const ws = S.ws = S.workspaces.find((w) => w.code === S.ws.code);
        const fid = await folder(ws.code, S.sync);
        if (S.ws === ws) { S.wsFolder = fid; if (await pull()) render(); }
      } else { await loadWorkspace($("ws").value); render(); }
    } catch (e) { status(e.message); }
    return;
  }
  status("Cargando…");
  try {
    await loadWorkspaces();
  } catch (e) {                            // cultivo aún sin datos en Drive
    $("ws").hidden = true;
    $("profiles").hidden = true;
    $("app").classList.add("empty");
    $("nodatalogo").src = crop.logo;
    $("nodatatitle").textContent = crop.name;
    $("nodatamsg").textContent = e.message;
    status("");
    return;
  }
  store.set(K("ac_wslist"), JSON.stringify(S.workspaces));
  fillWorkspaces();
  await loadWorkspace($("ws").value);
  render();
}

async function openScout() {
  if ($("cosecha")) $("cosecha").hidden = true;      // el calendario de cosecha también se cierra
  if ($("rowfix")) $("rowfix").hidden = true;
  $("designs").hidden = true;
  $("crops").hidden = true;
  $("app").hidden = true;
  $("scout").hidden = false;
  ["sync", "ws", "profiles", "dashbtn"].forEach((id) => ($(id).hidden = true));
  $("cropbtn").textContent = "AeonScout ▾";
  $("cropbtn").hidden = false;
  await SC.open({ api, list, folder, download, upload, updateFile, root: () => folder(TOP, null, false), cacheGet, cachePut, status });
}

// I+D y Predio separados (como el menú de la app): botones arriba y la lista solo del perfil.
const PROFILE_TABS = [["id", "I+D · Ensayos"], ["predio", "Predios"], ["", "Otros"]];
const profileOf = (w) => (PROFILES[w.profile] ? w.profile : "");

function fillWorkspaces() {
  const profs = PROFILE_TABS.filter(([p]) => S.workspaces.some((w) => profileOf(w) === p));
  const saved = S.workspaces.find((w) => w.code === store.get(K("ac_ws")));
  const cur = S.ws ? profileOf(S.ws) : saved ? profileOf(saved)
    : store.get(K("ac_prof")) ?? (S.workspaces[0] ? profileOf(S.workspaces[0]) : "");
  const prof = profs.some(([p]) => p === cur) ? cur : profs[0]?.[0] ?? "";
  store.set(K("ac_prof"), prof);
  const seg = $("profiles");
  seg.innerHTML = "";
  seg.hidden = profs.length < 2;
  for (const [p, label] of profs) {
    const b = document.createElement("button");
    b.textContent = `${label} (${S.workspaces.filter((w) => profileOf(w) === p).length})`;
    b.className = p === prof ? "on" : "";
    b.onclick = () => { if (p !== prof) switchProfile(p); };
    seg.appendChild(b);
  }
  const mine = S.workspaces.filter((w) => profileOf(w) === prof);
  const sel = $("ws");
  const keep = S.ws?.code || store.get(K(`ac_ws_${prof}`)) || store.get(K("ac_ws"));
  sel.innerHTML = "";
  for (const w of mine) {
    const o = document.createElement("option");
    o.value = w.code; o.textContent = `${w.name} (${w.code})`;
    sel.appendChild(o);
  }
  sel.value = mine.some((w) => w.code === keep) ? keep : mine[0]?.code;
}

function openWs(code) {
  return (S.sync ? loadWorkspace(code) : openCached(code)).then(render).catch((er) => status(er.message));
}

function switchProfile(p) {                // al último ensayo/predio usado en ese perfil
  const mine = S.workspaces.filter((w) => profileOf(w) === p);
  const last = store.get(K(`ac_ws_${p}`));
  openWs((mine.find((w) => w.code === last) || mine[0]).code);
}

let BBCH = null;            // escalas de los tres cultivos (bbch.json, generado desde la app)
async function boot() {
  S.device = device();
  BBCH = await (await fetch("bbch.json")).json();
  S.bbch = BBCH.crops?.[CROP] || BBCH;
  $("signin").onclick = async () => {
    $("login-msg").textContent = "";
    try { await signIn(""); await start(); } catch (e) { $("login-msg").textContent = e.message; $("login").hidden = false; $("app").hidden = true; }
  };
  $("relogin").onclick = () => signIn("").then(() => pull()).then(render).catch((e) => status(e.message));
  $("logout").onclick = () => {
    if (S.token && window.google?.accounts?.oauth2) google.accounts.oauth2.revoke(S.token, () => {});
    S.token = null;
    try { Object.keys(localStorage).filter((k) => /(^|:)ac_(token|email|wslist|ws|crop)/.test(k)).forEach((k) => localStorage.removeItem(k)); } catch { /* nada */ }
    idb.then((db) => { db?.close(); indexedDB.deleteDatabase("aeoncrop"); }).finally(() => location.reload());   // en un PC compartido no quedan datos
  };
  $("sync").onclick = () => pull().then(render).catch((e) => status(e.message));
  $("dashbtn").onclick = enterDash;
  $("dashexit").onclick = exitDash;
  $("dashws").onchange = (e) => { $("ws").value = e.target.value; openWs(e.target.value); };
  $("cropbtn").onclick = showCrops;
  DS.init();
  HV.init();
  $("ws").onchange = (e) => openWs(e.target.value);
  document.querySelectorAll(".tabs button").forEach((b) => (b.onclick = () => {
    S.tab = b.dataset.tab;
    document.querySelectorAll(".tabs button").forEach((x) => x.classList.toggle("on", x === b));
    for (const t of ["sampling", "matrix", "timeline", "notebook", "yield", "reports", "settings"]) $(`tab-${t}`).hidden = t !== S.tab;
    if (S.tab === "reports") warmPdf().catch(() => {});     // el generador de PDF se precarga
    render();
    if (S.tab === "reports") renderWeather();
    if (S.tab === "yield") YD.load().catch((e) => { $("ymsg").textContent = e.message; });
  }));
  $("season").onchange = (e) => { goSeason(Number(e.target.value)); render(); };
  $("mseason").onchange = (e) => { S.mSeason = Number(e.target.value); S.mMonth = null; renderMatrix(); };
  $("rseason").onchange = (e) => { S.rSeason = Number(e.target.value); renderReports(); };
  $("rweek").onchange = (e) => { e.target.dataset.touched = "1"; };
  document.querySelectorAll("[data-rep]").forEach((b) => (b.onclick = () => runReport(b.dataset.rep)));
  document.querySelectorAll("[data-pdf]").forEach((b) => (b.onclick = () => runPdf(b.dataset.pdf)));
  $("wrefresh").onclick = () => renderWeather();
  $("wcheck").onclick = () => weatherCheck();
  $("wsave").onclick = () => weatherSave();
  $("wfile").onchange = () => { $("wsave").disabled = true; $("wpreview").textContent = ""; };
  document.querySelectorAll('input[name="wmode"]').forEach((x) => (x.onchange = () => x.checked && weatherMode(x.value)));
  $("rzip").onclick = runZip;
  $("rcfg").onclick = openReportConfig;
  // Tocar «Semana del …»: calendario; cualquier día lleva a la semana que lo contiene.
  const pickWeek = () => {
    const i = $("wpick");
    i.value = S.week;
    try { i.showPicker(); } catch { i.focus(); i.click(); }
  };
  $("wtitle").onclick = () => { if (!longFired) pickWeek(); longFired = false; };
  longPress($("wtitle"), 3000, openMoveWeek);
  document.querySelectorAll("#mvchips button").forEach((b) => (b.onclick = () => {
    pickMoveTarget(C.nextWeek(S.week, Number(b.dataset.d)));
    document.querySelectorAll("#mvchips button").forEach((x) => x.classList.toggle("on", x === b));
  }));
  $("mvdate").onchange = () => {
    if (!$("mvdate").value) return;
    document.querySelectorAll("#mvchips button").forEach((x) => x.classList.remove("on"));
    pickMoveTarget(C.iso(C.mondayOf(C.parseDate($("mvdate").value))));
  };
  $("mvgo").onclick = doMoveWeek;
  $("wtitle").onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pickWeek(); } };
  $("wpick").onchange = () => {
    if (!$("wpick").value) return;
    const d = C.parseDate($("wpick").value);
    if (d.getUTCFullYear() < 2020 || d.getUTCFullYear() > 2050) return;
    S.week = C.iso(C.mondayOf(d));
    render();
  };
  $("prev").onclick = () => shift(-1);
  $("next").onclick = () => shift(1);
  $("extraweek").onclick = extraWeek;
  $("extrapick").onchange = extraPicked;
  $("today").onclick = () => { S.week = C.iso(C.mondayOf(C.todayUTC())); render(); };
  NB.init({ S, send, photoUrl, resize, uploadPhoto: uploadNotePhoto });
  TL.init({ S, C, photoUrl });
  YD.init({ list, folder, moduleRoot, upload, download, cacheGet, cachePut, pool, photoUrl, mapFor, sectorMap,
    crop: () => CROP, classes: () => TR.cropClasses(CROP), device: () => S.device });
  $("aifabs").hidden = !TR.enabled();
  document.body.classList.toggle("withfabs", TR.enabled());      // se activa abriendo la web con «#lab» una vez
  TR.init({ S, photoUrl, loadLabels, saveLabels, cachedLabels: () => cacheGet(trainKey()),
    // Marcas hechas aquí que aún no confirman su guardado en Drive (sesión vencida, sin red…):
    // quedan en el navegador y se vuelven a subir al abrir (no se pierden al recargar).
    pendingGet: () => cacheGet(`${trainKey()}:pendientes`), pendingPut: (v) => cachePut(`${trainKey()}:pendientes`, v),
    reconnect: () => signIn(""),
    allStates, extraList, extraUrl, extraUpload, yieldList, aeonModel,
    setCrop: (mod) => { trainMod = mod; },
    crop: () => (S.workspaces.length && !$("app").hidden ? CROP : null),
    email: () => store.get("ac_email") });
  $("dsave").onclick = saveDetail;
  $("msave").onclick = saveMeasure;
  $("vadd").onclick = () => openVariety(null);
  $("vsave").onclick = saveVariety;
  $("varchive").onclick = toggleArchive;
  $("vshowarch").onchange = renderSettings;
  $("tapply").onclick = applyTrial;
  $("uapply").onclick = applyUnified;
  document.querySelectorAll("input[name=uscope]").forEach((r) => (r.onchange = () => {
    $("ucounts").hidden = r.value !== "treatment" || !r.checked;
  }));
  $("uon").onchange = () => $("uopts").classList.toggle("off", !$("uon").checked);
  $("fweek").onchange = setFirstWeek;
  $("mdelweek").onclick = () => deleteMeasure(false);
  $("mmove").onclick = () => openMoveWeek(S.meas.m.uid);
  $("mdelall").onclick = () => deleteMeasure(true);
  $("skipweek").onchange = (e) => setSkipped(e.target.checked);
  $("clearweek").onclick = clearWeek;
  $("ncreate").onclick = createMeasure;
  for (const id of ["nkind", "nvars", "nsamples", "nsname", "nreps"]) $(id).addEventListener("input", structPreview);
  $("nfreq").onchange = () => { $("nweeks").hidden = $("nfreq").value !== "weeks"; if (!$("nweeks").hidden) weekPicker($("nweeks"), [S.week]); };
  $("mfreq").onchange = () => {
    const mode = $("mfreq").value;
    $("mweeks").hidden = mode !== "weeks";
    if (mode === "weeks") weekPicker($("mweeks"), S.meas.sched.weeks.length ? S.meas.sched.weeks : [S.week]);
    $("mfreqtxt").textContent = mode === "once" ? "(esta semana)" : "";
  };
  $("dseldel").onclick = () => deletePhotos([...S.photoSel]);
  $("dgps").onclick = locateMe;
  $("dmap").onclick = openPickMap;
  $("psave").onclick = savePickMap;
  document.querySelectorAll("#hscope button").forEach((b) => (b.onclick = () => {
    S.hScope = b.dataset.scope;
    S.hKeep = true;                       // misma vista al cambiar temporada ↔ semana
    document.querySelectorAll("#hscope button").forEach((x) => x.classList.toggle("on", x === b));
    renderHeat(S.mSeason ?? C.seasonOf(C.parseDate(S.week)));
  }));
  $("dlocdel").onclick = () => setLocation(null, null, null, null).then(() => { $("dmsg").textContent = "Ubicación quitada."; });
  $("dselnone").onclick = () => { S.photoSel.clear(); renderPhotos(S.current); };
  document.querySelectorAll("#detail .drop").forEach((z) =>
    dropZone(z, z.querySelector("input"), (files) => uploadTo(z.dataset.kind, files)));
  // Soltar una foto fuera de las casillas no debe abrirla en el navegador (se perdería la página).
  window.addEventListener("dragover", (e) => e.preventDefault());
  window.addEventListener("drop", (e) => e.preventDefault());
  loginLabel();
  if (window.__PR_TOKEN__) { await signIn(); await start(); return; }
  const saved = savedToken();
  if (saved) {                              // sesión aún vigente: entra directo
    S.token = saved;
    try { await start(); } catch (e) {
      $("login-msg").textContent = e.message; $("login").hidden = false; $("app").hidden = true;
      ["sync", "logout", "ws", "cropbtn", "dashbtn"].forEach((id) => ($(id).hidden = true));
    }
  }
}

boot().catch((e) => { $("login-msg").textContent = e.message; });
