// PhenoRubus Web · lógica pura (sin Drive ni pantalla): semanas y temporadas, nombres de
// foto y el formato de los paquetes de sincronización (el mismo de sync.py en la app).
// Se prueba con Node junto a las pruebas de Python (tests/test_web_core.mjs).

export const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
  "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
export const MES3 = MESES.map((m) => m.slice(0, 3));

// ------------------------------------------------------------------ fechas
export function iso(d) {               // Date (UTC) -> "aaaa-mm-dd"
  return d.toISOString().slice(0, 10);
}
export function parseDate(s) {          // "aaaa-mm-dd" -> Date UTC
  const [y, m, d] = s.slice(0, 10).split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}
export function addDays(d, n) {
  return new Date(d.getTime() + n * 86400000);
}
export function mondayOf(d) {
  const wd = (d.getUTCDay() + 6) % 7;   // lunes = 0
  return addDays(d, -wd);
}
export function todayUTC() {
  const n = new Date();
  return new Date(Date.UTC(n.getFullYear(), n.getMonth(), n.getDate()));
}

// Temporada abril-marzo, decidida por el lunes de la semana (= phenology.season_of).
export function seasonFirstMonday(season) {
  return mondayOf(new Date(Date.UTC(season, 3, 1)));
}
export function seasonOf(d) {
  const monday = mondayOf(d);
  const y = monday.getUTCFullYear();
  return monday >= seasonFirstMonday(y) ? y : y - 1;
}
export function seasonTitle(s) {
  return `Temporada ${s}-${s + 1}`;
}

// Semana ISO-8601 (= phenology.iso_week): [semana, año].
export function isoWeek(d) {
  const t = addDays(d, 3 - ((d.getUTCDay() + 6) % 7));
  const y = t.getUTCFullYear();
  const first = new Date(Date.UTC(y, 0, 4));
  const w = 1 + Math.round(((t - first) / 86400000 - 3 + ((first.getUTCDay() + 6) % 7)) / 7);
  return [w, y];
}
export function weekTitle(start) {      // «Semana 42, año 2026» · muestreo extra: «Semana 42.5, año 2026»
  const [w, y] = isoWeek(parseDate(start));
  return `Semana ${w}${EXTRA.has(start) ? ".5" : ""}, año ${y}`;
}
export function weekLabel(start) {      // «Semana del 12 de octubre» · «Muestreo extra del 15 de octubre»
  const d = parseDate(start);
  return `${EXTRA.has(start) ? "Muestreo extra" : "Semana"} del ${d.getUTCDate()} de ${MESES[d.getUTCMonth()]}`;
}
export function weekRange(start) {      // «12 oct – 18 oct 2026» (el extra: «15 oct – 18 oct 2026»)
  const a = parseDate(start), b = addDays(mondayOf(a), 6);
  return `${a.getUTCDate()} ${MES3[a.getUTCMonth()]} – ${b.getUTCDate()} ${MES3[b.getUTCMonth()]} ${b.getUTCFullYear()}`;
}
// Carpeta de la semana en Drive (= DriveBackup.week_folder): «Año 2026/Semana 42 · 12-10-2026».
export function weekFolder(start) {
  const d = parseDate(start);
  const [w, y] = isoWeek(d);
  const dd = String(d.getUTCDate()).padStart(2, "0"), mm = String(d.getUTCMonth() + 1).padStart(2, "0");
  return `Año ${y}/Semana ${String(w).padStart(2, "0")} · ${dd}-${mm}-${d.getUTCFullYear()}`;
}

// ------------------------------------------------------------------ BBCH
export function codeStr(code) {         // 7 -> «07», 891 -> «89-1»
  if (code === null || code === undefined) return "—";
  code = Number(code);
  return code >= 100 ? `${Math.floor(code / 10)}-${code % 10}` : String(code).padStart(2, "0");
}
export function macroOf(code) {
  if (code === null || code === undefined) return null;
  code = Number(code);
  return code >= 100 ? Math.floor(code / 100) : Math.floor(code / 10);
}

// ------------------------------------------------------------------ variedades
export function isUnit(v) {              // = phenology.is_unit (la T0 sí es una parcela)
  return !!((v.cultivar || "").trim() && (v.sector || v.irrigation) && (v.treatment == null || v.treatment < 0) && !v.pheno_unit);
}
// ¿Parcela TxRy de un ensayo (también T0)? (= Database.is_parcel; no los puntos de fenología)
export function isParcel(v) {
  return v != null && v.treatment != null && Number(v.treatment) >= 0 && !v.pheno_unit;
}
export function unitMain(v) {
  if (!isUnit(v)) return v.name || "";
  return [v.cultivar.trim(), v.plant_year].filter(Boolean).join(" · ");
}
// En los informes: SIEMPRE variedad, equipo y sector (= phenology.unit_report_name).
export function unitReportName(v) {
  if (!isUnit(v)) return v.name || "";
  const parts = [[v.cultivar.trim(), v.plant_year].filter(Boolean).join(" ")];
  if (v.irrigation) parts.push(`Equipo ${v.irrigation}`);
  if (v.sector) parts.push(`Sector ${v.sector}`);
  return parts.filter(Boolean).join(" · ");
}
export function unitPlace(v) {
  if (!isUnit(v)) return "";
  const parts = [];
  if (v.irrigation) parts.push(`Equipo de riego ${v.irrigation}`);
  if (v.sector) parts.push((parts.length ? "sector" : "Sector") + ` ${v.sector}`);
  return parts.join(" · ");
}

function clean(t) {
  return (t || "").normalize("NFKD").replace(/[̀-ͯ]/g, "").replace(/[^A-Za-z0-9]/g, "");
}
export function varietyTag(name, code) {   // = phenology.variety_tag
  let tag = clean(code);
  if (!tag) {
    const digits = (name || "").match(/\d+/g) || [];
    const letters = clean(name);
    tag = digits.length && letters ? letters.slice(0, 1) + digits[0] : letters.slice(0, 3);
  }
  if (/^[A-Za-z]+$/.test(tag) && tag.length >= 3) tag = tag[0].toUpperCase() + tag.slice(1).toLowerCase();
  return tag || "Var";
}
export function locationTag(v) {
  return (v.sector ? `S${v.sector}` : "") + (v.irrigation ? `ER${v.irrigation}` : "");
}
const KIND_LETTER = { canopy: "G", detail: "D", attachment: "A" };
export function photoBasename(v, weekStart, kind, seq = 1, trial = "") {   // = phenology.photo_basename
  let date = weekStart.slice(0, 10).replaceAll("-", "");
  if (trial) date = `${date}-${trial}`;
  const base = `${date}-${varietyTag(v.cultivar || v.name || "", v.code)}${locationTag(v)}${KIND_LETTER[kind] || "X"}`;
  return seq <= 1 ? base : `${base}-${seq}`;
}

// ------------------------------------------------------------------ paquetes
// Estado de un ensayo: {tabla: Map(uid -> {ts, deleted, data})}; gana el cambio más reciente.
export function emptyState() {
  return { tables: {}, settings: {}, seen: new Set() };
}
export function applyBundle(state, name, bundle) {
  if (state.seen.has(name)) return 0;
  state.seen.add(name);
  let n = 0;
  for (const ch of bundle.changes || []) {
    const t = (state.tables[ch.entity] ||= new Map());
    const cur = t.get(ch.uid);
    if (cur && cur.ts > ch.ts) continue;
    t.set(ch.uid, { ts: ch.ts, deleted: !!ch.deleted, data: ch.data || (cur && cur.data) || {} });
    n++;
  }
  Object.assign(state.settings, bundle.settings || {});
  return n;
}
export function rows(state, entity) {
  const out = [];
  for (const [uid, r] of state.tables[entity] || []) if (!r.deleted) out.push({ uid, ...r.data });
  return out;
}

export function nowTs() {                 // mismo formato que SQLite: sin la «Z»
  return new Date().toISOString().replace("Z", "");
}
export function newUid() {
  const a = new Uint8Array(16);
  crypto.getRandomValues(a);
  return Array.from(a, (b) => b.toString(16).padStart(2, "0")).join("");
}

// Variedades, sectores o parcelas (= Database.list_varieties: sin los puntos de la
// fenología unificada, que son solo para la fenología).
export function varieties(state) {
  return rows(state, "varieties").filter((v) => v.active !== 0 && !v.pheno_unit)
    .sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0) || (a.name || "").localeCompare(b.name || "", "es"));
}

