// Línea de tiempo de la web: por variedad (o comparando dos) la curva del estado BBCH en la
// temporada con las fotos de cada semana, y «Fotos»: solo las fotos de una variedad, grandes y
// sin marco, una tras otra, con el número del estado BBCH.
//   init({ S, C, photoUrl }) una vez; render(box) cada vez que se abre la pestaña.
let X = null;
const T = { mode: "line", a: null, b: "", kind: "canopy", week: null, i: 0, season: null, play: null, all: false };
const COL_A = "#A8184A", COL_B = "#2E86C1";
// «Todas»: una línea por variedad (o tratamiento) en el mismo gráfico, cada una con su color.
const PAL = ["#A8184A", "#2E86C1", "#2E9E5B", "#E08A1E", "#7B4FC7", "#C0392B", "#16A2A2", "#B5651D",
  "#D14D9E", "#5B6B2E", "#3B4A9E", "#8E9A12", "#6E4B3A", "#E5533D", "#1F7A8C", "#9C27B0"];
const MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const day = (iso) => { const [y, m, d] = iso.split("-").map(Number); return `${d} ${MONTHS[m - 1]}`; };
const num = (v) => (v === null || v === undefined ? "" : String(v).replace(".", ","));

export function init(ctx) { X = ctx; }

// Los registros de una variedad en la temporada: [{week, bbch, photos: [ruta]}] (las fotos del
// tipo elegido, primero la principal).
function series(vid) {
  const { C, S } = X;
  const weeks = new Set(C.seasonWeeks(S.state, T.season));
  const photos = C.rows(S.state, "photos");
  return C.rows(S.state, "observations")
    .filter((o) => o.variety_id === vid && weeks.has(o.week_id) && C.hasData(S.state, o))
    .sort((a, b) => a.week_id.localeCompare(b.week_id))
    .map((o) => ({ week: o.week_id, bbch: C.bbchValue(o.bbch_code),
      photos: photos.filter((p) => p.observation_id === o.uid && p.kind === T.kind)
        .sort((p, q) => (q.is_primary || 0) - (p.is_primary || 0)).map((p) => p.path) }));
}
function vars() {
  const { C, S } = X;
  const withObs = new Set(C.rows(S.state, "observations").map((o) => o.variety_id));
  return C.rows(S.state, "varieties").filter((v) => v.active !== 0 && withObs.has(v.uid))
    .sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0) || (a.name || "").localeCompare(b.name || "", "es"));
}
const vname = (uid) => (X.C.rows(X.S.state, "varieties").find((v) => v.uid === uid) || {}).name || "";

async function img(el, path) {                         // la foto, cuando llega de Drive o la caché
  el.dataset.path = path;
  const url = await X.photoUrl(path);
  if (el.dataset.path !== path) return;
  if (url && el.tagName === "IMG") el.src = url;
  else if (url) el.style.backgroundImage = `url("${url}")`;
  else el.classList.add("nophoto");
}

