"""
field_link.py
=============
Enlace entre el Diseño de ensayos y el módulo Plantas (puro Python, sin Kivy):

* **Ubicar por hileras.** Las hileras del diseño («Hilera 669») se buscan en las hileras
  reales del predio (assets/maps/<predio>_hileras.json, con lo corregido en Plantas): cada
  combinación sector · equipo · tramo (N/S) donde están TODAS es una opción. Elegida, el diseño
  guarda `field = {"predio", "keys": [clave por hilera], "head": N|S|E|O}` y cada hilera se dibuja
  sobre su línea real, desde el extremo de la cabecera (sin girar ni arrastrar nada).
* **Parcelas en el plano del predio** (metros, y hacia el norte): `shapes(d, rows_by_key)`.
* **Datos de Plantas de una parcela**: las plantas de esa hilera dentro de sus metros, con sus
  eventos (enfermedades, plagas, daños…) y sus últimas mediciones.
* **Ensayos de Plantas como diseños** (para verlos en el mismo mapa).
"""
from __future__ import annotations

import math
import re

import trial_design as T

HEADS = ("N", "S", "E", "O")


def row_number(name: str) -> int | None:
    m = re.search(r"\d+", str(name or ""))
    return int(m.group()) if m else None


# ------------------------------------------------------------------ opciones de tramo
def segment_options(d: dict, field_rows: list[dict]) -> list[dict]:
    """Dónde pueden ir las hileras del diseño: [{s, e, ns, keys, L, label}], primero las que
    calzan con el sector y el equipo anotados en el diseño."""
    d = T.normalize(d)
    nums = [row_number(r["name"]) for r in d["rows"]]
    if not nums or any(n is None for n in nums):
        return []
    groups: dict = {}
    for r in field_rows:
        if r.get("hidden"):
            continue
        groups.setdefault((r.get("s"), r.get("e"), r.get("ns") or ""), {}).setdefault(r["n"], r)
    want_e, want_s = T.where(d)
    out = []
    for (s, e, ns), by_n in groups.items():
        if all(n in by_n for n in nums):
            rows = [by_n[n] for n in nums]
            L = sum(float(r.get("L") or 0) for r in rows) / len(rows)
            out.append({"s": s, "e": e, "ns": ns, "keys": [r["key"] for r in rows], "L": round(L, 1),
                        "label": f"Sector {s} · Equipo {e}" + (f" · tramo {ns}" if ns else "") + f" · {T.fmt_m(round(L))} m",
                        "match": (s == want_s) + (e == want_e)})
    out.sort(key=lambda o: (-o["match"], o["e"] or 0, o["s"] or 0, o["ns"]))
    # hileras con su propio sector o equipo (el ensayo cruza sectores): cada una en el suyo
    if any(r.get("sector") or r.get("riego") for r in d["rows"]):
        for ns in sorted({g[2] for g in groups} or {""}):
            keys, Ls, ok, ps = [], [], True, []
            for row, n in zip(d["rows"], nums):
                eq, se = T.row_where(d, row)
                cand = [r for (s, e, ns_), by_n in groups.items() for r in [by_n.get(n)]
                        if r and ns_ == ns and (se is None or s == se) and (eq is None or e == eq)]
                if not cand:
                    ok = False
                    break
                keys.append(cand[0]["key"])
                Ls.append(float(cand[0].get("L") or 0))
                if (se, eq) not in ps:
                    ps.append((se, eq))
            if ok:
                L = sum(Ls) / len(Ls)
                out.insert(0, {"s": ps[0][0], "e": ps[0][1], "ns": ns, "keys": keys, "L": round(L, 1), "match": 3,
                               "label": " / ".join(f"Sector {s} · Equipo {e}" for s, e in ps)
                               + (f" · tramo {ns}" if ns else "") + f" · {T.fmt_m(round(L))} m"})
    return out