// ------------------------------------------------------------------ fenología unificada
// (= Database.unified_pheno / pheno_config / pheno_units / sync_pheno_units) La fenología de
// un ensayo de tratamientos se registra en PUNTOS propios: uno para todo el ensayo, varios
// comunes («Caña gruesa», «Caña media»…) o esos mismos en cada tratamiento. Las parcelas
// T×R siguen para las mediciones.
export const UNIT_NAME = "Fenología del ensayo";
export function isTrial(state) {
  return Number(setting(state, "trial_treatments", 0)) > 0 || rows(state, "varieties").some(isParcel);
}
export function unified(state) {
  return isTrial(state) && !!setting(state, "trial_unified", false);
}
export function phenoConfig(state) {
  const scope = setting(state, "trial_unit_scope", "trial");
  let names = setting(state, "trial_unit_names", null);
  names = (Array.isArray(names) ? names : [""]).map((n) => String(n ?? "").trim());
  const sc = scope === "treatment" ? "treatment" : "trial";
  // Puntos de CADA tratamiento (= Database.pheno_config): p. ej. 3 en T1, 0 en T2, 3 en T3.
  const raw = setting(state, "trial_unit_counts", null);
  const counts = {};
  if (sc === "treatment" && raw && typeof raw === "object") {
    for (const [k, v] of Object.entries(raw)) {
      const t = parseInt(k, 10), n = parseInt(v, 10);
      if (Number.isFinite(t) && Number.isFinite(n)) counts[t] = Math.max(0, Math.min(n, MAX_REPS));
    }
  }
  return { scope: sc, names: names.length ? names : [""], counts };
}
export function unitCounts(state, cfg = phenoConfig(state)) {    // = Database.unit_counts
  return Object.fromEntries(trialNums(state).map((t) => [t, cfg.counts?.[t] ?? cfg.names.length]));
}
export function trialNums(state) {       // [0 … n-1] con T0, si no [1 … n] (= Database.trial_nums)
  const nt = Number(setting(state, "trial_treatments", 0)) || 0;
  const first = setting(state, "trial_t0", false) ? 0 : 1;
  return Array.from({ length: nt }, (_, i) => first + i);
}
export function phenoUnitName(scope, names, t, i) {   // = Database._unit_name
  const label = (i <= names.length ? names[i - 1] : "") || (names.length > 1 ? `Punto ${i}` : "");
  if (scope === "trial") return label ? `Ensayo · ${label}` : UNIT_NAME;
  return label ? `T${t} · ${label}` : `T${t} · Fenología`;
}
// Lo que se registra en el muestreo y muestran la matriz y la ficha: los puntos de la
// fenología unificada o cada variedad/sector/parcela.
export function phenoPick(state) {                 // = Database.pheno_pick
  if (unified(state)) return {};
  const raw = setting(state, "pheno_pick", null);
  if (!raw || typeof raw !== "object") return {};
  const have = new Set(rows(state, "varieties").filter((v) => v.active !== 0 && !v.pheno_unit).map((v) => v.uid));
  return Object.fromEntries(Object.entries(raw).filter(([k]) => have.has(k)).map(([k, v]) => [k, String(v ?? "").trim()]));
}
export function phenoUnits(state) {
  if (!unified(state)) {
    const pick = phenoPick(state);
    const vs = varieties(state);
    return Object.keys(pick).length ? vs.filter((v) => v.uid in pick) : vs;
  }
  return rows(state, "varieties").filter((v) => v.active !== 0 && v.pheno_unit)
    .sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0) || (a.name || "").localeCompare(b.name || "", "es"));
}
export function unitLabels(state) {
  const raw = setting(state, "trial_unit_labels", null);
  const out = {};
  if (raw && typeof raw === "object") for (const [k, v] of Object.entries(raw)) if (String(v ?? "").trim()) out[k] = String(v).trim();
  return out;
}
export function unitAutoName(state, v) {          // = Database.unit_auto_name
  const cfg = phenoConfig(state);
  let names = cfg.names;
  if (cfg.scope === "treatment") {
    const top = Math.max(0, ...Object.values(unitCounts(state, cfg)));
    names = [...names, ...Array(Math.max(0, top - names.length)).fill("")];
  }
  return phenoUnitName(cfg.scope, names, cfg.scope === "trial" ? null : v.treatment, Number(v.rep || 1));
}
// Nombre propio de un punto (vacío = el automático) = Database.rename_pheno_unit.
export function unitRenameChanges(state, v, name) {
  if (!v || !v.pheno_unit) throw new Error("Solo se renombran aquí los puntos de la fenología unificada.");
  name = String(name || "").split(/\s+/).filter(Boolean).join(" ").slice(0, 80);
  if (name && rows(state, "varieties").some((x) => x.uid !== v.uid && sameName(x.name, name))) throw new Error(`Ya hay un registro llamado «${name}».`);
  const labels = { ...unitLabels(state) };
  const key = `${v.treatment == null ? "" : Number(v.treatment)}|${Number(v.rep || 1)}`;
  if (name && name !== unitAutoName(state, v)) labels[key] = name; else delete labels[key];
  const settings = { trial_unit_labels: JSON.stringify(labels) };
  const tmp = { ...state, settings: { ...state.settings, ...settings } };
  const cfg = phenoConfig(state);
  const r = phenoUnitChanges(tmp, true, cfg.scope, cfg.names, cfg.scope === "treatment" ? unitCounts(state, cfg) : null);
  return { changes: r.changes, settings: { ...r.settings, ...settings } };
}
// Activa (o quita) la fenología unificada y crea, renombra o archiva sus puntos (nada se
// borra). Devuelve {changes, settings}.
export function phenoUnitChanges(state, on, scope = "trial", names = [""], counts = null) {
  const ts = nowTs();
  names = (names || []).map((n) => String(n ?? "").trim()).slice(0, MAX_REPS);
  if (!names.length) names = [""];
  scope = scope === "treatment" ? "treatment" : "trial";
  const settings = { trial_unified: JSON.stringify(!!on), trial_unit_scope: JSON.stringify(scope),
    trial_unit_names: JSON.stringify(names) };
  if (counts) {     // {tratamiento: puntos}; 0 = ese tratamiento sin fenología
    const c = {};
    for (const [t, n] of Object.entries(counts)) c[String(parseInt(t, 10))] = Math.max(0, Math.min(parseInt(n, 10) || 0, MAX_REPS));
    settings.trial_unit_counts = JSON.stringify(c);
  }
  const want = new Map();
  if (on) {
    if (scope === "trial") {
      for (let i = 1; i <= names.length; i++) want.set(`null|${i}`, [null, i, phenoUnitName(scope, names, null, i)]);
    } else {
      const cfg = { names, counts: counts ?? phenoConfig(state).counts };
      const per = unitCounts(state, { ...cfg, counts: Object.fromEntries(Object.entries(cfg.counts || {}).map(([k, v]) => [parseInt(k, 10), Number(v)])) });
      const top = Math.max(0, ...Object.values(per));
      const nm = [...names, ...Array(Math.max(0, top - names.length)).fill("")];   // más puntos que nombres: «Punto n»
      for (const [t0, n] of Object.entries(per)) {
        const t = Number(t0);
        for (let i = 1; i <= n; i++) want.set(`${t}|${i}`, [t, i, phenoUnitName(scope, nm, t, i)]);
      }
    }
  }
  // Nombres propios de los puntos (mantener presionado en el muestreo) = Database.unit_labels.
  const own = unitLabels(state);
  for (const [key, [t, i]] of want) {
    const label = own[`${t === null ? "" : t}|${i}`];
    if (label) want.set(key, [t, i, label]);
  }
  const all = rows(state, "varieties");
  const have = new Map(all.filter((v) => v.pheno_unit).map((v) => [`${v.treatment ?? null}|${v.rep}`, v]));
  const changes = [];
  for (const [key, [t, i, name0]] of want) {
    const sort = (t === null ? -100 : t * 100 - 50) + i;
    const cur = have.get(key) || all.find((v) => v.pheno_unit && sameName(v.name, name0));
    let name = name0;
    if (!cur && all.some((v) => !v.pheno_unit && sameName(v.name, name0))) name = `${name0} (fenología)`;
    const base = cur ? (({ uid: _u, ...o }) => o)(cur)
      : { code: "ENS", notes: "", sector: null, irrigation: null, cultivar: null, plant_year: null, created_at: ts };
    const data = { ...base, name, treatment: t, rep: i, active: 1, sort_order: sort, pheno_unit: 1, updated_at: ts };
    if (cur && cur.name === data.name && cur.active !== 0 && cur.treatment === data.treatment && Number(cur.rep) === i
      && Number(cur.sort_order) === sort) continue;
    changes.push({ entity: "varieties", uid: cur?.uid || newUid(), ts, deleted: 0, data });
  }
  for (const [key, v] of have) {
    if (!want.has(key) && v.active !== 0) {
      const { uid, ...o } = v;
      changes.push({ entity: "varieties", uid, ts, deleted: 0, data: { ...o, active: 0, updated_at: ts } });
    }
  }
  return { changes, settings };
}
// ------------------------------------------------------------------ muestreo extra
// Segundo muestreo de una semana (= Database.add_extra_week): «Semana 42.5». Se identifica
// por su fecha (un día de la semana después del lunes) y su n.º interno termina en ,5.
const EXTRA = new Set();
export function setExtras(state) {        // se llama al cambiar los datos (render)
  EXTRA.clear();
  for (const w of rows(state, "sampling_weeks")) if (Number(w.week_number) % 1) EXTRA.add(w.start_date || w.uid);
}
export function isExtra(start) { return EXTRA.has(start); }
export function weekShort(start) {         // «S42» · «S42.5» (encabezados y ejes)
  return `S${isoWeek(parseDate(start))[0]}${EXTRA.has(start) ? ".5" : ""}`;
}
export function extraOf(monday) {        // el muestreo extra de la semana (o null)
  const end = iso(addDays(parseDate(monday), 6));
  return [...EXTRA].find((s) => s > monday && s <= end) || null;
}
export function regularOf(start) { return EXTRA.has(start) ? iso(mondayOf(parseDate(start))) : start; }
export function nextWeek(start, dir) {   // 42 → 42.5 → 43 y al revés (= Database.next_week)
  const mon = regularOf(start);
  if (dir > 0) {
    if (!EXTRA.has(start) && extraOf(mon)) return extraOf(mon);
    return iso(addDays(parseDate(mon), 7));
  }
  if (EXTRA.has(start)) return mon;
  const prev = iso(addDays(parseDate(mon), -7));
  return extraOf(prev) || prev;
}
export function extraWeekChange(monday, day) {
  const [w] = isoWeek(parseDate(monday));
  const d = parseDate(day);
  return [{ entity: "sampling_weeks", uid: day, ts: nowTs(), deleted: 0,
    data: { season: seasonOf(parseDate(monday)), week_number: w + .5, start_date: day,
      label: `Muestreo extra del ${d.getUTCDate()} de ${MESES[d.getUTCMonth()]}`, skipped: 0 } }];
}

