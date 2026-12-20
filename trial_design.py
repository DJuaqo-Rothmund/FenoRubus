"""
trial_design.py
===============
Diseño de ensayos: hileras con sus tramos (parcelas de cada tratamiento y repetición, libres,
vacíos, chicotes y drenajes) y el plano «Mapeo en metros» (como los de La Esperanza y El
Amanecer). Puro Python: lo usan la app (PNG y PDF) y la web (SVG, con Pyodide).

Diseño (JSON):
    {"uid", "name", "place", "spacing": 0.35 (m entre hoyos), "color_by": "trat" | "rep",
     "treatments": [{"code", "name", "color"}],
     "reps": [{"name", "style": "solid" | "dashed" | "dotted", "color"}],
     "rows": [{"name", "items": [tramo…]}], "notes": "", "updated": ""}

Tramos de una hilera, desde la cabecera:
    {"t": "plot", "code": "B11", "rep": 0, "holes": 46, "plants": 46}   parcela (plants = contadas)
    {"t": "gap", "kind": "vacio" | "libre" | "sinplanta" | "borde" | "chicote", "holes": 2}
        fuera del estudio: «sinplanta» = hoyos sin planta (espacio en blanco); «borde» = plantas
        que no son de ningún tratamiento (bordes)

En «polines» (unit) los largos se anotan en polines: holes = polines × per_polin (13).

Orientación: "head" = hacia dónde queda la cabecera (N, S, E, O). Las hileras se numeran de oeste
a este (o de sur a norte si la cabecera está al este u oeste), en el orden de la lista. En el dibujo
quedan donde corresponde según la brújula: con el norte arriba la Hilera 1 va a la izquierda; con
el sur arriba, a la derecha. "flip" = verlo entrando por el pie: el plano gira 180° (la cabecera
abajo y las hileras al revés), con los textos derechos.
Ubicación: "place" (predio), "sector" y "riego" (equipo de riego).
    {"t": "drain", "m": 2.0, "small": false}                            drenaje (en metros)

Una parcela cortada por un drenaje o un chicote se dibuja como UN solo cuadro con «46 + 98».
"""
from __future__ import annotations

import datetime as _dt
import json
import uuid

PALETTE = ["#2E9E7A", "#C0563B", "#D08A2E", "#5B6FB8", "#C0457A", "#6E9A3A", "#4E7894", "#8A5BB0",
           "#B5893A", "#3A8F9E", "#A34E4E", "#5C8A5C"]
REP_COLORS = ["#2E9E7A", "#C0563B", "#5B5FC7", "#D08A2E", "#C0457A", "#3A8F9E"]
REP_STYLES = ["solid", "dashed", "dotted"]
REP_NAMES = ["Rep. I", "Rep. II", "Rep. III", "Rep. IV", "Rep. V", "Rep. VI"]
GAP_NAMES = {"vacio": "Vacío", "libre": "Libre", "sinplanta": "Sin planta", "borde": "Borde", "chicote": "Chicote"}
BORDE, BORDE_LINE = "#E6E9DF", "#8E9A82"     # plantas que no son del estudio
TERMS = {"trat": ("Tratamiento", "Tratamientos"), "var": ("Variedad", "Variedades")}
UNITS = ("plantas", "polines")
HEADS = {"N": "Norte", "S": "Sur", "E": "Este", "O": "Oeste"}
OPPOSITE = {"N": "S", "S": "N", "E": "O", "O": "E"}
PER_POLIN = 13          # plantas entre dos polines (aprox.)
INK, MUTED, GAP_FILL, GAP_LINE = "#2B2E27", "#5C6156", "#F1EEE6", "#B5AFA2"
DRAIN_FILL, DRAIN_LINE = "#B6D5F2", "#4F86C6"


# ------------------------------------------------------------------ modelo
_last_ts = [""]


def now() -> str:
    """Hora de la última edición, en UTC como la web (con la hora local de Chile los cambios de la
    app parecían 3 horas más viejos y la web siempre ganaba); siempre avanza (dos guardados en el
    mismo milisegundo no quedan iguales: si no, la sincronización no sabría cuál es el más reciente)."""
    t = _dt.datetime.now(_dt.timezone.utc).replace(tzinfo=None)
    ts = t.isoformat(timespec="milliseconds")
    while ts <= _last_ts[0]:
        t += _dt.timedelta(milliseconds=1)
        ts = t.isoformat(timespec="milliseconds")
    _last_ts[0] = ts
    return ts


def new_design(name: str = "Ensayo nuevo", place: str = "", spacing: float = 0.35, rows: int = 2) -> dict:
    return normalize({"uid": uuid.uuid4().hex[:12], "name": name, "place": place, "spacing": spacing,
                      "rows": [{"name": f"Hilera {i + 1}", "items": []} for i in range(rows)]})


def normalize(d: dict) -> dict:
    """Completa lo que falte (diseños viejos o armados a mano)."""
    d = dict(d or {})
    d.setdefault("uid", uuid.uuid4().hex[:12])
    d.setdefault("name", "Ensayo")
    d.setdefault("place", "")
    d["sector"] = str(d.get("sector") or "").strip()          # sector del predio
    d["riego"] = str(d.get("riego") or "").strip()            # equipo de riego
    d["spacing"] = float(d.get("spacing") or 0.35)
    d["color_by"] = d.get("color_by") if d.get("color_by") in ("trat", "rep") else "trat"
    d.setdefault("notes", "")
    d["term"] = d.get("term") if d.get("term") in TERMS else "trat"      # variedades o tratamientos
    d["unit"] = d.get("unit") if d.get("unit") in UNITS else "plantas"   # se anota en plantas o polines
    d["per_polin"] = max(1, int(d.get("per_polin") or PER_POLIN))
    d["head"] = d.get("head") if d.get("head") in HEADS else ""         # hacia dónde está la cabecera
    d["flip"] = bool(d.get("flip"))                                      # verlo entrando por el pie
    d["row_gap"] = float(d.get("row_gap") or ROW_GAP)                    # metros entre hileras (en el mapa)
    g = d.get("geo")
    d["geo"] = ({"lat": float(g["lat"]), "lon": float(g["lon"]), "bearing": float(g.get("bearing", 0)) % 360,
                 "side": -1 if g.get("side", 1) in (-1, "-1") else 1,
                 **({"k": min(2.0, max(.5, float(g["k"])))} if g.get("k") not in (None, "", 1, 1.0) else {})}
                if isinstance(g, dict) and g.get("lat") is not None and g.get("lon") is not None else None)
    trs = []
    for i, t in enumerate(d.get("treatments") or []):
        t = dict(t)
        t["code"] = str(t.get("code") or "").strip() or f"T{i + 1}"
        t.setdefault("name", "")
        t["color"] = t.get("color") or PALETTE[i % len(PALETTE)]
        trs.append(t)
    d["treatments"] = trs
    reps = []
    for i, r in enumerate(d.get("reps") or [{}]):
        r = dict(r)
        r.setdefault("name", REP_NAMES[i] if i < len(REP_NAMES) else f"Rep. {i + 1}")
        r["style"] = r.get("style") if r.get("style") in REP_STYLES else REP_STYLES[i % 3]
        r["color"] = r.get("color") or REP_COLORS[i % len(REP_COLORS)]
        reps.append(r)
    d["reps"] = reps
    rows = []
    for i, row in enumerate(d.get("rows") or []):
        row = dict(row)
        row.setdefault("name", f"Hilera {i + 1}")
        # sector y equipo de riego de ESTA hilera (si el ensayo cruza sectores); vacío = los del ensayo
        row["sector"] = str(row.get("sector") or "").strip()
        row["riego"] = str(row.get("riego") or "").strip()
        items = []
        for it in row.get("items") or []:
            it = dict(it)
            t = it.get("t")
            if t == "plot":
                it["holes"] = max(0, int(it.get("holes") or 0))
                it["plants"] = max(0, int(it["plants"] if it.get("plants") not in (None, "") else it["holes"]))
                it["rep"] = max(0, int(it.get("rep") or 0))
                it["code"] = str(it.get("code") or "")
            elif t == "gap":
                it["kind"] = it.get("kind") if it.get("kind") in GAP_NAMES else "vacio"
                it["holes"] = max(0, int(it.get("holes") or 0))
            elif t == "drain":
                it["m"] = max(0.0, float(it.get("m") or 0))
                it["small"] = bool(it.get("small"))
            else:
                continue
            items.append(it)
        row["items"] = items
        rows.append(row)
    d["rows"] = rows
    # Diseño por sectores: cada parcela es un sector completo (sector × equipo de riego)
    d["layout"] = "sectores" if d.get("layout") == "sectores" else "hileras"
    d["density"] = float(d.get("density") or DENSITY)          # plantas por hectárea
    blocks = []
    for b in d.get("blocks") or []:
        b = dict(b)
        if not b.get("sid"):
            continue
        b["sid"] = str(b["sid"])
        b["code"] = str(b.get("code") or "")
        b["rep"] = max(0, int(b.get("rep") or 0))
        b["ha"] = max(0.0, float(b.get("ha") or 0))
        b["name"] = str(b.get("name") or b["sid"])
        b["plants"] = int(b["plants"]) if b.get("plants") not in (None, "") else round(b["ha"] * d["density"])
        blocks.append(b)
    d["blocks"] = blocks
    _infer_reps(d)
    return d


DENSITY = 4666          # plantas por hectárea (para el rendimiento de un diseño por sectores)


def is_sectors(d: dict) -> bool:
    return (d or {}).get("layout") == "sectores"


def sector_where(sid: str) -> tuple:
    """«E4-S2» → (equipo 4, sector 2)."""
    import re
    m = re.match(r"E(\d+)-S(\d+)", str(sid or ""))
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)