export function render(box) {
  const { C, S } = X;
  if (T.season === null) T.season = C.seasons(S.state)[0];
  const vs = vars();
  if (!vs.some((v) => v.uid === T.a)) T.a = vs[0]?.uid || null;
  if (T.b && !vs.some((v) => v.uid === T.b)) T.b = "";
  stop();
  const seasons = C.seasons(S.state);
  const opt = (sel, none) => (none ? `<option value="">${none}</option>` : "")
    + vs.map((v) => `<option value="${esc(v.uid)}"${v.uid === sel ? " selected" : ""}>${esc(v.name)}</option>`).join("");
  box.innerHTML = `<div class="tl">
    <div class="tlbar">
      <div class="seg" id="tlmode"><button data-m="line" class="${T.mode === "line" ? "on" : ""}">Línea de tiempo</button><button data-m="photos" class="${T.mode === "photos" ? "on" : ""}">Fotos</button></div>
      <label class="tlsel"><i style="background:${COL_A}"></i><select id="tla">${opt(T.a)}</select></label>
      ${T.mode === "line" && !T.all ? `<label class="tlsel"><i style="background:${COL_B}"></i><select id="tlb">${opt(T.b, "Comparar con…")}</select></label>` : ""}
      ${T.mode === "line" ? `<button id="tlall" class="tlallbtn${T.all ? " on" : ""}" title="Todas las curvas en el mismo gráfico">${T.all ? "✓ " : ""}Todas a la vez</button>` : ""}
      <div class="seg" id="tlkind"><button data-k="canopy" class="${T.kind === "canopy" ? "on" : ""}">Canopia</button><button data-k="detail" class="${T.kind === "detail" ? "on" : ""}">Detalle</button></div>
      ${seasons.length > 1 ? `<select id="tlseason" class="tlseason">${seasons.map((s) => `<option${s === T.season ? " selected" : ""}>${s}</option>`).join("")}</select>` : ""}
    </div>
    <div id="tlbody"></div></div>`;
  box.querySelectorAll("#tlmode [data-m]").forEach((b) => (b.onclick = () => { T.mode = b.dataset.m; render(box); }));
  box.querySelectorAll("#tlkind [data-k]").forEach((b) => (b.onclick = () => { T.kind = b.dataset.k; render(box); }));
  box.querySelector("#tla").onchange = (e) => { T.a = e.target.value; T.i = 0; render(box); };
  if (box.querySelector("#tlall")) box.querySelector("#tlall").onclick = () => { T.all = !T.all; render(box); };
  if (box.querySelector("#tlb")) box.querySelector("#tlb").onchange = (e) => { T.b = e.target.value; render(box); };
  if (box.querySelector("#tlseason")) box.querySelector("#tlseason").onchange = (e) => { T.season = +e.target.value; T.week = null; render(box); };
  const body = box.querySelector("#tlbody");
  if (!T.a) { body.innerHTML = `<p class="muted">Todavía no hay registros con fotos en este ensayo.</p>`; return; }
  if (T.mode === "line") line(body); else photos(body);
}

