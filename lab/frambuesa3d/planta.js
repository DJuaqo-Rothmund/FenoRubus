// La planta: un árbol de órganos (corona › cañas › laterales › hojas, flores y frutos).
// Cada órgano se puede doblar, arrancar o cortar; lo que se suelta pasa a ser un cuerpo que cae.
import * as THREE from "./three.min.js";
import { azar } from "./texturas.js";
import { CANA, MEDIDA } from "./medida.js";
import { juntar } from "./hilera.js";
import { turnoDe, avanceEn } from "./estadios.js";
import * as F from "./formas.js";
import { ALTO, suelo } from "./terreno.js";
const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), Q = () => new THREE.Quaternion(), M = () => new THREE.Matrix4();
const UP = V(0, 1, 0), CERO = M().makeScale(0, 0, 0);
export const ALAMBRE = { arriba: 1.16, medio: .55, atado: .30 };      // alturas sobre el camellón (m)
export const APARTAR = { floricana: .34, primocana: .34, lateral: .15, ramillete: .07, hoja: .09, flor: .05, boton: .04, receptaculo: .05, fruto: .045, raiz: .12, corona: 0 };
export const TIRON = { floricana: .34, primocana: .30, lateral: .16, ramillete: .09, hoja: .08, flor: .035, boton: .035, receptaculo: .05, fruto: .05, raiz: .2 };

// Colores según madurez, tomados de las fotos: verde grisáceo, crema, salmón, rojo. El receptáculo
// también cambia: blanco verdoso en el fruto inmaduro, amarillo y casi naranjo en el sobremaduro.
const TONOS = [[.05, "#84974f"], [.32, "#adb562"], [.48, "#dfcb80"], [.60, "#eda865"], [.70, "#ea6247"], [.82, "#d3203c"], [.92, "#b41434"], [1, "#7c0d2b"]];
const ZONA = [[0, "#dfe3c0"], [.6, "#efe9cc"], [.74, "#ecd88c"], [.88, "#e5ae4e"], [1, "#d97f2c"]];
function tono(t, m) { let i = 1; while (i < t.length - 1 && m > t[i][0]) i++; const [a, x] = t[i - 1], [b, y] = t[i]; return new THREE.Color(x).lerp(new THREE.Color(y), Math.min(1, Math.max(0, (m - a) / (b - a)))); }

// Peso del fruto maduro: entre 2,8 y 3,7 g, distinto en cada uno. De ahí sale su tamaño: el volumen de
// la forma (0,619 con escala 1, ya sin el hueco del receptáculo) por 0,8 g/cm³, que descuenta los
// espacios entre drupéolas. Un fruto de 3,25 g mide cerca de 2 cm.
const PESO = [2.8, 3.7], escalaDe = (gramos) => Math.cbrt(gramos / (.619 * .8 * 1e6));

export class Banco {                          // muchas copias de una misma forma en un solo dibujo
  constructor(escena, geo, mat, max) {
    this.m = new THREE.InstancedMesh(geo, mat, max); this.m.frustumCulled = false; this.m.castShadow = this.m.receiveShadow = true;
    this.m.boundingSphere = new THREE.Sphere(V(), 50); this.dueno = []; this.m.userData.banco = this; this.max = max; this.vaciar(); escena.add(this.m);
  }
  vaciar() { this.n = 0; this.dueno.length = 0; this.m.count = 0; }
  poner(org, local, col) {
    if (this.n >= this.max) return;
    const i = this.n++; this.dueno[i] = org; this.m.count = this.n; this.m.setColorAt(i, col); org.copias.push({ b: this, i, local, col });
    if (this.m.instanceColor) this.m.instanceColor.needsUpdate = true;
  }
}

export class Planta {
  constructor(escena, mat) {
    this.escena = escena; this.mat = mat; this.cuerpos = []; this.separacion = 0; this.oculto = new Set();
    const b = (g, m, n) => new Banco(escena, g, m, n);
    this.b = this.bancos(b, mat);
    this.base = new THREE.Group(); this.base.position.set(0, ALTO - .012, 0); escena.add(this.base);
  }
  bancos(b, mat) {
    return { hoja: b(F.foliolo(mat.ancho), mat.hoja, 8000), peciolo: b(F.peciolo(), mat.verde, 7000), aguijon: b(F.aguijon(), mat.aguijon, 1700), fruto: b(F.fruto(), mat.fruto, 1600),
      flor: b(F.flor(), mat.flor, 1600), boton: b(F.boton(), mat.flor, 1600), globo: b(F.boton(16, 10, true), mat.flor, 1600), anteras: b(F.anteras(), mat.flor, 1600), gancho: b(F.gancho(), mat.flor, 1600), caliz: b(F.caliz(), mat.flor, 1600), receptaculo: b(F.receptaculo(), mat.receptaculo, 1600) };
  }
  mallas() { return [...Object.values(this.b).map((b) => b.m), ...this.tallos]; }