def set_block(d: dict, sector: dict, code: str, rep: int) -> None:
    """Pone un sector completo del predio (de su mapa: {id, nombre, ha}) como parcela de un
    tratamiento y repetición (o lo cambia si ya estaba)."""
    d["blocks"] = [b for b in d.get("blocks") or [] if b.get("sid") != sector["id"]]
    d["blocks"].append({"sid": sector["id"], "name": sector.get("nombre") or sector["id"],
                        "ha": float(sector.get("ha") or 0), "code": code, "rep": int(rep)})
    order = {sid: i for i, sid in enumerate(sorted((b["sid"] for b in d["blocks"]), key=lambda x: tuple(v or 0 for v in sector_where(x))))}
    d["blocks"].sort(key=lambda b: order[b["sid"]])


def remove_block(d: dict, sid: str) -> None:
    d["blocks"] = [b for b in d.get("blocks") or [] if b.get("sid") != sid]


def rename_code(d: dict, old: str, new: str) -> bool:
    """Cambia el código de un tratamiento en todo el diseño (parcelas y enlace con el ensayo)."""
    t = treatment(d, old)
    if t is None or treatment(d, new) is not None:
        return False
    t["code"] = new
    for row in d.get("rows", []):
        for it in row.get("items", []):
            if it.get("t") == "plot" and it.get("code") == old:
                it["code"] = new
    for b in d.get("blocks") or []:
        if b.get("code") == old:
            b["code"] = new
    if isinstance(d.get("ws_map"), dict) and old in d["ws_map"]:
        d["ws_map"][new] = d["ws_map"].pop(old)
    return True


# Cambios de código pedidos para diseños ya hechos: (nombre del diseño, código viejo, nuevo).
RENAMES = [("bloqueadores solares", "SS", "SC")]


def norm_name(t) -> str:
    import unicodedata
    return unicodedata.normalize("NFD", str(t or "")).encode("ascii", "ignore").decode().lower().strip()


def migrate_renames(st, renames=None, on_renamed=None) -> int:
    """Aplica los cambios de código de RENAMES. Se puede repetir: lo ya cambiado no se toca."""
    n = 0
    for d in st.all():
        for name, old, new in (renames or RENAMES):
            if norm_name(d.get("name")) == name and rename_code(d, old, new):
                st.save(d)
                n += 1
                if on_renamed:
                    try:
                        on_renamed(d, old, new)
                    except Exception as exc:  # noqa: BLE001
                        print("cambio de código (cosecha):", exc)
    return n


def _infer_reps(d: dict) -> None:
    """Ensayo de tratamientos sin repeticiones marcadas (todas las parcelas en la 1.ª) pero con
    cada tratamiento varias veces: la 1.ª vez que aparece es la Rep. I, la 2.ª la Rep. II… (por
    hilera, de la primera a la última, y dentro de la hilera desde la cabecera)."""
    if d["term"] != "trat":
        return
    plots = [it for row in d["rows"] for it in row["items"] if it["t"] == "plot"]
    if not plots or any(it["rep"] for it in plots):
        return
    seen: dict = {}
    for row in d["rows"]:
        for g in groups(row):
            k = seen[g["code"]] = seen.get(g["code"], -1) + 1
            for i in g["parts"]:
                row["items"][i]["rep"] = k
    n = max(seen.values(), default=0) + 1
    if n <= 1:
        return
    for i in range(len(d["reps"]), n):
        d["reps"].append({"name": REP_NAMES[i] if i < len(REP_NAMES) else f"Rep. {i + 1}",
                          "style": REP_STYLES[i % 3], "color": REP_COLORS[i % len(REP_COLORS)]})


def treatment(d: dict, code: str) -> dict | None:
    return next((t for t in d["treatments"] if t["code"] == code), None)


def add_treatment(d: dict, code: str, name: str = "") -> dict:
    t = treatment(d, code)
    if t is None:
        t = {"code": code, "name": name, "color": PALETTE[len(d["treatments"]) % len(PALETTE)]}
        d["treatments"].append(t)
    elif name:
        t["name"] = name
    return t


def term(d: dict, plural: bool = False) -> str:
    return TERMS[d.get("term", "trat")][1 if plural else 0]


def polines(holes: int, d: dict) -> str:
    """«3 polines» · «2,5 polines» (si se trabaja en polines)."""
    v = holes / d["per_polin"]
    t = fmt_m(round(v * 2) / 2 if abs(v * 2 - round(v * 2)) < .08 else round(v, 1))
    return f"{t} polín" if t == "1" else f"{t} polines"


def item_len(it: dict, spacing: float) -> float:
    return it["m"] if it["t"] == "drain" else it["holes"] * spacing


def row_length(row: dict, spacing: float) -> float:
    return sum(item_len(it, spacing) for it in row["items"])


def row_stats(row: dict, spacing: float) -> dict:
    plots = [it for it in row["items"] if it["t"] == "plot"]
    return {"m": round(row_length(row, spacing), 2), "plants": sum(p["plants"] for p in plots),
            "holes": sum(it.get("holes", 0) for it in row["items"]),
            "free": sum(it["holes"] for it in row["items"] if it["t"] == "gap" and it["kind"] == "libre"),
            "borde": sum(it["holes"] for it in row["items"] if it["t"] == "gap" and it["kind"] == "borde"),
            "empty": sum(it["holes"] for it in row["items"] if it["t"] == "gap" and it["kind"] == "sinplanta")}


def totals(d: dict) -> dict:
    """Plantas por tratamiento (y por repetición) en todo el ensayo."""
    out: dict[str, dict] = {}
    items = [it for row in d["rows"] for it in row["items"] if it["t"] == "plot"]
    items += d.get("blocks") or []                     # diseño por sectores: cada sector es una parcela
    for it in items:
        t = out.setdefault(it["code"], {"plants": 0, "reps": {}})
        t["plants"] += it["plants"]
        t["reps"][it["rep"]] = t["reps"].get(it["rep"], 0) + it["plants"]
    return out


def groups(row: dict) -> list[dict]:
    """Parcelas a dibujar: tramos seguidos de la misma parcela (mismo tratamiento y repetición)
    separados solo por drenajes o chicotes se juntan en una («46 + 98»)."""
    out, cur, between = [], None, []
    for i, it in enumerate(row["items"]):
        if it["t"] == "plot":
            if cur and cur["code"] == it["code"] and cur["rep"] == it["rep"] and between is not None \
                    and cur["note"] == it.get("note", ""):
                cur["parts"].append(i)
            else:
                cur = {"code": it["code"], "rep": it["rep"], "note": it.get("note", ""), "parts": [i]}
                out.append(cur)
            between = []
        elif it["t"] == "drain" or (it["t"] == "gap" and it["kind"] == "chicote"):
            if between is not None:
                between.append(i)
        else:
            between = None
            cur = None
    return out


def positions(row: dict, spacing: float) -> list[tuple[float, float]]:
    """(inicio, fin) en metros desde la cabecera de cada tramo."""
    out, y = [], 0.0
    for it in row["items"]:
        n = item_len(it, spacing)
        out.append((y, y + n))
        y += n
    return out


def mark_positions(d: dict) -> dict[str, list[list[float]]]:
    """Metros desde la cabecera hasta donde EMPIEZA cada chicote y drenaje, por hilera (como se
    mide en terreno)."""
    out = {"chicote": [], "drain": []}
    for row in d["rows"]:
        pos = positions(row, d["spacing"])
        ch = [round(a, 2) for it, (a, b) in zip(row["items"], pos) if it["t"] == "gap" and it["kind"] == "chicote"]
        dr = [round(a, 2) for it, (a, b) in zip(row["items"], pos) if it["t"] == "drain"]
        out["chicote"].append(ch)
        out["drain"].append(dr)
    return out


# ------------------------------------------------------------------ texto
def fmt_m(v: float) -> str:
    """189,95 · 30,8 · 0,35 · 12"""
    return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _mix(hex_: str, k: float) -> str:
    """Color aclarado hacia blanco (k = 0 igual, 1 blanco)."""
    h = hex_.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02X%02X%02X" % tuple(round(c + (255 - c) * k) for c in (r, g, b))


def _text_w(text: str, size: float, bold: bool = False) -> float:
    try:
        from pdfdoc import PDFDoc
        return PDFDoc.width(text, size, bold)
    except Exception:  # noqa: BLE001
        return len(text) * size * .55


# ------------------------------------------------------------------ plano
# Estilo «Camellones»: cada hilera es un camellón de tierra con sus parcelas como cápsulas de
# color; la regla de metros pinta franjas suaves de lado a lado para leer la altura de un vistazo.
PAPER, SOIL, SOIL_LINE, HEAD_BG, HEAD_INK = "#FBF8F1", "#EDE3D0", "#D8CBB2", "#1F3B2D", "#FFFFFF"
ZEBRA = "#F3EEE3"
COL_W, COL_GAP, AXIS_W, MARGIN = 150, 46, 70, 36
BAND_MIN = 6          # alto mínimo de un drenaje/chicote en el dibujo (px)
DASH = {"solid": None, "dashed": (7, 4), "dotted": (2, 3)}


def _rep_label(rep: dict) -> str:
    n = rep["name"]
    for a, b in (("Bloque ", "B"), ("Rep. ", "R"), ("Repetición ", "R")):
        if n.startswith(a):
            return b + n[len(a):]
    return n[:3]


def _free_span(a: float, b: float, cuts: list[tuple[float, float]]) -> tuple[float, float]:
    """El tramo más largo de [a, b] sin drenajes ni chicotes encima (ahí va el texto)."""
    pts = [a] + [v for c in sorted(cuts) for v in c if a < c[0] < b] + [b]
    best = (a, b) if not cuts else (a, a)
    for i in range(0, len(pts) - 1, 2):
        if pts[i + 1] - pts[i] > best[1] - best[0]:
            best = (pts[i], pts[i + 1])
    return best