def auto_option(d: dict, field_rows: list[dict]) -> dict | None:
    """Dónde ubicar solo un diseño: la opción que calza con su sector y equipo (los de cada
    hilera, si los tiene). Si hay varias (p. ej. tramo norte y sur), la de largo más parecido
    al del diseño. None si nada calza con lo anotado (ahí se elige a mano)."""
    opts = segment_options(d, field_rows)
    nd = T.normalize(d)
    if not opts:
        return None
    best = opts[0]["match"]
    if best < 2:
        return None
    top = [o for o in opts if o["match"] == best]
    ld = max((T.row_length(r, nd["spacing"]) for r in nd["rows"]), default=0)
    return min(top, key=lambda o: abs(o["L"] - ld))


def link(d: dict, option: dict, predio: str, head: str = "") -> dict:
    """Deja el diseño ubicado sobre esas hileras (y con su sector y equipo)."""
    head = head if head in HEADS else (d.get("head") or "N")
    old = d.get("field") or {}
    d["field"] = {"predio": predio, "keys": list(option["keys"]), "head": head,
                  "shift": float(old.get("shift") or 0) if old.get("keys") == option["keys"] else 0.0,
                  "shifts": dict(old.get("shifts") or {}) if old.get("keys") == option["keys"] else {}}
    if old.get("keys") == option["keys"]:            # mismo lugar: conserva el tamaño a mano
        for k in ("size", "sizes"):
            if old.get(k):
                d["field"][k] = old[k]
    if not any(r.get("sector") or r.get("riego") for r in d.get("rows", [])):
        d["sector"], d["riego"] = str(option["s"]), str(option["e"])
    if not d.get("head"):
        d["head"] = head
    return d


# ------------------------------------------------------------------ geometría
def _ends(r: dict, head: str):
    """(cabecera, pie) de una hilera real según dónde está la cabecera."""
    a, b = (r["x0"], r["y0"]), (r["x1"], r["y1"])
    key = {"N": lambda p: p[1], "S": lambda p: -p[1], "E": lambda p: p[0], "O": lambda p: -p[0]}[head]
    return (a, b) if key(a) >= key(b) else (b, a)


def lines(d: dict, rows_by_key: dict) -> list[tuple] | None:
    """Por hilera del diseño: (x, y de la cabecera, ux, uy dirección al pie, largo real)."""
    f = d.get("field") or {}
    keys = f.get("keys") or []
    if len(keys) != len(d.get("rows", [])) or any(k not in rows_by_key for k in keys):
        return None
    out = []
    for k in keys:
        (cx, cy), (px, py) = _ends(rows_by_key[k], f.get("head") or "N")
        L = math.hypot(px - cx, py - cy) or 1.0
        out.append((cx, cy, (px - cx) / L, (py - cy) / L, L))
    return out


