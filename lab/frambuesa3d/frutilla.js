// Frutilla (Fragaria × ananassa): planta, estadios (BBCH de Meier y otros, 1994), textos y marco de plantación.
// Camellón, distancias y manejo: manuales de INIA (Boletín 262, 2013, y manual INIA-INDAP, 2017).
// Épocas: estimadas para el sur interior (Los Ríos) a partir de las heladas de Osorno y Valdivia (DMC);
// INIA solo publica fechas de plantación para la costa y el valle central.
// Las medidas de la planta y el peso del fruto son valores típicos, no mediciones: ver MEDIDAS.
import * as THREE from "./three.min.js";
import * as F from "./formas.js";
import { hoja as texHoja, azar } from "./texturas.js";
import { ALTO, camellon } from "./terreno.js";
import { Planta } from "./planta.js";
import { armar, mesa, capas, rad, std } from "./lupa.js";
const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), M = () => new THREE.Matrix4(), Q = () => new THREE.Quaternion(), UP = V(0, 1, 0), C = (c) => new THREE.Color(c);

export const MEDIDAS = {
  peso: [[24, 32], [14, 21], [8, 13]],   // g de los frutos primarios, secundarios y terciarios
  densidad: .95,                         // g/cm³
  hileras: .30,                          // distancia entre las dos hileras del camellón (m)
};

// ---------------------------------------------------------------- estadios
// hojas: cantidad · tam: largo del folíolo (m) · pec: largo del pecíolo (m) · echada: 0 erguida a 1 pegada al suelo
// coronas: la planta adulta forma varias, y de cada una salen hojas · racimos: inflorescencias · v: avance de la flor primaria (0-1 botón, 1-1,25 flor, 1,25-2 fruto verde, 2-3 maduración)
// d: atraso de secundarias y terciarias · guias: estolones · largo: cuánto se han alargado (0 a 1) · hijas: hojas de cada
// planta hija · arraigo: raíces de la hija (0 a 1) · otono: 0 verde, 1 rojiza, 2 seca · cosecha: parte ya cosechada
const MACROS = [["p", "Plantación"], ["0", "Brotación"], ["1", "Hojas"], ["4", "Estolones"], ["5", "Botón floral"], ["6", "Floración"], ["7", "Fruto"], ["8", "Maduración"], ["9", "Latencia"]];
const E = (macro, cod, nombre, texto, o) => ({ macro, cod, nombre, texto, hojas: 12, tam: .070, pec: .15, echada: .1, racimos: 0, v: -1, d: 1, guias: 0, largo: 0, hijas: 0, arraigo: 0, otono: 0, corona: 3, ...o });
const llena = { hojas: 26, tam: .076, pec: .165, racimos: 4, coronas: 3 }, verano = { hojas: 28, tam: .078, pec: .17, guias: 4, coronas: 3 };
const ESTADIOS = [
  E("p", "Nueva", "Recién plantada", "Plantín con la corona a ras de suelo, sin enterrarla. Se planta pasado el riesgo de heladas y con el suelo sobre 12 °C.", { hojas: 3, tam: .036, pec: .055, echada: .25, corona: 0 }),
  E("p", "Arraigo", "Planta arraigada", "Raíces nuevas y primeras hojas propias. Da su primera fruta cerca de 3 meses después de plantarla.", { hojas: 6, tam: .048, pec: .075, echada: .3, corona: 1 }),
  E("0", "00", "Dormancia", "Hojas echadas y en parte muertas. La planta descansa con el frío.", { hojas: 7, tam: .052, pec: .075, echada: .95, otono: 1.5 }),
  E("0", "03", "Hinchazón de la yema", "La yema principal se hincha al centro de la corona.", { hojas: 7, tam: .052, pec: .075, echada: .8, otono: .9, brote: 1 }),
  E("1", "10", "Asoma la primera hoja", "Sale la primera hoja nueva, todavía plegada.", { hojas: 7, tam: .053, pec: .075, echada: .65, otono: .5, brote: 2 }),
  E("1", "13", "Tercera hoja desplegada", "Hojas nuevas de tres folíolos, cada vez más grandes.", { hojas: 9, tam: .058, pec: .095, echada: .35 }),
  E("1", "15", "Quinta hoja desplegada", "La roseta se llena y los pecíolos se alargan.", { hojas: 12, tam: .064, pec: .120, echada: .2 }),
  E("1", "19", "Nueve o más hojas", "Planta con su follaje completo, lista para florecer.", { hojas: 17, coronas: 2 }),
  E("4", "41", "Empiezan los estolones", "Salen las primeras guías, de unos 2 cm. Si se busca fruta, se cortan apenas aparecen.", { ...verano, guias: 3, largo: .10 }),
  E("4", "42", "Primera planta hija visible", "En el segundo nudo de la guía aparece la planta hija.", { ...verano, largo: .72, hijas: 1 }),
  E("4", "43", "La hija echa raíces", "La planta hija empieza a formar raíces.", { ...verano, largo: .88, hijas: 2, arraigo: .45 }),
  E("4", "45", "Hija lista para plantar", "La primera planta hija ya tiene raíces: se puede separar.", { ...verano, largo: 1, hijas: 3, arraigo: 1 }),
  E("4", "49", "Varias plantas hijas", "Cada guía sigue y forma más hijas, listas para plantar.", { ...verano, guias: 5, largo: 1, hijas: 4, arraigo: 1, cadena: 1 }),
  E("5", "55", "Botones al fondo de la roseta", "Se ven los primeros botones, apretados entre las hojas.", { ...llena, hojas: 20, racimos: 3, v: .16, d: .3 }),
  E("5", "56", "La inflorescencia se alarga", "El tallo floral empieza a estirarse.", { ...llena, hojas: 22, racimos: 3, v: .46, d: .4 }),
  E("5", "57", "Botones separados", "Botones a la vista, todavía cerrados.", { ...llena, racimos: 3, v: .74, d: .6 }),
  E("5", "58", "Primeros globos", "Los pétalos de las primeras flores forman una bolita hueca.", { ...llena, v: .92, d: .8 }),
  E("5", "59", "Mayoría en globo", "La mayoría de las flores está en globo, aún sin abrir.", { ...llena, v: .99, d: .12 }),
  E("6", "60", "Primera flor abierta", "Abre la flor primaria, la que dará el fruto más grande. En plantas recién puestas conviene cortarla para que se afirmen.", { ...llena, v: 1.03, techo: 1, d: 1.3 }),
  E("6", "61", "10 % de flores abiertas", "Comienza la floración.", { ...llena, v: 1.10, d: 1.3 }),
  E("6", "65", "Plena floración", "Abiertas las secundarias y terciarias; caen los primeros pétalos.", { ...llena, v: 1.30, d: .6 }),
  E("6", "67", "Caen los pétalos", "La mayoría de las flores perdió sus pétalos.", { ...llena, v: 1.48, d: .5 }),
  E("7", "71", "Crece el receptáculo", "El receptáculo sobresale entre los sépalos: es lo que será la frutilla.", { ...llena, v: 1.72, d: .9 }),
  E("7", "73", "Semillas a la vista", "Los aquenios, que son los verdaderos frutos, se ven claros sobre el receptáculo.", { ...llena, v: 1.99, d: .55 }),
  E("8", "81", "Frutos blancos", "La mayoría de los frutos pasa de verde a blanco.", { ...llena, v: 2.46, d: .55 }),
  E("8", "85", "Primeros frutos con color", "Los más adelantados se ponen rosados y rojos.", { ...llena, v: 2.74, d: .8 }),
  E("8", "87", "Cosecha principal", "La mayoría de los primeros frutos está roja. Se cosechan con su cáliz.", { ...llena, racimos: 5, v: 2.94, d: .62 }),
  E("8", "89", "Segunda cosecha", "Ya salieron los primarios; colorean los secundarios y terciarios.", { ...llena, racimos: 5, v: 3.25, d: 1.0, cosecha: 1 }),
  E("9", "91", "Yemas axilares", "Se forman yemas en las axilas: serán coronas y flores de la próxima temporada.", { ...verano, guias: 2, largo: 1, hijas: 3, arraigo: 1, echada: .25 }),
  E("9", "92", "Hojas nuevas más chicas", "Las hojas nuevas salen chicas y de pecíolo corto.", { hojas: 18, coronas: 3, tam: .062, pec: .110, echada: .45, otono: .35 }),
  E("9", "93", "Mueren las hojas viejas", "Las hojas viejas toman color y se secan; las jóvenes se encorvan.", { hojas: 14, coronas: 3, tam: .056, pec: .085, echada: .75, otono: 1.1 }),
  E("9", "97", "Hojas viejas muertas", "Queda la corona con pocas hojas, en reposo.", { hojas: 9, coronas: 3, tam: .050, pec: .070, echada: 1, otono: 2 }),
];
// Época aproximada en el sur interior de Chile (Los Ríos), sin túnel y con variedades de día neutro.
const EPOCAS = {"Nueva": "mediados de octubre a mediados de noviembre", "Arraigo": "noviembre", "00": "junio a agosto", "03": "fines de agosto", "10": "septiembre", "13": "septiembre", "15": "octubre", "19": "octubre", "41": "enero", "42": "enero", "43": "febrero", "45": "febrero", "49": "marzo", "55": "octubre", "56": "octubre", "57": "fines de octubre", "58": "noviembre", "59": "noviembre", "60": "noviembre", "61": "noviembre", "65": "noviembre", "67": "fines de noviembre", "71": "fines de noviembre", "73": "diciembre", "81": "diciembre", "85": "diciembre", "87": "diciembre a febrero", "89": "febrero, hasta las primeras heladas", "91": "marzo", "92": "abril", "93": "mayo", "97": "junio"};
for (const e of ESTADIOS) e.epoca = EPOCAS[e.cod];
const estadio = (cod) => ESTADIOS.find((e) => e.cod === cod) || ESTADIOS.find((e) => e.cod === "87");

