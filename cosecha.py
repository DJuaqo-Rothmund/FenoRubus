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

* Una pasada anotada = la máquina pasó ese día (confirmada). Puede llevar lo cosechado:
  «level» = total (todo el ensayo) | trat (por tratamiento) | parcela (tratamiento × repetición),
  «kg» = el total y «kg_by» = {"T1": 12.5} o {"T1|0": 3.2} (código | índice de repetición).
* Rendimiento = kg ÷ plantas × plantas por hectárea («plants_ha», 4.666), con las plantas del
  diseño enlazado («design»): del ensayo, del tratamiento o de la parcela.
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
PLANTS_HA = 4666.0
LEVELS = ("total", "trat", "parcela")


def _kg(v):
    if v in (None, ""):
        return None
    try:
        x = float(str(v).replace(",", "."))
    except ValueError:
        return None
    return round(x, 3) if x >= 0 else None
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
    s["plants_ha"] = float(s.get("plants_ha") or PLANTS_HA)
    s["plants"] = int(s.get("plants") or 0)                  # sin diseño: plantas del ensayo a mano
    s["no_kg"] = bool(s.get("no_kg"))                        # no se pesa: solo importan las pasadas
    # sin diseño: tratamientos y repeticiones anotados a mano, con las plantas de cada parcela
    s["trats"] = [{"code": str(t.get("code") or "").strip(), "name": str(t.get("name") or "").strip()}
                  for t in (s.get("trats") or []) if str(t.get("code") or "").strip()]
    s["nreps"] = max(0, int(s.get("nreps") or 0))
    s["pparc"] = {str(k): int(v) for k, v in (s.get("pparc") or {}).items() if str(v).strip().isdigit()}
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
        p["maybe"] = bool(p.get("maybe"))           # posible pasada (aún sin confirmar)
        p["level"] = p.get("level") if p.get("level") in LEVELS else "total"
        p["kg"] = _kg(p.get("kg"))
        p["kg_by"] = {str(k): v for k, v in ((k, _kg(v)) for k, v in (p.get("kg_by") or {}).items()) if v is not None}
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
    """La máquina pasó ese día (si ya estaba anotado, no se repite). Confirma la pasada: las
    posibles de esa vuelta (hasta antes de la siguiente) se borran."""
    d = _date(day)
    for p in s["passes"]:
        if p["deleted"] or not p.get("maybe"):
            continue
        pd = _date(p["date"])
        if d - _dt.timedelta(days=s["every_max"]) <= pd < d + _dt.timedelta(days=s["every_min"]):
            p["deleted"], p["updated"] = True, now()
    for p in s["passes"]:
        if p["date"] == d.isoformat() and not p["deleted"]:
            return p
    p = {"uid": new_uid(), "date": d.isoformat(), "note": note, "updated": now(), "deleted": False}
    s["passes"].append(p)
    s["passes"].sort(key=lambda p: (p["date"], p["updated"]))
    s["updated"] = now()
    return p


def add_maybe(s: dict, days) -> list[dict]:
    """Posible pasada: uno o varios días («jue o vie»). La próxima se calcula desde ellos hasta
    que se confirme el día real (add_pass)."""
    out = []
    for day in days:
        d = _date(day)
        if not d:
            continue
        cur = next((p for p in s["passes"] if p["date"] == d.isoformat() and not p["deleted"]), None)
        if cur is not None:
            out.append(cur)
            continue
        p = {"uid": new_uid(), "date": d.isoformat(), "note": "", "updated": now(), "deleted": False, "maybe": True}
        s["passes"].append(p)
        out.append(p)
    s["passes"].sort(key=lambda p: (p["date"], p["updated"]))
    s["updated"] = now()
    return out


def maybe_dates(s: dict) -> list[_dt.date]:
    """Días de la posible pasada vigente (los posteriores a la última pasada confirmada)."""
    last = last_pass(s)
    return sorted({_date(p["date"]) for p in s.get("passes", []) if p.get("maybe") and not p.get("deleted")
                   and (last is None or _date(p["date"]) > last)})


def move_pass(s: dict, puid: str, day) -> bool:
    """Cambia la fecha de una pasada (False si ese día ya tiene otra)."""
    d = _date(day)
    if any(p["date"] == d.isoformat() and not p["deleted"] and not p.get("maybe") and p["uid"] != puid
           for p in s["passes"]):
        return False
    for p in s["passes"]:
        if p["uid"] == puid:
            p["date"], p["updated"] = d.isoformat(), now()
    s["passes"].sort(key=lambda p: (p["date"], p["updated"]))
    s["updated"] = now()
    return True