export function observationFor(state, varietyUid, weekStart) {
  return rows(state, "observations").find((o) => o.variety_id === varietyUid && o.week_id === weekStart) || null;
}
export function photosFor(state, obsUid) {
  return rows(state, "photos").filter((p) => p.observation_id === obsUid)
    .sort((a, b) => (b.is_primary || 0) - (a.is_primary || 0) || (a.captured_at || "").localeCompare(b.captured_at || ""));
}
export function weekStarts(state) {
  return new Set(rows(state, "sampling_weeks").map((w) => w.start_date || w.uid));
}

// Cambios para guardar un registro (estado BBCH / notas) de una variedad en una semana.
export function observationChanges(state, varietyUid, weekStart, fields, bbchLabel) {
  const ts = nowTs();
  const changes = [];
  if (!weekStarts(state).has(weekStart)) {
    const season = seasonOf(parseDate(weekStart));
    changes.push({ entity: "sampling_weeks", uid: weekStart, ts, deleted: 0,
      data: { season, week_number: 0, start_date: weekStart, label: weekLabel(weekStart), skipped: 0 } });
  }
  const cur = observationFor(state, varietyUid, weekStart);
  const uid = cur ? cur.uid : newUid();
  const base = cur ? { ...cur } : { variety_id: varietyUid, week_id: weekStart, bbch_code: null, bbch_label: "",
    ai_code: null, ai_confidence: null, ai_detail: "", ai_accepted: null, notes: "", observed_at: null,
    latitude: null, longitude: null, gps_accuracy: null, gps_source: null, created_at: ts };
  delete base.uid;
  const data = { ...base, ...fields, updated_at: ts };
  if ("bbch_code" in fields) {
    data.bbch_label = fields.bbch_code === null ? "" : bbchLabel || "";
    data.observed_at = ts;
  }
  changes.push({ entity: "observations", uid, ts, deleted: 0, data });
  return { uid, changes };
}

export function photoChange(state, obsUid, kind, relPath) {
  const has = photosFor(state, obsUid).some((p) => p.kind === kind && p.is_primary);
  const ts = nowTs();
  return { entity: "photos", uid: newUid(), ts, deleted: 0,
    data: { observation_id: obsUid, kind, path: relPath, source: "web", captured_at: ts, is_primary: has ? 0 : 1 } };
}

// ------------------------------------------------------------------ primocaña (opcional)
// Brotes del año desde BBCH 30, en tablas propias (primo_obs / primo_photos = database.py). No
// cuenta para el avance de la semana: la floricaña (observations) es la obligatoria.
export const PRIMO_MIN = 30;
export function primoFor(state, varietyUid, weekStart) {
  return rows(state, "primo_obs").find((o) => o.variety_id === varietyUid && o.week_id === weekStart) || null;
}
export function primoPhotos(state, primoUid) {
  return rows(state, "primo_photos").filter((p) => p.primo_id === primoUid)
    .sort((a, b) => (b.is_primary || 0) - (a.is_primary || 0) || (a.captured_at || "").localeCompare(b.captured_at || ""));
}
export function primoLengths(p) {                      // = Database.primo_lengths
  try { return (JSON.parse(p?.lengths || "[]") || []).filter((x) => x != null).map(Number); } catch { return []; }
}
export function parseLengths(text) {                   // = Database.parse_lengths («120, 135 98,5»)
  const t = String(text || "").replace(/[;\n]/g, " ").replace(/,\s+/g, " ");
  const out = [];
  for (let tok of t.split(/\s+/)) {
    tok = tok.replace(/^,+|,+$/g, "").replace(",", ".");
    if (!tok) continue;
    const v = Number(tok);
    if (!Number.isFinite(v)) throw new Error("Solo números (cm), separados por espacio.");
    if (!(v > 0 && v < 2000)) throw new Error(`Largo fuera de rango: ${tok} cm`);
    out.push(v);
  }
  return out;
}
export function lengthStats(vals) {
  if (!vals.length) return null;
  return { n: vals.length, mean: vals.reduce((a, b) => a + b, 0) / vals.length, max: Math.max(...vals), min: Math.min(...vals) };
}
// Largo máximo de la temporada de esa variedad/parcela (= Database.primo_max_lengths).
export function primoSeasonMax(state, varietyUid, season) {
  let best = null;
  for (const p of rows(state, "primo_obs")) {
    if (p.variety_id !== varietyUid || seasonOf(parseDate(p.week_id)) !== season) continue;
    for (const v of primoLengths(p)) best = best === null ? v : Math.max(best, v);
  }
  return best;
}
export function primoChanges(state, varietyUid, weekStart, fields) {
  const ts = nowTs();
  const changes = [];
  if (!weekStarts(state).has(weekStart)) {
    changes.push({ entity: "sampling_weeks", uid: weekStart, ts, deleted: 0,
      data: { season: seasonOf(parseDate(weekStart)), week_number: 0, start_date: weekStart, label: weekLabel(weekStart), skipped: 0 } });
  }
  const cur = primoFor(state, varietyUid, weekStart);
  const uid = cur ? cur.uid : newUid();
  const base = cur ? { ...cur } : { variety_id: varietyUid, week_id: weekStart, bbch_code: null, bbch_label: "",
    ai_code: null, ai_confidence: null, ai_detail: "", notes: "", lengths: "", created_at: ts };
  delete base.uid;
  changes.push({ entity: "primo_obs", uid, ts, deleted: 0, data: { ...base, ...fields, updated_at: ts } });
  return { uid, changes };
}
export function primoDeleteChanges(state, primoUid) {
  const ts = nowTs();
  return [...primoPhotos(state, primoUid).map((p) => ({ entity: "primo_photos", uid: p.uid, ts, deleted: 1 })),
    { entity: "primo_obs", uid: primoUid, ts, deleted: 1 }];
}
export function primoPhotoChange(state, primoUid, kind, relPath) {
  const has = primoPhotos(state, primoUid).some((p) => p.kind === kind && p.is_primary);
  const ts = nowTs();
  return { entity: "primo_photos", uid: newUid(), ts, deleted: 0,
    data: { primo_id: primoUid, kind, path: relPath, source: "web", captured_at: ts, is_primary: has ? 0 : 1 } };
}