// ---------------------------------------------------------------- formas
const radio = (v) => .40 * Math.sqrt(Math.max(0, 1 - Math.max(0, 1 - v / .20) ** 2 * .62)) * Math.max(0, 1 - Math.max(0, (v - .16) / .84) ** 1.9) ** .72;
const AQUENIOS = Array.from({ length: 190 }, (_, i) => { const v = .07 + .90 * (1 - (1 - (i + .5) / 190) ** .62), a = i * 2.39996; return { a, v, r: radio(v) }; });      // en espiral, más juntos hacia la punta
const normalEn = (a, v) => { const e = .01, dr = (radio(Math.min(.999, v + e)) - radio(Math.max(0, v - e))) / (2 * e); return V(Math.cos(a), -dr, Math.sin(a)).normalize(); };
function fruto(na = 28, nv = 22, hundido = .020) {
  const pos = [], uv = [], col = [], idx = [], P = AQUENIOS.map((q) => V(Math.cos(q.a) * q.r, q.v, Math.sin(q.a) * q.r)), q = V();
  for (let j = 0; j <= nv; j++) for (let i = 0; i <= na; i++) { const v = j / nv * .999, a = i / na * 2 * Math.PI, r = radio(v), n = normalEn(a, v); q.set(Math.cos(a) * r, v, Math.sin(a) * r); let m = 9; if (hundido) for (const k of P) m = Math.min(m, q.distanceToSquared(k)); q.addScaledVector(n, -hundido * Math.exp(-m / .0009)); pos.push(q.x, q.y, q.z); uv.push(i / na, v); const k = v < .10 ? .97 : 1; col.push(k, k, k); }
  for (let j = 0; j < nv; j++) for (let i = 0; i < na; i++) { const k = j * (na + 1) + i; idx.push(k, k + na + 1, k + 1, k + 1, k + na + 1, k + na + 2); }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3)); g.setIndex(idx); g.computeVertexNormals(); return g;
}
const VOLUMEN = (() => { let v = 0; for (let i = 0; i < 400; i++) v += Math.PI * radio((i + .5) / 400) ** 2 / 400; return v; })();
const escalaDe = (g) => Math.cbrt(g / (VOLUMEN * MEDIDAS.densidad * 1e6));
function aquenios(paso = 1, a = 6, b = 4) {
  const base = new THREE.SphereGeometry(.0135, a, b).scale(.72, 1.35, .55), out = [];
  AQUENIOS.forEach((q, i) => { if (i % paso) return; const n = normalEn(q.a, q.v), g = base.clone(), t = V(0, 1, 0).addScaledVector(n, -n.y).normalize(), x = V().crossVectors(t, n); g.applyMatrix4(M().makeBasis(x, t, n).setPosition(Math.cos(q.a) * q.r + n.x * .001, q.v + n.y * .001, Math.sin(q.a) * q.r + n.z * .001)); out.push(g); });
  return F.unir(out.map((g) => F.color(g, "#ffffff")));
}
function mapaFruta(W = 512, H = 512) {     // hoyitos con brillo alrededor de cada aquenio
  const c = document.createElement("canvas"), b = document.createElement("canvas"); c.width = b.width = W; c.height = b.height = H; const g = c.getContext("2d"), k = b.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, W, H); k.fillStyle = "#c8c8c8"; k.fillRect(0, 0, W, H);
  for (const q of AQUENIOS) { const rx = Math.min(60, .034 / (2 * Math.PI * Math.max(.05, q.r)) * W), ry = .040 * H, x0 = ((q.a / (2 * Math.PI)) % 1) * W, y = (1 - q.v) * H; for (const x of [x0 - W, x0, x0 + W]) for (const [l, col, col2] of [[g, "rgba(120,60,50,.42)", "rgba(255,255,255,0)"], [k, "#303030", "rgba(200,200,200,0)"]]) { l.save(); l.translate(x, y); l.scale(rx, ry); const f = l.createRadialGradient(0, 0, .15, 0, 0, 1); f.addColorStop(0, col); f.addColorStop(1, col2); l.fillStyle = f; l.beginPath(); l.arc(0, 0, 1, 0, 7); l.fill(); l.restore(); } }
  return [c, b].map((q, n) => { const t = new THREE.CanvasTexture(q); t.wrapS = THREE.RepeatWrapping; t.anisotropy = 4; if (!n) t.colorSpace = THREE.SRGBColorSpace; return t; });
}
const hojuela = (l, w, curva, col, punta = .9, nx = 2, ny = 5) => { const g = new THREE.PlaneGeometry(1, 1, nx, ny), p = g.attributes.position; for (let i = 0; i < p.count; i++) { const v = p.getY(i) + .5, s = p.getX(i) * 2, an = (.45 + .55 * Math.sin(Math.min(1, v * 1.9) * Math.PI / 2)) * Math.max(0, 1 - Math.max(0, (v - .35) / .65) ** punta); p.setXYZ(i, s * w * an, v * l, curva * v * v * l + s * s * w * .12); } g.computeVertexNormals(); return F.color(g, (x, y) => (y > l * .8 ? "#a9b36a" : col)); };
const ruedo = (g, n, inc, r0, giro = 0, alto = 0) => Array.from({ length: n }, (_, i) => { const k = g.clone(); k.rotateX(inc); k.translate(0, alto, r0); k.rotateY(i / n * 2 * Math.PI + giro); return k; });
// Cáliz: 5 sépalos y, entre ellos, 5 del calículo, más angostos. inc: ángulo desde el eje de la flor.
const sepalos = (inc, l = .44) => [...ruedo(hojuela(l, .135, .10, "#5f9440"), 5, inc, .07), ...ruedo(hojuela(l * .86, .095, .06, "#6fa24b"), 5, inc + .10, .07, .628)];
function petalo(nx = 6, ny = 6) { const g = new THREE.PlaneGeometry(1, 1, nx, ny), p = g.attributes.position; for (let i = 0; i < p.count; i++) { const v = p.getY(i) + .5, s = p.getX(i) * 2, w = .27 * Math.pow(Math.sin(Math.PI * Math.min(.97, .06 + v * .80)), .62); p.setXYZ(i, s * w, v * .50, .13 * v * v + s * s * .045 + Math.sin(s * 4 + v * 3) * .008); } g.computeVertexNormals(); return F.color(g, (x, y) => (y < .07 ? "#eef0c4" : "#fdfdfa")); }
const petalos = (inc = 1.32, nx, ny) => ruedo(petalo(nx, ny), 5, inc, .10, .314, .03);
function estambres(n = 22, col = "#e9b92f") { const r = azar(5), out = []; for (let i = 0; i < n; i++) { const l = .10 + (i % 3) * .035, f = F.mover(F.color(new THREE.CylinderGeometry(.006, .008, l, 3, 1, true), "#e8e6b8"), 0, l / 2, 0), t = F.mover(F.color(new THREE.SphereGeometry(.026, 5, 4).scale(1, 1.25, .6), col), 0, l + .01, 0), g = F.unir([f, t]); g.rotateX(.50 + r() * .25); g.translate(0, .03, .155); g.rotateY(i / n * 2 * Math.PI); out.push(g); } return out; }
function pistilos(n = 80, tono = "#cfd06a") { const out = [F.mover(F.color(new THREE.SphereGeometry(.135, 12, 9).scale(1, .95, 1), "#c7cf74"), 0, .075, 0)], b = new THREE.ConeGeometry(.012, .04, 4); for (let i = 0; i < n; i++) { const inc = Math.acos(1 - (i + .5) / n * .95), g = F.color(b.clone(), tono); g.translate(0, .15, 0); g.rotateX(inc); g.rotateY(i * 2.39996); g.translate(0, .07, 0); out.push(g); } return out; }
const flor = (n = 0) => F.unir([...sepalos(1.55, .36), ...petalos(1.30, n ? 2 : 6, n ? 3 : 6), ...estambres(n > 1 ? 7 : n ? 14 : 22), ...pistilos(n > 1 ? 6 : n ? 24 : 80)]);
const boton = (globo, det = 1) => F.unir([F.mover(F.color(new THREE.SphereGeometry(globo ? .24 : .15, det ? 14 : 7, det ? 10 : 5).scale(1, globo ? .95 : 1.15, 1), globo ? "#fbfbf5" : "#b7c98a"), 0, globo ? .22 : .16, 0), ...sepalos(globo ? .95 : .10, globo ? .40 : .34)]);
const caliz = (inc) => F.unir(sepalos(inc, .46)), cuaja = () => F.unir([...sepalos(1.25, .40), ...estambres(20, "#7a5228")]);
const escama = () => { const g = hojuela(1, .30, -.10, "#b98a62", 1.2); return g; };