def remove_pass(s: dict, puid: str) -> None:
    for p in s["passes"]:
        if p["uid"] == puid:
            p["deleted"] = True
            p["updated"] = now()
    s["updated"] = now()


# ------------------------------------------------------------------ días sin cosecha
# Días en que las máquinas no trabajan (domingos, feriados, lluvia…): no cuentan para la próxima
# pasada, que se corre. Valen para todos los ensayos y viajan como un «ensayo» especial (uid
# OFF_UID) para sincronizarse igual que los demás (app ↔ Drive ↔ web).
OFF_UID = "sin-cosecha"
_OFF = {"days": set(), "weekdays": set()}


def is_off_site(s: dict | None) -> bool:
    return bool(s) and (s.get("uid") == OFF_UID or s.get("kind") == "off")


def new_off() -> dict:
    return normalize({"uid": OFF_UID, "kind": "off", "name": "Días sin cosecha", "weekdays": [], "passes": []})


def set_off(off_site: dict | None) -> dict:
    """Carga los días sin cosecha (los usan next_window, status, el calendario y el aviso)."""
    _OFF["days"] = {_date(p["date"]) for p in (off_site or {}).get("passes", []) if not p.get("deleted")} \
        if off_site and not off_site.get("deleted") else set()
    _OFF["notes"] = {_date(p["date"]): p.get("note", "") for p in (off_site or {}).get("passes", [])
                     if not p.get("deleted")} if off_site and not off_site.get("deleted") else {}
    _OFF["weekdays"] = {int(w) for w in (off_site or {}).get("weekdays", []) if str(w).isdigit()} \
        if off_site and not off_site.get("deleted") else set()
    return _OFF


def is_off(d: _dt.date) -> bool:
    return d in _OFF["days"] or d.weekday() in _OFF["weekdays"]


def add_work_days(d: _dt.date, n: int) -> _dt.date:
    """n días de trabajo después de d (los días sin cosecha no cuentan)."""
    if len(_OFF["weekdays"]) >= 7:                    # todos los días libres: no se corre
        return d + _dt.timedelta(days=n)
    k = 0
    while k < n:
        d += _dt.timedelta(days=1)
        if not is_off(d):
            k += 1
    return d


OFF_REASONS = ("Lluvia", "Orden de jefatura", "Otro")


def off_reason(day) -> str:
    """Motivo anotado de un día sin cosecha («Lluvia»…)."""
    return _OFF.get("notes", {}).get(_date(day), "")


def toggle_off_day(off: dict, day, reason: str = "") -> bool:
    """Marca o quita un día sin cosecha (con su motivo). Devuelve True si quedó marcado."""
    d = _date(day)
    had = [p for p in off["passes"] if not p["deleted"] and p["date"] == d.isoformat()]
    if had:
        for p in had:
            p["deleted"], p["updated"] = True, now()
        off["updated"] = now()
        return False
    off["passes"].append({"uid": new_uid(), "date": d.isoformat(), "note": reason, "updated": now(), "deleted": False})
    off["passes"].sort(key=lambda p: (p["date"], p["updated"]))
    off["updated"] = now()
    return True


def pass_dates(s: dict) -> list[_dt.date]:
    """Días en que la máquina pasó (confirmados)."""
    return sorted({_date(p["date"]) for p in s.get("passes", []) if not p.get("deleted") and not p.get("maybe")})


def last_pass(s: dict) -> _dt.date | None:
    ds = pass_dates(s)
    return ds[-1] if ds else None


def next_window(s: dict) -> tuple[_dt.date, _dt.date] | None:
    """Ventana de la próxima pasada: desde la última confirmada o, si hay una posible después,
    desde el primero de sus días (+ mínimo) hasta el último (+ máximo)."""
    mb = maybe_dates(s)
    if mb:
        return add_work_days(mb[0], s["every_min"]), add_work_days(mb[-1], s["every_max"])
    last = last_pass(s)
    if not last:
        return None
    return add_work_days(last, s["every_min"]), add_work_days(last, s["every_max"])


