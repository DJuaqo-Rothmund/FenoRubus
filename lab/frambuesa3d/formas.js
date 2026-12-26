// Geometrías: folíolo, fruto, flor, tallos.
import * as THREE from "./three.min.js";
import { azar } from "./texturas.js";
const V = (x, y, z) => new THREE.Vector3(x, y, z);

export function unir(gs) {             // une geometrías (posición, normal, uv, color)
  const at = ["position", "normal", "uv", "color"], out = new THREE.BufferGeometry(), idx = []; let n = 0;
  const cols = Object.fromEntries(at.map((a) => [a, []]));
  for (const g of gs) {
    const c = g.attributes.position.count;
    for (const a of at) { const k = g.attributes[a]; if (k) cols[a].push(...k.array); else cols[a].push(...new Array(c * (a === "uv" ? 2 : 3)).fill(a === "color" ? 1 : 0)); }
    if (g.index) for (const i of g.index.array) idx.push(i + n); else for (let i = 0; i < c; i++) idx.push(i + n);
    n += c;
  }
  for (const a of at) out.setAttribute(a, new THREE.Float32BufferAttribute(cols[a], a === "uv" ? 2 : 3));
  out.setIndex(idx); return out;
}
export function color(g, f) {          // color por vértice
  const p = g.attributes.position, c = new Float32Array(p.count * 3), k = new THREE.Color();
  for (let i = 0; i < p.count; i++) { k.set(typeof f === "function" ? f(p.getX(i), p.getY(i), p.getZ(i)) : f); c.set([k.r, k.g, k.b], i * 3); }
  g.setAttribute("color", new THREE.BufferAttribute(c, 3)); return g;
}
export const mover = (g, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0) => g.applyMatrix4(new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(rx, ry, rz)).setPosition(x, y, z));

// Folíolo de largo 1 a lo largo de +y, cara de arriba hacia +z.
export function foliolo(ancho, nx = 6, ny = 9) {
  const g = new THREE.PlaneGeometry(1, 1, nx, ny), p = g.attributes.position, u = g.attributes.uv;
  for (let i = 0; i < p.count; i++) {
    const s = p.getX(i) * 2, v = p.getY(i) + .5, w = (ancho(Math.min(.995, Math.max(.004, v))) + .015) * .8;   // lienzo 512×640
    u.setXY(i, .5 + s * w / .8, v);
    const x = s * w, a = Math.abs(s);
    p.setXYZ(i, x, v, a * a * w * .30 + Math.sin(v * 24) * .009 * a - v * v * .14 + .02 * Math.sin(v * 3.1));
  }
  g.computeVertexNormals(); return g;
}

// Fruto: hueco, cuelga hacia +y (la base, donde se une al receptáculo, en y = 0). Alto ~1.
export const drupeolas = (() => { const out = [], filas = 7;
  for (let f = 0; f < filas; f++) { const v = (f + .55) / filas, r = radioFruto(v), n = Math.max(1, Math.round(2 * Math.PI * r / .205));
    for (let i = 0; i < n; i++) { const a = (i + (f % 2) * .5) / n * 2 * Math.PI; out.push({ a, v, r, p: V(Math.cos(a) * r, v * 1.02, Math.sin(a) * r) }); } }
  return out; })();