const TONOS = [[0, "#8fae52"], [.22, "#c3d08a"], [.36, "#ecebc6"], [.50, "#f3ddc0"], [.62, "#ee9478"], [.74, "#dc3a34"], [.86, "#c8141f"], [1, "#96091a"]], SEMILLA = [[0, "#9fbf4e"], [.36, "#d9d47a"], [.7, "#e8c24a"], [1, "#d9a63a"]];
const tono = (t, m) => { let i = 1; while (i < t.length - 1 && m > t[i][0]) i++; const [a, x] = t[i - 1], [b, y] = t[i]; return C(x).lerp(C(y), Math.min(1, Math.max(0, (m - a) / (b - a)))); };

// ---------------------------------------------------------------- planta
class Frutilla extends Planta {
  constructor(escena, mat) { super(escena, mat); this.apartar = { hoja: .05, escapo: .05, ramita: .025, fruto: .03, flor: .025, boton: .02, estolon: .06, hija: .05, raiz: .04, corona: 0 }; }
  bancos(b, mat) {
    return { hoja: b(F.foliolo(mat.ancho, 10, 12), mat.hoja, 900), peciolo: b(F.peciolo(), mat.verde, 10), aguijon: b(escama(), mat.flor, 400), fruto: b(fruto(), mat.fruto, 160), aquenio: b(aquenios(), mat.aquenio, 160), flor: b(flor(), mat.flor, 160), boton: b(boton(), mat.flor, 160), globo: b(boton(true), mat.flor, 160), cuaja: b(cuaja(), mat.flor, 160), caliz: b(caliz(1.62), mat.flor, 160) };
  }
  niveles() { const h = (x, y) => F.foliolo(this.mat.ancho, x, y); return { hoja: [this.b.hoja.m.geometry, h(6, 8), h(4, 5)], fruto: [this.b.fruto.m.geometry, fruto(20, 14, 0), fruto(14, 9, 0)], aquenio: [this.b.aquenio.m.geometry, aquenios(1, 4, 3), aquenios(2, 4, 2)], flor: [this.b.flor.m.geometry, flor(1), flor(2)] }; }
  livianas() { return { hoja: F.foliolo(this.mat.ancho, 4, 4), peciolo: F.peciolo(3, 1), aguijon: escama(), fruto: fruto(12, 8, 0), aquenio: aquenios(3, 4, 2), flor: flor(2), boton: boton(false, 0), globo: boton(true, 0), cuaja: cuaja(), caliz: caliz(1.62) }; }
  madera() { return false; }
  pinta(o) { return o.tipo === "raiz" ? this.mat.raiz : o.tipo === "hoja" || o.tipo === "escapo" || o.tipo === "ramita" ? this.mat.rama : o.tipo === "estolon" ? this.mat.estolon : this.mat.corona; }