def _fmt(d: _dt.date) -> str:
    return f"{DAYS[d.weekday()]} {d.day}"


def status(s: dict, today: _dt.date | None = None) -> dict:
    """Qué le toca hoy (ver _status); si hoy no trabajan las máquinas, lo dice."""
    today = today or _dt.date.today()
    st = _status(s, today)
    if is_off(today) and st["kind"] in ("due", "late", "soon"):
        why = off_reason(today)
        st = dict(st, off=True, text=f"Hoy sin cosecha{f' ({why.lower()})' if why else ''} · " + st["text"])
    return st


def _status(s: dict, today: _dt.date | None = None) -> dict:
    """Qué le toca hoy: kind = none | wait | soon | due | late, y un texto corto."""
    today = today or _dt.date.today()
    mb = maybe_dates(s)
    if mb and today <= mb[-1]:                    # posible pasada aún por venir (o de hoy)
        days = " o ".join(_fmt(d) for d in mb)
        if today >= mb[0]:
            return {"kind": "due", "start": mb[0], "end": mb[-1], "days": 0, "maybe": mb,
                    "text": f"Posible pasada {days}: confirme cuando pase"}
        n = (mb[0] - today).days
        return {"kind": "soon" if n <= 1 else "wait", "start": mb[0], "end": mb[-1], "days": n, "maybe": mb,
                "text": f"Posible pasada {days} ({'mañana' if n == 1 else f'en {n} días'})"}
    w = next_window(s)
    if not w:
        return {"kind": "none", "text": "Sin pasadas anotadas", "start": None, "end": None, "days": None}
    a, b = w
    last = mb[-1] if mb else last_pass(s)
    ago = (today - last).days
    since = ("posible " if mb else "") + ("hoy" if ago == 0 else "ayer" if ago == 1 else f"hace {ago} días")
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
        for d in maybe_dates(s):
            if first <= d <= last:
                out.setdefault(d, []).append((s["uid"], "maybe"))
        w = next_window(s)
        if w:
            d = w[0]
            while d <= w[1]:
                if first <= d <= last and not is_off(d):
                    out.setdefault(d, []).append((s["uid"], "next"))
                d += _dt.timedelta(days=1)
    return out


def off_days_in(year: int, month: int) -> list[_dt.date]:
    first = _dt.date(year, month, 1)
    d, out = first, []
    while d.month == month:
        if is_off(d):
            out.append(d)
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

    def all(self, deleted: bool = False, off: bool = False) -> list[dict]:
        """Los ensayos (sin el de los días sin cosecha, salvo off=True). De paso deja cargados
        los días sin cosecha."""
        out = []
        set_off(self.get_off(create=False))
        for n in sorted(os.listdir(self.dir)):
            if not n.endswith(".json"):
                continue
            try:
                with open(os.path.join(self.dir, n), encoding="utf-8") as f:
                    s = json.load(f)
            except (OSError, ValueError):
                continue
            if is_off_site(s) and not off:
                continue
            if deleted or not s.get("deleted"):
                out.append(s if s.get("deleted") else normalize(s))
        out.sort(key=lambda s: s.get("name", "").lower())
        return out

    def get_off(self, create: bool = True) -> dict | None:
        """El registro de los días sin cosecha (se crea vacío si no existe y create)."""
        try:
            with open(self._path(OFF_UID), encoding="utf-8") as f:
                s = json.load(f)
            if not s.get("deleted"):
                s = normalize(s)
                s["kind"] = "off"
                return s
        except (OSError, ValueError):
            pass
        return new_off() if create else None

    def save_off(self, off: dict) -> dict:
        self.save(off)
        set_off(off)
        return off

    def get(self, uid: str) -> dict | None:
        if not _OFF["days"] and not _OFF["weekdays"] and uid != OFF_UID:
            set_off(self.get_off(create=False))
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
        local = {s["uid"]: s for s in self.all(deleted=True, off=True)}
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


# ------------------------------------------------------------------ aviso en el teléfono
AVISOS = "avisos.json"          # en data/cosecha/: {"enabled": true, "hour": 7, "minute": 0}


def base_dir() -> str:
    from platform_utils import data_subdir
    return data_subdir("cosecha")


