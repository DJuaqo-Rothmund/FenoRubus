// Lupa: una parte sola, en grande y desarmable. Cada pieza sabe hacia dónde se separa.
import * as THREE from "./three.min.js";
import * as F from "./formas.js";
import { azar } from "./texturas.js";
const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);
export const std = (o) => new THREE.MeshStandardMaterial({ roughness: .6, side: THREE.DoubleSide, ...o });

const cajaCana = (madera) => [
      ["Médula", "Tejido blando del centro. Es grande en la frambuesa; si se ve café, puede haber daño o enfermedad.", 0, madera ? .40 : .56, "#f1e9cf"],
      ["Xilema", madera ? "La madera. Sube agua y nutrientes desde la raíz por sus vasos." : "Sube agua y nutrientes desde la raíz. En la caña nueva va en haces separados.", madera ? .40 : .56, madera ? .73 : .70, "#e6d09a"],
      ["Cámbium", "Capa finísima que se divide: hacia adentro forma xilema y hacia afuera, floema. Engrosa la caña y ayuda a cerrar los cortes.", madera ? .73 : .70, madera ? .76 : .73, "#3f9a3a"],
      ["Floema", "Baja los azúcares que fabrican las hojas hacia raíces, brotes y frutos.", madera ? .76 : .73, madera ? .82 : .81, "#c08a45"],
      ["Corteza", "Protege y guarda reservas. En la caña nueva es verde y también hace fotosíntesis.", madera ? .82 : .81, .94, madera ? "#8b7a45" : "#94b65a"],
      [madera ? "Peridermis" : "Epidermis", madera ? "Capa de afuera, café, que se va descascarando en la caña de segundo año." : "Piel de la caña del año, con sus aguijones.", .94, 1, null]];
