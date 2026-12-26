// Lo propio de la frambuesa: planta, estadios, textos, marcos de plantación y qué mirar de cerca.
import { MACROS, ESTADIOS, estadio } from "./estadios.js";
import { Planta, TIRON } from "./planta.js";
import { PARTES, madurez } from "./datos.js";
import { armar } from "./lupa.js";
import { sitios } from "./hilera.js";
import { enS } from "./formas.js";

export default {
  id: "frambuesa", Planta, TIRON, MACROS, ESTADIOS, estadio, PARTES, madurez, armar, sitios,
  conduccion: true, cosechas: true, fija: false, largo0: 2.9, plastico: "malla",
  capas: [["Floricañas", ["floricana"]], ["Primocañas", ["primocana"]], ["Hojas", ["hoja"]], ["Flores", ["flor"]], ["Frutos", ["fruto"]]],
  distancias: [[0, "Una planta"], [.7, "70 cm"], [.5, "50 cm"], [.35, "35 cm"]], cuantas: (d) => Math.round(2.8 / d) + 1, maximo: (d) => Math.floor(3.55 / d) + 1,
  densidad: (d) => `${(1 / d).toLocaleString("es-CL", { maximumFractionDigits: 1 })} plantas por metro de hilera.`,
  tallo: (t) => (["lateral", "ramillete"].includes(t) ? "primocana" : t), esTallo: (t) => t === "floricana" || t === "primocana",
  doblar: (o) => ({ floricana: o.atada ? .05 : .32, primocana: .42, lateral: .6 }[o.tipo] ?? 1.1),
  corte: (o) => (o.tipo === "floricana" ? "En la cara del corte se ve la madera (xilema) alrededor de la médula clara." : "En la cara del corte se ven los haces vasculares alrededor de una médula grande."),
  camara: (k) => ({ d: Math.max(5.8, 2.9 / k + 2.6), y: k < .75 ? 1.28 : 1.12, a: .55, b: .17, min: .12, max: 11, crece: k < .75 ? .55 : .7 }), sol: [2.1, 2.3, 1.9], raices: { y: .5, d: 2.6 },
  // «Ver de cerca»: {o, f, d, b} = órgano, fracción de su largo, distancia y altura de la cámara; sola: tipo que se oculta
  sola: (m) => (m === "3" ? ["floricana", " Oculté las floricañas para verla sola."] : null),
  foco(etapa, todos, V) {
    const m = etapa.macro, fin = (o) => o.obj.localToWorld(o.m ? o.m[o.m.length - 1].p.clone() : V()), fuera = (o) => { const p = fin(o); return Math.hypot(p.x, p.z); };
    if (["3", "9", "p"].includes(m)) return { o: todos.find((k) => k.tipo === "primocana" && k.padre), f: .5, d: .45 + etapa.primo * (m === "9" ? .6 : 1.15), b: m === "3" ? .12 : -.02 };
    const con = todos.filter((k) => k.nota && k.padre && k.nota.t === "P" && k.nota.largo > .3);
    if (m === "0") { const o = con.sort((x, y) => Math.abs(x.nota.n - 14) - Math.abs(y.nota.n - 14))[0]; return { o: o || todos.find((k) => k.nudos), f: o ? 1 : .57, d: .34, b: .12 }; }
    return { o: con.sort((x, y) => fuera(y) - fuera(x))[0], f: 1, d: m === "5" ? .34 : .46, b: -.02 };      // el lateral que más sale: su punta queda despejada
  },
};