  // ------------------------------------------------------------ crear
  // De lejos se dibujan formas más simples: con una caña real hay cientos de frutos.
  niveles() { const hoja = (x, y) => F.foliolo(this.mat.ancho, x, y); return { fruto: [F.fruto(20, 12), F.fruto(14, 9), F.fruto(10, 7)], caliz: [this.b.caliz.m.geometry, F.calizSimple(), F.calizSimple()], flor: [this.b.flor.m.geometry, F.flor(1), F.florSimple()], anteras: [this.b.anteras.m.geometry, F.anteras(1), F.anteras(2)], boton: [this.b.boton.m.geometry, F.boton(10, 8), F.boton(6, 5)], globo: [this.b.globo.m.geometry, F.boton(10, 7, true), F.boton(6, 4, true)], gancho: [this.b.gancho.m.geometry, F.gancho(5, 3), F.gancho(3, 3)], receptaculo: [this.b.receptaculo.m.geometry, F.receptaculo(4, 10), F.receptaculo(3, 7)], hoja: [this.b.hoja.m.geometry, hoja(4, 6), hoja(2, 4)] }; }
  livianas() { return { hoja: F.foliolo(this.mat.ancho, 2, 2), peciolo: F.peciolo(3, 1), aguijon: F.aguijon(), fruto: F.fruto(7, 4), flor: F.florSimple(1), boton: F.boton(5, 4), globo: F.boton(5, 3, true), anteras: F.anteras(2), gancho: F.gancho(3, 3), caliz: F.calizSimple(), receptaculo: F.receptaculo(2, 5) }; }      // para las vecinas
  detalle(d) {                             // d: distancia de la cámara. 0 de cerca, 1 a media distancia, 2 la planta entera
    const n = d < .75 ? 0 : d < 2.1 ? 1 : 2; if (n === this.nivel) return; this.nivel = n;
    const g = (this.geos ||= this.niveles());
    for (const k in g) this.b[k].m.geometry = g[k][n]; this.mat.ramillete.visible = n < 2;
  }
  iniciar(semilla, est, amarre) {
    this.amarre = amarre;
    this.limpiar(true); for (const b of Object.values(this.b)) b.vaciar();
    this.base.clear(); this.tallos = []; this.org = new Map(); this.num = 0; this.ncana = -1; this.medidaPuesta = false; this.viaje = null; this.b.aguijon.m.visible = true; this.r = azar(semilla * 7919 + 13); this.est = est; this.muelles = new Set();
    this.raiz = this.organo("corona", null, V(), Q(), V()); this.base.add(this.raiz.obj); return this.raiz;
  }
  crear(semilla, est, amarre = false) {          // est: uno de ESTADIOS
    const raiz = this.iniciar(semilla, est, amarre), r = this.r;
    // Primero las floricañas y afuera las primocañas. Cada caña tiene su propio azar: así la misma
    // planta conserva su forma al pasar de un estadio a otro.
    const nf = est.flori ? this.floris || 4 : 0, np = est.primo ? est.primoN || this.primos || 4 : 0, giro = r() * 6.28, otra = (k) => { this.r = azar(semilla * 7919 + 131 * (k + 1)); this.semillaCana = semilla * 7919 + 131 * (k + 1); };
    // Las floricañas nacen de la corona. De las primocañas, una (a veces dos) sale de la corona y las
    // demás brotan de la raíz, más lejos, directo desde el suelo.
    const bases = []; for (let i = 0; i < nf; i++) { otra(i); bases.push([giro + i * 6.283 / nf + (this.r() - .5) * .8, .016 + this.r() * .022]); }
    this.r = azar(semilla * 7919 + 77); this.corona(raiz, est.corona ?? 3, bases);
    bases.forEach(([az, rad], i) => { otra(i); this.cana(raiz, "floricana", (.84 + .16 * this.r()) * (this.vigor || 1), az, rad, .020); });
    const cerca = nf ? 1 + (semilla % 3 === 0 ? 1 : 0) : Math.ceil(np / 2);
    for (let i = 0; i < np; i++) { otra(40 + i); const largo = est.primo * (.9 + .14 * this.r()) * (est.primo > .1 ? this.vigor || 1 : 1), az = giro + 1.1 + i * 6.283 / np + this.r() * .5, junto = i < cerca, rad = junto ? .034 + this.r() * .012 : .078 + this.r() * .032;
      if (!junto) this.tallo("raiz", raiz, V(), Q(), V(Math.cos(az), -.6, Math.sin(az)), Array.from({ length: 12 }, (_, j) => { const f = j / 11, d = .012 + (rad - .012) * Math.min(1, f * 1.12) ** .9, w = az + Math.sin(f * 5) * .12 * (1 - f); return { p: V(Math.cos(w) * d, -.014 - .034 * Math.sin(Math.min(1, f * 1.05) * Math.PI) ** .7 + .018 * f ** 6, Math.sin(w) * d), r: .0034, s: f * (rad + .05) }; }), 6);
      this.cana(raiz, "primocana", largo, az, rad, junto ? .012 : -.024); }
    this.aplicarOcultos(); this.separar(this.separacion); this.sincronizar(raiz);
  }
  organo(tipo, padre, p, q, dir, id) {
    const o = { id: id || ++this.num, tipo, padre, hijos: [], copias: [], obj: new THREE.Group(), p: p.clone(), q: q.clone(), dir };
    o.obj.position.copy(p); o.obj.quaternion.copy(q); this.org.set(o.id, o);
    if (padre) { padre.hijos.push(o); padre.obj.add(o.obj); }
    return o;
  }
  // Corona: tronco leñoso y nudoso, a medio enterrar, con un engrosamiento donde nace cada floricaña
  // y los tocones de las cañas podadas en años anteriores.
  corona(raiz, etapa, bases) {
    const r = this.r, t = .55 + etapa * .15, piezas = [], cortes = [], R = .052 * t, H = .034 * t, pon = (g, x, y, z, q) => piezas.push([g, M().compose(V(x, y, z), q || Q(), V(1, 1, 1))]);
    const bola = (rx, ry, sx, sy, k) => { const g = new THREE.SphereGeometry(1, sx, sy), p = g.attributes.position; for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), n = 1 + k * (.5 * Math.sin(x * 5 + z * 4 + 1) + .3 * Math.sin(y * 9 + x * 8) + .22 * Math.sin(z * 13 - y * 6)); p.setXYZ(i, x * rx * n, y * ry * n, z * rx * n); } const u = g.attributes.uv; for (let i = 0; i < u.count; i++) u.setXY(i, u.getX(i) * 3, u.getY(i) * 1.5); g.computeVertexNormals(); return g; };
    pon(bola(R, H, 34, 22, .30), 0, -.006, 0);
    for (const [az, rad] of bases) pon(bola(.0165, .013, 14, 10, .30), Math.cos(az) * rad, .016, Math.sin(az) * rad);
    if (etapa > 1) for (let i = 0; i < 4; i++) { const az = r() * 6.283, d = .012 + r() * .032, h = .016 + r() * .022, g0 = .0055 + r() * .003, q = Q().setFromUnitVectors(UP, V(Math.cos(az) * .45, 1, Math.sin(az) * .45).normalize()), g = new THREE.CylinderGeometry(g0, g0 * 1.35, h, 10, 1, true), c = new THREE.CircleGeometry(g0, 12); g.translate(0, h / 2, 0); c.rotateX(-Math.PI / 2); c.translate(0, h, 0);
      if (bases.some(([a, k]) => Math.hypot(Math.cos(a) * k - Math.cos(az) * d, Math.sin(a) * k - Math.sin(az) * d) < .013)) continue; pon(g, Math.cos(az) * d, .014, Math.sin(az) * d, q); cortes.push([c, M().compose(V(Math.cos(az) * d, .014, Math.sin(az) * d), q, V(1, 1, 1))]); }
    this.malla(raiz, juntar(piezas), this.mat.corona); if (cortes.length) this.malla(raiz, juntar(cortes), this.mat.tocon);
    const n = 6 + etapa * 3;
    for (let i = 0; i < n; i++) this.raicilla(raiz, i / n * 6.28 + r() * .5, (.12 + r() * .2) * (.5 + etapa * .17), .0028 + r() * .0022, 0);
  }
  raicilla(padre, az, largo, rad, nivel) {
    const r = this.r, pts = [], n = 10, d = V(Math.cos(az) * .9, nivel ? -.3 - r() * .5 : -.35 - r() * .9, Math.sin(az) * .9).normalize(), p = V(Math.cos(az) * .02, nivel ? 0 : -.015, Math.sin(az) * .02);
    if (nivel) p.set(0, 0, 0);
    for (let i = 0; i <= n; i++) { pts.push({ p: p.clone(), r: rad * (1 - i / n * .85), s: i / n * largo }); d.x += (r() - .5) * .5; d.z += (r() - .5) * .5; d.y += (r() - .62) * .25; d.normalize(); p.addScaledVector(d, largo / n); }
    const o = this.tallo("raiz", padre, V(), Q(), V(Math.cos(az), -.6, Math.sin(az)), pts, 5);
    if (!nivel) for (let i = 0; i < 4; i++) { const m = F.enS(o.m, largo * (.25 + i * .18)); const h = this.raicilla(o, az + (r() - .5) * 2.4, largo * .42, rad * .5, 1); h.p.copy(m.p); h.obj.position.copy(m.p); h.s = m.s; }
    return o;
  }
  tallo(tipo, padre, p, q, dir, pts, lados, id, extra) {
    const o = Object.assign(this.organo(tipo, padre, p, q, dir, id), extra); o.m = F.marcos(pts); o.lados = lados; o.partes = []; this.dibujarTallo(o); return o;
  }
  malla(o, g, mat) { const m = new THREE.Mesh(g, mat); m.castShadow = m.receiveShadow = true; m.userData.org = o; o.obj.add(m); this.tallos.push(m); (o.partes ||= []).push(m); return m; }
  dibujarTallo(o) {
    for (const m of o.partes) { o.obj.remove(m); m.geometry.dispose(); this.tallos.splice(this.tallos.indexOf(m), 1); }
    o.partes = []; this.malla(o, F.tubo(o.m, o.lados), this.pinta(o));
    const tapa = (k, s, visible) => {                       // cara del corte: ahí se ve la parte vascular
      const g = new THREE.CircleGeometry(k.r * .995, 20), q = Q().setFromUnitVectors(V(0, 0, 1), k.t.clone().multiplyScalar(s));
      g.applyQuaternion(q); g.translate(k.p.x + k.t.x * s * 2e-4, k.p.y + k.t.y * s * 2e-4, k.p.z + k.t.z * s * 2e-4);
      const m = this.malla(o, g, visible ? this.mat.corte[this.madera(o) ? "floricana" : "primocana"] : this.pinta(o)); m.userData.corte = visible; };
    if (o.tipo !== "raiz") { if (o.cortado || !["lateral", "ramillete"].includes(o.tipo)) tapa(o.m[o.m.length - 1], 1, o.cortado); if (o.suelto) tapa(o.m[0], -1, true); }
  }
  madera(o) { return o.tipo === "floricana" || !!o.lignea; }
  pinta(o) { return o.lignea || (o.seco && o.tipo !== "raiz") ? this.mat.floricana : this.mat[o.tipo]; }     // lo lignificado o seco va café

  // Nudos de una floricaña a partir de la caña patrón. La primera es la caña medida, tal cual; las
  // demás siguen el mismo patrón con variación, para que no salgan calcadas.
  nudosDe(escala, exacta) {
    const r = this.r, out = []; let antes = 0, s = 0;
    for (const [h, ...ye] of CANA) { s += (h - antes) * (exacta ? 1 : escala * (.85 + r() * .3)); antes = h; out.push({ s, yemas: ye.map(([l, t]) => ({ l: exacta ? l : l * escala * (.8 + r() * .4), t })) }); }
    if (!exacta) for (const n of out) if (n.yemas.length > 1 && r() < .4) n.yemas.reverse();
    return out;
  }
  cana(raiz, tipo, largo, az, radio, y0 = 0) {
    const r = this.r, flori = tipo === "floricana", exacta = flori && !this.medidaPuesta && (this.vigor || 1) === 1, nudos = flori ? this.nudosDe(largo, exacta) : null; if (flori) { this.medidaPuesta = true; largo = nudos[nudos.length - 1].s; }
    const pts = [], fuera = V(Math.cos(az), 0, Math.sin(az)), p = fuera.clone().multiplyScalar(radio); p.y = y0;
    const ab = flori ? .05 + r() * .09 : .015 + r() * .045, d = V(fuera.x * ab, 1, fuera.z * ab).normalize(), r0 = (flori ? .0070 : .0066) * (largo < .3 ? .5 : largo < .6 ? .75 : 1) * (.9 + r() * .25);
    // puntos de la caña: en la floricaña, uno en cada nudo (más grueso y con un leve quiebre) y dos por entrenudo
    const ss = [0]; if (flori) { let a = 0; for (const n of nudos) { ss.push(a + (n.s - a) * .34, a + (n.s - a) * .72, n.s); a = n.s; } } else for (let i = 1; i <= 30; i++) ss.push(i / 30 * largo);
    ss.forEach((s, i) => {
      const f = s / largo, ds = i ? s - ss[i - 1] : 0, nudo = flori && i && i % 3 === 0; if (i) p.addScaledVector(d, ds);
      pts.push({ p: p.clone(), r: r0 * (1 - f * (flori ? .62 : .72)) * (nudo ? 1.17 : 1) * (1 + (flori ? .75 : .2) * Math.exp(-s / .014)), s });
      const k = ds / largo * 30, cae = flori ? .034 * largo : .004; d.addScaledVector(fuera, cae * f * f * 1.6 * k); if (flori) { d.y -= .075 * f * f * k; if (nudo) { d.x += (r() - .5) * .06; d.z += (r() - .5) * .06; } } else { d.x += (r() - .5) * .022; d.z += (r() - .5) * .022; d.y += .03; } d.normalize();
    });
    if (flori && this.amarre) this.conducir(pts, largo);
    const est = this.est, o = this.tallo(tipo, raiz, V(), Q(), fuera.clone().setY(.12), pts, 9, undefined, { seco: flori && est.seca, lignea: !flori && est.otono > 2 }); o.atada = flori && this.amarre;
    for (let i = 0, k = flori ? 34 : 80 * largo; i < k; i++) this.espina(o, r() * largo * .9 + .01, r() * 6.28);
    let g = r() * 6.28;
    if (!flori) {                          // entrenudos cortos en la base, largos al medio y apretados en la punta, que sigue creciendo
      if (est.otono > 2) { for (let s = .06; s < largo; s += .03 + Math.min(.08, s * .08), g += 2.513) this.yema(o, s, g); return o; }
      for (let s = largo < .06 ? .010 : largo < .3 ? .03 : .05; s < largo - .003; g += 2.513) {
        const f = s / largo, k = f > .8 ? 1 - (f - .8) * 3.4 : f < .15 ? .75 : 1;
        this.hoja(o, s, g, .112 * k * (largo < .06 ? .25 : largo < .3 ? .55 : largo < .6 ? .8 : 1) * (.88 + r() * .25), f < .85 && largo > .3 ? 5 : 3, f > .84 ? 1 : 0, f > .88 ? 1.1 : .55);
        s += Math.max(.010, Math.min((largo < .6 ? .04 : .05) + Math.min(.06, s * .07), (largo - s) * .28)) * (.85 + r() * .3);
      }
      return o;
    }
    o.nudos = nudos; o.medida = exacta && MEDIDA && !this.vecina; const brota = est.lat === 0, seca = est.seca;
    nudos.forEach((n, i) => { g += 2.513;        // filotaxia 2/5; la segunda yema sale al lado de la primera, en el mismo nudo
      if (i === nudos.length - 1) { if (!seca && (est.punta || est.lat)) this.hoja(o, n.s - .001, g, brota ? est.punta : .05 * Math.min(1, est.lat + .4), 3, 1, 1.6); return; }
      n.yemas.forEach(({ l, t }, j) => { this.r = azar(this.semillaCana + i * 17 + j * 7 + 5); const r = this.r, a = g + (n.yemas.length > 1 ? (j ? .4 : -.4) : 0), actual = l * est.lat; let h;
        if (!t) return this.yema(o, n.s, a, 1);
        if (brota) { this.yema(o, n.s, a, est.yema); if (est.punta) for (let k = 0; k < (est.punta > .02 ? 2 : 1); k++) h = this.hoja(o, n.s, a + k * .5, est.punta * (.8 + r() * .4), est.punta > .02 ? 3 : 1, 1, 1.5); }
        else if (actual < .045) { if (!seca) h = this.hoja(o, n.s, a, .028 + actual * .7, 3, 1, 1.2); } else h = this.lateral(o, n.s, a, actual, seca, t === "P", l);
        if (h) h.nota = { n: i + 1, alt: n.s, ent: n.s - (i ? nudos[i - 1].s : 0), largo: l, actual: brota ? 0 : actual, t, real: o.medida };
      }); });
    return o;
  }
  yema(o, s, a, t = 1) {                   // yema: cono café pegado a la caña, más gordo y claro al hincharse
    const k = F.enS(o.m, s), n = k.n.clone().multiplyScalar(Math.cos(a)).addScaledVector(k.b, Math.sin(a));
    this.b.aguijon.poner(o, M().compose(k.p.clone().addScaledVector(n, k.r * .85), Q().setFromUnitVectors(UP, n.clone().addScaledVector(k.t, .9).normalize()), V(.0095 * t, .0085 * (.6 + t * .4), .0095 * t)), new THREE.Color(t > 1.4 ? "#a5744e" : "#7a4a30")); o.copias[o.copias.length - 1].s = s;
  }
  // Amarre: las floricañas se juntan, suben derechas y en el alambre de arriba se acuestan,
  // todas hacia el mismo lado (a lo largo de la hilera, +z).
  conducir(pts, largo) {
    const i = this.ncana = ((this.ncana ?? -1) + 1) % 15, H = ALAMBRE.arriba + .012 + (i % 3) * .011, R = .17, p0 = pts[0].p.clone(), ex = ((i % 3) - 1) * .017 - (this.desvio || 0), ez = (i % 5 - 2) * .02, A = H - R, arco = R * Math.PI / 2, r = this.r;
    const s0 = Math.min(.36, A), fase = i * 1.3;
    for (const q of pts) { const s = q.s;
      if (s < A) { const f = Math.min(1, s / s0), k = f * f * (3 - 2 * f); q.p.set(p0.x * (1 - k) + ex * k + Math.sin(s * 9 + fase) * .006 * k, p0.y + s * (1 - .02), p0.z * (1 - k) + ez * k + Math.cos(s * 7 + fase) * .006 * k); }
      else if (s < A + arco) { const a = (s - A) / R; q.p.set(ex, p0.y + A * .98 + Math.sin(a) * R, ez + (1 - Math.cos(a)) * R); }
      else { const l = s - A - arco; q.p.set(ex * (1 - Math.min(1, l * 3) * .5) + Math.sin(l * 11 + fase) * .006, p0.y + A * .98 + R + Math.sin(l * 8 + fase) * .005, ez + R + l); } }
  }
  espina(o, s, a) {
    const k = F.enS(o.m, s), n = k.n.clone().multiplyScalar(Math.cos(a)).addScaledVector(k.b, Math.sin(a)), L = .0022 + this.r() * .0018;
    this.b.aguijon.poner(o, M().compose(k.p.clone().addScaledVector(n, k.r * .9), Q().setFromUnitVectors(UP, n.addScaledVector(k.t, -.25).normalize()), V(L * .8, L, L * .8)), new THREE.Color(o.tipo === "floricana" ? "#8d6b52" : "#a5574a"));
    o.copias[o.copias.length - 1].s = s;
  }
  // orientación: +y hacia afuera del tallo y la cara de arriba (+z) mirando al cielo
  union(o, s, a, sube) {
    const k = F.enS(o.m, s), n = k.n.clone().multiplyScalar(Math.cos(a)).addScaledVector(k.b, Math.sin(a)), y = n.clone().addScaledVector(k.t, sube).addScaledVector(UP, .95 * Math.max(0, 1 - Math.abs(k.t.y) * 1.5)).normalize();   // en la caña acostada, todo brota hacia arriba
    let x = V().crossVectors(y, UP); if (x.lengthSq() < 1e-4) x.set(1, 0, 0); x.normalize();
    return { p: k.p.clone().addScaledVector(n, k.r * .8), q: Q().setFromRotationMatrix(M().makeBasis(x, y, V().crossVectors(x, y))), dir: y };
  }
  hoja(o, s, a, L, n, joven, sube, seca) {
    const r = this.r, ot = seca ? 0 : this.est.otono, cae = this.est.otono; if (cae > 2 || (cae > 1 && r() < .62)) return null;       // ya se cayó
    const u = this.union(o, s, a, sube), h = this.organo("hoja", o, u.p, u.q, u.dir); h.s = s; h.foliolos = n; h.seca = seca;
    const pec = L * (.62 + r() * .25), raq = n === 5 ? L * .42 : 0, verde = new THREE.Color(seca ? "#a07c4a" : joven ? "#a8bd62" : "#86a052"), fin = pec + raq + L * .16;
    this.b.peciolo.poner(h, M().compose(V(), Q(), V(L * .015 + .0004, fin, L * .015 + .0004)), verde);
    const pon = (y, ang, l, lado) => {
      const q = Q().setFromEuler(new THREE.Euler(0, 0, ang)).multiply(Q().setFromEuler(new THREE.Euler(-(seca ? .9 : joven ? .1 : .34) - r() * (joven ? .1 : .5), lado * .18 + (r() - .5) * .3, 0)));
      const k = .88 + r() * .22, c = seca ? new THREE.Color(6 * k, 1.35 * k, 1.7 * k) : joven ? new THREE.Color(1.5 * k, 1.32 * k, .95 * k) : new THREE.Color(k * (.95 + r() * .15), k, k * .95); if (ot) { const x = r(); if (x < .85) c.multiply(new THREE.Color(11 - x * 3, 3.3 - x * 2.9, 1.1)); }
      this.b.hoja.poner(h, M().compose(V(0, y, 0), q, V(l * (joven ? .82 : 1), l, l)), c);
    };
    pon(fin, (r() - .5) * .15, L, 0);
    if (n > 1) for (const l of [1, -1]) { pon(pec + raq, l * -(1.0 + r() * .2), L * .82, l); if (n === 5) pon(pec, l * -(1.12 + r() * .2), L * .7, l); }
    return h;
  }
  // Lateral frutal, como en las fotos de terreno: nudos cada vez más cortos hacia la punta. En los
  // de abajo, una hoja y de su axila un ramillete de 2 o 3 frutos; en la punta, frutos solos muy
  // juntos y el terminal, que madura primero. La madurez avanza de la punta hacia la caña.
  lateral(cana, s, a, largo, seca, fruta = true, final = largo) {
    const r = this.r, u = this.union(cana, s, a, .75), pts = [], n = Math.round(9 + largo * 14), d = V(0, 1, 0), p = V(), abajo = V(0, -1, 0).applyQuaternion(u.q.clone().invert()), est = this.est, peso = (fruta ? .65 + .85 * Math.min(1, Math.max(0, est.v - 1.3) / .7) : .65) * Math.min(1.5, Math.max(.35, largo / .32)) / n;
    for (let i = 0; i <= n; i++) { const f = i / n; pts.push({ p: p.clone(), r: (.0019 + largo * .0024) * (1 - f * .6), s: f * largo }); d.addScaledVector(abajo, peso * f); d.x += (r() - .5) * 1.1 / n; d.z += (r() - .5) * .9 / n; d.normalize(); p.addScaledVector(d, largo / n); }
    const o = this.tallo("lateral", cana, u.p, u.q, u.dir, pts, 6, undefined, { seco: seca }); o.s = s;
    // nudos contados desde la punta: 8 mm entre los últimos y hasta 6 cm abajo
    const nudos = []; for (let e = largo - .008, i = 0; e > .012; i++) { nudos.push(e); e -= [.009, .012, .017, .026, .036, .046][i] ?? .058; }
    const nf = !fruta || est.v < 0 ? 0 : final < .12 ? 1 : final < .25 ? 3 : final < .40 ? 5 : 7, avance = r() * .16; let g = r() * 6.28;
    nudos.forEach((e, i) => {
      g += 2.513; const L = Math.min(.105, .018 + i * .0125) * Math.min(1, .55 + largo * 1.6) * (.9 + r() * .2);
      if (!seca || i > nudos.length - 3) this.hojaL(o, e, g, L, seca, i > 3 ? 3 : 1);
      if (i >= nf) return;
      const m = F.enS(o.m, e), lado = m.n.clone().multiplyScalar(Math.cos(g + .5)).addScaledVector(m.b, Math.sin(g + .5)), v = this.avance(avance - (i + 1) * .088 * est.d + (r() - .5) * .10), abre = .3 + .7 * Math.min(1, Math.max(0, est.v));
      // carga: con más cañas por metro, cada una lleva menos fruta en los nudos de abajo
      if (i > 2 && r() > (this.carga ?? .55)) return;
      if (i > 2) this.ramillete(o, m, lado, (.030 + i * .008) * (.85 + r() * .35) * abre, v, abajo, i > 4 && r() < .5 ? 2 : 1);
      else this.organoFloral(o, m, this.haciaAbajo(lado.multiplyScalar(.75).addScaledVector(m.t, .9), abajo, v), .017 + r() * .009, v);
    });
    if (nf) { const m = F.enS(o.m, largo), v = this.avance(avance); this.organoFloral(o, m, this.haciaAbajo(m.t.clone(), abajo, v), .014 + r() * .006, v); }
    return o;
  }
  avance(dif) { const v = this.est.v; if (this.est.turno) return v + dif; return Math.max(v > 2.3 ? 1.55 : .05, Math.min(this.est.techo || (v < .9 ? .87 : v < 1 ? .99 : 3), v + dif)); }       // ver «v» en estadios.js
  haciaAbajo(d, abajo, v) { return d.normalize().addScaledVector(abajo, v > 1.4 ? .55 + Math.max(0, v - 2) * .9 : v > .60 ? 1.15 : v > .45 ? .2 : -.25).normalize(); }
  ramillete(lat, m, lado, largo, v, abajo, extra) {      // eje que sale de la axila: su fruto terminal y 1 o 2 más atrasados
    const r = this.r, y = lado.addScaledVector(m.t, .85).normalize(), q = Q().setFromUnitVectors(UP, y), ab = abajo.clone().applyQuaternion(q.clone().invert()), pts = [], n = 6, d = V(0, 1, 0), p = V();
    for (let i = 0; i <= n; i++) { pts.push({ p: p.clone(), r: .0015 * (1 - i / n * .35), s: i / n * largo }); if (v > 1.3) d.addScaledVector(ab, .13); d.normalize(); p.addScaledVector(d, largo / n); }
    const o = this.tallo("ramillete", lat, m.p, q, y, pts, 5, undefined, { seco: lat.seco }); o.s = m.s; const fin = F.enS(o.m, largo), g = r() * 6.28;
    this.organoFloral(o, fin, this.haciaAbajo(fin.t.clone(), ab, v), .020 + r() * .010, v);
    for (let i = 0; i < extra; i++) { const k = F.enS(o.m, largo * (.80 - i * .10)), a = g + i * 2.9, l = k.n.clone().multiplyScalar(Math.cos(a)).addScaledVector(k.b, Math.sin(a)).addScaledVector(k.t, .75); this.organoFloral(o, k, this.haciaAbajo(l, ab, v), .022 + r() * .012, Math.max(.05, v - (.17 + r() * .14) * this.est.d)); }
    return o;
  }
  hojaL(o, s, a, L, seca, fol = 3) {            // hoja de lateral: la cara de arriba también al cielo, aunque el lateral esté inclinado
    const h = this.hoja(o, s, a, L, fol, 0, .6, seca); if (!h) return null; const qp = o.q, y = h.dir.clone().applyQuaternion(qp); y.y = Math.max(y.y, -.15); y.normalize();
    const x = V().crossVectors(y, UP).normalize(), q = Q().setFromRotationMatrix(M().makeBasis(x, y, V().crossVectors(x, y))); h.q.copy(qp).invert().multiply(q); h.obj.quaternion.copy(h.q); return h;
  }
  organoFloral(o, m, dir, l, v) {           // v: 0-1 botón, 1-1,25 flor abierta, 1,25-2 fruto verde, 2-3 maduración
    const r = this.r, est = this.est, q = Q().setFromUnitVectors(UP, dir).multiply(Q().setFromAxisAngle(UP, r() * 6.28)), peso = PESO[0] + (PESO[1] - PESO[0]) * r(), T = escalaDe(peso) / 1.22, blanco = new THREE.Color(1, 1, 1), azarCosecha = r(); let turno = 0; if (est.turno) { this.refs?.push(v); turno = turnoDe(v); v = avanceEn(turno, est.turno); } if (v < 1) l *= .25 + .75 * v;
    const punta = (k) => M().compose(V(0, l, 0), Q(), V(k, k, k)), tipo = v < 1 ? "boton" : v < 1.25 ? "flor" : "receptaculo", x = this.organo(tipo, o, m.p, q, dir); x.s = m.s; x.turno = turno; x.pesa = peso;
    const cuelga = v > .60 && v < 1.5 && !est.seca; if (cuelga) { l *= 1.25; this.b.gancho.poner(x, M().makeScale(l, l, l), blanco); } else this.b.peciolo.poner(x, M().compose(V(), Q(), V(.0008, l, .0008)), new THREE.Color(est.seca ? "#a07c4a" : "#8aa556"));
    if (tipo === "flor") return this.b.flor.poner(x, punta(.0215), blanco);
    if (tipo === "boton") { if (v > .88) return this.b.globo.poner(x, punta(.0205), blanco); return this.b.boton.poner(x, punta(.009 + .0125 * v), new THREE.Color(1, 1, 1).lerp(new THREE.Color(v > .72 ? "#e0a58e" : "#d9f0b4"), .55)); }
    if (v < 1.82 && !est.seca) this.b.anteras.poner(x, punta(.0215), new THREE.Color(1, 1, 1).lerp(new THREE.Color("#a97b52"), Math.min(1, (v - 1.25) / .4)));
    const maduro = Math.max(0, v - 2), ja = Math.min(1, (v - 1.25) / .75), t = T * (v < 2 ? .16 + .50 * ja : .66 + Math.min(1, maduro / .72) * .56);
    this.b.caliz.poner(x, punta(.019), est.seca ? new THREE.Color("#c9a86a") : blanco); this.b.receptaculo.poner(x, punta(Math.min(T * .98, t * 1.3)), est.seca ? new THREE.Color("#94714a") : tono(ZONA, maduro)); x.zona = tono(ZONA, maduro);
    if (est.seca || (turno && turno < est.turno) || (est.cosecha && maduro > .74 && azarCosecha < est.cosecha)) return;
    const z = this.organo("fruto", x, V(0, l + .001, 0), Q(), V(0, 1, 0)); z.s = 0; z.madurez = maduro; z.peso = peso; z.zona = x.zona; z.color = tono(TONOS, maduro); this.b.fruto.poner(z, M().makeScale(t, t, t), z.color);
  }

  // Pasa de sin amarrar a amarrada (o al revés) moviendo cada órgano de donde estaba a su lugar nuevo.
  foto() { const m = new Map(); for (const o of this.org.values()) m.set(o.id, { p: o.p.clone(), q: o.q.clone(), m: o.m && o.m.map((k) => ({ p: k.p.clone(), r: k.r, s: k.s })) }); return m; }
  transicion(foto) { this.viaje = { f: 0, l: [...this.org.values()].filter((o) => foto.has(o.id)).map((o) => ({ o, a: foto.get(o.id), p: o.p.clone(), q: o.q.clone(), m: o.m && ["floricana", "lateral", "ramillete"].includes(o.tipo) && foto.get(o.id).m?.length === o.m.length ? o.m.map((k) => ({ p: k.p.clone(), r: k.r, s: k.s })) : null })) }; this.b.aguijon.m.visible = false; this.viajar(0); }
  viajar(dt) { const v = this.viaje; if (!v) return false; v.f = Math.min(1, v.f + dt / 1.6); const e = v.f < .5 ? 2 * v.f * v.f : 1 - 2 * (1 - v.f) ** 2;
    for (const k of v.l) { k.o.p.lerpVectors(k.a.p, k.p, e); k.o.q.slerpQuaternions(k.a.q, k.q, e); k.o.obj.position.copy(k.o.p); k.o.obj.quaternion.copy(k.o.q); if (k.m) { k.o.m = F.marcos(k.m.map((n, i) => ({ p: k.a.m[i].p.clone().lerp(n.p, e), r: n.r, s: n.s }))); this.dibujarTallo(k.o); } }
    if (v.f >= 1) { this.viaje = null; this.b.aguijon.m.visible = true; this.separar(this.separacion); this.aplicarOcultos(); } this.sincronizar(this.raiz); return true; }

  // ------------------------------------------------------------ dibujar
  sincronizar(o) {                     // pasa la posición de cada órgano a sus copias
    o.obj.updateWorldMatrix(true, true); const w = M(), tocados = new Set();
    const ir = (k) => { for (const c of k.copias) { c.b.m.setMatrixAt(c.i, this.visible(k) ? w.multiplyMatrices(k.obj.matrixWorld, c.local) : CERO); tocados.add(c.b); } k.hijos.forEach(ir); };
    ir(o); for (const b of tocados) b.m.instanceMatrix.needsUpdate = true;
  }
  visible(o) { for (let k = o; k; k = k.padre) if (this.oculto.has(k.tipo === "boton" ? "flor" : k.tipo)) return false; return true; }
  aplicarOcultos() { for (const o of this.org.values()) for (const m of o.partes || []) m.visible = this.visible(o); }
  ocultar(tipos, si) { for (const t of tipos) si ? this.oculto.add(t) : this.oculto.delete(t); this.aplicarOcultos(); this.sincronizar(this.raiz); this.cuerpos.forEach((c) => this.sincronizar(c.org)); }
  separar(e) {                         // despiece: cada órgano se aleja de donde nace
    this.separacion = e; if (!this.raiz) return;
    for (const o of this.org.values()) if (o.padre && !o.cuerpo) o.obj.position.copy(o.p).addScaledVector(o.dir, ((this.apartar || APARTAR)[o.tipo] || 0) * e);
  }
  tenir(o, si) {                       // resaltar lo elegido
    const ir = (k) => { for (const c of k.copias) { c.b.m.setColorAt(c.i, si ? c.col.clone().lerp(new THREE.Color(1.9, 1.75, .75), .5) : c.col); c.b.m.instanceColor.needsUpdate = true; }
      for (const m of k.partes || []) if (!m.userData.corte) { if (si) { m.userData.mat ||= m.material; m.material = this.mat.resalte; } else if (m.userData.mat) { m.material = m.userData.mat; m.userData.mat = null; } } k.hijos.forEach(ir); };
    ir(o);
  }

  // ------------------------------------------------------------ doblar, arrancar, cortar
  doblar(o, desde, hacia, max) {       // desde y hacia: puntos del mundo; gira el órgano desde su unión
    const p = o.obj.getWorldPosition(V()), a = desde.clone().sub(p), b = hacia.clone().sub(p); if (a.length() < .004) return;
    const g = Q().setFromUnitVectors(a.normalize(), b.normalize()), ang = 2 * Math.acos(Math.min(1, Math.abs(g.w))); if (ang > max) g.slerp(Q(), 1 - max / ang);
    const pq = o.obj.parent.getWorldQuaternion(Q()); o.obj.quaternion.copy(pq.clone().invert().multiply(g).multiply(pq).multiply(o.q)); this.muelles.delete(o); this.sincronizar(o);
  }
  liberar(o) { o.giro = V(); this.muelles.add(o); }        // vuelve a su lugar oscilando
  resortes(dt) {
    for (const o of this.muelles) {
      const e = o.obj.quaternion.clone().multiply(o.q.clone().invert()); if (e.w < 0) e.set(-e.x, -e.y, -e.z, -e.w);
      const v = V(e.x, e.y, e.z).multiplyScalar(2); o.giro.addScaledVector(v, -170 * dt).multiplyScalar(Math.exp(-4.5 * dt));
      const w = o.giro.clone().multiplyScalar(dt), l = w.length(); if (l > 1e-7) o.obj.quaternion.premultiply(Q().setFromAxisAngle(w.divideScalar(l), l));
      if (v.length() < .002 && o.giro.length() < .02) { o.obj.quaternion.copy(o.q); this.muelles.delete(o); } this.sincronizar(o);
    }
    return this.muelles.size > 0;
  }
  soltar(o) {                          // el órgano deja la planta (o el trozo) y pasa a ser un cuerpo
    if (o.cuerpo) return o.cuerpo;
    this.muelles.delete(o); this.escena.updateMatrixWorld(true); const mw = o.obj.matrixWorld.clone();
    if (o.padre) { o.padre.hijos.splice(o.padre.hijos.indexOf(o), 1); o.padre = null; }
    if (o.m && !o.suelto) { o.suelto = true; this.dibujarTallo(o); }
    const c = new Cuerpo(this, o, mw); this.cuerpos.push(c); o.cuerpo = c; return c;
  }
  cortar(o, s) {                       // corta un tallo a la distancia s; devuelve el órgano que cae
    if (!o.m || s <= o.m[0].s + .006) return o.padre ? o : null;
    const fin = o.m[o.m.length - 1].s; if (s >= fin - .004) return null;
    const k = F.enS(o.m, s), bajo = [...o.m.filter((q) => q.s < s - 1e-4), { ...k }], alto = [{ ...k }, ...o.m.filter((q) => q.s > s + 1e-4)];
    const n = this.organo(o.tipo, o.padre, o.p, o.q, o.dir, o.id + "/" + (o.cortes = (o.cortes || 0) + 1));
    n.obj.position.copy(o.obj.position); n.obj.quaternion.copy(o.obj.quaternion); Object.assign(n, { lados: o.lados, partes: [], m: alto, suelto: true, cortado: o.cortado, seco: o.seco, lignea: o.lignea, s: o.s });
    if (o.cuerpo) { o.cuerpo.obj.add(n.obj); }
    o.m = bajo; o.cortado = true;
    for (const h of [...o.hijos]) if (h.s > s) { o.hijos.splice(o.hijos.indexOf(h), 1); h.padre = n; n.hijos.push(h); n.obj.add(h.obj); }
    n.atada = o.atada; n.copias = o.copias.filter((c) => c.s > s); o.copias = o.copias.filter((c) => !(c.s > s)); n.copias.forEach((c) => (c.b.dueno[c.i] = n));
    this.dibujarTallo(o); this.dibujarTallo(n); if (o.cuerpo) o.cuerpo.medir(); return n;
  }
  quitar(c) {                          // saca un cuerpo de la escena
    const ir = (o) => { for (const k of o.copias) { k.b.m.setMatrixAt(k.i, CERO); k.b.m.instanceMatrix.needsUpdate = true; } for (const m of o.partes || []) { m.geometry.dispose(); const i = this.tallos.indexOf(m); if (i >= 0) this.tallos.splice(i, 1); } this.org.delete(o.id); o.hijos.forEach(ir); };
    ir(c.org); this.escena.remove(c.obj); this.cuerpos.splice(this.cuerpos.indexOf(c), 1);
  }
  limpiar() { for (const c of [...this.cuerpos]) this.quitar(c); }
  mover(dt) { let algo = this.viajar(dt); algo = this.resortes(dt) || algo; for (const c of [...this.cuerpos]) algo = c.paso(dt) || algo; return algo; }
}