// Foto principal de su tipo en el registro (= Database.set_primary).
export function photoPrimaryChanges(state, photoUid) {
  const all = rows(state, "photos");
  const p = all.find((x) => x.uid === photoUid);
  if (!p) return [];
  const ts = nowTs();
  return all.filter((x) => x.observation_id === p.observation_id && x.kind === p.kind
    && (x.uid === photoUid ? !x.is_primary : x.is_primary))
    .map(({ uid, ...data }) => ({ entity: "photos", uid, ts, deleted: 0, data: { ...data, is_primary: uid === photoUid ? 1 : 0 } }));
}

// Coordenadas GPS guardadas por la cámara en un JPEG (EXIF), como geo.exif_gps. null si no hay.
export function exifGps(buf) {
  const v = new DataView(buf instanceof ArrayBuffer ? buf : buf.buffer);
  if (v.byteLength < 4 || v.getUint16(0) !== 0xffd8) return null;
  let off = 2;
  while (off + 4 < v.byteLength) {
    const marker = v.getUint16(off), len = v.getUint16(off + 2);
    if (marker === 0xffe1 && v.getUint32(off + 4) === 0x45786966) return tiffGps(v, off + 10);
    if ((marker & 0xff00) !== 0xff00 || marker === 0xffda) return null;
    off += 2 + len;
  }
  return null;
}
function tiffGps(v, t) {
  try {
    const le = v.getUint16(t) === 0x4949;
    const u16 = (o) => v.getUint16(t + o, le), u32 = (o) => v.getUint32(t + o, le);
    const entries = (ifd) => { const n = u16(ifd); return Array.from({ length: n }, (_, i) => ifd + 2 + i * 12); };
    const gpsPtr = entries(u32(4)).find((e) => u16(e) === 0x8825);
    if (gpsPtr === undefined) return null;
    const tags = {};
    for (const e of entries(u32(gpsPtr + 8))) tags[u16(e)] = e;
    const ref = (tag) => tags[tag] === undefined ? "" : String.fromCharCode(v.getUint8(t + tags[tag] + 8));
    const deg = (tag) => {
      if (tags[tag] === undefined) return null;
      const o = u32(tags[tag] + 8);
      const r = (i) => { const d = u32(o + i * 8 + 4); return d ? u32(o + i * 8) / d : 0; };
      return r(0) + r(1) / 60 + r(2) / 3600;
    };
    let lat = deg(2), lon = deg(4);
    if (lat === null || lon === null) return null;
    if (ref(1).toUpperCase() === "S") lat = -lat;
    if (ref(3).toUpperCase() === "W") lon = -lon;
    if (Math.abs(lat) < 1e-9 && Math.abs(lon) < 1e-9) return null;
    if (Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
    return [lat, lon];
  } catch { return null; }
}

// Borra fotos (= Database.delete_photo): si se va la principal de un tipo, pasa a principal
// la más reciente que quede de ese tipo. El archivo en Drive no se toca (como en la app).
export function photoDeleteChanges(state, uids) {
  const gone = new Set(uids);
  const all = rows(state, "photos");
  const ts = nowTs();
  const changes = [...gone].map((uid) => ({ entity: "photos", uid, ts, deleted: 1 }));
  const groups = new Set(all.filter((p) => gone.has(p.uid) && p.is_primary).map((p) => `${p.observation_id}|${p.kind}`));
  for (const g of groups) {
    const left = all.filter((p) => `${p.observation_id}|${p.kind}` === g && !gone.has(p.uid));
    if (!left.length || left.some((p) => p.is_primary)) continue;
    const next = left.sort((a, b) => (b.captured_at || "").localeCompare(a.captured_at || ""))[0];
    const { uid, ...data } = next;
    changes.push({ entity: "photos", uid, ts, deleted: 0, data: { ...data, is_primary: 1 } });
  }
  return changes;
}

export function bundle(device, workspace, changes, settings = {}) {
  return { format: 1, device, workspace, created: nowTs(),
    upto: changes.length ? changes[changes.length - 1].ts : null, changes, settings };
}
export function stamp() {                 // nombre del paquete (= sync_drive._stamp)
  return new Date().toISOString().replace(/[-:]/g, "").replace("Z", "").replace(".", "").slice(0, 18);
}

// ------------------------------------------------------------------ análisis (= reporter.py)
export function bbchValue(code) {         // 891 -> 89,1
  if (code === null || code === undefined) return null;
  code = Number(code);
  return code < 100 ? code : Math.floor(code / 10) + (code % 10) / 10;
}
const SEQ_LIGHT = [0xEE, 0xF0, 0xE2], SEQ_DARK = [0x2B, 0x36, 0x14];
export function seqColor(code) {          // [fondo, texto] (= reporter.seq_color)
  if (code === null || code === undefined) return ["transparent", "inherit"];
  const t = Math.max(0, Math.min(1, bbchValue(code) / 99)) ** 0.85;
  const rgb = SEQ_LIGHT.map((a, i) => Math.round(a + (SEQ_DARK[i] - a) * t));
  const lum = (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255;
  return ["#" + rgb.map((x) => x.toString(16).padStart(2, "0")).join(""), lum < 0.5 ? "#ffffff" : "#1f2413"];
}
export const MILESTONES = [[51, "Botón floral"], [61, "Inicio floración"], [65, "50 % de flores"],
  [71, "Cuajado"], [81, "Inicio coloración"], [891, "Inicio cosecha"]];

// Semanas con registros de una temporada (de la primera a la última con datos, sin las
// marcadas «no muestreada»), como la matriz y los informes de la app.
export function hasData(state, obs) {
  return obs.bbch_code !== null && obs.bbch_code !== undefined || !!(obs.notes || "").trim()
    || rows(state, "photos").some((p) => p.observation_id === obs.uid);
}
// Semanas de la temporada que tienen algún registro (estado, notas o fotos), hasta hoy.
export function dataWeeks(state, season) {
  const withData = new Set(rows(state, "observations").filter((o) => hasData(state, o)).map((o) => o.week_id));
  const today = iso(todayUTC());
  return seasonWeeks(state, season).filter((w) => withData.has(w) && w <= today);
}

// ZIP sin compresión (los PDF ya vienen comprimidos): [[nombre, Uint8Array]…] -> Uint8Array.
const CRC_TABLE = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1;
    t[n] = c >>> 0;
  }
  return t;
})();
export function crc32(bytes) {
  let c = 0xFFFFFFFF;
  for (let i = 0; i < bytes.length; i++) c = CRC_TABLE[(c ^ bytes[i]) & 0xFF] ^ (c >>> 8);
  return (c ^ 0xFFFFFFFF) >>> 0;
}
export function zipStore(files, when = new Date()) {
  const enc = new TextEncoder();
  const dosTime = (when.getHours() << 11) | (when.getMinutes() << 5) | (when.getSeconds() >> 1);
  const dosDate = ((when.getFullYear() - 1980) << 9) | ((when.getMonth() + 1) << 5) | when.getDate();
  const parts = [], central = [];
  let offset = 0;
  for (const [name, data] of files) {
    const nb = enc.encode(name), crc = crc32(data);
    const h = new DataView(new ArrayBuffer(30));
    h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(6, 0x0800, true);  // UTF-8
    h.setUint16(8, 0, true); h.setUint16(10, dosTime, true); h.setUint16(12, dosDate, true);
    h.setUint32(14, crc, true); h.setUint32(18, data.length, true); h.setUint32(22, data.length, true);
    h.setUint16(26, nb.length, true); h.setUint16(28, 0, true);
    parts.push(new Uint8Array(h.buffer), nb, data);
    const c = new DataView(new ArrayBuffer(46));
    c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true); c.setUint16(6, 20, true); c.setUint16(8, 0x0800, true);
    c.setUint16(10, 0, true); c.setUint16(12, dosTime, true); c.setUint16(14, dosDate, true);
    c.setUint32(16, crc, true); c.setUint32(20, data.length, true); c.setUint32(24, data.length, true);
    c.setUint16(28, nb.length, true); c.setUint32(42, offset, true);
    central.push(new Uint8Array(c.buffer), nb);
    offset += 30 + nb.length + data.length;
  }
  const size = central.reduce((n, p) => n + p.length, 0);
  const e = new DataView(new ArrayBuffer(22));
  e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true);
  e.setUint32(12, size, true); e.setUint32(16, offset, true);
  const all = [...parts, ...central, new Uint8Array(e.buffer)];
  const out = new Uint8Array(all.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of all) { out.set(p, at); at += p.length; }
  return out;
}