def half_width(ls: list[tuple]) -> float:
    """Medio ancho dibujado: una fracción de la distancia entre hileras vecinas (≈3 m)."""
    gaps = []
    for (ax, ay, ux, uy, _), (bx, by, *_r) in zip(ls, ls[1:]):
        gaps.append(abs((bx - ax) * uy - (by - ay) * ux))         # distancia al eje de la anterior
    gaps = [g for g in gaps if .5 < g < 20]
    gap = sorted(gaps)[len(gaps) // 2] if gaps else T.ROW_GAP
    return gap * T.BED / 2


def row_scales(d: dict, ls: list[tuple]) -> list[float]:
    """Por hilera: cuánto se achica el diseño para caber en la hilera real. Si el diseño es más
    largo (p. ej. la distancia entre hoyos anotada es mayor que la real), se ajusta al largo
    real conservando las proporciones; si es más corto, queda igual (puede ocupar solo una parte)."""
    f = d.get("field") or {}
    d = T.normalize(d)
    out = []
    for i, (row, (*_x, L)) in enumerate(zip(d["rows"], ls)):
        pos = T.positions(row, d["spacing"])
        ld = pos[-1][1] if pos else 0.0
        out.append((min(1.0, L / ld) if ld > 0 else 1.0) * row_size(f, i))
    return out


def row_size(f: dict, i: int) -> float:
    """Tamaño a mano (1 = sin cambio): el de todo el ensayo por el de la hilera i."""
    return float(f.get("size") or 1) * float((f.get("sizes") or {}).get(str(i), 1) or 1)


def row_shift(d: dict, i: int) -> float:
    """Metros que se corre la hilera i a lo largo (hacia el pie): el ajuste de todo el ensayo más
    el de esa hilera."""
    f = d.get("field") or {}
    return float(f.get("shift") or 0) + float((f.get("shifts") or {}).get(str(i), 0) or 0)


def set_row(d: dict, i: int, key: str) -> None:
    """Pone la hilera i del diseño sobre otra hilera real (para separar las que están en otro lugar)."""
    keys = list((d.get("field") or {}).get("keys") or [])
    if 0 <= i < len(keys):
        keys[i] = key
        d["field"]["keys"] = keys


def shapes(d: dict, rows_by_key: dict) -> list[dict]:
    """Los tramos de T.footprint sobre las hileras reales: cada uno con «pts» (4 esquinas en
    metros del plano del predio)."""
    ls = lines(d, rows_by_key)
    if not ls:
        return []
    w = half_width(ls)
    ks = row_scales(d, ls)
    out = []
    for sh in T.footprint(d):
        cx, cy, ux, uy, _L = ls[sh["row"]]
        k = ks[sh["row"]]
        mv = row_shift(d, sh["row"])
        px, py = uy, -ux                                            # perpendicular
        p = lambda u, s: (cx + ux * (u * k + mv) + px * w * s, cy + uy * (u * k + mv) + py * w * s)   # noqa: E731
        sh = dict(sh, pts=[p(sh["u0"], -1), p(sh["u1"], -1), p(sh["u1"], 1), p(sh["u0"], 1)],
                  field_key=d["field"]["keys"][sh["row"]])
        out.append(sh)
    return out


def from_south(d: dict, rows_by_key: dict, row_i: int, a: float, b: float) -> tuple[float, float]:
    """Metros desde la cabecera del diseño → metros desde el extremo sur de la hilera real
    (como mide Plantas)."""
    ls = lines(d, rows_by_key)
    if ls:
        k = row_scales(d, ls)[row_i]
        mv = row_shift(d, row_i)
        a, b = a * k + mv, b * k + mv
    r = rows_by_key[d["field"]["keys"][row_i]]
    (cx, cy), (px, py) = _ends(r, d["field"].get("head") or "N")
    south = (r["x0"], r["y0"]) if r["y0"] <= r["y1"] else (r["x1"], r["y1"])
    L = math.hypot(px - cx, py - cy)
    if math.hypot(cx - south[0], cy - south[1]) < 1e-6:            # la cabecera es el extremo sur
        return a, b
    return max(0.0, L - b), max(0.0, L - a)


# ------------------------------------------------------------------ datos de Plantas
MEASURES = (("canas", "Cañas"), ("primocanas", "Primocañas"), ("lat_arriba", "Laterales arriba"),
            ("lat_abajo", "Laterales abajo"), ("largo_lat", "Largo laterales"), ("rend", "Rendimiento"))


def summarize(plants: list[dict], events: list[dict], measures: list[dict]) -> dict:
    """Resumen de las plantas de una parcela: cuántas (vivas, muertas, fallas), eventos por tipo
    y nombre (con el último día) y el promedio de la última medición de cada planta."""
    alive = sum(1 for p in plants if p["kind"] == "planta" and p.get("status") != "muerta")
    dead = sum(1 for p in plants if p.get("status") == "muerta" or p["kind"] == "muerta")
    fails = sum(1 for p in plants if p["kind"] == "falla")
    ev: dict = {}
    for e in events:
        k = (e["kind"], e.get("name") or "")
        cur = ev.setdefault(k, {"kind": e["kind"], "name": e.get("name") or "", "n": 0, "last": "", "plants": set()})
        cur["n"] += 1
        cur["plants"].add(e["plant_id"])
        cur["last"] = max(cur["last"], e["day"])
    last: dict = {}
    for m in measures:
        if m["plant_id"] not in last or m["day"] > last[m["plant_id"]]["day"]:
            last[m["plant_id"]] = m
    avg = {}
    for key, _name in MEASURES:
        vals = [m[key] for m in last.values() if m.get(key) is not None]
        if vals:
            avg[key] = round(sum(vals) / len(vals), 1)
    return {"plants": len([p for p in plants if p["kind"] in ("planta", "muerta", "replante")]), "alive": alive,
            "dead": dead, "fails": fails,
            "events": sorted(({**v, "plants": len(v["plants"])} for v in ev.values()), key=lambda v: (-v["n"], v["kind"])),
            "measured": len(last), "avg": avg, "ids": [p["id"] for p in plants]}


def plants_data(pdb, field_key: str, lo: float, hi: float) -> dict | None:
    """Lo que Plantas sabe de las plantas de esa hilera entre lo y hi metros desde el sur."""
    rows = pdb.query("SELECT id, trial_id FROM plant_rows WHERE field_key=?", (field_key,))
    if not rows:
        return None
    ids = [r["id"] for r in rows]
    q = ",".join("?" * len(ids))
    plants = pdb.query(f"SELECT * FROM plants WHERE row_id IN ({q}) AND pos >= ? AND pos <= ? ORDER BY pos",
                       (*ids, lo - .05, hi + .05))
    if not plants:
        return None
    pid = [p["id"] for p in plants]
    qp = ",".join("?" * len(pid))
    events = pdb.query(f"SELECT * FROM plant_events WHERE plant_id IN ({qp})", tuple(pid))
    measures = pdb.query(f"SELECT * FROM plant_measures WHERE plant_id IN ({qp})", tuple(pid))
    out = summarize(plants, events, measures)
    out["trial_id"] = rows[0]["trial_id"]
    return out


def design_from_trial(t: dict, meta: list[dict], uid: str = "") -> dict:
    """Diseño de un ensayo de Plantas: t = {name, code, predio, spacing, rows: [{label, holes:
    [[hoyo, pos, kind, variedad, bloque, num]…]}]} y meta = [{field_key, field_n}] por hilera."""
    sp = float(t.get("spacing") or .7)
    d = T.from_plant_trial(t)
    for row, r, m in zip(d["rows"], t["rows"], meta):
        row["name"] = f"Hilera {m['field_n']}" if m.get("field_n") else r["label"]
        # el diseño parte en el primer hoyo: se adelanta lo que hay antes (desde el extremo sur)
        first = min((h[1] for h in r["holes"]), default=0) - sp / 2
        if first > .05:
            row["items"].insert(0, {"t": "gap", "kind": "libre", "holes": max(1, round(first / sp))})
    d["uid"] = uid or f"plantas-{t.get('code', '')}"
    d["field"] = {"predio": t.get("predio", ""), "keys": [m["field_key"] for m in meta], "head": "S"}
    d["source"] = "plantas"
    return T.normalize(d)


def design_json(trial_json: str) -> str:
    """Para la web (Pyodide): {trial, meta, uid} → el diseño y sus tramos en metros."""
    import json
    x = json.loads(trial_json)
    d = design_from_trial(x["trial"], x["meta"], x.get("uid", ""))
    return json.dumps({"design": d, "footprint": json.loads(T.footprint_json(json.dumps(d)))}, ensure_ascii=False)


def plant_trial_design(pdb, trial: dict, field_rows_by_key: dict) -> dict | None:
    """Un ensayo de Plantas como diseño (para dibujarlo en el mapa sobre sus hileras reales)."""
    rows = pdb.rows_of(trial["id"])
    if not rows or any(r["field_key"] not in field_rows_by_key for r in rows):
        return None
    t = {"name": trial["name"], "code": trial["code"], "predio": trial.get("predio", ""), "spacing": trial.get("spacing") or .7,
         "rows": [{"label": r["label"], "holes": [[p["hoyo"], p["pos"], p["kind"], p["variety"], p["bloque"], p["num"]]
                                                   for p in pdb.plants_of(r["id"])]} for r in rows]}
    d = design_from_trial(t, [{"field_key": r["field_key"], "field_n": r.get("field_n")} for r in rows])
    d["plant_trial"] = trial["id"]
    return d
