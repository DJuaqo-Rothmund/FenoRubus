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
// Botones y flores según las fotos de terreno y la guía de estadios.
// Sépalo: ancho en la base y terminado en una punta larga; pálido y afelpado, con el borde casi blanco.
export function sepalo(l = .66, w = .30, curva = -.10, nx = 4, ny = 8, tono = 0) {
  const g = new THREE.PlaneGeometry(1, 1, nx, ny), p = g.attributes.position, c = new Float32Array(p.count * 3), k = new THREE.Color(), claro = new THREE.Color("#ccd8ac"), medio = new THREE.Color(tono ? "#93a067" : "#87a05e"), rosa = new THREE.Color("#9c6a58");
  for (let i = 0; i < p.count; i++) { const v = p.getY(i) + .5, s = p.getX(i) * 2, a = Math.abs(s), an = v < .22 ? .74 + v * 1.18 : Math.max(.045, 1 - ((v - .22) / .56) ** 1.15);
    p.setXYZ(i, s * w * an, v * l, curva * v * v * l - a * a * w * .22 * (1 - v)); k.copy(medio).lerp(claro, Math.min(1, a ** 3 * .9 + .04)).lerp(rosa, v > .72 ? (v - .72) * 1.7 : v < .12 ? .22 : 0); k.toArray(c, i * 3); }
  g.setAttribute("color", new THREE.BufferAttribute(c, 3)); g.computeVertexNormals(); return g;
}
export const sepalos = (inc = 1.35, nx, ny) => corona(sepalo(.66, .30, inc > 1.7 ? .16 : -.10, nx, ny), 5, 0, inc, .10);
// Pétalo: angosto, con uña en la base y más ancho arriba; no se tocan entre sí.
export const petalos = (inc = 1.05, nx = 4, ny = 6) => Array.from({ length: 5 }, (_, i) => { const r = azar(31 + i * 7), l = .50 + r() * .07, g = new THREE.PlaneGeometry(1, 1, nx, ny), p = g.attributes.position;
  for (let j = 0; j < p.count; j++) { const v = p.getY(j) + .5, s = p.getX(j) * 2, an = .30 + .70 * Math.sin(Math.min(1, v * 1.18) ** 1.5 * Math.PI * .5) - (v > .82 ? ((v - .82) / .18) ** 2 * .42 : 0); p.setXYZ(j, s * .135 * an, v * l, (.10 + r() * .02) * Math.sin(v * 3) * l + s * s * .035 + Math.sin(s * 3 + v * 5 + i) * .008); }
  color(g, (x, y) => (y < .10 ? "#e6ecd2" : "#fcfcf7")); g.computeVertexNormals(); g.rotateX(inc + (r() - .5) * .34); g.rotateY((r() - .5) * .25); g.translate(0, .035, .13); g.rotateY(i / 5 * 2 * Math.PI + .63); return g; });