def top_side(d: dict) -> str:
    """Punto cardinal que queda arriba en el dibujo ("" si no hay cabecera definida)."""
    head = d.get("head") or ""
    if not head:
        return ""
    return OPPOSITE[head] if d.get("flip") else head


def rows_reversed(d: dict) -> bool:
    """¿Las hileras se ven de mayor a menor número de izquierda a derecha? Se numeran de oeste a
    este (o de sur a norte): quedan al revés cuando arriba está el sur (el oeste a la derecha) o el
    este (el sur a la derecha). Sin cabecera definida, solo al dar vuelta el plano."""
    top = top_side(d)
    return top in ("S", "E") if top else bool(d.get("flip"))


def where(d: dict) -> tuple:
    """(equipo de riego, sector) como números, o None si no se anotaron («Equipo 2» -> 2)."""
    import re

    def n(v):
        m = re.search(r"\d+", str(v or ""))
        return int(m.group()) if m else None
    return n(d.get("riego")), n(d.get("sector"))


def border_row(d: dict, name: str = "", meters: float | None = None) -> dict:
    """Una hilera borde completa (fuera del estudio), del largo pedido o, si no, del de la hilera
    más larga del diseño."""
    d = normalize(d)
    sp = d["spacing"]
    if meters is None:
        meters = max((row_length(r, sp) for r in d["rows"]), default=10 * sp)
    holes = max(1, int(round(float(meters) / sp)))
    return {"name": name or "Borde", "items": [{"t": "gap", "kind": "borde", "holes": holes}], "border": True}


def row_where(d: dict, row: dict) -> tuple:
    """(equipo, sector) de una hilera: los suyos o, si no tiene, los del ensayo."""
    eq, se = where({"riego": row.get("riego") or d.get("riego"), "sector": row.get("sector") or d.get("sector")})
    return eq, se


def places(d: dict) -> list[tuple]:
    """Los (equipo, sector) distintos que ocupa el ensayo (uno solo si todas sus hileras están en
    el mismo)."""
    out = []
    for row in d.get("rows", []):
        w = row_where(d, row)
        if w not in out and None not in w:
            out.append(w)
    if not out and None not in where(d):
        out.append(where(d))
    return out


def designs_by_sector(designs: list, plan: dict, names=()) -> dict:
    """{id del sector: [diseños]} de los ensayos ubicados en este predio (por su predio, equipo
    de riego y sector). Un diseño sin predio anotado se acepta si su equipo y sector existen."""
    import unicodedata

    def norm(s):
        s = unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode()
        return s.lower().strip()
    own = [norm(x) for x in (plan.get("name"), *names) if x]
    out: dict = {}
    for d in designs:
        p = norm(d.get("place"))
        if p and not any(o == p or p in o or o in p for o in own):
            continue
        for eq, se in places(d):            # un ensayo que cruza sectores aparece en cada uno
            s = next((x for x in plan.get("sectors", []) if x.get("equipo") == eq and x.get("sector") == se), None)
            if s and d not in out.get(s["id"], []):
                out.setdefault(s["id"], []).append(d)
    return out


# ------------------------------------------------------------------ en el mapa real
# El diseño sobre la imagen satelital. Marco propio en metros: u = a lo largo de la hilera desde
# su cabecera; v = de una hilera a la siguiente (row_gap), en el orden de la lista. «geo» dice
# dónde cae: lat/lon de la cabecera de la primera hilera, «bearing» = rumbo de la hilera de la
# cabecera al pie (grados desde el norte, horario) y «side» = hacia dónde siguen las demás
# (+1 a la derecha mirando hacia el pie, -1 a la izquierda).
ROW_GAP = 3.0
BED = .62                     # ancho dibujado de la hilera (fracción de row_gap)
M_LAT = 111320.0


def footprint(d: dict) -> list[dict]:
    """Los tramos de cada hilera como rectángulos (u0..u1, v0..v1) con sus datos."""
    d = normalize(d)
    sp, gap = d["spacing"], d["row_gap"]
    half = gap * BED / 2
    out = []
    for i, row in enumerate(d["rows"]):
        pos = positions(row, sp)
        grp = {}
        for g in groups(row):
            for k in g["parts"]:
                grp[k] = g
        for k, (it, (a, b)) in enumerate(zip(row["items"], pos)):
            if b - a <= 0:
                continue
            kind = it["t"] if it["t"] != "gap" else it["kind"]
            sh = {"row": i, "row_name": row["name"], "item": k, "kind": kind, "a": round(a, 2), "b": round(b, 2),
                  "u0": a, "u1": b, "v0": i * gap - half, "v1": i * gap + half}
            if it["t"] == "plot":
                g = grp.get(k) or {"parts": [k]}
                sh.update(code=it["code"], rep=it["rep"], plants=it["plants"], holes=it["holes"],
                          group_plants=sum(row["items"][j]["plants"] for j in g["parts"]),
                          group_a=round(pos[g["parts"][0]][0], 2), group_b=round(pos[g["parts"][-1]][1], 2))
            elif it.get("holes"):
                sh["holes"] = it["holes"]
            out.append(sh)
    return out


def default_bearing(d: dict) -> float:
    """Rumbo de las hileras (cabecera → pie) según dónde está la cabecera."""
    return {"N": 180.0, "S": 0.0, "E": 270.0, "O": 90.0}.get(d.get("head") or "", 180.0)


def default_side(d: dict, bearing: float) -> int:
    """Hacia dónde siguen las hileras: de oeste a este (o de sur a norte si corren de E a O)."""
    import math
    t = math.radians(bearing)
    east, north = math.cos(t), -math.sin(t)         # «a la derecha» mirando hacia el pie
    return 1 if (east if abs(east) >= abs(north) else north) >= 0 else -1


def offset(geo: dict, u: float, v: float) -> tuple[float, float]:
    """(este, norte) en metros desde la cabecera de la primera hilera."""
    import math
    t = math.radians(geo["bearing"])
    s, c_ = math.sin(t), math.cos(t)
    side = geo.get("side", 1)
    u *= geo.get("k", 1.0)               # largo real / largo del diseño (lo mide el GPS)
    return u * s + v * side * c_, u * c_ - v * side * s


def to_latlon(geo: dict, u: float, v: float) -> tuple[float, float]:
    import math
    e, n = offset(geo, u, v)
    return geo["lat"] + n / M_LAT, geo["lon"] + e / (M_LAT * math.cos(math.radians(geo["lat"])))


def extent(d: dict) -> tuple[float, float, float, float]:
    fp = footprint(d)
    if not fp:
        return 0, 0, 10, 10
    return min(s["u0"] for s in fp), min(s["v0"] for s in fp), max(s["u1"] for s in fp), max(s["v1"] for s in fp)


def default_geo(d: dict, lat: float, lon: float) -> dict:
    """Ubicación inicial: el ensayo centrado en (lat, lon), con el rumbo de su cabecera."""
    import math
    d = normalize(d)
    b = default_bearing(d)
    geo = {"lat": lat, "lon": lon, "bearing": b, "side": default_side(d, b)}
    if (d.get("geo") or {}).get("k"):          # conserva el largo real medido con GPS
        geo["k"] = d["geo"]["k"]
    u0, v0, u1, v1 = extent(d)
    e, n = offset(geo, (u0 + u1) / 2, (v0 + v1) / 2)
    geo["lat"] -= n / M_LAT
    geo["lon"] -= e / (M_LAT * math.cos(math.radians(lat)))
    return geo


def footprint_geo(d: dict, geo: dict | None = None) -> list[dict]:
    """Los rectángulos en lat/lon (esquinas: cabecera-izq, pie-izq, pie-der, cabecera-der)."""
    d = normalize(d)
    geo = geo or d["geo"]
    out = []
    for sh in footprint(d):
        sh = dict(sh)
        sh["poly"] = [to_latlon(geo, u, v) for u, v in ((sh["u0"], sh["v0"]), (sh["u1"], sh["v0"]),
                                                        (sh["u1"], sh["v1"]), (sh["u0"], sh["v1"]))]
        out.append(sh)
    return out


def footprint_json(design_json: str) -> str:
    """Para la web (Pyodide): los rectángulos en metros (la web los ubica y los mueve en vivo)."""
    d = normalize(json.loads(design_json))
    return json.dumps({"shapes": footprint(d), "bearing": default_bearing(d),
                       "side": default_side(d, default_bearing(d)), "geo": d["geo"], "row_gap": d["row_gap"],
                       "extent": extent(d)}, ensure_ascii=False)


def plot_info(d: dict, sh: dict) -> dict:
    """Lo que se muestra al tocar una parcela: la parcela y su tratamiento en todo el ensayo."""
    d = normalize(d)
    tr = treatment(d, sh.get("code", "")) or {}
    rep = d["reps"][min(sh.get("rep", 0), len(d["reps"]) - 1)] if d["reps"] else {"name": ""}
    tot = totals(d).get(sh.get("code"), {"plants": 0, "reps": {}})
    n_plots = sum(1 for r in d["rows"] for g in groups(r) if g["code"] == sh.get("code"))
    rows_with = sorted({r["name"] for r in d["rows"] for it in r["items"] if it["t"] == "plot" and it["code"] == sh.get("code")},
                       key=lambda n: [int(x) if x.isdigit() else x for x in n.split()])
    return {"code": sh.get("code", ""), "name": tr.get("name", ""), "color": tr.get("color", "#888888"),
            "rep": rep.get("name", ""), "row": sh["row_name"], "plants": sh.get("group_plants", sh.get("plants", 0)),
            "from": sh.get("group_a", sh["a"]), "to": sh.get("group_b", sh["b"]),
            "polines": polines(sh.get("holes", 0), d) if d["unit"] == "polines" else "",
            "total_plants": tot["plants"], "total_plots": n_plots, "reps": len(tot["reps"]), "rows": rows_with,
            "term": term(d).lower()}