// ---------------------------------------------------------------- cuerpo rígido que cae
class Cuerpo {
  constructor(planta, org, mw) {
    this.planta = planta; this.org = org; this.obj = new THREE.Group(); planta.escena.add(this.obj); this.v = V(); this.w = V(); this.calma = 0;
    this.obj.add(org.obj); mw.decompose(org.obj.position, org.obj.quaternion, org.obj.scale); this.obj.updateMatrixWorld(true); this.medir();
  }
  medir() {                            // puntos de apoyo y centro de masa
    const P = [], ir = (o) => { const w = o.obj.matrixWorld;
      if (o.m) o.m.forEach((k, i) => { if (i % 4 === 0 || i === o.m.length - 1) P.push([k.p.clone().applyMatrix4(w), k.r, 3]); });
      for (const c of o.copias) if (c.b === this.planta.b.hoja) P.push([V(0, .8, 0).applyMatrix4(c.local).applyMatrix4(w), .001, .3]); else if (c.b === this.planta.b.fruto) P.push([V(0, .5, 0).applyMatrix4(c.local).applyMatrix4(w), .010, 1]); else if (c.b !== this.planta.b.aguijon) P.push([V(0, .5, 0).applyMatrix4(c.local).applyMatrix4(w), .002, .3]);
      o.hijos.forEach(ir); };
    this.obj.updateMatrixWorld(true); ir(this.org); if (!P.length) P.push([this.obj.getWorldPosition(V()), .01, 1]);
    const c = V(); let m = 0; for (const [p, , k] of P) { c.addScaledVector(p, k); m += k; } c.divideScalar(m);
    this.obj.children.slice().forEach((h) => { this.planta.escena.attach(h); }); this.obj.position.copy(c); this.obj.quaternion.identity(); this.obj.updateMatrixWorld(true);
    this.planta.escena.children.filter((h) => h === this.org.obj).forEach((h) => this.obj.attach(h));
    const paso = Math.max(1, P.length / 22); this.pts = []; for (let i = 0; i < P.length; i += paso) { const [p, r] = P[i | 0]; this.pts.push([p.clone().sub(c), r]); }
    let I = 0; for (const [p] of this.pts) I += p.lengthSq(); this.I = Math.max(6e-5, I / this.pts.length * .8); this.calma = 0;
  }
  despertar() { this.calma = 0; }
  paso(dt) {
    if (this.tirar) this.colgado = false; if (this.colgado) return false;      // sigue amarrado al alambre
    if (this.calma > 40 && !this.tirar) return false;
    const n = 4, h = dt / n, g = V(), rw = V(), vp = V(), j = V();
    for (let k = 0; k < n; k++) {
      this.v.y -= (this.tirar ? 0 : 9.8 * h); this.v.multiplyScalar(Math.exp(-(this.tirar ? 9 : .9) * h)); this.w.multiplyScalar(Math.exp(-(this.tirar ? 5 : 2.2) * h));
      if (this.tirar) { rw.copy(this.tirar.local).applyQuaternion(this.obj.quaternion); g.copy(this.tirar.meta).sub(this.obj.position).sub(rw).multiplyScalar(420 * h); this.v.add(g); j.crossVectors(rw, g).multiplyScalar(.25 / this.I * .02); this.w.add(j); }
      this.obj.position.addScaledVector(this.v, h); const l = this.w.length(); if (l > 25) this.w.multiplyScalar(25 / l); if (l > 1e-6) this.obj.quaternion.premultiply(Q().setFromAxisAngle(rw.copy(this.w).normalize(), Math.min(l, 25) * h));
      let fondo = 0;
      for (const [p, r] of this.pts) {
        rw.copy(p).applyQuaternion(this.obj.quaternion); const x = this.obj.position.x + rw.x, y = this.obj.position.y + rw.y, z = this.obj.position.z + rw.z, a = suelo(x, z) + .005 + r;
        if (y >= a || a - y > .3) continue;
        const e = .004, s = (suelo(x - e, z) - suelo(x + e, z)) / (2 * e); g.set(Number.isFinite(s) ? s : 0, 1, 0).normalize(); fondo = Math.max(fondo, (a - y) * g.y);
        vp.crossVectors(this.w, rw).add(this.v); const vn = vp.dot(g); if (vn >= 0) continue;
        const rn = V().crossVectors(rw, g), kn = 1 + rn.lengthSq() / this.I, jn = -vn * 1.12 / kn, t = vp.clone().addScaledVector(g, -vn), tl = t.length(); j.copy(g).multiplyScalar(jn);
        if (tl > 1e-5) { t.divideScalar(tl); const rt = V().crossVectors(rw, t); j.addScaledVector(t, -Math.min(tl / (1 + rt.lengthSq() / this.I), jn * .7)); }
        this.v.add(j); this.w.addScaledVector(V().crossVectors(rw, j), 1 / this.I);
      }
      if (fondo > .0008) this.obj.position.y += (fondo - .0008) * .5;
    }
    this.calma = this.v.length() < .05 && this.w.length() < .5 ? this.calma + 1 : 0;
    this.planta.sincronizar(this.org);
    if (this.obj.position.y < -3) this.planta.quitar(this);
    return true;
  }
}
