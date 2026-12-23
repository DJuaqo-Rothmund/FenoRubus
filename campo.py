"""Diseño «Campo»: los datos de un ensayo por parcela, semana y capa (sin interfaz).

El mapa (ui/campo_ui.py) y la matriz (ui/campo_matriz.py) miran lo mismo: un `Trial` con cada
parcela del diseño (código, repetición) unida a su registro del ensayo, y sus valores por semana en
cinco capas: fenología (BBCH), cosecha (kg), Brix, sanidad (hallazgos) y fotos; y cualquier otro
dato de Registros rápidos. Nada se guarda aparte: la fenología va al muestreo, los datos a
Mediciones y los kilos también al Calendario de cosecha.
"""
from __future__ import annotations

import datetime as _dt
import math

import phenology as ph
import quick as Q
import trial_design as T

BRIX = "Grados Brix (°Bx)"
FINDING = "Hallazgo"                       # planilla de Mediciones con lo visto en la parcela
FINDINGS = ("Botrytis", "Arañita", "Maleza", "Caña quebrada", "Falla de riego", "Otro")
LENSES = {
    "feno": {"name": "Fenología", "sub": "BBCH de la semana", "color": "#FFB547"},
    "kg": {"name": "Cosecha", "sub": "kilos por parcela", "color": "#FF7E9A"},
    "brix": {"name": "Brix", "sub": "grados Brix, promedio", "color": "#8FDDB4"},
    "san": {"name": "Sanidad", "sub": "hallazgos de la semana", "color": "#D6A5FF"},
    "fotos": {"name": "Fotos", "sub": "fotos de la semana", "color": "#9CC9E8"},
}
DARK = (27, 37, 44)

# ------------------------------------------------------------------ zoom semántico
LEVELS = ("Predio", "Sector", "Ensayo", "Parcela")
LEVEL_AT = (.42, 1.7, 8.0)                 # dp por metro donde empieza cada escala


def level_of(dp_per_m: float) -> int:
    return sum(1 for k in LEVEL_AT if dp_per_m >= k)


# ------------------------------------------------------------------ el recorrido
def walk(design: dict) -> list[tuple]:
    """Las parcelas en el orden en que se caminan: una hilera de ida y la siguiente de vuelta."""
    d = T.normalize(design)
    if T.is_sectors(d):
        return list(dict.fromkeys((b["code"], b["rep"]) for b in d["blocks"]))
    out = []
    for i, row in enumerate(d["rows"]):
        keys = [(it["code"], it["rep"]) for it in row["items"] if it["t"] == "plot"]
        out += keys[::-1] if i % 2 else keys
    return list(dict.fromkeys(out))