export function seasonWeeks(state, season) {
  const skipped = new Set(rows(state, "sampling_weeks").filter((w) => w.skipped).map((w) => w.start_date || w.uid));
  const withData = new Set(rows(state, "observations").filter((o) => hasData(state, o)).map((o) => o.week_id));
  // Primera semana fija en Ajustes (= report_first_week): desde ahí, sin borrar las anteriores.
  const fixed = setting(state, `first_week:${season}`);
  const starts = [...withData].filter((s) => seasonOf(parseDate(s)) === season && !skipped.has(s)
    && (!fixed || s >= fixed)).sort();
  if (!starts.length) return [];
  const out = [];
  const last = starts[starts.length - 1];
  for (let d = mondayOf(parseDate(fixed && fixed < starts[0] ? fixed : starts[0])); iso(d) <= last; d = addDays(d, 7)) {
    if (!skipped.has(iso(d)) && !EXTRA.has(iso(d))) out.push(iso(d));
  }
  // Muestreos extra (42.5) de la temporada, entre sus semanas.
  for (const x of EXTRA) if (seasonOf(parseDate(x)) === season && !skipped.has(x) && x >= out[0] && x <= iso(addDays(parseDate(last), 6))) out.push(x);
  return out.sort();
}
export function seasons(state) {
  const s = new Set(rows(state, "observations").filter((o) => hasData(state, o)).map((o) => seasonOf(parseDate(o.week_id))));
  s.add(seasonOf(todayUTC()));
  return [...s].sort((a, b) => b - a);
}

// Matriz: filas por variedad con su código BBCH en cada semana + precocidad e hitos.
export function matrix(state, weeks) {
  const vs = phenoUnits(state);
  const obsBy = new Map(rows(state, "observations").map((o) => [`${o.variety_id}|${o.week_id}`, o]));
  const heat = vs.map((v) => ({ variety: v,
    cells: weeks.map((w) => { const o = obsBy.get(`${v.uid}|${w}`); return { week: w, code: o ? o.bbch_code ?? null : null, obs: o || null }; }) }));
  const means = weeks.map((_, i) => {
    const vals = heat.map((r) => r.cells[i].code).filter((c) => c !== null).map(bbchValue);
    return vals.length >= 2 ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
  });
  for (const r of heat) {
    const pts = r.cells.map((c, i) => [i, c.code]).filter(([, c]) => c !== null);
    const deltas = pts.filter(([i]) => means[i] !== null).map(([i, c]) => bbchValue(c) - means[i]);
    r.delta = deltas.length ? Math.round((deltas.reduce((a, b) => a + b, 0) / deltas.length) * 10) / 10 + 0 : null;
    r.last = pts.length ? pts[pts.length - 1][1] : null;
    r.pts = pts;
    r.hits = MILESTONES.map(([code]) => {
      const hit = pts.find(([, c]) => bbchValue(c) >= bbchValue(code));
      return hit ? weeks[hit[0]] : null;
    });
  }
  return heat;
}

// ------------------------------------------------------------------ plano de sectores
const EQUIPO_RAMP = { 1: ["#F2978B", "#7A1414"], 2: ["#F2D266", "#8A5A06"], 3: ["#93C0EC", "#163F78"], 4: ["#A3D88F", "#235A20"] };
const EMPTY = "#E6E8E3";
const hex = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16) / 255);
export function sectorColor(equipo, sector, faded = false) {   // = ui.sector_map.sector_color
  const [lo, hi] = EQUIPO_RAMP[Number(equipo) || 0] || ["#DDDDDD", "#555555"];
  const t = Math.min(1, Math.max(0, ((Number(sector) || 1) - 1) / 9));
  let rgb = hex(lo).map((a, i) => a + (hex(hi)[i] - a) * t);
  if (faded) rgb = rgb.map((x, i) => x * 0.14 + hex(EMPTY)[i] * 0.86);
  const lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2];
  return ["#" + rgb.map((x) => Math.round(x * 255).toString(16).padStart(2, "0")).join(""), lum < 0.55 && !faded];
}
export function equipoDark(equipo) { return (EQUIPO_RAMP[Number(equipo)] || ["#999", "#333"])[1]; }

// ------------------------------------------------------------------ mediciones
export function asNumber(v) {             // = measures_export.as_number: «23,5» -> 23.5
  if (typeof v === "number") return v;
  const t = String(v ?? "").trim();
  if (!/^[+-]?(\d+([.,]\d*)?|[.,]\d+)$/.test(t)) return null;
  return Number(t.replace(",", "."));
}
export function slugify(text) {           // = platform_utils.slugify
  const t = (text || "").normalize("NFKD").replace(/[̀-ͯ]/g, "").replace(/[^\x00-\x7f]/g, "");
  return t.replace(/[^a-zA-Z0-9]+/g, "-").replace(/^-+|-+$/g, "").toLowerCase() || "informe";
}
const parseJson = (v, d) => { if (v && typeof v === "object") return v; try { return JSON.parse(v || ""); } catch { return d; } };
export function measures(state) {
  return rows(state, "measures").map((m) => ({ ...m, columns: parseJson(m.columns, []), options: parseJson(m.options, {}) || {} }))
    .sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0) || (a.created_at || "").localeCompare(b.created_at || ""));
}
export function entriesFor(state, measureUid, weekStart = null) {
  return rows(state, "measure_entries").filter((e) => e.measure_id === measureUid && (!weekStart || e.week_id === weekStart))
    .map((e) => ({ ...e, data: parseJson(e.data, {}) }))
    .sort((a, b) => (a.week_id || "").localeCompare(b.week_id || "") || (a.created_at || "").localeCompare(b.created_at || ""));
}
export function entryFilled(e) {
  return !!e.path || Object.values(e.data || {}).some((v) => String(v ?? "").trim() !== "");
}
// Cambios: alta/edición de un registro de medición, y edición de la medición (columnas).
export function entryChange(e) {
  const ts = nowTs();
  const data = { measure_id: e.measure_id, week_id: e.week_id, variety_id: e.variety_id || null, path: e.path || null,
    caption: (e.caption || "").trim(), data: JSON.stringify(e.data || {}), created_at: e.created_at || ts };
  return { entity: "measure_entries", uid: e.uid || newUid(), ts, deleted: 0, data };
}
export function entryDelete(uid) { return { entity: "measure_entries", uid, ts: nowTs(), deleted: 1 }; }
export function measureChange(m, fields) {
  const ts = nowTs();
  const base = m ? { name: m.name, kind: m.kind, columns: m.columns, options: m.options || {}, sort_order: m.sort_order || 0, created_at: m.created_at || ts }
    : { name: "", kind: "table", columns: ["Columna 1", "Columna 2", "Columna 3"], sort_order: 0, created_at: ts };
  const data = { ...base, ...fields };
  data.columns = JSON.stringify(data.columns || []);
  // Listas desplegables propias: {columna: [opciones]}; "" = descripciones de las fotos.
  data.options = JSON.stringify(parseJson(data.options, {}) || {});
  return { entity: "measures", uid: (m && m.uid) || newUid(), ts, deleted: 0, data };
}
export function weekChange(state, weekStart) {   // la semana, si aún no existe en los paquetes
  if (weekStarts(state).has(weekStart)) return [];
  return [{ entity: "sampling_weeks", uid: weekStart, ts: nowTs(), deleted: 0,
    data: { season: seasonOf(parseDate(weekStart)), week_number: 0, start_date: weekStart, label: weekLabel(weekStart), skipped: 0 } }];
}