def load_settings(base: str | None = None) -> dict:
    base = base or base_dir()
    try:
        with open(os.path.join(base, AVISOS), encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    return {"enabled": cfg.get("enabled", True), "hour": int(cfg.get("hour", 7)), "minute": int(cfg.get("minute", 0))}


def save_settings(cfg: dict, base: str | None = None) -> None:
    base = base or base_dir()
    with open(os.path.join(base, AVISOS), "w", encoding="utf-8") as f:
        json.dump(cfg, f)


def all_sites(base: str | None = None) -> list[dict]:
    """Los ensayos de todos los cultivos del teléfono (data/cosecha/<cultivo>/)."""
    base = base or base_dir()
    out = []
    for n in sorted(os.listdir(base)):
        if os.path.isdir(os.path.join(base, n)):
            out += Store(os.path.join(base, n)).all()
    return out


def harvest_message(sites: list[dict], today: _dt.date | None = None) -> tuple[str, str] | None:
    """El aviso de la mañana: a qué ensayos les toca hoy la máquina (o van atrasados). None si
    a ninguno le toca hoy (no se molesta)."""
    today = today or _dt.date.today()
    if is_off(today):                    # hoy no trabajan las máquinas: no se avisa
        return None
    due, late, soon = [], [], []
    for s, st in reminders(sites, today):
        if st["kind"] == "late":
            n = -st["days"]
            late.append(f"{s['name']} (atrasada {n} día{'s' if n != 1 else ''})")
        elif st["kind"] == "due":
            due.append(s["name"] + (f" · hileras {s['rows']}" if s["rows"] else ""))
        else:
            soon.append(s["name"])
    if not due and not late:
        return None
    names = due + late
    title = ("Cosecha: hoy toca pasar la máquina" if due else "Cosecha: pasada atrasada") + \
        (f" ({len(names)} ensayos)" if len(names) > 1 else "")
    body = "\n".join(f"• {x}" for x in names)
    if soon:
        body += "\nMañana: " + ", ".join(soon)
    return title, body + "\nToque para confirmar el día que pasó."


def active(sites: list[dict], today: _dt.date | None = None) -> bool:
    """¿Hay algo que avisar en los próximos días? (una pasada en las últimas 3 semanas)."""
    today = today or _dt.date.today()
    return any(last_pass(s) and (today - last_pass(s)).days <= 21 for s in sites)


def next_alarm(now: _dt.datetime, hour: int = 7, minute: int = 0) -> _dt.datetime:
    t = _dt.datetime.combine(now.date(), _dt.time(hour, minute))
    return t if t > now else t + _dt.timedelta(days=1)


def apply_alarm(now: _dt.datetime | None = None, base: str | None = None) -> _dt.datetime | None:
    """Programa (o cancela) la alarma diaria del aviso de cosecha en Android."""
    now = now or _dt.datetime.now()
    cfg = load_settings(base)
    when = next_alarm(now, cfg["hour"], cfg["minute"]) if cfg["enabled"] and active(all_sites(base), now.date()) else None
    from platform_utils import IS_ANDROID
    if IS_ANDROID:
        try:
            import notifications as N
            if when:
                N.android_schedule(when, N.HARVEST_CODE, "harvest")
            else:
                N.android_cancel(N.HARVEST_CODE, "harvest")
        except Exception as exc:  # noqa: BLE001 (el calendario sigue funcionando sin aviso)
            print("aviso de cosecha:", exc)
    return when


def fire(now: _dt.datetime | None = None, base: str | None = None) -> bool:
    """Lo que hace la alarma: avisa si a algo le toca hoy y programa la de mañana."""
    now = now or _dt.datetime.now()
    sent = False
    if load_settings(base)["enabled"]:
        msg = harvest_message(all_sites(base), now.date())
        if msg:
            import notifications as N
            N.notify(*msg, notif_id=N.HARVEST_NOTIFICATION_ID)
            sent = True
    apply_alarm(now + _dt.timedelta(minutes=5), base)       # la de mañana (no re-dispara hoy)
    return sent


# ------------------------------------------------------------------ kilos y rendimiento
def plants_of(site: dict, design: dict | None) -> dict:
    """Plantas para calcular el rendimiento: {"total", "trat": {T1: n}, "parcela": {"T1|0": n},
    "names": {T1: nombre}, "reps": [nombres]}. Sin diseño: las plantas anotadas a mano."""
    if design:
        import trial_design as T
        tot = T.totals(design)
        trat = {c: v["plants"] for c, v in tot.items()}
        parc = {f"{c}|{r}": n for c, v in tot.items() for r, n in v["reps"].items()}
        order = [t["code"] for t in design.get("treatments", []) if t["code"] in trat]
        return {"total": sum(trat.values()), "trat": {c: trat[c] for c in order}, "parcela": parc,
                "names": {t["code"]: t.get("name", "") for t in design.get("treatments", [])},
                "colors": {t["code"]: t.get("color", "") for t in design.get("treatments", [])},
                "reps": [r.get("name", "") for r in design.get("reps", [])]}
    if site.get("trats") and site.get("nreps"):
        parc = {f"{t['code']}|{r}": int((site.get("pparc") or {}).get(f"{t['code']}|{r}", 0))
                for t in site["trats"] for r in range(site["nreps"])}
        trat = {t["code"]: sum(parc[f"{t['code']}|{r}"] for r in range(site["nreps"])) for t in site["trats"]}
        total = sum(trat.values())
        return {"total": total or int(site.get("plants") or 0), "trat": trat, "parcela": parc,
                "names": {t["code"]: t["name"] for t in site["trats"]},
                "colors": {t["code"]: COLORS[i % len(COLORS)] for i, t in enumerate(site["trats"])},
                "reps": [f"Rep. {r + 1}" for r in range(site["nreps"])]}
    return {"total": int(site.get("plants") or 0), "trat": {}, "parcela": {}, "names": {}, "colors": {}, "reps": []}


def parse_trats(text: str) -> list[dict]:
    """«T0 Testigo» por línea (o separados por «;») → [{code, name}]."""
    import re as _re
    out, seen = [], set()
    for line in _re.split(r"[;\n]+", str(text or "")):
        line = line.strip()
        if not line:
            continue
        m = _re.match(r"^([^\s:=·]+)\s*[-·:=]?\s*(.*)$", line)
        code, name = m.group(1).strip(), m.group(2).strip()
        if code.upper() not in seen:
            seen.add(code.upper())
            out.append({"code": code, "name": name})
    return out


def trats_text(trats: list[dict]) -> str:
    return "\n".join(f"{t['code']} {t['name']}".strip() for t in trats or [])


def unit_label(key: str, plants: dict) -> str:
    """«T1» o «T1 · Rep. 2» (parcela)."""
    if "|" in key:
        c, r = key.split("|")
        reps = plants.get("reps") or []
        rn = reps[int(r)] if r.isdigit() and int(r) < len(reps) else f"Rep. {int(r) + 1}"
        return f"{c} · {rn}"
    return key


def pass_kg(p: dict) -> float | None:
    """Kilos de la pasada (el total anotado o la suma de lo pesado por tratamiento / parcela)."""
    if p.get("level") in ("trat", "parcela") and p.get("kg_by"):
        return round(sum(p["kg_by"].values()), 3)
    return p.get("kg")


def kg_ha(kg: float | None, plants: int, plants_ha: float) -> float | None:
    if kg is None or not plants:
        return None
    return round(kg / plants * plants_ha, 1)


def pass_trat_kg(p: dict) -> dict:
    """{T1: kg} de la pasada (las parcelas se suman a su tratamiento)."""
    if p.get("level") == "trat":
        return dict(p.get("kg_by") or {})
    if p.get("level") == "parcela":
        out: dict = {}
        for k, v in (p.get("kg_by") or {}).items():
            c = k.split("|")[0]
            out[c] = round(out.get(c, 0) + v, 3)
        return out
    return {}


def pass_plants(p: dict, pl: dict) -> int:
    """Plantas de lo que se pesó en la pasada: todo el ensayo, o solo los tratamientos o parcelas
    pesados (si se pesó solo Regina, el kg/ha es el de Regina, no el de todo el ensayo)."""
    if p.get("level") == "trat" and p.get("kg_by"):
        return sum(pl["trat"].get(c, 0) for c in p["kg_by"])
    if p.get("level") == "parcela" and p.get("kg_by"):
        return sum(pl["parcela"].get(k, 0) for k in p["kg_by"])
    return pl["total"]


def harvest_series(site: dict, design: dict | None) -> list[dict]:
    """Por pasada con kilos: fecha, kg y kg/ha del ensayo y de cada tratamiento (y parcela), y lo
    acumulado en la temporada. Lo que se grafica y se exporta. El kg/ha de cada pasada usa las
    plantas de lo que se pesó; el acumulado del ensayo es la suma de esos kg/ha."""
    pl = plants_of(site, design)
    pha = site.get("plants_ha") or PLANTS_HA
    acc_total, acc_trat, acc_parc = 0.0, {}, {}
    acc_ha, any_ha = 0.0, False
    out = []
    for p in sorted((x for x in site.get("passes", []) if not x.get("deleted")), key=lambda x: x["date"]):
        kg = pass_kg(p)
        if kg is None:
            continue
        acc_total += kg
        trat = pass_trat_kg(p)
        parc = dict(p.get("kg_by") or {}) if p.get("level") == "parcela" else {}
        for c, v in trat.items():
            acc_trat[c] = acc_trat.get(c, 0) + v
        for k, v in parc.items():
            acc_parc[k] = acc_parc.get(k, 0) + v
        n = pass_plants(p, pl)
        if n:
            acc_ha += kg / n * pha
            any_ha = True
        out.append({"date": p["date"], "level": p.get("level", "total"), "kg": kg, "plants": n,
                    "kg_ha": kg_ha(kg, n, pha), "acc_kg": round(acc_total, 3),
                    "acc_kg_ha": round(acc_ha, 1) if any_ha else None,
                    "trat": {c: {"kg": v, "kg_ha": kg_ha(v, pl["trat"].get(c, 0), pha),
                                 "acc_kg": round(acc_trat[c], 3), "acc_kg_ha": kg_ha(acc_trat[c], pl["trat"].get(c, 0), pha)}
                             for c, v in trat.items()},
                    "parcela": {k: {"kg": v, "kg_ha": kg_ha(v, pl["parcela"].get(k, 0), pha),
                                    "acc_kg": round(acc_parc[k], 3),
                                    "acc_kg_ha": kg_ha(acc_parc[k], pl["parcela"].get(k, 0), pha)}
                                for k, v in parc.items()}})
    return out


def harvest_csv(site: dict, design: dict | None) -> str:
    """Una fila por pasada y unidad (ensayo, tratamiento, parcela): para la planilla o el gráfico."""
    import csv
    import io
    pl = plants_of(site, design)
    pha = site.get("plants_ha") or PLANTS_HA
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(HEADER)
    f = _fnum
    for r in harvest_series(site, design):
        w.writerow([site["name"], r["date"], "ensayo", "", "", "", r["plants"], f(r["kg"]), f(r["kg_ha"]),
                    f(r["acc_kg"]), f(r["acc_kg_ha"])])
        for c, v in r["trat"].items():
            w.writerow([site["name"], r["date"], "tratamiento", c, pl["names"].get(c, ""), "", pl["trat"].get(c, ""),
                        f(v["kg"]), f(v["kg_ha"]), f(v["acc_kg"]), f(v["acc_kg_ha"])])
        for k, v in r["parcela"].items():
            c, ri = k.split("|")
            w.writerow([site["name"], r["date"], "parcela", c, pl["names"].get(c, ""), rep_name(ri, pl),
                        pl["parcela"].get(k, ""), f(v["kg"]), f(v["kg_ha"]), f(v["acc_kg"]), f(v["acc_kg_ha"])])
    return buf.getvalue()


def _fnum(v) -> str:
    """Número para la planilla, igual que en la web: «40», «14,6»."""
    if v is None:
        return ""
    v = round(float(v), 3)
    return (str(int(v)) if v == int(v) else str(v)).replace(".", ",")


HEADER = ["Ensayo", "Fecha", "Nivel", "Tratamiento", "Nombre", "Repetición", "Plantas", "Kg", "Kg/ha",
          "Kg acumulado", "Kg/ha acumulado"]


def rep_name(ri, pl: dict) -> str:
    reps = pl.get("reps") or []
    i = int(ri) if str(ri).isdigit() else 0
    return reps[i] if i < len(reps) and reps[i] else f"Rep. {i + 1}"


def parcels_csv(site: dict, design: dict | None) -> str:
    """El ensayo: una fila por parcela (tratamiento × repetición) con sus plantas y lo cosechado."""
    import csv
    import io
    pl = plants_of(site, design)
    pha = site.get("plants_ha") or PLANTS_HA
    kg_p: dict = {}
    kg_t: dict = {}
    for p in site.get("passes", []):
        if p.get("deleted"):
            continue
        if p.get("level") == "parcela":
            for k, v in (p.get("kg_by") or {}).items():
                kg_p[k] = kg_p.get(k, 0) + v
        for c, v in pass_trat_kg(p).items():
            kg_t[c] = kg_t.get(c, 0) + v
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Ensayo", "Tratamiento", "Nombre", "Repetición", "Plantas", "Kg cosechados (por parcela)",
                "Kg/ha (por parcela)", "Kg cosechados (tratamiento)", "Kg/ha (tratamiento)", "Plantas por hectárea"])
    f = _fnum
    order = list(pl["trat"]) or sorted({k.split("|")[0] for k in pl["parcela"]})
    for c in order:
        keys = sorted((k for k in pl["parcela"] if k.split("|")[0] == c), key=lambda k: int(k.split("|")[1]))
        for k in keys:
            kp = kg_p.get(k)
            kt = kg_t.get(c)
            w.writerow([site["name"], c, pl["names"].get(c, ""), rep_name(k.split("|")[1], pl), pl["parcela"][k],
                        f(kp), f(kg_ha(kp, pl["parcela"][k], pha)), f(kt), f(kg_ha(kt, pl["trat"].get(c, 0), pha)),
                        str(round(pha)).replace(".", ",")])
    return buf.getvalue()


