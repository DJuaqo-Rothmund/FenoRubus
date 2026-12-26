// Plástico (mulch) con física: malla de triángulos con masas y varillas (Verlet).
// Los cortes son reales: se hacen sobre el plástico extendido (coordenadas uv, en metros),
// agregando vértices justo por donde pasa el cuchillo y separando los dos lados.
import { camellon, suelo, xDe, DESARROLLO, LARGO, HOYO, hoyos, enHoyo } from "./terreno.js";

const MAX = 18000, TENSION = 0.985, PIEL = 0.004;

export class Mulch {
  constructor() {
    this.pos = new Float32Array(MAX * 3); this.ant = new Float32Array(MAX * 3);
    this.uv = new Float32Array(MAX * 2); this.fijo = new Uint8Array(MAX);
    this.nuevo();
  }

  nuevo() {
    this.n = 0; this.tris = []; this.ultimo = -1; this.quieto = 0; this.agarre = null;
    const CELDA = LARGO > 4 ? .046 : .036, nu = Math.round(DESARROLLO / CELDA), nz = Math.round(LARGO / CELDA);
    for (let j = 0; j <= nz; j++) for (let i = 0; i <= nu; i++) {
      const u = (i / nu - .5) * DESARROLLO, z = (j / nz - .5) * LARGO, x = xDe(u);
      const v = this.vertice(x, camellon(x) + PIEL, z, u, z);
      this.fijo[v] = i === 0 || i === nu || j === 0 || j === nz ? 1 : 0;
    }
    const w = nu + 1;
    for (let j = 0; j < nz; j++) for (let i = 0; i < nu; i++) {
      const a = j * w + i, b = a + 1, c = a + w, d = c + 1;
      if ((i + j) & 1) this.tris.push([a, c, b], [b, c, d]); else this.tris.push([a, c, d], [a, d, b]);
    }
    // hoyo de plantación: se corta un círculo y se saca la tapa
    this.ultimo = -1;
    for (const [cx, cz] of hoyos) {
      let p = null; this.ultimo = -1;
      for (let k = 0; k <= 41; k++) {
        const q = [cx + Math.cos(k / 40 * 2 * Math.PI) * HOYO, cz + Math.sin(k / 40 * 2 * Math.PI) * HOYO];
        if (p) this.cortar(p, q);
        p = q;
      }
    }
    this.ultimo = -1;
    this.tris = this.tris.filter((t) => {
      const u = (this.uv[t[0] * 2] + this.uv[t[1] * 2] + this.uv[t[2] * 2]) / 3;
      const z = (this.uv[t[0] * 2 + 1] + this.uv[t[1] * 2 + 1] + this.uv[t[2] * 2 + 1]) / 3;
      return !enHoyo(u, z, HOYO * .985);
    });
    this.varillas();
  }

  copia() {
    const n = this.n;
    return { n, pos: this.pos.slice(0, n * 3), uv: this.uv.slice(0, n * 2), fijo: this.fijo.slice(0, n),
      tris: this.tris.map((t) => t.slice()) };
  }
  restaurar(c) {
    this.n = c.n; this.pos.set(c.pos); this.ant.set(c.pos); this.uv.set(c.uv); this.fijo.set(c.fijo);
    this.tris = c.tris.map((t) => t.slice()); this.agarre = null; this.ultimo = -1; this.varillas();
  }

  vertice(x, y, z, u, v) {
    const i = this.n++;
    this.pos.set([x, y, z], i * 3); this.ant.set([x, y, z], i * 3); this.uv.set([u, v], i * 2);
    this.fijo[i] = 0;
    return i;
  }

  // ------------------------------------------------------------ cortes
  aristas() {
    const m = new Map();
    this.tris.forEach((t, k) => {
      for (let e = 0; e < 3; e++) {
        const a = t[e], b = t[(e + 1) % 3], key = a < b ? a * MAX + b : b * MAX + a, l = m.get(key);
        if (l) l.push(k); else m.set(key, [k]);
      }
    });
    return m;
  }