// ------------------------------------------------------------------ línea de tiempo
function line(body) {
  const sa = series(T.a), sb = T.b && !T.all ? series(T.b) : [];
  const vs = vars();
  const colOf = (uid) => PAL[Math.max(0, vs.findIndex((v) => v.uid === uid)) % PAL.length];
  const all = T.all ? vs.map((v) => ({ uid: v.uid, name: v.name, col: colOf(v.uid), s: v.uid === T.a ? sa : series(v.uid) })) : [];
  const ca = T.all ? colOf(T.a) : COL_A;
  const weeks = [...new Set([...sa, ...sb, ...all.flatMap((x) => x.s)].map((x) => x.week))].sort();
  if (!weeks.includes(T.week)) T.week = [...sa].reverse().find((x) => x.photos.length)?.week || weeks[weeks.length - 1] || null;
  const legend = T.all ? `<div class="tllegend">${all.map((x) => `<button data-v="${esc(x.uid)}" class="${x.uid === T.a ? "on" : ""}" style="--c:${x.col}"><i></i>${esc(x.name)}</button>`).join("")}</div>
    <p class="muted tlhint">Toque una variedad (o su línea) para ver sus fotos abajo.</p>` : "";
  body.innerHTML = `<div class="tlchart${T.all ? " tall" : ""}"><svg id="tlsvg"></svg></div>${legend}
    <div class="tlstrip" id="tlsa"></div>${T.b && !T.all ? `<div class="tlstrip" id="tlsb"></div>` : ""}
    <div class="tlbig${T.b && !T.all ? " two" : ""}" id="tlbig"></div>`;
  body.querySelectorAll(".tllegend [data-v]").forEach((b) => (b.onclick = () => { T.a = b.dataset.v; line(body); }));
  const sel = document.getElementById("tla");
  if (sel && sel.value !== T.a) sel.value = T.a;
  if (sel?.previousElementSibling) sel.previousElementSibling.style.background = ca;
  const svg = body.querySelector("#tlsvg");
  const draw = () => {
    const W = svg.clientWidth || 600, H = T.all ? 280 : 190, L = 34, R = 12, Tp = 12, B = 24;
    if (!weeks.length) { svg.innerHTML = ""; return; }
    const x0 = Date.parse(weeks[0]), x1 = Date.parse(weeks[weeks.length - 1]) || x0 + 1;
    const X_ = (w) => L + (W - L - R) * (weeks.length === 1 ? .5 : (Date.parse(w) - x0) / (x1 - x0));
    const Y = (v) => Tp + (H - Tp - B) * (1 - v / 99);
    let g = "";
    for (const v of [0, 20, 40, 60, 80, 99]) g += `<line x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" class="grid"/><text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${v}</text>`;
    const step = Math.max(1, Math.ceil(weeks.length / Math.max(2, Math.floor((W - L) / 70))));
    weeks.forEach((w, k) => { if (k % step === 0) g += `<text x="${X_(w)}" y="${H - 6}" text-anchor="middle">${day(w)}</text>`; });
    if (T.week) g += `<line x1="${X_(T.week)}" x2="${X_(T.week)}" y1="${Tp}" y2="${H - B}" class="now"/>`;
    if (T.all) {                     // todas: finas y suaves; la elegida, encima y marcada
      for (const x of [...all.filter((x) => x.uid !== T.a), ...all.filter((x) => x.uid === T.a)]) {
        const pts = x.s.filter((r) => r.bbch !== null);
        const on = x.uid === T.a;
        if (pts.length > 1) g += `<polyline fill="none" stroke="${x.col}" stroke-width="${on ? 3.5 : 2}" stroke-opacity="${on ? 1 : .8}" stroke-linejoin="round" points="${pts.map((r) => `${X_(r.week)},${Y(r.bbch)}`).join(" ")}" data-v="${esc(x.uid)}" style="cursor:pointer"><title>${esc(x.name)}</title></polyline>`;
        for (const r of pts) g += `<circle cx="${X_(r.week)}" cy="${Y(r.bbch)}" r="${on ? (r.week === T.week ? 6.5 : 4) : 2.8}" fill="${on && r.week === T.week ? "#fff" : x.col}" stroke="${x.col}" stroke-width="${on ? 2.5 : 1}" data-v="${esc(x.uid)}" data-w="${r.week}"><title>${esc(x.name)} · ${day(r.week)} · BBCH ${r.bbch}</title></circle>`;
      }
    }
    for (const [s, col] of T.all ? [] : [[sa, COL_A], [sb, COL_B]]) {
      const pts = s.filter((x) => x.bbch !== null);
      if (pts.length > 1) g += `<polyline fill="none" stroke="${col}" stroke-width="3" stroke-linejoin="round" points="${pts.map((x) => `${X_(x.week)},${Y(x.bbch)}`).join(" ")}"/>`;
      for (const x of pts) g += `<circle cx="${X_(x.week)}" cy="${Y(x.bbch)}" r="${x.week === T.week ? 7 : 4.5}" fill="${x.week === T.week ? "#fff" : col}" stroke="${col}" stroke-width="3" data-w="${x.week}"/>`;
    }
    weeks.forEach((w) => { g += `<rect x="${X_(w) - 10}" y="${Tp}" width="20" height="${H - Tp - B}" fill="transparent" data-w="${w}"/>`; });
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.innerHTML = g;
    svg.querySelectorAll("[data-w]").forEach((el) => (el.onclick = () => { if (el.dataset.v && el.dataset.v !== T.a) { T.a = el.dataset.v; T.week = el.dataset.w; line(body); } else pick(el.dataset.w); }));
    svg.querySelectorAll("polyline[data-v]").forEach((el) => (el.onclick = () => { T.a = el.dataset.v; line(body); }));
  };
  const strip = (el, s, col) => {
    el.innerHTML = `<b style="color:${col}">${esc(vname(s === sa ? T.a : T.b))}</b><div class="tlthumbs">${s.map((x) =>
      `<button class="tlthumb${x.week === T.week ? " on" : ""}" data-w="${x.week}" style="--c:${col}"><span class="ph"></span><em>${x.bbch ?? "–"}</em></button>`).join("")}</div>`;
    el.querySelectorAll(".tlthumb").forEach((b, k) => {
      b.onclick = () => pick(b.dataset.w);
      const p = s[k].photos[0];
      if (p) img(b.querySelector(".ph"), p); else b.querySelector(".ph").classList.add("nophoto");
    });
    el.querySelector(".tlthumb.on")?.scrollIntoView({ block: "nearest", inline: "center" });
  };
  const big = () => {
    const box = body.querySelector("#tlbig");
    const one = (s, vid, col) => {
      const x = s.find((r) => r.week === T.week);
      return `<div class="tlphoto" style="--c:${col}"><div class="ph${x?.photos.length ? "" : " nophoto"}" data-p="${esc(x?.photos[0] || "")}"></div>
        <span class="bb">${x?.bbch ?? "–"}</span><span class="nm">${esc(vname(vid))}</span></div>`;
    };
    box.innerHTML = `<div class="tlwhen">${T.week ? day(T.week) : ""}</div>` + one(sa, T.a, ca) + (T.b && !T.all ? one(sb, T.b, COL_B) : "");
    box.querySelectorAll(".ph[data-p]").forEach((el) => { if (el.dataset.p) img(el, el.dataset.p); });
  };
  const pick = (w) => { T.week = w; draw(); strip(body.querySelector("#tlsa"), sa, ca); if (T.b && !T.all) strip(body.querySelector("#tlsb"), sb, COL_B); big(); };
  const ro = new ResizeObserver(draw);
  ro.observe(svg);
  pick(T.week);
}

