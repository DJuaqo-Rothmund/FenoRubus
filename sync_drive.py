"""
sync_drive.py
=============
Sincronización celular ↔ PC por Google Drive (etapa 2): lleva los paquetes de sync.py.

Carpeta en Drive (la misma del respaldo, permiso `drive.file`):

    AeonCrop/Frambuesa / Sincronización /
        ensayos-<equipo>.json          lista de ensayos y predios de cada equipo
        <CÓDIGO>/<fecha>-<equipo>.json paquetes de cambios de ese ensayo o predio

* Cada equipo sube solo sus paquetes y lee los de los demás (los ya leídos se recuerdan).
* Primero se reciben los cambios de los otros y luego se envían los propios; el más
  reciente gana (sync.apply_changes).
* Si en el otro equipo hay un ensayo o predio que aquí no existe, se crea vacío y se
  llena con sus paquetes.
* Los paquetes son livianos (texto); las fotos van aparte (etapa 3).
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import time
import urllib.parse
import uuid
from concurrent.futures import ThreadPoolExecutor

import perf
import sync
from drive_backup import API, UPLOAD, DriveError, Offline

SYNC_FOLDER = "Sincronización"
MAX_DOWNLOADS = 200         # fotos por sincronización automática (la manual las baja todas)
LOOKUP_BATCH = 40           # nombres de foto por consulta a Drive
THREADS = 4                 # descargas simultáneas
WS_FIELDS = ("profile", "kind", "name", "code")
REORDER_EVERY = 3600        # s: orden completo de Drive al sincronizar a mano, como mucho cada hora
GIVE_UP_TRIES = 15          # foto que el otro equipo nunca subió: deja de contarse como pendiente


XFER_EVERY = 20 * 60        # s: ensayo compartido sin novedades, revisar traspasos de fotos cada 20 min
XFER_FULL_EVERY = 6 * 3600  # s: revisión completa de traspasos (todos los archivos) cada 6 h
FULL_CHECK_EVERY = 7 * 24 * 3600   # s: sin cambios en el ensayo, el orden completo de Drive una vez por semana


def _layout_sig(db) -> str:
    """Huella de lo que se ordena en Drive en este ensayo: si no cambió, no hay nada que ordenar."""
    parts = []
    for sql in ("SELECT COUNT(*) AS n, COALESCE(MAX(id), 0) AS m, COALESCE(SUM(LENGTH(path)), 0) AS l FROM photos",
                "SELECT COUNT(*) AS n, COALESCE(MAX(id), 0) AS m, 0 AS l FROM variety_attachments",
                "SELECT COUNT(*) AS n, COALESCE(MAX(id), 0) AS m, 0 AS l FROM measure_entries WHERE path IS NOT NULL",
                "SELECT COUNT(*) AS n, COALESCE(MAX(id), 0) AS m, 0 AS l FROM drive_queue WHERE status != 'done'"):
        try:
            r = db.query_one(sql) or {}
            parts.append(f"{r.get('n')}.{r.get('m')}.{r.get('l')}")
        except Exception:  # noqa: BLE001 (tabla que no existe en esta base)
            parts.append("-")
    parts.append(str(bool(db.get_setting("week_moves_drive"))))
    return "|".join(parts)


def _older(backup, key: str, seconds: float) -> bool:
    """True si el ajuste `key` (marca de tiempo) no existe o es más viejo que `seconds`."""
    import time
    last = backup.db.get_setting(key)
    try:
        return not last or time.time() - float(last) >= seconds
    except (TypeError, ValueError):
        return True


def _stamp() -> str:
    return _dt.datetime.utcnow().strftime("%Y%m%dT%H%M%S%f")[:-3]


class DriveSync:
    def __init__(self, drive, workspaces, open_db, data_dir: str):
        self.drive = drive                  # DriveBackup: cuenta, token y llamadas a la API
        self.workspaces = workspaces
        self.open_db = open_db
        self.data_dir = data_dir

    # ------------------------------------------------------------ Drive
    def _root(self) -> str:
        return self.drive._folder(SYNC_FOLDER, self.drive.root_id())

    def _list(self, folder: str) -> list[dict]:
        out, token = [], None
        while True:
            params = {"q": f"'{folder}' in parents and trashed=false",
                      "fields": "nextPageToken, files(id, name, modifiedTime)", "orderBy": "name",
                      "pageSize": "1000", "spaces": "drive"}
            if token:
                params["pageToken"] = token
            res = self.drive._call("GET", f"{API}?" + urllib.parse.urlencode(params))
            out += res.get("files", [])
            token = res.get("nextPageToken")
            if not token:
                return out

    def _put(self, folder: str, name: str, data: bytes, file_id: str | None = None) -> str:
        boundary = uuid.uuid4().hex
        meta = {"name": name} if file_id else {"name": name, "parents": [folder]}
        body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode()
                + json.dumps(meta).encode()
                + f"\r\n--{boundary}\r\nContent-Type: application/json\r\n\r\n".encode()
                + data + f"\r\n--{boundary}--\r\n".encode())
        ctype = f"multipart/related; boundary={boundary}"
        if file_id:                          # reemplaza el contenido (lista de ensayos)
            url = UPLOAD.replace("/files?", f"/files/{file_id}?")
            return self.drive._call("PATCH", url, body, ctype)["id"]
        return self.drive._call("POST", UPLOAD, body, ctype)["id"]

    def _get(self, file_id: str) -> bytes:
        return self.drive._download(file_id)

    def _parallel(self, fn, items: list) -> list:
        """fn(item) para cada item con THREADS descargas a la vez (solo red, sin tocar la base)."""
        if len(items) <= 1:
            return [fn(x) for x in items]
        self.drive._get_token()             # el token se pide una vez, antes de los hilos
        with ThreadPoolExecutor(THREADS) as ex:
            return list(ex.map(fn, items))

    def _find(self, names: list[str]) -> dict[str, str]:
        """{nombre: id} de las fotos que ya están en Drive (de a LOOKUP_BATCH por consulta)."""
        def query(part):
            esc = [n.replace("\\", "\\\\").replace("'", "\\'") for n in part]
            q = "(" + " or ".join(f"name='{n}'" for n in esc) + ") and trashed=false"
            out, token = {}, None
            while True:
                params = {"q": q, "fields": "nextPageToken, files(id, name)", "pageSize": "1000", "spaces": "drive"}
                if token:
                    params["pageToken"] = token
                res = self.drive._call("GET", f"{API}?" + urllib.parse.urlencode(params))
                for f in res.get("files", []):
                    out.setdefault(f["name"], f["id"])
                token = res.get("nextPageToken")
                if not token:
                    return out
        found: dict[str, str] = {}
        parts = [names[i:i + LOOKUP_BATCH] for i in range(0, len(names), LOOKUP_BATCH)]
        for res in self._parallel(query, parts):
            found.update(res)
        return found

    # ------------------------------------------------- plantillas de informes
    def sync_report_templates(self) -> int:
        """«AeonCrop/plantillas-informes.json»: une las plantillas de este equipo con las de
        la cuenta en Drive (las de la web y de otros teléfonos). Devuelve cuántas hay."""
        import crops
        import report_config as rc
        shared = self.workspaces.shared
        top = shared.get_setting("tpl_top_id")
        if not top:
            self.drive.root_id()                               # crea «AeonCrop» si falta
            top = self.drive._find_folder(crops.DRIVE_TOP, None)
            if not top:
                return 0
            shared.set_setting("tpl_top_id", top)
        try:
            found = [f for f in self._list(top) if f["name"] == rc.DRIVE_FILE]
        except Exception:  # noqa: BLE001 (carpeta borrada o movida: se busca de nuevo la próxima vez)
            shared.set_setting("tpl_top_id", None)
            raise
        local = rc.account_items()
        state = shared.get_setting("tpl_seen") or {}
        stamp = found[0].get("modifiedTime", "") if found else ""
        mine = hashlib.sha1(json.dumps(local, sort_keys=True).encode()).hexdigest()
        if found and stamp and state.get("stamp") == stamp and state.get("local") == mine:
            return len(rc.visible(local))                     # nada cambió aquí ni en Drive
        remote = []
        if found:
            try:
                remote = json.loads(self._get(found[0]["id"]).decode("utf-8")).get("templates") or []
            except (ValueError, AttributeError):
                remote = []
        merged, push = rc.receive_account(remote)
        if push or not found:
            raw = json.dumps({"version": 1, "templates": merged}, ensure_ascii=False, indent=1).encode("utf-8")
            self._put(top, rc.DRIVE_FILE, raw, found[0]["id"] if found else None)
            found = [f for f in self._list(top) if f["name"] == rc.DRIVE_FILE] or found
            stamp = found[0].get("modifiedTime", "") if found else ""
        shared.set_setting("tpl_seen", {"stamp": stamp,
                                        "local": hashlib.sha1(json.dumps(rc.account_items(), sort_keys=True).encode()).hexdigest()})
        return len(rc.visible(merged))

    # ------------------------------------------------------------ ensayos
    def _sync_workspaces(self, root: str, device: str, files: list[dict]) -> int:
        """Crea aquí los ensayos/predios que el otro equipo tiene y este no; publica los de aquí."""
        created = 0
        mine = f"ensayos-{device}.json"
        codes = self.workspaces.codes()
        shared = self.workspaces.shared
        seen = shared.get_setting("sync_ws_seen") or {}         # archivo -> modifiedTime ya leído
        fresh = dict(seen)
        for f in files:
            if not f["name"].startswith("ensayos-") or f["name"] == mine:
                continue
            stamp = f.get("modifiedTime") or ""
            if stamp and seen.get(f["id"]) == stamp:
                continue            # sin cambios desde la última vez: no se vuelve a bajar
            fresh[f["id"]] = stamp
            for ws in json.loads(self._get(f["id"]).decode("utf-8")):
                if ws["code"] not in codes:
                    self.workspaces.create(ws["profile"], ws["kind"], ws["name"], ws["code"])
                    codes.add(ws["code"])
                    created += 1
        if fresh != seen:
            shared.set_setting("sync_ws_seen", fresh)
        local = [{k: w[k] for k in WS_FIELDS} for w in self.workspaces.list()]
        raw = json.dumps(local, ensure_ascii=False, sort_keys=True).encode("utf-8")
        digest = hashlib.sha1(raw).hexdigest()
        if shared.get_setting("sync_ws_sent") != digest:
            existing = next((f for f in files if f["name"] == mine), None)
            self._put(root, mine, raw, existing["id"] if existing else None)
            shared.set_setting("sync_ws_sent", digest)
        return created

    # ------------------------------------------------------------ un ensayo
    def sync_db(self, db, folder: str, shared: str | None = None) -> dict:
        """Recibe y envía los cambios del ensayo. shared: carpeta «Sincronización» del ensayo
        compartido con otras cuentas (se lee y se escribe además de la propia; ahí, si dos
        personas cambiaron un registro, queda el cambio más reciente)."""
        device = sync.device_id(db)
        stats = {"received": 0, "sent": 0, "applied": 0, "missing_files": []}
        seen = {r["name"] for r in db.query("SELECT name FROM sync_seen")}
        folders = [folder] + ([shared] if shared else [])
        new = []
        for fo in folders:
            new += [dict(f, shared=fo == shared) for f in self._list(fo) if f["name"].endswith(".json")
                    and not f["name"].endswith(f"-{device}.json") and f["name"] not in seen]
        new.sort(key=lambda f: f["name"])
        # Se bajan en paralelo y se aplican en orden (el más reciente gana igual).
        for f, raw in zip(new, self._parallel(lambda f: self._get(f["id"]), new)):
            name = f["name"]
            bundle = sync.loads(raw)
            own = getattr(db, "code", "") or ""
            if not f["shared"] and own and bundle.get("workspace") and bundle["workspace"] != own:
                # paquete de otro ensayo o predio que quedó en esta carpeta: no se mezcla
                db.execute("INSERT OR IGNORE INTO sync_seen(name) VALUES (?)", (name,))
                continue
            with db.batch():          # todo el paquete en una transacción (y «visto» con él)
                res = sync.apply_changes(db, bundle, self.data_dir, week_for_date=db.week_for_date,
                                         keep_newer=f["shared"] or bool(bundle.get("full")))
                for path in res["missing_files"]:
                    db.execute("INSERT OR IGNORE INTO sync_missing(path) VALUES (?)", (path,))
                db.execute("INSERT OR IGNORE INTO sync_seen(name) VALUES (?)", (name,))
            stats["received"] += 1
            stats["applied"] += res["applied"]
            stats["missing_files"] += res["missing_files"]
        bundle = sync.export_changes(db, self.data_dir)
        settings_hash = hashlib.sha1(json.dumps(bundle["settings"], sort_keys=True).encode()).hexdigest()
        sent_hash = db.query_one("SELECT value FROM sync_state WHERE key='settings_sent'")
        if shared and not db.get_setting(f"fullsent_share:{shared}"):
            # Recién compartido o recién unido: toda la historia de este teléfono, una vez.
            self._put(shared, f"{_stamp()}-full-{device}.json", sync.dumps(sync.export_all(db, self.data_dir)))
            db.set_setting(f"fullsent_share:{shared}", True)
        if bundle["changes"] or (sent_hash or {}).get("value") != settings_hash:
            for fo in folders:
                self._put(fo, f"{_stamp()}-{device}.json", sync.dumps(bundle))
            sync.mark_exported(db, bundle)
            db.execute("INSERT OR REPLACE INTO sync_state(key, value) VALUES ('settings_sent', ?)",
                       (settings_hash,))
            stats["sent"] = len(bundle["changes"])
        return stats

    # ------------------------------------------------------------ fotos
    def fetch_missing(self, db, limit: int | None = MAX_DOWNLOADS, progress=None) -> tuple[int, int]:
        """Baja de Drive las fotos de registros que llegaron del otro equipo. Se buscan por su
        nombre (fecha, código del ensayo y tipo: no se repiten), de a varias por consulta, y se
        bajan THREADS a la vez; si el otro equipo aún no la subió, se reintenta en la próxima
        sincronización. limit=None: todas. Devuelve (bajadas, pendientes)."""
        rows = []
        used = self._referenced(db)
        for r in db.query("SELECT * FROM sync_missing ORDER BY tries, path"):
            if os.path.exists(r["path"]) or r["path"] not in used:
                # Ya está, o el registro ya no la usa (foto borrada o reemplazada, o datos
                # movidos de semana: la foto cambió de nombre).
                db.execute("DELETE FROM sync_missing WHERE path=?", (r["path"],))
            else:
                rows.append(r)
        ids = self._find(sorted({os.path.basename(r["path"]) for r in rows}))
        now = _dt.datetime.now().isoformat(timespec="seconds")
        todo = []
        for r in rows:
            fid = ids.get(os.path.basename(r["path"]))
            if not fid:
                db.execute("UPDATE sync_missing SET tries=tries+1, last=? WHERE path=?", (now, r["path"]))
            elif limit is None or len(todo) < limit:
                todo.append((r["path"], fid))
        got = 0
        for i in range(0, len(todo), 20):       # de a 20: lo bajado se guarda aunque luego se corte
            chunk = todo[i:i + 20]
            if progress:
                progress(i / len(todo), f"bajando fotos {i + 1} de {len(todo)}")
            for (path, fid), data in zip(chunk, self._parallel(lambda t: self._get(t[1]), chunk)):
                self._store(db, path, fid, data)
                got += 1
        return got, self.pending_count(db)

    @staticmethod
    def _referenced(db) -> set:
        """Rutas de archivo que algún registro de este ensayo usa hoy."""
        used = set()
        for table, col in sync.PATH_COLUMNS.items():
            try:
                used |= {r["p"] for r in db.query(f"SELECT {col} AS p FROM {table} WHERE {col} IS NOT NULL")}
            except Exception:  # noqa: BLE001 (tabla que este ensayo no tiene)
                pass
        return used

    @staticmethod
    def pending_count(db) -> int:
        """Fotos del otro equipo que aún no están en Drive (las que se buscaron muchas veces
        sin encontrarlas ya no se cuentan: el otro equipo las borró o nunca las subirá)."""
        return db.query_one("SELECT COUNT(*) AS n FROM sync_missing WHERE tries < ?", (GIVE_UP_TRIES,))["n"]

    def _store(self, db, path: str, file_id: str, data: bytes) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".part"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
        # Ya está en Drive: que el respaldo de este equipo no la vuelva a subir.
        photo = db.query_one("SELECT id FROM photos WHERE path=?", (path,))
        now = _dt.datetime.now().isoformat(timespec="seconds")
        db.execute("INSERT INTO drive_queue(photo_id, path, name, status, drive_id, created_at, "
                   "uploaded_at) VALUES (?,?,?,?,?,?,?)",
                   (photo["id"] if photo else None, path, os.path.basename(path), "done",
                    file_id, now, now))
        db.execute("DELETE FROM sync_missing WHERE path=?", (path,))

    # ------------------------------------------------------------ todo
    def run(self, manual: bool = False, progress=None, only: list | None = None) -> dict:
        """Sincroniza todos los ensayos y predios. Devuelve un resumen para la pantalla.
        manual=True (botón «Sincronizar»): baja todas las fotos pendientes.
        progress(fracción 0-1, texto): avance (insignia flotante)."""
        def p(f, text=""):
            if progress:
                progress(f, text)
        from drive_backup import interactive_auth
        with interactive_auth(manual):
            return self._run(manual, p, only)

    def _run(self, manual, p, only=None) -> dict:
        """only: códigos de ensayo (sincronización rápida de los compartidos, cada 2 min): solo
        sus registros, subir sus fotos pendientes y bajar las nuevas (sin ordenar Drive)."""
        p(.01, "Leyendo Drive")
        before = perf.counts()
        with perf.timed("sync.leer carpeta raíz"):
            root = self._root()
            files = self._list(root)
        device = sync.device_id(self.workspaces.shared)
        total = {"workspaces": 0, "created": 0, "received": 0, "sent": 0, "applied": 0,
                 "missing_files": [], "downloaded": 0, "pending_photos": 0, "when": _dt.datetime.now().isoformat(timespec="seconds")}
        if not only:
            with perf.timed("sync.lista de ensayos"):
                total["created"] = self._sync_workspaces(root, device, files)
            try:        # plantillas de informes de la cuenta (todos los cultivos y equipos)
                with perf.timed("sync.plantillas de informes"):
                    self.sync_report_templates()
            except Exception as exc:  # noqa: BLE001 (no detiene la sincronización)
                print("plantillas de informes:", exc)
        total["uploaded"] = total["moved"] = 0
        folders = {f["name"]: f["id"] for f in files}
        wss = [w for w in self.workspaces.list() if not only or w["code"] in only]
        for idx, ws in enumerate(wss):
            base, step = .03 + .95 * idx / max(1, len(wss)), .95 / max(1, len(wss))
            name = ws.get("name") or ws["code"]
            p(base, f"{name}: registros")
            code = ws["code"]
            res, up, mv, got, left = {"received": 0, "sent": 0}, 0, 0, 0, 0
            with perf.timed("sync.abrir base", code):
                db = self.open_db(ws)
            folder = folders.get(ws["code"]) or self.drive._folder(ws["code"], root)
            with perf.timed("sync.registros", lambda: f"{code}: +{res['received']} recibidos, {res['sent']} enviados"):
                res = self.sync_db(db, folder, db.get_setting("share_sync") or None)
            if db.get_setting("share_folder"):
                self._accept_transfers(db, received=res["received"], manual=manual)
            p(base + step * .3, f"{name}: fotos")
            with perf.timed("sync.subir fotos", lambda: f"{code}: {up} subidas, {mv} movidas"):
                up, mv = self._backup_photos(db, manual, lambda f, t="", b=base, s=step, n=name:
                                             p(b + s * (.3 + .5 * f), f"{n}: {t or 'fotos'}"),
                                             quick=bool(only))
            total["uploaded"] += up
            total["moved"] += mv
            p(base + step * .8, f"{name}: bajando fotos")
            total["workspaces"] += 1
            for k in ("received", "sent", "applied"):
                total[k] += res[k]
            if self.photos_allowed():
                with perf.timed("sync.bajar fotos", lambda: f"{code}: {got} bajadas, {left} pendientes"):
                    got, left = self.fetch_missing(db, None if manual else MAX_DOWNLOADS, lambda f, t, b=base, s=step,
                                                   n=name: p(b + s * (.8 + .2 * f), f"{n}: {t}"))
                total["downloaded"] += got
                total["pending_photos"] += left
            else:
                total["pending_photos"] += self.pending_count(db)
        if not only:
            try:
                with perf.timed("sync.rendimiento"):
                    self._sync_yields(manual, total)
            except Exception as exc:  # noqa: BLE001 (no detiene la sincronización de los ensayos)
                if isinstance(exc, Offline):
                    raise
                print("sincronización de rendimiento:", exc)
            try:
                with perf.timed("sync.plantas"):
                    self._sync_plants(manual, total)
            except Exception as exc:  # noqa: BLE001
                if isinstance(exc, Offline):
                    raise
                print("sincronización de plantas:", exc)
        d = perf.since(before)
        perf.note("sync.resumen", f"{len(wss)} ensayos · " + " · ".join(
            f"{k}: {round(v)}" for k, v in sorted(d.items()) if k.startswith(("drive.", "sql."))))
        perf.flush()
        return total

    def _sync_yields(self, manual: bool, total: dict) -> None:
        """Estimaciones de rendimiento del cultivo: sus paquetes van a
        «<módulo>/Estimaciones de rendimiento/Sincronización» (los lee la web y el otro equipo);
        las fotos que lleguen se bajan como las de los ensayos."""
        import rendimiento
        crop = getattr(self.drive, "crop", None)
        db = rendimiento.open_db(self.data_dir, getattr(crop, "id", "frambuesa"))
        base = self.drive._folder(rendimiento.DRIVE_DIR, self.drive.root_id())
        folder = self.drive._folder(rendimiento.SYNC_DIR, base)
        res = self.sync_db(db, folder)
        for k in ("received", "sent", "applied"):
            total[k] += res[k]
        if self.photos_allowed():
            got, left = self.fetch_missing(db, None if manual else MAX_DOWNLOADS)
            total["downloaded"] += got
            total["pending_photos"] += left

    def _sync_plants(self, manual: bool, total: dict) -> None:
        """Módulo Plantas del cultivo: paquetes en «<módulo>/Plantas/Sincronización»; sube las
        fotos de los eventos pendientes y baja las que lleguen del otro equipo."""
        import plantas
        crop = getattr(self.drive, "crop", None)
        db = plantas.open_db(self.data_dir, getattr(crop, "id", "frambuesa"))
        if not db.query_one("SELECT 1 FROM plant_trials LIMIT 1") and not db.query_one(
                "SELECT 1 FROM field_row_edits LIMIT 1") and not manual:
            return                     # módulo sin usar: no crea carpetas en Drive
        base = self.drive._folder(plantas.DRIVE_DIR, self.drive.root_id())
        folder = self.drive._folder(plantas.SYNC_DIR, base)
        res = self.sync_db(db, folder)
        for k in ("received", "sent", "applied"):
            total[k] += res[k]
        try:
            from drive_backup import DriveBackup
            backup = DriveBackup(db, authorizer=self.drive.authorizer, transport=self.drive.transport,
                                 metered=self.drive.metered, crop=self.drive.crop)
            total["uploaded"] += plantas.PlantDrive(db, backup=backup).run()
        except Exception as exc:  # noqa: BLE001 (las fotos se suben la próxima vez)
            print("fotos de plantas:", exc)
        if self.photos_allowed():
            got, left = self.fetch_missing(db, None if manual else MAX_DOWNLOADS)
            total["downloaded"] += got
            total["pending_photos"] += left

    def _backup_photos(self, db, manual: bool = False, progress=None, quick: bool = False) -> tuple[int, int]:
        """Respaldo de las fotos de ESTE ensayo o predio (no solo del abierto): ordena en Drive
        lo que no esté en su carpeta (lo haya subido quien sea), sube lo pendiente y ordena
        lo movido de semana (carpeta y nombre)."""
        try:
            if db is getattr(self.drive, "db", None):
                backup = self.drive
            else:
                from drive_backup import DriveBackup
                backup = DriveBackup(db, authorizer=self.drive.authorizer, transport=self.drive.transport,
                                     metered=self.drive.metered, crop=self.drive.crop)
            moved = 0
            member = False
            if db.get_setting("share_folder"):
                try:
                    import sharing
                    member = sharing.i_am_member(backup)
                except Exception:  # noqa: BLE001
                    member = True
            if backup.enabled and not quick and not member:
                # Ordenar Drive revisa TODAS las fotos del ensayo (cientos de pedidos): solo si
                # algo cambió en este ensayo desde la última vez (fotos, adjuntas, mediciones o
                # semanas movidas), o una vez por semana por si se tocó Drive a mano. Queda
                # anotado aunque falle a medias: antes, un error lo hacía repetir en cada
                # sincronización (AUF demoraba ~1 min sin subir nada).
                sig = _layout_sig(db)
                changed = sig != db.get_setting("layout_sig")
                code = getattr(db, "code", "")
                # Cada paso por separado: si uno falla (red, permiso), los demás igual corren y
                # el error queda en el diagnóstico del respaldo.
                for step in ("relocate", "reorganize", "tidy"):
                    try:
                        if step == "relocate":
                            with perf.timed("sync.fotos · semanas movidas", code):
                                moved += backup.relocate_weeks()
                        elif step == "reorganize":
                            due = (changed and _older(backup, "layout_checked_at", REORDER_EVERY)) or \
                                _older(backup, "layout_checked_at", FULL_CHECK_EVERY)
                            if due:
                                with perf.timed("sync.fotos · ordenar", code):
                                    try:
                                        moved += backup.reorganize(force=True)
                                    finally:
                                        db.set_setting("layout_checked_at", time.time())
                        elif moved or (changed and _older(backup, "layout_tidied_at", REORDER_EVERY)) or \
                                _older(backup, "layout_tidied_at", FULL_CHECK_EVERY):
                            if progress:
                                progress(0, "ordenando Drive")
                            with perf.timed("sync.fotos · limpiar Drive", code):
                                try:
                                    t = backup.tidy()      # repetidas, fechas viejas, copias y carpetas vacías
                                finally:
                                    db.set_setting("layout_tidied_at", time.time())
                            moved += t["moved"] + t["renamed"]
                    except Exception as exc:  # noqa: BLE001
                        backup.log(f"Ordenar Drive ({step}): {exc}", error=True)
                db.set_setting("layout_sig", _layout_sig(db))
            backup.progress_cb = progress
            try:
                with perf.timed("sync.fotos · subir pendientes", getattr(db, "code", "")):
                    up = backup.flush()
            finally:
                backup.progress_cb = None
            return up, moved
        except Exception as exc:  # noqa: BLE001 (lo que falte se reintenta en la próxima)
            print("respaldo de fotos:", exc)
            return 0, 0

    def _accept_transfers(self, db, received: int = 0, manual: bool = False) -> int:
        """Dueño de un ensayo compartido: acepta la propiedad de las fotos que subió la otra
        persona (quedan en este Drive). Nunca frena la sincronización.

        Se revisa solo cuando llegaron registros nuevos de la otra persona (sus fotos van con
        ellos), al sincronizar a mano o cada XFER_EVERY; la revisión completa (todos los
        archivos e integrantes) cada XFER_FULL_EVERY."""
        import time as _time
        last = db.get_setting("share_xfer_at")
        try:
            due = not last or _time.time() - float(last) >= XFER_EVERY
        except (TypeError, ValueError):
            due = True
        if not (received or manual or due):
            return 0
        last_full = db.get_setting("share_xfer_full_at")
        try:
            full = not last_full or _time.time() - float(last_full) >= XFER_FULL_EVERY
        except (TypeError, ValueError):
            full = True
        try:
            import sharing
            from drive_backup import DriveBackup
            backup = self.drive if db is getattr(self.drive, "db", None) else DriveBackup(
                db, authorizer=self.drive.authorizer, transport=self.drive.transport,
                metered=self.drive.metered, crop=self.drive.crop)
            with perf.timed("sync.compartido · aceptar fotos",
                            f"{getattr(db, 'code', '')}{' (completa)' if full else ''}"):
                got = sharing.accept_transfers(backup, full=full)
            db.set_setting("share_xfer_at", _time.time())
            if full:
                db.set_setting("share_xfer_full_at", _time.time())
            return got
        except Exception as exc:  # noqa: BLE001
            print("compartido: aceptar traspasos:", exc)
            return 0

    def photos_allowed(self) -> bool:
        """Las fotos se bajan con Wi-Fi si así está el respaldo («Subir solo con Wi-Fi»)."""
        return not (self.drive.wifi_only and self.drive.metered())


def _describe(db, path: str) -> str:
    """De qué registro es la foto: «Ensayo · parcela · día»."""
    parts = []
    ws = getattr(db, "workspace", None) or {}
    if ws.get("name"):
        parts.append(ws["name"])
    names = {"photos": "", "primo_photos": "primocaña", "variety_attachments": "foto adjunta",
             "measure_entries": "medición", "notebook_photos": "cuaderno de campo",
             "yield_photos": "estimación de rendimiento", "plant_photos": "ficha de planta",
             "scout_photos": "AeonScout"}
    for table, col in sync.PATH_COLUMNS.items():
        try:
            row = db.query_one(f"SELECT * FROM {table} WHERE {col}=?", (path,))
        except Exception:  # noqa: BLE001 (tabla que esta base no tiene)
            continue
        if not row:
            continue
        row = dict(row)
        vid = row.get("variety_id")
        if table == "photos":
            obs = db.query_one("SELECT variety_id FROM observations WHERE id=?", (row["observation_id"],))
            vid = obs and obs["variety_id"]
            names["photos"] = "canopia" if row.get("kind") == "canopy" else "detalle"
        if vid:
            v = db.query_one("SELECT name FROM varieties WHERE id=?", (vid,))
            if v:
                parts.append(v["name"])
        parts.append(names.get(table, table))
        when = str(row.get("captured_at") or row.get("created_at") or "")[:10]
        if len(when) == 10:
            parts.append(f"{when[8:]}-{when[5:7]}-{when[:4]}")
        break
    return " · ".join(parts)


def missing_photos(dbs) -> list[dict]:
    """[{file, what, tries}] de las fotos que se esperan de otro equipo y no están en Drive."""
    out = []
    for db in dbs:
        for r in db.query("SELECT path, tries FROM sync_missing WHERE tries < ? ORDER BY path", (GIVE_UP_TRIES,)):
            if not os.path.exists(r["path"]):
                out.append({"file": os.path.basename(r["path"]), "what": _describe(db, r["path"]), "tries": r["tries"]})
    return out


def set_missing(dbs, tries: int = GIVE_UP_TRIES) -> None:
    """tries=0: se vuelven a buscar; por defecto, se dejan de esperar (el registro queda)."""
    for db in dbs:
        db.execute("UPDATE sync_missing SET tries=?", (tries,))


def summary(res: dict) -> str:
    """«Sincronizado: 12 cambios recibidos, 3 enviados» para la tarjeta de Ajustes."""
    parts = []
    if res.get("created"):
        parts.append(f"{res['created']} ensayo(s) nuevo(s)")
    parts.append(f"{res.get('applied', 0)} cambio(s) recibido(s)")
    parts.append(f"{res.get('sent', 0)} enviado(s)")
    if res.get("downloaded"):
        parts.append(f"{res['downloaded']} foto(s) descargada(s)")
    if res.get("pending_photos"):
        parts.append(f"{res['pending_photos']} foto(s) del otro equipo aún sin subir a Drive (vea cuáles en Ajustes)")
    return "Sincronizado: " + ", ".join(parts)