  partir(i, j, t) {                    // vértice nuevo en la arista i-j
    if (this.n >= MAX - 4) return i;
    const P = this.pos, U = this.uv, l = (A, k, s, o) => A[i * s + o] * (1 - t) + A[j * s + o] * t;
    const v = this.vertice(l(P, 0, 3, 0), l(P, 0, 3, 1), l(P, 0, 3, 2), l(U, 0, 2, 0), l(U, 0, 2, 1));
    for (let o = 0; o < 3; o++) this.ant[v * 3 + o] = l(this.ant, 0, 3, o);
    this.fijo[v] = this.fijo[i] && this.fijo[j] ? 1 : 0;
    for (let k = this.tris.length - 1; k >= 0; k--) {
      const T = this.tris[k];
      for (let e = 0; e < 3; e++) {
        const a = T[e], b = T[(e + 1) % 3], c = T[(e + 2) % 3];
        if ((a === i && b === j) || (a === j && b === i)) {
          this.tris[k] = [a, v, c]; this.tris.push([v, b, c]);
          break;
        }
      }
    }
    return v;
  }

  cruces(a, b, sin = []) {             // aristas que cruza el segmento a-b (en uv), en orden
    const out = [], U = this.uv, rx = b[0] - a[0], ry = b[1] - a[1];
    for (const key of this.aristas().keys()) {
      const i = Math.floor(key / MAX), j = key % MAX;
      if (sin.includes(i) || sin.includes(j)) continue;
      const x = U[i * 2], y = U[i * 2 + 1], sx = U[j * 2] - x, sy = U[j * 2 + 1] - y, d = rx * sy - ry * sx;
      if (Math.abs(d) < 1e-12) continue;
      const s = ((x - a[0]) * sy - (y - a[1]) * sx) / d, t = ((x - a[0]) * ry - (y - a[1]) * rx) / d;
      if (s >= 0 && s <= 1 && t >= 0 && t <= 1) out.push([s, i, j, t]);
    }
    return out.sort((p, q) => p[0] - q[0]);
  }

  // Punto del borde más cercano (otro corte, el hoyo): un corte que empieza o termina a menos
  // de 2,5 cm de otro se une con él.
  bordeCercaLibre(p) { return this.bordeCerca(p, .025, this.trazo); }
  bordeCerca(p, max = .025, sin) {
    let m = max, r = null; const U = this.uv;
    for (const [key, t] of this.aristas()) if (t.length === 1) {
      const i = Math.floor(key / MAX), j = key % MAX; if (sin && (sin.has(i) || sin.has(j))) continue;
      const x = U[i * 2], y = U[i * 2 + 1], dx = U[j * 2] - x, dy = U[j * 2 + 1] - y;
      const f = Math.min(1, Math.max(0, ((p[0] - x) * dx + (p[1] - y) * dy) / (dx * dx + dy * dy || 1))), qx = x + dx * f, qy = y + dy * f, d = Math.hypot(p[0] - qx, p[1] - qy);
      if (d < m) { m = d; const l = d || 1; r = [qx + (qx - p[0]) / l * .004, qy + (qy - p[1]) / l * .004]; }
    }
    return r;
  }

  unidos(a, b) { return this.tris.some((t) => t.includes(a) && t.includes(b)); }

