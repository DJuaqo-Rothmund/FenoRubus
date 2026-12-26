// Nombres y explicaciones de cada parte (lo que se lee al tocarla).
export const PARTES = {
  floricana: ["Floricaña", "Caña de segundo año, ya leñosa. Saca laterales, florece, da fruto y después se seca: se poda a ras de suelo tras la cosecha."],
  primocana: ["Primocaña", "Caña de este año: verde, erecta y solo vegetativa, sin flores ni fruta. No se amarra con las floricañas. El próximo año será floricaña. Al ralear se dejan las más vigorosas y mejor ubicadas."],
  lateral: ["Lateral frutal", "Brote que nace de una yema de la floricaña. En cada nudo lleva una hoja y, de su axila, un ramillete; en la punta los nudos se acortan y los frutos van apretados. Madura primero el terminal."],
  ramillete: ["Ramillete", "Eje que nace en la axila de una hoja del lateral. Lleva 2 o 3 frutos: el del extremo va adelantado y los otros maduran después."],
  hoja: ["Hoja compuesta", "Tiene 3 o 5 folíolos de borde aserrado. La cara de abajo es blanquecina."],
  flor: ["Flor", "5 sépalos, 5 pétalos blancos, muchos estambres y muchos pistilos. Las abejas mejoran su cuaja."],
  boton: ["Botón floral", "La flor aún cerrada, protegida por los sépalos."],
  receptaculo: ["Receptáculo y cáliz", "Lo que queda en la planta al sacar el fruto. Es blanco en el fruto inmaduro y se pone amarillo, casi naranjo, en el sobremaduro."],
  fruto: ["Fruto", "Un conjunto de drupéolas. Cuando madura se desprende solo con un tirón suave y queda hueco."],
  corona: ["Corona", "La base leñosa de la planta. De aquí nacen las floricañas, las raíces y una que otra primocaña; las demás brotan de la raíz, más lejos. Los tocones son cañas podadas en años anteriores."],
  raiz: ["Raíz", "Es superficial y fibrosa: la mayoría se concentra en el camellón. También puede dar brotes nuevos."],
  mulch: ["Mulch", "Plástico que cubre el camellón: frena malezas, guarda humedad y entibia la tierra."],
  suelo: ["Camellón", "40 cm de alto por 80 cm de base. Da profundidad y buen drenaje a las raíces."],
};
export const madurez = (m) => (m < .3 ? "verde" : m < .56 ? "crema" : m < .74 ? "pintón" : m < .92 ? "maduro" : "sobremaduro");