class Trial:
    """Un ensayo con su diseño: valores por parcela, capa y semana (de una temporada)."""

    def __init__(self, ws: dict, design: dict, db, site: dict | None = None, today: _dt.date | None = None):
        import design_trial as DT
        self.ws, self.db, self.site = ws, db, site
        self.d = T.normalize(design)
        self.uid, self.name = self.d["uid"], ws.get("name") or self.d["name"]
        self.today = today or _dt.date.today()
        names = db.treatment_names() if db.is_trial else {}
        try:
            self.map = DT.parcel_map(self.d, ws.get("code", ""), db.list_varieties(), names)
        except Exception as exc:  # noqa: BLE001 - un diseño raro no debe cerrar la pantalla
            print("campo: enlace del diseño:", exc)
            self.map = {}
        self.walk = walk(self.d)
        used = {k[0] for k in self.walk}
        self.treats = [t for t in self.d["treatments"] if t["code"] in used]
        self.reps = sorted({k[1] for k in self.walk})
        self.reload()

    # ------------------------------------------------------------ lectura
    def reload(self) -> None:
        db = self.db
        self.week = db.week_for_date(self.today)
        season = self.week["season"]
        rows = db.query(
            "SELECT o.variety_id v, o.week_id w, o.bbch_code c, "
            "(SELECT COUNT(*) FROM photos p WHERE p.observation_id=o.id) n "
            "FROM observations o JOIN sampling_weeks s ON s.id=o.week_id WHERE s.season=?", (season,))
        self.feno = {(r["v"], r["w"]): r["c"] for r in rows if r["c"] is not None}
        self.fotos = {(r["v"], r["w"]): r["n"] for r in rows if r["n"]}
        self.meds = {}
        for lab in (Q.HARVEST, BRIX, FINDING):
            self.meds[lab] = self._entries(lab, season)
        self.kg = self._harvest(season)
        self.only_photos = bool(db.images_only)
        self.sampled = {v["id"] for v in db.pheno_units()}
        ids = {w for m in (self.feno, self.fotos, self.kg, *self.meds.values()) for _v, w in m}
        ids.add(self.week["id"])
        allw = [w for w in db.list_weeks(season) if w["start_date"] <= self.week["start_date"] or w["id"] in ids]
        first = min((i for i, w in enumerate(allw) if w["id"] in ids), default=len(allw) - 1)
        self.weeks = [w for w in allw[first:] if w["start_date"] <= self.week["start_date"]] or [self.week]

    def _entries(self, lab: str, season: int) -> dict:
        m = Q.sheet(self.db, lab, create=False)
        out: dict = {}
        for e in self.db.list_entries(m["id"], season=season) if m else ():
            v = (e.get("data") or {}).get(lab)
            if v not in (None, ""):
                out.setdefault((e["variety_id"], e["week_id"]), []).append(v)
        return out

    def _harvest(self, season: int) -> dict:
        """Kilos por parcela y semana. Lo anotado en el Calendario de cosecha por parcela manda
        (Registros rápidos también guarda ahí); si no hay, lo de Mediciones."""
        out = {k: round(sum(x for x in v if isinstance(x, (int, float))), 3)
               for k, v in self.meds[Q.HARVEST].items()}
        cal: dict = {}
        for p in (self.site or {}).get("passes", []):
            if p.get("deleted") or p.get("maybe") or p.get("level") != "parcela":
                continue
            wk = self.db.week_for_date(_dt.date.fromisoformat(p["date"]))
            if wk["season"] != season:
                continue
            for k, kg in (p.get("kg_by") or {}).items():
                code, _s, rep = str(k).rpartition("|")
                vid = self.map.get((code, int(rep))) if rep.isdigit() else None
                if vid is not None and kg is not None:
                    cal[(vid, wk["id"])] = round(cal.get((vid, wk["id"]), 0) + float(kg), 3)
        out.update(cal)
        return out

    # ------------------------------------------------------------ valores
    def value(self, lens: str, key: tuple, week_id: int | None = None):
        """El valor de una parcela en una capa: None = sin dato (0 en sanidad y fotos)."""
        vid = self.map.get(key)
        k = (vid, week_id or self.week["id"])
        if vid is None:
            return None
        if lens == "feno":
            return self.feno.get(k)
        if lens == "kg":
            return self.kg.get(k)
        if lens == "brix":
            xs = [x for x in self.meds[BRIX].get(k, []) if isinstance(x, (int, float))]
            return round(sum(xs) / len(xs), 1) if xs else None
        if lens == "san":
            return len(self.meds[FINDING].get(k, []))
        return self.fotos.get(k, 0)

    def findings(self, key: tuple, week_id: int | None = None) -> list:
        return self.meds[FINDING].get((self.map.get(key), week_id or self.week["id"]), [])

    def number(self, lens: str, v):
        """El valor como número para pintar y promediar (el BBCH, en la escala continua)."""
        return ph.bbch_value(v) if lens == "feno" and v is not None else v

    def all_values(self, lens: str, week_id: int | None = None) -> list[float]:
        xs = (self.number(lens, self.value(lens, k, week_id)) for k in self.walk)
        return [x for x in xs if x is not None]

    def bounds(self, lens: str) -> tuple[float, float]:
        """Mínimo y máximo de la temporada: así el color significa lo mismo todas las semanas."""
        if lens == "san":
            return 0, 2
        xs = [x for w in self.weeks for x in self.all_values(lens, w["id"])]
        if not xs:
            return 0, 1
        lo, hi = min(xs), max(xs)
        if lens in ("kg", "fotos"):
            lo = 0
        else:
            lo -= max(1.0, (hi - lo) * .25)      # el más bajo también se distingue del fondo
        return lo, hi if hi > lo else lo + 1

    def mean(self, lens: str, code: str, week_id: int | None = None) -> float | None:
        xs = [self.number(lens, self.value(lens, k, week_id)) for k in self.walk if k[0] == code]
        xs = [x for x in xs if x is not None]
        return sum(xs) / len(xs) if xs else None

    def series(self, lens: str, code: str) -> list[tuple[int, float]]:
        """[(posición de la semana, promedio)] de un tratamiento (solo semanas con datos)."""
        out = []
        for i, w in enumerate(self.weeks):
            v = self.mean(lens, code, w["id"])
            if v is not None and (lens not in ("san", "fotos") or self.all_values(lens, w["id"])):
                out.append((i, v))
        return out

    def history(self, lens: str, key: tuple) -> list[tuple[int, float]]:
        out = []
        for i, w in enumerate(self.weeks):
            v = self.number(lens, self.value(lens, key, w["id"]))
            if v is not None:
                out.append((i, v))
        return out

    def total(self, lens: str, week_id: int | None = None) -> str:
        """El número grande de la capa: 11/33, 24,5 kg, 10,8°…"""
        xs = self.all_values(lens, week_id)
        if lens == "feno":
            need = [k for k in self.walk if self.needs(k)]
            return f"{sum(1 for k in need if self.value('feno', k, week_id) is not None)}/{len(need)}"
        if lens == "kg":
            return f"{sum(xs):.1f} kg".replace(".", ",") if xs else "–"
        if lens == "brix":
            return f"{sum(xs) / len(xs):.1f}°".replace(".", ",") if xs else "–"
        return str(int(sum(xs)))

    # ------------------------------------------------------------ avance de la semana
    def needs(self, key: tuple) -> bool:
        """Se muestrea esta parcela (Ajustes puede limitar la fenología a algunas)."""
        return self.map.get(key) in self.sampled

    def done(self, key: tuple, week_id: int | None = None) -> bool:
        if self.only_photos:
            return bool(self.value("fotos", key, week_id))
        return self.value("feno", key, week_id) is not None

    def progress(self) -> tuple[int, int]:
        need = [k for k in self.walk if self.needs(k)]
        return sum(1 for k in need if self.done(k)), len(need)

    def next_pending(self, after: tuple | None = None) -> tuple | None:
        """La parcela que sigue en el recorrido (después de `after`, dando la vuelta)."""
        i = self.walk.index(after) + 1 if after in self.walk else 0
        for k in self.walk[i:] + self.walk[:i]:
            if k != after and self.needs(k) and not self.done(k):
                return k
        return None

    # ------------------------------------------------------------ nombres
    def label(self, key: tuple) -> str:
        return f"{key[0]} {self.rep(key[1])}" if len(self.reps) > 1 else key[0]

    def rep(self, i: int) -> str:
        return f"R{i + 1}"

    def treat_name(self, code: str) -> str:
        return (T.treatment(self.d, code) or {}).get("name") or code

    def row_name(self, key: tuple) -> str:
        for row in self.d["rows"]:
            if any(it["t"] == "plot" and (it["code"], it["rep"]) == key for it in row["items"]):
                return row["name"]
        return ""

    # ------------------------------------------------------------ guardar
    def save_bbch(self, key: tuple, code: int) -> dict:
        """Estado BBCH de la semana (el mismo registro del muestreo). Devuelve cómo deshacerlo."""
        o = self.db.get_or_create_observation(self.map[key], self.week["id"])
        self.db.update_observation(o["id"], bbch_code=code, bbch_label=ph.bbch_label(code, self.db.bbch_names()),
                                   observed_at=self.today.isoformat())
        self.feno[(self.map[key], self.week["id"])] = code
        return {"kind": "feno", "key": key, "obs": o["id"], "code": o.get("bbch_code"), "label": o.get("bbch_label")}

    def save_value(self, key: tuple, lens: str, value) -> dict:
        """Kilos, Brix o hallazgo: queda en Mediciones con la fecha de hoy."""
        lab = {"kg": Q.HARVEST, "brix": BRIX, "san": FINDING}[lens]
        eid = Q.save(self.db, self.map[key], lab, value, self.today)
        undo = {"kind": "entry", "key": key, "id": eid, "lens": lens, "value": value}
        if lens == "kg" and self.site is not None:
            undo["calendar"] = Q.harvest_into_calendar(self.site, key[0], key[1], self.today, value)
        self.reload()
        return undo

    def undo(self, u: dict) -> None:
        if u["kind"] == "feno":
            self.db.update_observation(u["obs"], bbch_code=u["code"], bbch_label=u["label"])
        else:
            self.db.delete_entry(u["id"])
            if u.get("calendar"):
                Q.harvest_into_calendar(self.site, u["key"][0], u["key"][1], self.today, -u["value"])
        self.reload()


