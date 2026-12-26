// Texturas dibujadas por código (sin imágenes externas: funciona sin internet).
import * as THREE from "./three.min.js";

export function azar(semilla) {       // números al azar repetibles (mulberry32)
  let a = semilla >>> 0;
  return () => { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const R = azar(11);
const lienzo = (w, h = w) => { const c = document.createElement("canvas"); c.width = w; c.height = h; return [c, c.getContext("2d")]; };
function tex(c, { rep, color = true, cruz = 4 } = {}) {
  const t = new THREE.CanvasTexture(c);
  if (color) t.colorSpace = THREE.SRGBColorSpace;
  if (rep) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rep[0], rep[1]); }
  t.anisotropy = cruz; return t;
}
function ruido(n, celdas) {            // ruido suave que calza en los bordes
  const g = Array.from({ length: celdas * celdas }, R), o = new Float32Array(n * n), s = (t) => t * t * (3 - 2 * t);
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const X = x / n * celdas, Y = y / n * celdas, i = X | 0, j = Y | 0, a = s(X - i), b = s(Y - j), i2 = (i + 1) % celdas, j2 = (j + 1) % celdas;
    o[y * n + x] = (g[j * celdas + i] * (1 - a) + g[j * celdas + i2] * a) * (1 - b) + (g[j2 * celdas + i] * (1 - a) + g[j2 * celdas + i2] * a) * b;
  }
  return o;
}
function fractal(n, c, oct) { const o = new Float32Array(n * n); let k = .5, q = 0;
  for (let i = 0; i < oct; i++) { const r = ruido(n, c); r.forEach((v, j) => (o[j] += v * k)); q += k; k *= .55; c *= 2; }
  return o.map((v) => v / q); }
function pintar(n, f) { const [c, g] = lienzo(n), im = g.createImageData(n, n);
  for (let i = 0; i < n * n; i++) { const [r, gg, b] = f(i, i % n, (i / n) | 0); im.data.set([r, gg, b, 255], i * 4); }
  g.putImageData(im, 0, 0); return c; }

// ---------------------------------------------------------------- hoja
// tipo "frutilla": folíolo ancho y redondeado, de dientes grandes; si no, el de frambuesa (aserrado doble y en punta)
export function hoja(tipo) {
  const FR = tipo === "frutilla", TONO = FR ? ["#3d7a2c", "#347026", "#4a8a35"] : ["#386329", "#2f5c27", "#42702f"];
  const W = 512, H = 640, [c, g] = lienzo(W, H), [b, q] = lienzo(W, H);
  // v = 0 en la base (abajo del lienzo) y 1 en la punta; ancho del folíolo según v
  const ancho = FR ? (v) => .49 * Math.pow(Math.sin(Math.PI * Math.min(1, v ** 1.12)), .60) * (.52 + .48 * Math.min(1, v / .42)) : (v) => Math.pow(Math.sin(Math.PI * Math.pow(v, .72)), .72) * (1 - .24 * v) * .485;
  const borde = (lado) => { const p = [], n = 260; let r = azar(lado > 0 ? 5 : 9);
    for (let i = 0; i <= n; i++) { const v = i / n, gr = FR ? (v > .24 ? 1.9 * Math.abs(((v * 11) % 1) - .5) ** 1.6 * 2 : 0) : (v * 11) % 1, ch = FR ? 0 : (v * 33) % 1;       // aserrado doble
      p.push([W / 2 + lado * (ancho(v) - (gr * .022 + ch * .014) * Math.sin(Math.PI * v) + r() * .002) * W, H - 6 - v * (H - 14)]); }
    return p; };
  const contorno = (k) => { k.beginPath(); borde(1).forEach(([x, y], i) => (i ? k.lineTo(x, y) : k.moveTo(x, y))); borde(-1).reverse().forEach(([x, y]) => k.lineTo(x, y)); k.closePath(); };
  g.save(); contorno(g); g.clip();
  const f = g.createLinearGradient(0, H, 0, 0); f.addColorStop(0, TONO[0]); f.addColorStop(.5, TONO[1]); f.addColorStop(1, TONO[2]);
  g.fillStyle = f; g.fillRect(0, 0, W, H);
  for (let i = 0; i < 900; i++) { g.fillStyle = R() < .5 ? "rgba(20,55,18,.10)" : "rgba(150,185,80,.09)"; g.beginPath(); g.arc(R() * W, R() * H, 4 + R() * 20, 0, 7); g.fill(); }
  q.fillStyle = "#777"; q.fillRect(0, 0, W, H);
  const nervio = (k, pts, w, col) => { k.strokeStyle = col; k.lineCap = "round"; k.lineWidth = w; k.beginPath(); pts.forEach(([x, y], i) => (i ? k.lineTo(x, y) : k.moveTo(x, y))); k.stroke(); };
  for (let k = 0; k < 9; k++) for (const s of [1, -1]) {             // nervios laterales y abombado entre ellos
    const v0 = .05 + k * .094 + (s > 0 ? .02 : 0), a = ancho(Math.min(.97, v0 + .17)), pts = [];
    for (let i = 0; i <= 14; i++) { const u = i / 14; pts.push([W / 2 + s * u * a * W, H - 6 - (v0 + u * .15 + u * u * .05) * (H - 14)]); }
    const gd = pts.map(([x, y]) => [x, y - 26]);
    q.filter = "blur(9px)"; nervio(q, gd, 26, "rgba(205,205,205,.75)"); q.filter = "none";
    g.filter = "blur(7px)"; nervio(g, gd, 20, "rgba(120,165,70,.20)"); g.filter = "none";
    nervio(q, pts, 7, "#2b2b2b"); nervio(g, pts, 5, "rgba(28,58,20,.45)"); nervio(g, pts, 2, "rgba(158,190,104,.8)");
    for (let m = 3; m < 13; m += 2) { const [x, y] = pts[m]; nervio(g, [[x, y], [x + s * 5, y - 20 - R() * 14]], 1, "rgba(150,185,100,.4)"); nervio(q, [[x, y], [x + s * 5, y - 24]], 2.4, "#4a4a4a"); }
  }
  nervio(q, [[W / 2, H], [W / 2, 20]], 11, "#222"); nervio(g, [[W / 2, H], [W / 2, 14]], 8, "rgba(30,60,20,.4)"); nervio(g, [[W / 2, H], [W / 2, 14]], 3.4, "#b2c47c");
  g.restore();
  return { color: tex(c, { cruz: 8 }), relieve: tex(b, { color: false }), ancho };
}

