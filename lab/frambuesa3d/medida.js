// Patrón de nudos de la floricaña: [altura (m), [largo del lateral (m), "P" con fruta | "V" solo hojas | "" yema dormida], ...]
// Este es un patrón genérico, porque el repositorio es público. La página privada usa en su lugar
// un medida.js con una caña medida en terreno (mismo formato, MEDIDA = true).
export const MEDIDA = false;
export const CANA = (() => {
  const out = [], total = 2.2; let s = .05, i = 0;
  while (s < total) {
    const f = s / total, largo = .62 * Math.exp(-(((f - .5) / .27) ** 2)), yemas = [];
    if (f < .2) yemas.push([0, ""]); else yemas.push([i % 6 === 5 ? .04 : Math.max(.08, largo), i % 6 === 5 ? "V" : "P"]);
    if (i > 3 && f < .97) yemas.push(i % 3 === 0 ? [Math.max(.08, largo * .8), "P"] : i % 3 === 1 ? [.03, "V"] : [0, ""]);
    out.push([s, ...yemas]); s += .035 + .035 * Math.min(1, f * 5) * (f < .7 ? 1 : 0) + .07 * Math.exp(-(((f - .46) / .1) ** 2)); i++;
  }
  out.push([total]); return out;
})();

// Datos del campo: plantas por hectárea, t/ha con 6 y con 10 floricañas por metro, primera cosecha (año, mes desde 0, día) y días entre cosechas.
export const CAMPO = { plantasHa: 4500, toneladas: [14, 18], inicio: [2026, 11, 15], cada: 3 };