  // Corta de a hasta b. Los tramos seguidos se unen por `ultimo` (poner -1 al soltar).
  cortar(a, b) {
    const marca = new Set(), camino = this.ultimo >= 0 ? [this.ultimo] : [];
    const seguir = (v) => {
      const u = camino[camino.length - 1];
      if (u === v) return;
      if (u !== undefined && !this.unidos(u, v)) {      // quedó un triángulo entremedio
        const U = this.uv;
        for (const [, i, j, t] of this.cruces([U[u * 2], U[u * 2 + 1]], [U[v * 2], U[v * 2 + 1]], [u, v])) {
          if (!this.unidos(i, j)) continue;
          const w = this.partir(i, j, t), l = camino[camino.length - 1];
          if (this.unidos(l, w)) marca.add(l < w ? l * MAX + w : w * MAX + l);
          camino.push(w);
        }
      }
      const l = camino[camino.length - 1];
      if (l !== undefined && this.unidos(l, v)) marca.add(l < v ? l * MAX + v : v * MAX + l);
      camino.push(v);
    };
    for (const [, i, j, t] of this.cruces(a, b)) {
      if (!this.unidos(i, j)) continue;
      seguir(t < .14 ? i : t > .86 ? j : this.partir(i, j, t));
    }
    if (!camino.length) return false;
    if (this.nuevoTrazo !== false) { this.trazo = new Set(); this.nuevoTrazo = false; }
    const n0 = this.n; camino.forEach((v) => this.trazo.add(v));
    for (const v of new Set(camino)) this.separar(v, marca);
    for (let v = n0; v < this.n; v++) this.trazo.add(v);
    this.ultimo = camino[camino.length - 1];
    this.varillas();
    return marca.size > 0;
  }

  separar(v, marca) {                  // un vértice por cada lado del corte
    const mios = this.tris.filter((t) => t.includes(v)), grupo = mios.map((_, i) => i);
    const raiz = (i) => (grupo[i] === i ? i : (grupo[i] = raiz(grupo[i])));
    for (let i = 0; i < mios.length; i++) for (let j = i + 1; j < mios.length; j++) {
      const w = mios[i].find((q) => q !== v && mios[j].includes(q));
      if (w !== undefined && !marca.has(v < w ? v * MAX + w : w * MAX + v)) grupo[raiz(i)] = raiz(j);
    }
    const vistos = new Map();
    mios.forEach((t, i) => {
      const r = raiz(i);
      if (!vistos.size) vistos.set(r, v);
      if (!vistos.has(r)) {
        if (this.n >= MAX - 4) return;
        const P = this.pos, k = v * 3;
        const d = this.vertice(P[k], P[k + 1], P[k + 2], this.uv[v * 2], this.uv[v * 2 + 1]);
        this.ant.set([this.ant[k], this.ant[k + 1] - .0016, this.ant[k + 2]], d * 3);   // el borde salta un poco
        this.fijo[d] = this.fijo[v];
        vistos.set(r, d);
      }
      t[t.indexOf(v)] = vistos.get(r);
    });
  }

  varillas() {
    const U = this.uv, A = [], L = [], K = [];
    const pon = (i, j, k, f) => { A.push(i, j); K.push(k); L.push(Math.hypot(U[i * 2] - U[j * 2], U[i * 2 + 1] - U[j * 2 + 1]) * f); };
    for (const [key, ts] of this.aristas()) {
      const i = Math.floor(key / MAX), j = key % MAX;
      pon(i, j, 1, TENSION);
      if (ts.length === 2) {           // rigidez al doblar
        const o = ts.map((k) => this.tris[k].find((q) => q !== i && q !== j));
        pon(o[0], o[1], .09, 1);
      }
    }
    this.va = Uint16Array.from(A); this.vl = Float32Array.from(L); this.vk = Float32Array.from(K);
    this.quieto = 0; this.pasos = 0; this.version = (this.version || 0) + 1;
  }

  // ------------------------------------------------------------ física
  tomar(v, radio = .035) {             // agarrar el plástico cerca del vértice v
    const U = this.uv, P = this.pos, ids = [];
    for (let i = 0; i < this.n; i++) {
      if (Math.hypot(P[i * 3] - P[v * 3], P[i * 3 + 1] - P[v * 3 + 1], P[i * 3 + 2] - P[v * 3 + 2]) < radio &&
          Math.hypot(U[i * 2] - U[v * 2], U[i * 2 + 1] - U[v * 2 + 1]) < radio * 1.6)
        ids.push([i, P[i * 3] - P[v * 3], P[i * 3 + 1] - P[v * 3 + 1], P[i * 3 + 2] - P[v * 3 + 2]]);
    }
    this.agarre = { v, ids, meta: [P[v * 3], P[v * 3 + 1], P[v * 3 + 2]], ini: [P[v * 3], P[v * 3 + 1], P[v * 3 + 2]] };
    this.quieto = 0; this.pasos = 0;
  }
  soltar() { this.agarre = null; this.pasos = 0; }