// ------------------------------------------------------------------ mapa de fotos
// Registros con fotos y ubicación (= Database.photo_locations): peso = n.º de fotos.
export function photoLocations(state, season, weekStart = null) {
  const skipped = new Set(rows(state, "sampling_weeks").filter((w) => w.skipped).map((w) => w.start_date || w.uid));
  const count = new Map();
  for (const p of rows(state, "photos")) count.set(p.observation_id, (count.get(p.observation_id) || 0) + 1);
  const out = [];
  let missing = 0;
  for (const o of rows(state, "observations")) {
    const n = count.get(o.uid) || 0;
    if (!n || skipped.has(o.week_id) || seasonOf(parseDate(o.week_id)) !== season) continue;
    if (weekStart && o.week_id !== weekStart) continue;
    if (o.latitude == null || o.longitude == null) { missing += n; continue; }
    out.push({ uid: o.uid, lat: Number(o.latitude), lon: Number(o.longitude), weight: n,
      variety_id: o.variety_id, week_id: o.week_id, bbch_code: o.bbch_code });
  }
  return { rows: out, missing };
}

// ------------------------------------------------------------------ semanas
export function weekRow(state, weekStart) {
  return rows(state, "sampling_weeks").find((w) => (w.start_date || w.uid) === weekStart) || null;
}
// «No muestreada» (= Database.set_week_skipped): fuera de los informes, sin borrar datos.
export function weekSkipChanges(state, weekStart, skipped) {
  const w = weekRow(state, weekStart);
  if (!w) return weekChange(state, weekStart).map((c) => ({ ...c, data: { ...c.data, skipped: skipped ? 1 : 0 } }));
  const { uid, ...data } = w;
  return [{ entity: "sampling_weeks", uid, ts: nowTs(), deleted: 0, data: { ...data, skipped: skipped ? 1 : 0 } }];
}
// Vaciar la semana: registros (BBCH/notas), sus fotos y los datos de mediciones de esa semana.
export function weekClearChanges(state, weekStart) {
  const ts = nowTs();
  const obs = rows(state, "observations").filter((o) => o.week_id === weekStart);
  const ids = new Set(obs.map((o) => o.uid));
  const photos = rows(state, "photos").filter((p) => ids.has(p.observation_id));
  const entries = rows(state, "measure_entries").filter((e) => e.week_id === weekStart);
  const del = (entity) => (r) => ({ entity, uid: r.uid, ts, deleted: 1 });
  return { observations: obs.filter((o) => hasData(state, o)).length, photos: photos.length, entries: entries.length,
    changes: [...photos.map(del("photos")), ...entries.map(del("measure_entries")), ...obs.map(del("observations"))] };
}
// Basurero de una medición (= delete_measure_dialog): lo de una semana o la medición completa.
export function measureDeleteChanges(state, measureUid, weekStart = null) {
  const ts = nowTs();
  const changes = rows(state, "measure_entries").filter((e) => e.measure_id === measureUid && (!weekStart || e.week_id === weekStart))
    .map((e) => ({ entity: "measure_entries", uid: e.uid, ts, deleted: 1 }));
  if (!weekStart) changes.push({ entity: "measures", uid: measureUid, ts, deleted: 1 });
  return changes;
}

// ------------------------------------------------------------------ ajustes (variedades, ensayo)
export function setting(state, key, def = null) {     // = Database.get_setting (valor JSON)
  const raw = state.settings[key];
  if (raw === undefined || raw === null) return def;
  try { const v = JSON.parse(raw); return v === null ? def : v; } catch { return raw; }
}
export function allVarieties(state) {                 // con las archivadas
  return rows(state, "varieties")
    .sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0) || (a.name || "").localeCompare(b.name || "", "es"));
}
function sameName(a, b) { return (a || "").trim().toLowerCase() === (b || "").trim().toLowerCase(); }

// Alta o edición de una variedad (= add_variety / update_variety): el nombre no se repite.
export function varietyChange(state, v, fields) {
  const ts = nowTs();
  const data = { name: "", code: "", sector: null, irrigation: null, notes: "", active: 1,
    sort_order: 0, created_at: ts, updated_at: ts, treatment: null, rep: null, cultivar: null, plant_year: null };
  if (v) { const { uid: _u, ...old } = v; Object.assign(data, old); }
  Object.assign(data, fields, { updated_at: ts });
  data.name = (data.name || "").trim();
  if (!data.name) throw new Error("El nombre no puede quedar vacío.");
  const other = allVarieties(state).find((x) => x.uid !== v?.uid && sameName(x.name, data.name));
  if (other && other.active !== 0) throw new Error(`Ya existe «${other.name}».`);
  if (other && !v) return { entity: "varieties", uid: other.uid, ts, deleted: 0, data: { ...other, ...fields, name: other.name, active: 1, updated_at: ts } };
  if (!v) data.sort_order = Math.max(0, ...allVarieties(state).map((x) => Number(x.sort_order) || 0)) + 1;
  return { entity: "varieties", uid: v?.uid || newUid(), ts, deleted: 0, data };
}

export function unitName(sector, irrigation) {        // = phenology.unit_name
  const parts = [];
  if (irrigation) parts.push(`Equipo de riego ${Number(irrigation)}`);
  if (sector) parts.push((parts.length ? "sector" : "Sector") + ` ${Number(sector)}`);
  return parts.join(", ");
}
// Unidad de predio (= Database.save_unit): «Equipo de riego n, sector m» + variedad aparte.
export function unitChange(state, v, { cultivar, code = "", sector = null, irrigation = null, plant_year = null }) {
  cultivar = (cultivar || "").trim();
  sector = sector ? Number(sector) : null; irrigation = irrigation ? Number(irrigation) : null;
  plant_year = plant_year ? Number(plant_year) : null;
  if (!cultivar) throw new Error("Indique la variedad.");
  if (!sector && !irrigation) throw new Error("Elija el sector y/o el equipo de riego.");
  if (plant_year !== null && !(plant_year >= 1950 && plant_year <= 2100)) throw new Error("El año de plantación no es válido.");
  const base = unitName(sector, irrigation);
  const all = allVarieties(state);
  const dup = all.find((x) => x.active !== 0 && x.uid !== v?.uid && (Number(x.sector) || 0) === (sector || 0)
    && (Number(x.irrigation) || 0) === (irrigation || 0) && sameName(x.cultivar, cultivar) && (Number(x.plant_year) || 0) === (plant_year || 0));
  if (dup) throw new Error(`Ya existe «${base}» con la variedad ${cultivar}${plant_year ? ` (${plant_year}).` : "."}`);
  const cands = [base, `${base} · ${cultivar}`, ...(plant_year ? [`${base} · ${cultivar} ${plant_year}`] : [])];
  const name = cands.find((c) => { const o = all.find((x) => sameName(x.name, c)); return !o || o.uid === v?.uid || (o.active === 0 && !v); });
  if (!name) throw new Error(`Ya existe «${base}» con la variedad ${cultivar}.`);
  const reuse = !v && all.find((x) => sameName(x.name, name) && x.active === 0);
  return varietyChange(state, v || reuse || null, { name, code: code || "", cultivar, sector, irrigation, plant_year, active: 1 });
}