  suelo(x, z) { const b = this.base.position; return camellon(x + b.x) - b.y; }       // altura del camellón en coordenadas de la planta
  // Tallito que sale con una dirección, se dobla por su peso y se apoya en el suelo si llega a tocarlo.
  camino(p0, dir, largo, n, peso, r0, r1, sobre, alzar = 0) {
    const pts = [], p = p0.clone(), d = dir.clone().normalize(), paso = largo / n;
    for (let i = 0; i <= n; i++) { const f = i / n; pts.push({ p: p.clone(), r: r0 + (r1 - r0) * f, s: f * largo }); d.y += (alzar - peso) * f / n * 6; d.normalize(); p.addScaledVector(d, paso); const h = this.suelo(p.x, p.z) + sobre; if (i > 0 && p.y < h) { const cae = h - p.y; p.y = h; d.y = Math.max(d.y, cae < .001 ? d.y : 0); d.normalize(); } }
    return pts;
  }
  crear(semilla, est) {
    const raiz = this.iniciar(semilla, est, false), giro = this.r() * 6.283, otra = (k) => (this.r = azar(semilla * 7919 + 131 * k)), t = .55 + est.corona * .15; this.giro = giro;
    otra(1); this.coronita(raiz, t, est);
    const lado = Math.sign(this.base.position.x);                  // hacia afuera del camellón: ahí cuelga la fruta
    for (let i = 0; i < est.hojas; i++) { otra(10 + i); this.hojaF(raiz, giro + i * 2.4, est.hojas > 1 ? i / (est.hojas - 1) : 1, est.tam * (this.vigor || 1), est.pec * (this.vigor || 1), est, this.sede(i, est, giro), t); }
    if (est.brote) { otra(9); this.hojaF(raiz, giro + 1, 0, est.tam * .35 * est.brote, est.pec * .22 * est.brote, { ...est, otono: 0, echada: 0 }, V(), t); }
    for (let k = 0; k < est.racimos; k++) { otra(60 + k); const az = lado ? Math.atan2(0, lado) + (k - (est.racimos - 1) / 2) * .62 + (this.r() - .5) * .3 : giro + k * 6.283 / est.racimos + this.r() * .5; this.racimo(raiz, -az, est, k); }
    for (let k = 0; k < est.guias; k++) { otra(90 + k); this.guia(raiz, giro + .6 + k * 6.283 / est.guias + (this.r() - .5) * .5, est, t); }
    this.aplicarOcultos(); this.separar(this.separacion); this.sincronizar(raiz);
  }
  sede(i, est, giro) { const n = est.coronas || 1, k = i % n, a = giro + 1 + k * 6.283 / n; return n > 1 ? V(Math.cos(a) * .016, 0, Math.sin(a) * .016) : V(); }      // de cuál corona sale cada hoja
  // Corona: tallo corto y grueso, cubierto por restos de estípulas, del que sale todo.
  coronita(raiz, t, est) {
    const r = this.r, n = est.coronas || 1; for (let c = 0; c < n; c++) { const o = this.sede(c, est, this.giro), g = new THREE.SphereGeometry(1, 18, 14), p = g.attributes.position; for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), k = 1 + .10 * Math.sin(x * 6 + z * 5) + .08 * Math.sin(y * 11 + x * 4); p.setXYZ(i, x * .0135 * t * k * (y < 0 ? 1.05 : .92), y * .024 * t * k, z * .0135 * t * k); } g.translate(o.x, 0, o.z); g.computeVertexNormals(); this.malla(raiz, g, this.mat.corona);
    for (let i = 0; i < 9 + est.corona * 3; i++) { const a = i * 2.4, y = -.004 + r() * .018 * t, d = V(Math.cos(a), 0, Math.sin(a)); this.b.aguijon.poner(raiz, M().compose(d.clone().multiplyScalar(.0105 * t).setY(y).add(o), Q().setFromUnitVectors(UP, d.clone().multiplyScalar(.42).setY(1).normalize()).multiply(Q().setFromAxisAngle(UP, -a + Math.PI / 2)), V(1, 1, 1).multiplyScalar(.013 + r() * .008)), C(r() < .5 ? "#c99a78" : "#9a6a4a")); } }
    for (let i = 0; i < 8 + est.corona * 5; i++) this.raicilla(raiz, i / (8 + est.corona * 5) * 6.283 + r() * .4, (.09 + r() * .13) * t, .0011 + r() * .0007, 0);
  }
  hojaF(padre, az, f, L, pec, est, p0, t = 1) {   // f: 0 la más nueva, al centro, a 1 la más vieja, afuera
    const r = this.r, joven = f < .10, crece = Math.min(1, .42 + f * 2.2), inc = Math.min(1.42, .10 + f * .78 + est.echada * (.25 + f * .75) + (r() - .5) * .16), fuera = V(Math.cos(az), 0, Math.sin(az)), dir = fuera.clone().multiplyScalar(Math.sin(inc)).setY(Math.cos(inc)), l = (1.08 - .30 * r()) * pec * crece; L *= crece * (.9 + r() * .2);
    const seca = est.otono > 1 ? r() < (est.otono - 1) * f * 1.6 + (est.otono >= 2 ? .25 : 0) : false, roja = est.otono > 0 && r() < est.otono * (.25 + f * .7);
    const pts = this.camino(p0.clone().addScaledVector(fuera, .009 * t).add(V(0, .010 * t, 0)), dir, l, 8, .22 + est.echada * .4, .0021 * Math.min(1, .5 + l * 5), .0013, L * .22), o = this.tallo("hoja", padre, V(), Q(), dir.clone(), pts, 6); o.s = 0; o.foliolos = 3;
    const fin = pts[pts.length - 1], m = F.enS(o.m, l), ad = m.t.clone(); ad.y = ad.y * .30 - est.echada * .10 - f * .10; ad.addScaledVector(fuera, .35).normalize(); const n = UP.clone().addScaledVector(ad, -ad.y).normalize(), x = V().crossVectors(ad, n), B = M().makeBasis(x, ad, n), qb = Q().setFromRotationMatrix(B);
    const col = () => { const k = .90 + r() * .2; return seca ? C(0).setRGB(5.2 * k, 1.15 * k, 1.5 * k) : roja ? C(0).setRGB((6.5 + r() * 4) * k, (.9 + r() * 1.3) * k, .9) : joven ? C(0).setRGB(1.7 * k, 1.35 * k, .9 * k) : C(0).setRGB(k * (.92 + r() * .16), k, k * .92); };
    const pon = (ang, l2, lado) => { const q = qb.clone().multiply(Q().setFromEuler(new THREE.Euler(0, 0, ang))).multiply(Q().setFromEuler(new THREE.Euler((joven ? .75 : seca ? -.6 : -.05 - r() * .22), lado * (joven ? 1.0 : .16), 0))), off = V(0, .006, 0).applyQuaternion(qb.clone().multiply(Q().setFromEuler(new THREE.Euler(0, 0, ang)))); this.b.hoja.poner(o, M().compose(fin.p.clone().add(off), q, V(l2 * (joven ? .7 : 1.04), l2, l2)), col()); o.copias[o.copias.length - 1].s = l; };
    pon(0, L, 0); for (const s of [1, -1]) pon(s * (joven ? .5 : 1.42), L * .93, -s);
    return o;
  }
  // Inflorescencia: el eje termina en la flor primaria; más abajo salen dos secundarias y de ellas, terciarias.
  racimo(raiz, az, est, k) {
    const r = this.r, alarga = Math.min(1, .16 + Math.max(0, est.v) * .92), fuera = V(Math.cos(az), 0, Math.sin(az)), carga = Math.max(0, Math.min(1, (est.v - 1.4) / .9)), inc = .55 + r() * .25 + carga * .35, dir = fuera.clone().multiplyScalar(Math.sin(inc)).setY(Math.cos(inc)), L = (.105 + r() * .035) * alarga, atraso = k * .085 * est.d;
    const o = this.tallo("escapo", raiz, V(), Q(), dir.clone(), this.camino(fuera.clone().multiplyScalar(.008).setY(.012), dir, L, 9, .10 + carga * .55, .0021, .0017, .012), 6); o.s = 0;
    const rama = (padre, s, d, largo, orden, v) => {
      const m = F.enS(padre.m, s), peso = v > 1.3 ? .30 + Math.min(1, v - 1.3) * 1.0 : .05, gr = MEDIDAS.peso[orden], g = gr[0] + (gr[1] - gr[0]) * r(), T = escalaDe(g), tam = this.tamano(v, T);
      const x = this.tallo("ramita", padre, V(), Q(), d.clone(), this.camino(m.p, d, largo, 7, peso, .0014, .0010, v > 1.4 ? tam * .40 : .006), 5); x.s = m.s; this.organoF(x, v, T, g, tam, est); return x; };
    const fin = F.enS(o.m, L), gira = (d, a, b) => { const l = V().crossVectors(d, UP).normalize(); return d.clone().addScaledVector(l, a).add(V(0, b, 0)).normalize(); }, vs = (lag) => { const v = est.v - atraso - lag * est.d + (r() - .5) * .05 * est.d; return Math.max(.05, est.techo ? v : est.v < .9 ? Math.min(.87, v) : est.v < 1 ? Math.min(.99, v) : v); };
    rama(o, L, gira(fin.t, 0, .1), (.040 + r() * .015) * alarga, 0, vs(0));
    for (const s of [1, -1]) { const x = rama(o, L * (.97 - (s > 0 ? 0 : .05)), gira(fin.t, s * .85, .25), (.062 + r() * .02) * alarga, 1, vs(.26 + r() * .06)); if (est.racimos > 2) for (const q of s > 0 || r() < .6 ? [1, -1] : [1]) rama(x, x.m[x.m.length - 1].s * .52, gira(F.enS(x.m, x.m[x.m.length - 1].s * .5).t, q * .9, .3), (.036 + r() * .014) * alarga, 2, vs(.52 + r() * .12)); }
  }
  tamano(v, T) { return v < 1.25 ? .03 : T * (v < 2 ? .22 + .42 * (v - 1.25) / .75 : .64 + .36 * Math.min(1, (v - 2) / .7)); }
  organoF(rama, v, T, gramos, tam, est) {
    const m = rama.m[rama.m.length - 1], p = m.p, r = this.r, luz = C("#ffffff"), pon = (b, o, k, col) => { this.b[b].poner(o, M().compose(V(), Q().setFromAxisAngle(UP, r() * 6.283), V(k, k, k)), col); o.copias[o.copias.length - 1].s = 0; };
    if (v < 1.25) { const d = m.t.clone().add(V(0, v > .88 ? .9 : .25, 0)).normalize(), o = this.organo(v < 1 ? "boton" : "flor", rama, p, Q().setFromUnitVectors(UP, d), d); o.s = m.s; if (v < .88) pon("boton", o, .012 + .016 * v, luz); else if (v < 1) pon("globo", o, .026, luz); else pon("flor", o, .031, luz); return; }
    if (est.cosecha && v - 2 > .80 && r() < est.cosecha) { rama.cosechada = true; return; }        // se cosecha con cáliz: queda el pedicelo
    // El fruto cuelga; si toca el camellón, se acuesta sobre él siguiendo la pendiente.
    const md = Math.max(0, v - 2), alto = p.y - this.suelo(p.x, p.z), cae = Math.min(1, Math.max(0, (alto - tam * .40) / (tam * .75))), fuera = V(p.x, 0, p.z).normalize(), px = p.x + fuera.x * .02, pend = (this.suelo(px, p.z) - this.suelo(p.x, p.z)) / .02, d = V(fuera.x, pend * Math.abs(fuera.x), fuera.z).normalize().multiplyScalar(1 - cae).add(V(0, -cae, 0));
    if (v < 1.6) d.lerp(m.t, .5); d.normalize(); const o = this.organo("fruto", rama, p, Q().setFromUnitVectors(UP, d), d); o.s = m.s; o.madurez = md; o.peso = gramos; o.color = tono(TONOS, md); o.semilla = tono(SEMILLA, md); const giro = Q().setFromAxisAngle(UP, r() * 6.283);
    for (const [b, c, e] of [["fruto", o.color, tam], ["aquenio", o.semilla, tam]]) { this.b[b].poner(o, M().compose(V(), giro, V(e * (.94 + (gramos % 1) * .12), e, e)), c); o.copias[o.copias.length - 1].s = 0; }
    if (v < 1.55) pon("cuaja", o, .029, luz); else pon("caliz", o, Math.max(.026, tam * .74), luz);
  }
  // Estolón o guía: tallo rastrero; en su segundo nudo nace una planta hija, igual a la madre.
  guia(raiz, az, est, t) {
    const r = this.r, base = this.base.position.clone(); let p = V(Math.cos(az) * .011 * t, .010, Math.sin(az) * .011 * t), padre = raiz, dir = V(Math.cos(az), .55, Math.sin(az));
    for (let c = 0; c < (est.cadena ? 2 : 1); c++) {
      const largo = (.30 + r() * .09) * est.largo * (c ? .62 : 1); if (largo < .01) break;
      const o = this.tallo("estolon", padre, V(), Q(), dir.clone().normalize(), this.camino(p, dir, largo, 20, .34, .0017, .0013, .0035), 6); o.s = c ? 0 : undefined; if (c) o.s = 0;
      const n1 = F.enS(o.m, largo * .5); this.b.aguijon.poner(o, M().compose(n1.p, Q().setFromUnitVectors(UP, n1.t.clone().add(V(0, .5, 0)).normalize()), V(.014, .014, .014)), C("#a8b86a")); o.copias[o.copias.length - 1].s = largo * .5;
      if (!est.hijas) break; const fin = o.m[o.m.length - 1], h = this.organo("hija", o, fin.p, Q(), UP.clone()); h.s = fin.s; h.p.y -= .002; const g = new THREE.SphereGeometry(.0055, 10, 8); g.scale(1, 1.4, 1); this.malla(h, g, this.mat.corona);
      this.base.position.x += fin.p.x; this.base.position.y += fin.p.y - .002;          // las hojas de la hija miden el suelo desde donde está ella
      const nh = Math.max(1, est.hijas - c); for (let i = 0; i < nh; i++) this.hojaF(h, az + 1 + i * 2.4, nh > 1 ? .15 + .85 * i / (nh - 1) : .3, .034 + est.hijas * .003, .030 + est.hijas * .006, { ...est, echada: .1, otono: 0 }, V(), .5);
      if (est.arraigo) for (let i = 0; i < 6; i++) this.raicilla(h, i / 6 * 6.283 + r(), .045 * est.arraigo * (c ? .5 : 1), .0008, 1);
      if (c === 0) { padre = h; p = V(Math.cos(az) * .006, .003, Math.sin(az) * .006); dir = V(Math.cos(az + .25), .45, Math.sin(az + .25)); }
    }
    this.base.position.copy(base);
  }
}

