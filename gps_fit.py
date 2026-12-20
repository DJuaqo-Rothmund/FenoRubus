"""Seguimiento GPS de ensayos: marcas tomadas caminando y ajuste del diseño a ellas.

Cada marca es un punto conocido del diseño (inicio o fin de una hilera) medido en terreno:
la posición es el PROMEDIO de muchas lecturas del GPS tomadas quieto en el punto (las
lecturas sueltas del teléfono varían 3-5 m; promediadas bajan a ~1-2 m, y con un receptor
externo con corrección RTK llegan a centímetros).

Con las marcas se ajusta el ensayo: dónde empieza, hacia dónde corre (rumbo), cuánto miden
de verdad las hileras (k = largo real / largo del diseño) y la distancia entre hileras.
"""
from __future__ import annotations

import math
import time

import trial_design as T

M_LAT = T.M_LAT
ENDS = ("head", "tail")              # inicio (cabecera) y fin (pie) de la hilera
END_NAME = {"head": "Inicio", "tail": "Fin"}


# ------------------------------------------------------------------ promedio de lecturas
def average(fixes: list[tuple]) -> dict | None:
    """fixes: [(lat, lon, precisión_m, t_segundos)] → posición promedio y su precisión.

    Pondera cada lectura por 1/precisión², descarta las que se alejan mucho de la mediana
    (saltos del GPS) y estima la precisión con honestidad: las lecturas seguidas del GPS
    no son independientes (el error cambia lento), así que se cuenta ~1 lectura útil cada
    3 s, y nunca se promete menos que la dispersión real de las lecturas.
    """
    fx = [f for f in fixes if f and f[2] and f[2] > 0]
    if not fx:
        return None
    lat0 = sorted(f[0] for f in fx)[len(fx) // 2]
    lon0 = sorted(f[1] for f in fx)[len(fx) // 2]
    kx = M_LAT * math.cos(math.radians(lat0))
    loc = [((f[1] - lon0) * kx, (f[0] - lat0) * M_LAT, f[2], f[3] if len(f) > 3 else 0) for f in fx]
    med_acc = sorted(f[2] for f in loc)[len(loc) // 2]
    keep = [f for f in loc if math.hypot(f[0], f[1]) <= max(3.0, 2.5 * med_acc) and f[2] <= max(3 * med_acc, 5)]
    keep = keep or loc
    w = [1 / max(f[2], .3) ** 2 for f in keep]
    sw = sum(w)
    e = sum(f[0] * wi for f, wi in zip(keep, w)) / sw
    n = sum(f[1] * wi for f, wi in zip(keep, w)) / sw
    spread = math.sqrt(sum(((f[0] - e) ** 2 + (f[1] - n) ** 2) * wi for f, wi in zip(keep, w)) / sw)
    ts = [f[3] for f in keep]
    dur = (max(ts) - min(ts)) if len(ts) > 1 else 0
    n_eff = max(1.0, min(len(keep), 1 + dur / 3.0))
    best = min(f[2] for f in keep)
    acc = max(math.sqrt(1 / sw) * math.sqrt(len(keep) / n_eff), spread / math.sqrt(n_eff), best / 4, .02)
    return {"lat": lat0 + n / M_LAT, "lon": lon0 + e / kx, "acc": round(acc, 2), "n": len(keep),
            "dropped": len(loc) - len(keep), "spread": round(spread, 2), "secs": round(dur, 1)}


# ------------------------------------------------------------------ marcas del diseño
def targets(d: dict) -> list[dict]:
    """Los puntos que se pueden marcar: inicio y fin de cada hilera (u, v en metros)."""
    d = T.normalize(d)
    out = []
    for i, row in enumerate(d["rows"]):
        L = T.row_length(row, d["spacing"])
        if L <= 0:
            continue
        for end in ENDS:
            out.append({"key": f"{i}:{end}", "row": i, "end": end, "row_name": row["name"],
                        "label": f"{END_NAME[end]} · {row['name']}", "u": 0.0 if end == "head" else L,
                        "v": i * d["row_gap"]})
    return out


def marks(d: dict) -> dict:
    """{clave: marca} guardadas en el diseño (d["gps"]["marks"])."""
    return {m["key"]: m for m in ((d.get("gps") or {}).get("marks") or []) if m.get("key")}


def set_mark(d: dict, key: str, avg: dict | None) -> None:
    """Guarda (o quita, con avg=None) la marca `key` en el diseño."""
    g = d.setdefault("gps", {})
    ms = [m for m in (g.get("marks") or []) if m.get("key") != key]
    if avg:
        ms.append({"key": key, "lat": round(avg["lat"], 8), "lon": round(avg["lon"], 8), "acc": avg.get("acc"),
                   "n": avg.get("n", 1), "t": avg.get("t") or time.strftime("%Y-%m-%dT%H:%M:%S")})
    g["marks"] = sorted(ms, key=lambda m: (int(m["key"].split(":")[0]), m["key"]))


def nudge(d: dict, key: str, de: float, dn: float) -> None:
    """Corre una marca (de, dn) metros al este/norte (corrección fina a mano)."""
    m = marks(d).get(key)
    if not m:
        return
    m = dict(m)
    m["lat"] += dn / M_LAT
    m["lon"] += de / (M_LAT * math.cos(math.radians(m["lat"])))
    m["edited"] = True
    set_mark(d, key, None)
    d["gps"]["marks"].append(m)
    d["gps"]["marks"].sort(key=lambda x: (int(x["key"].split(":")[0]), x["key"]))


# ------------------------------------------------------------------ ajuste
def _procrustes(P, Q, W):
    """Rotación + traslación (sin escala) que lleva P (diseño) a Q (terreno). → (ang, tx, ty)."""
    sw = sum(W)
    pc = (sum(p[0] * w for p, w in zip(P, W)) / sw, sum(p[1] * w for p, w in zip(P, W)) / sw)
    qc = (sum(q[0] * w for q, w in zip(Q, W)) / sw, sum(q[1] * w for q, w in zip(Q, W)) / sw)
    a = b = 0.0
    for p, q, w in zip(P, Q, W):
        px, py, qx, qy = p[0] - pc[0], p[1] - pc[1], q[0] - qc[0], q[1] - qc[1]
        a += w * (px * qx + py * qy)
        b += w * (px * qy - py * qx)
    ang = math.atan2(b, a)
    c, s = math.cos(ang), math.sin(ang)
    return ang, qc[0] - (c * pc[0] - s * pc[1]), qc[1] - (s * pc[0] + c * pc[1])


def fit(d: dict, ms: dict | None = None, side: int | None = None) -> dict | None:
    """Ajusta el ensayo a sus marcas GPS.

    Devuelve {"geo": {lat, lon, bearing, side, k}, "row_gap", "rms", "res": {clave: m},
    "solved": [...qué se pudo calcular]} o None sin marcas.
    Con 1 marca: solo se traslada (rumbo actual). Con 2+ en una hilera: también el rumbo
    y el largo real. Con hileras distintas: también la distancia entre hileras y el lado.
    """
    d = T.normalize(d)
    ms = ms if ms is not None else marks(d)
    tg = {t["key"]: t for t in targets(d)}
    pts = [(tg[k], m) for k, m in ms.items() if k in tg]
    if not pts:
        return None
    lat0 = sum(m["lat"] for _t, m in pts) / len(pts)
    lon0 = sum(m["lon"] for _t, m in pts) / len(pts)
    kx = M_LAT * math.cos(math.radians(lat0))
    Q = [((m["lon"] - lon0) * kx, (m["lat"] - lat0) * M_LAT) for _t, m in pts]
    W = [1 / max(float(m.get("acc") or 3), .05) ** 2 for _t, m in pts]
    us, rows = [t["u"] for t, _m in pts], [t["row"] for t, _m in pts]
    cur = d["geo"] or {"bearing": T.default_bearing(d), "side": T.default_side(d, T.default_bearing(d))}
    solve_rot = len(set(us)) > 1 or len(set(rows)) > 1
    solve_k = len(set(us)) > 1
    solve_gap = len(set(rows)) > 1
    k, gap = float(cur.get("k", 1.0)), d["row_gap"]
    best = None
    for sd in ([side] if side else ([1, -1] if solve_gap else [cur.get("side", 1)])):
        kk, gg = k, gap
        for _it in range(30):
            # diseño en metros: x = este, y = norte con rumbo 0 (u hacia el norte, v hacia el este*lado)
            P = [(sd * t["row"] * gg, kk * t["u"]) for t, _m in pts]
            if solve_rot:
                ang, tx, ty = _procrustes(P, Q, W)
            else:
                ang = -math.radians(cur["bearing"])
                c, s = math.cos(ang), math.sin(ang)
                sw = sum(W)
                tx = sum((q[0] - (c * p[0] - s * p[1])) * w for p, q, w in zip(P, Q, W)) / sw
                ty = sum((q[1] - (s * p[0] + c * p[1])) * w for p, q, w in zip(P, Q, W)) / sw
            if not (solve_k or solve_gap):
                break
            # con la rotación fija: el largo real (k) y la distancia entre hileras (gg)
            c, s = math.cos(ang), math.sin(ang)
            loc = [(c * (q[0] - tx) + s * (q[1] - ty), -s * (q[0] - tx) + c * (q[1] - ty)) for q in Q]
            if solve_k:
                num = sum(w * t["u"] * l[1] for (t, _m), l, w in zip(pts, loc, W))
                den = sum(w * t["u"] ** 2 for (t, _m), w in zip(pts, W))
                kk = min(1.5, max(.67, num / den)) if den else kk
            if solve_gap:
                num = sum(w * sd * t["row"] * l[0] for (t, _m), l, w in zip(pts, loc, W))
                den = sum(w * t["row"] ** 2 for (t, _m), w in zip(pts, W))
                gg = min(10.0, max(.5, num / den)) if den else gg
        c, s = math.cos(ang), math.sin(ang)
        P = [(sd * t["row"] * gg, kk * t["u"]) for t, _m in pts]
        res = {}
        for (t, _m), p, q in zip(pts, P, Q):
            res[t["key"]] = round(math.hypot(c * p[0] - s * p[1] + tx - q[0], s * p[0] + c * p[1] + ty - q[1]), 2)
        rms = math.sqrt(sum(r ** 2 for r in res.values()) / len(res))
        if best is None or rms < best["rms"] - 1e-6:
            # el origen (u=0, v=0) en terreno y el rumbo de las hileras (u) desde el norte
            bearing = (-math.degrees(ang)) % 360
            best = {"geo": {"lat": lat0 + ty / M_LAT, "lon": lon0 + tx / kx, "bearing": round(bearing, 3),
                            "side": sd, **({"k": round(kk, 4)} if solve_k else ({"k": k} if k != 1 else {}))},
                    "row_gap": round(gg, 3), "rms": round(rms, 2), "res": res,
                    "solved": ["posición"] + (["rumbo"] if solve_rot else []) + (["largo real"] if solve_k else [])
                    + (["distancia entre hileras"] if solve_gap else [])}
    return best


def apply(d: dict, result: dict) -> None:
    """Deja el ensayo ubicado según el ajuste GPS (reemplaza la ubicación anterior)."""
    d["geo"] = dict(result["geo"])
    d["row_gap"] = result["row_gap"]
    d.pop("field", None)                 # ya no sigue las hileras del plano: manda el GPS
    d.pop("map_off", None)
    g = d.setdefault("gps", {})
    g["fit"] = {"rms": result["rms"], "solved": result["solved"], "t": time.strftime("%Y-%m-%dT%H:%M:%S")}


def predicted(d: dict, key: str) -> tuple[float, float] | None:
    """Dónde debería estar el punto `key` según la ubicación actual del ensayo (para guiar)."""
    d = T.normalize(d)
    if not d["geo"]:
        return None
    t = {x["key"]: x for x in targets(d)}.get(key)
    return T.to_latlon(d["geo"], t["u"], t["v"]) if t else None


def distance_m(lat1, lon1, lat2, lon2) -> float:
    kx = M_LAT * math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot((lon2 - lon1) * kx, (lat2 - lat1) * M_LAT)


def bearing_deg(lat1, lon1, lat2, lon2) -> float:
    kx = M_LAT * math.cos(math.radians((lat1 + lat2) / 2))
    return math.degrees(math.atan2((lon2 - lon1) * kx, (lat2 - lat1) * M_LAT)) % 360