def fmt(lens: str, v) -> str:
    if v is None:
        return ""
    if lens == "feno":
        return ph.code_str(v)
    if lens in ("kg", "brix"):
        return f"{v:.{2 if lens == 'kg' else 1}f}".replace(".", ",")
    return str(int(v))


# ------------------------------------------------------------------ colores
def _rgb(h: str) -> tuple:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def luminance(rgb) -> float:
    f = [(x / 255) / 12.92 if x / 255 <= .03928 else ((x / 255 + .055) / 1.055) ** 2.4 for x in rgb]
    return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]


def ink_on(rgb) -> str:
    """Texto claro u oscuro, el que más contrasta sobre ese color."""
    y = luminance(rgb)
    return "#F2F5F6" if 1.05 / (y + .05) > (y + .05) / .056 else "#10120F"


def shade(color: str, v: float, lo: float, hi: float, base=DARK) -> tuple[str, str]:
    """(fondo, texto) de un valor: del fondo oscuro al color de la capa."""
    k = max(0.0, min(1.0, (v - lo) / ((hi - lo) or 1)))
    c = tuple(round(a + (b - a) * k) for a, b in zip(base, _rgb(color)))
    return "#%02X%02X%02X" % c, ink_on(c)


# ------------------------------------------------------------------ geometría
def center(poly) -> tuple[float, float]:
    return sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)