// ---------------------------------------------------------------- textos
const PARTES = {
  corona: ["Corona", "Tallo corto y grueso, a ras de suelo. De ella salen hojas, flores, estolones y raíces. Si se entierra, se pudre; si queda muy afuera, se seca."],
  raiz: ["Raíz", "Fibrosa y superficial. Las raíces nuevas salen siempre desde la corona."],
  hoja: ["Hoja", "Tiene 3 folíolos de borde dentado sobre un pecíolo largo con pelitos. En su axila hay una yema que puede dar un estolón, otra corona o flores."],
  escapo: ["Tallo floral", "Sostiene la inflorescencia. Termina en la flor primaria, la primera en abrir, y más abajo se divide en dos secundarias."],
  ramita: ["Pedicelo", "Tallito de cada flor. Con el peso del fruto se dobla hasta apoyarlo en el mulch."],
  flor: ["Flor", "5 pétalos blancos y anchos, unos 20 estambres amarillos y muchos pistilos al centro. Cada pistilo polinizado forma un aquenio. Con heladas, bajo 12 °C o sobre 30 °C la polinización puede fallar."],
  boton: ["Botón floral", "La flor aún cerrada, cubierta por los sépalos y el calículo."],
  fruto: ["Fruto", "La parte roja es el receptáculo que engordó. Los verdaderos frutos son los aquenios, las «semillas» de afuera. Se cosecha con su cáliz."],
  estolon: ["Estolón o guía", "Tallo rastrero que nace de la corona. En su segundo nudo forma una planta hija. Si se busca fruta, se corta para que no reste fuerza."],
  hija: ["Planta hija", "Planta nueva, igual a la madre. Cuando tiene raíces se puede separar y plantar: así se multiplican en los viveros."],
  mulch: ["Mulch", "Plástico que cubre el camellón: frena malezas, guarda humedad, entibia la tierra y mantiene limpia la fruta."],
  suelo: ["Camellón", "35 cm de alto por 70 de base, redondeado y con dos hileras; 1,2 m entre centros. Da buen drenaje, porque la corona no tolera el exceso de agua."],
};
const madurez = (m) => (m < .24 ? "verde" : m < .54 ? "blanco" : m < .70 ? "pintón" : m < .93 ? "maduro" : "sobremaduro");