// ------------------------------------------------------------------ solo fotos
function photos(body) {
  const list = series(T.a).flatMap((x) => x.photos.slice(0, T.kind === "detail" ? 1 : x.photos.length).map((p) => ({ ...x, path: p })));
  if (!list.length) { body.innerHTML = `<p class="muted">Esta variedad no tiene fotos de ${T.kind === "canopy" ? "canopia" : "detalle"}.</p>`; return; }
  T.i = Math.min(Math.max(0, T.i), list.length - 1);
  body.innerHTML = `<div class="tlstage" id="tlstage" tabindex="0">
      <div class="tlpic"><img id="tlimg" alt=""><span class="bb" id="tlbb"></span><span class="when" id="tlwhen"></span>
        <button class="play" id="tlplay" aria-label="Reproducir">▶</button>
        <button class="video" id="tlvideo" title="Todas las fotos en secuencia, con transiciones suaves">🎬 Video</button></div>
      <button class="nav prev" id="tlprev" aria-label="Anterior">‹</button><button class="nav next" id="tlnext" aria-label="Siguiente">›</button>
    </div><div class="tlthumbs film" id="tlfilm">${list.map((x, k) =>
      `<button class="tlthumb${k === T.i ? " on" : ""}" data-k="${k}" style="--c:${COL_A}"><span class="ph"></span><em>${x.bbch ?? "–"}</em></button>`).join("")}</div>`;
  const show = (k) => {
    T.i = (k + list.length) % list.length;
    const x = list[T.i];
    img(body.querySelector("#tlimg"), x.path);
    body.querySelector("#tlbb").textContent = x.bbch ?? "–";
    body.querySelector("#tlwhen").textContent = `${day(x.week)} · ${T.i + 1}/${list.length}`;
    body.querySelectorAll("#tlfilm .tlthumb").forEach((b, j) => b.classList.toggle("on", j === T.i));
    body.querySelector("#tlfilm .tlthumb.on")?.scrollIntoView({ block: "nearest", inline: "center" });
  };
  body.querySelectorAll("#tlfilm .tlthumb").forEach((b, k) => { b.onclick = () => { stop(); show(k); }; img(b.querySelector(".ph"), list[k].path); });
  body.querySelector("#tlprev").onclick = () => { stop(); show(T.i - 1); };
  body.querySelector("#tlnext").onclick = () => { stop(); show(T.i + 1); };
  const stage = body.querySelector("#tlstage");
  stage.onkeydown = (e) => { if (e.key === "ArrowLeft") { stop(); show(T.i - 1); } if (e.key === "ArrowRight") { stop(); show(T.i + 1); } };
  let sx = null;
  stage.onpointerdown = (e) => { sx = e.clientX; };
  stage.onpointerup = (e) => { if (sx !== null && Math.abs(e.clientX - sx) > 40) { stop(); show(T.i + (e.clientX < sx ? 1 : -1)); } sx = null; };
  body.querySelector("#tlplay").onclick = () => {
    if (T.play) { stop(); return; }
    body.querySelector("#tlplay").textContent = "❚❚";
    T.play = setInterval(() => (document.body.contains(stage) ? show(T.i + 1) : stop()), 1400);
  };
  body.querySelector("#tlvideo").onclick = () => { stop(); video(list, vname(T.a)); };
  show(T.i);
}

