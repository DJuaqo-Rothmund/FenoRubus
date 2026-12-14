"""Registros rápidos: un dato por parcela tocando el plano del diseño.

Cada tipo de dato («Peso de cosecha (kg)», «Grados Brix (°Bx)»…) es una planilla del módulo
Mediciones del ensayo (una columna con ese nombre y otra de notas): lo anotado aquí queda ahí,
con su fecha exacta, y sale en los informes y en el Excel como cualquier medición. El peso de
cosecha además se suma a la pasada de ese día en el Calendario de cosecha (por parcela).
"""
from __future__ import annotations

import datetime as _dt
import re

# (clave, nombre, unidad)
TYPES = [
    ("peso", "Peso de cosecha", "kg"),
    ("brix", "Grados Brix", "°Bx"),
    ("altura", "Altura de planta", "cm"),
    ("canas", "Número de cañas", ""),
    ("frutos", "Número de frutos", ""),
    ("pfruto", "Peso de fruto", "g"),
    ("calibre", "Calibre de fruto", "mm"),
    ("firmeza", "Firmeza", ""),
    ("vigor", "Vigor (1 a 5)", ""),
]
NOTE = "Nota"
HARVEST = "Peso de cosecha (kg)"


def label(name: str, unit: str = "") -> str:
    """«Peso de cosecha (kg)»: el nombre de la planilla y de su columna."""
    name = re.sub(r"\s+", " ", str(name or "")).strip()
    unit = str(unit or "").strip()
    return f"{name} ({unit})" if unit and not name.endswith(f"({unit})") else name


def labels(custom: list[str] | None = None) -> list[str]:
    """Los tipos de dato: los de siempre y los que el usuario agregó («Otro dato…»)."""
    out = [label(n, u) for _k, n, u in TYPES]
    for c in custom or []:
        c = label(c)
        if c and c not in out:
            out.append(c)
    return out


def parse_value(text):
    """«12,5» → 12.5; un texto que no es número queda como texto; vacío → None."""
    t = str(text if text is not None else "").strip()
    if not t:
        return None
    try:
        x = float(t.replace(",", "."))
        return int(x) if x.is_integer() and "." not in t and "," not in t else round(x, 4)
    except ValueError:
        return t


def fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:g}".replace(".", ",")
    return "" if v is None else str(v)


def sheet(db, lab: str, create: bool = True) -> dict | None:
    """La planilla de Mediciones de ese tipo de dato (se crea la primera vez)."""
    for m in db.list_measures():
        if m["kind"] == "table" and m["name"].strip().lower() == lab.strip().lower():
            cols = list(m["columns"])
            if lab not in cols or NOTE not in cols:                 # la columna del dato y la nota
                db.update_measure(m["id"], columns=[lab] + [c for c in cols if c != lab and c != NOTE] + [NOTE])
                m = db.get_measure(m["id"])
            return m
    if not create:
        return None
    return db.get_measure(db.add_measure(lab, "table", [lab, NOTE]))


def save(db, variety_id: int, lab: str, value, day: _dt.date, note: str = "") -> int:
    """Anota el dato de una parcela ese día. Devuelve el id del registro de Mediciones."""
    if value is None:
        raise ValueError("Escriba el dato.")
    m = sheet(db, lab)
    week = db.week_for_date(day)
    data = {lab: value}
    if note.strip():
        data[NOTE] = note.strip()
    return db.add_entry(m["id"], week["id"], variety_id, data=data, taken_on=day.isoformat())


def records(db, lab: str, day: _dt.date | None = None) -> dict:
    """{id de la parcela: [(fecha, valor, nota, id del registro)]} de ese tipo de dato (de ese día,
    si se indica), del más viejo al más nuevo."""
    m = sheet(db, lab, create=False)
    out: dict = {}
    if m is None:
        return out
    for e in db.list_entries(m["id"]):
        on = e.get("taken_on") or (e.get("created_at") or "")[:10]
        if day is not None and on != day.isoformat():
            continue
        v = (e.get("data") or {}).get(lab)
        if v in (None, ""):
            continue
        out.setdefault(e["variety_id"], []).append((on, v, (e.get("data") or {}).get(NOTE, ""), e["id"]))
    return out


def harvest_into_calendar(site: dict, code: str, rep: int, day: _dt.date, kg) -> bool:
    """Suma el peso de una parcela a la pasada de ese día del Calendario de cosecha (por parcela).
    Si esa pasada ya tenía el peso total o por tratamiento, no se toca (devuelve False)."""
    import cosecha as K
    if not isinstance(kg, (int, float)):
        return False
    p = K.add_pass(site, day)
    if p.get("level") not in (None, "", "parcela") and (p.get("kg") is not None or p.get("kg_by")):
        return False
    by = dict(p.get("kg_by") or {}) if p.get("level") == "parcela" else {}
    key = f"{code}|{rep}"
    by[key] = round(float(by.get(key) or 0) + float(kg), 3)
    K.set_pass_kg(site, p["uid"], "parcela", kg_by=by)
    return True
