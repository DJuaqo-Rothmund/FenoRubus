"""
timeline.py
===========
«Línea de tiempo» de la Vista previa: por variedad (o sector, tratamiento o punto de
fenología, como el informe de días grado), semana a semana:

* el estado BBCH (no retrocede: el mayor visto hasta ahí) y su estadio principal,
* los °C·día acumulados ese día (degree_days.Series, mismo conteo que el informe) y las
  temperaturas de esa semana (media, máxima y mínima),
* la foto de canopia y la de detalle de esa semana (la principal ★; si no hay, la primera).

Lo usan la curva con fotos y el time-lapse. Puro Python (sin Kivy).
"""
from __future__ import annotations

import datetime as _dt

import degree_days as gd
import phenology as ph

COLORS = ["#A8184A", "#2F6B4F", "#C8963E", "#3E6A8A", "#7A4E9E", "#C2593A", "#4F8F8A", "#8A6A4A",
          "#5B6B3A", "#D4779A"]


def _photo(photos: list[dict], kind: str) -> str | None:
    ps = [p for p in photos if p["kind"] == kind]
    if not ps:
        return None
    ps.sort(key=lambda p: (-int(p["is_primary"] or 0), p["captured_at"] or "", p["id"]))
    return ps[0]["path"]


def _week_weather(rows: list[dict], start: _dt.date) -> dict:
    days = {start + _dt.timedelta(days=i) for i in range(7)}
    sel = [r for r in rows if _dt.date.fromisoformat(str(r["day"])[:10]) in days]
    tm = [gd.tmean_of(r) for r in sel]
    tm = [t for t in tm if t is not None]
    hi = [float(r["tmax"]) for r in sel if r.get("tmax") not in (None, "")]
    lo = [float(r["tmin"]) for r in sel if r.get("tmin") not in (None, "")]
    return {"tmean": round(sum(tm) / len(tm), 1) if tm else None,
            "tmax": round(max(hi), 1) if hi else None, "tmin": round(min(lo), 1) if lo else None}


def build(db, season: int, weather_rows: list[dict] | None = None, groups: dict | None = None) -> dict:
    """{"units": [{name, color, frames: [...]}], "gdd": [(día, acumulado)], "total", "last",
    "photos", "has_gdd"}. Cada frame (una semana con estado o con fotos):
    {week, day, code, value, stage, stage_name, gdd, tmean, tmax, tmin, canopy, detail}."""
    weather_rows = weather_rows or []
    series = gd.Series(weather_rows, season)
    if groups is None:
        groups = gd.groups_for(db)[0]
    obs = db.query(
        "SELECT o.id, o.variety_id, o.bbch_code, o.observed_at, w.start_date FROM observations o "
        "JOIN sampling_weeks w ON w.id = o.week_id WHERE w.season = ? AND COALESCE(w.skipped, 0) = 0 "
        "ORDER BY w.start_date, o.id", (season,))
    ids = [o["id"] for o in obs]
    photos: dict[int, list[dict]] = {}
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        for p in db.query(f"SELECT * FROM photos WHERE observation_id IN ({','.join('?' * len(chunk))})", chunk):
            photos.setdefault(p["observation_id"], []).append(p)
    # unidad -> semana -> observaciones de esa semana (en T×R, las repeticiones)
    per: dict[str, dict[str, list[dict]]] = {}
    for o in obs:
        name = groups.get(o["variety_id"])
        if name is None:
            continue
        per.setdefault(name, {}).setdefault(o["start_date"][:10], []).append(o)
    units, n_photos = [], 0
    order = [n for n in dict.fromkeys(groups.values()) if n in per]
    for k, name in enumerate(order):
        frames, best = [], None
        for week in sorted(per[name]):
            os_ = per[name][week]
            codes = [o["bbch_code"] for o in os_ if o["bbch_code"] is not None]
            ps = [p for o in os_ for p in photos.get(o["id"], [])]
            if not codes and not ps:
                continue
            n_photos += len(ps)
            code = max(codes, key=ph.bbch_value) if codes else None
            if code is not None and (best is None or ph.bbch_value(code) >= ph.bbch_value(best)):
                best = code                          # un estado no retrocede
            day = gd._obs_date({**(next((o for o in os_ if o["bbch_code"] is not None), os_[0])),
                                "start_date": week})
            start = _dt.date.fromisoformat(week)
            macro = ph.macro_of(best) if best is not None else None
            frames.append({"week": week, "day": day.isoformat(), "code": best,
                           "value": ph.bbch_value(best) if best is not None else None,
                           "label": ph.code_str(best) if best is not None else "",
                           "stage": macro, "stage_name": ph.MACRO_STAGES.get(macro, "") if macro is not None else "",
                           "gdd": round(series.acc_at(day), 1) if series.days and series.acc_at(day) is not None else None,
                           **_week_weather(weather_rows, start),
                           "canopy": _photo(ps, "canopy"), "detail": _photo(ps, "detail")})
        if frames:
            units.append({"name": name, "color": COLORS[k % len(COLORS)], "frames": frames})
    curve = [(r["day"].isoformat(), round(r["acc"], 1)) for r in series.days[::3]]
    if series.days and (not curve or curve[-1][0] != series.days[-1]["day"].isoformat()):
        curve.append((series.days[-1]["day"].isoformat(), round(series.days[-1]["acc"], 1)))
    return {"season": season, "units": units, "gdd": curve, "total": round(series.total, 1),
            "last": series.last.isoformat() if series.last else None, "photos": n_photos,
            "has_gdd": bool(series.days), "tbase": series.tbase}


def stage_bands(crop_stages: dict | None = None) -> list[tuple[int, float, float, str, str]]:
    """(estadio, BBCH desde, hasta, nombre, color) para las franjas del gráfico."""
    st = crop_stages or ph.MACRO_STAGES
    keys = sorted(st)
    out = []
    for i, m in enumerate(keys):
        hi = keys[i + 1] * 10 if i + 1 < len(keys) else 100
        out.append((m, m * 10, hi, st[m], ph.MACRO_COLORS.get(m, "#CCCCCC")))
    return out


def gdd_at(curve: list[tuple[str, float]], day: str) -> float | None:
    """°C·día acumulados en un día (interpolado entre los puntos de la curva)."""
    if not curve:
        return None
    prev = None
    for d, v in curve:
        if d >= day:
            if prev is None or d == day:
                return v
            d0 = _dt.date.fromisoformat(prev[0])
            f = (_dt.date.fromisoformat(day) - d0).days / max(1, (_dt.date.fromisoformat(d) - d0).days)
            return prev[1] + f * (v - prev[1])
        prev = (d, v)
    return curve[-1][1]