def location(d: dict) -> str:
    """«El Amanecer · Sector 3 · Equipo de riego 2» (lo que haya)."""
    parts = [d.get("place") or ""]
    ps = places(d)
    if len(ps) > 1:                            # hileras en distintos sectores o equipos
        parts.append(" / ".join(f"Sector {se} (equipo {eq})" for eq, se in ps))
        return " · ".join(x for x in parts if x)
    if d.get("sector"):
        parts.append(f"Sector {d['sector']}")
    if d.get("riego"):
        parts.append(f"Equipo de riego {d['riego']}")
    return " · ".join(x for x in parts if x)


def layout(d: dict, max_h: float = 1150, legend: bool = True, banner: bool = True,
           horizontal: bool = False) -> dict:
    """Primitivas de dibujo (px, y hacia abajo): rect, line, text, circle, poly.
    Las usan to_svg (web), to_png (app) y to_pdf. En pantalla (legend=False) se puede omitir la
    franja del título (banner=False) y ver las hileras acostadas (horizontal=True: el plano gira
    90° a la izquierda, la cabecera queda a la izquierda y los textos siguen derechos)."""
    if legend:
        horizontal = False
    d = normalize(d)
    sp = d["spacing"]
    rows = d["rows"]
    longest = max([row_length(r, sp) for r in rows] + [10])
    # px por metro (acostado hay ancho de sobra: las parcelas se alargan para que se lean)
    k = min(14.0, 2600 / longest) if horizontal else min(6.0, max_h / longest)
    ncol = max(1, len(rows))
    W = max(600, MARGIN + AXIS_W + ncol * COL_W + (ncol - 1) * COL_GAP + MARGIN)
    P: list[tuple] = []

    def rect(x, y, w, h, fill=None, stroke=None, lw=1.0, dash=None, r=0):
        P.append(("rect", x, y, w, h, fill, stroke, lw, dash, r))

    def line(x1, y1, x2, y2, color=INK, lw=1.0, dash=None):
        P.append(("line", x1, y1, x2, y2, color, lw, dash))

    anchors: dict[int, float] = {}                 # texto -> centro de su rótulo (al girar, el orden de las líneas se mantiene)

    def text(x, y, s, size=16, bold=False, color=INK, align="left", anchor=None):
        if anchor is not None:
            anchors[len(P)] = anchor
        P.append(("text", x, y, s, size, bold, color, align))

    def circle(cx, cy, r, fill=None, stroke=None, lw=1.0):
        P.append(("circle", cx, cy, r, fill, stroke, lw))

    def poly(pts, color, lw=1.0, fill=None):
        P.append(("polyfill", pts, fill) if fill else ("poly", pts, color, lw))

    rect(0, 0, W, 10, PAPER)                     # el fondo se completa al final (alto total)
    # ---------------------------------------------------------- encabezado
    st = [row_stats(r, sp) for r in rows]
    used: list[str] = []
    for row in rows:
        for it in row["items"]:
            if it["t"] == "plot" and it["code"] not in used:
                used.append(it["code"])
    reps_used = sorted({it["rep"] for row in rows for it in row["items"] if it["t"] == "plot"})
    if banner:                                     # la franja verde (en pantalla se omite: más lugar)
        rect(MARGIN - 12, 18, W - 2 * MARGIN + 24, 104, HEAD_BG, None, 0, None, 22)
        if not d.get("head"):
            circle(W - MARGIN - 30, 70, 40, "#2A4D3B")         # adorno en la esquina
            circle(W - MARGIN - 86, 100, 16, "#28483A")
        text(MARGIN + 12, 58, d["name"] or "Ensayo", 28, True, HEAD_INK)
        sub = " · ".join(x for x in (location(d), "Mapeo en metros") if x)
        text(MARGIN + 12, 84, sub, 15, False, "#CFE3D6")
        tn = term(d, len(used) != 1).lower()
        chips = [f"{len(rows)} hilera{'s' if len(rows) != 1 else ''}", f"{sum(s['plants'] for s in st)} plantas",
                 f"{len(used)} {tn}"]
        if len(reps_used) > 1:
            chips.append(f"{len(reps_used)} repeticiones")
        if d["unit"] == "polines":
            chips.append(f"polín = {d['per_polin']} plantas")
        chips.append(f"hoyos a {fmt_m(sp)} m")
        cx = MARGIN + 12
        for ch in chips:
            w = _text_w(ch, 13, True) + 22
            if cx + w > W - MARGIN - 10:
                break
            rect(cx, 96, w, 22, "#2E5743", None, 0, None, 11)
            text(cx + w / 2, 111.5, ch, 13, True, "#E8F3EC", "center")
            cx += w + 8

    flip = d["flip"]
    head = d["head"]
    top = (186 if head else 168) if banner else (96 if head else 50)
    y0 = top + 26                                  # cabecera de las hileras (0 m)
    bottom = y0 + longest * k
    if head:                                       # brújula: dónde queda el norte en el dibujo
        if horizontal:                             # acostado: queda arriba a la derecha, tras los largos
            _compass(circle, line, poly, text, W - MARGIN - 40, bottom + 150, head, flip)
        else:
            _compass(circle, line, poly, text, W - MARGIN - 40, 70 if banner else 44, head, flip)
    # ---------------------------------------------------------- regla con franjas
    step = 20 if longest <= 260 else 50 if longest <= 700 else 100
    xa = MARGIN + AXIS_W
    xz = xa + ncol * COL_W + (ncol - 1) * COL_GAP

    def ruler_y(m):                                # al dar vuelta, 0 m (la cabecera) queda abajo
        return y0 + (longest - m) * k if flip else y0 + m * k
    for i, m in enumerate(range(0, int(longest) + 1, step)):
        yy = ruler_y(m)
        if i % 2 == 0:
            hb = min(step, longest - m) * k
            rect(xa - 14, yy - hb if flip else yy, xz - xa + 28, hb, ZEBRA, None, 0)
        text(xa - 22, yy + 5, f"{m} m", 13, True if m == 0 else False, MUTED, "right")
        line(xa - 18, yy, xa - 12, yy, SOIL_LINE, 1.2)
    if head:                                       # qué extremo es cada uno
        cab = f"Cabecera · {HEADS[head]}"
        pie = f"Pie · {HEADS[OPPOSITE[head]]}"
        up, down = (pie, cab) if flip else (cab, pie)
        ends = (len(P), len(P) + 1)                # (para acomodarlos si el plano se acuesta)
        text((xa + xz) / 2, top - 22, up.upper(), 12, True, "#2E5743", "center")
        text((xa + xz) / 2, bottom + 62, down.upper(), 12, True, "#2E5743", "center")

    fixed: list[tuple] = []                        # rótulos de las hileras (no giran)
    i_field = len(P)
    marks: dict[str, list] = {"chicote": [], "drain": []}
    xs = []
    # orden en el dibujo: el giro de 180° (flip) ya invierte una vez
    cols = rows[::-1] if rows_reversed(d) != flip else rows
    for ci, row in enumerate(cols):
        x = xa + ci * (COL_W + COL_GAP)
        xs.append(x)
        pos = positions(row, sp)
        total = pos[-1][1] if pos else 0
        # rótulo de la hilera: una píldora encima del camellón
        name = row["name"]
        w = max(_text_w(name, 15, True) + 28, 74)
        xp = (xa + xz - x - COL_W) if flip else x          # al dar vuelta, las hileras se invierten
        fixed.append(("rect", xp + COL_W / 2 - w / 2, top - 8, w, 28, "#FFFFFF", SOIL_LINE, 1.2, None, 14))
        fixed.append(("text", xp + COL_W / 2, top + 11, name, 15, True, INK, "center"))
        # el camellón
        rect(x - 6, y0 - 6, COL_W + 12, total * k + 12, SOIL, SOIL_LINE, 1.2, None, 14)
        cuts = [(a, b) for it, (a, b) in zip(row["items"], pos)
                if it["t"] == "drain" or (it["t"] == "gap" and it["kind"] == "chicote")]
        # libres (los vacíos chicos quedan como tierra)
        for it, (a, b) in zip(row["items"], pos):
            if it["t"] != "gap" or it["kind"] == "chicote":
                continue
            h = (b - a) * k
            if it["kind"] in ("libre", "sinplanta", "borde") or h >= 30:
                blank, borde = it["kind"] == "sinplanta", it["kind"] == "borde"
                if borde:
                    rect(x + 4, y0 + a * k + 2, COL_W - 8, h - 4, BORDE, BORDE_LINE, 1.2, None, 10)
                    for yy in range(int(y0 + a * k + 10), int(y0 + b * k - 6), 12):   # rayado suave
                        line(x + 12, yy, x + COL_W - 12, yy, "#D3D8CA", 1)
                else:
                    rect(x + 4, y0 + a * k + 2, COL_W - 8, h - 4, "#FFFFFF" if blank else "#F7F2E7",
                         "#9AA39A" if blank else SOIL_LINE, 1.3 if blank else 1, (6, 4) if blank else (3, 3), 10)
                cy = y0 + (a + b) / 2 * k
                lab = GAP_NAMES[it["kind"]]
                size_t = polines(it["holes"], d) if d["unit"] == "polines" and it["kind"] != "vacio" else \
                    f"{it['holes']} {'plantas' if it['kind'] == 'borde' else 'hoyos'}"
                if h >= 44:
                    text(x + COL_W / 2, cy - 3, lab, 14, True, MUTED, "center", anchor=cy)
                    text(x + COL_W / 2, cy + 15, size_t, 13, False, MUTED, "center", anchor=cy)
                elif h >= 18:
                    text(x + COL_W / 2, cy + 5, f"{lab} · {it['holes']}", 12, True, MUTED, "center")
        # parcelas
        for g in groups(row):
            a, b = pos[g["parts"][0]][0], pos[g["parts"][-1]][1]
            rep = d["reps"][min(g["rep"], len(d["reps"]) - 1)]
            tr = treatment(d, g["code"])
            base = rep["color"] if d["color_by"] == "rep" else (tr["color"] if tr else "#888888")
            Y, H = y0 + a * k + 2, max(3, (b - a) * k - 4)
            note = row["items"][g["parts"][0]].get("note", "")
            fill = "#F4F1EA" if note else _mix(base, .80)
            rect(x + 4, Y, COL_W - 8, H, fill, base, 1.6, DASH[rep["style"]], 12)
            rect(x + 4, Y + 6, 6, max(1, H - 12), base, None, 0, None, 3)        # acento de color
            fa, fb = _free_span(a, b, cuts)
            cy = y0 + (fa + fb) / 2 * k
            hh = (fb - fa) * k
            plants = " + ".join(str(row["items"][i]["plants"]) for i in g["parts"])
            label2 = note or plants
            if len(reps_used) > 1 and H >= 40 and d["color_by"] == "trat":
                bw = _text_w(_rep_label(rep), 11, True) + 12
                rect(x + COL_W - 10 - bw, Y + 6, bw, 17, "#FFFFFF", base, 1, None, 8)
                text(x + COL_W - 10 - bw / 2, Y + 18.5, _rep_label(rep), 11, True, base, "center", anchor=Y + 14.5)
            if hh >= 76 and d["unit"] == "polines":
                text(x + COL_W / 2 + 3, cy - 10, g["code"], 22, True, INK, "center", anchor=cy)
                text(x + COL_W / 2 + 3, cy + 12, label2, 15, False, "#4A4F44", "center", anchor=cy)
                text(x + COL_W / 2 + 3, cy + 30, polines(sum(row["items"][i]["holes"] for i in g["parts"]), d),
                     12, False, MUTED, "center", anchor=cy)
            elif hh >= 48:
                text(x + COL_W / 2 + 3, cy - 3, g["code"], 22, True, INK, "center", anchor=cy)
                text(x + COL_W / 2 + 3, cy + 19, label2, 15, False, "#4A4F44", "center", anchor=cy)
            elif hh >= 20:                         # chica: la repetición va pegada al código (T2R4)
                rl = _rep_label(rep) if len(reps_used) > 1 and not (H >= 40 and d["color_by"] == "trat") else ""
                text(x + COL_W / 2 + 3, cy + 5, f"{g['code']}{rl} · {label2}", 13, True, INK, "center")
        # drenajes y chicotes encima
        mk = {"chicote": [], "drain": []}
        for it, (a, b) in zip(row["items"], pos):
            c = (a + b) / 2
            yy = y0 + c * k
            if it["t"] == "drain":
                h = max(BAND_MIN, (b - a) * k)
                if it["small"]:
                    line(x - 6, yy, x + COL_W + 6, yy, DRAIN_LINE, 2, (5, 3))
                else:
                    rect(x - 6, yy - h / 2, COL_W + 12, h, DRAIN_FILL, DRAIN_LINE, 1.2, None, 3)
                    wave = [(x - 2 + i * (COL_W + 4) / 24, yy + (1.6 if i % 2 else -1.6)) for i in range(25)]
                    poly(wave, "#FFFFFF", 1.2)
                mk["drain"].append((c, yy))
            elif it["t"] == "gap" and it["kind"] == "chicote":
                h = max(BAND_MIN, (b - a) * k)
                rect(x - 6, yy - h / 2, COL_W + 12, h, "#D9CDB5", "#B9AA8E", 1, None, 3)
                mk["chicote"].append((c, yy))
        if d["unit"] == "polines":                     # los polines: un poste cada per_polin hoyos
            n = 0
            for it, (a, b) in zip(row["items"], pos):
                if it["t"] == "drain" or not it.get("holes"):
                    continue
                for j in range(it["holes"]):
                    n += 1
                    if n % d["per_polin"] == 0:
                        yy = y0 + (a + (j + 1) * sp) * k
                        rect(x - 9, yy - 1.5, 9, 3, "#6B5A3E", None, 0, None, 1.5)
        for kk in marks:
            marks[kk].append(mk[kk])
        # pie del camellón: el largo
        lt = f"{fmt_m(total)} m"
        w = _text_w(lt, 14, True) + 24
        yl = bottom + 14 if flip else y0 + total * k + 14     # dado vuelta: junto a la cabecera (abajo)
        fixed.append(("rect", xp + COL_W / 2 - w / 2, yl, w, 26, HEAD_BG, None, 0, None, 13))
        fixed.append(("text", xp + COL_W / 2, yl + 18, lt, 14, True, HEAD_INK, "center"))
    # líneas entre hileras: el mismo drenaje / chicote (el más cercano, a menos de 15 m)
    for kind, color in (("drain", DRAIN_LINE), ("chicote", "#A08F70")):
        for ci in range(len(cols) - 1):
            for c, ya in marks[kind][ci]:
                near = min(marks[kind][ci + 1], key=lambda m: abs(m[0] - c), default=None)
                if near and abs(near[0] - c) <= 15:
                    line(xs[ci] + COL_W + 6, ya, xs[ci + 1] - 6, near[1], color, 1.3, (4, 3))
    if flip:                                       # entrar por el pie: el campo gira 180°
        cx_, cy_ = (xa + xz) / 2, y0 + longest * k / 2
        for i in range(i_field, len(P)):
            p = P[i]
            if p[0] == "text" and i in anchors:        # el rótulo gira entero; sus líneas, en su orden
                a = anchors[i]
                P[i] = ("text", 2 * cx_ - p[1], (2 * cy_ - a) + (p[2] - a), *p[3:6], p[6],
                        {"left": "right", "right": "left"}.get(p[7], p[7]))
                anchors[i] = 2 * cy_ - a                # el centro del rótulo también gira
            else:
                P[i] = _rot180(p, cx_, cy_)
    P.extend(fixed)

    # ---------------------------------------------------------- leyenda y resumen
    y = bottom + (100 if head else 84)
    if not legend:                       # en pantalla la leyenda va aparte (desplegable y movible)
        H = y - 20
        P[0] = ("rect", 0, 0, W, H, PAPER, None, 0, None, 0)
        if horizontal:
            return _lay_down(P, W, H, anchors, ends if head else ())
        return {"w": W, "h": H, "prims": P}
    text(MARGIN, y, term(d, True), 17, True, INK)
    y += 16
    tot = totals(d)
    order = [t["code"] for t in d["treatments"]]                         # como se definieron (T1, T2, T3…)
    entries = [(treatment(d, c) or {"code": c, "name": "", "color": "#888888"})
               for c in sorted(used, key=lambda c: order.index(c) if c in order else len(order))]
    maxp = max([tot.get(t["code"], {}).get("plants", 0) for t in entries] + [1])
    name_w = max([_text_w(t["name"] or "—", 15) for t in entries] + [0])
    bar_x = MARGIN + max(230, 56 + name_w + 24)                           # la barra no tapa el nombre
    bar_w = max(120, min(460, W - bar_x - MARGIN - 56))                   # corta aunque el plano sea ancho
    for t in entries:
        col = t["color"] if d["color_by"] == "trat" else "#6F7B5E"
        rect(MARGIN, y, 44, 28, _mix(col, .80), col, 1.4, None, 9)
        text(MARGIN + 22, y + 19, t["code"], 13, True, INK, "center")
        text(MARGIN + 56, y + 19, t["name"] or "—", 15, False, INK if t["name"] else MUTED)
        n = tot.get(t["code"], {}).get("plants", 0)
        rect(bar_x, y + 7, bar_w, 14, ZEBRA, None, 0, None, 7)
        rect(bar_x, y + 7, max(14, bar_w * n / maxp), 14, col, None, 0, None, 7)
        text(bar_x + bar_w + 8, y + 19, str(n), 14, True, INK)
        y += 36
    y += 18
    chips = []
    if len(reps_used) > 1 or d["color_by"] == "rep":
        for ri in reps_used or [0]:
            rep = d["reps"][min(ri, len(d["reps"]) - 1)]
            chips.append(("rep", rep))
    chips.append(("soil", None))
    if any(it["t"] == "drain" for row in rows for it in row["items"]):
        chips.append(("drain", None))
    if any(it["t"] == "gap" and it["kind"] == "chicote" for row in rows for it in row["items"]):
        chips.append(("chicote", None))
    for kk in ("borde", "sinplanta"):
        if any(it["t"] == "gap" and it["kind"] == kk for row in rows for it in row["items"]):
            chips.append((kk, None))
    cx = MARGIN
    for kind, rep in chips:
        lab = {"soil": "Vacíos", "drain": "Drenaje", "chicote": "Chicote", "sinplanta": "Sin planta",
                "borde": "Borde (fuera del estudio)"}.get(kind) or rep["name"]
        w = _text_w(lab, 14) + 52
        if cx + w > W - MARGIN:
            cx, y = MARGIN, y + 38
        rect(cx, y, w, 30, "#FFFFFF", SOIL_LINE, 1, None, 15)
        if kind == "rep":
            col = rep["color"] if d["color_by"] == "rep" else "#7D8272"
            rect(cx + 8, y + 7, 26, 16, _mix(col, .8) if d["color_by"] == "rep" else "#FFFFFF", col, 1.4,
                 DASH[rep["style"]], 5)
        elif kind == "drain":
            rect(cx + 8, y + 9, 26, 12, DRAIN_FILL, DRAIN_LINE, 1, None, 3)
        elif kind == "chicote":
            rect(cx + 8, y + 10, 26, 10, "#D9CDB5", "#B9AA8E", 1, None, 3)
        elif kind == "sinplanta":
            rect(cx + 8, y + 7, 26, 16, "#FFFFFF", "#9AA39A", 1.2, (4, 3), 5)
        elif kind == "borde":
            rect(cx + 8, y + 7, 26, 16, BORDE, BORDE_LINE, 1.2, None, 5)
        else:
            rect(cx + 8, y + 7, 26, 16, SOIL, SOIL_LINE, 1, None, 5)
        text(cx + 42, y + 20, lab, 14, False, INK)
        cx += w + 10
    y += 56
    # notas: dónde están los drenajes y chicotes en cada hilera
    mp = mark_positions(d)
    heads = " · ".join(r["name"].replace("Hilera ", "H") for r in rows)
    notes = []
    for kind, name in (("chicote", "Chicotes"), ("drain", "Drenajes")):
        if any(mp[kind]):
            notes.append((f"{name} desde la cabecera ({heads})",
                          " | ".join(" · ".join(fmt_m(v) for v in vals) or "–" for vals in mp[kind]) + " m"))
    if head:
        ew = head in ("N", "S")
        first = rows[0]["name"] if rows else "Hilera 1"
        side = "derecha" if rows_reversed(d) else "izquierda"
        notes.append(("Orientación", f"cabecera al {HEADS[head].lower()}; las hileras se ven "
                      + ("entrando por el pie (el plano está dado vuelta)" if flip else "entrando por la cabecera")
                      + f"; se numeran de {'oeste a este' if ew else 'sur a norte'} ({first} a la {side})"))
    notes.append(("Cómo leer", f"hoyos a {fmt_m(sp)} m · el número es de plantas contadas"
                  + (f" · cada marca café al costado es un polín ({d['per_polin']} plantas)" if d["unit"] == "polines" else "")
                  + (" · «46 + 98»: la parcela sigue después del drenaje" if any(mp["drain"]) else "")))
    for ln in str(d.get("notes") or "").splitlines():
        if ln.strip():
            notes.append(("", ln.strip()))
    for head, body in notes:
        if head:
            text(MARGIN, y, head, 13, True, "#2E5743")
            y += 18
        for ln in _wrap(body, W - 2 * MARGIN, 14):
            text(MARGIN, y, ln, 14, False, MUTED)
            y += 19
        y += 8
    H = y + 18
    P[0] = ("rect", 0, 0, W, H, PAPER, None, 0, None, 0)
    return {"w": W, "h": H, "prims": P}