// ---------------------------------------------------------------- tallos, tierra, plástico
export function corteza(tipo) {
  const n = 256, a = ruido(n, 40), b = fractal(n, 4, 4), v = ruido(n, 16), madera = tipo === "floricana";
  const c = pintar(n, (i, x, y) => {
    const estria = a[((y >> 4) % n) * n + x] * .6 + v[((y >> 3) % n) * n + x] * .4, m = b[i];
    if (madera) { const k = .62 + estria * .5 + (m - .5) * .5; return [148 * k, 102 * k, 70 * k]; }          // café, con corteza que se descascara
    const k = .8 + estria * .25 + (m - .5) * .3, r = Math.max(0, m - .52) * 2.2; return [(112 + 34 * r) * k, (156 - 14 * r) * k, (70 + 4 * r) * k];   // verde tierno, apenas rosado
  });
  const p = pintar(n, (i, x, y) => { const k = madera ? a[((y >> 5) % n) * n + x] * 200 + b[i] * 55 : v[((y >> 4) % n) * n + x] * 90 + 100; return [k, k, k]; });
  return { color: tex(c, { rep: [1, 1] }), relieve: tex(p, { rep: [1, 1], color: false }) };
}
export function tierra() {
  const n = 512, g = fractal(n, 5, 6), f = fractal(n, 48, 3);
  const c = pintar(n, (i) => { const k = .55 + g[i] * .55 + (f[i] - .5) * .9; return [112 * k, 80 * k, 56 * k]; });
  const p = pintar(n, (i) => { const k = g[i] * 120 + f[i] * 135; return [k, k, k]; });
  return { color: tex(c, { rep: [1, 1] }), relieve: tex(p, { rep: [1, 1], color: false }) };
}
export function arrugas() {            // relieve del plástico: pliegues finos a lo largo
  const n = 512, a = ruido(n, 7), b = fractal(n, 10, 4), c = ruido(n, 60);
  return tex(pintar(n, (i, x, y) => { const k = Math.abs(Math.sin((a[i] * 5 + x / n * 6.283 * 2))) ** 6 * 60 + b[i] * 130 + c[((y >> 3) % n) * n + x] * 26; return [k, k, k]; }), { rep: [2.2, 2.2], color: false });
}