def set_pass_kg(s: dict, puid: str, level: str, kg=None, kg_by: dict | None = None) -> None:
    for p in s["passes"]:
        if p["uid"] == puid:
            p["level"] = level if level in LEVELS else "total"
            p["kg"] = _kg(kg) if p["level"] == "total" else None
            p["kg_by"] = {k: _kg(v) for k, v in (kg_by or {}).items() if _kg(v) is not None} if p["level"] != "total" else {}
            p["updated"] = now()
    s["updated"] = now()


# ------------------------------------------------------------------ ensayos ya creados
def _rows_text(d: dict) -> str:
    import re as _re
    nums = [m.group() for m in (_re.search(r"\d+", r.get("name", "")) for r in d.get("rows", [])) if m]
    return f"{nums[0]}-{nums[-1]}" if len(nums) > 1 else (nums[0] if nums else "")


def ws_uid(code: str) -> str:
    """Uid fijo del ensayo (I+D) en el calendario: el mismo en la app y en la web."""
    import re as _re
    return "ws-" + _re.sub(r"[^a-z0-9]+", "-", str(code or "").lower()).strip("-")


def preload(existing: list[dict], workspaces: list[dict], designs=()) -> list[dict]:
    """Ensayos (no predios) que aún no están en el calendario: los nuevos sitios a crear. No
    vuelve a crear uno que se borró (su marca de borrado conserva el uid)."""
    import unicodedata

    def norm(t):
        return unicodedata.normalize("NFD", str(t or "")).encode("ascii", "ignore").decode().lower().strip()
    uids = {s.get("uid") for s in existing}
    names = {norm(s.get("name")) for s in existing if not s.get("deleted")}
    out = []
    n = len([s for s in existing if not s.get("deleted")])
    for w in workspaces:
        if w.get("profile") == "predio" or w.get("kind") == "predio":
            continue
        uid = ws_uid(w.get("code"))
        if uid in uids or norm(w.get("name")) in names:
            continue
        des = next((d for d in designs if d.get("ws") == w.get("code")), None)     # creado desde un diseño
        s = new_site(w.get("name") or w.get("code"), COLORS[(n + len(out)) % len(COLORS)], uid=uid, ws=w.get("code", ""),
                     **({"design": des["uid"], "rows": _rows_text(des), "place": des.get("place", ""),
                         "sector": des.get("sector", ""), "riego": des.get("riego", "")} if des else {}))
        out.append(s)
    return out


def rename_code(s: dict, old: str, new: str) -> bool:
    """Cambia el código de un tratamiento en los kilos anotados («SS» y «SS|2» → «SC»…)."""
    changed = False
    for p in s.get("passes", []):
        kb = p.get("kg_by") or {}
        out = {}
        for k, v in kb.items():
            c, sep, r = k.partition("|")
            nk = (new + sep + r) if c == old else k
            changed |= nk != k
            out[nk] = v
        if out != kb:
            p["kg_by"] = out
            p["updated"] = now()
    if changed:
        s["updated"] = now()
    return changed
