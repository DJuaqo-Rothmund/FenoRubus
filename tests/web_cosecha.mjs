// Prueba: el calendario de cosecha de la web calcula igual que cosecha.py.
// node tests/web_cosecha.mjs entrada.json salida.json
import fs from "node:fs";
import * as H from "../web/cosecha.js";

const [src, out] = process.argv.slice(2);
const { sites, today, a, b, ysite, design } = JSON.parse(fs.readFileSync(src, "utf8"));
const res = {
  series: ysite ? H.series(H.normalize(ysite), design) : null,
  status: sites.map((s) => H.status(H.normalize(s), today).kind),
  next: sites.map((s) => H.nextWindow(H.normalize(s))),
  merged: H.passDates(H.merge(a, b)),
};
fs.writeFileSync(out, JSON.stringify(res));
