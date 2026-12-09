"""
cosecha.py
==========
Calendario de cosecha (PhenoRubus): el día que pasa la máquina por las hileras de cada ensayo y
cuándo le toca de nuevo (cada 2 a 3 días). Lo mismo en la app y en la web (web/cosecha.js).

Un ensayo («sitio») es un JSON con sus pasadas:

    {"uid", "name", "color", "rows": "669-672", "place", "sector", "riego",
     "every_min": 2, "every_max": 3, "notes", "design": uid del diseño (opcional),
     "passes": [{"uid", "date": "2026-12-09", "note", "updated", "deleted"}],
     "updated", "deleted"}

* Una pasada anotada = la máquina pasó ese día (confirmada).
* Próxima pasada: entre la última + every_min y la última + every_max días.
* Estado de hoy: sin pasadas · espera · mañana · toca (dentro de la ventana) · atrasada.

En Drive: «AeonCrop/PhenoRubus/Calendario de cosecha/<uid>.json». Al sincronizar se juntan
las dos versiones (pasadas por uid; gana la edición más reciente), así nada se pierde aunque se
anote a la vez en el teléfono y en la web.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import uuid

DRIVE_DIR = "Calendario de cosecha"
COLORS = ["#C0392B", "#2E86C1", "#27AE60", "#D68910", "#8E44AD", "#16A085", "#D35400", "#C2185B",
          "#5D6D7E", "#7D6608"]
EVERY_MIN, EVERY_MAX = 2, 3
DAYS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
          "octubre", "noviembre", "diciembre"]

_last = [""]


def now() -> str:
    """Hora de la edición en UTC (como la web), siempre creciente."""
    t = _dt.datetime.now(_dt.timezone.utc).replace(tzinfo=None)
    ts = t.isoformat(timespec="milliseconds")
    while ts <= _last[0]:
        t += _dt.timedelta(milliseconds=1)
        ts = t.isoformat(timespec="milliseconds")
    _last[0] = ts
    return ts


def new_uid() -> str:
    return uuid.uuid4().hex[:12]


def _date(v) -> _dt.date | None:
    if isinstance(v, _dt.date):
        return v
    try:
        return _dt.date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None


def normalize(s: dict, i: int = 0) -> dict:
    s = dict(s or {})
    s.setdefault("uid", new_uid())
    s["name"] = str(s.get("name") or "Ensayo").strip()
    s["color"] = s.get("color") or COLORS[i % len(COLORS)]
    for k in ("rows", "place", "sector", "riego", "notes", "design"):
        s[k] = str(s.get(k) or "").strip()
    lo = int(s.get("every_min") or EVERY_MIN)
    hi = int(s.get("every_max") or EVERY_MAX)
    s["every_min"], s["every_max"] = max(1, min(lo, hi)), max(1, lo, hi)
    out = []
    for p in s.get("passes") or []:
        p = dict(p)
        d = _date(p.get("date"))
        if not d:
            continue
        p["date"] = d.isoformat()
        p.setdefault("uid", new_uid())
        p["note"] = str(p.get("note") or "")
        p.setdefault("updated", "")
        p["deleted"] = bool(p.get("deleted"))
        out.append(p)
    out.sort(key=lambda p: (p["date"], p["updated"]))
    s["passes"] = out
    s.setdefault("updated", "")
    s["deleted"] = bool(s.get("deleted"))
    return s


def new_site(name: str, color: str = "", **kw) -> dict:
    s = normalize({"name": name, "color": color, **kw})
    s["updated"] = now()
    return s


def add_pass(s: dict, day, note: str = "") -> dict:
    """La máquina pasó ese día (si ya estaba anotado, no se repite)."""
    d = _date(day)
    for p in s["passes"]:
        if p["date"] == d.isoformat() and not p["deleted"]:
            return p
    p = {"uid": new_uid(), "date": d.isoformat(), "note": note, "updated": now(), "deleted": False}
    s["passes"].append(p)
    s["passes"].sort(key=lambda p: (p["date"], p["updated"]))
    s["updated"] = now()
    return p


def remove_pass(s: dict, puid: str) -> None:
    for p in s["passes"]:
        if p["uid"] == puid:
            p["deleted"] = True
            p["updated"] = now()
    s["updated"] = now()


def pass_dates(s: dict) -> list[_dt.date]:
    return sorted({_date(p["date"]) for p in s.get("passes", []) if not p.get("deleted")})


def last_pass(s: dict) -> _dt.date | None:
    ds = pass_dates(s)
    return ds[-1] if ds else None


def next_window(s: dict) -> tuple[_dt.date, _dt.date] | None:
    last = last_pass(s)
    if not last:
        return None
    return last + _dt.timedelta(days=s["every_min"]), last + _dt.timedelta(days=s["every_max"])


def _fmt(d: _dt.date) -> str:
    return f"{DAYS[d.weekday()]} {d.day}"


def status(s: dict, today: _dt.date | None = None) -> dict:
    """Qué le toca hoy: kind = none | wait | soon | due | late, y un texto corto."""
    today = today or _dt.date.today()
    w = next_window(s)
    if not w:
        return {"kind": "none", "text": "Sin pasadas anotadas", "start": None, "end": None, "days": None}
    a, b = w
    last = last_pass(s)
    ago = (today - last).days
    since = "hoy" if ago == 0 else "ayer" if ago == 1 else f"hace {ago} días"
    if today > b:
        late = (today - b).days
        return {"kind": "late", "start": a, "end": b, "days": -late,
                "text": f"Atrasada: debía pasar {_fmt(a)}–{_fmt(b)} (última {since})"}
    if a <= today <= b:
        return {"kind": "due", "start": a, "end": b, "days": 0,
                "text": f"Toca pasar hoy{' o mañana' if today < b else ''} (última {since})"}
    days = (a - today).days
    kind = "soon" if days <= 1 else "wait"
    when = "mañana" if days == 1 else f"en {days} días"
    return {"kind": kind, "start": a, "end": b, "days": days,
            "text": f"Próxima: {_fmt(a)}–{_fmt(b)} ({when}) · última {since}"}


def month_marks(sites: list[dict], year: int, month: int) -> dict:
    """{fecha: [(uid, "pass" | "next")]} del mes: las pasadas hechas y la ventana de la próxima
    (solo la que viene después de la última pasada)."""
    first = _dt.date(year, month, 1)
    last = (first.replace(day=28) + _dt.timedelta(days=4)).replace(day=1) - _dt.timedelta(days=1)
    out: dict = {}
    for s in sites:
        for d in pass_dates(s):
            if first <= d <= last:
                out.setdefault(d, []).append((s["uid"], "pass"))
        w = next_window(s)
        if w:
            d = w[0]
            while d <= w[1]:
                if first <= d <= last:
                    out.setdefault(d, []).append((s["uid"], "next"))
                d += _dt.timedelta(days=1)
    return out


def month_grid(year: int, month: int) -> list[list[_dt.date | None]]:
    """Semanas (lunes a domingo) del mes; None fuera del mes."""
    first = _dt.date(year, month, 1)
    start = first - _dt.timedelta(days=first.weekday())
    weeks = []
    d = start
    while True:
        wk = []
        for _ in range(7):
            wk.append(d if d.month == month else None)
            d += _dt.timedelta(days=1)
        weeks.append(wk)
        if d.month != month:
            break
    return weeks


def reminders(sites: list[dict], today: _dt.date | None = None) -> list[tuple[dict, dict]]:
    """Ensayos a los que la máquina llega pronto (mañana), hoy o con atraso: para el mapa."""
    today = today or _dt.date.today()
    out = []
    for s in sites:
        st = status(s, today)
        if st["kind"] in ("soon", "due", "late"):
            out.append((s, st))
    order = {"late": 0, "due": 1, "soon": 2}
    out.sort(key=lambda x: (order[x[1]["kind"]], x[0]["name"]))
    return out


def reminder_label(s: dict, st: dict) -> str:
    return s["name"] + {"late": " · atrasada", "due": " · toca hoy", "soon": " · mañana"}[st["kind"]]


def map_flags(sites: list[dict], plan: dict, names=(), today=None) -> dict:
    """{id del sector: [(texto, color)]} con los recordatorios de cosecha ubicados en el predio."""
    import trial_design as T
    rem = reminders(sites, today)
    by = T.designs_by_sector([s for s, _ in rem], plan, names)
    st_of = {s["uid"]: st for s, st in rem}
    return {sid: [(reminder_label(s, st_of[s["uid"]]), s["color"]) for s in ss] for sid, ss in by.items()}


# ------------------------------------------------------------------ juntar versiones
def merge(a: dict | None, b: dict | None) -> dict:
    """Junta dos versiones del mismo ensayo: los datos del ensayo, de la más reciente; las
    pasadas, todas (por uid, gana su edición más reciente)."""
    if not a:
        return normalize(b)
    if not b:
        return normalize(a)
    a, b = normalize(a), normalize(b)
    base = dict(a if a["updated"] >= b["updated"] else b)
    ps = {}
    for p in a["passes"] + b["passes"]:
        cur = ps.get(p["uid"])
        if cur is None or p["updated"] > cur["updated"]:
            ps[p["uid"]] = p
    base["passes"] = sorted(ps.values(), key=lambda p: (p["date"], p["updated"]))
    base["updated"] = max(a["updated"], b["updated"])
    base.pop("dirty", None)
    return base


def _same(a: dict, b: dict) -> bool:
    strip = lambda d: {k: v for k, v in d.items() if k != "dirty"}       # noqa: E731
    return json.dumps(strip(normalize(a)), sort_keys=True) == json.dumps(strip(normalize(b)), sort_keys=True)


# ------------------------------------------------------------------ en el teléfono
class Store:
    """Un JSON por ensayo en data/cosecha/. Borrar deja la marca para que llegue a Drive."""

    def __init__(self, folder: str):
        self.dir = folder
        os.makedirs(folder, exist_ok=True)

    def _path(self, uid: str) -> str:
        return os.path.join(self.dir, f"{uid}.json")

    def all(self, deleted: bool = False) -> list[dict]:
        out = []
        for n in sorted(os.listdir(self.dir)):
            if not n.endswith(".json"):
                continue
            try:
                with open(os.path.join(self.dir, n), encoding="utf-8") as f:
                    s = json.load(f)
            except (OSError, ValueError):
                continue
            if deleted or not s.get("deleted"):
                out.append(s if s.get("deleted") else normalize(s))
        out.sort(key=lambda s: s.get("name", "").lower())
        return out

    def get(self, uid: str) -> dict | None:
        try:
            with open(self._path(uid), encoding="utf-8") as f:
                s = json.load(f)
        except (OSError, ValueError):
            return None
        return None if s.get("deleted") else normalize(s)

    def save(self, s: dict, touch: bool = True) -> dict:
        if touch:
            s["updated"] = now()
            s["dirty"] = True
        tmp = self._path(s["uid"]) + ".part"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False)
        os.replace(tmp, self._path(s["uid"]))
        return s

    def delete(self, uid: str) -> None:
        self.save({"uid": uid, "deleted": True, "passes": []})

    def sync(self, drive) -> dict:
        """Junta con Drive. drive: DriveBackup (root_id, _folder, _call, _download)."""
        import urllib.parse
        import uuid as _u
        from drive_backup import API, UPLOAD
        folder = drive._folder(DRIVE_DIR, drive.root_id())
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
        local = {s["uid"]: s for s in self.all(deleted=True)}
        got = sent = 0
        for uid in sorted(set(remote) | set(local)):
            mine = local.get(uid)
            theirs = None
            if uid in remote:
                try:
                    theirs = json.loads(drive._download(remote[uid]))
                except Exception:  # noqa: BLE001
                    continue
            if mine and mine.get("deleted") or theirs and theirs.get("deleted"):
                gone = {"uid": uid, "deleted": True, "passes": [],
                        "updated": max((mine or {}).get("updated", ""), (theirs or {}).get("updated", ""))}
                merged = gone
            else:
                merged = merge(mine, theirs)
            if mine is None or not _same(mine, merged) or mine.get("dirty"):
                self.save(dict(merged), touch=False)
                got += mine is None or not _same(mine, merged)
            if theirs is None or not _same(theirs, merged):
                data = json.dumps(merged, ensure_ascii=False).encode()
                b = _u.uuid4().hex
                meta = {"name": f"{uid}.json"} if uid in remote else {"name": f"{uid}.json", "parents": [folder]}
                payload = (f"--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode()
                           + json.dumps(meta).encode() + f"\r\n--{b}\r\nContent-Type: application/json\r\n\r\n".encode()
                           + data + f"\r\n--{b}--\r\n".encode())
                url = UPLOAD.replace("/files?", f"/files/{remote[uid]}?") if uid in remote else UPLOAD
                drive._call("PATCH" if uid in remote else "POST", url, payload, f"multipart/related; boundary={b}")
                sent += 1
        return {"bajados": got, "subidos": sent}