// ------------------------------------------------------------------ video suave
// Las fotos de la variedad en secuencia sobre un lienzo: cada una se acerca lento (Ken Burns) y
// se funde con la siguiente; el número BBCH cambia en la transición. Se puede ver a pantalla
// completa y descargar como video (lo graba el navegador mientras se reproduce).
async function video(list, name) {
  const dlg = document.createElement("dialog");
  dlg.className = "tlvideo";
  dlg.innerHTML = `<div class="tlvwrap"><canvas id="tlvc" width="1280" height="720"></canvas>
    <div class="tlvload" id="tlvload">Cargando fotos… 0/${list.length}</div></div>
    <div class="tlvbar">
      <button id="tlvpp">❚❚</button>
      <div class="seg" id="tlvspd"><button data-s="1.6">Lento</button><button data-s="1" class="on">Normal</button><button data-s=".6">Rápido</button></div>
      <input type="range" id="tlvpos" min="0" max="1000" value="0">
      <button id="tlvfs" title="Pantalla completa">⛶</button>
      <button id="tlvrec" title="Graba una vuelta completa y la descarga">⬇ Descargar video</button>
      <button id="tlvx" title="Cerrar">✕</button>
    </div>`;
  document.body.appendChild(dlg);
  dlg.showModal();
  const cv = dlg.querySelector("#tlvc"), g = cv.getContext("2d");
  const imgs = new Array(list.length).fill(null);
  let loaded = 0;
  await Promise.all(list.map(async (x, k) => {
    const url = await X.photoUrl(x.path);
    if (url) {
      const im = new Image();
      im.src = url;
      try { await im.decode(); imgs[k] = im; } catch (e) { /* sin foto */ }
    }
    loaded++;
    const l = dlg.querySelector("#tlvload");
    if (l) l.textContent = `Cargando fotos… ${loaded}/${list.length}`;
  }));
  dlg.querySelector("#tlvload")?.remove();
  const items = list.map((x, k) => ({ ...x, im: imgs[k] })).filter((x) => x.im);
  if (!items.length) { g.fillStyle = "#222"; g.fillRect(0, 0, cv.width, cv.height); return; }
  // el lienzo con la forma de las fotos (verticales: 3:4; horizontales: 16:9)
  const asp = items.map((x) => x.im.width / x.im.height).sort((p, q) => p - q)[Math.floor(items.length / 2)];
  if (asp < .9) { cv.width = 960; cv.height = 1280; } else if (asp < 1.2) { cv.width = 1080; cv.height = 1080; }
  const K = Math.min(cv.width, cv.height) / 720;
  let speed = 1, playing = true, t = 0, last = performance.now(), raf = 0, rec = null;
  const HOLD = 1.6, FADE = 1.0;                  // segundos por foto y de transición (× velocidad)
  const per = () => (HOLD + FADE) * speed;
  const total = () => per() * items.length;
  const ease = (u) => u * u * (3 - 2 * u);
  const cover = (im, z, dx, dy) => {             // la foto llenando el lienzo, con su acercamiento
    const W = cv.width, H = cv.height, r = Math.max(W / im.width, H / im.height) * z;
    const w = im.width * r, h = im.height * r;
    g.drawImage(im, (W - w) / 2 + dx, (H - h) / 2 + dy, w, h);
  };
  const frame = (time) => {
    const k = Math.floor(time / per()) % items.length, u = (time % per()) / per();
    const a = items[k], b = items[(k + 1) % items.length];
    const holdU = HOLD / (HOLD + FADE);
    const zA = 1 + .06 * (u), dir = k % 2 ? 1 : -1;
    g.globalAlpha = 1;
    cover(a.im, zA, dir * 18 * u, -10 * u);
    let mix = 0;
    if (u > holdU && items.length > 1) {
      mix = ease((u - holdU) / (1 - holdU));
      g.globalAlpha = mix;
      cover(b.im, 1 + .06 * (mix * .15), 0, 0);
      g.globalAlpha = 1;
    }
    const cur = mix > .5 ? b : a;
    // degradados para leer los textos
    const W = cv.width, H = cv.height;
    let gr = g.createLinearGradient(0, 0, 0, 160 * K);
    gr.addColorStop(0, "rgba(0,0,0,.55)"); gr.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = gr; g.fillRect(0, 0, W, 160 * K);
    gr = g.createLinearGradient(0, H - 220 * K, 0, H);
    gr.addColorStop(0, "rgba(0,0,0,0)"); gr.addColorStop(1, "rgba(0,0,0,.6)");
    g.fillStyle = gr; g.fillRect(0, H - 220 * K, W, 220 * K);
    g.fillStyle = "#fff";
    g.font = `700 ${40 * K}px system-ui, sans-serif`;
    g.fillText(name, 40 * K, 70 * K);
    g.font = `500 ${28 * K}px system-ui, sans-serif`;
    g.globalAlpha = .9;
    g.fillText(day(cur.week), 40 * K, 112 * K);
    g.globalAlpha = 1;
    const ba = a.bbch ?? null, bb = b.bbch ?? ba;
    const val = ba === null ? "–" : String(Math.round(ba + ((bb ?? ba) - ba) * mix));
    g.font = `800 ${120 * K}px system-ui, sans-serif`;
    g.fillText(val, 40 * K, H - 48 * K);
    g.font = `600 ${26 * K}px system-ui, sans-serif`;
    g.globalAlpha = .85;
    g.fillText("BBCH", 44 * K, H - 168 * K);
    g.globalAlpha = 1;
    // avance
    g.fillStyle = "rgba(255,255,255,.25)"; g.fillRect(0, H - 6, W, 6);
    g.fillStyle = COL_A; g.fillRect(0, H - 6, W * ((time % total()) / total()), 6);
  };
  const pos = dlg.querySelector("#tlvpos");
  const loop = (now) => {
    const dt = (now - last) / 1000;
    last = now;
    if (playing) t = (t + dt) % total();
    frame(t);
    pos.value = Math.round(1000 * t / total());
    if (rec && t + dt >= total() - .05) { rec.stop(); rec = null; }
    raf = requestAnimationFrame(loop);
  };
  raf = requestAnimationFrame(loop);
  const pp = dlg.querySelector("#tlvpp");
  pp.onclick = () => { playing = !playing; pp.textContent = playing ? "❚❚" : "▶"; };
  pos.oninput = () => { t = total() * pos.value / 1000; };
  dlg.querySelectorAll("#tlvspd [data-s]").forEach((b) => (b.onclick = () => {
    const f = t / total(); speed = +b.dataset.s; t = f * total();
    dlg.querySelectorAll("#tlvspd button").forEach((x) => x.classList.toggle("on", x === b));
  }));
  dlg.querySelector("#tlvfs").onclick = () => (document.fullscreenElement ? document.exitFullscreen() : dlg.querySelector(".tlvwrap").requestFullscreen?.());
  dlg.querySelector("#tlvrec").onclick = () => {
    if (rec || !window.MediaRecorder || !cv.captureStream) { if (!window.MediaRecorder) alert("Este navegador no puede grabar video."); return; }
    const type = ["video/mp4;codecs=avc1", "video/webm;codecs=vp9", "video/webm"].find((m) => MediaRecorder.isTypeSupported(m)) || "";
    const chunks = [];
    rec = new MediaRecorder(cv.captureStream(30), type ? { mimeType: type, videoBitsPerSecond: 6e6 } : {});
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    const btn = dlg.querySelector("#tlvrec");
    rec.onstop = () => {
      const blob = new Blob(chunks, { type: rec?.mimeType || type || "video/webm" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `${name} · ${T.kind === "canopy" ? "canopia" : "detalle"}.${(type || "webm").includes("mp4") ? "mp4" : "webm"}`;
      a.click();
      btn.textContent = "⬇ Descargar video";
      btn.disabled = false;
    };
    t = 0; playing = true; pp.textContent = "❚❚";
    btn.textContent = "● Grabando una vuelta…";
    btn.disabled = true;
    rec.start(500);
  };
  const close = () => { cancelAnimationFrame(raf); if (rec) { try { rec.stop(); } catch (e) { /* */ } } dlg.close(); dlg.remove(); };
  dlg.querySelector("#tlvx").onclick = close;
  dlg.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
}
function stop() {
  if (T.play) clearInterval(T.play);
  T.play = null;
  const b = document.getElementById("tlplay");
  if (b) b.textContent = "▶";
}
