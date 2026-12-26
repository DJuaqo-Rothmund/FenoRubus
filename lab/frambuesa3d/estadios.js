// Estadios de la planta, con los códigos y nombres de la guía de fenología (BBCH de frambuesa).
// Cada uno dice cómo se dibuja la planta:
//   yema   tamaño de las yemas · punta: largo de la hojita que asoma (m)
//   lat    cuánto ha crecido el lateral respecto de su largo final
//   v      avance floral del fruto terminal: 0-1 botón, 1-1,25 flor, 1,25-2 fruto verde, 2-3 maduración
//   d      cuánto se atrasan los frutos de más abajo · cosecha: parte ya cosechada de los maduros
//   primo  largo de la primocaña (m). Desde el 31 al 39 es el de la guía; en los demás es una estimación
//   otono  0 a 3: hojas verdes, coloreadas, cayendo, sin hojas · seca: la floricaña ya murió
import { CAMPO } from "./medida.js";
import { azar } from "./texturas.js";
export const MACROS = [["p", "Plantación"], ["0", "Brotación"], ["1", "Hojas"], ["3", "Cañas"], ["5", "Botón floral"], ["6", "Floración"], ["7", "Fruto"], ["8", "Maduración"], ["9", "Latencia"]];
const E = (macro, cod, nombre, texto, o) => ({ macro, cod, nombre, texto, flori: 3, yema: 1.3, punta: 0, lat: 0, v: -1, d: .8, primo: 0, otono: 0, seca: false, ...o });
const seis = { lat: 1 }, cana = (cod, largo, texto, o) => E("3", cod, `Primocaña de ${largo} cm`, texto, { primo: largo / 100, ...o });
export const ESTADIOS = [
  E("p", "Nueva", "Recién plantada", "Brotes cortos sobre una corona chica. Todavía no hay floricañas.", { flori: 0, primo: .2, primoN: 2, corona: 0 }),
  E("p", "Año 1", "Primer año", "Solo primocañas verdes. El próximo año serán floricañas y darán fruta.", { flori: 0, primo: 1.2, primoN: 5, corona: 1 }),
  E("0", "00", "Dormancia", "Yemas cerradas, cubiertas por escamas pardas. Es el momento de amarrar.", { yema: 1 }),
  E("0", "03", "Yemas hinchadas", "Yemas claramente hinchadas, con las escamas aún cerradas.", { yema: 1.6 }),
  E("0", "07", "Inicio de la brotación", "Los laterales empiezan a brotar.", { yema: 1.7, punta: .009 }),
  E("0", "08", "Puntas verdes", "Asoman las puntas verdes de los laterales.", { yema: 1.5, punta: .015 }),
  E("0", "09", "Orejas de ratón", "Las primeras hojitas se abren como orejas de ratón.", { punta: .026, primo: .03 }),
  E("1", "10", "Primeras hojas extendidas", "Las primeras hojas se separan del brote.", { lat: .10, primo: .08 }),
  E("1", "13", "Tercera hoja desplegada", "El lateral se alarga y va desplegando sus hojas.", { lat: .26, primo: .16 }),
  E("1", "16", "Seis o más hojas desplegadas", "Lateral en pleno crecimiento, todavía sin botones.", { lat: .48, primo: .28 }),
  E("1", "19", "Hojas completamente expandidas", "Las hojas del lateral alcanzan su tamaño final.", { lat: .66, primo: .36 }),
  cana("30", 3, "Los brotes de primocaña rompen el suelo junto a la corona.", { punta: .026 }),
  cana("31", 25, "10 % del crecimiento máximo.", { lat: .42 }),
  cana("32", 50, "20 % del crecimiento máximo.", { lat: .82, v: .4, d: .5 }),
  cana("34", 100, "40 % del crecimiento máximo. Crece derecha y sin fruta.", { lat: 1, v: 1.15, d: 1.1 }),
  cana("36", 150, "60 % del crecimiento máximo. Ya pasa el alambre de arriba.", { lat: 1, v: 2.08, d: .5 }),
  cana("38", 200, "80 % del crecimiento máximo.", { lat: 1, v: 2.87 }),
  cana("39", 250, "Longitud máxima: el ápice se detiene y los últimos entrenudos quedan cortos.", { lat: 1, seca: true, v: 2.9 }),
  E("5", "51", "Primeros capullos visibles", "Se ven los primeros capullos, apretados en la punta del lateral.", { lat: .74, v: .25, d: .35, primo: .42 }),
  E("5", "55", "Capullos separados", "Los tallos florales se estiran y separan los capullos.", { lat: .88, v: .65, d: .5, primo: .58 }),
  E("5", "57", "Capullos inclinados", "Los capullos se inclinan; algunos toman un tono rojizo.", { lat: .95, v: .84, d: .5, primo: .66 }),
  E("5", "59", "Pétalos visibles", "Pétalos blancos a la vista, con la flor aún cerrada.", { lat: .98, v: .96, d: .5, primo: .72 }),
  E("6", "60", "Primeras flores abiertas", "Abren las primeras flores: las de la punta del lateral.", { ...seis, v: .93, techo: 3, d: 1.1, primo: .76 }),
  E("6", "63", "30 % de flores abiertas", "La floración baja de la punta hacia la caña.", { ...seis, v: 1.055, d: 1.1, primo: .9 }),
  E("6", "65", "Plena floración", "La mitad de las flores está abierta o ya sin pétalos.", { ...seis, v: 1.15, d: 1.1, primo: 1.0 }),
  E("6", "67", "Mayoría de flores sin pétalos", "La mayoría de las flores perdió sus pétalos.", { ...seis, v: 1.62, primo: 1.1 }),
  E("6", "69", "Fin de la floración", "Casi sin pétalos; empiezan a verse los frutos.", { ...seis, v: 1.8, d: .7, primo: 1.2 }),
  E("7", "71", "10 % de frutos jóvenes", "Los primeros frutos verdes, en la punta del lateral.", { ...seis, v: 1.86, d: .7, primo: 1.28 }),
  E("7", "75", "50 % de frutos jóvenes", "La mitad de los frutos ya está formada, verde y firme.", { ...seis, v: 1.98, d: .6, primo: 1.42 }),
  E("7", "79", "Casi todos los frutos", "Casi todos los frutos están formados, aún verdes.", { ...seis, v: 2.18, d: .5, primo: 1.55 }),
  E("8", "81", "Inicio de la coloración", "Los primeros frutos pierden el verde.", { ...seis, v: 2.38, d: .6, primo: 1.62 }),
  E("8", "83", "Verde amarillento", "Los frutos adelantados pasan a verde amarillento o blanquecino.", { ...seis, v: 2.48, d: .65, primo: 1.72 }),
  E("8", "85", "Progresión de la coloración", "Aparecen los rosados y los primeros rojos.", { ...seis, v: 2.66, d: .75, primo: 1.85 }),
  E("8", "87", "Madurez de cosecha", "El fruto maduro se desprende del receptáculo.", { ...seis, v: 2.87, d: 1, primo: 2.0 }),
  E("8", "89", "Maduración completa", "Color típico de la variedad; varios frutos sobremaduros.", { ...seis, v: 3.06, d: .85, primo: 2.1 }),
  E("8", "89-5", "Mitad de la cosecha", "Quedan los receptáculos de lo cosechado y sigue madurando el resto.", { ...seis, v: 3.1, d: 1.05, cosecha: .85, primo: 2.2 }),
  E("9", "91", "Crecimiento completo", "La floricaña se seca. La primocaña terminó de crecer, con follaje verde.", { ...seis, v: 2.9, seca: true, primo: 2.5 }),
  E("9", "93", "Coloración de las hojas", "Las hojas de la primocaña se ponen amarillas y rojizas.", { ...seis, v: 2.9, seca: true, otono: 1, primo: 2.5 }),
  E("9", "95", "Caída de hojas", "Las hojas caen y la primocaña se empieza a lignificar.", { ...seis, v: 2.9, seca: true, otono: 2, primo: 2.5 }),
  E("9", "97", "Latencia", "Cañas sin hojas. La de dos años murió; la de este año será la floricaña de la próxima temporada.", { ...seis, v: 2.9, seca: true, otono: 3, primo: 2.5 }),
];
export const estadio = (cod) => ESTADIOS.find((e) => e.cod === cod) || ESTADIOS.find((e) => e.cod === "87");

