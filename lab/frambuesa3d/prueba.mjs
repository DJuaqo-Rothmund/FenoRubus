// node lab/frambuesa3d/prueba.mjs — el plástico: hoyo, cortes, separación y reposo.
import assert from "node:assert";
import { Mulch } from "./mulch.js";
import { suelo } from "./terreno.js";
const piezas = (m) => { const g = [...Array(m.n).keys()], r = (i) => (g[i] === i ? i : (g[i] = r(g[i])));
  m.tris.forEach((t) => { g[r(t[0])] = r(t[1]); g[r(t[1])] = r(t[2]); }); return new Set(m.tris.map((t) => r(t[0]))).size; };
const area = (m) => m.tris.reduce((s, [a, b, c]) => { const U = m.uv; return s + Math.abs((U[b*2]-U[a*2])*(U[c*2+1]-U[a*2+1])-(U[c*2]-U[a*2])*(U[b*2+1]-U[a*2+1]))/2; }, 0);
const sim = (m, n) => { for (let i = 0; i < n; i++) m.paso(1 / 60, i / 60); for (let i = 0; i < m.n * 3; i++) assert(Number.isFinite(m.pos[i])); };
const m = new Mulch(), a0 = area(m);
assert.equal(piezas(m), 1); assert(m.tris.every((t) => new Set(t).size === 3));
const t0 = performance.now(); sim(m, 120); console.log("vértices", m.n, "ms/paso", ((performance.now() - t0) / 120).toFixed(2));
for (let i = 0; i < m.n; i++) assert(m.pos[i * 3 + 1] > suelo(m.pos[i * 3], m.pos[i * 3 + 2]) - .02);
// corte recto desde el hoyo: sigue de una pieza, no cambia el área y se abre
const linea = (m, ps) => { m.ultimo = -1; for (let i = 1; i < ps.length; i++) m.cortar(ps[i - 1], ps[i]); m.ultimo = -1; };
linea(m, [[.1, 0], [.2, .01], [.3, -.01], [.38, .02]]); assert.equal(piezas(m), 1); assert(Math.abs(area(m) - a0) < 1e-3); sim(m, 60);
// cuadrado cerrado en cualquier parte: sale un trozo
const c = m.copia(), n0 = m.n;
linea(m, [[-.05, .3], [.13, .33], [.11, .52], [-.09, .5], [-.05, .3], [-.03, .3033]]); assert.equal(piezas(m), 2); sim(m, 60);
// garabatos al azar: nunca se rompe la malla
let s = 7; const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
for (let k = 0; k < 14; k++) { let p = [(rnd() - .5) * 1, (rnd() - .5) * 1.5], l = [p]; for (let i = 0; i < 12; i++) l.push(p = [p[0] + (rnd() - .5) * .16, p[1] + (rnd() - .5) * .16]); linea(m, l); }
assert(m.tris.every((t) => new Set(t).size === 3)); assert(Math.abs(area(m) - a0) < 2e-3, area(m) - a0); sim(m, 120);
console.log("tras los cortes: vértices", m.n, "piezas", piezas(m), "área", area(m).toFixed(4), "de", a0.toFixed(4));
m.restaurar(c); assert.equal(m.n, n0); assert.equal(piezas(m), 1);
m.tomar(m.tris[900][0]); m.agarre.meta[1] += .5; sim(m, 60); m.soltar(); sim(m, 400); console.log("reposo", m.quieto > 0, "ok");
{ // dos cortes que no alcanzan a tocarse (1,5 cm) se unen
  const q = new Mulch(); q.nuevoTrazo = true; linea(q, [[.1, .2], [.1, .5]]); const b = q.bordeCerca([.115, .4]); assert(b && Math.abs(b[0] - .1) < .012); assert.equal(q.bordeCerca([.3, .4]), null);
  q.ultimo = -1; q.nuevoTrazo = true; q.cortar(b, [.115, .4]); q.cortar([.115, .4], [.3, .4]); assert.equal(q.bordeCercaLibre([.3, .4]), null); sim(q, 30); console.log("unión de cortes ok"); }