def _rot180(p: tuple, cx: float, cy: float) -> tuple:
    """Gira una primitiva 180° alrededor de (cx, cy); los textos quedan derechos."""
    if p[0] == "rect":
        _, x, y, w, h, *rest = p
        return ("rect", 2 * cx - x - w, 2 * cy - y - h, w, h, *rest)
    if p[0] == "line":
        _, x1, y1, x2, y2, *rest = p
        return ("line", 2 * cx - x1, 2 * cy - y1, 2 * cx - x2, 2 * cy - y2, *rest)
    if p[0] == "circle":
        _, x, y, *rest = p
        return ("circle", 2 * cx - x, 2 * cy - y, *rest)
    if p[0] in ("poly", "polyfill"):
        _, pts, *rest = p
        return (p[0], [(2 * cx - a, 2 * cy - b) for a, b in pts], *rest)
    _, x, y, t, size, bold, color, align = p
    return ("text", 2 * cx - x, 2 * cy - y + .7 * size, t, size, bold, color,
            {"left": "right", "right": "left"}.get(align, align))


def _lay_down(P: list, W: float, H: float, anchors: dict, ends: tuple) -> dict:
    """Acuesta el plano: gira 90° a la izquierda (lo de arriba queda a la izquierda). Las formas
    giran; los textos y las píldoras chicas (nombres de hilera, largos, etiquetas) se mueven pero
    quedan derechos y del mismo tamaño."""
    rot = lambda x, y: (y, W - x)                  # noqa: E731
    out = []
    for i, p in enumerate(P):
        if i == 0:
            continue                               # el fondo se vuelve a poner al final
        kind = p[0]
        if kind == "rect":
            _, x, y, w, h, *rest = p
            if w < COL_W * .85 and h <= 34:        # píldora: se mueve sin girar
                cx, cy = rot(x + w / 2, y + h / 2)
                out.append(("rect", cx - w / 2, cy - h / 2, w, h, *rest))
            else:
                out.append(("rect", y, W - x - w, h, w, *rest))
        elif kind == "line":
            _, x1, y1, x2, y2, *rest = p
            out.append(("line", *rot(x1, y1), *rot(x2, y2), *rest))
        elif kind == "circle":
            _, cx, cy, *rest = p
            out.append(("circle", *rot(cx, cy), *rest))
        elif kind in ("poly", "polyfill"):
            out.append((kind, [rot(a, b) for a, b in p[1]], *p[2:]))
        else:
            _, x, y, t, size, bold, color, align = p
            a = anchors.get(i, y - .35 * size)     # centro del rótulo (sus líneas siguen en orden)
            nx, ny = rot(x, a)
            out.append(("text", nx, ny + (y - a), t, size, bold, color, "center"))
    # «Cabecera» y «Pie»: arriba, en cada extremo (no encima de los nombres de las hileras)
    if ends:
        for j, side in zip(ends, ("left", "right")):
            q = out[j - 1]
            out[j - 1] = ("text", q[1], 22, q[3], q[4], q[5], q[6], "center")
    # encuadre: todo dentro de la hoja, con margen
    xs, ys = [], []
    for q in out:
        if q[0] == "rect":
            xs += [q[1], q[1] + q[3]]; ys += [q[2], q[2] + q[4]]
        elif q[0] == "text":
            w = _text_w(q[3], q[4], q[5])
            xs += [q[1] - w / 2, q[1] + w / 2]; ys += [q[2] - q[4], q[2] + 4]
        elif q[0] == "line":
            xs += [q[1], q[3]]; ys += [q[2], q[4]]
        elif q[0] == "circle":
            xs += [q[1] - q[3], q[1] + q[3]]; ys += [q[2] - q[3], q[2] + q[3]]
        else:
            xs += [a for a, _ in q[1]]; ys += [b for _, b in q[1]]
    m = 16
    dx, dy = m - min(xs), m - min(ys)
    moved = []
    for q in out:
        if q[0] in ("rect", "text"):
            moved.append((q[0], q[1] + dx, q[2] + dy, *q[3:]))
        elif q[0] == "line":
            moved.append(("line", q[1] + dx, q[2] + dy, q[3] + dx, q[4] + dy, *q[5:]))
        elif q[0] == "circle":
            moved.append(("circle", q[1] + dx, q[2] + dy, *q[3:]))
        else:
            moved.append((q[0], [(a + dx, b + dy) for a, b in q[1]], *q[2:]))
    W2, H2 = max(xs) + dx + m, max(ys) + dy + m
    return {"w": W2, "h": H2, "prims": [("rect", 0, 0, W2, H2, PAPER, None, 0, None, 0)] + moved}