// Tallo por dentro: capas que salen una de otra, como un catalejo, con la savia moviéndose.
export function capas(pon, caja, piel, madera) {
  const r = azar(8);
    caja.forEach(([n, t, a, b, c], i) => {
      const L = 1.7, pts = [[a, -L / 2], [b, -L / 2], [b, L / 2], [a, L / 2], [a, -L / 2]].map(([x, y]) => new THREE.Vector2(Math.max(.0001, x * .42), y)), geo = new THREE.LatheGeometry(pts, 48).toNonIndexed(); geo.computeVertexNormals();
      const m = c ? std({ color: c, roughness: .75, flatShading: false }) : piel.clone(); if (!c) { m.side = THREE.DoubleSide; m.onBeforeCompile = () => {}; geo.attributes.uv.array.forEach((_, k, u) => { if (k % 2 === 0) u[k] *= 3; }); }
      const k = pon(geo, m, n, t, V(0, 1, 0), 1.35 - i * .54);
      if (n === "Xilema" || n === "Floema") {                 // savia en movimiento
        const cant = 34, q = new THREE.InstancedMesh(new THREE.SphereGeometry(.02, 8, 6), new THREE.MeshBasicMaterial({ color: n === "Xilema" ? "#2f8fe0" : "#ff9a2e" }), cant), s = Array.from({ length: cant }, () => [r() * 6.283, r()]);
        q.userData.savia = (tt) => { const M = new THREE.Matrix4(), R = (b * .42) - .010; s.forEach(([an, f], j) => { let y = (f + tt * .22) % 1; if (n === "Floema") y = 1 - y; q.setMatrixAt(j, M.makeTranslation(Math.cos(an) * R, (y - .5) * L, Math.sin(an) * R)); }); q.instanceMatrix.needsUpdate = true; };
        q.raycast = () => {}; k.add(q);
      }
    });
}
export function mesa() {                // donde se ponen las piezas; listo() la entrega armada
  const g = new THREE.Group(), piezas = [];
  const pon = (geo, m, n, t, dir, d) => { const k = new THREE.Mesh(geo, m); k.userData = { n, t, dir, d, base: V(), mio: V() }; g.add(k); piezas.push(k); return k; };
  return { g, pon, color: std({ vertexColors: true }), listo: () => { g.userData.piezas = piezas; separar(g, 0); return g; } };
}
export function armar(tipo, org, mat) {
  const { g, pon, color, listo } = mesa();
  if (tipo === "flor" || tipo === "boton") {
    pon(F.mover(F.peciolo().scale(.03, .7, .03), 0, -.7, 0), std({ color: "#8aa556" }), "Pedicelo", "Une la flor con el lateral y le lleva agua y azúcares.", V(0, -1, 0), .45);
    F.sepalos(1.5).forEach((k, i) => pon(k, color, "Sépalo", "Son 5. Protegen el botón y quedan en la planta después de cosechar el fruto.", rad(i, 5, 0, -.45), .55));
    F.petalos(1.12).forEach((k, i) => pon(k, color, "Pétalo", "Son 5, blancos y chicos. Caen pocos días después de abrir la flor.", rad(i, 5, .63, .05), .7));
    const e = F.estambres(60, 6); for (let i = 0; i < 6; i++) pon(F.unir(e.filter((_, k) => k % 6 === i)), color, "Estambres", "Parte masculina: el filamento sostiene la antera, que suelta el polen.", rad(i, 6, .3, .55), .75);
    const p = F.pistilos(70); pon(p[0], color, "Receptáculo", "Base cónica donde van los pistilos. En la frambuesa queda en la planta al sacar el fruto.", V(0, 1, 0), .35);
    pon(F.unir(p.slice(1)), color, "Pistilos", "Parte femenina. Cada pistilo polinizado forma una drupéola; si faltan, el fruto sale deforme o se desgrana.", V(0, 1, 0), 1.0);
    g.userData.r = 1.0;
  } else if (tipo === "fruto" || tipo === "receptaculo") {
    const c = org?.color || org?.hijos?.[0]?.color || new THREE.Color("#c4123c"), piel = new THREE.MeshPhysicalMaterial({ color: c, roughness: .28, clearcoat: .5, clearcoatRoughness: .3, transparent: true });
    const semilla = std({ color: "#d9b776", roughness: .8 }), gd = new THREE.SphereGeometry(.118, 14, 11), gs = new THREE.SphereGeometry(.042, 8, 6).scale(1, 1.5, .8);
    if (tipo === "fruto" || org?.hijos?.length) for (const k of F.drupeolas) {
      const n = V(Math.cos(k.a), (k.v - .42) * 1.7, Math.sin(k.a)).normalize(), d = pon(gd, piel, "Drupéola", "Un frutito completo: piel, pulpa y su propia semilla (pireno). Un fruto junta decenas de ellas.", n, .85); d.userData.base.copy(k.p); d.position.copy(k.p);
      const s = new THREE.Mesh(gs, semilla); s.quaternion.setFromUnitVectors(V(0, 1, 0), n); d.add(s);
    }
    pon(F.receptaculo().scale(1.32, 1.1, 1.32), std({ color: org?.zona || "#efe9cc", roughness: .8 }), "Receptáculo", "El «corazón»: blanco en el fruto inmaduro, amarillo o anaranjado en el sobremaduro. En la frambuesa se queda en la planta: por eso el fruto cosechado es hueco (en la mora se va con el fruto).", V(0, -1, 0), 1.0);
    F.sepalos(2.0).forEach((k, i) => pon(k.scale(1.15, 1.15, 1.15), color, "Sépalo", "Restos del cáliz de la flor. Se abren hacia atrás cuando el fruto madura.", rad(i, 5, 0, -1.6), .75));
    pon(F.mover(F.peciolo().scale(.035, .6, .035), 0, -.6, 0), std({ color: "#8aa556" }), "Pedicelo", "Sostiene el fruto en el lateral.", V(0, -1, 0), 1.5);
    g.userData = { r: 1.1, alSeparar: (e) => { piel.opacity = 1 - .72 * Math.min(1, e * 1.5); piel.depthWrite = e < .05; } }; g.rotation.z = Math.PI;
  } else if (tipo === "hoja") {
    const n = org?.foliolos || 5, geo = F.foliolo(mat.ancho, 14, 22), m = mat.hoja.clone(); m.onBeforeCompile = mat.hoja.onBeforeCompile;
    const h = (y, a, l, nom, dir, d) => { const k = pon(geo, m, nom, "La cara de arriba es verde; la de abajo es blanquecina por sus pelitos, típico de la frambuesa. Gírala para verla.", dir, d); k.userData.base.set(0, y, 0); k.position.set(0, y, 0); k.rotation.z = a; k.scale.setScalar(l); };
    h(.98, 0, 1, "Folíolo terminal", V(0, 1, .1), .5);
    for (const s of [1, -1]) { h(.78, -s * 1.08, .82, "Folíolo lateral", V(s * .8, .3, .2), .6); if (n === 5) h(.38, -s * 1.2, .68, "Folíolo basal", V(s * .9, -.1, .1), .6); }
    pon(F.peciolo().scale(.022, 1.02, .022), std({ color: "#86a052" }), "Pecíolo y raquis", "El eje de la hoja compuesta: la sostiene y la conecta con la caña.", V(0, -1, 0), .2);
    for (const s of [1, -1]) pon(F.mover(F.petalo(.22, .05, .1), s * .02, .02, 0, 0, 0, -s * .5), std({ color: "#8fae55" }), "Estípula", "Par de hojitas angostas en la base del pecíolo.", V(s, -.8, 0), .3);
    g.userData.r = 1.35; g.position.y = -.85;
  } else {
    // tallo: capas que salen una de otra, como un catalejo
    const madera = tipo === "floricana"; capas(pon, cajaCana(madera), mat[madera ? "floricana" : "primocana"], madera);
    g.userData.r = 1.15; g.rotation.z = -.18;
  }
  return listo();
}
export const rad = (i, n, giro, y) => { const a = i / n * 2 * Math.PI + giro; return V(Math.sin(a), y, Math.cos(a)).normalize(); };
export function separar(g, e) {
  for (const k of g.userData.piezas) k.position.copy(k.userData.base).addScaledVector(k.userData.dir, k.userData.d * e).add(k.userData.mio);
  g.userData.alSeparar?.(e);
}
