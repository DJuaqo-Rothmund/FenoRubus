// Camellón a lo largo del eje z, con forma de loma: redondeado arriba y con el pie tendido. Medidas en metros.
import { CULTIVO } from "./cultivo.js";
const F = CULTIVO === "frutilla";
export const ALTO = F ? .35 : .40, BASE = F ? .70 : .80, ANCHO = F ? 1.2 : 1.9, HOYO = F ? .05 : .125;   // frambuesa: hoyo de 25 cm; frutilla: 10 cm.
// Frutilla: 35 cm de alto, 70 en la base y 1,2 m entre centros de camellón (INIA Quilamapu).

export let LARGO = F ? 1.3 : 2.9;               // crece con la hilera
export const hoyos = [[0, 0]];        // centro (x, z) de cada hoyo de plantación
export function fijarHilera(largo, centros) { LARGO = largo; hoyos.splice(0, hoyos.length, ...centros); }
export const enHoyo = (x, z, r = HOYO) => hoyos.some(([a, b]) => Math.hypot(x - a, z - b) < r);

export function camellon(x) {
  const u = Math.abs(x) / (BASE / 2);
  return u >= 1 ? 0 : ALTO * (1 - u ** (F ? 3 : 2.3)) ** 1.35;
}

// Altura del suelo (o -Infinity fuera del bloque: lo que se sale, se cae).
export function suelo(x, z) {
  if (Math.abs(x) > ANCHO / 2 || Math.abs(z) > LARGO / 2) return -Infinity;
  return camellon(x);
}

// Recorrido del plástico sobre el perfil: distancia sobre la superficie -> x
export const BORDE = BASE / 2 + .07;            // hasta dónde llega el plástico (ahí queda enterrado)
const N = 400, tabla = [0];
for (let i = 1; i <= N; i++) {
  const x0 = -BORDE + (2 * BORDE * (i - 1)) / N, x1 = -BORDE + (2 * BORDE * i) / N;
  tabla.push(tabla[i - 1] + Math.hypot(x1 - x0, camellon(x1) - camellon(x0)));
}
export const DESARROLLO = tabla[N];   // ancho del plástico extendido
export function xDe(u) {              // u de -DESARROLLO/2 a +DESARROLLO/2
  const s = Math.min(DESARROLLO, Math.max(0, u + DESARROLLO / 2));
  let a = 0, b = N;
  while (b - a > 1) { const m = (a + b) >> 1; if (tabla[m] <= s) a = m; else b = m; }
  const f = (s - tabla[a]) / (tabla[b] - tabla[a] || 1);
  return -BORDE + (2 * BORDE * (a + f)) / N;
}
