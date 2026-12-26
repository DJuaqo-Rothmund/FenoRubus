// Nombres y explicaciones de cada parte (lo que se lee al tocarla).
export const PARTES = {
  floricana: ["Floricaña", "Caña de segundo año, ya leñosa. Saca laterales, florece, da fruto y después se seca: se poda a ras de suelo tras la cosecha."],
  primocana: ["Primocaña", "Caña de este año, verde y en crecimiento. El próximo año será floricaña. Al ralear se dejan las más vigorosas y mejor ubicadas."],
  lateral: ["Lateral frutal", "Brote que nace de una yema de la floricaña. Lleva hojas y, en la punta, las flores y los frutos."],
  hoja: ["Hoja compuesta", "Tiene 3 o 5 folíolos de borde aserrado. La cara de abajo es blanquecina."],
  flor: ["Flor", "5 sépalos, 5 pétalos blancos, muchos estambres y muchos pistilos. Las abejas mejoran su cuaja."],
  boton: ["Botón floral", "La flor aún cerrada, protegida por los sépalos."],
  receptaculo: ["Receptáculo y cáliz", "Lo que queda en la planta cuando el fruto maduro se desprende."],
  fruto: ["Fruto", "Un conjunto de drupéolas. Cuando madura se desprende solo con un tirón suave y queda hueco."],
  corona: ["Corona", "La base de la planta, donde nacen las cañas nuevas y las raíces."],
  raiz: ["Raíz", "Es superficial y fibrosa: la mayoría se concentra en el camellón. También puede dar brotes nuevos."],
  mulch: ["Mulch", "Plástico que cubre el camellón: frena malezas, guarda humedad y entibia la tierra."],
  suelo: ["Camellón", "40 cm de alto por 80 cm de base. Da profundidad y buen drenaje a las raíces."],
};
export const madurez = (m) => (m < .22 ? "verde" : m < .5 ? "pálido" : m < .74 ? "pintón" : m < .9 ? "maduro" : "sobremaduro");