def _compass(circle, line, poly, text, cx, cy, head, flip):
    """Brújula del encabezado: la flecha apunta al norte tal como se ve el dibujo (la
    cabecera arriba, o abajo si se entra por el pie)."""
    # Ángulo del norte en el dibujo (0 = arriba, sentido horario), con la cabecera arriba.
    ang = {"N": 0, "S": 180, "E": 270, "O": 90}[head] + (180 if flip else 0)
    import math
    a = math.radians(ang)
    dx, dy = math.sin(a), -math.cos(a)
    circle(cx, cy, 34, "#2A4D3B", "#4F7A62", 1.5)
    r = 24
    tip = (cx + dx * r, cy + dy * r)
    tail = (cx - dx * r * .7, cy - dy * r * .7)
    px, py = -dy, dx                                   # perpendicular
    mid = (cx + dx * 2, cy + dy * 2)
    poly([(cx - dx * r * .55 + px * 9, cy - dy * r * .55 + py * 9), tip, mid], "", fill="#F2C14E")
    poly([(cx - dx * r * .55 - px * 9, cy - dy * r * .55 - py * 9), tip, mid], "", fill="#C99A2E")
    text(tip[0] + dx * 12, tip[1] + dy * 12 + 5, "N", 13, True, "#FFFFFF", "center")


def _wrap(s: str, max_w: float, size: float) -> list[str]:
    out, cur = [], ""
    for w in s.split(" "):
        cand = f"{cur} {w}" if cur else w
        if _text_w(cand, size) <= max_w or not cur:
            cur = cand
        else:
            out.append(cur)
            cur = w
    return out + ([cur] if cur else [])


def legend_data(d: dict) -> dict:
    """Lo que muestra la leyenda flotante de la pantalla (la del plano exportado va dibujada)."""
    d = normalize(d)
    tot = totals(d)
    used = []
    for row in d["rows"]:
        for it in row["items"]:
            if it["t"] == "plot" and it["code"] not in used:
                used.append(it["code"])
    codes = used + [t["code"] for t in d["treatments"] if t["code"] not in used]
    items = [{"code": c, "name": (treatment(d, c) or {}).get("name", ""),
              "color": (treatment(d, c) or {}).get("color", "#888888"), "plants": tot.get(c, {}).get("plants", 0)}
             for c in codes]
    kinds = {it.get("kind") or it["t"] for r in d["rows"] for it in r["items"] if it["t"] != "plot"}
    marks = [(k, n) for k, n in (("borde", "Borde (fuera del estudio)"), ("sinplanta", "Sin planta"),
                                 ("drain", "Drenaje"), ("chicote", "Chicote"), ("libre", "Libre"),
                                 ("vacio", "Vacíos")) if k in kinds]
    if d["unit"] == "polines":
        marks.append(("polin", f"Polín ({d['per_polin']} plantas)"))
    return {"title": term(d, True), "color_by": d["color_by"], "items": items,
            "reps": [{"name": r["name"], "color": r["color"], "style": r["style"]} for r in d["reps"]],
            "marks": marks}


