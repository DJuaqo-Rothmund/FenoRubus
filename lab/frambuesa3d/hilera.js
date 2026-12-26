// Plantas vecinas: copias livianas de una planta completa, para mostrar una hilera entera.
import * as THREE from "./three.min.js";
import * as F from "./formas.js";

// Une varias geometrías (posición, normal, uv) ya puestas en su lugar.
export function juntar(lista) {
  let nv = 0, ni = 0; for (const [g] of lista) { nv += g.attributes.position.count; ni += g.index ? g.index.count : g.attributes.position.count; }
  const pos = new Float32Array(nv * 3), nor = new Float32Array(nv * 3), uv = new Float32Array(nv * 2), idx = new Uint32Array(ni), N = new THREE.Matrix3(), v = new THREE.Vector3(); let a = 0, b = 0;
  for (const [g, m] of lista) {
    const p = g.attributes.position, n = g.attributes.normal, u = g.attributes.uv; if (m) N.getNormalMatrix(m);
    for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i); if (m) v.applyMatrix4(m); v.toArray(pos, (a + i) * 3); v.fromBufferAttribute(n, i); if (m) v.applyMatrix3(N).normalize(); v.toArray(nor, (a + i) * 3); if (u) { uv[(a + i) * 2] = u.getX(i); uv[(a + i) * 2 + 1] = u.getY(i); } }
    const c = g.index ? g.index.count : p.count; for (let i = 0; i < c; i++) idx[b + i] = a + (g.index ? g.index.getX(i) : i); a += p.count; b += c;
  }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(pos, 3)); g.setAttribute("normal", new THREE.BufferAttribute(nor, 3)); g.setAttribute("uv", new THREE.BufferAttribute(uv, 2)); g.setIndex(new THREE.BufferAttribute(idx, 1)); return g;
}

let livianas = null;
// Toma una planta ya creada y devuelve sus piezas livianas: [{geo, mat, matrices?, colores?, n?}]
export function hornear(pl, pita, matPita) {
  livianas ||= { hoja: F.foliolo(pl.mat.ancho, 2, 2), peciolo: F.peciolo(3, 1), aguijon: F.aguijon(), fruto: F.fruto(7, 4), flor: F.florSimple(1), boton: F.boton(5, 4), globo: F.boton(5, 3, true), anteras: F.anteras(2), gancho: F.gancho(3, 3), caliz: F.calizSimple(), receptaculo: F.receptaculo(2, 5) };
  const out = [], tubos = new Map(); pl.raiz.obj.updateWorldMatrix(true, true);
  const pon = (mat, g, m) => { if (!tubos.has(mat)) tubos.set(mat, []); tubos.get(mat).push([g, m]); };
  const ir = (o) => {
    if (!pl.visible(o)) return;
    if (o.tipo === "corona") for (const m of o.partes) pon(m.material, m.geometry, m.matrixWorld);
    else if (o.m && o.tipo !== "raiz") { const cana = o.tipo === "floricana" || o.tipo === "primocana", u = o.m.length - 1; pon(o.tipo === "ramillete" && !o.seco ? pl.mat.lateral : pl.pinta(o), F.tubo(o.m.filter((_, i) => i === u || i % (cana ? 2 : 3) === 0), cana ? 5 : 3), o.obj.matrixWorld); }
    o.hijos.forEach(ir);
  };
  ir(pl.raiz);
  for (const [mat, l] of tubos) out.push({ geo: juntar(l), mat, mio: true });
  if (pita?.length) out.push({ geo: juntar(pita.map((m) => [m.geometry, null])), mat: matPita, mio: true });
  for (const [k, b] of Object.entries(pl.b)) {
    const tapada = k === "caliz" || k === "receptaculo", mm = [], cc = [];
    for (let i = 0; i < b.n; i++) { const o = b.dueno[i]; let r = o; while (r.padre) r = r.padre; if (r !== pl.raiz || !pl.visible(o) || (tapada && o.hijos.length)) continue; for (let j = 0; j < 16; j++) mm.push(b.m.instanceMatrix.array[i * 16 + j]); for (let j = 0; j < 3; j++) cc.push(b.m.instanceColor.array[i * 3 + j]); }
    if (mm.length) out.push({ geo: livianas[k], mat: b.m.material, n: mm.length / 16, matrices: new THREE.InstancedBufferAttribute(new Float32Array(mm), 16), colores: new THREE.InstancedBufferAttribute(new Float32Array(cc), 3) });
  }
  return out;
}
export function montar(piezas) {          // un grupo con esas piezas; varias vecinas pueden compartirlas
  const g = new THREE.Group();
  for (const p of piezas) { let m; if (p.n) { m = new THREE.InstancedMesh(p.geo, p.mat, 0); m.instanceMatrix = p.matrices; m.instanceColor = p.colores; m.count = p.n; } else m = new THREE.Mesh(p.geo, p.mat); m.castShadow = m.receiveShadow = true; g.add(m); }
  return g;
}
export const desechar = (piezas) => piezas.forEach((p) => p.mio && p.geo.dispose());

// Dónde va cada planta. d: distancia sobre la hilera (m); desorden: corridas y con distinta forma.
export function sitios(n, d, desorden) {
  const k0 = n >> 1, out = [], az = (i) => { const x = Math.sin(i * 127.1 + 11.7) * 43758.5453; return x - Math.floor(x); };
  for (let i = 0; i < n; i++) { const j = i - k0, lejos = desorden && j ? 1 : 0, v = ((j % (desorden ? 5 : 3)) + (desorden ? 5 : 3)) % (desorden ? 5 : 3);
    out.push({ i, v, z: j * d + lejos * (az(i) - .5) * Math.min(.30, d - .27), x: lejos * (az(v + 50) - .5) * .17, vigor: lejos ? [1, .66, 1.04, .80, .92][v] : 1, giro: j ? j * 2.4 : 0, ops: [], piezas: null, grupo: null }); }
  return { lista: out, centro: k0, largo: 2 * k0 * d + 2.9 };
}
