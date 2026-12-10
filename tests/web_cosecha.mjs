// Prueba: el calendario de cosecha de la web calcula igual que cosecha.py.
// node tests/web_cosecha.mjs entrada.json salida.json
import fs from "node:fs";
import * as H from "../web/cosecha.js";

const [src, out] = process.argv.slice(2);
const { sites, today, a, b, ysite, design, msite, off } = JSON.parse(fs.readFileSync(src, "utf8"));
const res = {
  series: ysite ? H.series(H.normalize(ysite), design) : null,
  status: sites.map((s) => H.status(H.normalize(s), today).kind),
  next: sites.map((s) => H.nextWindow(H.normalize(s))),
  merged: H.passDates(H.merge(a, b)),
  csv: ysite ? H.csv(H.normalize(ysite), design) : null,
  parcels: ysite ? H.parcelsCsv(H.normalize(ysite), design) : null,
  mseries: msite ? H.series(H.normalize(msite), null) : null,
  mparcels: msite ? H.parcelsCsv(H.normalize(msite), null) : null,
  trats: H.parseTrats("T0 Testigo\nT1 - Urea 2%; T2: Urea 4%\nT1 repetido"),
};
if (off) {
  H.setOff(H.normalize(off));
  res.offnext = sites.map((s) => H.nextWindow(H.normalize(s)));
  res.offstatus = sites.map((s) => H.status(H.normalize(s), today).text);
  H.setOff(null);
}
fs.writeFileSync(out, JSON.stringify(res));