// Estambres: penacho denso de filamentos blancos, casi paralelos, con la antera café en la punta.
export function estambres(n = 64, detalle = 4, filamento = "#fbfaf1", antera = "#9a6b48", abre = .10) {
  const r = azar(3), out = [];
  for (let i = 0; i < n; i++) { const a = i * 2.39996, q = Math.sqrt((i + .5) / n), l = .25 + r() * .10, inc = abre + q * .30 + r() * .12;
    const f = mover(color(new THREE.CylinderGeometry(.0065, .0105, l, 3, 1, true), filamento), 0, l / 2, 0), t = mover(color(detalle > 4 ? new THREE.SphereGeometry(.021, 6, 4) : new THREE.OctahedronGeometry(.022), r() < .3 ? "#d9c08e" : antera), 0, l, 0); t.scale(1, 1, 1);
    const g = unir([f, t]); g.rotateX(inc); g.translate(0, .05, .125 + q * .035); g.rotateY(a); out.push(g); }
  return out;
}
export function pistilos(n = 40) {
  const r = azar(4), out = [mover(color(new THREE.SphereGeometry(.115, 9, 7), "#c3cd8a").scale(1, 1.15, 1), 0, .10, 0)];
  for (let i = 0; i < n; i++) { const v = (i + .5) / n, a = i * 2.39996, inc = Math.acos(1 - v * .92) * .92, l = .12 + r() * .03; const g = mover(color(new THREE.CylinderGeometry(.0085, .007, l, 3, 1, true), (x, y) => (y > l * .3 ? "#d3cf9a" : "#e4e6c0")), 0, .115 + l / 2, 0); g.rotateX(inc + (r() - .5) * .12); g.rotateY(a); g.translate(0, .10, 0); out.push(g); }
  return out;
}
export const flor = (nivel = 0) => nivel ? unir([...sepalos(1.95, 2, 5), ...petalos(1.28, 2, 4), ...estambres(24, 3), ...pistilos(12)]) : unir([...sepalos(1.95), ...petalos(1.28), ...estambres(64, 4), ...pistilos(40)]);
// Botón: cuerpo redondo como cebolla que termina en un pico largo (las puntas de los 5 sépalos).
// abierto: el globo, con los sépalos separándose y los pétalos blancos a la vista.
export function boton(a = 20, b = 14, abierto = false) {
  const pos = [], col = [], idx = [], c = new THREE.Color(), medio = new THREE.Color("#7f9a56"), claro = new THREE.Color("#c3d3a0"), rosa = new THREE.Color("#a0665a");
  const radio = (v) => (v < .42 ? .205 * Math.sqrt(Math.max(0, 1 - ((v - .22) / .23) ** 2)) : 0), R = (v) => Math.max(v < .43 ? radio(v) : 0, v > .22 ? .205 * Math.exp(-(((v - .22) / .20) ** 2)) + .085 * Math.max(0, 1 - v * 1.05) : 0, .011);
  if (!abierto) {
    for (let j = 0; j <= b; j++) for (let i = 0; i <= a; i++) { const v = (j / b) ** 1.15, an = i / a * 2 * Math.PI, costura = Math.abs(Math.sin(an * 2.5)) ** 6, r = R(v) * (1 + .045 * Math.cos(an * 5) * (v < .6 ? 1 : 0) + (v > .8 ? .5 * Math.cos(an * 5) : 0)); pos.push(Math.cos(an) * r, v * .80, Math.sin(an) * r); c.copy(medio).lerp(claro, Math.min(1, .04 + (1 - costura) ** 9 * .8)).lerp(rosa, v < .10 ? .55 : v > .7 ? .35 : 0); col.push(c.r, c.g, c.b); if (i && j) { const k = j * (a + 1) + i, m = k - a - 1; idx.push(m - 1, k - 1, m, m, k - 1, k); } }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(new Float32Array(pos.length / 3 * 2), 2)); g.setIndex(idx); g.computeVertexNormals(); return unir([g]);
  }
  const globo = mover(color(new THREE.SphereGeometry(.185, a, b), "#fbfbf4").scale(1, 1.32, 1), 0, .25, 0), p = globo.attributes.position; for (let i = 0; i < p.count; i++) { const an = Math.atan2(p.getZ(i), p.getX(i)), k = 1 + .05 * Math.cos(an * 5) * (p.getY(i) > .2 ? 1 : 0); p.setX(i, p.getX(i) * k); p.setZ(i, p.getZ(i) * k); } globo.computeVertexNormals();
  return unir([globo, ...corona(sepalo(.62, .25, .30, 4, a > 10 ? 8 : 4, 1), 5, .02, .52, .06)]);
}
// Flor que ya perdió los pétalos: cúpula de estambres que se van poniendo café, con el fruto naciendo al centro.
export const anteras = (nivel = 0) => unir([...estambres(nivel ? (nivel > 1 ? 7 : 20) : 58, 3, "#e6d6b4", "#8c5c38", .30), ...pistilos(nivel ? 6 : 34)]);
// Pedicelo de la flor: delgado y curvo, como gancho, porque la flor cuelga. Mide 1 de alto.
export function gancho(tramos = 8, lados = 5) {
  const g = new THREE.TubeGeometry(new THREE.CubicBezierCurve3(V(0, 0, 0), V(.52, -.34, 0), V(0, .30, 0), V(0, 1, 0)), tramos, .042, lados, false), p = g.attributes.position; return color(g, (x, y) => (y > .55 ? "#b98f78" : "#9db072"));
}
export function caliz() {              // sépalos largos hacia atrás y los estambres secos, café, en la base del fruto
  const r = azar(6), out = sepalos(2.15);
  for (let i = 0; i < 20; i++) { const g = mover(color(new THREE.CylinderGeometry(.006, .009, .2, 3, 1, true), "#8a5a34"), 0, .1, 0); g.rotateX(1.0 + r() * .7); g.translate(0, .02, .24); g.rotateY(i / 20 * 6.283); out.push(g); }
  return unir(out);
}
export const calizSimple = () => unir(sepalos(2.15, 2, 3));      // versiones livianas para ver de lejos
export const florSimple = (mini) => unir([...(mini ? [] : sepalos(1.95, 1, 3)), ...petalos(1.28, 1, 3), ...estambres(mini ? 4 : 9, 3)]);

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