# ------------------------------------------------------------------ salidas
def _esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def to_svg(d: dict, legend: bool = True, banner: bool = True, horizontal: bool = False) -> str:
    L = layout(d, legend=legend, banner=banner, horizontal=horizontal)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {L["w"]:.0f} {L["h"]:.0f}" '
           f'width="{L["w"]:.0f}" height="{L["h"]:.0f}" font-family="Roboto, Helvetica, Arial, sans-serif">',
           f'<rect width="100%" height="100%" fill="#FFFFFF"/>']
    for p in L["prims"]:
        if p[0] == "rect":
            _, x, y, w, h, fill, stroke, lw, dash, r = p
            out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r}" '
                       f'fill="{fill or "none"}" stroke="{stroke or "none"}" stroke-width="{lw}"'
                       + (f' stroke-dasharray="{dash[0]} {dash[1]}"' if dash else "") + "/>")
        elif p[0] == "line":
            _, x1, y1, x2, y2, color, lw, dash = p
            out.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" '
                       f'stroke-width="{lw}"' + (f' stroke-dasharray="{dash[0]} {dash[1]}"' if dash else "") + "/>")
        elif p[0] == "circle":
            _, cx, cy, r, fill, stroke, lw = p
            out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill or "none"}" '
                       f'stroke="{stroke or "none"}" stroke-width="{lw}"/>')
        elif p[0] == "polyfill":
            _, pts, fill = p
            out.append(f'<polygon points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" fill="{fill}"/>')
        elif p[0] == "poly":
            _, pts, color, lw = p
            out.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" fill="none" '
                       f'stroke="{color}" stroke-width="{lw}" stroke-linejoin="round"/>')
        else:
            _, x, y, s, size, bold, color, align = p
            anchor = {"left": "start", "center": "middle", "right": "end"}[align]
            out.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" text-anchor="{anchor}"'
                       + (' font-weight="700"' if bold else "") + f">{_esc(s)}</text>")
    out.append("</svg>")
    return "\n".join(out)


def svg_json(design_json: str, opts_json: str = "{}") -> str:
    """Para la web (Pyodide): el SVG de pantalla (sin la franja del título; acostado si se pide)
    y los totales."""
    d = normalize(json.loads(design_json))
    o = json.loads(opts_json or "{}")
    return json.dumps({"svg": to_svg(d, legend=False, banner=False, horizontal=bool(o.get("horizontal"))), "legend": legend_data(d), "rows": [row_stats(r, d["spacing"]) for r in d["rows"]],
                       "totals": totals(d)}, ensure_ascii=False)


def pdf_b64(design_json: str) -> str:
    """Para la web (Pyodide): el PDF en base64."""
    import base64
    return base64.b64encode(to_pdf(json.loads(design_json))).decode()


def to_pdf(d: dict) -> bytes:
    """El plano en una hoja (A4 vertical u horizontal según la forma), a escala."""
    from pdfdoc import PDFDoc
    import pdfdoc
    L = layout(d)
    pw, ph = (pdfdoc.PAGE_W, pdfdoc.PAGE_H)
    land = L["w"] > L["h"] * 1.05
    doc = PDFDoc(title=d.get("name") or "Diseño de ensayo", author="AeonCrop")
    old = (pdfdoc.PAGE_W, pdfdoc.PAGE_H)
    if land:                                   # A4 horizontal: ancho y alto de hoja cambian
        pw, ph = ph, pw
    s = min((pw - 40) / L["w"], (ph - 40) / L["h"])
    ox, oy = (pw - L["w"] * s) / 2, 20
    pdfdoc.PAGE_W, pdfdoc.PAGE_H = pw, ph     # la hoja (MediaBox) y el eje y usan estas medidas
    try:
        doc.add_page()
        for p in L["prims"]:
            if p[0] == "rect":
                _, x, y, w, h, fill, stroke, lw, dash, r = p
                X, Y, Wd, Hd = ox + x * s, oy + y * s, w * s, h * s
                if dash and stroke:
                    doc.rect(X, Y, Wd, Hd, fill=fill, radius=r * s)
                    ds = (dash[0] * s, dash[1] * s)
                    for a, b in (((X, Y), (X + Wd, Y)), ((X + Wd, Y), (X + Wd, Y + Hd)),
                                 ((X + Wd, Y + Hd), (X, Y + Hd)), ((X, Y + Hd), (X, Y))):
                        doc.line(*a, *b, color=stroke, lw=lw * s, dash=ds)
                else:
                    doc.rect(X, Y, Wd, Hd, fill=fill, stroke=stroke, lw=lw * s, radius=r * s)
            elif p[0] == "line":
                _, x1, y1, x2, y2, color, lw, dash = p
                doc.line(ox + x1 * s, oy + y1 * s, ox + x2 * s, oy + y2 * s, color=color, lw=lw * s,
                         dash=(dash[0] * s, dash[1] * s) if dash else None)
            elif p[0] == "circle":
                _, cx, cy, r, fill, stroke, lw = p
                doc.circle(ox + cx * s, oy + cy * s, r * s, fill=fill, stroke=stroke, lw=lw * s)
            elif p[0] == "polyfill":
                _, pts, fill = p
                doc.polygon([(ox + a * s, oy + b * s) for a, b in pts], fill=fill)
            elif p[0] == "poly":
                _, pts, color, lw = p
                doc.polyline([(ox + a * s, oy + b * s) for a, b in pts], color=color, lw=lw * s)
            else:
                _, x, y, t, size, bold, color, align = p
                doc.text(ox + x * s, oy + y * s, t, size * s, bold, color, align)
        data = doc.output()
    finally:
        pdfdoc.PAGE_W, pdfdoc.PAGE_H = old
    return data