export function radioFruto(v) { return .47 * Math.pow(Math.max(0, 1 - Math.pow(v, 2.7)), .5) * (.93 + .07 * Math.sin(v * 3.1)); }
// Relieve y sombra de las drupéolas, en las coordenadas (vuelta, altura) del fruto.
export function mapaFruto(W = 512, H = 384) {
  const c = document.createElement("canvas"), b = document.createElement("canvas"); c.width = b.width = W; c.height = b.height = H;
  const g = c.getContext("2d"), k = b.getContext("2d"), I = g.createImageData(W, H), J = k.createImageData(W, H);
  for (let y = 0; y < H; y++) { const v = 1 - y / H, r = Math.max(.02, radioFruto(v));
    for (let x = 0; x < W; x++) { const a = x / W * 2 * Math.PI, px = Math.cos(a) * r, py = v * 1.02, pz = Math.sin(a) * r; let m = 9, m2 = 9;
      for (const d of drupeolas) { const q = (px - d.p.x) ** 2 + (py - d.p.y) ** 2 + (pz - d.p.z) ** 2; if (q < m) { m2 = m; m = q; } else if (q < m2) m2 = q; }
      const u = Math.sqrt(m), e = Math.min(1, (Math.sqrt(m2) - u) / .10), h = Math.sqrt(Math.max(0, 1 - m / .0165)), i = (y * W + x) * 4, s = 255 * (.44 + .56 * Math.min(1, e * 1.7)) * (.82 + .18 * h), t = 255 * h * Math.min(1, .35 + e);
      I.data.set([s, s, s, 255], i); J.data.set([t, t, t, 255], i); } }
  g.putImageData(I, 0, 0); k.putImageData(J, 0, 0); return [c, b].map((q, n) => { const t = new THREE.CanvasTexture(q); t.wrapS = THREE.RepeatWrapping; t.anisotropy = 4; if (!n) t.colorSpace = THREE.SRGBColorSpace; return t; });
}
export function fruto(na = 24, nv = 15) {
  const pos = [], uv = [], col = [], idx = [], q = V(), d = V();
  for (let j = 0; j <= nv; j++) for (let i = 0; i <= na; i++) {
    const v = j / nv * .995, a = i / na * 2 * Math.PI, r = radioFruto(v);
    q.set(Math.cos(a) * r, v * 1.02, Math.sin(a) * r);
    let m = 9; for (const k of drupeolas) m = Math.min(m, q.distanceToSquared(k.p));
    const b = Math.sqrt(Math.max(0, 1 - m / .0165)), s = .075 * b; d.set(Math.cos(a), (v - .35) * 1.3, Math.sin(a)).normalize();
    pos.push(q.x + d.x * s, q.y + d.y * s, q.z + d.z * s); uv.push(i / na, v); col.push(1, 1, 1);
  }
  for (let j = 0; j < nv; j++) for (let i = 0; i < na; i++) { const k = j * (na + 1) + i; idx.push(k, k + 1, k + na + 1, k + 1, k + na + 2, k + na + 1); }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3)); g.setIndex(idx);
  g.computeVertexNormals(); return g;
}
export function receptaculo(nv = 8, na = 14) {        // cono blanco que queda en la planta al sacar el fruto
  const pts = []; for (let i = 0; i <= nv; i++) { const v = i / nv; pts.push(new THREE.Vector2(.25 * Math.sqrt(1 - v * v * .98), v * .8)); }
  return color(new THREE.LatheGeometry(pts, na), "#ffffff");   // el color lo da la madurez
}
export function petalo(l = 1, w = .55, curva = .3, nx = 4, ny = 5) {
  const g = new THREE.PlaneGeometry(1, 1, nx, ny), p = g.attributes.position;
  for (let i = 0; i < p.count; i++) { const v = p.getY(i) + .5, s = p.getX(i) * 2; p.setXYZ(i, s * w * .5 * Math.sin(Math.PI * Math.pow(v * .93 + .05, .75)), v * l, curva * v * v * l + Math.abs(s) * .05 * l); }
  g.computeVertexNormals(); return g;
}
const corona = (g, n, alto, inc, r0 = .1, giro = 0) => Array.from({ length: n }, (_, i) => { const k = g.clone(); k.rotateX(inc); k.translate(0, 0, r0); k.rotateY(i / n * 2 * Math.PI + giro); k.translate(0, alto, 0); return k; });
export const sepalos = (inc = 1.35) => corona(color(petalo(.92, .27, -.16), (x, y) => (y > .5 ? "#c3cfa0" : "#94ab68")), 5, 0, inc, .12);
export const petalos = (inc = 1.05) => corona(color(petalo(.6, .42, .1), "#fbfaf3"), 5, .05, inc, .13, .63);
export function estambres(n = 36, detalle = 4) {
  const r = azar(3), out = [];
  for (let i = 0; i < n; i++) { const a = i / n * 2 * Math.PI * 3.001, l = .24 + r() * .12, inc = .35 + r() * .5;
    const f = mover(color(new THREE.CylinderGeometry(.007, .009, l, 3, 1, true), "#f4f1df"), 0, l / 2, 0), t = mover(color(new THREE.SphereGeometry(.024, detalle, 3), "#d8bd6a"), 0, l, 0);
    const g = unir([f, t]); g.rotateX(inc); g.translate(0, .06, .15); g.rotateY(a); out.push(g); }
  return out;
}
export function pistilos(n = 40) {
  const r = azar(4), out = [mover(color(new THREE.SphereGeometry(.13, 8, 6), "#c5cf8f"), 0, .08, 0)];
  for (let i = 0; i < n; i++) { const v = i / n, a = i * 2.4, inc = v * 1.3; const g = mover(color(new THREE.CylinderGeometry(.006, .012, .13, 3), "#dfe0b4"), 0, .19, 0); g.rotateX(inc + (r() - .5) * .1); g.rotateY(a); g.translate(0, .08, 0); out.push(g); }
  return out;
}
export const flor = () => unir([...sepalos(1.55), ...petalos(1.15), ...estambres(26, 3), ...pistilos(16)]);
export function caliz() {              // sépalos largos hacia atrás y los estambres secos, café, en la base del fruto
  const r = azar(6), out = sepalos(2.05);
  for (let i = 0; i < 20; i++) { const g = mover(color(new THREE.CylinderGeometry(.006, .009, .2, 3, 1, true), "#8a5a34"), 0, .1, 0); g.rotateX(1.0 + r() * .7); g.translate(0, .02, .24); g.rotateY(i / 20 * 6.283); out.push(g); }
  return unir(out);
}
const simple = (l, w, c, col, ...k) => corona(color(petalo(l, w, c, 2, 3), col), 5, ...k);      // versiones livianas para ver de lejos
export const calizSimple = () => unir(simple(.92, .27, -.16, "#a5b87c", 0, 2.05, .12));
export const florSimple = (mini) => mini ? unir([...simple(.6, .42, .1, "#fbfaf3", .05, 1.05, .13, .63), ...estambres(3, 3)]) : unir([...simple(.92, .27, -.16, "#a5b87c", 0, 1.35, .12), ...simple(.6, .42, .1, "#fbfaf3", .05, 1.05, .13, .63), ...estambres(7, 3)]);
export function boton(a = 9, b = 8) {
  return unir([mover(color(new THREE.SphereGeometry(.19, a, b), (x, y) => (y > .08 ? "#eef0dc" : "#8ba562")), 0, .18, 0), ...sepalos(.32).map((g) => g)]);
}
export const aguijon = () => mover(new THREE.ConeGeometry(.22, 1, 4, 1, true), 0, .5, 0);
export function peciolo(lados = 5, tramos = 4) {            // tallito de largo 1, algo curvo
  const g = new THREE.CylinderGeometry(.72, 1, 1, lados, tramos, true); g.translate(0, .5, 0); const p = g.attributes.position;
  return g;
}

