// Qué cultivo se muestra: lo dice la página (globalThis.CULTIVO) o la dirección (?c=frutilla).
export const CULTIVO = globalThis.CULTIVO || new URLSearchParams(globalThis.location?.search || "").get("c") || "frambuesa";