// Ensayo de tratamientos × repeticiones (= Database.setup_trial): parcelas T1R1…TnRm; las que
// sobran se archivan (sus registros quedan) y reaparecen al volver a aumentar.
export const MAX_TREATMENTS = 30, MAX_REPS = 12;
export function trialSetup(state, nt, nr, t0 = null) {
  nt = Number(nt); nr = Number(nr);
  if (!(nt >= 1 && nt <= MAX_TREATMENTS) || !(nr >= 1 && nr <= MAX_REPS)) {
    throw new Error(`Tratamientos: 1 a ${MAX_TREATMENTS} · repeticiones: 1 a ${MAX_REPS}.`);
  }
  t0 = t0 === null ? !!setting(state, "trial_t0", false) : !!t0;
  const first = t0 ? 0 : 1, last = t0 ? nt - 1 : nt;
  const ts = nowTs();
  const changes = [];
  const out = { added: 0, restored: 0, archived: 0 };
  const all = allVarieties(state).filter((x) => !x.pheno_unit);
  const tre = new Map(rows(state, "treatments").map((t) => [Number(t.num), t]));
  for (let t = first; t <= last; t++) {
    if (!tre.has(t)) changes.push({ entity: "treatments", uid: `T${t}`, ts, deleted: 0, data: { num: t, name: "", description: "", cultivar: null } });
    for (let r = 1; r <= nr; r++) {
      const name = `T${t}R${r}`;
      const cur = all.find((x) => x.treatment != null && Number(x.treatment) === t && Number(x.rep) === r) || all.find((x) => sameName(x.name, name));
      if (!cur) out.added++; else if (cur.active === 0) out.restored++;
      if (cur && cur.active !== 0 && Number(cur.treatment) === t && Number(cur.rep) === r && Number(cur.sort_order) === t * 100 + r) continue;
      const base = cur ? (({ uid: _u, ...o }) => o)(cur) : { name, code: name, sector: null, irrigation: null, notes: "", created_at: ts, cultivar: null, plant_year: null, pheno_unit: 0 };
      changes.push({ entity: "varieties", uid: cur?.uid || newUid(), ts, deleted: 0,
        data: { ...base, treatment: t, rep: r, active: 1, sort_order: t * 100 + r, updated_at: ts } });
    }
  }
  for (const v of all) {
    if (v.active !== 0 && isParcel(v) && (Number(v.treatment) < first || Number(v.treatment) > last || Number(v.rep) > nr)) {
      const { uid, ...o } = v;
      changes.push({ entity: "varieties", uid, ts, deleted: 0, data: { ...o, active: 0, updated_at: ts } });
      out.archived++;
    }
  }
  const settings = { trial_treatments: JSON.stringify(nt), trial_reps: JSON.stringify(nr), trial_t0: JSON.stringify(t0) };
  // Puntos de fenología por tratamiento: siguen a los tratamientos.
  if (unified(state) && phenoConfig(state).scope === "treatment") {
    const tmp = { ...state, settings: { ...state.settings, ...settings } };
    const cfg = phenoConfig(state);
    changes.push(...phenoUnitChanges(tmp, true, cfg.scope, cfg.names, null).changes);
  }
  return { ...out, changes, settings };
}
export function treatmentChange(state, num, { name = "", description = "", cultivar = null }) {
  return { entity: "treatments", uid: `T${num}`, ts: nowTs(), deleted: 0,
    data: { num: Number(num), name: (name || "").trim(), description: (description || "").trim(), cultivar: (cultivar || "").trim() || null } };
}
// Primera semana fija de la temporada (null = automática, la primera con datos).
export function firstWeekSettings(season, start) {
  return { [`first_week:${season}`]: JSON.stringify(start || null) };
}

// ------------------------------------------------------------------ tratamientos
export function treatments(state) {
  const vs = varieties(state).filter(isParcel);
  const meta = new Map(rows(state, "treatments").map((t) => [Number(t.num), t]));
  const nums = [...new Set(vs.map((v) => Number(v.treatment)))].sort((a, b) => a - b);
  return nums.map((num) => {
    const t = meta.get(num) || { num, name: "" };
    const name = (t.name || "").trim();
    return { num, name, description: t.description || "", cultivar: t.cultivar || "",
      label: name ? `T${num} · ${name}` : `T${num}`,
      parcels: vs.filter((v) => Number(v.treatment) === num).sort((a, b) => (a.rep || 0) - (b.rep || 0)) };
  });
}
export function numEs(v, digits = 1) {    // = ReportGenerator._num: «23,5», «7»
  if (v === null || v === undefined || v === "") return "—";
  const f = Number(v);
  if (Number.isNaN(f)) return String(v);
  return Number.isInteger(f) ? String(f) : f.toFixed(digits).replace(".", ",");
}

// ------------------------------------------------------------------ cuaderno de campo (= Database.note_*)
// Una página por día (notebook_entries) con sus fotos (notebook_photos, path relativo).
// Si dos equipos crearon el mismo día por separado, se muestran juntas (la app las une por día).
export function noteDays(state) {
  const photos = rows(state, "notebook_photos");
  const byDay = new Map();
  for (const e of rows(state, "notebook_entries")) {
    const d = byDay.get(e.day);
    if (!d) byDay.set(e.day, { ...e, uids: [e.uid] });
    else {
      d.uids.push(e.uid);
      if ((e.updated_at || "") > (d.updated_at || "")) Object.assign(d, { ...e, uid: e.uid, uids: d.uids });
    }
  }
  return [...byDay.values()].map((d) => ({ ...d,
    photos: photos.filter((p) => d.uids.includes(p.entry_id)).sort((a, b) => (a.created_at || "").localeCompare(b.created_at || "")) }))
    .sort((a, b) => b.day.localeCompare(a.day));
}
export function noteFor(state, day) {
  return noteDays(state).find((d) => d.day === day) || null;
}
// Cambio de la página (crear, texto o día). Devuelve {uid, change}.
export function noteChange(state, day, fields = {}) {
  const cur = noteFor(state, day);
  const ts = nowTs();
  const data = cur ? { day: cur.day, text: cur.text || "", ink: cur.ink || "", created_at: cur.created_at || ts }
    : { day, text: "", ink: "", created_at: ts };
  const uid = cur ? cur.uid : newUid();
  return { uid, change: { entity: "notebook_entries", uid, ts, deleted: 0, data: { ...data, ...fields, updated_at: ts } } };
}
// Hojas del día (= Database.note_pages): la 1 en text/ink; las demás, JSON en «pages».
export function notePages(entry) {
  let extra = [];
  try { extra = JSON.parse(entry?.pages || "[]"); } catch { extra = []; }
  if (!Array.isArray(extra)) extra = [];
  return [{ text: entry?.text || "", ink: entry?.ink || "" },
    ...extra.filter((p) => p && typeof p === "object").map((p) => ({ text: p.text || "", ink: p.ink || "" }))];
}
// Campos a guardar para la hoja `index` (= Database.save_note_page).
export function notePageFields(entry, index, text, ink) {
  if (index === 0) return { text, ink };
  const pages = notePages(entry).slice(1);
  while (pages.length < index) pages.push({ text: "", ink: "" });
  pages[index - 1] = { text, ink };
  return { pages: JSON.stringify(pages) };
}
// Quitar la hoja `index` (= Database.delete_note_page): campos de la página y cambios de fotos.
export function noteDeletePage(entry, index) {
  const pages = notePages(entry);
  pages.splice(index, 1);
  const [first, ...rest] = pages;
  const ts = nowTs();
  const photos = [];
  for (const p of entry.photos || []) {
    const pg = Number(p.page || 0);
    if (pg === index) photos.push({ entity: "notebook_photos", uid: p.uid, ts, deleted: 1 });
    else if (pg > index) photos.push(notePhotoUpdate(p, { page: pg - 1 }));
  }
  return { fields: { text: first.text, ink: first.ink, pages: rest.length ? JSON.stringify(rest) : "" }, photos };
}
// Lugar de una foto pegada en la hoja: {x, y, w, r} en renglones (o null).
export function notePlace(photo) {
  try {
    const pl = JSON.parse(photo?.place || "");
    return pl && typeof pl === "object" && ["x", "y", "w"].every((k) => typeof pl[k] === "number") ? pl : null;
  } catch { return null; }
}
export function noteDeleteChanges(state, day) {
  const cur = noteFor(state, day);
  if (!cur) return [];
  const ts = nowTs();
  return [...cur.photos.map((p) => ({ entity: "notebook_photos", uid: p.uid, ts, deleted: 1 })),
    ...cur.uids.map((uid) => ({ entity: "notebook_entries", uid, ts, deleted: 1 }))];
}
export function notePhotoChange(entryUid, relPath, page = 0, place = null) {
  const ts = nowTs();
  return { entity: "notebook_photos", uid: newUid(), ts, deleted: 0,
    data: { entry_id: entryUid, path: relPath, caption: "", annotated: 0, created_at: ts, page, place: place ? JSON.stringify(place) : "" } };
}
export function notePhotoUpdate(photo, fields) {
  const { uid, ...data } = photo;
  return { entity: "notebook_photos", uid, ts: nowTs(), deleted: 0, data: { ...data, ...fields } };
}
// «…-cuaderno.jpg» -> «…-cuaderno-a1.jpg», «-a2»… (= ui.notebook.annotated_name)
export function annotatedName(name, taken) {
  const m = name.match(/^(.*?)(?:-a(\d+))?(\.\w+)?$/);
  const stem = m[1], ext = m[3] || ".jpg";
  let n = m[2] ? Number(m[2]) + 1 : 1;
  while (taken.has(`${stem}-a${n}${ext}`)) n++;
  return `${stem}-a${n}${ext}`;
}