export function malla() {               // malla tejida de camellón, con sus hilos verdes cosidos cada 30 cm
  const n = 512, [c, g] = lienzo(n), [b, q] = lienzo(n); g.fillStyle = "#24282b"; g.fillRect(0, 0, n, n); q.fillStyle = "#555"; q.fillRect(0, 0, n, n);
  for (let y = 0; y < n; y += 4) for (let x = 0; x < n; x += 4) { const k = ((x + y) / 4) & 1, v = 30 + (k ? 14 : 0) + R() * 12; g.fillStyle = `rgb(${v},${v + 3},${v + 6})`; g.fillRect(x, y, 3.4, 3.4); q.fillStyle = k ? "#aaa" : "#444"; q.fillRect(x, y, 3.4, 3.4); }
  for (let i = 0; i < 60; i++) { g.fillStyle = `rgba(150,160,165,${R() * .05})`; g.fillRect(0, R() * n, n, 1 + R() * 5); }
  for (let y = 0; y < n; y += 10) { g.fillStyle = "#5fae97"; g.fillRect(n / 2 - 3 + ((y / 10) & 1) * 3, y, 3, 8); }
  return { color: tex(c, { rep: [3.33, 3.33], cruz: 8 }), relieve: tex(b, { rep: [3.33, 3.33], color: false }) };
}

// ---------------------------------------------------------------- corte transversal (lo que se ve al podar)
export function seccion(tipo) {
  const n = 512, [c, g] = lienzo(n), o = n / 2, disco = (r, col) => { g.fillStyle = col; g.beginPath(); g.arc(o, o, r * o, 0, 7); g.fill(); };
  if (tipo === "floricana") {
    disco(1, "#5d4028"); disco(.94, "#8a6a3c"); disco(.88, "#7d9a4a"); disco(.81, "#b98a4c"); disco(.755, "#3f8f3a"); disco(.73, "#ead9ab"); 
    for (let i = 0; i < 90; i++) { const a = i / 90 * 6.283 + R() * .03; g.strokeStyle = R() < .3 ? "rgba(150,110,60,.55)" : "rgba(190,155,95,.5)"; g.lineWidth = 1 + R() * 1.6;
      g.beginPath(); g.moveTo(o + Math.cos(a) * o * .4, o + Math.sin(a) * o * .4); g.lineTo(o + Math.cos(a) * o * .725, o + Math.sin(a) * o * .725); g.stroke(); }
    for (let i = 0; i < 620; i++) { const a = R() * 6.283, r = .41 + Math.sqrt(R()) * .3; g.fillStyle = "rgba(95,62,30,.75)"; g.beginPath(); g.arc(o + Math.cos(a) * r * o, o + Math.sin(a) * r * o, 1.4 + R() * 2, 0, 7); g.fill(); }
    disco(.40, "#f3ead2");
  } else {
    disco(1, "#6c8f3d"); disco(.95, "#94b65a"); disco(.72, "#c9dc9c");
    const m = 22;
    for (let i = 0; i < m; i++) { const a = i / m * 6.283; g.save(); g.translate(o + Math.cos(a) * o * .70, o + Math.sin(a) * o * .70); g.rotate(a);
      g.fillStyle = "#c98e4a"; g.beginPath(); g.ellipse(o * .085, 0, o * .055, o * .06, 0, 0, 7); g.fill();       // floema (afuera)
      g.fillStyle = "#4f9a3c"; g.fillRect(o * .022, -o * .062, o * .016, o * .124);                               // cámbium
      g.fillStyle = "#e9dcae"; g.beginPath(); g.ellipse(-o * .045, 0, o * .075, o * .062, 0, 0, 7); g.fill();     // xilema (adentro)
      g.fillStyle = "#8a6233"; for (let k = 0; k < 9; k++) { g.beginPath(); g.arc(-o * .045 + (R() - .5) * o * .11, (R() - .5) * o * .08, 2.6, 0, 7); g.fill(); } g.restore(); }
    disco(.56, "#eef0d4");
  }
  for (let i = 0; i < 260; i++) { const a = R() * 6.283, r = Math.sqrt(R()) * (tipo === "floricana" ? .38 : .54) * o; g.strokeStyle = "rgba(170,160,120,.35)"; g.lineWidth = 1; g.beginPath(); g.arc(o + Math.cos(a) * r, o + Math.sin(a) * r, 5 + R() * 5, 0, 7); g.stroke(); }
  return tex(c, { cruz: 8 });
}