// ---------------------------------------------------------------- lupa
function armarF(tipo, org, mat) {
  if (["escapo", "ramita", "estolon", "hija", "tallo"].includes(tipo)) {
    const { g, pon, listo } = mesa(); capas(pon, [["Médula", "Tejido blando del centro, que guarda agua y reservas.", 0, .55, "#eef0d4"], ["Xilema", "Sube agua y nutrientes. Por el estolón alimenta a la planta hija mientras no tiene raíces.", .55, .70, "#e6d09a"], ["Cámbium", "Capa finísima que se divide: hacia adentro forma xilema y hacia afuera, floema.", .70, .73, "#3f9a3a"], ["Floema", "Lleva los azúcares de las hojas a frutos, raíces y plantas hijas.", .73, .81, "#c08a45"], ["Corteza", "Protege y también hace fotosíntesis cuando es verde.", .81, .94, "#94b65a"], ["Epidermis", "La piel, con pelitos. Se pone rojiza al sol.", .94, 1, null]], mat[tipo === "estolon" ? "estolon" : "rama"], false);
    g.userData.r = 1.15; g.rotation.z = -.18; return listo();
  }
  const { g, pon, color, listo } = mesa(), S = 1.9;
  if (tipo === "flor" || tipo === "boton") {
    const e = (k) => k.scale(S, S, S);
    pon(F.mover(F.peciolo().scale(.045, .7, .045), 0, -.7, 0), std({ color: "#7fa352" }), "Pedicelo", "Une la flor con el tallo floral.", V(0, -1, 0), .45);
    sepalos(1.5, .38).forEach((k, i) => pon(e(k), color, i < 5 ? "Sépalo" : "Calículo", i < 5 ? "Son 5. Protegen el botón y después quedan como las hojitas verdes de la frutilla." : "5 hojitas más angostas, por fuera y entre los sépalos.", rad(i % 5, 5, i < 5 ? 0 : .628, -.5), i < 5 ? .5 : .8));
    petalos(1.30).forEach((k, i) => pon(e(k), color, "Pétalo", "Son 5, blancos, anchos y redondeados. Caen pocos días después de abrir la flor.", rad(i, 5, .314, .08), .75));
    const s = estambres(24); for (let i = 0; i < 6; i++) pon(e(F.unir(s.filter((_, k) => k % 6 === i))), color, "Estambres", "Parte masculina: la antera amarilla suelta el polen. Si se ve negra al centro, hubo helada.", rad(i, 6, .2, .6), .7);
    const p = pistilos(110); pon(e(p[0]), color, "Receptáculo", "Es lo que crece y se transforma en la parte roja que se come.", V(0, 1, 0), .4); pon(e(F.unir(p.slice(1))), color, "Pistilos", "Parte femenina. Cada uno forma un aquenio; si faltan por polinizar, la frutilla sale deforme.", V(0, 1, 0), 1.05);
    g.userData.r = 1.35;
  } else if (tipo === "fruto") {
    const c = org?.color || C("#c8141f"), T = 1.75, capa = (a, b, col, n, t, d, extra = {}) => { const pts = []; for (let i = 0; i <= 26; i++) { const v = i / 26 * .998; pts.push(new THREE.Vector2(Math.max(1e-4, radio(v) * b * T), (.5 + (v - .5) * (b > .9 ? 1 : .55 + b * .45)) * T)); } for (let i = 26; i >= 0; i--) { const v = i / 26 * .998; pts.push(new THREE.Vector2(Math.max(1e-4, radio(v) * a * T), (.5 + (v - .5) * (a > .9 ? 1 : .55 + a * .45)) * T)); } const k = pon(new THREE.LatheGeometry(pts, 40, .9, 4.5), std({ color: col, roughness: .5, ...extra }), n, t, d, .9); return k; };      // abierto por un lado, para ver adentro
    const clara = C("#fbe9dc").lerp(c, .25), media = C("#ffd9cf").lerp(c, .55);
    capa(0, .30, C("#fdf6ec").lerp(c, .12), "Médula", "El centro, pálido y a veces hueco en frutos muy grandes.", V(0, 1, 0)); capa(.32, .40, "#f6e3b8", "Haces vasculares", "Los hilos claros que llevan agua y azúcar hasta cada aquenio.", V(0, .35, 0)); capa(.42, .93, media, "Corteza o pulpa", "La parte jugosa del receptáculo. Crece por señales que mandan los aquenios.", V(0, -.35, 0)); capa(.94, 1, c, "Piel", "Muy delgada: por eso la frutilla se machuca con facilidad.", V(0, -1, 0), { roughness: .3 });
    const s = std({ color: org?.semilla || "#e8c24a", roughness: .6 }), a = aquenios(1, 8, 6), n = a.attributes.position.count / AQUENIOS.length, ix = a.index.count / AQUENIOS.length;
    for (let q = 0; q < 6; q++) { const l = []; AQUENIOS.forEach((k, i) => { const an = ((k.a % 6.283) + 6.283) % 6.283; if (Math.floor(an / 6.2832 * 6) % 6 !== q) return; const h = new THREE.BufferGeometry(); for (const at of ["position", "normal", "uv", "color"]) { const w = at === "uv" ? 2 : 3; h.setAttribute(at, new THREE.BufferAttribute(a.attributes[at].array.slice(i * n * w, (i + 1) * n * w), w)); } h.setIndex(Array.from(a.index.array.slice(i * ix, (i + 1) * ix), (j) => j - i * n)); l.push(h); }); const an = (q + .5) / 6 * 6.2832; pon(F.unir(l).scale(T, T, T), s, "Aquenios", "Los verdaderos frutos, cada uno con una semilla. Una frutilla lleva cerca de 200.", V(Math.cos(an), 0, Math.sin(an)), .8); }
    sepalos(1.7, .40).forEach((k, i) => pon(k.scale(T, T, T), color, i < 5 ? "Sépalo" : "Calículo", "El cáliz verde. Se cosecha pegado al fruto.", rad(i % 5, 5, i < 5 ? 0 : .628, -1.4), .7));
    pon(F.mover(F.peciolo().scale(.05, .5, .05), 0, -.5, 0), std({ color: "#7fa352" }), "Pedicelo", "Al cosechar se corta dejando un trocito.", V(0, -1, 0), 1.4);
    g.userData.r = 1.35; g.rotation.z = Math.PI; g.position.y = .85;
  } else {
    const geo = F.foliolo(mat.ancho, 18, 24), m = mat.hoja.clone(); m.onBeforeCompile = mat.hoja.onBeforeCompile; const h = (a, l, nom, dir, d) => { const k = pon(geo, m, nom, "Ancho y redondeado, con dientes grandes. Al amanecer suele tener gotitas en los dientes: es agua que la planta elimina.", dir, d); k.userData.base.set(0, .92, 0); k.rotation.z = a; k.scale.setScalar(l); };
    h(0, 1, "Folíolo central", V(0, 1, .1), .5); for (const s of [1, -1]) h(-s * 1.42, .93, "Folíolo lateral", V(s, .2, .2), .6);
    pon(F.peciolo().scale(.028, .92, .028), std({ color: "#86a052" }), "Pecíolo", "Largo y con pelitos. Levanta los folíolos para captar luz; se alarga cuando la planta está apretada.", V(0, -1, 0), .2);
    for (const s of [1, -1]) pon(F.mover(hojuela(.26, .07, .1, "#b98a62"), s * .02, -.02, 0, 0, 0, -s * .35), color, "Estípula", "Par de hojitas papiráceas que abrazan la corona en la base del pecíolo.", V(s, -.8, 0), .3);
    g.userData.r = 1.35; g.position.y = -.7;
  }
  return listo();
}