def inside(poly, x: float, y: float) -> bool:
    c, j = False, len(poly) - 1
    for i, (xi, yi) in enumerate(poly):
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


def poly_distance(poly, x: float, y: float) -> float:
    """Metros del punto al borde de la parcela (0 si está dentro)."""
    if inside(poly, x, y):
        return 0.0
    best = 1e18
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / ((dx * dx + dy * dy) or 1)))
        best = min(best, math.hypot(x - ax - t * dx, y - ay - t * dy))
    return best


def nearest_row(rows, x: float, y: float, max_m: float) -> dict | None:
    """La hilera real más cercana a un punto (a menos de max_m metros)."""
    best, bd = None, max_m
    for r in rows:
        dx, dy = r["x1"] - r["x0"], r["y1"] - r["y0"]
        t = ((x - r["x0"]) * dx + (y - r["y0"]) * dy) / ((dx * dx + dy * dy) or 1)
        if -.01 <= t <= 1.01:
            q = math.hypot(x - r["x0"] - t * dx, y - r["y0"] - t * dy)
            if q < bd:
                best, bd = r, q
    return best


def find_rows(rows, sectors, text: str) -> list[dict]:
    """Buscador del predio: «521» → sus hileras (por tramo) y los sectores con ese número."""
    n = "".join(ch for ch in str(text) if ch.isdigit())
    if not n:
        return []
    out = [{"kind": "sector", "sid": s["id"], "title": f"Sector {s['sector']}, equipo {s['equipo']}",
            "sub": " y ".join(s.get("variedades") or [])} for s in sectors if str(s["sector"]) == n]
    for r in rows:
        if str(r["n"]) == n:
            L = math.hypot(r["x1"] - r["x0"], r["y1"] - r["y0"])
            out.append({"kind": "row", "row": r, "title": f"Hilera {r['n']}",
                        "sub": f"Sector {r['s']}, equipo {r['e']}, {L:.0f} m" + (f", tramo {r['ns']}" if r.get("ns") else "")})
    return out