// ------------------------------------------------------------------ mover datos de semana
// (= Database.move_week_data) Pasa los registros (estado, notas, fotos), las mediciones y las
// adjuntas de la semana `src` a `dst`. En el destino: si la variedad no tiene registro o lo
// tiene vacío, el registro se mueve tal cual; si tiene datos, se juntan (las fotos pasan, el
// estado del destino se conserva y el del registro movido queda en las notas). Las fotos
// cambian la fecha de su nombre (aaaammdd de la semana) solo si `canRename(nombre)`: en la web,
// las que se encontraron en Drive (se renombran y mueven allá antes de enviar los cambios).
export function weekSummary(state, weekStart) {
  const obs = rows(state, "observations").filter((o) => o.week_id === weekStart && hasData(state, o));
  const ids = new Set(obs.map((o) => o.uid));
  return { records: obs.length, photos: rows(state, "photos").filter((p) => ids.has(p.observation_id)).length,
    entries: rows(state, "measure_entries").filter((e) => e.week_id === weekStart).length,
    attachments: rows(state, "variety_attachments").filter((a) => a.week_id === weekStart).length };
}
export function renamedPath(path, src, dst, taken) {
  const b = (path || "").split(/[\\/]/).pop();
  const d1 = src.slice(0, 10).replaceAll("-", ""), d2 = dst.slice(0, 10).replaceAll("-", "");
  if (!b.startsWith(d1)) return null;
  const dir = path.slice(0, path.length - b.length);
  const dot = b.lastIndexOf(".");
  const stem = d2 + b.slice(d1.length, dot > 0 ? dot : undefined), ext = dot > 0 ? b.slice(dot) : "";
  let name = stem + ext;
  for (let k = 2; taken.has(name); k++) name = `${stem.replace(/-\d+$/, "")}-${k}${ext}`;
  taken.add(name);
  return { from: b, to: name, path: dir + name };
}
// (= Database.move_measure_entries) Solo UNA medición (fotos o planilla) de la semana `src` a `dst`.
// Lo que había allá se queda (se suma); las filas VACÍAS de planilla del destino se quitan.
export function measureMoveChanges(state, measureUid, src, dst, canRename = () => true) {
  if (src === dst) throw new Error("Elija otra semana.");
  const ts = nowTs();
  const changes = [...weekChange(state, dst)];
  const renames = [];
  const taken = new Set([...rows(state, "photos"), ...rows(state, "measure_entries"), ...rows(state, "variety_attachments")]
    .map((r) => (r.path || "").split(/[\\/]/).pop()).filter(Boolean));
  const m = rows(state, "measures").find((x) => x.uid === measureUid);
  const vName = new Map(rows(state, "varieties").map((v) => [v.uid, v]));
  const filled = (e) => !!e.path || Object.entries(parseJson(e.data, {})).some(([k, v]) => k !== "Rep." && String(v ?? "").trim());
  for (const e of rows(state, "measure_entries").filter((x) => x.measure_id === measureUid && x.week_id === dst && !filled(x))) {
    changes.push({ entity: "measure_entries", uid: e.uid, ts, deleted: 1 });
  }
  let n = 0;
  for (const e of rows(state, "measure_entries").filter((x) => x.measure_id === measureUid && x.week_id === src && filled(x))) {
    const { uid, ...ed } = e;
    let path = e.path;
    const b = (e.path || "").split(/[\\/]/).pop();
    if (b && canRename(b)) {
      const rn = renamedPath(e.path, src, dst, taken);
      if (rn) { renames.push({ ...rn, kind: "entry", variety: vName.get(e.variety_id), measure: m?.name || "Otras" }); path = rn.path; }
    }
    changes.push({ entity: "measure_entries", uid, ts, deleted: 0, data: { ...ed, week_id: dst, path } });
    n++;
  }
  if (!n) throw new Error("Esta semana no hay nada que mover en esta medición.");
  return { records: 0, merged: 0, photos: 0, entries: n, attachments: 0, changes, renames };
}

export function weekMoveChanges(state, src, dst, canRename = () => true) {
  if (src === dst) throw new Error("Elija otra semana.");
  const ts = nowTs();
  const changes = [...weekChange(state, dst)];
  const renames = [];
  const out = { records: 0, merged: 0, photos: 0, entries: 0, attachments: 0 };
  const taken = new Set([...rows(state, "photos"), ...rows(state, "measure_entries"), ...rows(state, "variety_attachments")]
    .map((r) => (r.path || "").split(/[\\/]/).pop()).filter(Boolean));
  const allPhotos = rows(state, "photos");
  const vName = new Map(rows(state, "varieties").map((v) => [v.uid, v]));
  const movePath = (r, kind, extra = {}) => {
    const base = (r.path || "").split(/[\\/]/).pop();
    if (!base || !canRename(base)) return r.path;
    const rn = renamedPath(r.path, src, dst, taken);
    if (!rn) return r.path;
    renames.push({ ...rn, kind, ...extra });
    return rn.path;
  };
  for (const o of rows(state, "observations").filter((x) => x.week_id === src)) {
    const photos = allPhotos.filter((p) => p.observation_id === o.uid);
    const v = vName.get(o.variety_id);
    const d = observationFor(state, o.variety_id, dst);
    const { uid, ...od } = o;
    if (!d || !hasData(state, d)) {
      if (d) changes.push({ entity: "observations", uid: d.uid, ts, deleted: 1 });
      changes.push({ entity: "observations", uid, ts, deleted: 0, data: { ...od, week_id: dst, updated_at: ts } });
      for (const p of photos) {
        const { uid: pu, ...pd } = p;
        changes.push({ entity: "photos", uid: pu, ts, deleted: 0, data: { ...pd, path: movePath(p, "photo", { variety: v }) } });
        out.photos++;
      }
      if (hasData(state, o)) out.records++;
      continue;
    }
    // Juntar con el registro que ya tiene datos en el destino.
    const dPhotos = allPhotos.filter((p) => p.observation_id === d.uid);
    for (const p of photos) {
      const { uid: pu, ...pd } = p;
      const primary = pd.is_primary && !dPhotos.some((x) => x.kind === pd.kind && x.is_primary) ? 1 : 0;
      if (primary) dPhotos.push({ ...pd, is_primary: 1 });
      changes.push({ entity: "photos", uid: pu, ts, deleted: 0,
        data: { ...pd, observation_id: d.uid, is_primary: primary, path: movePath(p, "photo", { variety: v }) } });
      out.photos++;
    }
    const { uid: du, ...dd } = d;
    const notes = [dd.notes, od.notes].map((n) => (n || "").trim()).filter(Boolean);
    if (od.bbch_code != null && dd.bbch_code != null && Number(od.bbch_code) !== Number(dd.bbch_code)) {
      notes.push(`Estado del registro movido: BBCH ${codeStr(od.bbch_code)}`);
    }
    const data = { ...dd, notes: notes.join(" · "), updated_at: ts };
    if (dd.bbch_code == null && od.bbch_code != null) Object.assign(data, { bbch_code: od.bbch_code, bbch_label: od.bbch_label, observed_at: od.observed_at });
    for (const k of ["latitude", "longitude", "gps_accuracy", "gps_source"]) if (data[k] == null && od[k] != null) data[k] = od[k];
    changes.push({ entity: "observations", uid: du, ts, deleted: 0, data });
    changes.push({ entity: "observations", uid, ts, deleted: 1 });
    out.merged++;
  }
  const measures = new Map(rows(state, "measures").map((m) => [m.uid, m]));
  for (const e of rows(state, "measure_entries").filter((x) => x.week_id === src)) {
    const { uid, ...ed } = e;
    const path = e.path ? movePath(e, "entry", { variety: vName.get(e.variety_id), measure: measures.get(e.measure_id)?.name || "Otras" }) : e.path;
    changes.push({ entity: "measure_entries", uid, ts, deleted: 0, data: { ...ed, week_id: dst, path } });
    out.entries++;
  }
  for (const a of rows(state, "variety_attachments").filter((x) => x.week_id === src)) {
    const { uid, ...ad } = a;
    const path = a.path ? movePath(a, "attachment", { variety: vName.get(a.variety_id) }) : a.path;
    changes.push({ entity: "variety_attachments", uid, ts, deleted: 0, data: { ...ad, week_id: dst, path } });
    out.attachments++;
  }
  return { ...out, changes, renames };
}
