// AeonCrop Web · generador de PDF en segundo plano (Web Worker): Pyodide y el código de
// informes de la app (py.zip) corren aquí, así la página nunca se congela.
let booting = null;

function boot(indexURL) {
  booting ||= (async () => {
    const { loadPyodide } = await import(`${indexURL}pyodide.mjs`);
    const py = await loadPyodide({ indexURL });
    await py.loadPackage(["sqlite3", "jinja2", "pillow"]);
    // Siempre pregunta si hay una versión nueva del generador (si no cambió, el servidor
    // responde «sin cambios» y se usa la copia guardada): así un cambio publicado se ve al tiro.
    const zip = await (await fetch("py.zip", { cache: "no-cache" })).arrayBuffer();
    py.unpackArchive(zip, "zip", { extractDir: "/app" });
    py.runPython("import os, sys; sys.path.insert(0, '/app'); os.environ['FENORUBUS_DATA'] = '/data'; os.makedirs('/data', exist_ok=True)");
    return { py, wr: py.pyimport("webreport") };
  })();
  booting.catch(() => { booting = null; });
  return booting;
}

const waiting = new Map();                // id -> resolve (fotos pedidas a la página)

self.onmessage = async ({ data: m }) => {
  if (m.op === "photos") { waiting.get(m.id)?.(m.photos); waiting.delete(m.id); return; }
  const say = (progress) => self.postMessage({ id: m.id, progress });
  try {
    if (m.op === "warm") { await boot(m.indexURL); self.postMessage({ id: m.id, done: true }); return; }
    if (m.op === "py") {          // consultas cortas (temperaturas del predio): devuelven texto JSON
      say("Cargando el lector de datos (la primera vez tarda un poco)…");
      const { py, wr } = await boot(m.indexURL);
      wr.use_crop(m.crop || "PhenoRubus");
      for (const x of m.extra || []) wr.load(x.ws.code, JSON.stringify(x.ws), JSON.stringify(x.bundles));
      let out;
      if (m.fn === "design_svg") out = py.pyimport("trial_design").svg_json(m.args[0], m.args[1] || "{}");
      else if (m.fn === "plants_design") out = py.pyimport("field_link").design_json(m.args[0]);
      else if (m.fn === "design_footprint") out = py.pyimport("trial_design").footprint_json(m.args[0]);
      else if (m.fn === "design_pdf") out = JSON.stringify(py.pyimport("trial_design").pdf_b64(m.args[0]));
      else if (m.fn === "weather_info") out = wr.weather_info(m.args[0], m.args[1], m.args[2] || "");
      else if (m.fn === "parse_weather") {
        let path = "";
        if (m.file) { path = `/tmp/${m.file.name}`; py.FS.writeFile(path, new Uint8Array(m.file.buf)); }
        out = wr.parse_weather(path, m.text || "");
      } else throw new Error(`función desconocida: ${m.fn}`);
      self.postMessage({ id: m.id, json: String(out) });
      return;
    }
    say("Cargando el generador de informes (la primera vez tarda un poco)…");
    const { py, wr } = await boot(m.indexURL);
    say("Preparando los datos…");
    wr.use_crop(m.crop || "PhenoRubus");
    wr.load(m.ws.code, JSON.stringify(m.ws), JSON.stringify(m.bundles));
    for (const x of m.extra || []) wr.load(x.ws.code, JSON.stringify(x.ws), JSON.stringify(x.bundles));   // el predio (temperaturas)
    if (m.labels) wr.set_labels(JSON.stringify(m.labels));      // cajas de IA+: conteos en el Excel
    const paths = ["treatments", "excel", "degree_days"].includes(m.kind) ? [] : JSON.parse(wr.photos(m.ws.code, m.kind, m.arg, m.season, m.cfg ? JSON.stringify(m.cfg) : ""));
    const need = [...new Set(paths)].filter((p) => !py.FS.analyzePath(`/data/${p}`).exists);
    if (need.length) {
      const photos = await new Promise((res) => { waiting.set(m.id, res); self.postMessage({ id: m.id, need }); });
      for (const [rel, buf] of photos) {
        const file = `/data/${rel}`;
        py.FS.mkdirTree(file.slice(0, file.lastIndexOf("/")));
        py.FS.writeFile(file, new Uint8Array(buf));
      }
    }
    say(m.kind === "excel" ? "Generando la planilla Excel…" : "Generando el PDF…");
    const path = wr.report(m.ws.code, m.kind, m.arg, m.season, !!m.plain, m.cfg ? JSON.stringify(m.cfg) : "");
    const bytes = py.FS.readFile(path);
    py.FS.unlink(path);
    self.postMessage({ id: m.id, name: path.split("/").pop(), pdf: bytes.buffer }, [bytes.buffer]);
  } catch (e) {
    // Error de Python: la última línea dice qué pasó; se agrega dónde (archivo y línea) para poder arreglarlo.
    const lines = String(e.message || e).split("\n").filter(Boolean);
    const where = lines.filter((l) => /File "\/app\//.test(l)).pop()?.replace(/.*\/app\//, "").replace(/", line /, ":").replace(/, in .*/, "") || "";
    self.postMessage({ id: m.id, error: lines.pop() + (where ? ` (${where})` : "") });
  }
};