// ---------------------------------------------------------------- hilera: dos por camellón, en tresbolillo
function sitios(n, d, desorden) {
  if (!d) return { lista: [{ i: 0, v: 0, x: 0, z: 0, giro: 0, vigor: 1, ops: [], piezas: null, grupo: null }], centro: 0, largo: 1.3 };
  const filas = Math.ceil(n / 2), medio = filas >> 1, az = (i) => { const x = Math.sin(i * 127.1 + 11.7) * 43758.5453; return x - Math.floor(x); }, lista = [];
  for (let i = 0; i < n; i++) { const lado = i % 2, j = (i >> 1) - medio, v = lado + 2 * (((j % 3) + 3) % 3), c = i === 2 * medio, e = desorden && !c ? 1 : 0; lista.push({ i, v, x: (lado ? 1 : -1) * MEDIDAS.hileras / 2 + e * (az(v + 40) - .5) * .07, z: j * d + lado * d / 2 + e * (az(i) - .5) * d * .45, giro: 0, vigor: e ? [.95, .72, 1.08, .85, .66, 1.02][v] : 1, ops: [], piezas: null, grupo: null }); }
  return { lista, centro: 2 * medio, largo: 2 * medio * d + d + .9 };
}

export default {
  id: "frutilla", Planta: Frutilla, MACROS, ESTADIOS, estadio, PARTES, madurez, armar: armarF, sitios,
  TIRON: { hoja: .10, escapo: .11, ramita: .07, fruto: .055, flor: .03, boton: .03, estolon: .16, hija: .10, raiz: .1 },
  conduccion: false, cosechas: false, fija: true, largo0: 1.3, plastico: "negro", viento: ".05",
  capas: [["Hojas", ["hoja"]], ["Flores", ["flor"]], ["Frutos", ["fruto"]], ["Estolones", ["estolon"]]],
  distancias: [[0, "Una planta"], [.30, "30 cm"], [.27, "27 cm"], [.25, "25 cm"]], cuantas: (d) => 2 * (Math.round(1.05 / d) + 1), maximo: (d) => 2 * (Math.floor(2.1 / d) + 1),
  densidad: (d) => `Dos hileras a ${MEDIDAS.hileras * 100} cm, en tresbolillo: ${(2 / d).toLocaleString("es-CL", { maximumFractionDigits: 1 })} plantas por metro de camellón, unas ${(Math.round(2 / d / 1.2 * 100) * 100).toLocaleString("es-CL")} por hectárea.`,
  tallo: (t) => (t === "hija" ? "estolon" : t), esTallo: (t) => ["escapo", "ramita", "estolon", "hija"].includes(t), doblar: () => 1.1,
  corte: () => "En la cara del corte se ven los haces que llevan agua y azúcares.",
  camara: (k) => ({ d: Math.max(1.75, .86 / k + .30), y: ALTO + (k < .75 ? .06 : .08), a: .75, b: .42, min: .07, max: 5, crece: k < .75 ? .50 : .55 }), sol: [1.15, 1.0, .95], raices: { y: ALTO - .02, d: .75 },
  foco(etapa, todos, V) {
    const m = etapa.macro, uno = (t, f = () => true) => todos.filter((k) => k.tipo === t && k.padre && f(k)), lejos = (l) => l.map((o) => [o, o.obj.getWorldPosition(V())]).sort((a, b) => b[1].distanceTo(V()) - a[1].distanceTo(V()))[0]?.[0];
    if (m === "4") return { o: uno("hija")[0] || uno("estolon")[0], f: 1, d: .42, b: .5 };
    if (m === "5" || m === "6") return { o: (etapa.v < .5 ? uno("escapo")[0] : uno("flor").concat(uno("boton"))[0]), f: 1, d: etapa.v < .5 ? .30 : .24, b: .55 };
    if (m === "7" || m === "8") return { o: lejos(uno("fruto", (k) => k.madurez > .3)) || uno("fruto")[0], d: .30, b: .30 };
    return { o: todos.find((k) => k.tipo === "corona"), d: m === "0" || m === "9" ? .42 : .55, b: .55, a: .75 };
  },
  materiales(mat, { viento, std }) {
    const h = texHoja("frutilla"), mf = mapaFruta(); mat.ancho = h.ancho; mat.hoja.map = h.color; mat.hoja.bumpMap = h.relieve; mat.hoja.bumpScale = 2.2;
    mat.fruto = viento(new THREE.MeshPhysicalMaterial({ map: mf[0], bumpMap: mf[1], bumpScale: 3, vertexColors: true, roughness: .30, clearcoat: .55, clearcoatRoughness: .22 }));
    mat.aquenio = viento(std({ vertexColors: true, roughness: .5 })); mat.rama = viento(std({ color: "#8db25c", roughness: .65 })); mat.estolon = viento(std({ color: "#b4765a", roughness: .6 })); mat.hija = mat.corona;
  },
};