def _font(size: int, bold: bool):
    from PIL import ImageFont
    import os
    names = ["Roboto-Bold.ttf" if bold else "Roboto-Regular.ttf"]
    dirs = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts")]
    try:
        import kivy
        dirs.append(os.path.join(os.path.dirname(kivy.__file__), "data", "fonts"))
    except Exception:  # noqa: BLE001
        pass
    for dd in dirs:
        for n in names:
            p = os.path.join(dd, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def to_png(d: dict, scale: float = 2.0, legend: bool = True) -> bytes:
    """El plano como imagen (para ver en la app y compartir)."""
    import io
    from PIL import Image, ImageDraw
    L = layout(d, legend=legend)
    W, H = round(L["w"] * scale), round(L["h"] * scale)
    im = Image.new("RGB", (W, H), "white")
    g = ImageDraw.Draw(im)
    fonts: dict = {}

    def dashed(x1, y1, x2, y2, color, lw, dash):
        import math
        L_ = math.hypot(x2 - x1, y2 - y1)
        if not L_:
            return
        on, off = dash[0] * scale, dash[1] * scale
        t = 0.0
        while t < L_:
            t2 = min(L_, t + on)
            g.line([(x1 + (x2 - x1) * t / L_, y1 + (y2 - y1) * t / L_),
                    (x1 + (x2 - x1) * t2 / L_, y1 + (y2 - y1) * t2 / L_)], fill=color, width=lw)
            t = t2 + off

    for p in L["prims"]:
        if p[0] == "rect":
            _, x, y, w, h, fill, stroke, lw, dash, r = p
            box = [x * scale, y * scale, (x + w) * scale, (y + h) * scale]
            lwp = max(1, round(lw * scale))
            if fill:
                g.rounded_rectangle(box, radius=r * scale, fill=fill,
                                    outline=None if (dash or not stroke) else stroke, width=lwp)
            if stroke and dash:
                X0, Y0, X1, Y1 = box
                for a, b in (((X0, Y0), (X1, Y0)), ((X1, Y0), (X1, Y1)), ((X1, Y1), (X0, Y1)), ((X0, Y1), (X0, Y0))):
                    dashed(*a, *b, stroke, lwp, dash)
            elif stroke and not fill:
                g.rounded_rectangle(box, radius=r * scale, outline=stroke, width=lwp)
        elif p[0] == "line":
            _, x1, y1, x2, y2, color, lw, dash = p
            lwp = max(1, round(lw * scale))
            if dash:
                dashed(x1 * scale, y1 * scale, x2 * scale, y2 * scale, color, lwp, dash)
            else:
                g.line([(x1 * scale, y1 * scale), (x2 * scale, y2 * scale)], fill=color, width=lwp)
        elif p[0] == "circle":
            _, cx, cy, r, fill, stroke, lw = p
            g.ellipse([(cx - r) * scale, (cy - r) * scale, (cx + r) * scale, (cy + r) * scale], fill=fill,
                      outline=stroke, width=max(1, round(lw * scale)) if stroke else 0)
        elif p[0] == "polyfill":
            _, pts, fill = p
            g.polygon([(a * scale, b * scale) for a, b in pts], fill=fill)
        elif p[0] == "poly":
            _, pts, color, lw = p
            g.line([(a * scale, b * scale) for a, b in pts], fill=color, width=max(1, round(lw * scale)), joint="curve")
        else:
            _, x, y, t, size, bold, color, align = p
            key = (round(size * scale), bold)
            if key not in fonts:
                fonts[key] = _font(*key)
            f = fonts[key]
            tw = g.textlength(t, font=f)
            X = x * scale - (tw / 2 if align == "center" else tw if align == "right" else 0)
            g.text((X, y * scale), t, fill=color, font=f, anchor="ls")
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()


# ------------------------------------------------------------------ guardar y sincronizar
DRIVE_DIR = "Diseños de ensayos"


class DesignStore:
    """Los diseños en el teléfono: un JSON por diseño (data/disenos/<uid>.json). Borrar deja una
    marca («deleted») para que el borrado también llegue a Drive y a la web."""

    def __init__(self, folder: str):
        import os
        self.dir = folder
        os.makedirs(folder, exist_ok=True)

    def _path(self, uid: str) -> str:
        import os
        return os.path.join(self.dir, f"{uid}.json")

    def all(self, deleted: bool = False) -> list[dict]:
        import os
        out = []
        for n in sorted(os.listdir(self.dir)):
            if n.endswith(".json"):
                try:
                    with open(os.path.join(self.dir, n), encoding="utf-8") as f:
                        d = json.load(f)
                except (OSError, ValueError):
                    continue
                if deleted or not d.get("deleted"):
                    out.append(d if d.get("deleted") else normalize(d))
        out.sort(key=lambda d: d.get("updated", ""), reverse=True)
        return out

    def get(self, uid: str) -> dict | None:
        try:
            with open(self._path(uid), encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return None
        return None if d.get("deleted") else normalize(d)

    def save(self, d: dict, touch: bool = True) -> dict:
        import os
        if touch:
            d["updated"] = now()
            d["dirty"] = True
        tmp = self._path(d["uid"]) + ".part"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, self._path(d["uid"]))
        return d

    def add_bundled(self, folder: str) -> int:
        """Diseños incluidos con la app (assets/disenos/*.json): se agregan una vez. Si el
        usuario lo borró después (queda la marca de borrado), no vuelve."""
        import os
        n = 0
        if not os.path.isdir(folder):
            return 0
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".json"):
                continue
            try:
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    d = json.load(f)
            except (OSError, ValueError):
                continue
            if not d.get("uid") or os.path.exists(self._path(d["uid"])):
                continue
            d["dirty"] = True                        # sube a Drive (y llega a la web) al sincronizar
            self.save(normalize(d), touch=False)
            n += 1
        return n

    def delete(self, uid: str) -> None:
        self.save({"uid": uid, "deleted": True})

    def sync(self, drive) -> dict:
        """Junta con Drive («AeonCrop/Diseños de ensayos/<uid>.json», igual que la web): gana el
        más reciente.
        drive: DriveBackup (o algo con root_id, _folder, _call y _download)."""
        import urllib.parse
        from drive_backup import API, UPLOAD
        drive.root_id()                         # (ordena la carpeta «AeonCrop» si es la antigua)
        folder = drive._folder(DRIVE_DIR, drive._folder("AeonCrop", None))
        remote, token = {}, None
        while True:
            params = {"q": f"'{folder}' in parents and trashed=false", "fields": "nextPageToken, files(id, name)",
                      "pageSize": "1000", "spaces": "drive"}
            if token:
                params["pageToken"] = token
            res = drive._call("GET", f"{API}?" + urllib.parse.urlencode(params))
            for f in res.get("files", []):
                if f["name"].endswith(".json"):
                    remote[f["name"][:-5]] = f["id"]
            token = res.get("nextPageToken")
            if not token:
                break
        local = {d["uid"]: d for d in self.all(deleted=True)}
        got = sent = 0
        for uid, fid in remote.items():
            try:
                r = json.loads(drive._download(fid))
            except Exception:  # noqa: BLE001
                continue
            mine = local.get(uid)
            if mine is None or (r.get("updated", "") > mine.get("updated", "")):
                r.pop("dirty", None)
                self.save(r, touch=False)
                local[uid] = r
                got += 1
            elif mine.get("dirty") or mine.get("updated", "") > r.get("updated", ""):
                mine["dirty"] = True
        for uid, d in local.items():
            if not d.get("dirty") and uid in remote:
                continue
            body = dict(d)
            body.pop("dirty", None)
            data = json.dumps(body, ensure_ascii=False).encode()
            import uuid as _u
            b = _u.uuid4().hex
            meta = {"name": f"{uid}.json"} if uid in remote else {"name": f"{uid}.json", "parents": [folder]}
            payload = (f"--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode()
                       + json.dumps(meta).encode() + f"\r\n--{b}\r\nContent-Type: application/json\r\n\r\n".encode()
                       + data + f"\r\n--{b}--\r\n".encode())
            url = UPLOAD.replace("/files?", f"/files/{remote[uid]}?") if uid in remote else UPLOAD
            drive._call("PATCH" if uid in remote else "POST", url, payload, f"multipart/related; boundary={b}")
            d["dirty"] = False
            self.save(d, touch=False)
            sent += 1
        return {"bajados": got, "subidos": sent}


# ------------------------------------------------------------------ desde Plantas
def from_plant_trial(trial: dict, codes: dict | None = None) -> dict:
    """Diseño a partir de un ensayo de Plantas (assets/plantas/NV.json: hoyo por hoyo). Los saltos
    entre hoyos más largos que la distancia de plantación son drenajes."""
    sp = float(trial.get("spacing") or .7)
    d = new_design(trial.get("name") or trial.get("code") or "Ensayo", trial.get("predio") or "", sp, 0)
    codes = codes or {}
    reps = sorted({h[4] for r in trial["rows"] for h in r["holes"] if h[4]})
    d["reps"] = [{"name": f"Bloque {b}"} for b in reps]
    d["term"] = "var"                          # Plantas: ensayos de variedades
    d["color_by"] = "rep" if len(reps) > 1 else "trat"
    rep_ix = {b: i for i, b in enumerate(reps)}

    def code_of(var):
        if var in codes:
            return codes[var]
        if var.startswith("#"):
            return var[1:]
        words = [w for w in var.replace("-", " ").split() if w]
        return "".join(w[0] for w in words[:2]).upper() if len(words) > 1 else var[:2].upper()

    for r in trial["rows"]:
        items: list[dict] = []
        prev = None
        for num, pos, kind, var, blk, _n in r["holes"]:
            if prev is not None and pos - prev > sp * 1.3:                     # drenaje
                items.append({"t": "drain", "m": round(pos - prev - sp, 2), "small": pos - prev - sp < 1})
            prev = pos
            if kind in ("planta", "falla", "replante", "muerta", "eliminada") and var:
                code = code_of(var)
                add_treatment(d, code, f"Código {var[1:]}" if var.startswith("#") else var)
                last = items[-1] if items else None
                key = (code, rep_ix.get(blk, 0))
                if last and last["t"] == "plot" and (last["code"], last["rep"]) == key and \
                        last.get("note", "") == ("eliminada" if kind == "eliminada" else ""):
                    last["holes"] += 1
                    last["plants"] += kind in ("planta", "replante")
                else:
                    items.append({"t": "plot", "code": code, "rep": key[1], "holes": 1,
                                  "plants": int(kind in ("planta", "replante")),
                                  **({"note": "eliminada"} if kind == "eliminada" else {})})
            else:
                last = items[-1] if items else None
                if last and last["t"] == "gap":
                    last["holes"] += 1
                else:
                    items.append({"t": "gap", "kind": "vacio", "holes": 1})
        if items and items[0]["t"] == "gap" and items[0]["holes"] == 1:   # el primer medio hoyo
            pass
        d["rows"].append({"name": f"Hilera {r.get('field_n') or r.get('label')}", "items": items})
    return normalize(d)


# ------------------------------------------------------------------ ejemplo
def sample_amanecer() -> dict:
    """El Amanecer (NV): el plano de referencia, armado con este modelo."""
    P = lambda code, rep, n, holes=None: {"t": "plot", "code": code, "rep": rep, "holes": holes or n, "plants": n}  # noqa: E731
    V = lambda n=2: {"t": "gap", "kind": "vacio", "holes": n}  # noqa: E731
    D = lambda small=False: {"t": "drain", "m": 1.5, "small": small}  # noqa: E731
    h1 = [P("CH", 0, 43), D(), P("CH", 0, 8), V(), P("31", 0, 50, 76), V(), P("W", 0, 20, 30), D(True),
          P("W", 0, 30, 48), D(), P("11", 0, 50, 62), V(), {"t": "gap", "kind": "vacio", "holes": 37},
          V(), P("M", 0, 50, 76), V(), P("M", 1, 53, 82), D(), P("24", 1, 55, 78), V(), P("CH", 1, 33), D(),
          P("CH", 1, 19, 30), V(), P("W", 1, 50, 76), V(), P("31", 1, 6, 8)]
    h2 = [P("11", 2, 41), D(), P("11", 2, 9, 16), V(), P("W", 2, 50, 77), V(), P("81", 2, 52, 77), D(),
          P("M", 2, 51, 55), V(), P("24", 2, 2, 4), D(True), P("24", 2, 37, 50), D(True), P("24", 2, 12, 16),
          V(), P("55", 2, 50, 77), V(), P("31", 2, 50, 77), D(), P("CH", 2, 51, 76), V(),
          P("L", 2, 24, 72), D(), P("11", 1, 10, 14), D(True), P("11", 1, 40, 60), V(), P("31", 1, 47, 74)]
    d = new_design("El Amanecer", "Nuevas variedades · hoyos a 0,70 m", .7)
    d["color_by"] = "rep"
    d["reps"] = [{"name": "Bloque 1", "style": "solid", "color": "#2E9E7A"},
                 {"name": "Bloque 2", "style": "dashed", "color": "#B5533C"},
                 {"name": "Bloque 3", "style": "dotted", "color": "#5B5FC7"}]
    for code, name in (("CH", "Cascade Harvest"), ("W", "Wakefield"), ("M", "Meeker"), ("L", "Lagorai"),
                       ("11", ""), ("31", ""), ("24", ""), ("81", ""), ("55", "")):
        add_treatment(d, code, name)
    d["rows"][0]["items"], d["rows"][1]["items"] = h1, h2
    d["notes"] = "CH Cascade Harvest · W Wakefield · M Meeker · L Lagorai"
    return normalize(d)