// ---------------------------------------------------------------- temporada de cosecha
// Entre 15 y 18 cosechas, casi siempre cada 2 a 4 días. No se cosecha en Navidad ni Año Nuevo, y un
// día de lluvia (al azar) la corre. Cada fruto madura un día determinado: parten los terminales y
// siguen los de más abajo; si una cosecha se atrasa, se junta más fruta para la siguiente.
const { plantasHa: PLANTAS_HA, toneladas: TON, inicio: INICIO, cada: CADA } = CAMPO;
const AVANCES = [3.03, 3.001, 2.971, 2.948, 2.928, 2.909, 2.894, 2.879, 2.864, 2.842, 2.824, 2.804, 2.785, 2.766, 2.748, 2.73, 2.711, 2.69, 2.663, 2.634, 2.599, 2.554, 2.49, 2.436, 2.381, 2.338, 2.29, 2.242, 2.181, 2.115, 1.945];      // avance al 87 de los frutos de una planta, del más adelantado al más atrasado
const TOPE = Math.round((new Date(INICIO[0] + 1, 0, 31) - new Date(...INICIO)) / 864e5);      // la temporada termina a fines de enero
const dia = (d) => new Date(INICIO[0], INICIO[1], INICIO[2] + d), feriado = (d) => { const f = dia(d), t = f.getDate() + "/" + f.getMonth(); return t === "25/11" ? "Navidad" : t === "1/0" ? "Año Nuevo" : ""; };
export let COSECHAS = 15; let dias = [], notas = [], partes = [], cortes = [];      // día, motivo del atraso, fracción madura acumulada y su avance
export function temporada(semilla) {
  const r = azar(semilla * 101 + 7), densidad = (d) => .09 + Math.exp(-(((d - TOPE * .38) / (TOPE * .36)) ** 2));      // máximo cerca de fin de año y una cola de repaso
  const meta = 15 + Math.floor(r() * 4), lluvia = [.36, .25, .15, .07][meta - 15];       // cuántas cosechas tocan: los años lluviosos tienen menos
  for (let intento = 0; intento < 3000; intento++) {
    dias = [0]; notas = [""];
    for (;;) { const k = r(), paso = CADA + (k < .15 ? -1 : k > .88 ? 1 : 0); let d = dias[dias.length - 1] + paso, m = []; for (;;) { const f = feriado(d); if (f) m.push(f); else if (r() < lluvia) m.push("lluvia"); else break; d++; } if (d > TOPE) break; dias.push(d); notas.push(m.filter((x, i) => m.indexOf(x) === i).join(" y ")); }
    if (dias.length === meta && dias[dias.length - 1] >= TOPE - 6) break;
  }
  COSECHAS = dias.length; const area = (h) => { let t = 0; for (let d = -4; d <= h; d++) t += densidad(d); return t; }, total = area(dias[COSECHAS - 1]);
  partes = dias.map((d) => area(d) / total); cortes = partes.map((q) => { const x = q * (AVANCES.length - 1), i = Math.min(AVANCES.length - 2, Math.floor(x)); return AVANCES[i] + (AVANCES[i + 1] - AVANCES[i]) * (x - i); });
}
export function turnoDe(v) { let t = 1; while (t < COSECHAS && v < cortes[t - 1]) t++; return t; }
// Cómo está un fruto cuando faltan días para su cosecha: los últimos 15 toma color; antes crece verde y antes fue flor.
export const avanceEn = (turno, hoy) => { const n = (dias[turno - 1] - dias[hoy - 1]) / 3; return n <= 0 ? 2.90 : n <= 5 ? 2.90 - n * .1 : Math.max(.95, 2.40 - (n - 5) * .165); };
export function fechaDe(n) { const d = dia(dias[n - 1]); return `${d.getDate()} de ${d.getMonth() === 11 ? "diciembre" : "enero"}`; }
export const esperaDe = (n) => (n < 2 ? "" : ` Pasaron ${dias[n - 1] - dias[n - 2]} días${notas[n - 1] ? `; se corrió por ${notas[n - 1]}` : ""}.`);

// Marco de plantación a 70 cm sobre la hilera, con 6 a 10 floricañas por metro; el rendimiento
// esperado con 6 y con 10 viene de medida.js. La carga reparte esa fruta entre las cañas que haya.
export const METROS_HA = PLANTAS_HA * .7, frutosPorCana = (cm) => (TON[0] + (cm - 6) * (TON[1] - TON[0]) / 4) * 1e6 / 3.25 / (METROS_HA * cm);
export const cargaDe = (cm) => Math.min(1, Math.max(.1, (frutosPorCana(cm) - BASE) / RAMAS));
const BASE = 125, RAMAS = 155;         // frutos por caña fuera de los ramilletes, y en ellos si están todos
temporada(1);
export const cosecha = (n) => E("8", n < 3 ? "87" : `89-${Math.min(9, Math.max(1, Math.round(partes[n - 2] * 10)))}`, `Cosecha ${n} de ${COSECHAS}`, "", { ...seis, v: 2.87, d: 1, turno: n, primo: 2 + .3 * n / COSECHAS });