  paso(dt, t) {
    if (!this.agarre && (this.quieto > 50 || ++this.pasos > 420)) return false;
    const { pos: P, ant: Q, fijo: F, n } = this, g = 9.8 * dt * dt;
    let mov = 0;
    for (let i = 0; i < n; i++) {
      const k = i * 3;
      if (F[i]) { Q[k] = P[k]; Q[k + 1] = P[k + 1]; Q[k + 2] = P[k + 2]; continue; }
      const h = suelo(P[k], P[k + 2]), libre = P[k + 1] - h > .012;
      for (let o = 0; o < 3; o++) {
        let d = (P[k + o] - Q[k + o]) * (libre ? .975 : .8);
        d = Math.max(-.05, Math.min(.05, d));
        Q[k + o] = P[k + o]; P[k + o] += d; mov = Math.max(mov, Math.abs(d));
      }
      P[k + 1] -= g * (libre ? .55 : 1);                    // liviano: el aire lo frena
      if (libre) { P[k] += Math.sin(t * 2 + P[k + 2] * 6) * 5e-6; P[k + 2] += Math.cos(t * 1.7 + P[k] * 5) * 4e-6; }
    }
    if (this.agarre) {
      const a = this.agarre, m = a.meta;
      // tirar fuerte del borde enterrado lo desentierra
      if (Math.hypot(m[0] - a.ini[0], m[1] - a.ini[1], m[2] - a.ini[2]) > .13)
        for (const [i] of a.ids) F[i] = 0;
      a.ids.forEach(([i, dx, dy, dz]) => {
        if (F[i]) return;
        const k = i * 3, f = .45;
        P[k] += Math.max(-.05, Math.min(.05, (m[0] + dx - P[k]) * f));
        P[k + 1] += Math.max(-.05, Math.min(.05, (m[1] + dy - P[k + 1]) * f));
        P[k + 2] += Math.max(-.05, Math.min(.05, (m[2] + dz - P[k + 2]) * f));
      });
    }
    const A = this.va, L = this.vl, K = this.vk, m = L.length;
    for (let r = 0; r < 9; r++) {
      for (let q = 0; q < m; q++) {
        const i = A[q * 2], j = A[q * 2 + 1], wi = F[i] ? 0 : 1, wj = F[j] ? 0 : 1, w = wi + wj;
        if (!w) continue;
        const a = i * 3, b = j * 3, x = P[b] - P[a], y = P[b + 1] - P[a + 1], z = P[b + 2] - P[a + 2];
        const d = Math.sqrt(x * x + y * y + z * z) || 1e-6;
        let c = (d - L[q]) / d * K[q] / w;
        if (d < L[q] && K[q] === 1) c *= .35;               // se arruga antes que comprimirse
        if (wi) { P[a] += x * c; P[a + 1] += y * c; P[a + 2] += z * c; }
        if (wj) { P[b] -= x * c; P[b + 1] -= y * c; P[b + 2] -= z * c; }
      }
      if (r % 3 === 2) for (let i = 0; i < n; i++) {        // no atraviesa la tierra
        if (F[i]) continue;
        const k = i * 3, h = suelo(P[k], P[k + 2]) + PIEL;
        if (P[k + 1] < h) {
          const e = .004, dx = (camellon(P[k] - e) - camellon(P[k] + e)) / (2 * e), l = Math.hypot(dx, 1), c = (h - P[k + 1]) / l;
          P[k] += dx / l * c; P[k + 1] += c / l;
          Q[k] += (P[k] - Q[k]) * .35; Q[k + 1] = P[k + 1]; Q[k + 2] += (P[k + 2] - Q[k + 2]) * .35;   // roce
        }
      }
    }
    this.quieto = mov < 2.5e-4 && !this.agarre ? this.quieto + 1 : 0;
    return true;
  }
}
