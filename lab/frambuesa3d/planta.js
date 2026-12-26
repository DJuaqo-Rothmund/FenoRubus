// La planta: un árbol de órganos (corona › cañas › laterales › hojas, flores y frutos).
// Cada órgano se puede doblar, arrancar o cortar; lo que se suelta pasa a ser un cuerpo que cae.
import * as THREE from "./three.min.js";
import { azar } from "./texturas.js";
import * as F from "./formas.js";
import { ALTO, suelo } from "./terreno.js";
const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), Q = () => new THREE.Quaternion(), M = () => new THREE.Matrix4();
const UP = V(0, 1, 0), CERO = M().makeScale(0, 0, 0);
export const ETAPAS = ["Recién plantada", "Primer año", "Floración", "Cosecha", "Después de cosecha"];
const APARTAR = { floricana: .34, primocana: .34, lateral: .15, hoja: .09, flor: .05, boton: .04, receptaculo: .05, fruto: .045, raiz: .12, corona: 0 };
export const TIRON = { floricana: .34, primocana: .30, lateral: .16, hoja: .08, flor: .035, boton: .035, receptaculo: .05, fruto: .05, raiz: .2 };

class Banco {                          // muchas copias de una misma forma en un solo dibujo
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
    this.b = { hoja: b(F.foliolo(mat.ancho), mat.hoja, 1500), peciolo: b(F.peciolo(), mat.verde, 1900), aguijon: b(F.aguijon(), mat.aguijon, 1700), fruto: b(F.fruto(), mat.fruto, 320),
      flor: b(F.flor(), mat.flor, 260), boton: b(F.boton(), mat.flor, 260), caliz: b(F.caliz(), mat.flor, 340), receptaculo: b(F.receptaculo(), mat.flor, 340) };
    this.base = new THREE.Group(); this.base.position.set(0, ALTO - .012, 0); escena.add(this.base);
  }
  mallas() { return [...Object.values(this.b).map((b) => b.m), ...this.tallos]; }

  // ------------------------------------------------------------ crear
  crear(semilla, etapa) {
    this.limpiar(true); for (const b of Object.values(this.b)) b.vaciar();
    this.base.clear(); this.tallos = []; this.org = new Map(); this.num = 0; this.r = azar(semilla * 7919 + 13); this.etapa = etapa; this.muelles = new Set();
    const r = this.r, raiz = (this.raiz = this.organo("corona", null, V(), Q(), V()));
    this.base.add(raiz.obj); this.corona(raiz, etapa);
    const plan = [[["primocana", 2, .16, .24]], [["primocana", 5, .95, 1.35]], [["floricana", 4, 1.2, 1.5], ["primocana", 3, .28, .5]],
      [["floricana", 4, 1.2, 1.5], ["primocana", 4, .85, 1.2]], [["floricana", 4, 1.15, 1.45], ["primocana", 5, 1.25, 1.5]]][etapa];
    const total = plan.reduce((s, p) => s + p[1], 0); let k = 0; const giro = r() * 6.28;
    for (const [tipo, n, a, b] of plan) for (let i = 0; i < n; i++, k++) this.cana(raiz, tipo, a + (b - a) * r(), giro + k * 2.4 + r() * .4, etapa, .018 + .05 * Math.sqrt((k + .5) / total));
    this.aplicarOcultos(); this.separar(this.separacion); this.sincronizar(raiz);
  }
  organo(tipo, padre, p, q, dir, id) {
    const o = { id: id || ++this.num, tipo, padre, hijos: [], copias: [], obj: new THREE.Group(), p: p.clone(), q: q.clone(), dir };
    o.obj.position.copy(p); o.obj.quaternion.copy(q); this.org.set(o.id, o);
    if (padre) { padre.hijos.push(o); padre.obj.add(o.obj); }
    return o;
  }
  corona(raiz, etapa) {
    const r = this.r, g = new THREE.SphereGeometry(1, 14, 10), p = g.attributes.position, t = .6 + etapa * .13;
    for (let i = 0; i < p.count; i++) { const k = 1 + .16 * Math.sin(p.getX(i) * 7 + p.getZ(i) * 5) + .1 * Math.sin(p.getY(i) * 9); p.setXYZ(i, p.getX(i) * .042 * k * t, p.getY(i) * .034 * k * t, p.getZ(i) * .042 * k * t); }
    g.computeVertexNormals(); this.malla(raiz, g, this.mat.floricana);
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
  tallo(tipo, padre, p, q, dir, pts, lados, id) {
    const o = this.organo(tipo, padre, p, q, dir, id); o.m = F.marcos(pts); o.lados = lados; o.partes = []; this.dibujarTallo(o); return o;
  }
  malla(o, g, mat) { const m = new THREE.Mesh(g, mat); m.castShadow = m.receiveShadow = true; m.userData.org = o; o.obj.add(m); this.tallos.push(m); (o.partes ||= []).push(m); return m; }
  dibujarTallo(o) {
    for (const m of o.partes) { o.obj.remove(m); m.geometry.dispose(); this.tallos.splice(this.tallos.indexOf(m), 1); }
    o.partes = []; this.malla(o, F.tubo(o.m, o.lados), this.mat[o.tipo]);
    const tapa = (k, s, visible) => {                       // cara del corte: ahí se ve la parte vascular
      const g = new THREE.CircleGeometry(k.r * .995, 20), q = Q().setFromUnitVectors(V(0, 0, 1), k.t.clone().multiplyScalar(s));
      g.applyQuaternion(q); g.translate(k.p.x + k.t.x * s * 2e-4, k.p.y + k.t.y * s * 2e-4, k.p.z + k.t.z * s * 2e-4);
      const m = this.malla(o, g, visible ? this.mat.corte[this.madera(o) ? "floricana" : "primocana"] : this.mat[o.tipo]); m.userData.corte = visible; };
    if (o.tipo !== "raiz") { tapa(o.m[o.m.length - 1], 1, o.cortado); if (o.suelto) tapa(o.m[0], -1, true); }
  }
  madera(o) { return o.tipo === "floricana"; }

  cana(raiz, tipo, largo, az, etapa, radio) {
    const r = this.r, n = 30, pts = [], fuera = V(Math.cos(az), 0, Math.sin(az)), p = fuera.clone().multiplyScalar(radio); p.y = -.004;
    const flori = tipo === "floricana", d = V(fuera.x * (.10 + r() * .16), 1, fuera.z * (.10 + r() * .16)).normalize(), cae = (flori ? .055 : .022) * largo, r0 = (flori ? .0062 : .0066) * (largo < .3 ? .5 : largo < .6 ? .75 : 1) * (.9 + r() * .25);
    for (let i = 0; i <= n; i++) {
      const f = i / n; pts.push({ p: p.clone(), r: r0 * (1 - f * (flori ? .5 : .72)), s: f * largo });
      d.addScaledVector(fuera, cae * f * f * 1.6); d.x += (r() - .5) * .035; d.z += (r() - .5) * .035; if (flori) d.y -= .05 * f * f; d.normalize(); p.addScaledVector(d, largo / n);
    }
    const o = this.tallo(tipo, raiz, V(), Q(), fuera.clone().setY(.12), pts, 9);
    for (let i = 0, k = flori ? 26 : 80 * largo; i < k; i++) this.espina(o, r() * largo * .9 + .01, r() * 6.28);
    let g = r() * 6.28;
    if (!flori) {
      const paso = largo < .3 ? .035 : .062;
      for (let s = largo < .3 ? .03 : .10; s < largo - .006; s += paso * (.8 + r() * .4), g += 2.4) {
        const f = s / largo, k = f > .8 ? 1 - (f - .8) * 3.4 : f < .15 ? .75 : 1;
        this.hoja(o, s, g, .112 * k * (largo < .3 ? .55 : largo < .6 ? .8 : 1) * (.88 + r() * .25), f < .85 && largo > .3 ? 5 : 3, f > .84 ? 1 : 0, f > .88 ? 1.1 : .55);
      }
    } else {
      const seca = etapa === 4;
      for (let s = largo * .30; s < largo - .02; s += .088 + r() * .045, g += 2.4) this.lateral(o, s, g, (.17 + r() * .16) * (1.15 - s / largo * .45), etapa, seca);
    }
    return o;
  }
  espina(o, s, a) {
    const k = F.enS(o.m, s), n = k.n.clone().multiplyScalar(Math.cos(a)).addScaledVector(k.b, Math.sin(a)), L = .0022 + this.r() * .0018;
    this.b.aguijon.poner(o, M().compose(k.p.clone().addScaledVector(n, k.r * .9), Q().setFromUnitVectors(UP, n.addScaledVector(k.t, -.25).normalize()), V(L * .8, L, L * .8)), new THREE.Color(o.tipo === "floricana" ? "#8d6b52" : "#a5574a"));
    o.copias[o.copias.length - 1].s = s;
  }
  // orientación: +y hacia afuera del tallo y la cara de arriba (+z) mirando al cielo
  union(o, s, a, sube) {
    const k = F.enS(o.m, s), n = k.n.clone().multiplyScalar(Math.cos(a)).addScaledVector(k.b, Math.sin(a)), y = n.clone().addScaledVector(k.t, sube).normalize();
    let x = V().crossVectors(y, UP); if (x.lengthSq() < 1e-4) x.set(1, 0, 0); x.normalize();
    return { p: k.p.clone().addScaledVector(n, k.r * .8), q: Q().setFromRotationMatrix(M().makeBasis(x, y, V().crossVectors(x, y))), dir: y };
  }
  hoja(o, s, a, L, n, joven, sube, seca) {
    const r = this.r, u = this.union(o, s, a, sube), h = this.organo("hoja", o, u.p, u.q, u.dir); h.s = s; h.foliolos = n; h.seca = seca;
    const pec = L * (.62 + r() * .25), raq = n === 5 ? L * .42 : 0, verde = new THREE.Color(seca ? "#a07c4a" : joven ? "#a8bd62" : "#86a052"), fin = pec + raq + L * .16;
    this.b.peciolo.poner(h, M().compose(V(), Q(), V(L * .015 + .0004, fin, L * .015 + .0004)), verde);
    const pon = (y, ang, l, lado) => {
      const q = Q().setFromEuler(new THREE.Euler(0, 0, ang)).multiply(Q().setFromEuler(new THREE.Euler(-(seca ? .9 : .12) - r() * (joven ? .1 : .34), lado * .18 + (r() - .5) * .3, 0)));
      const k = .88 + r() * .22, c = seca ? new THREE.Color(1.7 * k, 1.0 * k, .55 * k) : joven ? new THREE.Color(1.5 * k, 1.32 * k, .95 * k) : new THREE.Color(k * (.95 + r() * .15), k, k * .95);
      this.b.hoja.poner(h, M().compose(V(0, y, 0), q, V(l * (joven ? .82 : 1), l, l)), c);
    };
    pon(fin, (r() - .5) * .15, L, 0);
    for (const l of [1, -1]) { pon(pec + raq, l * -(1.0 + r() * .2), L * .82, l); if (n === 5) pon(pec, l * -(1.12 + r() * .2), L * .7, l); }
    return h;
  }
  lateral(cana, s, a, largo, etapa, seca) {
    const r = this.r, u = this.union(cana, s, a, .75), pts = [], n = 12, d = V(0, 1, 0), p = V(), abajo = V(0, -1, 0).applyQuaternion(u.q.clone().invert());
    for (let i = 0; i <= n; i++) { const f = i / n; pts.push({ p: p.clone(), r: .0026 * (1 - f * .55), s: f * largo }); d.addScaledVector(abajo, (etapa >= 3 ? .085 : .045) * f); d.x += (r() - .5) * .10; d.z += (r() - .5) * .08; d.normalize(); p.addScaledVector(d, largo / n); }
    const o = this.tallo("lateral", cana, u.p, u.q, u.dir, pts, 6); o.s = s; o.seco = seca;
    let g = r() * 6.28; const hojas = seca ? 2 : 4;
    for (let i = 0; i < hojas; i++, g += 2.4) this.hojaL(o, largo * (.10 + i * .15), g, (.092 - i * .009) * (.9 + r() * .25), seca);
    const f = seca ? 5 : 6 + (r() * 3 | 0), cq = u.q.clone().invert();
    for (let i = 0; i < f; i++, g += 2.4) {
      const e = .52 + .48 * (i + .6) / f, m = F.enS(o.m, largo * Math.min(1, e)), l = .016 + (1 - e) * .055 + r() * .008;
      const n2 = m.n.clone().multiplyScalar(Math.cos(g)).addScaledVector(m.b, Math.sin(g)), dir = n2.multiplyScalar(i === f - 1 ? .15 : .8).add(m.t);
      const maduro = etapa === 3 ? Math.min(1, Math.max(0, (i + 1) / f * .75 + r() * .45)) : 0, grav = V(0, -1, 0).applyQuaternion(cq);
      if (etapa >= 3) dir.addScaledVector(grav, .7 + maduro * 1.5); else dir.addScaledVector(grav, -.3);
      this.organoFloral(o, m, dir.normalize(), l, etapa, maduro, i / f);
    }
    return o;
  }
  hojaL(o, s, a, L, seca) {            // hoja de lateral: la cara de arriba también al cielo, aunque el lateral esté inclinado
    const h = this.hoja(o, s, a, L, 3, 0, .6, seca), qp = o.q, y = h.dir.clone().applyQuaternion(qp); y.y = Math.max(y.y, -.15); y.normalize();
    const x = V().crossVectors(y, UP).normalize(), q = Q().setFromRotationMatrix(M().makeBasis(x, y, V().crossVectors(x, y))); h.q.copy(qp).invert().multiply(q); h.obj.quaternion.copy(h.q); return h;
  }
  organoFloral(o, m, dir, l, etapa, maduro, f) {
    const r = this.r, q = Q().setFromUnitVectors(UP, dir).multiply(Q().setFromAxisAngle(UP, r() * 6.28)), T = .021 * (.9 + r() * .2), verde = new THREE.Color("#8aa556"), blanco = new THREE.Color(1, 1, 1);
    const punta = (k) => M().compose(V(0, l, 0), Q(), V(k, k, k));
    const abre = etapa === 2 ? r() * .9 + f * .5 : maduro;
    const tipo = etapa === 2 ? (abre > .5 ? "flor" : "boton") : etapa === 3 && maduro < .22 ? "flor" : "receptaculo";
    const x = this.organo(tipo, o, m.p, q, dir); x.s = m.s;
    this.b.peciolo.poner(x, M().compose(V(), Q(), V(.0008, l, .0008)), verde);
    if (tipo !== "receptaculo") { this.b[tipo].poner(x, punta(tipo === "flor" ? .021 : .019), blanco); return; }
    this.b.caliz.poner(x, punta(.019), etapa === 4 ? new THREE.Color("#c9a86a") : blanco); this.b.receptaculo.poner(x, punta(T * .98), etapa === 4 ? new THREE.Color("#d9c08a") : blanco);
    if (etapa === 4) return;
    const k = V(0, l + .001, 0), z = this.organo("fruto", x, k, Q(), V(0, 1, 0)); z.s = 0; z.madurez = maduro;
    const tonos = [[.2, "#9db35c"], [.42, "#d3c98e"], [.58, "#e9a08e"], [.74, "#dd3f55"], [.9, "#c4123c"], [1.01, "#980f34"]]; let c = new THREE.Color(tonos[0][1]);
    for (let i = 1; i < tonos.length; i++) if (maduro >= tonos[i - 1][0]) c = new THREE.Color(tonos[i - 1][1]).lerp(new THREE.Color(tonos[i][1]), Math.min(1, (maduro - tonos[i - 1][0]) / (tonos[i][0] - tonos[i - 1][0])));
    z.color = c; const t = T * (.72 + maduro * .5); this.b.fruto.poner(z, M().makeScale(t, t, t), c);
  }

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
    for (const o of this.org.values()) if (o.padre && !o.cuerpo) o.obj.position.copy(o.p).addScaledVector(o.dir, (APARTAR[o.tipo] || 0) * e);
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
    n.obj.position.copy(o.obj.position); n.obj.quaternion.copy(o.obj.quaternion); Object.assign(n, { lados: o.lados, partes: [], m: alto, suelto: true, cortado: o.cortado, seco: o.seco, s: o.s });
    if (o.cuerpo) { o.cuerpo.obj.add(n.obj); }
    o.m = bajo; o.cortado = true;
    for (const h of [...o.hijos]) if (h.s > s) { o.hijos.splice(o.hijos.indexOf(h), 1); h.padre = n; n.hijos.push(h); n.obj.add(h.obj); }
    n.copias = o.copias.filter((c) => c.s > s); o.copias = o.copias.filter((c) => !(c.s > s)); n.copias.forEach((c) => (c.b.dueno[c.i] = n));
    this.dibujarTallo(o); this.dibujarTallo(n); if (o.cuerpo) o.cuerpo.medir(); return n;
  }
  quitar(c) {                          // saca un cuerpo de la escena
    const ir = (o) => { for (const k of o.copias) { k.b.m.setMatrixAt(k.i, CERO); k.b.m.instanceMatrix.needsUpdate = true; } for (const m of o.partes || []) { m.geometry.dispose(); const i = this.tallos.indexOf(m); if (i >= 0) this.tallos.splice(i, 1); } this.org.delete(o.id); o.hijos.forEach(ir); };
    ir(c.org); this.escena.remove(c.obj); this.cuerpos.splice(this.cuerpos.indexOf(c), 1);
  }
  limpiar() { for (const c of [...this.cuerpos]) this.quitar(c); }
  mover(dt) { let algo = this.resortes(dt); for (const c of [...this.cuerpos]) algo = c.paso(dt) || algo; return algo; }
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