// ---------------------------------------------------------------- tallo por una lista de puntos
// pts: [{p, r, s}] con s = distancia desde la base. Devuelve los marcos (posición, tangente, normal).
export function marcos(pts) {
  const T = V(), N = V(1, 0, 0), B = V();
  return pts.map((q, i) => {
    T.copy(pts[Math.min(i + 1, pts.length - 1)].p).sub(pts[Math.max(i - 1, 0)].p).normalize();
    N.addScaledVector(T, -N.dot(T)); if (N.lengthSq() < 1e-6) N.set(0, 0, 1).addScaledVector(T, -T.z); N.normalize(); B.crossVectors(T, N);
    return { p: q.p, r: q.r, s: q.s, t: T.clone(), n: N.clone(), b: B.clone() };
  });
}
export function tubo(m, lados = 9, escala = .09) {
  const pos = [], nor = [], uv = [], idx = [];
  m.forEach((k, j) => { for (let i = 0; i <= lados; i++) { const a = i / lados * 2 * Math.PI, c = Math.cos(a), s = Math.sin(a);
    const x = k.n.x * c + k.b.x * s, y = k.n.y * c + k.b.y * s, z = k.n.z * c + k.b.z * s;
    pos.push(k.p.x + x * k.r, k.p.y + y * k.r, k.p.z + z * k.r); nor.push(x, y, z); uv.push(i / lados, k.s / escala);
    if (j && i) { const b = j * (lados + 1) + i, a0 = b - lados - 1; idx.push(a0 - 1, b - 1, a0, a0, b - 1, b); } } });
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); return g;
}
export function enS(m, s) {            // marco interpolado a la distancia s
  let i = 1; while (i < m.length - 1 && m[i].s < s) i++;
  const a = m[i - 1], b = m[i], f = Math.min(1, Math.max(0, (s - a.s) / (b.s - a.s || 1)));
  const l = (k) => a[k].clone().lerp(b[k], f);
  return { p: l("p"), r: a.r + (b.r - a.r) * f, s, t: l("t").normalize(), n: l("n").normalize(), b: l("b").normalize() };
}
