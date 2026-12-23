import datetime as dt
import os
import sys
import zipfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import phenology as ph  # noqa: E402
from ai_classifier import (PhenologyClassifier, PinGuard, HandcraftedExtractor,  # noqa: E402
                           parse_bbch_entries)
from database import Database  # noqa: E402
from notifications import ReminderConfig, ReminderManager, next_trigger  # noqa: E402
from reporter import ReportGenerator  # noqa: E402
from tools.demo_data import synthetic_photo  # noqa: E402


@pytest.fixture
def db(tmp_path):
    d = Database(str(tmp_path / "t.sqlite3"))
    yield d
    d.close()


# ------------------------------------------------------------------ semanas
def test_week_labels_start_on_september_7():
    start = ph.legacy_season_start(2026)
    weeks = ph.generate_weeks(start, 3)
    assert [w.label for w in weeks] == ["Semana del 7 de septiembre",
                                        "Semana del 14 de septiembre",
                                        "Semana del 21 de septiembre"]
    assert ph.week_number_for(dt.date(2026, 9, 13), start) == 1
    assert ph.week_number_for(dt.date(2026, 9, 14), start) == 2
    assert ph.season_of(dt.date(2027, 2, 1)) == 2026


def test_current_week_and_season_start_relabel(db):
    db.set_season_start(2026, dt.date(2026, 9, 7))
    w = db.current_week(dt.date(2026, 9, 25))
    assert w["week_number"] == 3 and w["label"] == "Semana del 21 de septiembre"
    assert len(db.list_weeks(2026)) == 3
    db.set_season_start(2026, dt.date(2026, 9, 1))
    assert db.list_weeks(2026)[0]["label"] == "Semana del 1 de septiembre"


def test_seasons_april_to_march():
    assert ph.season_of(dt.date(2026, 10, 16)) == 2026
    assert ph.season_of(dt.date(2027, 2, 1)) == 2026
    assert ph.season_of(dt.date(2026, 3, 15)) == 2025
    assert ph.season_of(dt.date(2027, 3, 31)) == 2027        # semana del lunes 29-03-2027
    assert ph.season_of(dt.date(2026, 3, 31)) == 2026        # semana del lunes 30-03-2026
    assert ph.season_bounds(2025) == (dt.date(2025, 4, 1), dt.date(2026, 3, 31))
    assert ph.season_title(2025) == "Temporada 2025-2026"
    assert ph.default_season_start(2026) == dt.date(2026, 3, 30)
    # La semana 52 sigue en la 1 dentro de la misma temporada.
    start = ph.default_season_start(2026)
    weeks = [ph.week_start(start, n) for n in range(1, 54)]
    assert {ph.season_of(d) for d in weeks[:52]} == {2026}
    assert [ph.week_of_year(d.isoformat()) for d in weeks[39:42]] == [53, 1, 2]


def test_season_migration_keeps_records(tmp_path):
    """Base del esquema julio-junio: nada se renumera y abril-junio pasa a su temporada."""
    import sqlite3
    path = str(tmp_path / "old.sqlite3")
    old = Database(path)
    old.execute("DELETE FROM meta WHERE key='season_scheme'")
    v = old.list_varieties()[0]
    ids = {}
    for season, n, start in ((2026, 1, "2026-09-07"), (2026, 6, "2026-10-12"),
                             (2025, 31, "2026-04-06"), (2025, 30, "2026-03-30"),
                             (2025, 20, "2026-01-19")):
        cur = old.execute("INSERT INTO sampling_weeks(season, week_number, start_date, label) "
                          "VALUES (?,?,?,?)", (season, n, start, "x"))
        ids[start] = cur.lastrowid
        obs = old.get_or_create_observation(v["id"], cur.lastrowid)
        old.update_observation(obs["id"], bbch_code=31, bbch_label="x")
    old.close()
    db = Database(path)
    week = lambda i: db.get_week(ids[i])  # noqa: E731
    assert (week("2026-09-07")["season"], week("2026-09-07")["week_number"]) == (2026, 24)
    assert (week("2026-10-12")["season"], week("2026-10-12")["week_number"]) == (2026, 29)
    assert week("2026-01-19")["season"] == 2025
    assert week("2026-03-30")["season"] == week("2026-04-06")["season"] == 2026
    assert db.season_start(2026) == dt.date(2026, 3, 30)       # se adelantó a lo que llegó
    assert [ph.week_title(w) for w in db.list_weeks(2026)][:2] == ["Semana 14, año 2026",
                                                                   "Semana 15, año 2026"]
    assert ph.week_title(week("2026-09-07")) == "Semana 37, año 2026"   # misma semana del año
    assert db.count_observations(2026) == 4 and db.count_observations(2025) == 1
    assert db.query_one("SELECT COUNT(*) AS n FROM observations")["n"] == 5
    assert os.path.exists(path + ".pre-temporadas.bak")
    db.close()
    sqlite3.connect(path).close()
    again = Database(path)                                      # una sola vez
    assert again.get_week(ids["2026-09-07"])["week_number"] == 24
    assert [s["season"] for s in again.season_list(dt.date(2026, 10, 16))] == [2026, 2025]
    again.close()


def test_season_migration_without_moves_keeps_numbers(tmp_path):
    path = str(tmp_path / "old.sqlite3")
    old = Database(path)
    old.execute("DELETE FROM meta WHERE key='season_scheme'")
    old.execute("INSERT INTO sampling_weeks(season, week_number, start_date, label) "
                "VALUES (2026, 6, '2026-10-12', 'x')")
    old.close()
    db = Database(path)
    assert db.season_start(2026) == dt.date(2026, 9, 7)
    assert db.list_weeks(2026)[0]["week_number"] == 6
    assert db.current_week(dt.date(2026, 10, 16))["week_number"] == 6
    assert not os.path.exists(path + ".pre-temporadas.bak")
    db.close()


def test_reports_skip_empty_leading_weeks(db):
    week = db.current_week(dt.date(2026, 9, 14))           # semana 25 desde el 30 de marzo
    assert len(db.list_weeks(2026)) == week["week_number"]
    v = db.list_varieties()[0]
    obs = db.get_or_create_observation(v["id"], week["id"])
    db.update_observation(obs["id"], bbch_code=31, bbch_label="x")
    assert [w["id"] for w in db.list_weeks(2026, include_skipped=False)] == [week["id"]]
    assert db.last_week(2026)["id"] == week["id"]


# --------------------------------------------------------------- variedades
def test_default_varieties_and_crud(db):
    names = [v["name"] for v in db.list_varieties()]
    assert names[:5] == ["Código 11", "Código 31", "Código 24", "Código 55", "Código 81"]
    assert len(names) == 10 and "Wakefield" in names
    vid = db.add_variety("Heritage")
    with pytest.raises(ValueError):
        db.add_variety("heritage")
    db.delete_variety(vid)
    assert "Heritage" not in [v["name"] for v in db.list_varieties()]
    assert db.add_variety("Heritage") == vid  # restaurada
    db.delete_variety(vid, purge=True)
    assert db.get_variety(vid) is None


def test_metrics_and_custom_fields(db):
    vid = db.list_varieties()[0]["id"]
    db.save_metrics(vid, 2026, historical_yield=1.8, basal_canes=7)
    db.save_metrics(vid, 2026, projected_yield=2.1)
    m = db.get_metrics(vid, 2026)
    assert (m["historical_yield"], m["projected_yield"], m["basal_canes"]) == (1.8, 2.1, 7)
    db.set_custom_field(vid, 2026, "Diámetro de caña", "9.5", "mm")
    db.set_custom_field(vid, 2026, "Diámetro de caña", "10.1", "mm")
    fields = db.list_custom_fields(vid, 2026)
    assert len(fields) == 1 and fields[0]["value"] == "10.1"


# ----------------------------------------------------------- recordatorios
def test_next_trigger_friday_default():
    cfg = ReminderConfig()
    thu = dt.datetime(2026, 9, 24, 12, 0)
    assert next_trigger(cfg, thu) == dt.datetime(2026, 9, 25, 9, 0)
    fri_after = dt.datetime(2026, 9, 25, 9, 0)
    assert next_trigger(cfg, fri_after) == dt.datetime(2026, 10, 2, 9, 0)


def test_next_trigger_biweekly_anchor(db):
    mgr = ReminderManager(db)
    cfg = ReminderConfig(weekday=0, hour=8, minute=30, every_weeks=2)
    first = mgr.save(cfg, now=dt.datetime(2026, 9, 25, 10, 0))
    assert first == dt.datetime(2026, 9, 28, 8, 30)
    after = mgr.next_time(now=dt.datetime(2026, 9, 28, 9, 0))
    assert after == dt.datetime(2026, 10, 12, 8, 30)


# ------------------------------------------------------------------- IA
def test_classifier_priors_and_knn(db, tmp_path):
    clf = PhenologyClassifier(db, HandcraftedExtractor())
    flower = synthetic_photo(65, "detail", str(tmp_path / "f.jpg"), 1)
    berry = synthetic_photo(87, "detail", str(tmp_path / "b.jpg"), 2)
    # Sin referencias: priors de color + calendario deben distinguir flor y fruto maduro.
    s_flower = clf.suggest(flower, week_number=10)
    s_berry = clf.suggest(berry, week_number=18)
    assert s_flower.code // 10 == 6, s_flower
    assert s_berry.code // 10 == 8, s_berry
    # No retroceso fenológico respecto del registro previo.
    s = clf.suggest(flower, week_number=12, previous=(71, 11))
    assert s.code >= 69
    # k-NN con referencias etiquetadas.
    for i, code in enumerate([65, 65, 87, 87, 51, 51]):
        p = synthetic_photo(code, "detail", str(tmp_path / f"r{i}.jpg"), 100 + i)
        clf.add_reference(p, code)
    ev = clf.evaluate()
    assert ev["n"] == 6 and ev["macro"] >= 0.5
    assert clf.suggest(berry, week_number=18).code // 10 == 8


def test_pin_guard(db):
    guard = PinGuard(db)
    assert not guard.verify("0000")
    assert guard.verify("1234")
    assert guard.change("1234", "2468")
    assert guard.verify("2468") and not guard.verify("1234")


def test_document_parsing(db, tmp_path):
    doc = tmp_path / "clave.txt"
    doc.write_text("Clave fenológica\nBBCH 65: Plena floración, 50% de flores abiertas\n"
                   "BBCH 58 - Botones con pétalos rosados visibles\n", encoding="utf-8")
    assert set(parse_bbch_entries(doc.read_text(encoding="utf-8"))) == {65, 58}
    clf = PhenologyClassifier(db, HandcraftedExtractor())
    _doc_id, n = clf.import_document(str(doc))
    assert n == 2 and 58 in db.bbch_names()


# --------------------------------------------------------------- reportes
def test_reports(db, tmp_path):
    season = 2026
    db.set_season_start(season, dt.date(2026, 9, 7))
    db.ensure_weeks(season, 4)
    for vi, v in enumerate(db.list_varieties()[:3]):
        for w in db.list_weeks(season):
            obs = db.get_or_create_observation(v["id"], w["id"])
            code = [9, 15, 31, 51][w["week_number"] - 1] + vi
            p = synthetic_photo(code, "detail", str(tmp_path / f"{vi}_{w['week_number']}.jpg"), vi)
            db.set_photo(obs["id"], "detail", p)
            db.update_observation(obs["id"], bbch_code=code, notes="obs <b>")
    rep = ReportGenerator(db, str(tmp_path / "out"))
    wk = db.list_weeks(season)[1]
    r1 = rep.weekly(wk["id"])
    html = open(r1.path, encoding="utf-8").read()
    assert "data:image/jpeg;base64," in html and "obs &lt;b&gt;" in html
    assert "Semana del 14 de septiembre" in html
    r2 = rep.monthly(season, 2026, 9)
    r3 = rep.variety(db.list_varieties()[0]["id"], season)
    assert "<svg" in open(r3.path, encoding="utf-8").read()
    r4 = rep.matrix(season, package="pdf")          # los informes se entregan en PDF
    with open(r4.path, "rb") as f:
        head = f.read(8)
    assert head.startswith(b"%PDF-") and "fotos de detalle" in open(
        rep.matrix(season).path, encoding="utf-8").read()
    assert all(os.path.exists(r.path) for r in (r1, r2, r3, r4))


def test_suggestion_detail_is_json(db, tmp_path):
    import json
    clf = PhenologyClassifier(db, HandcraftedExtractor())
    for i, code in enumerate([65, 87, 51]):
        clf.add_reference(synthetic_photo(code, "detail", str(tmp_path / f"r{i}.jpg"), i), code)
    s = clf.suggest(synthetic_photo(65, "detail", str(tmp_path / "q.jpg"), 9), week_number=10)
    assert json.loads(s.as_detail_json())["top"][0][0] == s.code


def test_preview_mode_and_summary(db, tmp_path):
    from reporter import report_summary
    season = 2026
    db.ensure_weeks(season, 2)
    v = db.list_varieties()[0]
    w = db.list_weeks(season)[0]
    obs = db.get_or_create_observation(v["id"], w["id"])
    db.set_photo(obs["id"], "detail", synthetic_photo(65, "detail", str(tmp_path / "d.jpg"), 1))
    sm = report_summary(db, "weekly", season, week_id=w["id"])
    assert sm["cells"] == 10 and sm["photos"] == 1 and sm["complete"] == 0
    # Fotos opcionales: con una sola (detalle) solo falta el estado; sin fotos, «fotos».
    assert any(f"Código 11 · S{ph.week_of_year(w)}: falta estado BBCH" == m for m in sm["missing"])
    assert any(m.endswith(": falta fotos, estado BBCH") for m in sm["missing"])
    assert sm["photos_expected"] == 10 and sm["missing_photos"] == 9
    db.update_observation(obs["id"], bbch_code=65, bbch_label="BBCH 65")
    assert report_summary(db, "weekly", season, week_id=w["id"])["complete"] == 1
    rep = ReportGenerator(db, str(tmp_path / "reports"))
    res = rep.weekly(w["id"], "preview")
    html = open(res.path, encoding="utf-8").read()
    assert res.path.endswith("vista_previa.html") and "file://" in html
    assert "base64" not in html                      # imágenes livianas, no embebidas
    assert os.listdir(str(tmp_path / "reports")) == []  # no se guarda como informe


def test_any_start_week_and_reset(db):
    db.set_season_start(2026, dt.date(2026, 8, 20))
    w = db.current_week(dt.date(2026, 9, 25))
    assert w["label"] == "Semana del 24 de septiembre" and w["week_number"] == 6
    db.set_season_start(2026, ph.default_season_start(2026))
    assert db.list_weeks(2026)[0]["label"] == "Semana del 30 de marzo"


def test_multiple_photos_primary_average_and_report(db, tmp_path):
    season = 2026
    db.ensure_weeks(season, 1)
    v, w = db.list_varieties()[0], db.list_weeks(season)[0]
    obs = db.get_or_create_observation(v["id"], w["id"])
    paths = [synthetic_photo(65, "detail", str(tmp_path / f"d{i}.jpg"), i) for i in range(3)]
    ids = [db.add_photo(obs["id"], "detail", p, "gallery") for p in paths]
    assert db.get_photos(obs["id"])["detail"]["id"] == ids[0]      # la primera es principal
    db.set_primary(ids[2])
    assert db.get_photos(obs["id"])["detail"]["id"] == ids[2]
    assert [p["id"] for p in db.list_photos(obs["id"], "detail")][0] == ids[2]
    clf = PhenologyClassifier(db, HandcraftedExtractor())
    s = clf.suggest(paths, week_number=10)
    assert s.components["fotos"] == 3 and s.code // 10 == 6
    rep = ReportGenerator(db, str(tmp_path / "out"))
    rep.include_all_photos = True
    html = open(rep.weekly(w["id"]).path, encoding="utf-8").read()
    assert html.count('alt="Foto adicional"') == 2
    db.delete_photo(ids[2])
    assert db.get_photos(obs["id"])["detail"]["id"] in ids[:2]


def test_migrates_v1_photos_table(tmp_path):
    import sqlite3
    path = str(tmp_path / "v1.sqlite3")
    Database(path).close()
    con = sqlite3.connect(path)
    con.executescript("""
        DROP TABLE photos;
        CREATE TABLE photos (id INTEGER PRIMARY KEY AUTOINCREMENT, observation_id INTEGER NOT NULL,
            kind TEXT NOT NULL, path TEXT NOT NULL, source TEXT DEFAULT 'camera',
            captured_at TEXT NOT NULL, UNIQUE (observation_id, kind));
        INSERT INTO sampling_weeks(season, week_number, start_date, label) VALUES (2026, 1, '2026-09-07', 'x');
        INSERT INTO observations(variety_id, week_id, created_at, updated_at) VALUES (1, 1, 'x', 'x');
        INSERT INTO photos(observation_id, kind, path, captured_at) VALUES (1, 'detail', '/a.jpg', 'x');
    """)
    con.commit(); con.close()
    db = Database(path)
    assert db.get_photos(1)["detail"]["path"] == "/a.jpg"
    db.add_photo(1, "detail", "/b.jpg")                    # ya no hay UNIQUE
    assert len(db.list_photos(1, "detail")) == 2
    db.close()


def test_daily_challenge_game(db, tmp_path):
    from ai_game import DailyChallenge
    clf = PhenologyClassifier(db, HandcraftedExtractor())
    season = 2026
    db.ensure_weeks(season, 3)
    for i, v in enumerate(db.list_varieties()[:4]):          # fotos para «¿qué estado es?»
        obs = db.get_or_create_observation(v["id"], db.list_weeks(season)[1]["id"])
        db.add_photo(obs["id"], "detail", synthetic_photo(65, "detail", str(tmp_path / f"p{i}.jpg"), i))
        if i < 2:
            db.update_observation(obs["id"], bbch_code=65)
    game = DailyChallenge(db, lambda: clf)
    day = dt.date(2026, 9, 28)
    chs = game.ensure_today(day)
    assert len(chs) == 5 and [c["kind"] for c in chs].count("identify") == 3
    assert game.ensure_today(day) == chs                       # determinista / idempotente
    for ch in chs:
        if ch["kind"] == "identify":
            res = game.answer_identify(ch["id"], ch["payload"]["options"][0])
            assert res["label"] in ch["payload"]["options"] + ([ch["payload"]["truth"]] if ch["payload"]["truth"] is not None else [])
        else:
            res = game.complete_capture(ch["id"], synthetic_photo(ch["payload"]["target"], "detail",
                                                                  str(tmp_path / f"c{ch['id']}.jpg"), 9))
            assert res["target"] == ch["payload"]["target"]
    st = game.stats()
    assert st["streak"] == 1 and st["last_day"] == "2026-09-28" and st["xp"] > 0
    assert sum(db.reference_counts().values()) == 5
    # Día siguiente: racha continúa; saltar todo no la suma.
    chs2 = game.ensure_today(day + dt.timedelta(days=1))
    for ch in chs2:
        game.skip(ch["id"])
    assert game.stats()["streak"] == 1


def test_historical_import_zip(db, tmp_path):
    import zipfile as zf_
    from importer import import_file, write_template
    tpl = write_template(str(tmp_path / "plantilla.csv"))
    z = tmp_path / "historico.zip"
    with zf_.ZipFile(z, "w") as zf:
        zf.write(tpl, "datos/plantilla.csv")
        for n, code in (("meeker_s07_canopia.jpg", 57), ("meeker_s07_detalle.jpg", 57),
                        ("regina_s10_detalle.jpg", 65), ("regina_s10_detalle2.jpg", 65)):
            zf.write(synthetic_photo(code, "detail", str(tmp_path / n), code), f"fotos/{n}")
    clf = PhenologyClassifier(db, HandcraftedExtractor())
    res = import_file(db, str(z), classifier=clf)
    assert res.rows == 3 and res.observations == 3 and res.photos == 4, res.errors
    assert res.references == 3 and res.seasons == {2023, 2024} and not res.errors
    w = db.week_for_date(dt.date(2024, 10, 18), 2024)
    obs = db.get_observation(db.query_one("SELECT id FROM varieties WHERE name='Meeker'")["id"], w["id"])
    assert obs["bbch_code"] == 57 and len(db.list_photos(obs["id"])) == 2
    regina = db.query_one("SELECT id FROM varieties WHERE name='Regina'")["id"]
    assert db.get_metrics(db.query_one("SELECT id FROM varieties WHERE name='Meeker'")["id"], 2024)["historical_yield"] == 1.6
    assert db.get_observation(regina, db.ensure_week(2024, 10)["id"])["bbch_code"] == 65


def test_drive_backup_queue_with_fake_api(db, tmp_path):
    import json
    from drive_backup import DriveBackup, Offline

    week = db.current_week()
    v = db.list_varieties()[0]
    obs = db.get_or_create_observation(v["id"], week["id"])
    paths = []
    for i in range(2):
        p = str(tmp_path / f"meeker_detalle_{i}.jpg")
        synthetic_photo(55, "detail", p, i)
        paths.append(p)

    calls, folders, files = [], {}, {}
    state = {"offline": False, "expire": True}

    def transport(method, url, headers, body):
        calls.append((method, url))
        if state["offline"]:
            raise Offline("sin red")
        assert headers["Authorization"].startswith("Bearer ")
        if state["expire"] and headers["Authorization"] == "Bearer t1":
            state["expire"] = False
            return 401, b'{"error": {"message": "expired"}}'
        if method == "GET":  # búsqueda de carpeta
            return 200, json.dumps({"files": []}).encode()
        if "uploadType=multipart" in url:
            assert (b"image/jpeg" in body or b"text/html" in body) and b'"parents"' in body
            fid = f"f{len(files)}"
            files[fid] = body
            return 200, json.dumps({"id": fid}).encode()
        meta = json.loads(body)
        fid = f"d{len(folders)}"
        folders[fid] = meta
        return 200, json.dumps({"id": fid}).encode()

    tokens = iter(["t1", "t2", "t3"])

    class Auth:
        def get_token(self, interactive):
            return next(tokens)

    drive = DriveBackup(db, authorizer=Auth(), transport=transport, metered=lambda: False)
    assert drive.enqueue(None, paths[0]) is not None  # desactivado: queda en cola
    assert drive.flush() == 0 and drive.status()["pending"] == 1

    db.set_setting("drive_enabled", True)
    state["offline"] = True
    pid = db.add_photo(obs["id"], "detail", paths[1])
    drive.enqueue(pid, paths[1], flush=False)
    assert drive.enqueue(pid, paths[1], flush=False) is None  # sin duplicados
    assert drive.flush() == 0
    st = drive.status()
    assert st["pending"] == 2 and "conexión" in st["message"]

    state["offline"] = False
    assert drive.flush() == 2  # token vencido (401) → se renueva y sigue
    st = drive.status()
    assert st["done"] == 2 and st["pending"] == 0 and st["last_sync"]
    names = [m["name"] for m in folders.values()]
    start = dt.date.fromisoformat(week["start_date"])
    iso_w, iso_y = start.isocalendar()[1], start.isocalendar()[0]
    assert names[:2] == ["AeonCrop", "Frambuesa"] and f"Año {iso_y}" in names
    week_dir = f"Semana {iso_w:02d} · {start:%d-%m-%Y}"
    assert week_dir in names                      # carpeta por semana de muestreo
    wk = next(fid for fid, m in folders.items() if m["name"] == week_dir)
    assert any(f'"parents": ["{wk}"]'.encode() in body for body in files.values())

    # Informes: el semanal va a la carpeta de su semana; los demás a «Informes»
    rep = ReportGenerator(db, str(tmp_path / "out"))
    weekly_path = rep.weekly(week["id"]).path
    remote = drive.enqueue_report(weekly_path, flush=False)   # sin hilos: prueba determinista
    assert os.path.basename(weekly_path).startswith(f"semanal_{iso_y}_S{iso_w:02d}")
    assert remote == f"Año {iso_y}/{week_dir}/{os.path.basename(weekly_path)}"
    other = tmp_path / f"matriz_{week['season']}.html"
    other.write_text("<html></html>", encoding="utf-8")
    assert drive.enqueue_report(str(other), flush=False).endswith(f"/Informes/{other.name}")
    assert drive.flush() == 2 and drive.status()["pending"] == 0
    names = [m["name"] for m in folders.values()]
    assert "Informes" in names
    row = db.query_one("SELECT * FROM drive_queue WHERE photo_id=?", (pid,))
    assert row["drive_id"] in files and row["name"].endswith("meeker_detalle_1.jpg")

    # Solo Wi-Fi: con datos móviles no sube.
    drive.metered = lambda: True
    drive.enqueue(None, paths[0], flush=False)
    assert drive.flush() == 0 and drive.status()["message"] == "Esperando Wi-Fi"
    # «Subir anteriores» encola las fotos de la base que falten (la de pid ya está).
    assert drive.enqueue_existing() == 0


def _fill_week(db, tmp_path, season=2026, n=3):
    db.ensure_weeks(season, n)
    out = []
    for w in db.list_weeks(season)[:n]:
        for v in db.list_varieties()[:2]:
            obs = db.get_or_create_observation(v["id"], w["id"])
            code = 10 + w["week_number"] * 5
            db.update_observation(obs["id"], bbch_code=code, bbch_label=f"BBCH {code}",
                                  notes=f"nota {v['name']} S{w['week_number']}")
            for kind in ("canopy", "detail"):
                p = synthetic_photo(code, kind, str(tmp_path / f"{v['id']}_{w['id']}_{kind}.jpg"), 1)
                db.add_photo(obs["id"], kind, p, "camera",
                             captured_at=f"2026-09-{7 + w['week_number']:02d}T10:00:00")
            out.append((v, w))
    return out


def test_full_backup_roundtrip(db, tmp_path):
    from data_transfer import full_backup, restore
    _fill_week(db, tmp_path)
    zpath = full_backup(db, str(tmp_path))
    for r in db.query("SELECT path FROM photos"):
        os.remove(r["path"])             # «reinstalación»: se pierden los archivos
    fresh = Database(str(tmp_path / "nuevo.sqlite3"))
    res = restore(fresh, zpath)
    assert res.observations == 6 and res.photos == 12 and res.photos_restored == 12
    assert all(os.path.exists(r["path"]) for r in fresh.query("SELECT path FROM photos"))
    assert os.path.exists(res.safety_copy)
    fresh.close()


def test_restore_old_sqlite_relinks_public_photos(db, tmp_path, monkeypatch):
    import shutil
    import data_transfer as dt_
    from platform_utils import slugify
    pairs = _fill_week(db, tmp_path)
    # Originales en la carpeta pública con el nombre que les daba la cámara.
    public = tmp_path / "Imagenes de Fenologia"
    public.mkdir()
    for r in db.query("SELECT p.path, p.kind, p.captured_at, v.name, w.week_number FROM photos p "
                      "JOIN observations o ON o.id=p.observation_id JOIN varieties v ON v.id=o.variety_id "
                      "JOIN sampling_weeks w ON w.id=o.week_id"):
        label = {"canopy": "canopia", "detail": "detalle"}[r["kind"]]
        stamp = r["captured_at"][:10] + "_" + r["captured_at"][11:19].replace(":", "")
        shutil.copyfile(r["path"], public / f"{slugify(r['name'])}_S{r['week_number']:02d}_{label}_{stamp}.jpg")
    backup = tmp_path / "aeoncrop_20260928.sqlite3"
    dt_._checkpoint_copy(db, str(backup))
    for r in db.query("SELECT path FROM photos"):
        os.remove(r["path"])
    monkeypatch.setattr(dt_, "public_photo_dirs", lambda: [str(public)])
    fresh = Database(str(tmp_path / "nuevo.sqlite3"))
    fresh.set_setting("drive_enabled", True)
    res = dt_.restore(fresh, str(backup))
    assert res.photos_relinked == 12 and res.photos_missing == 0
    assert fresh.get_setting("drive_enabled") is True     # se conserva la conexión del teléfono
    v, w = pairs[0]
    obs = fresh.get_observation(v["id"], w["id"])
    assert obs["notes"].startswith("nota") and obs["bbch_code"] == 15
    fresh.close()


def test_import_weekly_reports_html_and_pdf(db, tmp_path):
    from data_transfer import import_reports
    pairs = _fill_week(db, tmp_path)
    rep = ReportGenerator(db, str(tmp_path / "out"))
    weeks = sorted({w["id"] for _v, w in pairs})
    # Informes de versiones anteriores (HTML) y los actuales (PDF con los datos incrustados).
    files = [rep.weekly(weeks[0]).path, rep.weekly(weeks[1], package="pdf").path,
             rep.weekly(weeks[2], package="pdf").path]
    assert files[1].endswith(".pdf")
    fresh = Database(str(tmp_path / "nuevo.sqlite3"))
    res = import_reports(fresh, files)
    assert res.reports == 3 and res.bbch == 6 and res.photos == 12, res.summary()
    v, w = pairs[-1]
    fv = next(x for x in fresh.list_varieties() if x["name"] == v["name"])
    fw = next(x for x in fresh.list_weeks(2026) if x["week_number"] == w["week_number"])
    obs = fresh.get_observation(fv["id"], fw["id"])
    assert obs["bbch_code"] == 10 + w["week_number"] * 5 and obs["notes"].startswith("nota")
    assert set(fresh.get_photos(obs["id"])) == {"canopy", "detail"}
    again = import_reports(fresh, files)                   # no duplica
    assert again.photos == 0 and again.bbch == 0
    fresh.close()


def test_relink_early_version_timestamp_names(db, tmp_path):
    import shutil
    import datetime as _d
    from data_transfer import relink_photos
    db.ensure_weeks(2026, 1)
    w = db.list_weeks(2026)[0]
    folder = tmp_path / "FenoRubus"
    folder.mkdir()
    t0 = _d.datetime(2026, 9, 8, 10, 0, 0)
    expected = {}
    for i, v in enumerate(db.list_varieties()[:4]):
        obs = db.get_or_create_observation(v["id"], w["id"])
        for j, kind in enumerate(("canopy", "detail")):
            shot = t0 + _d.timedelta(minutes=5 * i + 2 * j)          # se abre la cámara
            src = synthetic_photo(30 + i, kind, str(tmp_path / f"o{i}{j}.jpg"), i * 2 + j)
            name = f"FenoRubus_{shot:%Y%m%d_%H%M%S}.jpg"
            shutil.copyfile(src, folder / name)
            saved = shot + _d.timedelta(seconds=40)                     # se guarda el registro
            pid = db.add_photo(obs["id"], kind, str(tmp_path / "borrada.jpg"), "camera",
                               captured_at=saved.isoformat())
            expected[pid] = os.path.getsize(folder / name)
    # Una foto de galería no debe «robar» fotos de cámara.
    gobs = db.get_or_create_observation(db.list_varieties()[5]["id"], w["id"])
    db.add_photo(gobs["id"], "detail", str(tmp_path / "x.jpg"), "gallery",
                 captured_at=(t0 + _d.timedelta(minutes=1)).isoformat())
    res = relink_photos(db, [str(tmp_path / "vacia"), str(folder)])
    assert res["relinked"] == 8 and res["missing"] == 1
    from PIL import Image
    for pid in expected:  # cada registro recibió su propia foto (comparando el contenido)
        path = db.query_one("SELECT path FROM photos WHERE id=?", (pid,))["path"]
        assert os.path.exists(path)
    paths = [db.query_one("SELECT path FROM photos WHERE id=?", (p,))["path"] for p in expected]
    assert len(set(paths)) == 8
    # Contenido correcto: la miniatura de cada foto coincide con su original.
    import numpy as np
    for pid, (i, j) in zip(expected, [(i, j) for i in range(4) for j in range(2)]):
        got = np.asarray(Image.open(db.query_one("SELECT path FROM photos WHERE id=?", (pid,))["path"])
                         .convert("L").resize((16, 16)), float)
        ref = np.asarray(Image.open(tmp_path / f"o{i}{j}.jpg").convert("L").resize((16, 16)), float)
        assert np.abs(got - ref).mean() < 8


def test_photo_names_date_variety_kind(db, tmp_path):
    import shutil
    from android_bridge import store_photo
    from data_transfer import relink_photos
    assert ph.photo_basename({"name": "Código 11", "code": "C11"}, "2026-09-28", "canopy") == "20260928-C11G"
    assert ph.photo_basename({"name": "Meeker", "code": "MEE"}, "2026-09-21", "detail") == "20260921-MeeD"
    assert ph.photo_basename({"name": "Tulameen", "code": ""}, "2026-09-21", "detail", 2) == "20260921-TulD-2"
    src = synthetic_photo(55, "detail", str(tmp_path / "s.jpg"), 0)
    out = tmp_path / "out"
    names = [os.path.basename(store_photo(src, str(out), "20260921-MeeD", exact=True)) for _ in range(3)]
    assert names == ["20260921-MeeD.jpg", "20260921-MeeD-2.jpg", "20260921-MeeD-3.jpg"]

    # Restaurar: se reconocen los nombres nuevos en la carpeta pública.
    db.ensure_weeks(2026, 3)
    w = db.list_weeks(2026)[2]
    v = next(x for x in db.list_varieties() if x["name"] == "Meeker")
    obs = db.get_or_create_observation(v["id"], w["id"])
    public = tmp_path / "pub"
    public.mkdir()
    base = ph.photo_basename(v, w["start_date"], "detail")
    ids = []
    for i, suffix in enumerate(["", "-2"]):
        shutil.copyfile(synthetic_photo(60 + i, "detail", str(tmp_path / f"p{i}.jpg"), i),
                        public / f"{base}{suffix}.jpg")
        ids.append(db.add_photo(obs["id"], "detail", str(tmp_path / f"borrada{i}.jpg"), "camera"))
    res = relink_photos(db, [str(public)])
    assert res["relinked"] == 2 and res["missing"] == 0
    got = [os.path.basename(db.query_one("SELECT path FROM photos WHERE id=?", (i,))["path"]) for i in ids]
    assert got == [f"{base}.jpg", f"{base}-2.jpg"]
    # Galería con el nombre antiguo (ddmmaaaa, hasta la 1.1.30): también se reconoce.
    legacy = ph.photo_basename(v, w["start_date"], "canopy", legacy=True)
    assert legacy != ph.photo_basename(v, w["start_date"], "canopy")
    shutil.copyfile(synthetic_photo(30, "canopy", str(tmp_path / "c.jpg"), 5), public / f"{legacy}.jpg")
    cid = db.add_photo(obs["id"], "canopy", str(tmp_path / "borrada_c.jpg"), "camera")
    assert relink_photos(db, [str(public)])["relinked"] == 1
    assert os.path.basename(db.query_one("SELECT path FROM photos WHERE id=?", (cid,))["path"]) == \
        ph.photo_basename(v, w["start_date"], "canopy") + ".jpg"            # guardada con el nuevo


def test_drive_connect_errors_are_explained_and_logged(db):
    import threading
    from drive_backup import DriveBackup, DriveError, explain
    assert "SHA-1" in explain("com.google.android.gms.common.api.ApiException: 10: ")

    class Auth:
        def get_token(self, interactive):
            raise DriveError("com.google.android.gms.common.api.ApiException: 10: ")

    drive = DriveBackup(db, authorizer=Auth(), transport=lambda *a: (200, b"{}"), metered=lambda: False)
    got, ev = {}, threading.Event()
    drive.connect(lambda ok, msg: (got.update(ok=ok, msg=msg), ev.set()))
    assert ev.wait(5)
    assert got["ok"] is False and "SHA-1" in got["msg"]
    log = drive.diagnostics()
    assert "✗" in log[0] and "SHA-1" in log[0] and "Conectando" in log[-1]
    assert drive.status()["enabled"] is False and "SHA-1" in drive.status()["message"]


def test_v3_sector_irrigation_gps_and_names(db, tmp_path):
    import sqlite3
    import geo
    # Base v2 sin columnas nuevas → se agregan sin perder datos.
    old = tmp_path / "v2.sqlite3"
    d = Database(str(old))
    vid = d.list_varieties()[0]["id"]
    d.close()
    con = sqlite3.connect(old)
    con.executescript("""
        CREATE TABLE v2 AS SELECT id, name, code, notes, active, sort_order, created_at, updated_at FROM varieties;
        PRAGMA foreign_keys=OFF;
        DROP TABLE varieties; ALTER TABLE v2 RENAME TO varieties;""")
    con.close()
    d = Database(str(old))
    cols = {r[1] for r in d.conn.execute("PRAGMA table_info(varieties)")}
    assert {"sector", "irrigation"} <= cols
    d.update_variety(vid, sector=1, irrigation=2)
    v = d.get_variety(vid)
    assert ph.photo_basename(v, "2026-09-28", "canopy") == f"20260928-{ph.variety_tag(v['name'], v['code'])}S1ER2G"
    d.close()

    # Solo equipo de riego / sin nada
    assert ph.photo_basename({"name": "Meeker", "code": "MEE", "irrigation": 3}, "2026-09-21", "detail") == "20260921-MeeER3D"
    new_id = db.add_variety("Tulameen", code="TUL", sector=10, irrigation=4)
    assert ph.location_tag(db.get_variety(new_id)) == "S10ER4"

    # GPS: EXIF de una foto y guardado en el registro
    from PIL import Image
    img = Image.new("RGB", (64, 64), (40, 120, 40))
    exif = Image.Exif()
    exif[0x8825] = {1: "S", 2: (33.0, 27.0, 4.428), 3: "W", 4: (70.0, 39.0, 44.676)}
    p = str(tmp_path / "gps.jpg")
    img.save(p, exif=exif)
    lat, lon = geo.exif_gps(p)
    assert abs(lat + 33.45123) < 1e-5 and abs(lon + 70.66241) < 1e-5
    assert geo.exif_gps(synthetic_photo(55, "detail", str(tmp_path / "n.jpg"), 0)) is None

    week = db.current_week()
    obs = db.get_or_create_observation(new_id, week["id"])
    db.update_observation(obs["id"], latitude=lat, longitude=lon, gps_accuracy=6.0, gps_source="gps")
    rep = ReportGenerator(db, str(tmp_path / "out"))
    html = open(rep.weekly(week["id"]).path, encoding="utf-8").read()
    assert "-33.451230, -70.662410" in html and "openstreetmap.org/?mlat=-33.451230" in html

    # Matemática de teselas: ida y vuelta
    x, y = geo.latlon_to_tile(lat, lon, 17)
    lat2, lon2 = geo.tile_to_latlon(x, y, 17)
    assert abs(lat2 - lat) < 1e-9 and abs(lon2 - lon) < 1e-9


def test_import_with_coordinates(db, tmp_path):
    from importer import import_file, write_template
    path = write_template(str(tmp_path / "plantilla.csv"))
    import_file(db, path, train_ai=False)
    v = next(x for x in db.list_varieties() if x["name"] == "Meeker")
    rows = db.query("SELECT latitude, longitude, gps_source FROM observations WHERE variety_id=? "
                    "AND latitude IS NOT NULL", (v["id"],))
    assert rows and abs(rows[0]["latitude"] + 33.45123) < 1e-6 and rows[0]["gps_source"] == "histórico"


def test_gps_keeps_best_reading_and_stops_at_10m():
    import geo

    class Loc:
        def __init__(self, lat, lon, acc):
            self.lat, self.lon, self.acc = lat, lon, acc
        def hasAccuracy(self): return True
        def getAccuracy(self): return self.acc
        def getLatitude(self): return self.lat
        def getLongitude(self): return self.lon

    queue = []                              # hace de reloj de Kivy (sin Kivy en las pruebas)

    def run_queue():
        while queue:
            queue.pop(0)()

    got, prog = [], []
    req = geo.LocationRequest(lambda *a: got.append(a), lambda m: got.append(("error", m)),
                              lambda *a: prog.append(a[2]), schedule=queue.append)
    for acc in (48, 30, 35, 22):          # 35 es peor que 30: se ignora
        req._offer(Loc(-33.45, -70.66, acc))
    run_queue()
    assert prog == [48, 30, 22] and not got
    req._offer(Loc(-33.4512, -70.6624, 8))  # alcanza el objetivo (±10 m) → termina solo
    run_queue()
    assert got == [(-33.4512, -70.6624, 8.0)]
    req._offer(Loc(0, 0, 3))                # después de terminar no cambia nada
    run_queue()
    assert len(got) == 1

    # «Usar ahora» o fin del tiempo: entrega la mejor lectura aunque no llegue a 10 m
    got2 = []
    req2 = geo.LocationRequest(lambda *a: got2.append(a), lambda m: got2.append(("error", m)))
    req2._offer(Loc(-33.1, -70.1, 25))
    req2.finish()
    assert got2 == [(-33.1, -70.1, 25.0)]
    req3 = geo.LocationRequest(lambda *a: None, lambda m: got2.append(("error", m)))
    req3.finish()
    assert got2[-1][0] == "error"


def test_skipped_week_excluded_from_reports(db, tmp_path):
    from reporter import report_summary
    season = 2026
    db.set_season_start(season, dt.date(2026, 9, 7))
    db.ensure_weeks(season, 3)
    ws = db.list_weeks(season)
    v = db.list_varieties()[0]
    for w in ws:
        obs = db.get_or_create_observation(v["id"], w["id"])
        db.update_observation(obs["id"], bbch_code=10 + w["week_number"], bbch_label="x")
    db.set_week_skipped(ws[1]["id"], True)
    assert [w["week_number"] for w in db.list_weeks(season, include_skipped=False)] == [1, 3]
    assert len(db.list_weeks(season)) == 3                         # no se borra nada
    assert [r["week_number"] for r in db.variety_timeline(v["id"], season)] == [1, 3]
    assert report_summary(db, "period", season, week_from=1, week_to=3)["weeks"] == 2
    rep = ReportGenerator(db, str(tmp_path / "out"))
    html = open(rep.period(season, 1, 3).path, encoding="utf-8").read()
    import re
    heads = re.findall(r'<th class="w"[^>]*>(S\d+)</th>', html)   # columnas de la tabla
    assert heads == ["S37", "S39"]                                 # semana del año
    db.set_week_skipped(ws[1]["id"], False)
    assert len(db.list_weeks(season, include_skipped=False)) == 3


def test_each_phone_keeps_its_own_configuration(tmp_path):
    """Teléfono B: se borran las 10 variedades de fábrica y se crean otras. Al reabrir la
    app (reinicio o actualización con migraciones) NO vuelven las de fábrica."""
    path = str(tmp_path / "telefono_b.sqlite3")
    d = Database(path)
    for v in d.list_varieties(include_archived=True):
        d.delete_variety(v["id"], purge=True)
    d.add_variety("Heritage", code="HER", sector=3, irrigation=1)
    d.add_variety("Tulameen", code="TUL")
    d.set_setting("reminder", {"weekday": 2})
    d.close()
    d = Database(path)                       # «actualización»: init_schema + seed_defaults
    assert [v["name"] for v in d.list_varieties()] == ["Heritage", "Tulameen"]
    assert d.get_variety(d.list_varieties()[0]["id"])["sector"] == 3
    assert d.get_setting("reminder") == {"weekday": 2}
    d.close()


def test_week_of_year_titles():
    # Semana del año ISO-8601 y año calendario: «Semana xx, año 202x».
    assert ph.week_title("2026-08-10") == "Semana 33, año 2026"
    assert ph.week_title("2026-09-07") == "Semana 37, año 2026"
    assert ph.week_title("2026-12-28") == "Semana 53, año 2026"
    assert ph.week_title("2027-01-04") == "Semana 1, año 2027"
    assert ph.week_short({"start_date": "2026-09-28"}) == "S40"


def test_variety_attachments_in_report_and_backup(db, tmp_path):
    from data_transfer import full_backup, restore
    season = 2026
    v = db.list_varieties()[0]
    p = synthetic_photo(55, "canopy", str(tmp_path / "adj.jpg"), 1)
    aid = db.add_attachment(v["id"], season, p, "Daño por helada", source="gallery")
    db.add_attachment(v["id"], season + 1, p, "otra temporada")
    assert [a["caption"] for a in db.list_attachments(v["id"], season)] == ["Daño por helada"]
    db.set_attachment_caption(aid, "  Daño por helada en yemas ")
    assert db.list_attachments(v["id"], season)[0]["caption"] == "Daño por helada en yemas"
    assert ph.photo_basename(v, "2026-10-02", "attachment").startswith("20261002-") \
        and ph.photo_basename(v, "2026-10-02", "attachment").endswith("A")
    html = open(ReportGenerator(db, str(tmp_path / "out")).variety(v["id"], season).path,
                encoding="utf-8").read()
    assert "Fotos adjuntas" in html and "Daño por helada en yemas" in html and "otra temporada" not in html

    zpath = full_backup(db, str(tmp_path))
    os.remove(p)
    fresh = Database(str(tmp_path / "nuevo.sqlite3"))
    restore(fresh, zpath)
    rows = fresh.query("SELECT path FROM variety_attachments")
    assert len(rows) == 2 and all(os.path.exists(r["path"]) for r in rows)
    fresh.close()

    db.delete_attachment(aid)
    assert db.list_attachments(v["id"], season) == []


def test_ai_knowledge_shared_between_phones(tmp_path):
    """Dos teléfonos independientes intercambian lo aprendido sin duplicar ni borrar."""
    from ai_share import export_knowledge, import_knowledge
    a = Database(str(tmp_path / "a.sqlite3"))
    b = Database(str(tmp_path / "b.sqlite3"))
    ca, cb = PhenologyClassifier(a, HandcraftedExtractor()), PhenologyClassifier(b, HandcraftedExtractor())
    for i, code in enumerate((15, 15, 61, 85)):
        ca.add_reference(synthetic_photo(code, "detail", str(tmp_path / f"a{i}.jpg"), i), code)
    cb.add_reference(synthetic_photo(71, "detail", str(tmp_path / "b0.jpg"), 9), 71)
    a.upsert_bbch(61, "Inicio de floración", "10 % de flores abiertas", "flor petalo blanco",
                  source="user")
    a.add_document("Guía BBCH frambueso", None, "61 Inicio de floración ...", 1)

    pkg_a, n = export_knowledge(a, str(tmp_path))
    assert n == 4
    res = import_knowledge(b, pkg_a, cb)
    assert res.added == 4 and res.known == 0 and res.documents == 1 and res.stages >= 1
    assert b.reference_counts() == {15: 2, 61: 1, 71: 1, 85: 1}
    assert "petalo" in next(s for s in b.list_bbch() if s["code"] == 61)["keywords"]
    again = import_knowledge(b, pkg_a, cb)                  # mismo paquete: nada nuevo
    assert again.added == 0 and again.known == 4 and again.documents == 0

    pkg_b, _ = export_knowledge(b, str(tmp_path))           # y de vuelta: ambos iguales
    back = import_knowledge(a, pkg_b, ca)
    assert back.added == 1 and a.reference_counts() == b.reference_counts()
    # Las miniaturas viajan: el otro teléfono puede re-entrenar con sus propias fotos.
    assert all(r["image_path"] and os.path.exists(r["image_path"])
               for r in b.list_references() if r["photo_id"] is None)
    assert cb.suggest(str(tmp_path / "a2.jpg"), week_number=10).code is not None
    a.close()
    b.close()


def test_weekly_attachments_and_custom_measures(db, tmp_path):
    """Fotos adjuntas por semana y mediciones propias (imágenes o planilla) → informes,
    Excel y copia de seguridad."""
    import re
    from data_transfer import full_backup, restore
    from measures_export import as_number, export_measures
    week = db.current_week(dt.date(2026, 9, 30))
    v = db.list_varieties()[0]
    db.get_or_create_observation(v["id"], week["id"])
    adj = synthetic_photo(55, "canopy", str(tmp_path / "adj.jpg"), 1)
    db.add_attachment(v["id"], week["season"], adj, "Daño por helada en yemas", week_id=week["id"])
    assert len(db.list_attachments(v["id"], week_id=week["id"])) == 1
    assert db.list_attachments(v["id"], week["season"], general=True) == []

    blank = db.add_measure("Planilla nueva", "table")              # columnas por defecto
    assert db.get_measure(blank)["columns"] == ["Columna 1", "Columna 2", "Columna 3"]
    assert db.add_measure_column(blank) == "Columna 4"
    db.add_entry(blank, week["id"], data={"Columna 1": "5"})
    db.add_entry(blank, week["id"], data={})                          # fila vacía: no cuenta
    db.rename_measure_column(blank, "Columna 1", "Altura (cm)")
    assert db.get_measure(blank)["columns"][0] == "Altura (cm)"
    assert db.list_entries(blank)[0]["data"] == {"Altura (cm)": "5"}  # el dato se mueve
    with pytest.raises(ValueError):
        db.rename_measure_column(blank, "Columna 2", "Altura (cm)")   # nombre repetido
    db.delete_measure_column(blank, "Altura (cm)")
    assert db.list_entries(blank)[0]["data"] == {}
    db.delete_measure(blank)
    tab = db.add_measure("Largo de laterales", "table", ["Planta", "Largo (cm)", "Planta"])
    assert db.get_measure(tab)["columns"] == ["Planta", "Largo (cm)"]      # sin repetir
    db.add_entry(tab, week["id"], v["id"], data={"Planta": "1", "Largo (cm)": "23,5"})
    db.add_entry(tab, week["id"], None, data={"Planta": "2", "Largo (cm)": "19"})
    db.add_entry(tab, week["id"], None, data={})                      # fila agregada y vacía
    img = db.add_measure("Plagas", "images")
    pimg = synthetic_photo(70, "detail", str(tmp_path / "plaga.jpg"), 2)
    e = db.add_entry(img, week["id"], path=pimg)
    db.update_entry(e, caption="Arañita roja", variety_id=v["id"])
    counts = {m["name"]: m["n"] for m in db.list_measures(week["id"])}
    assert counts == {"Largo de laterales": 2, "Plagas": 1}
    db.update_measure(tab, columns=["Planta", "Largo (cm)", "N° frutos"])   # columna nueva

    rep = ReportGenerator(db, str(tmp_path / "out"))
    weekly = open(rep.weekly(week["id"]).path, encoding="utf-8").read()
    assert "Daño por helada en yemas" in weekly and "Mediciones de la semana" in weekly
    assert "Largo de laterales" in weekly and "23,5" in weekly and "Arañita roja" in weekly
    variety = open(rep.variety(v["id"], week["season"]).path, encoding="utf-8").read()
    assert "Daño por helada en yemas" in variety and "23,5" in variety and "19" not in \
        re.sub(r"<[^>]+>", " ", variety.split("<h2>Mediciones</h2>")[1])   # solo su variedad

    assert as_number("23,5") == 23.5 and as_number("12") == 12 and as_number("12 cm") is None
    path = export_measures(db, [tab, img], week["season"], str(tmp_path))
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        s1 = zf.read("xl/worksheets/sheet1.xml").decode()
        book = zf.read("xl/workbook.xml").decode()
    assert {"[Content_Types].xml", "xl/workbook.xml", "xl/styles.xml",
            "xl/worksheets/sheet2.xml"} <= set(names)
    assert 'name="Largo de laterales"' in book and 'name="Plagas"' in book
    assert "<v>23.5</v>" in s1 and "N° frutos" in s1 and "Semana del año" in s1 and "<v>40</v>" in s1

    zpath = full_backup(db, str(tmp_path))
    os.remove(adj)
    os.remove(pimg)
    fresh = Database(str(tmp_path / "nuevo.sqlite3"))
    restore(fresh, zpath)
    for table in ("variety_attachments", "measure_entries"):
        paths = [r["path"] for r in fresh.query(f"SELECT path FROM {table} WHERE path IS NOT NULL")]
        assert paths and all(os.path.exists(p) for p in paths)
    fresh.close()
    db.delete_measure(tab)
    assert db.list_entries(tab) == []


def test_photo_names_year_month_day_and_rename_existing(db, tmp_path):
    """Nombres aaaammdd (20260928-C11G) y paso de las fotos ya existentes (28092026-C11G):
    archivos de la app + base, cola de Drive y archivos ya subidos a Drive."""
    import json
    from drive_backup import DriveBackup
    from photo_rename import migrate_local, new_name
    assert new_name("28092026-C11G.jpg") == "20260928-C11G.jpg"
    assert new_name("28092026-C11S1ER2G-2.jpg") == "20260928-C11S1ER2G-2.jpg"
    assert new_name("20260928-C11G.jpg") is None          # ya está en el formato nuevo
    assert new_name("20261231-MeeD.jpg") is None and new_name("semanal_2026_S40.html") is None
    assert ph.photo_basename({"name": "Meeker", "code": "MEE"}, "2026-09-21", "detail",
                             legacy=True) == "21092026-MeeD"

    week = db.current_week(dt.date(2026, 9, 30))
    v = db.list_varieties()[0]
    obs = db.get_or_create_observation(v["id"], week["id"])
    old = synthetic_photo(55, "canopy", str(tmp_path / "28092026-C11G.jpg"), 1)
    keep = synthetic_photo(55, "detail", str(tmp_path / "20260928-C11D.jpg"), 2)
    pid = db.add_photo(obs["id"], "canopy", old)
    db.add_photo(obs["id"], "detail", keep)
    att = synthetic_photo(40, "canopy", str(tmp_path / "28092026-C11A.jpg"), 3)
    db.add_attachment(v["id"], 2026, att, "x", week_id=week["id"])
    # Ya subida a Drive con el nombre antiguo, y otra en cola.
    db.execute("INSERT INTO drive_queue(photo_id, path, name, status, drive_id, created_at) "
               "VALUES (?,?,?,?,?,?)", (pid, old, "Año 2026/Semana 40/28092026-C11G.jpg", "done",
                                        "f9", "2026-09-28T10:00:00"))
    db.execute("INSERT INTO drive_queue(photo_id, path, name, created_at) VALUES (NULL,?,?,?)",
               (att, "Año 2026/Semana 40/Adjuntas/28092026-C11A.jpg", "2026-09-28T10:00:00"))

    res = migrate_local(db)
    assert res == {"renamed": 2, "missing": 0}
    names = sorted(os.path.basename(r["path"]) for r in db.query("SELECT path FROM photos"))
    assert names == ["20260928-C11D.jpg", "20260928-C11G.jpg"]
    assert os.path.exists(tmp_path / "20260928-C11G.jpg") and not os.path.exists(old)
    assert os.path.basename(db.query_one("SELECT path FROM variety_attachments")["path"]) == "20260928-C11A.jpg"
    pending = db.query_one("SELECT * FROM drive_queue WHERE status='pending'")
    assert pending["name"].endswith("/Adjuntas/20260928-C11A.jpg") and os.path.exists(pending["path"])
    assert migrate_local(db) == {"renamed": 0, "missing": 0}            # idempotente

    patched = []

    def transport(method, url, headers, body):
        if method == "PATCH":
            patched.append((url, json.loads(body)))
            return 200, b'{"id": "f9"}'
        if method == "GET":
            return 200, b'{"files": []}'
        return 200, json.dumps({"id": f"x{len(patched)}"}).encode()

    class Auth:
        def get_token(self, interactive):
            return "t"

    db.set_setting("drive_enabled", True)
    drive = DriveBackup(db, authorizer=Auth(), transport=transport, metered=lambda: False)
    drive.flush()
    assert patched == [("https://www.googleapis.com/drive/v3/files/f9?fields=id",
                        {"name": "20260928-C11G.jpg"})]
    assert db.query_one("SELECT name FROM drive_queue WHERE drive_id='f9'")["name"].endswith("/20260928-C11G.jpg")
    drive.flush()
    assert len(patched) == 1                                           # una sola vez


def test_pdf_reports_all_kinds_and_photo_mode(db, tmp_path):
    """Los cuatro informes salen en PDF válido (texto legible, fotos incrustadas) y se
    puede elegir qué foto representativa incluir: detalle, general o ambas."""
    import pypdf
    pairs = _fill_week(db, tmp_path)
    v, w = pairs[0]
    rep = ReportGenerator(db, str(tmp_path / "out"))
    week = db.get_week(w["id"])
    paths = [rep.weekly(w["id"], "pdf").path, rep.period(2026, 1, 3, "pdf").path,
             rep.variety(v["id"], 2026, "pdf").path, rep.matrix(2026, package="pdf").path]
    for p in paths:
        assert p.endswith(".pdf")
        reader = pypdf.PdfReader(p)
        text = "".join(pg.extract_text() for pg in reader.pages)
        assert "AeonCrop" in text and "Página 1 de" in text
    weekly = pypdf.PdfReader(paths[0])
    text = "".join(pg.extract_text() for pg in weekly.pages)
    assert ph.week_title(week) in text and v["name"] in text and "Registro fotográfico" in text

    def jpeg_count(path):
        xo = pypdf.PdfReader(path).pages[0]["/Resources"].get("/XObject") or {}
        return len(xo) - 1      # sin contar el logo de la app (primera hoja)

    full = jpeg_count(paths[0])
    rep.photo_mode = "detail"
    only_detail = jpeg_count(rep.weekly(w["id"], "pdf").path)
    rep.photo_mode = "canopy"
    canopy_pdf = rep.weekly(w["id"], "pdf").path
    assert full == 2 * only_detail == 2 * jpeg_count(canopy_pdf)    # 2 variedades × 2 tipos
    data = pypdf.PdfReader(canopy_pdf).attachments["aeoncrop_semanal.json"][0]
    import json
    cards = [c for c in json.loads(data)["cards"] if c["photos"]]
    assert len(cards) == 2 and all(set(c["photos"]) == {"canopy"} for c in cards)


def test_workspaces_migration_isolation_and_backup(tmp_path):
    """Al actualizar: lo existente pasa a I+D › Nuevas variedades (NV), se crean los
    predios AM y LE, la IA y los ajustes del teléfono quedan en la base común, cada
    ensayo está aislado y el respaldo completo devuelve todo."""
    import json
    from data_transfer import full_backup, restore
    from drive_backup import DriveBackup
    from photo_rename import migrate_local
    from workspaces import Workspaces, suggest_code
    data = tmp_path / "datos"
    data.mkdir()
    # --- teléfono con la versión anterior: una sola base con datos, IA y Drive conectado
    old = Database(str(data / "fenorubus.sqlite3"))
    week = old.current_week(dt.date(2026, 9, 30))
    v = old.list_varieties()[0]
    obs = old.get_or_create_observation(v["id"], week["id"])
    photo = synthetic_photo(40, "detail", str(data / "20260928-C11D.jpg"), 1)
    pid = old.add_photo(obs["id"], "detail", photo)
    clf = PhenologyClassifier(old, HandcraftedExtractor())
    clf.add_reference(photo, 19, photo_id=pid)
    old.set_setting("drive_enabled", True)
    old.set_setting("report_photo_mode", "detail")
    n_var = len(old.list_varieties())
    old.close()

    wss = Workspaces(str(data))
    assert [(w["code"], w["name"], w["profile"]) for w in wss.list()] == [
        ("NV", "Nuevas variedades", "id"), ("AM", "El Amanecer", "predio"), ("LE", "La Esperanza 2", "predio")]
    assert wss.last()["code"] == "NV"
    nv = wss.open(wss.by_code("NV"))
    am = wss.open(wss.by_code("AM"))
    assert len(nv.list_varieties()) == n_var and am.list_varieties() == []      # aislados
    assert nv.get_setting("drive_enabled") is True and am.get_setting("drive_enabled") is True
    assert am.get_setting("report_photo_mode") == "detail"                       # ajustes del teléfono
    assert nv.reference_counts() == {19: 1} == am.reference_counts()              # IA compartida
    assert nv.list_detail_photos()[0]["in_reference"] == 1
    am.set_setting("season_start:2026", "2026-09-01")                            # ajuste del ensayo
    assert nv.get_setting("season_start:2026") is None

    # --- código del ensayo en los nombres de foto (las existentes se renombran)
    assert ph.photo_basename(v, "2026-09-28", "canopy", trial="AM").startswith("20260928-AM-")
    assert migrate_local(nv)["renamed"] == 1
    new_path = nv.query_one("SELECT path FROM photos")["path"]
    assert os.path.basename(new_path) == "20260928-NV-C11D.jpg" and os.path.exists(new_path)
    assert nv.list_references()[0]["image_path"] == new_path
    assert migrate_local(nv)["renamed"] == 0

    # --- nuevos ensayos: validaciones y código sugerido
    assert suggest_code("Fertilización nitrogenada", wss.codes()) == "FN"
    with pytest.raises(ValueError):
        wss.create("id", "variedades", "Otro", "NV")
    fe = wss.create("id", "tratamientos", "Fertilización", "FE")
    assert os.path.basename(wss.path(fe)) == "FE.sqlite3"

    # --- Drive: carpeta por ensayo y lo antiguo se mueve a la carpeta de NV
    assert DriveBackup(am).week_path("2026-09-28") == "Predio/El Amanecer/Año 2026/Semana 40 · 28-09-2026"
    calls = []

    def transport(method, url, headers, body):
        calls.append((method, url))
        if method == "GET" and "in+parents" in url and "Nuevas" not in url and "I%2BD" not in url:
            if "%27root%27" in url or "root" not in url:
                pass
            return 200, json.dumps({"files": [{"id": "y26", "name": "Año 2026"},
                                              {"id": "bk", "name": "Respaldos"},
                                              {"id": "x", "name": "I+D"}]}).encode()
        if method == "GET":
            return 200, b'{"files": []}'
        return 200, json.dumps({"id": f"n{len(calls)}"}).encode()

    class Auth:
        def get_token(self, interactive):
            return "t"

    drive = DriveBackup(nv, authorizer=Auth(), transport=transport, metered=lambda: False)
    assert drive.relocate_legacy() == 2
    moved = [u for m, u in calls if m == "PATCH"]
    assert len(moved) == 2 and all("removeParents" in u for u in moved)
    assert drive.relocate_legacy() == 0                                           # una sola vez

    # --- informes con el ensayo en el subtítulo y su código en el nombre
    rep = ReportGenerator(nv, str(tmp_path / "out"))
    r = rep.weekly(week["id"])
    assert os.path.basename(r.path).startswith("semanal_NV_2026_S40")
    assert "I+D · Nuevas variedades" in open(r.path, encoding="utf-8").read()

    # --- respaldo completo de todo el teléfono y restauración
    zpath = full_backup(nv, str(tmp_path), workspaces=wss)
    os.remove(new_path)
    nv.execute("DELETE FROM observations")
    res = restore(nv, zpath, workspaces=wss)
    assert res.photos_restored >= 1 and nv.query_one("SELECT COUNT(*) AS n FROM observations")["n"] == 1
    assert os.path.exists(nv.query_one("SELECT path FROM photos")["path"])
    assert nv.reference_counts() == {19: 1}
    assert {w["code"] for w in wss.list()} >= {"NV", "AM", "LE", "FE"}
    wss.close()


def test_bbch_scale_canes_laterals_and_substages(db, tmp_path):
    """Escala de la tabla (cañas anuales / brotes laterales) con subestadios 89-1 … 89-9:
    se muestran «89-1», se ordenan entre 89 y 91 y funcionan en IA e informes."""
    assert ph.code_str(891) == "89-1" and ph.code_str(7) == "07" and ph.code_str(553) == "55-3"
    assert ph.parse_bbch_code("BBCH 89-3: 30 % cosechado") == 893 and ph.parse_bbch_code("891") == 891
    assert ph.macro_of(891) == 8 and ph.bbch_value(891) == 89.1
    codes = [r["code"] for r in db.list_bbch()]
    assert codes.index(89) < codes.index(891) < codes.index(899) < codes.index(91)
    names = db.bbch_names()
    assert names[9] == "Laterales: orejas de ratón · Cañas: los brotes rompen la superficie del suelo"
    assert names[97].startswith("Cañas: ") and "Laterales: " in names[97]
    assert names[8] == "Brotes laterales: puntas verdes" and names[14] == "Cuarta hoja desplegada"
    assert names[67] == "La mayoría de las flores sin pétalos" and "sin pétalos" in names[61]
    assert names[31].startswith("Cañas anuales: 10 %") and names[7].startswith("Brotes laterales")
    assert ph.bbch_label(891, names) == "BBCH 89-1: 10 % de los frutos cosechados"
    assert {1, 3, 19, 87} <= set(codes)                       # anteriores conservados
    # Tramos completos (nov. 2026): cañas 30–39, fruto 70–79 y maduración 80–86.
    assert {30, 32, 34, 35, 37, 38, 70, 72, 74, 76, 78, 80, 82, 83, 84, 86} <= set(codes)
    assert names[80] == "Frutos verde intenso con drupéolos hinchados"
    assert codes.index(51) < codes.index(53) < codes.index(55) and 553 not in codes

    # Una base con la escala anterior se actualiza sin pisar lo editado por el usuario.
    db.execute("DELETE FROM meta WHERE key='bbch_scale'")
    db.upsert_bbch(65, "Plena floración", "antigua", "", source="base")
    db.upsert_bbch(61, "Mi nombre", "editado", "", source="user")
    db.execute("DELETE FROM bbch_stages WHERE code=893")
    db.upsert_bbch(553, "Los tallos florales se estiran (capullos juntos)", "", "", source="base")
    db.upsert_bbch(35, "Brotes al 50 %", "", "", source="base")                 # nombre antiguo
    db.add_reference(553, "x", b"\0" * 8, 2, None, None)          # versión con «55-3»
    assert db.refresh_bbch_scale() > 0
    names = db.bbch_names()
    assert names[65].startswith("Final de la floración") and names[61] == "Mi nombre" and 893 in names
    assert names[35].startswith("Cañas anuales: 50 %") and 553 not in names and names[53].startswith("Los tallos florales se estiran (capullos juntos)")
    assert 553 not in db.reference_counts() and db.reference_counts()[53] == 1
    db.execute("DELETE FROM ai_references")

    # IA: referencias en 89-1 -> sugiere 89-1 (código real) y explica con «89-1».
    clf = PhenologyClassifier(db, HandcraftedExtractor())
    for i in range(4):
        clf.add_reference(synthetic_photo(87, "detail", str(tmp_path / f"h{i}.jpg"), i), 891)
    s = clf.suggest(str(tmp_path / "h0.jpg"))
    assert s.code in {r["code"] for r in db.list_bbch()}
    assert all(isinstance(c, int) for c, _p in s.top)
    assert clf.evaluate()["n"] == 4

    # Informes: 89-1 en la tabla y en el heatmap; hito «Inicio cosecha» lo reconoce.
    w = db.current_week(dt.date(2026, 10, 30))
    v = db.list_varieties()[0]
    obs = db.get_or_create_observation(v["id"], w["id"])
    db.update_observation(obs["id"], bbch_code=891, bbch_label=ph.bbch_label(891, names))
    rep = ReportGenerator(db, str(tmp_path / "out"))
    html = open(rep.weekly(w["id"]).path, encoding="utf-8").read()
    assert "BBCH 89-1" in html
    matrix = open(rep.matrix(w["season"]).path, encoding="utf-8").read()
    assert ">89-1<" in matrix and "≥89-1" in matrix
    assert rep.matrix(w["season"], package="pdf").path.endswith(".pdf")

    # Registros guardados con 553 pasan a 53 al abrir la base.
    db.update_observation(obs["id"], bbch_code=553, ai_code=553)
    db._remap_bbch_codes()
    o = db.query_one("SELECT bbch_code, ai_code FROM observations WHERE id=?", (obs["id"],))
    assert (o["bbch_code"], o["ai_code"]) == (53, 53)


def test_treatments_by_replicates_trial_and_report(tmp_path):
    """Ensayo de tratamientos × repeticiones: parcelas T1R1…, ANOVA, letras e informe PDF."""
    import trial_stats as st
    from workspaces import Workspaces
    wss = Workspaces(str(tmp_path / "data"))
    ws = wss.create("id", "tratamientos", "Fertilización", "FE")
    db = wss.open(ws)
    assert db.is_trial and db.list_varieties() == []
    assert db.setup_trial(3, 4) == {"added": 12, "restored": 0, "archived": 0}
    names = [v["name"] for v in db.list_varieties()]
    assert names[:5] == ["T1R1", "T1R2", "T1R3", "T1R4", "T2R1"] and len(names) == 12
    db.update_treatment(1, "Testigo", "Sin fertilizar")
    trts = db.list_treatments()
    assert [t["label"] for t in trts] == ["T1 · Testigo", "T2", "T3"] and len(trts[0]["parcels"]) == 4
    # Foto de una parcela: lleva el código del ensayo y la parcela.
    p = db.list_varieties()[0]
    assert ph.photo_basename(p, "2026-10-05", "detail", trial="FE").startswith("20261005-FE-T1R1")

    # Reducir archiva (no borra) y aumentar restaura.
    assert db.setup_trial(2, 4)["archived"] == 4 and len(db.list_varieties()) == 8
    assert db.setup_trial(3, 4)["restored"] == 4 and len(db.list_varieties()) == 12

    # Datos: T2 adelantado; T1 y T3 parecidos.
    weeks = [db.current_week(dt.date(2026, 10, 5) + dt.timedelta(days=7 * i)) for i in range(3)]
    base = {1: [55, 61, 65], 2: [61, 65, 71], 3: [55, 59, 65]}
    m = db.add_measure("Largo de brotes", "table", ["Largo (cm)", "Obs."])
    for v in db.list_varieties():
        for i, w in enumerate(weeks):
            o = db.get_or_create_observation(v["id"], w["id"])
            code = base[v["treatment"]][i] + (2 if v["rep"] in (2, 4) and i == 1 else 0)
            db.update_observation(o["id"], bbch_code=code)
        for sub in (0, 1):   # dos submuestras por parcela
            db.add_entry(m, weeks[2]["id"], v["id"],
                         data={"Largo (cm)": f"{10 * v['treatment'] + v['rep'] * .3 + sub:.1f}".replace(".", ","),
                               "Obs.": "ok"})
    a = st.anova({(t, r): float(base[t][0] + r * .1) for t in (1, 2, 3) for r in (1, 2, 3, 4)})
    assert a["design"] == "bloques completos al azar" and a["p"] < 0.001
    assert a["letters"][2] == "a" and a["letters"][1] != "a"

    rep = ReportGenerator(db, str(tmp_path / "out"))
    html = open(rep.treatments(weeks[0]["season"]).path, encoding="utf-8").read()
    assert "T1 · Testigo" in html and "ANOVA por semana" in html and "Largo de brotes" in html
    assert "Bloques completos" in html and "<sup>a</sup>" in html and "Inicio floración" in html
    res = rep.treatments(weeks[0]["season"], package="pdf")
    assert res.path.endswith(".pdf") and "_FE_" in os.path.basename(res.path)
    assert open(res.path, "rb").read(5) == b"%PDF-"
    db.close()
    wss.close()


def test_drive_choose_and_switch_account(db, tmp_path):
    """Conectar abre la lista de cuentas; al cambiar de cuenta lo subido se vuelve a subir
    a la nueva y desconectar revoca el permiso en Google."""
    import threading
    from drive_backup import DriveBackup

    class Auth:
        account = None
        picks = ["ana@gmail.com", "campo@gmail.com"]

        def choose_account(self):
            return self.picks.pop(0)

        def get_token(self, interactive):
            return f"tok-{self.account}"

    calls = []
    auth = Auth()
    drive = DriveBackup(db, authorizer=auth, transport=lambda *a: calls.append(a) or (200, b"{}"),
                        metered=lambda: False)
    drive.flush = lambda: 0      # sin subidas en la prueba

    def connect():
        ev = threading.Event()
        got = {}
        drive.connect(lambda ok, msg: (got.update(ok=ok, msg=msg), ev.set()))
        assert ev.wait(5)
        return got

    got = connect()
    assert got["ok"] and "ana@gmail.com" in got["msg"]
    assert auth.account == "ana@gmail.com" and drive.status()["account"] == "ana@gmail.com"
    db.execute("INSERT INTO drive_queue(path, name, status, drive_id, created_at) "
               "VALUES ('/x.jpg', 'x.jpg', 'done', 'f1', '2026-10-06')")
    drive._sync_account_queue()
    assert db.query_one("SELECT status FROM drive_queue")["status"] == "done"
    db.set_setting("drive_folders", {"a": "b"})

    got = connect()                                       # otra cuenta
    assert got["ok"] and auth.account == "campo@gmail.com"
    assert db.get_setting("drive_folders") == {}           # carpetas de la cuenta anterior
    drive._sync_account_queue()
    row = db.query_one("SELECT status, drive_id FROM drive_queue")
    assert row["status"] == "pending" and row["drive_id"] is None

    drive._token = ("tok-campo", 9e9)
    drive.disconnect()
    for t in threading.enumerate():
        if t is not threading.current_thread() and t.daemon:
            t.join(2)
    assert drive.status()["enabled"] is False
    assert any("oauth2.googleapis.com/revoke" in c[1] for c in calls)


def test_predio_units_named_by_irrigation_and_sector(tmp_path):
    """Predio: «Equipo de riego n, sector m» con la variedad aparte (se puede repetir)."""
    from workspaces import Workspaces
    wss = Workspaces(str(tmp_path / "data"))
    am = wss.by_code("AM")
    db = wss.open(am)
    assert db.is_predio
    a = db.save_unit("Meeker", "MEE", sector=1, irrigation=2)
    b = db.save_unit("Meeker", "MEE", sector=3, irrigation=2)          # misma variedad
    c = db.save_unit("Heritage", "HER", sector=1, irrigation=2)        # mismo sector, otra variedad
    names = {v["id"]: v["name"] for v in db.list_varieties()}
    assert names[a] == "Equipo de riego 2, sector 1" and names[b] == "Equipo de riego 2, sector 3"
    assert names[c] == "Equipo de riego 2, sector 1 · Heritage"
    with pytest.raises(ValueError):
        db.save_unit("Meeker", "", sector=1, irrigation=2)
    v = db.get_variety(a)
    assert v["cultivar"] == "Meeker"
    assert ph.photo_basename(v, "2026-10-05", "detail", trial="AM") == "20261005-AM-MeeS1ER2D"
    # Editar: cambia de sector -> cambia el nombre.
    db.save_unit("Meeker", "MEE", sector=4, irrigation=2, variety_id=a)
    assert db.get_variety(a)["name"] == "Equipo de riego 2, sector 4"
    # Unidades de versiones anteriores (nombre = variedad) se renombran al abrir.
    vid = db.add_variety("Tulameen S5ER1", code="TUL", sector=5, irrigation=1)
    db.close()
    db = wss.open(am)
    v = db.get_variety(vid)
    assert v["name"] == "Equipo de riego 1, sector 5" and v["cultivar"] == "Tulameen"
    db.close()
    wss.close()


def test_drive_missing_files_do_not_block_progress(db, tmp_path):
    """Una foto borrada o reemplazada no deja la subida «pegada» en 181 de 182."""
    from drive_backup import DriveBackup
    drive = DriveBackup(db, authorizer=object(), transport=lambda *a: (200, b"{}"), metered=lambda: False)
    ok = tmp_path / "ok.jpg"
    ok.write_bytes(b"x")
    db.execute("INSERT INTO drive_queue(path, name, status, created_at) VALUES (?, 'ok.jpg', 'done', '2026')",
               (str(ok),))
    db.execute("INSERT INTO drive_queue(path, name, status, error, created_at) "
               "VALUES ('/no/existe.jpg', 'existe.jpg', 'error', 'El archivo ya no existe', '2026')")
    st = drive.status()
    assert (st["done"], st["errors"]) == (1, 1)
    assert any("existe.jpg" in line for line in drive.diagnostics())
    assert drive._skip_missing() == 1
    st = drive.status()
    assert (st["done"], st["errors"], st["pending"]) == (1, 0, 0)    # 1 de 1: completo


def test_variety_catalog_separate_profiles_and_trial_variety(tmp_path):
    """Catálogo de variedades por perfil (I+D / Predio); nunca entran «Código n» ni T1R1."""
    import catalog
    from workspaces import Workspaces
    wss = Workspaces(str(tmp_path / "data"))
    sh = wss.shared
    assert not catalog.is_real_variety("Código 11") and not catalog.is_real_variety("código n° 24")
    assert not catalog.is_real_variety("T1R2") and catalog.is_real_variety("Meeker")
    assert catalog.add(sh, "predio", "Heritage", "HER")
    assert not catalog.add(sh, "predio", "Código 31")
    assert catalog.add(sh, "id", "Meeker", "MEE")
    catalog.add(sh, "predio", "heritage", "HE2")          # mismo nombre: actualiza el código
    assert catalog.entries(sh, "predio") == [{"name": "Heritage", "code": "HE2"}]
    ids = [e["name"] for e in catalog.entries(sh, "id")]
    assert "Meeker" in ids and not any(n.lower().startswith("código") for n in ids)
    # Tratamientos: variedad del ensayo por defecto y otra en un tratamiento.
    ws = wss.create("id", "tratamientos", "Ensayo N", "EN")
    db = wss.open(ws)
    db.setup_trial(2, 2)
    db.set_setting("trial_cultivar", "Meeker")
    db.update_treatment(2, "Alto N", "", "Heritage")
    vs = {t["num"]: t["variety"] for t in db.list_treatments()}
    assert vs == {1: "Meeker", 2: "Heritage"}
    db.close()
    wss.close()


def test_move_trial_to_empty_predio(tmp_path):
    """Teléfono que registraba un predio con una versión antigua: al actualizar, todo
    quedó en I+D › Nuevas variedades. «Mover a Predio» lo pasa a El Amanecer sin copiar
    ni volver a subir: fotos NV -> AM (teléfono, IA y Drive) y NV queda vacío."""
    import json
    from drive_backup import DriveBackup
    from workspaces import Workspaces
    data = tmp_path / "datos"
    data.mkdir()
    old = Database(str(data / "fenorubus.sqlite3"))
    vid = old.add_variety("Wakefield S3ER2", code="WAK", sector=3, irrigation=2)
    week = old.current_week(dt.date(2026, 10, 5))
    obs = old.get_or_create_observation(vid, week["id"])
    old.close()
    wss = Workspaces(str(data))
    nv, am = wss.by_code("NV"), wss.by_code("AM")
    db = wss.open(nv)
    photo = synthetic_photo(55, "detail", str(data / "20261005-NV-WakS3ER2D.jpg"), 1)
    pid = db.add_photo(obs["id"], "detail", photo)
    PhenologyClassifier(db, HandcraftedExtractor()).add_reference(photo, 55, photo_id=pid)
    db.execute("INSERT INTO drive_queue(photo_id, path, name, status, drive_id, created_at) "
               "VALUES (?, ?, ?, 'done', 'file1', '2026')",
               (pid, photo, "I+D/Nuevas variedades/Año 2026/Semana 41 · 05-10-2026/20261005-NV-WakS3ER2D.jpg"))
    db.close()

    busy = wss.open(am)                          # un predio con registros no se toca
    bv = busy.add_variety("X", sector=1, irrigation=1)
    busy.get_or_create_observation(bv, busy.current_week()["id"])
    busy.close()
    with pytest.raises(ValueError, match="ya tiene registros"):
        wss.move_to_predio(nv, am)
    os.remove(wss.path(am))

    res = wss.move_to_predio(nv, am)
    assert (res["old"], res["new"], res["photos"]) == ("NV", "AM", 1)
    pr = wss.open(wss.by_code("AM"))
    v = pr.list_varieties()[0]
    assert v["name"] == "Equipo de riego 2, sector 3" and v["cultivar"] == "Wakefield"
    path = pr.query_one("SELECT path FROM photos")["path"]
    assert os.path.basename(path) == "20261005-AM-WakS3ER2D.jpg" and os.path.exists(path)
    ref = wss.shared.query_one("SELECT workspace, image_path FROM ai_references")
    assert ref == {"workspace": "AM", "image_path": path}
    assert pr.reference_counts() == {55: 1}
    empty = wss.open(wss.by_code("NV"))
    assert empty.list_varieties() == [] and wss.records(wss.by_code("NV")) == 0
    empty.close()
    assert wss.last()["code"] == "AM"

    # Drive: la carpeta del ensayo pasa a la del predio y la foto subida se renombra.
    calls = []

    def transport(method, url, headers, body):
        calls.append((method, url, body))
        if method == "GET":
            return 200, json.dumps({"files": [{"id": "old1", "name": "Año 2026"}]}).encode()
        return 200, json.dumps({"id": "new"}).encode()

    class Auth:
        def get_token(self, interactive):
            return "t"

    pr.set_setting("drive_enabled", True)
    drive = DriveBackup(pr, authorizer=Auth(), transport=transport, metered=lambda: False)
    assert drive.prefix == "Predio/El Amanecer/"
    drive.flush()
    patches = [(u, b) for m, u, b in calls if m == "PATCH"]
    assert any("addParents" in u and "removeParents" in u for u, _ in patches)
    assert any("/file1?" in u and b"20261005-AM-WakS3ER2D.jpg" in b for u, b in patches)
    q = pr.query_one("SELECT name FROM drive_queue")["name"]
    assert q == "Predio/El Amanecer/Año 2026/Semana 41 · 05-10-2026/20261005-AM-WakS3ER2D.jpg"
    assert not pr.get_setting("ws_move_pending")
    pr.close()
    wss.close()


def test_delete_one_week_of_a_measure(db):
    """Basurero de la lista de mediciones: borra solo la semana; la medición sigue."""
    m = db.add_measure("Calibre", "table")
    w1, w2 = db.current_week(dt.date(2026, 10, 5)), db.current_week(dt.date(2026, 10, 12))
    db.add_entry(m, w1["id"], data={"mm": "18"})
    db.add_entry(m, w1["id"], data={"mm": "19"})
    db.add_entry(m, w2["id"], data={"mm": "20"})
    assert db.delete_week_entries(m, w1["id"]) == 2
    assert [e["data"] for e in db.list_entries(m)] == [{"mm": "20"}]
    assert db.get_measure(m) is not None


def test_period_and_matrix_show_measure_progress(db, tmp_path):
    """Período y matriz: mediciones resumidas, una tabla por variable numérica con el
    promedio semanal por variedad y el avance (las columnas de texto no salen)."""
    from pypdf import PdfReader
    season = db.current_week(dt.date(2026, 10, 5))["season"]
    w1, w2 = db.current_week(dt.date(2026, 9, 28)), db.current_week(dt.date(2026, 10, 5))
    v = db.list_varieties()[0]
    m = db.add_measure("Calibre", "table", ["mm", "Obs"])
    db.add_entry(m, w1["id"], v["id"], data={"mm": "10", "Obs": "ok"})
    db.add_entry(m, w1["id"], v["id"], data={"mm": "12"})
    db.add_entry(m, w2["id"], v["id"], data={"mm": "15,5"})
    for w in (w1, w2):
        obs = db.get_or_create_observation(v["id"], w["id"])
        db.update_observation(obs["id"], bbch_code=61)
    rg = ReportGenerator(db, str(tmp_path / "out"))
    lo, hi = sorted((w1["week_number"], w2["week_number"]))
    prog = rg._progress(season, [w for w in db.list_weeks(season) if lo <= w["week_number"] <= hi])
    assert [(p["name"], p["variable"]) for p in prog] == [("Calibre", "mm")]
    assert prog[0]["rows"] == [[v["name"], "11", "15,5", "+4,5"]]
    html = open(rg.period(season, lo, hi, "html").path, encoding="utf-8").read()
    assert "Mediciones · avance semanal" in html and "+4,5" in html
    pdf = rg.period(season, lo, hi, "pdf").path
    text = "".join(p.extract_text() for p in PdfReader(pdf).pages)
    assert "avance semanal" in text and "+4,5" in text
    mx = rg.matrix(season, package="pdf").path
    assert "+4,5" in "".join(p.extract_text() for p in PdfReader(mx).pages)


def test_challenge_modes_keep_playing(db, tmp_path):
    """Sala de juego: se elige el modo (nombrar fotos / subir fotos) y se puede seguir
    jugando después de los 5 desafíos del día; sin fotos para nombrar devuelve None."""
    from ai_game import DailyChallenge
    clf = PhenologyClassifier(db, HandcraftedExtractor())
    db.ensure_weeks(2026, 3)
    for i, v in enumerate(db.list_varieties()[:5]):
        obs = db.get_or_create_observation(v["id"], db.list_weeks(2026)[1]["id"])
        db.add_photo(obs["id"], "detail", synthetic_photo(61, "detail", str(tmp_path / f"m{i}.jpg"), i))
    game = DailyChallenge(db, lambda: clf)
    day = dt.date(2026, 9, 28)
    seen = set()
    while (ch := game.next_challenge("identify", day)) is not None:
        assert ch["kind"] == "identify" and ch["payload"]["photo_id"] not in seen
        seen.add(ch["payload"]["photo_id"])
        game.answer_identify(ch["id"], ch["payload"]["options"][0])
    assert len(seen) == 5 and game.available("identify", day) == 0
    for _ in range(4):                                   # más allá de los 2 de captura del día
        ch = game.next_challenge("capture", day)
        assert ch["kind"] == "capture"
        game.skip(ch["id"])
    assert len(game.challenges(day)) >= 9


def test_predio_map_sectors_and_measure_counts(db):
    """Plano de El Amanecer: 40 sectores «E<equipo>-S<sector>» (los mismos de la app de
    sanidad) y las unidades del predio se ubican por equipo de riego y sector."""
    import json
    from pathlib import Path
    from reporter import report_summary
    plan = json.loads((Path(__file__).resolve().parent.parent / "assets" / "maps" / "AM.json")
                      .read_text(encoding="utf-8"))
    ids = {s["id"] for s in plan["sectors"]}
    assert len(ids) == 40 and "E2-S7" in ids
    for s in plan["sectors"]:
        assert s["id"] == f"E{s['equipo']}-S{s['sector']}"
        assert all(len(r) >= 6 and len(r) % 2 == 0 for r in s["parts"])
        assert all(0 <= x <= plan["w"] + .1 for r in s["parts"] for x in r[0::2])
    vid = db.save_unit("Heritage", "", 7, 2)
    w = db.current_week(dt.date(2026, 10, 5))
    m = db.add_measure("Calibre", "table", ["mm"])
    db.add_entry(m, w["id"], vid, data={"mm": "18"})
    db.add_entry(m, w["id"], vid, data={})            # fila vacía: no cuenta
    assert db.measure_counts(w["season"]) == {vid: 1}
    row = next(r for r in report_summary(db, "matrix", w["season"])["rows"] if r["variety_id"] == vid)
    assert f"E{row['irrigation']}-S{row['sector']}" == "E2-S7"


def test_ai_trainer_is_shared_between_workspaces(tmp_path):
    """El Entrenador IA es uno por teléfono: puntaje y desafíos no cambian al pasar de I+D
    a un predio, y nombra fotos de todos los ensayos y predios (la etiqueta vuelve al
    registro de su propio predio)."""
    import json
    from ai_game import DailyChallenge, detail_photos
    from workspaces import Workspaces
    wss = Workspaces(str(tmp_path))
    nv, am = wss.open(wss.by_code("NV")), wss.open(wss.by_code("AM"))
    nv.set_setting("ai_game", {"xp": 40})      # versión anterior: puntaje en cada ensayo
    am.conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('ai_game', ?)",
                    (json.dumps({"xp": 30, "best": 2}),))
    am.conn.commit()
    week = am.current_week(dt.date(2026, 10, 5))
    vid = am.save_unit("Heritage", "", 7, 2)
    obs = am.get_or_create_observation(vid, week["id"])
    pid = am.add_photo(obs["id"], "detail", synthetic_photo(65, "detail", str(tmp_path / "am.jpg"), 1))
    clf = PhenologyClassifier(nv, HandcraftedExtractor())
    sources = lambda: [nv, am]   # noqa: E731
    g_nv = DailyChallenge(nv, lambda: clf, sources)
    assert g_nv.stats()["xp"] == 70 and g_nv.stats()["best"] == 2
    assert [(p["ws"], p["id"]) for p in detail_photos(sources())] == [("AM", pid)]
    ch = g_nv.next_challenge("identify", day=dt.date(2026, 10, 6), create=False)
    assert ch["payload"]["ws"] == "AM" and ch["payload"]["photo_id"] == pid
    g_nv.answer_identify(ch["id"], 65)
    assert am.get_observation(vid, week["id"])["bbch_code"] == 65
    assert am.referenced_photo_ids() == {pid}
    g_am = DailyChallenge(am, lambda: clf, sources)       # mismo puntaje y desafíos
    assert g_am.stats()["xp"] == g_nv.stats()["xp"] > 70
    assert g_am.challenges(dt.date(2026, 10, 6)) == g_nv.challenges(dt.date(2026, 10, 6))


def test_predio_unit_with_plant_year(tmp_path):
    """Un sector puede tener la misma variedad plantada en años distintos (otra fuente de
    datos); el año se conserva al editar sin indicarlo."""
    from workspaces import Workspaces
    wss = Workspaces(str(tmp_path))
    db = wss.open(wss.by_code("AM"))
    a = db.save_unit("Meeker", "MEE", 1, 1, plant_year=2019)
    b = db.save_unit("Meeker", "MEE", 1, 1, plant_year=2023)
    with pytest.raises(ValueError):
        db.save_unit("Meeker", "", 1, 1, plant_year=2019)
    with pytest.raises(ValueError):
        db.save_unit("Heritage", "", 2, 1, plant_year=1800)
    va, vb = db.get_variety(a), db.get_variety(b)
    assert va["name"] == "Equipo de riego 1, sector 1" and va["plant_year"] == 2019
    assert vb["name"] == "Equipo de riego 1, sector 1 · Meeker" and vb["plant_year"] == 2023
    db.save_unit("Meeker", "MK", 1, 1, variety_id=a)                 # sin año: se conserva
    assert db.get_variety(a)["plant_year"] == 2019
    assert ph.unit_label(db.get_variety(a)) == "Meeker · 2019 · MK"


def test_am_map_upper_sector_1_1_is_one_piece():
    """En el plano, el sector 1-1 (equipo 1) es un polígono arriba y otro abajo."""
    import json
    from pathlib import Path
    plan = json.loads((Path(__file__).resolve().parent.parent / "assets" / "maps" / "AM.json")
                      .read_text(encoding="utf-8"))
    s11 = next(s for s in plan["sectors"] if s["id"] == "E1-S1")
    assert len(s11["parts"]) == 2
    top, low = sorted(s11["parts"], key=lambda p: -max(p[1::2]))
    assert min(top[1::2]) >= max(low[1::2]) - 1      # separadas por el camino horizontal


def test_catalog_code_for_new_sector(tmp_path):
    """Al crear un sector desde el catálogo el código siempre se completa: el del catálogo,
    el de un sector ya creado con esa variedad o la abreviatura derivada."""
    import catalog
    from workspaces import Workspaces
    wss = Workspaces(str(tmp_path))
    db = wss.open(wss.by_code("AM"))
    catalog.add(wss.shared, "predio", "Tulameen", "")          # en el catálogo sin código
    catalog.add(wss.shared, "id", "Tulameen", "TUL")           # pero I+D sí lo tiene
    assert catalog.code_for(wss.shared, "Tulameen", db) == "TUL"
    db.save_unit("Wakefield", "WKF", 3, 2)
    catalog.add(wss.shared, "predio", "Wakefield", "")
    assert catalog.code_for(wss.shared, "Wakefield", db) == "WKF"
    assert catalog.code_for(wss.shared, "Heritage", db) == "HER"


def test_splash_clock_ends_at_logo_time():
    """Logo animado: arranca en 9:10 y al terminar la primera vuelta del minutero (cuando
    llega el último dibujo) marca las 10:10 del logo; después el reloj sigue andando."""
    import ui.splash_timeline as tl
    L = tl.load_layout()
    assert len(L["icons"]) == 5
    m0, h0 = L["minute"]["deg"], L["hour"]["deg"]
    assert tl.hands(L, 0) == pytest.approx((m0, h0 + 30))
    m, h = tl.hands(L, tl.INTRO_S)
    assert abs((m - m0) % 360) < 1e-6 and abs(h - h0) < 1e-6
    assert 1.0 < tl.INTRO_S < 1.4
    last_icon = tl.ICON_DELAY + (len(L["icons"]) - 1) * tl.ICON_STAGGER + tl.ICON_S
    assert abs(last_icon - tl.INTRO_S) < .1             # el último dibujo llega con las 10:10
    assert all(st is not None and st[3] == 1 for st in tl.icons(L, tl.INTRO_S + .1))
    assert tl.hands(L, 5)[0] < tl.hands(L, 4)[0]          # el reloj sigue andando


def test_splash_lottie_matches_timeline():
    """La animación nativa (Lottie) sale de la misma línea de tiempo que la de Kivy: así al
    quitarla no se nota el cambio."""
    import json
    import ui.splash_timeline as tl
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "assets", "splash_lottie.json")
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    assert d["fr"] == tl.LOTTIE_FPS and d["w"] == 1080 and d["h"] == 2340
    assert os.path.getsize(path) < 900 * 1024
    refs = {a["id"] for a in d["assets"]}
    assert all(l.get("refId", next(iter(refs))) in refs for l in d["layers"])
    L = tl.load_layout()
    minute = next(l for l in d["layers"] if l["nm"] == "minute")
    kfs = {k["t"]: k["s"][0] for k in minute["ks"]["r"]["k"]}
    assert len(kfs) > 100
    for f in (0, 30, 90, 300):
        if f in kfs:
            assert kfs[f] == pytest.approx(-tl.hands(L, f / tl.LOTTIE_FPS)[0], abs=1e-2)


def test_week_long_label():
    """Pie de la pantalla de sectores: «Semana 42 del año 2026»."""
    assert ph.week_long("2026-10-12") == "Semana 42 del año 2026"


def test_treatment_meaning_in_cards_and_reports(tmp_path):
    """Ensayo de tratamientos: con T1 = «Testigo» la tarjeta muestra «Testigo» y la parcela
    T1R1 queda como etiqueta chica; los informes la nombran «Testigo (T1R1)»."""
    from reporter import LabeledDB, report_summary
    from workspaces import Workspaces
    wss = Workspaces(str(tmp_path))
    ws = wss.create("id", "tratamientos", "Ensayo nitrógeno", "EN")
    db = wss.open(ws)
    db.setup_trial(2, 2)
    db.update_treatment(1, "Testigo")
    names = db.treatment_names()
    assert names == {1: "Testigo"}
    v11 = next(v for v in db.list_varieties() if v["name"] == "T1R1")
    v21 = next(v for v in db.list_varieties() if v["name"] == "T2R1")
    assert db.parcel_labels(v11, names) == ("Testigo", "T1R1")
    assert db.parcel_labels(v21, names) == ("T2R1", "")        # sin definir: como antes
    assert db.display_name(v11) == "Testigo (T1R1)"
    shown = {v["name"] for v in LabeledDB(db).list_varieties()}
    assert "Testigo (T1R1)" in shown and "T2R1" in shown
    assert db.get_variety(v11["id"])["name"] == "T1R1"          # la base no cambia
    week = db.current_week(dt.date(2026, 10, 5))
    rows = report_summary(db, "matrix", week["season"])["rows"]
    assert "Testigo (T1R2)" in {r["name"] for r in rows}


def test_predio_unit_display_names():
    """Predio: la variedad y su año en grande; equipo y sector aparte (o abreviados)."""
    v = {"name": "Equipo de riego 1, sector 1 · Cascade Harvest", "cultivar": "Cascade Harvest",
         "sector": 1, "irrigation": 1, "plant_year": 2019}
    assert ph.unit_main(v) == "Cascade Harvest · 2019"
    assert ph.unit_place(v) == "Equipo de riego 1 · sector 1"
    assert ph.unit_compact(v) == "Cascade Harvest 2019 · E1-S1"
    assert ph.unit_main(dict(v, plant_year=None)) == "Cascade Harvest"
    assert ph.unit_main({"name": "Meeker"}) == "Meeker" and ph.unit_place({"name": "Meeker"}) == ""


def test_photo_optimizer_keeps_paths(db, tmp_path):
    import numpy as np
    from PIL import Image
    import photo_optimizer as po
    from android_bridge import store_photo
    rng = np.random.default_rng(1)
    big = str(tmp_path / "big.jpg")      # foto «antigua»: 3000 px y calidad alta
    Image.fromarray(rng.integers(0, 255, (2000, 3000, 3), dtype=np.uint8)).save(big, quality=95)
    week = db.current_week(dt.date(2026, 10, 5))
    v = db.list_varieties()[0]
    obs = db.get_or_create_observation(v["id"], week["id"])
    db.set_photo(obs["id"], "detail", big)
    mtime = os.path.getmtime(big)
    found = po.scan([db])
    assert found["paths"] == [big] and found["total"] == 1
    res = po.optimize(found["paths"])
    assert res["optimized"] == 1 and res["saved"] > 0
    assert os.path.exists(big) and os.path.getmtime(big) == mtime     # misma ruta y fecha
    with Image.open(big) as im:
        assert max(im.size) == 1600
    assert po.scan([db])["paths"] == []                              # ya liviana
    # Las fotos nuevas se guardan livianas.
    new = store_photo(big, str(tmp_path / "out"), "x")
    with Image.open(new) as im:
        assert max(im.size) <= 1600


def test_weeks_browse_freely_and_first_week_setting(db):
    """Flechas sin tope (2020-2050), cruce de temporada y primera semana automática o fijada
    sin cambiar ningún registro."""
    db.set_season_start(2026, dt.date(2026, 9, 7))            # base migrada: semana 1 = 7 sep
    w = db.week_for_date(dt.date(2026, 6, 3))                 # antes de la semana de referencia
    assert w["season"] == 2026 and w["week_number"] < 1 and w["start_date"] == "2026-06-01"
    assert db.week_for_date(dt.date(2020, 1, 1))["season"] == 2019
    assert db.week_for_date(dt.date(2050, 12, 31))["season"] == 2050
    # Cruce de temporada: la semana del 30 de marzo de 2026 ya es de 2026; la anterior, de 2025.
    assert db.week_for_date(dt.date(2026, 3, 30))["season"] == 2026
    assert db.week_for_date(dt.date(2026, 3, 29))["season"] == 2025
    v = db.list_varieties()[0]
    weeks = [db.week_for_date(dt.date(2026, 9, 14) + dt.timedelta(days=7 * i)) for i in range(4)]
    for w in weeks[1:3]:
        o = db.get_or_create_observation(v["id"], w["id"])
        db.update_observation(o["id"], bbch_code=61, bbch_label="x")
    ids = [w["id"] for w in db.list_weeks(2026, include_skipped=False)]
    assert ids == [weeks[1]["id"], weeks[2]["id"]]              # de la 1.ª a la última con datos
    before = db.query("SELECT id, week_number, start_date FROM sampling_weeks ORDER BY id")
    db.set_first_week(2026, dt.date.fromisoformat(weeks[0]["start_date"]))
    assert [w["id"] for w in db.list_weeks(2026, include_skipped=False)][0] == weeks[0]["id"]
    assert db.query("SELECT id, week_number, start_date FROM sampling_weeks ORDER BY id") == before
    db.set_first_week(2026, None)
    assert db.report_first_week(2026) == weeks[1]["week_number"]


def _two_devices(tmp_path):
    a = Database(str(tmp_path / "cel" / "AM.sqlite3"), code="AM")
    b = Database(str(tmp_path / "pc" / "AM.sqlite3"), code="AM")
    return a, b, str(tmp_path / "cel"), str(tmp_path / "pc")


def _send(src, dst, src_dir, dst_dir):
    import sync
    bundle = sync.loads(sync.dumps(sync.export_changes(src, src_dir)))
    stats = sync.apply_changes(dst, bundle, dst_dir, week_for_date=dst.week_for_date)
    sync.mark_exported(src, bundle)
    return stats


def test_sync_first_contact_unifies_and_copies(tmp_path):
    """Celular con datos -> PC nuevo: las variedades por defecto se unifican por nombre,
    llegan observaciones, fotos (ruta relativa) y la semana de referencia."""
    a, b, da, dbdir = _two_devices(tmp_path)
    a.set_season_start(2026, dt.date(2026, 9, 7))
    v = a.list_varieties()[0]
    nv = a.add_variety("Variedad Sync", code="VS")
    w = a.week_for_date(dt.date(2026, 10, 12))
    o = a.get_or_create_observation(nv, w["id"])
    a.update_observation(o["id"], bbch_code=61, bbch_label="x", notes="flor")
    photo = os.path.join(da, "photos", "T2026", "S06", "f.jpg")
    os.makedirs(os.path.dirname(photo))
    open(photo, "wb").write(b"jpg")
    a.add_photo(o["id"], "detail", photo)
    b.current_week(dt.date(2026, 10, 19))                    # el PC ya creó sus semanas
    stats = _send(a, b, da, dbdir)
    assert stats["applied"] > 0
    names = [x["name"] for x in b.list_varieties()]
    assert names.count(v["name"]) == 1 and "Variedad Sync" in names     # sin duplicados
    bv = next(x for x in b.list_varieties() if x["name"] == "Variedad Sync")
    bw = b.query_one("SELECT * FROM sampling_weeks WHERE start_date='2026-10-12'")
    bo = b.get_observation(bv["id"], bw["id"])
    assert bo["bbch_code"] == 61 and bo["notes"] == "flor"
    bp = b.query_one("SELECT * FROM photos WHERE observation_id=?", (bo["id"],))
    assert bp["path"] == os.path.join(dbdir, "photos", "T2026", "S06", "f.jpg")
    assert stats["missing_files"] == [bp["path"]]               # la foto se baja aparte
    assert b.season_start(2026) == dt.date(2026, 9, 7)
    assert _send(a, b, da, dbdir)["applied"] == 0               # nada pendiente


def test_sync_both_ways_newest_wins_and_deletes(tmp_path):
    a, b, da, dbdir = _two_devices(tmp_path)
    va = a.add_variety("Tulameen")
    w = a.week_for_date(dt.date(2026, 10, 12))
    o = a.get_or_create_observation(va, w["id"])
    a.update_observation(o["id"], bbch_code=55, bbch_label="x")
    _send(a, b, da, dbdir)
    _send(b, a, dbdir, da)                                       # b manda lo suyo (por defecto)
    vb = next(x for x in b.list_varieties() if x["name"] == "Tulameen")
    wb = b.query_one("SELECT * FROM sampling_weeks WHERE start_date='2026-10-12'")
    ob = b.get_observation(vb["id"], wb["id"])
    import time
    a.update_observation(o["id"], notes="celular")
    time.sleep(.01)
    b.update_observation(ob["id"], notes="pc, después")          # el cambio más nuevo
    _send(a, b, da, dbdir)                                       # el viejo no pisa al nuevo
    _send(b, a, dbdir, da)
    assert a.get_observation(va, w["id"])["notes"] == "pc, después"
    assert b.get_observation(vb["id"], wb["id"])["notes"] == "pc, después"
    # Una observación creada en los dos equipos para la misma variedad y semana: una sola.
    w2 = a.week_for_date(dt.date(2026, 10, 19))
    a.update_observation(a.get_or_create_observation(va, w2["id"])["id"], bbch_code=57, bbch_label="x")
    wb2 = b.week_for_date(dt.date(2026, 10, 19))
    b.get_or_create_observation(vb["id"], wb2["id"])
    _send(a, b, da, dbdir)
    _send(b, a, dbdir, da)
    assert b.get_observation(vb["id"], wb2["id"])["bbch_code"] == 57
    assert a.query_one("SELECT COUNT(*) AS n FROM observations WHERE week_id=?", (w2["id"],))["n"] == 1
    # Borrar en el PC borra en el celular.
    b.execute("DELETE FROM observations WHERE id=?", (ob["id"],))
    _send(b, a, dbdir, da)
    assert a.get_observation(va, w["id"]) is None


class FakeDrive:
    """API REST de Drive mínima en memoria (carpetas, listar, subir, reemplazar, bajar)."""

    def __init__(self):
        import itertools
        self.files, self.ids = {}, itertools.count(1)

    def _multipart(self, body):
        import json
        parts = body.split(b"\r\n--")
        meta = json.loads(parts[0].split(b"\r\n\r\n", 1)[1])
        content = parts[1].split(b"\r\n\r\n", 1)[1]
        return meta, content

    def __call__(self, method, url, headers, body):
        import json
        import re
        import urllib.parse
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        self.ticks = getattr(self, "ticks", 0) + 1
        if method == "GET" and "alt=media" in url:
            fid = url.split("/files/")[1].split("?")[0]
            self.downloads = getattr(self, "downloads", []) + [self.files[fid]["name"]]
            return 200, self.files[fid]["data"]
        if method == "GET":
            query = q["q"][0]
            parent = re.search(r"'([^']+)' in parents", query)
            names = re.findall(r"name='([^']+)'", query)      # una o varias («… or …»)
            self.queries = getattr(self, "queries", 0) + 1
            hits = [{"id": k, "name": f["name"], "modifiedTime": f"t{f.get('mod', 0):08d}"}
                    for k, f in sorted(self.files.items())
                    if (not parent or parent.group(1) in f["parents"])
                    and (not names or f["name"] in names)
                    and ("mimeType=" not in query or f["folder"])]
            return 200, json.dumps({"files": sorted(hits, key=lambda h: h["name"])}).encode()
        if "uploadType=multipart" in url:
            meta, content = self._multipart(body)
            if method == "PATCH":
                fid = url.split("/files/")[1].split("?")[0]
                self.files[fid]["data"] = content
                self.files[fid]["mod"] = self.ticks
                return 200, json.dumps({"id": fid}).encode()
            fid = f"f{next(self.ids)}"
            self.files[fid] = {"name": meta["name"], "parents": meta.get("parents", []),
                               "data": content, "folder": False, "mod": self.ticks}
            return 200, json.dumps({"id": fid}).encode()
        meta = json.loads(body)                                   # carpeta nueva
        fid = f"d{next(self.ids)}"
        self.files[fid] = {"name": meta["name"], "parents": meta.get("parents", []),
                           "data": b"", "folder": True}
        return 200, json.dumps({"id": fid}).encode()


def _device(tmp_path, name, fake):
    from drive_backup import DriveBackup
    from sync_drive import DriveSync
    from workspaces import Workspaces
    data = str(tmp_path / name)
    ws = Workspaces(data)
    dbs = {}

    def open_db(w):
        if w["code"] not in dbs:
            dbs[w["code"]] = ws.open(w)
        return dbs[w["code"]]

    class Auth:
        def get_token(self, interactive):
            return "t"
    drive = DriveBackup(ws.shared, authorizer=Auth(), transport=fake, metered=lambda: False)
    return DriveSync(drive, ws, open_db, data), ws, open_db, data


def test_drive_sync_phone_and_pc(tmp_path):
    fake = FakeDrive()
    cel, cws, copen, cdir = _device(tmp_path, "cel", fake)
    pc, pws, popen, pdir = _device(tmp_path, "pc", fake)
    # El celular tiene un predio propio y un registro en El Amanecer.
    cws.create("predio", "predio", "San José", "SJ")
    am = copen(cws.by_code("AM"))
    vid = am.add_variety("Glen Lyon")
    w = am.week_for_date(dt.date(2026, 10, 12))
    am.update_observation(am.get_or_create_observation(vid, w["id"])["id"], bbch_code=63, bbch_label="x")
    r1 = cel.run()
    assert r1["sent"] > 0
    r2 = pc.run()
    assert r2["created"] == 1 and pws.by_code("SJ") is not None      # el predio nuevo llega
    pam = popen(pws.by_code("AM"))
    pv = next(v for v in pam.list_varieties() if v["name"] == "Glen Lyon")
    pw = pam.query_one("SELECT * FROM sampling_weeks WHERE start_date='2026-10-12'")
    assert pam.get_observation(pv["id"], pw["id"])["bbch_code"] == 63
    # El PC cambia algo y vuelve al celular; sin cambios no se suben paquetes vacíos.
    pam.update_observation(pam.get_observation(pv["id"], pw["id"])["id"], notes="desde el PC")
    pc.run()
    cel.run()
    assert am.get_observation(vid, w["id"])["notes"] == "desde el PC"
    before = len(fake.files)
    assert cel.run()["sent"] == 0 and pc.run()["applied"] == 0
    assert len(fake.files) == before


def test_drive_sync_downloads_photos_when_available(tmp_path):
    fake = FakeDrive()
    cel, cws, copen, cdir = _device(tmp_path, "cel", fake)
    pc, pws, popen, pdir = _device(tmp_path, "pc", fake)
    am = copen(cws.by_code("AM"))
    vid = am.add_variety("Glen Lyon")
    w = am.week_for_date(dt.date(2026, 10, 12))
    oid = am.get_or_create_observation(vid, w["id"])["id"]
    photo = os.path.join(cdir, "photos", "T2026", "S06", "20261012-AM-GlenD.jpg")
    os.makedirs(os.path.dirname(photo))
    open(photo, "wb").write(b"JPEGDATA")
    am.add_photo(oid, "detail", photo)
    cel.run()
    r = pc.run()                                   # el registro llega, la foto aún no está en Drive
    local = os.path.join(pdir, "photos", "T2026", "S06", "20261012-AM-GlenD.jpg")
    assert r["downloaded"] == 0 and r["pending_photos"] == 1 and not os.path.exists(local)
    # El celular la respalda en Drive (su cola de fotos) y el PC la baja en la siguiente vuelta.
    fake.files["fx"] = {"name": "20261012-AM-GlenD.jpg", "parents": ["semana"],
                        "data": b"JPEGDATA", "folder": False}
    r = pc.run()
    assert r["downloaded"] == 1 and r["pending_photos"] == 0
    assert open(local, "rb").read() == b"JPEGDATA"
    pam = popen(pws.by_code("AM"))
    assert pam.query_one("SELECT status, drive_id FROM drive_queue WHERE path=?", (local,)) == \
        {"status": "done", "drive_id": "fx"}                    # no se vuelve a subir
    from sync_drive import summary
    assert "foto" in summary({"applied": 1, "sent": 0, "downloaded": 1})


def test_drive_sync_many_photos_batched_and_parallel(tmp_path):
    """Muchas fotos: se buscan de a 40 por consulta, se bajan en paralelo y la sincronización
    manual las baja todas (la automática, hasta MAX_DOWNLOADS)."""
    import sync_drive
    fake = FakeDrive()
    cel, cws, copen, cdir = _device(tmp_path, "cel", fake)
    pc, pws, popen, pdir = _device(tmp_path, "pc", fake)
    am = copen(cws.by_code("AM"))
    vid = am.add_variety("Glen Lyon")
    names = []
    for k in range(90):                     # 90 semanas con una foto cada una
        w = am.week_for_date(dt.date(2024, 4, 1) + dt.timedelta(days=7 * k))
        oid = am.get_or_create_observation(vid, w["id"])["id"]
        name = f"foto{k:03d}.jpg"
        path = os.path.join(cdir, "photos", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").write(b"J" + bytes([k]))
        am.add_photo(oid, "detail", path)
        fake.files[f"p{k}"] = {"name": name, "parents": ["semana"], "data": b"J" + bytes([k]), "folder": False}
        names.append(name)
    for _ in range(12):                     # muchos paquetes pequeños (como los de la web)
        am.update_observation(am.get_or_create_observation(vid, w["id"])["id"], notes=f"n{_}")
        cel.run()
    fake.files["px"] = {"name": "otra.jpg", "parents": ["semana"], "data": b"", "folder": False}
    fake.queries = 0
    monkey_limit = sync_drive.MAX_DOWNLOADS
    sync_drive.MAX_DOWNLOADS = 50
    try:
        r = pc.run()
    finally:
        sync_drive.MAX_DOWNLOADS = monkey_limit
    assert r["received"] >= 12 and r["downloaded"] == 50 and r["pending_photos"] == 40
    assert fake.queries < 20                # 3 consultas de fotos, no 90 (+3 de rendimiento, +2 por
                                                # buscar el nombre anterior de la carpeta: una vez por equipo)
    r = pc.run(manual=True)                 # «Sincronizar»: el resto de una vez
    assert r["downloaded"] == 40 and r["pending_photos"] == 0
    for k, name in enumerate(names):
        assert open(os.path.join(pdir, "photos", name), "rb").read() == b"J" + bytes([k])


def test_desktop_google_login_with_browser_and_refresh(db):
    """PC: el navegador vuelve con el código (PKCE) y luego se renueva sin navegador."""
    import base64
    import json
    import threading
    import urllib.parse
    import urllib.request
    from desktop_auth import DesktopAuthorizer
    from drive_backup import NeedsConsent
    posts = []
    idt = "x." + base64.urlsafe_b64encode(json.dumps({"email": "yo@gmail.com"}).encode()).decode() + ".y"

    def transport(method, url, headers, body):
        form = dict(urllib.parse.parse_qsl(body.decode()))
        posts.append(form)
        if form["grant_type"] == "authorization_code":
            assert form["code"] == "abc" and form["code_verifier"]
            return 200, json.dumps({"access_token": "A1", "refresh_token": "R1", "id_token": idt}).encode()
        if form["refresh_token"] == "R1":
            return 200, json.dumps({"access_token": "A2"}).encode()
        return 400, b'{"error": "invalid_grant"}'

    def browser(url):                     # «Google» redirige de vuelta a la app
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        assert q["code_challenge_method"] == "S256" and "drive.file" in q["scope"]
        back = f"{q['redirect_uri']}/?code=abc&state={q['state']}"
        threading.Thread(target=lambda: urllib.request.urlopen(back).read(), daemon=True).start()

    auth = DesktopAuthorizer(db, transport, ("cid", "sec"), open_browser=browser)
    try:
        auth.get_token(interactive=False)
        assert False, "sin sesión no debe abrir el navegador"
    except NeedsConsent:
        pass
    assert auth.get_token(interactive=True, timeout=10) == "A1"
    assert db.get_setting("drive_account") == "yo@gmail.com" and auth.account == "yo@gmail.com"
    assert auth.get_token(interactive=False) == "A2"           # renovación silenciosa
    db.set_setting("drive_refresh_token", "vencido")
    try:
        auth.get_token(interactive=False)
        assert False
    except NeedsConsent:
        assert db.get_setting("drive_refresh_token") is None  # pide iniciar sesión de nuevo


def test_photo_locations_and_heat_grid(db):
    """Mapa de fotos: registros con fotos y ubicación (peso = n.º de fotos) y la grilla de calor."""
    from geo import heat_grid, ramp
    w = db.week_for_date(dt.date(2026, 10, 12))
    a, b = db.add_variety("Mapa A"), db.add_variety("Mapa B")
    oa = db.get_or_create_observation(a, w["id"])["id"]
    ob = db.get_or_create_observation(b, w["id"])["id"]
    for k in range(3):
        db.add_photo(oa, "detail", f"/x/a{k}.jpg")
    db.add_photo(ob, "detail", "/x/b.jpg")
    db.update_observation(oa, latitude=-33.45, longitude=-70.66, gps_source="gps")
    rows, missing = db.photo_locations(w["season"])
    assert [(r["variety_id"], r["weight"]) for r in rows] == [(a, 3)] and missing == 1
    assert db.photo_locations(w["season"], week_id=w["id"])[0][0]["lat"] == -33.45
    grid, gw, gh, (x0, y0) = heat_grid([(10.0, 10.0, 3), (30.0, 10.0, 1)], 5)
    peak = max(range(len(grid)), key=grid.__getitem__)
    assert (x0 + peak % gw, y0 + peak // gw) in {(9, 9), (9, 10), (10, 9), (10, 10)}   # el más pesado
    assert ramp(0) == (111, 168, 106) and ramp(1) == (198, 40, 40)


def test_notebook_pages_photos_and_sync(tmp_path):
    """Cuaderno de campo: una página por día con texto y fotos; viaja al otro equipo y la
    foto anotada (con trazos) reemplaza a la original allá."""
    fake = FakeDrive()
    cel, cws, copen, cdir = _device(tmp_path, "cel", fake)
    pc, pws, popen, pdir = _device(tmp_path, "pc", fake)
    am = copen(cws.by_code("AM"))
    e = am.note_for_day("2026-10-20", create=True)
    assert am.note_for_day("2026-10-20", create=True)["id"] == e["id"]      # un día = una página
    am.save_note_text(e["id"], "Maleza en hilera 4; riego corto.")
    photo = os.path.join(cdir, "photos", "cuaderno", "20261020-AM-cuaderno.jpg")
    os.makedirs(os.path.dirname(photo))
    open(photo, "wb").write(b"JPEG1")
    pid = am.add_note_photo(e["id"], photo)
    am.note_for_day("2026-10-18", create=True)
    assert [d["day"] for d in am.note_days()] == ["2026-10-20", "2026-10-18"]
    try:
        am.move_note(e["id"], "2026-10-18")
        assert False, "no se pueden juntar dos días"
    except ValueError:
        pass
    fake.files["n1"] = {"name": "20261020-AM-cuaderno.jpg", "parents": ["x"], "data": b"JPEG1", "folder": False}
    cel.run()
    pc.run()
    pam = popen(pws.by_code("AM"))
    page = pam.note_for_day("2026-10-20")
    assert page["text"] == "Maleza en hilera 4; riego corto." and len(page["photos"]) == 1
    assert open(page["photos"][0]["path"], "rb").read() == b"JPEG1"
    # Anotada en el celular: archivo nuevo con los trazos; el PC baja esa versión.
    drawn = photo.replace(".jpg", "-a1.jpg")
    open(drawn, "wb").write(b"JPEG2")
    am.set_note_photo(pid, drawn)
    fake.files["n2"] = {"name": os.path.basename(drawn), "parents": ["x"], "data": b"JPEG2", "folder": False}
    cel.run()
    pc.run()
    p2 = pam.note_for_day("2026-10-20")["photos"][0]
    assert p2["annotated"] == 1 and open(p2["path"], "rb").read() == b"JPEG2"


def test_notebook_page_from_web_reaches_phone(tmp_path):
    """Página y foto anotada creadas en la web (paquete como los de web/notebook.js) llegan
    al celular: se unen por día y la foto se baja de Drive por su nombre."""
    import json
    fake = FakeDrive()
    cel, cws, copen, cdir = _device(tmp_path, "cel", fake)
    cel.run()                                           # crea las carpetas de sincronización
    folder = next(k for k, f in fake.files.items() if f["name"] == "AM" and f["folder"])
    ts = "2026-10-26T12:00:00.000"
    changes = [
        {"entity": "notebook_entries", "uid": "w1", "ts": ts, "deleted": 0,
         "data": {"day": "2026-10-26", "text": "Desde el PC", "created_at": ts, "updated_at": ts,
                  "ink": '[{"c":"#1E3A8A","w":0.06,"p":[1,2,3,2.5]}]'}},
        {"entity": "notebook_photos", "uid": "wp1", "ts": ts, "deleted": 0,
         "data": {"entry_id": "w1", "path": "photos/cuaderno/20261026-AM-cuaderno-w1-a1.jpg", "caption": "",
                  "annotated": 1, "created_at": ts}},
    ]
    bundle = {"format": 1, "device": "webx", "workspace": "AM", "created": ts, "upto": ts,
              "changes": changes, "settings": {}}
    fake.files["wb"] = {"name": "20261026T120000000-webx.json", "parents": [folder],
                        "data": json.dumps(bundle).encode(), "folder": False}
    fake.files["wj"] = {"name": "20261026-AM-cuaderno-w1-a1.jpg", "parents": ["x"], "data": b"DRAWN", "folder": False}
    cel.run()
    page = copen(cws.by_code("AM")).note_for_day("2026-10-26")
    assert page["text"] == "Desde el PC" and page["ink"].startswith('[{"c":"#1E3A8A"')
    p = page["photos"][0]
    assert p["annotated"] == 1 and p["path"].startswith(cdir)
    assert open(p["path"], "rb").read() == b"DRAWN"


def test_training_labels_merge_with_web(tmp_path):
    """Marcas de cajas: el teléfono suma las del PC (web) y sube las suyas; por foto gana la
    más reciente."""
    import json
    from training_labels import LabelStore, detail_photos
    fake = FakeDrive()
    cel, cws, copen, cdir = _device(tmp_path, "cel", fake)
    cel.run()
    # La web ya guardó marcas de una foto (y una más antigua de la que se marcará aquí).
    root = next(k for k, f in fake.files.items() if f["name"] == "Frambuesa" and f["folder"])
    fake.files["td"] = {"name": "Entrenamiento IA", "parents": [root], "data": b"", "folder": True}
    web = {"version": 1, "photos": {
        "a.jpg": {"w": 10, "h": 10, "boxes": [{"c": "flor", "x": .1, "y": .1, "w": .2, "h": .2}], "ts": "2026-10-26T10:00:00.000"},
        "b.jpg": {"w": 10, "h": 10, "boxes": [], "empty": True, "ts": "2020-01-01T00:00:00.000"}}}
    fake.files["tm"] = {"name": "marcas.json", "parents": ["td"], "data": json.dumps(web).encode(), "folder": False}
    store = LabelStore(cdir)
    store.put("b.jpg", {"w": 10, "h": 10, "boxes": [{"c": "fruto_verde", "x": .5, "y": .5, "w": .1, "h": .1}]}, "cel")
    assert store.sync(cel) == 1                       # llegó a.jpg; b.jpg de aquí es más nueva
    assert store.get("a.jpg")["boxes"][0]["c"] == "flor"
    assert store.get("b.jpg")["boxes"][0]["c"] == "fruto_verde"
    up = json.loads(fake.files["tm"]["data"])
    assert set(up["photos"]) == {"a.jpg", "b.jpg"} and up["photos"]["b.jpg"]["boxes"]
    assert LabelStore(cdir).get("a.jpg") and not LabelStore(cdir).dirty     # quedó guardado aquí
    assert store.totals()["flor"] == 1 and store.totals()["fruto_verde"] == 1
    assert isinstance(detail_photos([copen(w) for w in cws.list()]), list)


def test_notebook_pages_to_drive_folder(tmp_path):
    """Cada página con contenido se sube como PDF a «Cuaderno de campo» con fecha y código;
    al editarla se REEMPLAZA (mismo nombre) y lo que no cambió no se vuelve a subir."""
    import json
    from notebook_export import export_pending
    fake = FakeDrive()
    cel, cws, copen, cdir = _device(tmp_path, "cel", fake)
    db = copen(cws.by_code("NV"))
    e = db.note_for_day("2026-10-26", create=True)
    db.save_note_text(e["id"], "Se marcaron las variedades en el mulch.\\nSe seleccionan primocañas.")
    db.save_note_ink(e["id"], json.dumps([{"c": "#1E3A8A", "w": .06, "p": [1, 3, 4, 3.5, 6, 3]}]))
    db.note_for_day("2026-10-25", create=True)                    # vacía: no se sube
    out = str(tmp_path / "pdf")
    assert export_pending(db, cel.drive, out) == 1
    pdfs = [f for f in fake.files.values() if f["name"].endswith(".pdf")]
    assert [f["name"] for f in pdfs] == ["20261026-NV-cuaderno.pdf"] and pdfs[0]["data"].startswith(b"%PDF")
    folder = next(k for k, f in fake.files.items() if f["name"] == "Cuaderno de campo" and f["folder"])
    assert pdfs[0]["parents"] == [folder]
    assert export_pending(db, cel.drive, out) == 0                # sin cambios
    db.save_note_text(e["id"], "Texto corregido")
    assert export_pending(db, cel.drive, out) == 1
    assert len([f for f in fake.files.values() if f["name"].endswith(".pdf")]) == 1   # reemplazada


def test_auto_created_weeks_do_not_travel(tmp_path):
    """Las semanas que la app crea sola no viajan (no pisan «no muestreada» en otro equipo)."""
    import sync
    fake = FakeDrive()
    cel, cws, copen, cdir = _device(tmp_path, "cel", fake)
    db = copen(cws.by_code("NV"))
    db.query("SELECT 1")
    w = db.ensure_week(2026, 40)
    pending = {d["uid"] for d in db.query("SELECT uid FROM sync_dirty WHERE entity='sampling_weeks'")}
    assert w["start_date"] not in pending
    db.execute("UPDATE sampling_weeks SET skipped=1 WHERE id=?", (w["id"],))
    pending = {d["uid"] for d in db.query("SELECT uid FROM sync_dirty WHERE entity='sampling_weeks'")}
    assert w["start_date"] in pending
    _ = sync


def test_week_one_from_other_device_renumbers_weeks(tmp_path):
    """La Semana 1 llega por la sincronización después de que este equipo creó sus semanas
    con la fecha por defecto: al recorrer no se salta (antes: de la 36 a la 14) ni quedan
    semanas repetidas que impidan abrir la base."""
    import sync
    src = Database(str(tmp_path / "pc" / "a.sqlite3"))
    src.set_season_start(2026, dt.date(2026, 9, 7))
    v = src.add_variety("Variedad de prueba semana 1")
    wk = src.week_for_date(dt.date(2026, 10, 12))
    obs = src.get_or_create_observation(v, wk["id"])
    src.update_observation(obs["id"], bbch_code=61)
    bundle = sync.export_changes(src, str(tmp_path / "pc"))

    dst_dir = str(tmp_path / "cel")
    dst = Database(os.path.join(dst_dir, "a.sqlite3"))
    dst.current_week(dt.date(2026, 10, 28))           # semanas desde la fecha por defecto
    sync.apply_changes(dst, bundle, dst_dir, week_for_date=dst.week_for_date)

    wk = dst.week_for_date(dt.date(2026, 6, 1))
    seen = []
    for _ in range(40):
        seen.append((wk["week_number"], wk["start_date"]))
        wk = dst.week_for_date(dt.date.fromisoformat(wk["start_date"]) + dt.timedelta(days=7))
    nums = [n for n, _ in seen]
    assert nums == list(range(nums[0], nums[0] + 40))
    assert all(dt.date.fromisoformat(d) == ph.week_start(dt.date(2026, 9, 7), n) for n, d in seen)
    assert not dst.query("SELECT start_date FROM sampling_weeks GROUP BY season, start_date HAVING COUNT(*) > 1")
    got = dst.week_for_date(dt.date(2026, 10, 14))
    assert got["week_number"] == 6
    assert dst.query_one("SELECT bbch_code FROM observations WHERE week_id=?", (got["id"],))["bbch_code"] == 61
    dst.close()
    Database(os.path.join(dst_dir, "a.sqlite3")).close()   # se vuelve a abrir sin errores


def test_extra_photos_list_recursive_and_keys(tmp_path, monkeypatch):
    """Fotos extra: la carpeta «IA+ Conocimiento ampliado» con subcarpetas (subidas desde la
    web) se lista completa; la clave en marcas.json lleva la ruta («ext/2024/Regina/x.jpg»)."""
    import urllib.parse
    monkeypatch.setenv("AEONCROP_DATA", str(tmp_path))
    import extra_photos as ex
    tree = {
        "F": [{"id": "s1", "name": "2024", "mimeType": ex.FOLDER_MIME},
              {"id": "a", "name": "20261028-101010-extra.jpg", "mimeType": "image/jpeg", "thumbnailLink": "t"}],
        "s1": [{"id": "s2", "name": "Regina", "mimeType": ex.FOLDER_MIME},
               {"id": "nota", "name": "leeme.txt", "mimeType": "text/plain"}],
        "s2": [{"id": "b", "name": "IMG_1.jpg", "mimeType": "image/jpeg",
                "imageMediaMetadata": {"width": 4000, "height": 3000}}],
    }

    class FakeDrive:
        def _folder(self, name, parent):
            return "F" if name == ex.FOLDER else "ROOT"

        def root_id(self):
            return "ROOT"

        def _call(self, method, url):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["q"][0]
            return {"files": tree[q.split("'")[1]]}

    photos = ex.refresh(FakeDrive())
    assert [p["key"] for p in photos] == ["ext/20261028-101010-extra.jpg", "ext/2024/Regina/IMG_1.jpg"]
    assert photos[1]["folder"] == "2024/Regina" and photos[1]["w"] == 4000
    assert ex.load_index() == photos
    full = ex.local_path(photos[1])
    open(full, "wb").write(b"x")
    assert ex.release(photos[1]) and not os.path.exists(full)


def test_extra_sampling_week(tmp_path):
    """Muestreo extra («Semana 44.5»): segundo muestreo de la semana con su propia fecha;
    las flechas pasan 44 → 44.5 → 45, viaja a otro equipo (también si se cambia la fecha)
    y se mantiene al reabrir la base."""
    import sync
    a_dir = str(tmp_path / "a")
    a = Database(os.path.join(a_dir, "a.sqlite3"))
    a.set_season_start(2026, dt.date(2026, 9, 7))
    v = a.add_variety("Variedad muestreo extra")
    w44 = a.week_for_date(dt.date(2026, 10, 26))
    with pytest.raises(ValueError):
        a.add_extra_week(w44, dt.date(2026, 10, 26))         # el mismo primer día: no
    ex = a.add_extra_week(w44, dt.date(2026, 10, 29))
    assert ph.is_extra(ex) and ex["week_number"] == w44["week_number"] + .5
    assert ph.week_title(ex) == "Semana 44.5, año 2026" and ph.week_dir(ex) == "S08.5"
    assert a.week_end(ex) == dt.date(2026, 11, 1)
    w45 = a.week_for_date(dt.date(2026, 11, 2))
    assert a.next_week(w44, 1)["id"] == ex["id"] and a.next_week(ex, 1)["id"] == w45["id"]
    assert a.next_week(w45, -1)["id"] == ex["id"] and a.next_week(ex, -1)["id"] == w44["id"]
    assert a.week_for_date(dt.date(2026, 10, 30))["id"] == w44["id"]     # el calendario: la semana
    o = a.get_or_create_observation(v, ex["id"])
    a.update_observation(o["id"], bbch_code=63)
    assert [w["week_number"] for w in a.list_weeks(2026)][-3:] == [8, 8.5, 9]

    b_dir = str(tmp_path / "b")
    b = Database(os.path.join(b_dir, "b.sqlite3"))
    b.current_week(dt.date(2026, 10, 28))
    sync.apply_changes(b, sync.export_changes(a, a_dir), b_dir, week_for_date=b.week_for_date)
    bex = b.extra_week(b.week_for_date(dt.date(2026, 10, 26)))
    assert bex and bex["start_date"] == "2026-10-29" and ph.is_extra(bex)
    assert b.query_one("SELECT bbch_code FROM observations WHERE week_id=?", (bex["id"],))["bbch_code"] == 63

    sync.mark_exported(a, sync.export_changes(a, a_dir))
    a.add_extra_week(w44, dt.date(2026, 10, 30))              # cambio de fecha: también viaja
    sync.apply_changes(b, sync.export_changes(a, a_dir), b_dir, week_for_date=b.week_for_date)
    bex = b.extra_week(b.week_for_date(dt.date(2026, 10, 26)))
    assert bex["start_date"] == "2026-10-30"
    assert b.query_one("SELECT bbch_code FROM observations WHERE week_id=?", (bex["id"],))["bbch_code"] == 63
    assert b.query_one("SELECT COUNT(*) AS n FROM sampling_weeks WHERE week_number != CAST(week_number AS INTEGER)")["n"] == 1

    a.close()
    a = Database(os.path.join(a_dir, "a.sqlite3"))            # al reabrir sigue siendo 44.5
    assert ph.is_extra(a.extra_week(a.week_for_date(dt.date(2026, 10, 26))))
    a.delete_extra_week(a.extra_week(a.week_for_date(dt.date(2026, 10, 26))))
    assert a.extra_week(a.week_for_date(dt.date(2026, 10, 26))) is None


def test_extra_sampling_from_web_bundle(tmp_path):
    """El muestreo extra creado en la web (n.º de semana del año + 0,5, uid = su fecha)
    llega al teléfono como muestreo extra de su semana, con su registro."""
    import sync
    d = str(tmp_path / "cel")
    db = Database(os.path.join(d, "a.sqlite3"))
    db.current_week(dt.date(2026, 10, 28))
    v = db.add_variety("Variedad web extra")
    vuid = db.query_one("SELECT uid FROM varieties WHERE id=?", (v,))["uid"]
    ts = "2026-10-16T10:00:00"
    bundle = {"format": 1, "device": "web123", "workspace": "", "changes": [
        {"entity": "sampling_weeks", "uid": "2026-10-15", "ts": ts, "deleted": 0,
         "data": {"season": 2026, "week_number": 42.5, "start_date": "2026-10-15",
                  "label": "Muestreo extra del 15 de octubre", "skipped": 0}},
        {"entity": "observations", "uid": "o-web-1", "ts": ts, "deleted": 0,
         "data": {"variety_id": vuid, "week_id": "2026-10-15", "bbch_code": 65, "bbch_label": "x",
                  "created_at": ts, "updated_at": ts}},
    ]}
    sync.apply_changes(db, bundle, d, week_for_date=db.week_for_date)
    week = db.week_for_date(dt.date(2026, 10, 12))
    ex = db.extra_week(week)
    assert ex and ex["start_date"] == "2026-10-15" and ex["week_number"] == week["week_number"] + .5
    assert db.query_one("SELECT bbch_code FROM observations WHERE week_id=?", (ex["id"],))["bbch_code"] == 65
    assert db.query_one("SELECT bbch_code FROM observations WHERE week_id=?", (week["id"],)) is None


def test_drive_root_moves_legacy_folder(db):
    """La carpeta antigua «PhenoRubus · Imágenes de Fenología» pasa a «AeonCrop/Frambuesa»
    (se mueve y se renombra: todo lo respaldado sigue ahí); arándano usa «AeonCrop/Arándano»."""
    import json
    import urllib.parse
    import crops
    from drive_backup import DriveBackup, ROOT_FOLDER

    tree = {"old": {"name": ROOT_FOLDER, "parents": ["root"]}}
    patched = []

    def transport(method, url, headers, body):
        if method == "GET" and "fields=parents" in url:
            fid = url.split("/files/")[1].split("?")[0]
            return 200, json.dumps({"parents": tree[fid]["parents"]}).encode()
        if method == "GET":
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["q"][0]
            name = q.split("name='")[1].split("' and")[0]
            par = q.split("' in parents")[0].rsplit("'", 1)[1] if "in parents" in q else None
            hits = [k for k, v in tree.items() if v["name"] == name and (par is None or par in v["parents"])]
            return 200, json.dumps({"files": [{"id": k} for k in hits]}).encode()
        if method == "PATCH":
            fid = url.split("/files/")[1].split("?")[0]
            qs = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            tree[fid]["parents"] = [qs["addParents"][0]]
            tree[fid]["name"] = json.loads(body)["name"]
            patched.append(fid)
            return 200, b'{"id": "%s"}' % fid.encode()
        meta = json.loads(body)
        fid = f"n{len(tree)}"
        tree[fid] = {"name": meta["name"], "parents": meta.get("parents", ["root"])}
        return 200, json.dumps({"id": fid}).encode()

    class Auth:
        def get_token(self, interactive, timeout=None):
            return "t"

    drive = DriveBackup(db, authorizer=Auth(), transport=transport, metered=lambda: False)
    rid = drive.root_id()
    assert rid == "old" and patched == ["old"]
    top = tree["old"]["parents"][0]
    assert tree[top]["name"] == "AeonCrop" and tree["old"]["name"] == "Frambuesa"
    assert drive.root_id() == "old" and patched == ["old"]          # en caché: una sola vez
    # Cada conexión queda atada a su cultivo: activar otro no cambia su carpeta.
    crops.activate("arandano")
    try:
        assert drive.root_id() == "old"
        db.set_setting("drive_folders", {})
        blue = DriveBackup(db, authorizer=Auth(), transport=transport, metered=lambda: False).root_id()
        assert tree[blue] == {"name": "Arándano", "parents": [top]}
    finally:
        crops.activate("frambuesa")


def test_crops_have_own_data_scale_and_shared_drive_account(tmp_path):
    """Cada cultivo con su carpeta de datos, su escala BBCH y sus variedades; la cuenta de
    Drive es una sola para todos (se conecta en la pantalla de cultivos)."""
    import crops
    import platform_utils
    from workspaces import Workspaces

    rub = Workspaces(platform_utils.get_data_dir())
    rub_db = rub.open(rub.last())
    rub_db.set_setting("drive_enabled", True)
    rub_db.set_setting("drive_account", "ana@gmail.com")
    assert {v["name"] for v in rub_db.list_varieties()} >= {"Meeker", "Regina"}
    assert len(rub.list()) == 3                                  # NV, AM, LE
    try:
        crops.activate("arandano")
        base = platform_utils.get_base_dir()
        assert platform_utils.get_data_dir() == os.path.join(base, "cultivos", "arandano")
        blue = Workspaces(platform_utils.get_data_dir())
        assert [w["code"] for w in blue.list()] == ["NV"]
        db = blue.open(blue.last())
        assert [v["name"] for v in db.list_varieties()][:2] == ["Duke", "Legacy"]
        codes = {r["code"] for r in db.ai_db.query("SELECT code FROM bbch_stages")}
        assert {0, 33, 59, 89} <= codes and 891 not in codes      # escala del arándano
        assert ph.bbch_label(89).endswith("Fruto completamente maduro")
        assert ph.MACRO_STAGES[2] == "Desarrollo de brotes laterales"
        assert db.get_setting("drive_enabled") is True and db.get_setting("drive_account") == "ana@gmail.com"
        crops.activate("cranberry")
        cran = Workspaces(platform_utils.get_data_dir())
        cdb = cran.open(cran.last())
        assert "UP2" in ph.bbch_label(55) and cdb.get_setting("drive_account") == "ana@gmail.com"
        assert [v["name"] for v in cdb.list_varieties()][0] == "Stevens"
    finally:
        crops.activate("frambuesa")
    assert ph.bbch_label(891).startswith("BBCH 89-1")
    assert platform_utils.global_get("drive_account") == "ana@gmail.com"


def test_blueberry_color_prior_prefers_ripe_when_blue():
    import crops
    import numpy as np
    from ai_classifier import PhenologyClassifier
    prof = {"white": 0, "pink": .02, "red": 0, "dark_red": 0, "green": .1, "yellow_green": 0,
            "yellow": 0, "brown": 0, "blue": .35}
    try:
        crops.activate("arandano")
        codes = np.array([float(c) for c, *_ in ph.BBCH_SCALE])
        s, _ = PhenologyClassifier._color(codes, prof)
        assert int(codes[int(np.argmax(s))]) in (85, 89)
    finally:
        crops.activate("frambuesa")


def test_drive_top_folder_renamed_to_aeoncrop(db):
    """«App Fenología» (versiones anteriores) se renombra a «AeonCrop» con todo adentro."""
    import json
    import urllib.parse
    from drive_backup import DriveBackup

    tree = {"top": {"name": "App Fenología", "parents": ["root"]},
            "rub": {"name": "PhenoRubus", "parents": ["top"]}}

    def transport(method, url, headers, body):
        if method == "GET":
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["q"][0]
            name = q.split("name='")[1].split("' and")[0]
            par = q.split("' in parents")[0].rsplit("'", 1)[1] if "in parents" in q else None
            hits = [k for k, v in tree.items() if v["name"] == name and (par is None or par in v["parents"])]
            return 200, json.dumps({"files": [{"id": k} for k in hits]}).encode()
        if method == "PATCH":
            fid = url.split("/files/")[1].split("?")[0]
            tree[fid]["name"] = json.loads(body)["name"]
            return 200, b'{"id": "%s"}' % fid.encode()
        raise AssertionError("no debe crear carpetas")

    class Auth:
        def get_token(self, interactive, timeout=None):
            return "t"

    drive = DriveBackup(db, authorizer=Auth(), transport=transport, metered=lambda: False)
    assert drive.root_id() == "rub" and tree["top"]["name"] == "AeonCrop"


def test_drive_duplicate_folders_are_merged(db):
    """Dos «Arándano» (creadas a la vez por dos hilos en versiones anteriores): todo pasa a
    la más antigua, juntando también las subcarpetas repetidas, y la copia va a la papelera."""
    import json
    import urllib.parse
    import crops
    from drive_backup import DriveBackup

    tree = {"top": {"name": "AeonCrop", "parents": ["root"], "t": "1"},
            "b1": {"name": "Arándano", "parents": ["top"], "t": "2"},
            "b2": {"name": "Arándano", "parents": ["top"], "t": "3"},
            "s1": {"name": "Sincronización", "parents": ["b1"], "t": "4"},
            "s2": {"name": "Sincronización", "parents": ["b2"], "t": "5"},
            "f1": {"name": "a.json", "parents": ["s2"], "t": "6", "file": True},
            "f2": {"name": "foto.jpg", "parents": ["b2"], "t": "7", "file": True}}
    FOLDER = "application/vnd.google-apps.folder"

    def transport(method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        qs = urllib.parse.parse_qs(u.query)
        if method == "GET":
            q = qs["q"][0]
            par = q.split("' in parents")[0].rsplit("'", 1)[1] if "in parents" in q else None
            name = q.split("name='")[1].split("' and")[0] if "name='" in q else None
            hits = [{"id": k, "name": v["name"], "createdTime": v["t"],
                     "mimeType": "x" if v.get("file") else FOLDER}
                    for k, v in tree.items() if not v.get("trashed")
                    and (name is None or v["name"] == name) and (par is None or par in v["parents"])
                    and (name is None or not v.get("file"))]
            return 200, json.dumps({"files": hits}).encode()
        if method == "PATCH":
            fid = u.path.rsplit("/", 1)[1]
            meta = json.loads(body or b"{}")
            if meta.get("trashed"):
                tree[fid]["trashed"] = True
            if "addParents" in qs:
                tree[fid]["parents"] = [qs["addParents"][0]]
            return 200, b'{"id": "%s"}' % fid.encode()
        raise AssertionError("no debe crear carpetas")

    class Auth:
        def get_token(self, interactive, timeout=None):
            return "t"

    drive = DriveBackup(db, authorizer=Auth(), transport=transport, metered=lambda: False,
                        crop=crops.get("arandano"))
    assert drive.root_id() == "b1"
    assert tree["b2"].get("trashed") and tree["s2"].get("trashed")
    assert tree["f1"]["parents"] == ["s1"] and tree["f2"]["parents"] == ["b1"]


def test_unified_phenology_trial(tmp_path):
    """Fenología unificada: un solo registro BBCH por semana para todo el ensayo; las
    parcelas T×R siguen para las mediciones (ANOVA) y nada se borra al cambiar."""
    from workspaces import Workspaces
    wss = Workspaces(str(tmp_path / "data"))
    db = wss.open(wss.create("id", "tratamientos", "Corte de mulch", "CM"))
    db.setup_trial(2, 4)
    w = db.current_week(dt.date(2026, 10, 5))
    p = db.list_varieties()[0]
    db.update_observation(db.get_or_create_observation(p["id"], w["id"])["id"], bbch_code=55)
    assert not db.unified_pheno and len(db.pheno_units()) == 8

    db.set_unified_pheno(True)
    assert db.unified_pheno and db.get_setting("trial_unified") is True
    units = db.pheno_units()
    assert [u["name"] for u in units] == ["Fenología del ensayo"]
    assert len(db.list_varieties()) == 8                        # parcelas intactas (mediciones)
    assert all(t["parcels"] and len(t["parcels"]) == 4 for t in db.list_treatments())
    unit = units[0]
    db.update_observation(db.get_or_create_observation(unit["id"], w["id"])["id"], bbch_code=61)
    over = db.week_overview(w["id"])
    assert [r["variety"]["name"] for r in over] == ["Fenología del ensayo"]
    assert over[0]["observation"]["bbch_code"] == 61
    m = db.add_measure("Largo de brotes", "table", ["Largo (cm)"])
    for v in db.list_varieties():
        db.add_entry(m, w["id"], v["id"], data={"Largo (cm)": str(10 + v["treatment"] + v["rep"] * .1)})

    rep = ReportGenerator(db, str(tmp_path / "out"))
    html = open(rep.treatments(w["season"]).path, encoding="utf-8").read()
    assert "Fenología del ensayo (unificada)" in html and "Largo de brotes" in html
    assert "Estado BBCH medio por tratamiento" not in html
    assert open(rep.treatments(w["season"], package="pdf").path, "rb").read(5) == b"%PDF-"

    db.set_unified_pheno(False)                                  # vuelve: lo de cada parcela sigue
    assert len(db.pheno_units()) == 8 and db.get_observation(p["id"], w["id"])["bbch_code"] == 55
    db.close()
    wss.close()


def test_trial_with_t0(tmp_path):
    """Casilla «El ensayo tiene T0»: 7 tratamientos son T0 … T6 (no T1 … T7); la fenología
    unificada no se confunde con T0."""
    from workspaces import Workspaces
    wss = Workspaces(str(tmp_path / "data"))
    db = wss.open(wss.create("id", "tratamientos", "Urea", "UR"))
    db.setup_trial(7, 2, t0=True)
    assert db.trial_has_t0 and db.trial_nums() == list(range(7))
    names = [v["name"] for v in db.list_varieties()]
    assert names[:2] == ["T0R1", "T0R2"] and names[-1] == "T6R2" and len(names) == 14
    assert [t["num"] for t in db.list_treatments()] == list(range(7))
    db.update_treatment(0, "Testigo")
    t0 = db.list_varieties()[0]
    assert db.is_parcel(t0) and db.display_name(t0) == "Testigo (T0R1)"
    db.set_unified_pheno(True)
    assert len(db.list_varieties()) == 14 and db.trial_unit()["pheno_unit"] == 1
    db.set_unified_pheno(False)
    res = db.setup_trial(7, 2, t0=False)                        # sin T0: T1 … T7
    assert res["archived"] == 2 and res["added"] == 2
    assert [t["num"] for t in db.list_treatments()] == list(range(1, 8))
    w = db.current_week(dt.date(2026, 10, 5))
    rep = ReportGenerator(db, str(tmp_path / "out"))
    db.setup_trial(7, 2, t0=True)
    for v in db.list_varieties():
        db.update_observation(db.get_or_create_observation(v["id"], w["id"])["id"], bbch_code=55 + v["treatment"])
    html = open(rep.treatments(w["season"]).path, encoding="utf-8").read()
    assert "T0 · Testigo" in html
    db.close()
    wss.close()


def test_old_unit_row_becomes_pheno_unit(tmp_path):
    """La «Fenología del ensayo» guardada como tratamiento 0 o -1 (antes) pasa a punto de
    fenología al abrir."""
    path = str(tmp_path / "t.sqlite3")
    d = Database(path)
    vid = d.add_variety("Fenología del ensayo", code="ENS")
    d.execute("UPDATE varieties SET treatment=0, rep=0 WHERE id=?", (vid,))
    d.close()
    d = Database(path)
    v = d.get_variety(vid)
    assert v["pheno_unit"] == 1 and v["treatment"] is None
    assert vid not in [v["id"] for v in d.list_varieties(include_archived=True)]
    d.close()


def test_move_week_data(db, tmp_path):
    """Mover datos de semana: todo pasa a la semana elegida; si allá ya hay un registro con
    datos de la misma parcela, el de origen se queda; los vacíos se reemplazan."""
    db.set_season_start(2026, dt.date(2026, 9, 7))
    v1, v2 = db.list_varieties()[:2]
    w1 = db.week_for_date(dt.date(2026, 10, 12))
    w2 = db.week_for_date(dt.date(2026, 10, 19))
    o = db.get_or_create_observation(v1["id"], w1["id"])
    db.update_observation(o["id"], bbch_code=61, notes="flor")
    photo = str(tmp_path / "f.jpg")
    open(photo, "wb").write(b"jpg")
    db.add_photo(o["id"], "detail", photo)
    m = db.add_measure("Brotes", "table", ["Largo"])
    db.add_entry(m, w1["id"], v1["id"], data={"Largo": "12"})
    db.get_or_create_observation(v1["id"], w2["id"])             # vacío en destino
    assert db.week_data_summary(w2["id"])["total"] == 0
    assert db.week_data_summary(w1["id"]) == {"records": 1, "photos": 1, "entries": 1,
                                              "attachments": 0, "total": 2, "names": [v1["name"]]}
    res = db.move_week_data(w1["id"], w2["id"])
    assert res == {"records": 1, "entries": 1, "attachments": 0, "merged": 0}
    assert db.week_data_summary(w1["id"])["total"] == 0
    moved = db.get_observation(v1["id"], w2["id"])
    assert moved["bbch_code"] == 61 and moved["id"] == o["id"]
    assert db.query_one("SELECT COUNT(*) AS n FROM photos WHERE observation_id=?", (o["id"],))["n"] == 1
    # Destino con datos: se conserva el de destino.
    db.update_observation(db.get_or_create_observation(v1["id"], w1["id"])["id"], bbch_code=55)
    db.update_observation(db.get_or_create_observation(v2["id"], w1["id"])["id"], bbch_code=57)
    p2 = str(tmp_path / "otra.jpg")
    open(p2, "wb").write(b"jpg")
    db.add_photo(db.get_observation(v1["id"], w1["id"])["id"], "detail", p2)
    res = db.move_week_data(w1["id"], w2["id"])
    assert res["records"] == 1 and res["merged"] == 1             # destino con datos: se juntan
    merged_obs = db.get_observation(v1["id"], w2["id"])
    assert merged_obs["bbch_code"] == 61 and "BBCH 55" in merged_obs["notes"]
    assert db.get_observation(v1["id"], w1["id"]) is None            # nada queda atrás
    assert db.query_one("SELECT COUNT(*) AS n FROM photos WHERE observation_id=?", (merged_obs["id"],))["n"] == 2
    assert db.query_one("SELECT COUNT(*) AS n FROM photos WHERE observation_id=? AND kind='detail' "
                        "AND is_primary=1", (merged_obs["id"],))["n"] == 1
    assert db.get_observation(v2["id"], w2["id"])["bbch_code"] == 57
    with pytest.raises(ValueError):
        db.move_week_data(w2["id"], w2["id"])


def test_move_measure_entries(db, tmp_path):
    """Mover una medición (fotos o planilla) a otra semana: solo esa medición; las fotos toman
    la fecha nueva; las filas vacías que el destino armó solo se quitan; lo que había se suma."""
    db.set_season_start(2026, dt.date(2026, 9, 7))
    v1, v2 = db.list_varieties()[:2]
    w1 = db.week_for_date(dt.date(2026, 10, 12))
    w2 = db.week_for_date(dt.date(2026, 10, 19))
    t = db.add_measure("Brotes", "table", ["Largo"])
    other = db.add_measure("Calibre", "table", ["mm"])
    db.add_entry(t, w1["id"], v1["id"], data={"Largo": "12"})
    db.add_entry(t, w1["id"], v2["id"], data={"Largo": "9"})
    db.add_entry(other, w1["id"], v1["id"], data={"mm": "18"})
    db.add_entry(t, w2["id"], v1["id"], data={"Largo": ""})          # fila vacía del destino
    db.add_entry(t, w2["id"], v2["id"], data={"Largo": "7"})         # dato que ya estaba
    assert db.move_measure_entries(t, w1["id"], w2["id"]) == 2
    assert len(db.list_entries(t, week_id=w1["id"])) == 0
    assert sorted(e["data"]["Largo"] for e in db.list_entries(t, week_id=w2["id"])) == ["12", "7", "9"]
    assert len(db.list_entries(other, week_id=w1["id"])) == 1        # la otra medición no se mueve
    img = db.add_measure("Fotos", "images")
    src = tmp_path / "20261012-NV-fotos-t1.jpg"
    src.write_bytes(b"jpg")
    e1 = db.add_entry(img, w1["id"], path=str(src))
    e2 = db.add_entry(img, w1["id"], path=str(tmp_path / "20261012-NV-fotos-t2.jpg"))
    assert db.move_measure_entries(img, w1["id"], w2["id"], [e1]) == 1
    moved = db.query_one("SELECT * FROM measure_entries WHERE id=?", (e1,))
    assert moved["week_id"] == w2["id"] and os.path.basename(moved["path"]).startswith("20261019")
    assert os.path.exists(moved["path"]) and not src.exists()
    assert db.query_one("SELECT week_id FROM measure_entries WHERE id=?", (e2,))["week_id"] == w1["id"]
    assert any(m["dst"] == "2026-10-19" for m in db.get_setting("week_moves_drive"))
    assert db.last_renames == [("20261012-NV-fotos-t1.jpg", os.path.basename(moved["path"]))]
    with pytest.raises(ValueError):
        db.move_measure_entries(img, w2["id"], w2["id"])


def test_move_week_syncs_over_empty_record(tmp_path):
    """El otro equipo recibe el registro movido aunque allá ya existiera uno vacío de la
    misma parcela en la semana de destino (no se cae la sincronización)."""
    a, b, da, dbdir = _two_devices(tmp_path)
    a.set_season_start(2026, dt.date(2026, 9, 7))
    v = a.list_varieties()[0]
    w1 = a.week_for_date(dt.date(2026, 10, 12))
    w2 = a.week_for_date(dt.date(2026, 10, 19))
    a.update_observation(a.get_or_create_observation(v["id"], w1["id"])["id"], bbch_code=61)
    a.get_or_create_observation(v["id"], w2["id"])
    _send(a, b, da, dbdir)
    a.move_week_data(w1["id"], w2["id"])
    _send(a, b, da, dbdir)
    bv = next(x for x in b.list_varieties() if x["name"] == v["name"])
    bw1 = b.query_one("SELECT id FROM sampling_weeks WHERE start_date='2026-10-12'")["id"]
    bw2 = b.query_one("SELECT id FROM sampling_weeks WHERE start_date='2026-10-19'")["id"]
    assert b.get_observation(bv["id"], bw2)["bbch_code"] == 61
    assert b.get_observation(bv["id"], bw1) is None


def test_unified_points_per_treatment_and_move_photos(tmp_path):
    """Fenología unificada en 3 puntos por tratamiento (caña gruesa, media, delgada): las
    parcelas T×R siguen para las mediciones; las fotos por parcela pasan a los puntos."""
    from workspaces import Workspaces
    wss = Workspaces(str(tmp_path / "data"))
    db = wss.open(wss.create("id", "tratamientos", "Corte de mulch", "CM"))
    db.setup_trial(2, 4)
    w = db.current_week(dt.date(2026, 10, 5))
    photo = str(tmp_path / "f.jpg")
    open(photo, "wb").write(b"jpg")
    for v in db.list_varieties():
        o = db.get_or_create_observation(v["id"], w["id"])
        db.update_observation(o["id"], bbch_code=61 if v["rep"] != 4 else 65, bbch_label="x")
        db.add_photo(o["id"], "detail", photo)
    db.set_unified_pheno(True, "treatment", ["Caña gruesa", "Caña media", "Caña delgada"])
    units = db.pheno_units()
    assert [u["name"] for u in units][:3] == ["T1 · Caña gruesa", "T1 · Caña media", "T1 · Caña delgada"]
    assert len(units) == 6 and len(db.list_varieties()) == 8
    assert all(len(t["parcels"]) == 4 for t in db.list_treatments())
    assert db.parcels_to_units_summary() == {"photos": 8, "records": 8, "weeks": 1}
    res = db.move_parcels_to_units()
    assert res == {"photos": 8, "states": 6}
    t1 = [u for u in units if u["treatment"] == 1]
    o1 = db.get_observation(t1[0]["id"], w["id"])           # R1 y R4 -> punto 1
    assert o1["bbch_code"] in (61, 65)
    assert db.query_one("SELECT COUNT(*) AS n FROM photos WHERE observation_id=?", (o1["id"],))["n"] == 2
    assert db.get_observation(db.list_varieties()[0]["id"], w["id"])["bbch_code"] == 61   # se conserva
    # Más tratamientos: los puntos siguen; menos puntos: se archivan (no se borran).
    db.setup_trial(3, 4)
    assert len(db.pheno_units()) == 9
    db.set_unified_pheno(True, "treatment", ["Caña gruesa", "Caña media"])
    assert len(db.pheno_units()) == 6 and len(db.pheno_units(include_archived=True)) == 9
    m = db.add_measure("Cañas", "table", ["N"])
    for v in db.list_varieties():
        db.add_entry(m, w["id"], v["id"], data={"N": str(v["treatment"] * 2 + v["rep"])})
    rep = ReportGenerator(db, str(tmp_path / "out"))
    html = open(rep.treatments(w["season"]).path, encoding="utf-8").read()
    assert "punto(s) por tratamiento" in html and "Estado BBCH medio por tratamiento" in html
    assert "T1R1" in html and "Cañas" in html
    assert open(rep.treatments(w["season"], package="pdf").path, "rb").read(5) == b"%PDF-"
    # Puntos comunes: una sección para el ensayo.
    db.set_unified_pheno(True, "trial", ["Gruesa", "Delgada"])
    assert [u["name"] for u in db.pheno_units()] == ["Ensayo · Gruesa", "Ensayo · Delgada"]
    html = open(rep.treatments(w["season"]).path, encoding="utf-8").read()
    assert "Fenología del ensayo (unificada)" in html
    db.set_unified_pheno(False)
    assert len(db.pheno_units()) == 12
    db.close()
    wss.close()


def test_plain_pdf_has_no_brand(db, tmp_path):
    """PDF simple: sin logo ni nombre de la app."""
    import crops
    w = db.current_week(dt.date(2026, 10, 5))
    v = db.list_varieties()[0]
    db.update_observation(db.get_or_create_observation(v["id"], w["id"])["id"], bbch_code=61)
    rep = ReportGenerator(db, str(tmp_path / "out"))
    app_name = "AeonCrop"
    branded = open(rep.weekly(w["id"], package="pdf").path, "rb").read()
    rep.plain_pdf = True
    plain = open(rep.weekly(w["id"], package="pdf").path, "rb").read()
    from pypdf import PdfReader
    import io
    text_b = "".join(p.extract_text() for p in PdfReader(io.BytesIO(branded)).pages)
    text_p = "".join(p.extract_text() for p in PdfReader(io.BytesIO(plain)).pages)
    assert app_name.upper() in text_b.upper() and app_name.upper() not in text_p.upper()
    assert b"/Producer" not in plain and len(plain) < len(branded)


# ------------------------------------------------------------------ AeonScout
def test_scout_catalog_capture_identify_and_drive(tmp_path):
    """AeonScout: catálogo inicial (con vinagrillo, milenrama y romaza), capturas con
    «No identificada» (NI-001…), carpetas de Drive por sección/especie/estadio y, al
    identificar, las fotos ya subidas se MUEVEN en Drive (no se suben de nuevo)."""
    import scout
    db = scout.ScoutDB(str(tmp_path))
    names = [s["name"] for s in db.species("malezas")]
    assert {"Vinagrillo", "Milenrama", "Romaza", "Correhuela"} <= set(names)
    assert any(s["kind"] == "benefico" for s in db.species("plagas"))
    assert db.species("enfermedades")
    ni = db.new_unidentified("malezas")
    assert db.get_species(ni)["name"] == "NI-001"
    assert db.get_species(db.new_unidentified("malezas"))["name"] == "NI-002"
    assert db.get_species(db.new_unidentified("plagas"))["name"] == "NI-001"   # por sección
    rec = db.add_record("malezas", ni, stage="Floración", organ="Planta completa", crop="frambuesa",
                        place_kind="predio", place="El Amanecer", place_code="AM", sector="Sector 1",
                        latitude=-36.6, longitude=-72.1)
    r = db.get_record(rec)
    base = db.photo_basename(r, "FR")
    assert base.startswith(r["taken_at"][:10].replace("-", "") + "_MZ_NI-001_Floracion_FR")
    path = os.path.join(db.photo_dir("malezas"), base + ".jpg")
    open(path, "wb").write(b"jpg")
    pid = db.add_photo(rec, path, view="Planta completa")
    q = db.query_one("SELECT * FROM drive_queue")
    assert q["name"] == f"Malezas/No identificadas/NI-001/Floración/{base}.jpg" and q["photo_id"] is None
    c = db.counts()
    assert c["malezas"]["pending"] == 1 and c["malezas"]["photos"] == 1
    assert db.missing_view("malezas", ni) != "Planta completa"
    # Subida (simulada) y luego identificar: queda «move» con la ruta nueva.
    db.execute("UPDATE drive_queue SET status='done', drive_id='abc' WHERE id=?", (q["id"],))
    vin = next(s["id"] for s in db.species("malezas") if s["name"] == "Vinagrillo")
    res = db.identify(ni, vin)
    assert res == {"records": 1, "photos": 1}
    p = db.query_one("SELECT * FROM scout_photos WHERE id=?", (pid,))
    assert "Vinagrillo" in os.path.basename(p["path"]) and os.path.exists(p["path"])
    q = db.query_one("SELECT * FROM drive_queue WHERE id=?", (q["id"],))
    assert q["status"] == "move" and q["name"].startswith("Malezas/Vinagrillo/Floración/")
    assert db.counts()["malezas"]["pending"] == 0
    assert db.stage_counts(vin) == {"Floración": 1}

    class FakeBackup:
        enabled = True
        moved, put = [], []

        def move_file(self, drive_id, remote):
            self.moved.append((drive_id, remote))

        def flush(self):
            return 0

        def put_file(self, path, remote):
            self.put.append((os.path.basename(path), remote))

    fb = FakeBackup()
    scout.ScoutDrive(db, fb).run()
    assert fb.moved == [("abc", q["name"])] and fb.put == [("registro.csv", "registro.csv")]
    assert db.query_one("SELECT status FROM drive_queue WHERE id=?", (q["id"],))["status"] == "done"
    text = open(os.path.join(db.base_dir, "registro.csv"), encoding="utf-8-sig").read()
    assert "Vinagrillo;Rumex acetosella;Floración" in text and "El Amanecer" in text
    with pytest.raises(ValueError):
        db.add_species("malezas", "vinagrillo")                  # ya existe (sin mayúsculas)
    sid = db.add_species("malezas", "Hierba azul", "Echium vulgare")
    assert db.get_species(sid)["scientific"] == "Echium vulgare"
    db.delete_record(rec)
    assert not os.path.exists(p["path"]) and db.counts()["malezas"]["records"] == 0
    db.close()


def test_scout_places_from_crop_modules(tmp_path):
    """Dónde: los ensayos y predios de cada cultivo (leídos sin abrir su módulo) y los
    sectores de un predio."""
    import scout
    from workspaces import Workspaces
    base = str(tmp_path / "data")
    wss = Workspaces(base)                        # frambuesa (raíz): NV, AM, LE
    am = wss.open(wss.by_code("AM"))
    am.save_unit("Meeker", "MEE", 2, 1)
    am.close()
    wss.close()
    pl = scout.places(base, "frambuesa")
    assert [(p["kind"], p["code"]) for p in pl] == [("ensayo", "NV"), ("predio", "AM"), ("predio", "LE")]
    secs = scout.sectors(next(p for p in pl if p["code"] == "AM"))
    assert secs and "Meeker" in secs[0] and "sector 2" in secs[0].lower()
    assert scout.places(base, "arandano") == []                # módulo aún sin abrir


def test_report_uses_available_canopy_and_counts_missing(db, tmp_path):
    """Informes: si la foto general principal no está en el teléfono (tomada en otro equipo
    y aún no bajada), va otra general que sí esté; si no hay ninguna, se cuenta como faltante
    y queda en la lista para bajarla de Drive."""
    w = db.current_week(dt.date(2026, 10, 5))
    v = db.list_varieties()[0]
    o = db.get_or_create_observation(v["id"], w["id"])
    db.update_observation(o["id"], bbch_code=61)
    paths = {}
    for k, seed in (("canopy", 1), ("detail", 2)):
        paths[k] = str(tmp_path / f"{k}.jpg")
        synthetic_photo(61, k, paths[k], seed)
        db.add_photo(o["id"], k, paths[k])
    gone = str(tmp_path / "otra_general.jpg")              # principal nueva, sin archivo aquí
    db.add_photo(o["id"], "canopy", gone, primary=True)
    assert db.get_photos(o["id"])["canopy"]["path"] == paths["canopy"]
    rep = ReportGenerator(db, str(tmp_path / "out"))
    rep.photo_mode = "canopy"
    res = rep.weekly(w["id"])
    assert open(res.path).read().count("data:image/jpeg") == 1 and res.missing == 0
    os.remove(paths["canopy"])                              # ninguna general en el teléfono
    res = rep.weekly(w["id"])
    assert res.missing == 1
    assert db.register_missing_photos() == 2
    assert db.query_one("SELECT COUNT(*) AS n FROM sync_missing")["n"] == 2


def test_week_move_relocates_drive_files(db, tmp_path):
    """Mover datos de semana: lo ya subido a Drive (foto del registro y foto adjunta) pasa a
    la carpeta de la nueva semana (que se crea), sin subirlo de nuevo; la carpeta vieja,
    vacía, va a la papelera."""
    import json
    import urllib.parse
    from drive_backup import DriveBackup

    class MovableDrive(FakeDrive):
        def __call__(self, method, url, headers, body):
            fid = url.split("/files/")[1].split("?")[0] if "/files/" in url else ""
            qs = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            if method == "GET" and fid and "q" not in qs and "alt=media" not in url:
                return 200, json.dumps({"parents": self.files[fid]["parents"]}).encode()
            if method == "PATCH" and fid and "uploadType" not in url:
                meta = json.loads(body or b"{}")
                f = self.files[fid]
                if meta.get("trashed"):
                    f["trashed"] = True
                if "name" in meta:
                    f["name"] = meta["name"]
                if "addParents" in qs:
                    f["parents"] = [p for p in f["parents"] if p not in qs.get("removeParents", [""])[0].split(",")]
                    f["parents"].append(qs["addParents"][0])
                return 200, json.dumps({"id": fid}).encode()
            if method == "GET" and "q" in qs:              # sin lo que está en la papelera
                code, data = super().__call__(method, url, headers, body)
                hits = [dict(h, mimeType="application/vnd.google-apps.folder" if self.files[h["id"]]["folder"]
                             else "image/jpeg")
                        for h in json.loads(data)["files"] if not self.files[h["id"]].get("trashed")]
                return code, json.dumps({"files": hits}).encode()
            return super().__call__(method, url, headers, body)

        def path_of(self, fid):
            parts = []
            while fid in self.files:
                parts.append(self.files[fid]["name"])
                ps = self.files[fid]["parents"]
                fid = ps[0] if ps else None
            return "/".join(reversed(parts))

    class Auth:
        def get_token(self, interactive):
            return "t"

    fake = MovableDrive()
    db.set_setting("drive_enabled", True)
    drive = DriveBackup(db, authorizer=Auth(), transport=fake, metered=lambda: False)
    db.set_season_start(2026, dt.date(2026, 9, 7))
    v = db.list_varieties()[0]
    w1 = db.week_for_date(dt.date(2026, 10, 12))
    w2 = db.week_for_date(dt.date(2026, 10, 19))
    o = db.get_or_create_observation(v["id"], w1["id"])
    db.update_observation(o["id"], bbch_code=61)
    photo, att = str(tmp_path / "20261012-C11G.jpg"), str(tmp_path / "20261012-C11A.jpg")
    synthetic_photo(61, "canopy", photo, 1)
    synthetic_photo(61, "detail", att, 2)
    drive.enqueue(db.add_photo(o["id"], "canopy", photo), photo, flush=False)
    db.add_attachment(v["id"], w1["season"], att, week_id=w1["id"])
    drive.enqueue(None, att, remote=f"{drive.week_path(w1['start_date'])}/Adjuntas/{os.path.basename(att)}",
                  flush=False)
    assert drive.flush() == 2
    ids = {os.path.basename(r["path"]): r["drive_id"] for r in db.query("SELECT * FROM drive_queue")}
    old = drive.week_folder(w1["start_date"])
    assert old in fake.path_of(ids[os.path.basename(photo)])
    # Lo subido por OTRO equipo: este teléfono no lo tiene en su cola (se busca por nombre).
    db.execute("DELETE FROM drive_queue WHERE path=?", (att,))
    db.move_week_data(w1["id"], w2["id"])
    n_files = sum(1 for f in fake.files.values() if not f["folder"])
    new_photo = db.query_one("SELECT path FROM photos")["path"]
    new_att = db.query_one("SELECT path FROM variety_attachments")["path"]
    assert os.path.basename(new_photo) == "20261019-C11G.jpg" and os.path.exists(new_photo)
    assert os.path.basename(new_att) == "20261019-C11A.jpg" and not os.path.exists(att)
    drive.metered = lambda: True                    # con datos móviles y «solo Wi-Fi»: igual se mueve
    drive.flush()
    new = drive.week_folder(w2["start_date"])
    assert fake.path_of(ids[os.path.basename(photo)]).endswith(f"{new}/20261019-C11G.jpg")
    assert fake.path_of(ids[os.path.basename(att)]).endswith(f"{new}/Adjuntas/20261019-C11A.jpg")
    assert sum(1 for f in fake.files.values() if not f["folder"]) == n_files      # nada se subió de nuevo
    old_dirs = [f for f in fake.files.values() if f["folder"] and f["name"] == old.split("/")[-1]]
    assert old_dirs and all(f.get("trashed") for f in old_dirs)
    assert not db.get_setting("week_moves_drive")
    assert drive.relocate_weeks() == 0                                             # ya está todo en su lugar


def test_old_week_moves_fixed_once(db, tmp_path):
    """Lo movido de semana ANTES de esta versión: la foto lleva la fecha de la semana vieja;
    una vez se renombra con la de su semana (y queda para moverla en Drive)."""
    db.set_season_start(2026, dt.date(2026, 9, 7))
    v = db.list_varieties()[0]
    w2 = db.week_for_date(dt.date(2026, 10, 19))
    o = db.get_or_create_observation(v["id"], w2["id"])
    db.update_observation(o["id"], bbch_code=61)
    p = str(tmp_path / "20261012-C11G.jpg")
    synthetic_photo(61, "canopy", p, 1)
    legacy = str(tmp_path / "28092026-C11D.jpg")          # formato antiguo: no se toca
    synthetic_photo(61, "detail", legacy, 2)
    db.add_photo(o["id"], "canopy", p)
    db.add_photo(o["id"], "detail", legacy)
    assert db.fix_week_names() == 1
    paths = sorted(os.path.basename(r["path"]) for r in db.query("SELECT path FROM photos"))
    assert paths == ["20261019-C11G.jpg", "28092026-C11D.jpg"]
    todo = db.get_setting("week_moves_drive")
    assert todo == [{"old": "20261012-C11G.jpg", "path": str(tmp_path / "20261019-C11G.jpg"),
                     "src": "2026-10-12", "dst": "2026-10-19", "sub": ""}]
    assert db.fix_week_names() == 0                           # una sola vez


class MovableDrive(FakeDrive):
    """FakeDrive que además mueve, renombra y manda a la papelera (PATCH de metadatos)."""

    def __call__(self, method, url, headers, body):
        import json
        import urllib.parse
        fid = url.split("/files/")[1].split("?")[0] if "/files/" in url else ""
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        if method == "GET" and fid and "q" not in qs and "alt=media" not in url:
            f = self.files[fid]
            return 200, json.dumps({"id": fid, "name": f["name"], "parents": f["parents"],
                                    "mimeType": "application/vnd.google-apps.folder" if f["folder"]
                                    else "image/jpeg"}).encode()
        if method == "PATCH" and fid and "uploadType" not in url:
            meta = json.loads(body or b"{}")
            f = self.files[fid]
            if meta.get("trashed"):
                f["trashed"] = True
            if "name" in meta:
                f["name"] = meta["name"]
            if "addParents" in qs:
                f["parents"] = [p for p in f["parents"] if p not in qs.get("removeParents", [""])[0].split(",")]
                f["parents"].append(qs["addParents"][0])
            return 200, json.dumps({"id": fid}).encode()
        if method == "GET" and "q" in qs:
            code, data = super().__call__(method, url, headers, body)
            hits = [dict(h, mimeType="application/vnd.google-apps.folder" if self.files[h["id"]]["folder"]
                         else "image/jpeg", parents=self.files[h["id"]]["parents"],
                         size=str(len(self.files[h["id"]]["data"])),
                         createdTime=f"2026-01-01T00:00:{int(h['id'][1:]):05d}")
                    for h in json.loads(data)["files"] if not self.files[h["id"]].get("trashed")]
            if "mimeType!=" in qs["q"][0]:
                hits = [h for h in hits if not self.files[h["id"]]["folder"]]
            return code, json.dumps({"files": hits}).encode()
        return super().__call__(method, url, headers, body)

    def path_of(self, fid):
        parts = []
        while fid in self.files:
            parts.append(self.files[fid]["name"])
            ps = self.files[fid]["parents"]
            fid = ps[0] if ps else None
        return "/".join(reversed(parts))

    def live(self):
        return sorted(self.path_of(k) for k, f in self.files.items() if not f["folder"] and not f.get("trashed"))


def test_drive_subfolder_per_parcel_in_id(tmp_path):
    """I+D: dentro de la carpeta semanal, una subcarpeta por variedad o parcela (T0R1…); las
    adjuntas en «<parcela>/Adjuntas». Lo ya subido sin subcarpeta se ordena una vez (sin
    subirlo de nuevo); los predios no cambian."""
    from drive_backup import DriveBackup
    from workspaces import Workspaces

    class Auth:
        def get_token(self, interactive):
            return "t"
    wss = Workspaces(str(tmp_path / "data"))
    db = wss.open(wss.create("id", "tratamientos", "Urea", "AUF"))
    db.setup_trial(2, 1, t0=True)
    db.set_setting("drive_enabled", True)
    fake = MovableDrive()
    drive = DriveBackup(db, authorizer=Auth(), transport=fake, metered=lambda: False)
    w = db.week_for_date(dt.date(2026, 10, 26))
    t0, t1 = db.list_varieties()
    o0 = db.get_or_create_observation(t0["id"], w["id"])
    o1 = db.get_or_create_observation(t1["id"], w["id"])
    p0, p1, a1 = (str(tmp_path / n) for n in ("20261026-AUF-T0R1G.jpg", "20261026-AUF-T1R1G.jpg",
                                              "20261026-AUF-T1R1A.jpg"))
    for i, p in enumerate((p0, p1, a1)):
        synthetic_photo(61, "canopy", p, i)
    week_dir = drive.week_path(w["start_date"])
    # T0R1: subida antes de esta versión, suelta en la carpeta semanal.
    pid0 = db.add_photo(o0["id"], "canopy", p0)
    db.execute("INSERT INTO drive_queue(photo_id, path, name, created_at) VALUES (?,?,?,?)",
               (pid0, p0, f"{week_dir}/{os.path.basename(p0)}", "2026-10-26"))
    drive._target_for = lambda *a, **k: None                  # subir como lo hacía la versión anterior
    drive.flush()
    del drive._target_for
    db.set_setting("weeks_drive_checked_v2", None)
    # T1R1: nueva, con adjunta.
    drive.enqueue(db.add_photo(o1["id"], "canopy", p1), p1, flush=False)
    db.add_attachment(t1["id"], w["season"], a1, week_id=w["id"])
    assert drive._target_for(a1) == f"{week_dir}/T1R1/Adjuntas/{os.path.basename(a1)}"
    drive.enqueue(None, a1, remote=drive._target_for(a1), flush=False)
    n_before = len(fake.live())
    drive.flush()
    live = fake.live()
    assert any(x.endswith(f"Semana 44 · 26-10-2026/T0R1/{os.path.basename(p0)}") for x in live)   # ordenada
    assert any(x.endswith(f"Semana 44 · 26-10-2026/T1R1/{os.path.basename(p1)}") for x in live)
    assert any(x.endswith(f"Semana 44 · 26-10-2026/T1R1/Adjuntas/{os.path.basename(a1)}") for x in live)
    assert len(live) == n_before + 2                           # la de T0R1 se movió, no se subió de nuevo
    # Predio: sin subcarpeta de unidad.
    am = wss.open(wss.by_code("AM"))
    pd = DriveBackup(am, authorizer=Auth(), transport=fake, metered=lambda: False)
    assert pd._unit_folder(1) == ""                            # predio: sin subcarpeta de unidad
    am.close()
    db.close()
    wss.close()


def test_reorganize_files_uploaded_by_other_app(tmp_path):
    """Fotos de las primeras semanas subidas por OTRA app o equipo: no están en
    la cola de este teléfono, pero al sincronizar se buscan por nombre y pasan a su carpeta
    (semana y parcela); la carpeta vieja vacía va a la papelera."""
    from drive_backup import DriveBackup
    from workspaces import Workspaces

    class Auth:
        def get_token(self, interactive):
            return "t"
    wss = Workspaces(str(tmp_path / "data"))
    db = wss.open(wss.create("id", "tratamientos", "Urea", "AUF"))
    db.setup_trial(2, 1, t0=True)
    db.set_setting("drive_enabled", True)
    fake = MovableDrive()
    drive = DriveBackup(db, authorizer=Auth(), transport=fake, metered=lambda: False)
    w = db.week_for_date(dt.date(2026, 9, 14))
    paths = []
    for v in db.list_varieties():
        o = db.get_or_create_observation(v["id"], w["id"])
        p = str(tmp_path / f"20260914-AUF-{v['name']}G.jpg")
        synthetic_photo(61, "canopy", p, 1)
        db.add_photo(o["id"], "canopy", p)
        paths.append(p)
    # La otra app las subió sueltas en la semana (y en «Adjuntas», que quedará vacía).
    week_dir = drive.week_path(w["start_date"])
    for p in paths:
        drive._upload(p, f"{week_dir}/{os.path.basename(p)}")
    drive._upload(paths[0], f"{week_dir}/Adjuntas/x.jpg")
    for f in fake.files.values():
        if f["name"] == "x.jpg":
            f["trashed"] = True                             # Adjuntas queda vacía
    assert not db.query("SELECT 1 FROM drive_queue")        # no están en la cola de este teléfono
    assert drive.reorganize(force=True) == 2
    live = fake.live()
    assert any(x.endswith("Semana 38 · 14-09-2026/T0R1/20260914-AUF-T0R1G.jpg") for x in live)
    assert any(x.endswith("Semana 38 · 14-09-2026/T1R1/20260914-AUF-T1R1G.jpg") for x in live)
    assert drive.reorganize() == 0                          # ya ordenado (y no repite antes de 6 h)
    assert drive.reorganize(force=True) == 0
    db.close()
    wss.close()


def test_clean_empty_folders_after_reorganize(tmp_path):
    """Al sincronizar, las carpetas vacías del ensayo (semanas, parcelas, «Adjuntas») van a
    la papelera; las que tienen archivos y la del ensayo se quedan."""
    from drive_backup import DriveBackup
    from workspaces import Workspaces

    class Auth:
        def get_token(self, interactive):
            return "t"
    wss = Workspaces(str(tmp_path / "data"))
    db = wss.open(wss.create("id", "tratamientos", "Urea", "AUF"))
    db.set_setting("drive_enabled", True)
    fake = MovableDrive()
    drive = DriveBackup(db, authorizer=Auth(), transport=fake, metered=lambda: False)
    full = f"{drive.prefix}Año 2026/Semana 44 · 26-10-2026/T1R1"
    for path in (f"{drive.prefix}Año 2026/Semana 45 · 02-11-2026/T0R1",
                 f"{drive.prefix}Año 2026/Semana 45 · 02-11-2026/Adjuntas",
                 f"{drive.prefix}Año 2026/Semana 38 · 14-09-2026", full):
        parent = drive.root_id()
        for part in path.strip("/").split("/"):
            parent = drive._folder(part, parent)
    p = str(tmp_path / "20261026-AUF-T1R1G.jpg")
    synthetic_photo(61, "canopy", p, 1)
    drive._upload(p, f"{full}/{os.path.basename(p)}")
    assert drive.clean_empty_folders() == 4          # semana 45 (+ T0R1 y Adjuntas) y semana 38
    alive = {f["name"] for f in fake.files.values() if f["folder"] and not f.get("trashed")}
    assert {"Semana 44 · 26-10-2026", "T1R1", "Año 2026", "Urea", "I+D"} <= alive
    assert not {"Semana 45 · 02-11-2026", "Semana 38 · 14-09-2026", "T0R1", "Adjuntas"} & alive
    assert drive.clean_empty_folders() == 0
    db.close()
    wss.close()


def test_tidy_merges_dupes_renames_old_dates_and_trashes_copies(tmp_path):
    """Orden completo al sincronizar (caso «Nuevas variedades»): dos «Respaldos» y dos
    «Semana 37» se juntan; las fotos que en Drive siguen con la fecha de la semana 45 pero en
    el teléfono ya son de la 44 se renombran y mueven; la copia exacta va a la papelera; las
    carpetas vacías también."""
    from drive_backup import DriveBackup
    from workspaces import Workspaces

    class Auth:
        def get_token(self, interactive):
            return "t"
    wss = Workspaces(str(tmp_path / "data"))
    db = wss.open(wss.by_code("NV"))
    db.set_setting("drive_enabled", True)
    fake = MovableDrive()
    drive = DriveBackup(db, authorizer=Auth(), transport=fake, metered=lambda: False)
    db.set_season_start(2026, dt.date(2026, 9, 7))
    v = db.list_varieties()[0]
    w44 = db.week_for_date(dt.date(2026, 10, 26))
    o = db.get_or_create_observation(v["id"], w44["id"])
    local = str(tmp_path / f"20261026-NV-{v['code']}G.jpg")       # ya renombrada en el teléfono
    synthetic_photo(61, "canopy", local, 1)
    db.add_photo(o["id"], "canopy", local)
    root = drive.root_id()

    def mk(name, parent):
        import json
        code, data = fake("POST", "https://x/drive/v3/files?fields=id", {}, json.dumps(
            {"name": name, "parents": [parent], "mimeType": "application/vnd.google-apps.folder"}).encode())
        return json.loads(data)["id"]
    ens = root
    for part in drive.prefix.strip("/").split("/"):
        ens = drive._folder(part, ens)
    mk("Respaldos", ens)
    r2 = mk("Respaldos", ens)
    drive._upload(local, f"{drive.prefix}Respaldos/x.sqlite3".replace(drive.prefix, drive.prefix))
    anio = drive._folder("Año 2026", ens)
    mk("Semana 37 · 07-09-2026", anio)
    old45 = f"{drive.prefix}Año 2026/Semana 45 · 02-11-2026"
    for _ in range(2):                                           # la foto y su copia exacta
        drive._upload(local, f"{old45}/20261102-NV-{v['code']}G.jpg")
    mk("Semana 37 · 07-09-2026", anio)
    db.set_setting("drive_folders", {})
    t = drive.tidy()
    live = fake.live()
    assert t["merged"] == 1 and t["renamed"] == 1 and t["dupes"] == 1
    want = f"Semana 44 · 26-10-2026/{v['name']}/20261026-NV-{v['code']}G.jpg"
    assert sum(x.endswith(want) for x in live) == 1
    assert not any("Semana 45" in x for x in live)
    alive = [f["name"] for f in fake.files.values() if f["folder"] and not f.get("trashed")]
    assert alive.count("Respaldos") == 1 and "Semana 37 · 07-09-2026" not in alive
    assert not any(f["name"] == "Semana 45 · 02-11-2026" and not f.get("trashed")
                   for f in fake.files.values())
    assert drive.tidy() == {"merged": 0, "renamed": 0, "moved": 0, "dupes": 0, "folders": 0}
    db.close()
    wss.close()


def test_tidy_trashes_old_dated_copies_already_in_their_week(tmp_path):
    """Caso «Urea»: la otra app subió 20261102-AUF-T6R1G.jpg a la semana 45 y la versión
    movida (20261026-…, mismo tamaño) ya está en la 44: la copia vieja va a la papelera y la
    carpeta de la semana 45 también (quedó vacía). Una foto distinta (otro tamaño) no se toca."""
    from drive_backup import DriveBackup
    from workspaces import Workspaces

    class Auth:
        def get_token(self, interactive):
            return "t"
    wss = Workspaces(str(tmp_path / "data"))
    db = wss.open(wss.create("id", "tratamientos", "Urea", "AUF"))
    db.setup_trial(2, 1, t0=False)
    db.set_setting("drive_enabled", True)
    fake = MovableDrive()
    drive = DriveBackup(db, authorizer=Auth(), transport=fake, metered=lambda: False)
    w44 = db.week_for_date(dt.date(2026, 10, 26))
    t1, t2 = db.list_varieties()
    paths = {}
    for v, seed in ((t1, 1), (t2, 2)):
        o = db.get_or_create_observation(v["id"], w44["id"])
        p = str(tmp_path / f"20261026-AUF-{v['name']}G.jpg")
        synthetic_photo(61, "canopy", p, seed)
        db.add_photo(o["id"], "canopy", p)
        paths[v["name"]] = p
        drive._upload(p, drive._target_for(p))                       # ya en su semana
    old45 = f"{drive.prefix}Año 2026/Semana 45 · 02-11-2026"
    drive._upload(paths["T1R1"], f"{old45}/20261102-AUF-T1R1G.jpg")    # copia exacta, nombre viejo
    other = str(tmp_path / "otra.jpg")
    synthetic_photo(40, "canopy", other, 9)                              # otro tamaño: otra foto
    drive._upload(other, f"{old45}/20261102-AUF-T2R1G.jpg")
    t = drive.tidy()
    live = fake.live()
    assert t["dupes"] == 1
    assert not any(x.endswith("20261102-AUF-T1R1G.jpg") for x in live)
    assert sum(x.endswith("Semana 44 · 26-10-2026/T1R1/20261026-AUF-T1R1G.jpg") for x in live) == 1
    assert any(x.endswith("20261102-AUF-T2R1G.jpg") for x in live)      # distinta: se conserva
    db.close()
    wss.close()


def test_sync_missing_forgets_photos_no_record_uses(tmp_path):
    """«N fotos por bajar» que nunca se van: si el registro ya no usa ese archivo (foto
    borrada, o datos movidos de semana y la foto cambió de nombre) deja de esperarse; y las
    que se buscaron muchas veces sin encontrarlas ya no se cuentan."""
    import sync_drive

    s, ws, open_db, data = _device(tmp_path, "A", FakeDrive())
    db = open_db(ws.by_code("NV"))
    db.execute("INSERT INTO sync_missing(path, tries) VALUES (?, 0)", (str(tmp_path / "ya-no-existe.jpg"),))
    v = db.list_varieties()[0]
    w = db.week_for_date(dt.date(2026, 10, 26))
    o = db.get_or_create_observation(v["id"], w["id"])
    gone = str(tmp_path / "A" / "20261026-NV-X.jpg")
    db.add_photo(o["id"], "canopy", gone)                 # el registro la usa, pero no está en Drive
    db.execute("INSERT INTO sync_missing(path, tries) VALUES (?, ?)", (gone, sync_drive.GIVE_UP_TRIES - 1))
    got, left = s.fetch_missing(db)
    assert got == 0 and left == 0                         # la vieja se olvida; la otra llegó al tope
    assert [r["path"] for r in db.query("SELECT path FROM sync_missing")] == [gone]


def test_backup_photos_keeps_tidying_when_a_step_fails(tmp_path, monkeypatch):
    """Si mover lo de semanas falla (red, permiso), igual se ordena y limpia Drive y se
    sube lo pendiente; el error queda en el diagnóstico. Y el orden completo, a mano, como
    mucho cada hora (para que sincronizar no demore de más)."""
    from drive_backup import DriveBackup

    s, ws, open_db, data = _device(tmp_path, "A", FakeDrive())
    db = open_db(ws.by_code("NV"))
    db.set_setting("drive_enabled", True)
    calls = []

    def boom(self):
        calls.append("relocate")
        raise RuntimeError("sin red")
    monkeypatch.setattr(DriveBackup, "relocate_weeks", boom)
    monkeypatch.setattr(DriveBackup, "reorganize", lambda self, force=False: calls.append(("reorganize", force)) or 0)

    def tidy(self):
        calls.append("tidy")
        self.db.set_setting("layout_tidied_at", __import__("time").time())
        return {"merged": 0, "renamed": 0, "moved": 0, "dupes": 0, "folders": 0}
    monkeypatch.setattr(DriveBackup, "tidy", tidy)
    monkeypatch.setattr(DriveBackup, "flush", lambda self: calls.append("flush") or 0)
    s._backup_photos(db, manual=True)
    assert calls == ["relocate", ("reorganize", True), "tidy", "flush"]
    calls.clear()
    s._backup_photos(db, manual=True)                    # nada cambió: no se vuelve a ordenar
    assert calls == ["relocate", "flush"]
    calls.clear()
    s._backup_photos(db, manual=False)                   # tampoco en la automática
    assert calls == ["relocate", "flush"]


def test_drive_ordering_only_when_something_changed_and_not_repeated_after_errors(tmp_path, monkeypatch):
    """Ordenar Drive (cientos de pedidos) solo si cambió algo en el ensayo; si falla a medias,
    queda anotado igual y no se repite en cada sincronización."""
    import time as _t
    import sync_drive
    from drive_backup import DriveBackup
    s, ws, open_db, data = _device(tmp_path, "A", FakeDrive())
    db = open_db(ws.by_code("NV"))
    db.set_setting("drive_enabled", True)
    calls = []
    monkeypatch.setattr(DriveBackup, "relocate_weeks", lambda self: 0)

    def reorg(self, force=False):
        calls.append("reorganize")
        raise RuntimeError("Drive se cortó a medias")
    monkeypatch.setattr(DriveBackup, "reorganize", reorg)
    monkeypatch.setattr(DriveBackup, "tidy", lambda self: calls.append("tidy") or
                        {"merged": 0, "renamed": 0, "moved": 0, "dupes": 0, "folders": 0})
    monkeypatch.setattr(DriveBackup, "flush", lambda self: 0)
    s._backup_photos(db)
    assert calls == ["reorganize", "tidy"]                # primera vez: todo
    calls.clear()
    s._backup_photos(db)
    assert calls == []                                    # el error no lo hace repetir
    v = db.list_varieties()[0]
    w = db.week_for_date(dt.date(2026, 10, 12))
    o = db.get_or_create_observation(v["id"], w["id"])
    photo = str(tmp_path / "x.jpg")
    open(photo, "wb").write(b"jpg")
    db.add_photo(o["id"], "detail", photo)                # foto nueva…
    s._backup_photos(db)
    assert calls == []                                    # …pero hace menos de 1 h del orden anterior
    db.set_setting("layout_checked_at", _t.time() - sync_drive.REORDER_EVERY - 5)
    db.set_setting("layout_tidied_at", _t.time() - sync_drive.REORDER_EVERY - 5)
    db.set_setting("layout_sig", "otra")
    s._backup_photos(db)
    assert calls == ["reorganize", "tidy"]                # cambió algo y pasó la hora: se ordena
    calls.clear()
    db.set_setting("layout_checked_at", _t.time() - sync_drive.FULL_CHECK_EVERY - 5)
    s._backup_photos(db)
    assert calls == ["reorganize"]                        # sin cambios: una vez por semana igual


def test_yield_estimate_counts_boxes_and_drive_folder(tmp_path):
    """Estimación de rendimiento: conteo por foto (a mano o desde las cajas de IA+), la
    extrapolación a frutos por planta y kg/ha, y las fotos en «AeonCrop/Frambuesa/
    Estimaciones de rendimiento/<fecha · lugar · sector>/» (aparte de I+D y Predio) con la
    planilla estimaciones.csv."""
    import crops
    import rendimiento as R
    from drive_backup import DriveBackup

    class Auth:
        def get_token(self, interactive):
            return "t"
    d = R.YieldDB(str(tmp_path / "data"), "frambuesa")
    d.set_setting("drive_enabled", True)
    sid = d.new_set({"kind": "ensayo", "name": "Nuevas variedades", "code": "NV"}, "Meeker", "2026-11-09",
                    fruit_g=4.0, fruit_set=80, coverage=50, plants_ha=10000)
    s = d.get_set(sid)
    paths = []
    for i in range(3):
        p = str(tmp_path / f"{d.photo_basename(s)}-{i}.jpg")
        synthetic_photo(61, "detail", p, i)
        paths.append(p)
    p1, p2, p3 = (d.add_photo(sid, p) for p in paths)
    d.set_counts(p1, {"boton": 10, "flor": 6, "fruto_verde": 4})          # a mano
    labels = {os.path.basename(paths[1]): {"boxes": [{"c": "flor", "x": 0, "y": 0, "w": .1, "h": .1}] * 5
                                           + [{"c": "yema", "x": 0, "y": 0, "w": .1, "h": .1}]},
              os.path.basename(paths[0]): {"boxes": [{"c": "flor", "x": 0, "y": 0, "w": .1, "h": .1}]}}
    assert d.apply_boxes(labels) == 1                     # la contada a mano no se pisa
    assert d.counts(p2)["flor"] == 5 and "yema" not in d.counts(p2) and d.count_source(p2) == "ia"
    r = d.result(sid)
    assert (r["fruits"], r["flowers"], r["counted"], r["photos"]) == (4, 21, 2, 3)
    assert r["sample"] == pytest.approx(4 + .8 * 21)
    assert r["per_plant"] == pytest.approx((4 + .8 * 21) / .5)
    assert r["kg_ha"] == pytest.approx(r["per_plant"] * 4 / 1000 * 10000)
    # Drive: carpeta aparte, una por estimación, y la planilla.
    fake = MovableDrive()
    rd = R.YieldDrive(d, DriveBackup(d, authorizer=Auth(), transport=fake, metered=lambda: False,
                                     crop=crops.get("frambuesa")))
    assert rd.run() == 3
    live = fake.live()
    folder = "AeonCrop/Frambuesa/Estimaciones de rendimiento/2026-11-09 · Nuevas variedades · Meeker/"
    assert sum(x.startswith(folder) for x in live) == 3
    assert "AeonCrop/Frambuesa/Estimaciones de rendimiento/estimaciones.csv" in live
    # Cambiar el sector: las fotos ya subidas pasan a la carpeta nueva (sin subirlas de nuevo).
    d.update_set(sid, sector="Regina")
    rd.run()
    assert sum(x.startswith(folder.replace("Meeker", "Regina")) for x in fake.live()) == 3
    assert len([x for x in fake.live() if x.endswith(".jpg")]) == 3
    csv = open(d.export_csv(), encoding="utf-8-sig").read()
    assert ";Regina;3;2;10;0;11;0;4;" in csv and csv.rstrip().endswith(";41,6;0,17;1664;Foto;;;;;;;")   # 1,66 t/ha


def test_drive_token_shared_and_one_request_at_a_time(tmp_path):
    """El permiso de Google se pide una sola vez aunque lo pidan varios respaldos y hilos a la
    vez (antes cada uno pedía el suyo y, al coincidir, la app se podía cerrar en Android)."""
    import threading
    import time as _t
    import drive_backup as dbk
    from drive_backup import DriveBackup

    calls, inside, overlap = [], [0], [False]

    class SlowAuth:
        def get_token(self, interactive):
            inside[0] += 1
            overlap[0] |= inside[0] > 1
            _t.sleep(.05)
            calls.append(1)
            inside[0] -= 1
            return "t"
    dbk._SHARED_TOKEN.clear()
    dbs = [Database(str(tmp_path / f"d{i}.sqlite3")) for i in range(3)]
    for d in dbs:
        d.set_setting("drive_enabled", True)
    auth = SlowAuth()
    backups = [DriveBackup(d, authorizer=auth, transport=FakeDrive(), metered=lambda: False) for d in dbs]
    threads = [threading.Thread(target=b._get_token) for b in backups for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(calls) == 1 and not overlap[0]
    backups[0]._drop_token()                              # rechazado (401): se pide de nuevo una vez
    backups[1]._token = None
    backups[1]._get_token()
    assert len(calls) == 2
    dbk._SHARED_TOKEN.clear()


def test_hidden_by_opacity_stops_at_the_window():
    """La ventana de Kivy es su propio «parent»: revisar si IA+ se ve no debe colgarse."""
    from ui.visibility import hidden_by_opacity

    class W:
        def __init__(self, parent=None, opacity=1.0):
            self.parent, self.opacity = parent, opacity

    win = W()
    win.parent = win
    screen = W(win)
    btn = W(W(screen))
    assert hidden_by_opacity(btn) is False
    screen.opacity = 0
    assert hidden_by_opacity(btn) is True


def test_sector_at_gps_point_on_the_predio_map():
    """Rendimiento: el GPS (o el EXIF de la foto) cae en un sector del plano de El Amanecer."""
    import json
    from pathlib import Path
    import geo
    plan = json.loads((Path(__file__).resolve().parent.parent / "assets" / "maps" / "AM.json")
                      .read_text(encoding="utf-8"))
    g = plan["geo"]
    s = next(x for x in plan["sectors"] if x["id"] == "E2-S7")
    ring = s["parts"][0]
    x, y = sum(ring[0::2]) / len(ring[0::2]), sum(ring[1::2]) / len(ring[1::2])
    lat, lon = (y + g["y0"]) / g["ky"], (x + g["x0"]) / g["kx"]
    hit = geo.sector_at(plan, lat, lon)
    assert hit and hit["equipo"] == 2
    assert geo.sector_at(plan, lat + 0.05, lon) is None        # a 5 km: fuera del predio
    assert geo.sector_at({"sectors": []}, lat, lon) is None    # plano sin coordenadas


def test_notebook_sheets_and_pasted_photos(db, tmp_path):
    """Cuaderno: varias hojas por día (la 1 sigue en text/ink) y fotos pegadas con su lugar."""
    import notebook_export as ne
    e = db.note_for_day("2026-11-20", create=True)
    assert [p["text"] for p in db.note_pages(e)] == [""]
    db.save_note_page(e["id"], 0, "hoja uno", "")
    assert db.add_note_page(e["id"]) == 1
    db.save_note_page(e["id"], 1, "hoja dos", '[{"c": "#000000", "w": 0.06, "p": [1, 1, 2, 2]}]')
    db.add_note_page(e["id"])
    db.save_note_page(e["id"], 2, "hoja tres", "")
    e = db.note_for_day("2026-11-20")
    assert e["text"] == "hoja uno"
    assert [p["text"] for p in db.note_pages(e)] == ["hoja uno", "hoja dos", "hoja tres"]
    photo = tmp_path / "f.jpg"
    from PIL import Image
    Image.new("RGB", (40, 30), (200, 40, 40)).save(photo)
    p1 = db.add_note_photo(e["id"], str(photo), page=1, place={"x": 4, "y": 5, "w": 6, "r": 10})
    p2 = db.add_note_photo(e["id"], str(photo), page=2)
    db.place_note_photo(p2, 2, {"x": 1, "y": 2, "w": 3, "r": -5})
    pdf = ne.render(db.note_for_day("2026-11-20"), "Prueba", "NV", str(tmp_path / "c.pdf"))
    import pypdf
    assert len(pypdf.PdfReader(pdf).pages) == 3
    # borrar la hoja 2: la 3 pasa a ser la 2, con su foto; la foto de la hoja borrada se va
    db.delete_note_page(e["id"], 1)
    e = db.note_for_day("2026-11-20")
    assert [p["text"] for p in db.note_pages(e)] == ["hoja uno", "hoja tres"]
    assert [(p["id"], p["page"]) for p in e["photos"]] == [(p2, 1)]
    assert p1 not in [p["id"] for p in e["photos"]]


def test_yield_map_layers_by_sector_and_real_count(tmp_path):
    """Mapa de rendimiento: t/ha promedio por sector del plano (por GPS o por el nombre del
    sector) y puntos foto / conteo real; el conteo real pesa por sobre la foto."""
    import json
    from pathlib import Path
    import rendimiento as R
    plan = json.loads((Path(__file__).resolve().parent.parent / "assets" / "maps" / "AM.json")
                      .read_text(encoding="utf-8"))
    g = plan["geo"]
    sec = next(x for x in plan["sectors"] if x["id"] == "E1-S6")
    ring = sec["parts"][0]
    x, y = sum(ring[0::2]) / len(ring[0::2]), sum(ring[1::2]) / len(ring[1::2])
    lat, lon = (y + g["y0"]) / g["ky"], (x + g["x0"]) / g["kx"]
    d = R.YieldDB(str(tmp_path))
    place = {"kind": "predio", "name": "El Amanecer", "code": "AM"}
    a = d.new_set(place, "Equipo de riego 2 · sector 7 · Meeker", "2026-11-10", fruit_g=4, plants_ha=10000)
    b = d.new_set(place, "", "2026-11-10", fruit_g=4, plants_ha=10000)
    d.update_set(b, latitude=lat, longitude=lon, loc_source="gps", kind="real", real_per_plant=50)
    for sid, n in ((a, 20), (b, 30)):
        p = d.add_photo(sid, str(tmp_path / f"{sid}.jpg"), enqueue=False)
        d.set_count(p, "fruto_verde", n)
    sets = d.sets()
    rb = next(s for s in sets if s["id"] == b)
    assert rb["real_t_ha"] == pytest.approx(50 * 4 / 1000 * 10000 / 1000)
    assert rb["photo_error"] == pytest.approx((30 - 50) / 50 * 100)
    lay = R.map_layers(sets, plan)
    assert set(lay["sectors"]) == {"E2-S7", "E1-S6"}
    assert lay["sectors"]["E1-S6"]["t_ha"] == pytest.approx(2.0) and lay["sectors"]["E1-S6"]["real"] == 1
    assert lay["sectors"]["E2-S7"]["t_ha"] == pytest.approx(20 * 4 / 1000 * 10)
    assert {p["kind"] for p in lay["points"]} == {"foto", "real"}
    assert lay["lo"] < lay["hi"]
    lo_c, hi_c = R.yield_color(lay["lo"], lay["lo"], lay["hi"]), R.yield_color(lay["hi"], lay["lo"], lay["hi"])
    assert lo_c[0] > lo_c[1] and hi_c[1] > hi_c[0]          # rojo (menos) y verde (más)


def test_other_crop_workspaces_seed_their_own_varieties(tmp_path):
    """Sincronizar los otros cultivos (botón de la pantalla principal) abre sus bases sin
    cambiar el cultivo activo: cada base recibe las variedades de SU cultivo."""
    import crops
    from workspaces import Workspaces
    assert crops.current().id == "frambuesa"
    wss = Workspaces(str(tmp_path / "arandano"), crop_id="arandano")
    db = wss.open(wss.by_code("NV") or wss.last())
    names = {v["name"] for v in db.list_varieties()} if hasattr(db, "list_varieties") else \
        {r["name"] for r in db.query("SELECT name FROM varieties")}
    blue = {n for n, _c in crops.get("arandano").varieties}
    rasp = {n for n, _c in crops.get("frambuesa").varieties}
    assert not (names & (rasp - blue))
    assert crops.current().id == "frambuesa"


def test_drop_blueberry_defaults_from_raspberry_db(db):
    """Duke/Legacy (variedades iniciales de arándano) que quedaron en una base de frambuesa
    se quitan si no tienen registros; las que tienen datos se conservan."""
    a = db.add_variety("Duke", code="DUK")
    b = db.add_variety("Legacy", code="LEG")
    keep = db.add_variety("Glen Ample", code="GLA")
    w = db.current_week()
    o = db.get_or_create_observation(b, w["id"])
    db.update_observation(o["id"] if isinstance(o, dict) else o, bbch_code=61)
    assert db.drop_foreign_defaults("frambuesa") == ["Duke"]
    ids = {v["id"] for v in db.query("SELECT id FROM varieties")}
    assert a not in ids and b in ids and keep in ids


def test_manual_sync_opens_google_consent_when_needed(tmp_path):
    """Si Google pide aceptar de nuevo el permiso: en lo automático falla con el aviso; al
    tocar «Sincronizar» se abre su ventana (interactiva) y sigue."""
    import drive_backup as dbk
    from drive_backup import DriveBackup, NeedsConsent, interactive_auth

    asked = []

    class Auth:
        account = None

        def get_token(self, interactive):
            asked.append(interactive)
            if not interactive:
                raise NeedsConsent("Conecte su cuenta de Google en Ajustes")
            return "nuevo"
    dbk._SHARED_TOKEN.clear()
    d = Database(str(tmp_path / "d.sqlite3"))
    d.set_setting("drive_enabled", True)
    b = DriveBackup(d, authorizer=Auth(), transport=FakeDrive(), metered=lambda: False)
    with pytest.raises(NeedsConsent):
        b._get_token()
    with interactive_auth(True):
        assert b._get_token() == "nuevo"
    assert asked == [False, False, True]
    assert dbk._INTERACTIVE_OK["on"] is False


def test_report_config_templates_toggle_and_legacy(db):
    import report_config as rc
    db.set_setting("report_plain_pdf", True)
    cfg = rc.load(db)                       # sin configurar: el informe de siempre + casillas antiguas
    assert cfg["sections"] == rc.CLASSIC and cfg["plain"] and cfg["template"] == ""
    full = rc.apply_template(cfg, "completo")
    assert full["sections"] == rc.SECTION_KEYS and full["template"] == "completo"
    off = rc.toggle(full, "photos")         # sin registro fotográfico, sin sus partes
    assert not {"photos", "notes", "ai", "attachments", "gps"} & set(off["sections"])
    assert "photos" in rc.toggle(off, "notes")["sections"]
    saved = rc.save(db, rc.apply_template(cfg, "resumido"))
    assert rc.load(db) == saved and db.get_setting("report_photo_mode") == "both"
    items = rc.save_template(db, "Gerencia", full)
    assert rc.apply_template(saved, "u:0", items)["sections"] == rc.SECTION_KEYS
    assert rc.delete_template(db, "Gerencia") == []
    assert "Resumido" in rc.summary(saved)


def test_weekly_report_all_sections_html_pdf_and_import(db, tmp_path):
    import datetime as _d
    import report_config as rc
    from data_transfer import import_reports
    from rendimiento import YieldDB
    from scout import ScoutDB
    pairs = _fill_week(db, tmp_path)
    weeks = sorted({w["id"] for _v, w in pairs})
    week = db.get_week(weeks[-1])
    start = week["start_date"][:10]
    e = db.note_for_day(start, create=True)
    db.save_note_text(e["id"], "Riego normal; revisar trips.")
    sdb = ScoutDB(str(tmp_path / "scout"))
    sp = sdb.species("plagas")[0]
    sdb.add_record("plagas", sp["id"], place_code="", latitude=-39.547, longitude=-72.46,
                   taken_at=start + "T10:00:00")
    ydb = YieldDB(str(tmp_path / "y"), "frambuesa")
    sid = ydb.new_set({"kind": "predio", "name": "X", "code": ""}, sector="Sector 1", taken_on=start,
                      fruit_g=4, plants_ha=3000)
    ydb.update_set(sid, latitude=-39.548, longitude=-72.461)
    rep = ReportGenerator(db, str(tmp_path / "out"))
    rep.scout_db, rep.yield_db = sdb, ydb
    rep.set_config(rc.apply_template(rc.default(), "completo"))
    html = open(rep.weekly(week["id"]).path, encoding="utf-8").read()
    for title in ("Resumen ejecutivo", "Cambio respecto de la semana anterior", "Registro fotográfico",
                  "Matriz fenológica", "Hitos fenológicos", "Galería paralela", "AeonScout",
                  "Rendimiento estimado", "Cuaderno de campo de la semana", "revisar trips",
                  "Mapa de los muestreos"):
        assert title in html, title
    big = os.path.getsize(rep.weekly(week["id"], "pdf").path)
    rep.set_config(rc.apply_template(rc.default(), "resumido"))      # sin fotos ni notas visibles
    html2 = open(rep.weekly(week["id"]).path, encoding="utf-8").read()
    assert "Registro fotográfico" not in html2 and "Resumen ejecutivo" in html2
    slim = rep.weekly(week["id"], "pdf").path
    assert os.path.getsize(slim) < big
    fresh = Database(str(tmp_path / "nuevo.sqlite3"))
    res = import_reports(fresh, [slim])          # los datos incrustados siguen completos
    assert res.bbch >= 1, res.summary()
    fresh.close()
    del _d


def test_weekly_zip_all_weeks(db, tmp_path):
    import zipfile
    pairs = _fill_week(db, tmp_path)
    rep = ReportGenerator(db, str(tmp_path / "out"))
    seen = []
    res = rep.weekly_zip(2026, progress=lambda i, n, w: seen.append((i, n)))
    names = zipfile.ZipFile(res.path).namelist()
    n = len({w["id"] for _v, w in pairs})
    assert len(names) == n and all(x.endswith(".pdf") for x in names) and seen[-1] == (n - 1, n)


def test_report_without_generated_date(db, tmp_path):
    import re
    import zlib
    import report_config as rc
    pairs = _fill_week(db, tmp_path)
    week = pairs[-1][1]
    rep = ReportGenerator(db, str(tmp_path / "out"))
    cfg = rc.toggle(rc.apply_template(rc.default(), "completo"), "summary")
    assert "no_date" in cfg and not cfg["no_date"]
    rep.set_config(dict(cfg, no_date=True))
    assert "sin fecha" in rc.summary(rep.config)
    html = open(rep.weekly(week["id"]).path, encoding="utf-8").read()
    assert "Generado" not in html
    raw = open(rep.weekly(week["id"], "pdf").path, "rb").read()
    text = b"".join(zlib.decompressobj().decompress(m) for m in re.findall(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.S)
                    if m[:1] == b"x")
    assert b"enerado" not in text and b"/CreationDate" not in raw
    rep.set_config(cfg)                                    # con fecha (lo de siempre)
    raw = open(rep.weekly(week["id"], "pdf").path, "rb").read()
    assert b"/CreationDate" in raw
    assert "Generado" in open(rep.matrix(2026).path, encoding="utf-8").read()


def test_report_templates_belong_to_the_account_and_travel_by_drive(tmp_path, monkeypatch):
    """Plantillas guardadas: de la cuenta (todos los ensayos y cultivos), por Drive a otro equipo."""
    import json
    import platform_utils
    import report_config as rc
    fake = FakeDrive()

    def on(device):            # cada equipo con su propio archivo global
        monkeypatch.setenv("AEONCROP_DATA", str(tmp_path / f"g-{device}"))
        platform_utils.reset_global_cache()

    on("cel")
    cel, cws, copen, _ = _device(tmp_path, "cel", fake)
    am, nv = copen(cws.by_code("AM")), copen(cws.by_code("NV"))
    full = rc.apply_template(rc.default(am), "completo")
    rc.save_template(am, "Gerencia", dict(full, plain=True))
    assert [t["name"] for t in rc.saved_templates(nv)] == ["Gerencia"]        # en otro ensayo también
    assert rc.apply_template(rc.default(nv), "u:Gerencia", rc.saved_templates(nv))["plain"]
    cel.sync_report_templates()
    top = next(k for k, f in fake.files.items() if f["name"] == "AeonCrop")
    files = [f for f in fake.files.values() if f["name"] == rc.DRIVE_FILE]
    assert len(files) == 1 and top in files[0]["parents"]
    assert json.loads(files[0]["data"])["templates"][0]["name"] == "Gerencia"

    on("pc")
    pc, pws, popen, _ = _device(tmp_path, "pc", fake)
    assert rc.saved_templates() == []
    pc.run()                                                    # al sincronizar llega
    assert [t["name"] for t in rc.saved_templates()] == ["Gerencia"]
    rc.delete_template(None, "Gerencia")
    rc.save_template(None, "Cliente", rc.default())
    pc.sync_report_templates()

    on("cel")
    cel.sync_report_templates()                                 # el borrado y la nueva vuelven
    assert [t["name"] for t in rc.saved_templates()] == ["Cliente"]
    assert len([f for f in fake.files.values() if f["name"] == rc.DRIVE_FILE]) == 1


def test_report_templates_from_an_ensayo_move_to_the_account(db):
    import report_config as rc
    db.set_setting(rc.TEMPLATES_KEY, [{"name": "Antigua", "sections": ["summary"], "plain": True}])
    assert [t["name"] for t in rc.saved_templates(db)] == ["Antigua"]
    assert db.get_setting(rc.TEMPLATES_KEY) == []
    assert rc.summary(rc.apply_template(rc.default(db), "u:Antigua", rc.saved_templates())).startswith("Antigua")


def test_report_templates_saved_before_login_go_to_the_account():
    import platform_utils
    import report_config as rc
    rc.save_template(None, "Antes", rc.default())
    platform_utils.global_set("drive_account", "Persona@Ejemplo.cl")
    assert [t["name"] for t in rc.saved_templates()] == ["Antes"]
    assert platform_utils.global_get("report_templates@persona@ejemplo.cl")[0]["name"] == "Antes"
    assert platform_utils.global_get("report_templates@") == []


def test_unified_points_only_in_some_treatments(tmp_path):
    """Número de cañas: 3 plantas con fenología en el tratamiento de más cañas y 3 en el de
    menos; el intermedio sin fenología (0 puntos). Las 3 × R parcelas siguen para medir."""
    from reporter import ReportGenerator
    from workspaces import Workspaces
    wss = Workspaces(str(tmp_path / "data"))
    db = wss.open(wss.create("id", "tratamientos", "Número de cañas", "NC"))
    db.setup_trial(3, 4)
    db.set_unified_pheno(True, "treatment", ["Planta 1", "Planta 2", "Planta 3"], {1: 3, 2: 0, 3: 3})
    units = db.pheno_units()
    assert [u["name"] for u in units] == ["T1 · Planta 1", "T1 · Planta 2", "T1 · Planta 3",
                                          "T3 · Planta 1", "T3 · Planta 2", "T3 · Planta 3"]
    assert db.unit_counts() == {1: 3, 2: 0, 3: 3} and len(db.list_varieties()) == 12
    w = db.current_week(dt.date(2026, 10, 5))
    for u in units:
        o = db.get_or_create_observation(u["id"], w["id"])
        db.update_observation(o["id"], bbch_code=61 if u["treatment"] == 1 else 55, bbch_label="x")
    html = open(ReportGenerator(db, str(tmp_path / "out")).treatments(2026).path, encoding="utf-8").read()
    assert "T1: 3, T2: 0, T3: 3" in html
    heat = html.split("Estado BBCH medio por tratamiento")[1].split("</table>")[0]
    assert "T1" in heat and "T3" in heat and ">T2<" not in heat          # T2 sin fenología: fuera
    # Sin nombres y con distinto n.º por tratamiento: «Punto n»; los que sobran se archivan.
    db.set_unified_pheno(True, "treatment", [""], {1: 2, 2: 1, 3: 0})
    assert [u["name"] for u in db.pheno_units()] == ["T1 · Punto 1", "T1 · Punto 2", "T2 · Punto 1"]
    assert len(db.pheno_units(include_archived=True)) == 7


def test_rename_one_pheno_point_keeps_its_name(tmp_path):
    from workspaces import Workspaces
    wss = Workspaces(str(tmp_path / "data"))
    db = wss.open(wss.create("id", "tratamientos", "Número de cañas", "NC"))
    db.setup_trial(3, 4)
    db.set_unified_pheno(True, "treatment", ["Planta 1", "Planta 2", "Planta 3"], {1: 3, 2: 0, 3: 3})
    p = next(u for u in db.pheno_units() if u["name"] == "T3 · Planta 2")
    w = db.current_week(dt.date(2026, 10, 5))
    o = db.get_or_create_observation(p["id"], w["id"])
    db.update_observation(o["id"], bbch_code=61, bbch_label="x")
    assert db.rename_pheno_unit(p["id"], "  T3 ·  Planta junto al poste ")["name"] == "T3 · Planta junto al poste"
    db.set_unified_pheno(True, "treatment", ["Planta 1", "Planta 2", "Planta 3"], {1: 3, 2: 1, 3: 3})
    names = [u["name"] for u in db.pheno_units()]
    assert "T3 · Planta junto al poste" in names and "T2 · Planta 1" in names       # sigue al reconfigurar
    assert db.get_observation(p["id"], w["id"])["bbch_code"] == 61                   # mismo punto, mismo registro
    import pytest
    with pytest.raises(ValueError):
        db.rename_pheno_unit(p["id"], "T1 · Planta 1")                               # nombre ya usado
    with pytest.raises(ValueError):
        db.rename_pheno_unit(db.list_varieties()[0]["id"], "x")                      # una parcela: no
    assert db.rename_pheno_unit(p["id"], "")["name"] == "T3 · Planta 2"                # vacío: automático
    assert db.unit_labels() == {}


def test_perf_times_and_counters(db):
    import perf
    perf.reset()
    with perf.timed("prueba.bloque", lambda: "extra"):
        sum(range(200000))

    @perf.timed("prueba.funcion")
    def f(x):
        return x * 2
    assert f(21) == 42
    before = perf.counts()
    db.query("SELECT 1")
    db.set_setting("x", 1)
    d = perf.since(before)
    assert d["sql.consultas"] >= 1 and d["sql.escrituras"] >= 1
    text = perf.full_text()
    assert "prueba.bloque" in text and "prueba.funcion" in text and "sql.consultas" in text
    perf.flush()
    perf.reset()
    assert "prueba.bloque" in perf.full_text()          # lo último queda en el archivo


def test_sync_does_not_download_unchanged_lists_again(tmp_path):
    """La lista de ensayos de otro equipo y las plantillas de informes: se bajan solo si
    cambiaron en Drive (antes, en cada sincronización)."""
    import report_config as rc
    fake = FakeDrive()
    cel, cws, copen, _ = _device(tmp_path, "cel", fake)
    pc, pws, popen, _ = _device(tmp_path, "pc", fake)
    cws.create("predio", "predio", "San José", "SJ")
    cel.run()
    pc.run()
    assert pws.by_code("SJ") is not None
    fake.downloads = []
    pc.run()
    assert not [n for n in fake.downloads if n.startswith("ensayos-") or n == rc.DRIVE_FILE]
    cws.create("predio", "predio", "Los Robles", "LR")       # cambia la lista del celular
    cel.run()
    fake.downloads = []
    pc.run()
    assert pws.by_code("LR") is not None
    assert [n for n in fake.downloads if n.startswith("ensayos-")] == ["ensayos-" + __import__("sync").device_id(cws.shared) + ".json"]


def test_database_batch_commits_once_and_rolls_back_on_error(db):
    import pytest
    with db.batch():
        db.set_setting("lote_a", 1)
        db.set_setting("lote_b", 2)
    assert db.get_setting("lote_a") == 1 and db.get_setting("lote_b") == 2
    with pytest.raises(RuntimeError):
        with db.batch():
            db.set_setting("lote_c", 3)
            raise RuntimeError("falla a medias")
    assert db.get_setting("lote_c") is None                 # el lote completo se deshizo
    db.set_setting("lote_d", 4)                             # fuera del lote: se guarda al tiro
    assert db.get_setting("lote_d") == 4


def test_week_overview_same_as_one_by_one_with_few_queries(db, tmp_path):
    import perf
    pairs = _fill_week(db, tmp_path)
    week_id = pairs[-1][1]["id"]
    expected = []
    for v in db.pheno_units():
        obs = db.get_observation(v["id"], week_id)
        expected.append({"variety": v, "observation": obs, "photos": db.get_photos(obs["id"]) if obs else {}})
    before = perf.counts().get("sql.consultas", 0)
    got = db.week_overview(week_id)
    assert got == expected
    assert perf.counts()["sql.consultas"] - before <= 5          # antes: 2 por variedad (+1: parcelas elegidas)


def test_report_photos_reused_from_cache(db, tmp_path):
    import perf
    import photo_cache
    from PIL import Image
    pairs = _fill_week(db, tmp_path)
    week = pairs[-1][1]
    rep = ReportGenerator(db, str(tmp_path / "out"))
    first = rep.weekly(week["id"], "pdf")
    c0 = perf.counts()
    second = rep.weekly(week["id"], "pdf")
    d = perf.since(c0)
    assert d.get("informes.fotos desde caché", 0) > 0 and not d.get("informes.fotos reducidas")
    assert open(first.path, "rb").read().count(b"/DCTDecode") == open(second.path, "rb").read().count(b"/DCTDecode")
    # Foto cambiada (otra fecha/tamaño): se vuelve a reducir.
    p = db.query("SELECT p.path FROM photos p JOIN observations o ON o.id = p.observation_id "
                 "WHERE o.week_id=?", (week["id"],))[0]["path"]
    Image.new("RGB", (900, 700), "red").save(p, "JPEG")
    os.utime(p, (1, 1))
    c0 = perf.counts()
    rep.weekly(week["id"], "pdf")
    assert perf.since(c0).get("informes.fotos reducidas", 0) >= 1
    # Tope: al pasarlo se borran las más viejas.
    photo_cache.MAX_BYTES, old = 1, photo_cache.MAX_BYTES
    try:
        photo_cache._pruned = False
        photo_cache._maybe_prune()
        assert sum(len(f) for _r, _d, f in os.walk(photo_cache._dir)) == 0
    finally:
        photo_cache.MAX_BYTES = old


def test_sheet_first_column_treatment_labels_and_export(db):
    from measures_export import measure_rows
    db.setup_trial(2, 2)
    db.execute("UPDATE treatments SET name='34,5 kg/ha' WHERE num=1")
    assert db.sheet_first() == {"title": "Tratamiento", "show": "desc"}
    names = db.treatment_names()
    t1r1 = next(v for v in db.list_varieties() if v["name"] == "T1R1")
    t2r1 = next(v for v in db.list_varieties() if v["name"] == "T2R1")
    assert db.sheet_label(t1r1, names) == "34,5 kg/ha"
    assert db.sheet_label(t2r1, names) == "T2R1"                      # sin descripción: el código
    db.set_sheet_first(title="Parcela", show="both")
    assert db.sheet_label(t1r1, names, two_lines=True) == "34,5 kg/ha\nT1R1"
    assert db.sheet_label(None) == "General"
    db.ensure_weeks(2026, 1)
    w = db.list_weeks(2026)[0]
    mid = db.add_measure("Largo", "table")
    db.add_measure_column(mid, "Arriba 1")
    db.add_entry(mid, w["id"], t1r1["id"], data={"Arriba 1": "12"})
    rows = measure_rows(db, db.get_measure(mid))
    assert rows[0][3] == "Parcela" and rows[1][3] == "34,5 kg/ha (T1R1)" and "12" in rows[1]


def test_crashguard_quiet_logs_once_and_shows_in_full_text(tmp_path, monkeypatch):
    import crashguard
    monkeypatch.setattr(crashguard, "_quiet_path", lambda: str(tmp_path / "avisos.log"))
    monkeypatch.setattr(crashguard, "_quiet_seen", set())
    for _ in range(3):
        try:
            raise KeyError("x")
        except KeyError as exc:
            crashguard.quiet(exc, "prueba")
    assert len(crashguard.quiet_entries()) == 1 and "prueba · KeyError" in crashguard.quiet_entries()[0]
    assert "=== Avisos" in crashguard.full_text()


def test_merge_backup_from_another_phone_keeps_mine_and_adds_hers(tmp_path):
    import datetime as dt
    from data_transfer import full_backup, merge_backup
    from workspaces import Workspaces
    # Teléfono de Coni: ensayo AUF (también lo tengo yo) y uno que yo no tengo (PO).
    coni = Workspaces(str(tmp_path / "coni"))
    auf = coni.create("id", "tratamientos", "Aplicación de Urea Foliar", "AUF")
    cdb = coni.open(auf)
    cdb.setup_trial(2, 2)
    week = cdb.current_week(dt.date(2026, 11, 10))
    v1 = next(v for v in cdb.list_varieties() if v["name"] == "T1R1")
    v2 = next(v for v in cdb.list_varieties() if v["name"] == "T2R1")
    o1 = cdb.get_or_create_observation(v1["id"], week["id"])
    cdb.update_observation(o1["id"], bbch_code=61, notes="de Coni (más vieja)")
    cdb.execute("UPDATE observations SET updated_at='2026-11-10T09:00:00' WHERE id=?", (o1["id"],))
    o2 = cdb.get_or_create_observation(v2["id"], week["id"])
    cdb.update_observation(o2["id"], bbch_code=65, notes="solo Coni")
    photo = synthetic_photo(65, "detail", str(tmp_path / "coni_foto.jpg"), 1)
    cdb.add_photo(o2["id"], "detail", photo)
    po = coni.create("id", "variedades", "Poda", "PO")
    pdb = coni.open(po)
    pdb.add_variety("Meeker")
    zpath = full_backup(cdb, dest_dir=str(tmp_path), workspaces=coni)

    # Mi teléfono: también AUF, con T1R1 registrada DESPUÉS que Coni.
    mine = Workspaces(str(tmp_path / "mio"))
    myws = mine.create("id", "tratamientos", "Urea Foliar", "AUF")
    mdb = mine.open(myws)
    mdb.setup_trial(2, 2)
    mweek = mdb.current_week(dt.date(2026, 11, 10))
    m1 = next(v for v in mdb.list_varieties() if v["name"] == "T1R1")
    mo1 = mdb.get_or_create_observation(m1["id"], mweek["id"])
    mdb.update_observation(mo1["id"], bbch_code=67, notes="mía (más nueva)")
    mdb.execute("UPDATE observations SET updated_at='2026-11-11T09:00:00' WHERE id=?", (mo1["id"],))
    mdb.close()

    res = merge_backup(zpath, mine, mine.open, str(tmp_path / "mio"))
    assert res.created == ["PO"] and "AUF" in res.merged and res.photos == 1 and res.kept >= 1
    mdb = mine.open(mine.by_code("AUF"))
    obs = {o["variety_id"]: o for o in mdb.query("SELECT * FROM observations")}
    names = {v["id"]: v["name"] for v in mdb.list_varieties()}
    by_name = {names[k]: o for k, o in obs.items()}
    assert by_name["T1R1"]["notes"] == "mía (más nueva)" and by_name["T1R1"]["bbch_code"] == 67
    assert by_name["T2R1"]["notes"] == "solo Coni"
    assert len([v for v in mdb.list_varieties() if v["name"] == "T1R1"]) == 1     # sin duplicados
    p = mdb.query_one("SELECT path FROM photos")["path"]
    assert os.path.exists(p) and "combinadas" in p
    assert mdb.query_one("SELECT COUNT(*) AS n FROM sync_dirty")["n"] > 0         # viaja a mis otros equipos
    assert [v["name"] for v in mine.open(mine.by_code("PO")).list_varieties()] == ["Meeker"]
    # Repetir con el mismo respaldo no duplica nada.
    again = merge_backup(zpath, mine, mine.open, str(tmp_path / "mio"))
    assert again.created == [] and again.photos == 0
    assert mdb.query_one("SELECT COUNT(*) AS n FROM observations")["n"] == 2


class SharedFakeDrive(FakeDrive):
    """FakeDrive con dueños: cada cuenta ve lo suyo y lo que está dentro de carpetas que le
    compartieron (permisos, propiedades, «sharedWithMe»)."""

    def as_user(self, email):
        def transport(method, url, headers, body):
            return self.call(email, method, url, headers, body)
        return transport

    def _visible(self, fid, user):
        f = self.files.get(fid)
        while f is not None:
            if f.get("owner", user) == user or user in f.get("shared", ()):
                return True
            f = self.files.get(f["parents"][0]) if f["parents"] else None
        return False

    def call(self, user, method, url, headers, body):
        import json
        import re
        import urllib.parse
        path = urllib.parse.urlsplit(url).path
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        if path.endswith("/about"):
            return 200, json.dumps({"user": {"emailAddress": user}}).encode()
        if "/permissions" in path:
            fid = path.split("/files/")[1].split("/")[0]
            f = self.files[fid]
            if method == "POST":
                b = json.loads(body)
                f.setdefault("shared", set()).add(b["emailAddress"])
                if b.get("pendingOwner"):
                    assert f.get("owner") == user, "solo el dueño ofrece la propiedad"
                    f["pending"] = b["emailAddress"]
                return 200, b'{"id": "p1"}'
            if method == "PATCH":
                pid = path.rsplit("/", 1)[1]
                b = json.loads(body)
                if b.get("role") == "owner":
                    assert q.get("transferOwnership") == ["true"] and f.get("pending") == user == pid
                    f["shared"].add(f["owner"])
                    f["owner"], f["pending"] = user, None
                elif b.get("pendingOwner"):
                    f["pending"] = pid
                return 200, b'{"id": "p1"}'
            perms = [{"id": e, "emailAddress": e, "role": "writer", "type": "user",
                      "pendingOwner": f.get("pending") == e}
                     for e in sorted(f.get("shared", ())) if e != f.get("owner")]
            return 200, json.dumps({"permissions": perms}).encode()
        if method == "GET" and "q" not in q and "alt=media" not in url:
            fid = path.split("/files/")[1]
            return 200, json.dumps({"id": fid, "owners": [{"emailAddress": self.files[fid].get("owner")}]}).encode()
        if method == "PATCH" and "uploadType" not in url and b"properties" in (body or b""):
            fid = path.split("/files/")[1]
            self.files[fid]["props"] = json.loads(body)["properties"]
            return 200, json.dumps({"id": fid}).encode()
        if method == "GET" and "q" in q:
            query = q["q"][0]
            m = re.search(r"'([^']+@[^']+)' in owners", query)
            if m:
                hits = [{"id": k} for k, f in self.files.items()
                        if f.get("owner") == m.group(1) and not f["folder"] and self._visible(k, user)]
                return 200, json.dumps({"files": hits}).encode()
            if "sharedWithMe" in query:
                hits = [{"id": k, "name": f["name"], "properties": f.get("props", {}),
                         "owners": [{"emailAddress": f.get("owner")}]}
                        for k, f in self.files.items()
                        if f.get("props", {}).get("aeoncrop_shared") == "1" and user in f.get("shared", ())]
                return 200, json.dumps({"files": hits}).encode()
            status, data = FakeDrive.__call__(self, method, url, headers, body)
            res = json.loads(data)
            res["files"] = [h for h in res["files"] if self._visible(h["id"], user)
                            and ("'me' in owners" not in query or self.files[h["id"]].get("owner") == user)]
            return status, json.dumps(res).encode()
        before = set(self.files)
        status, data = FakeDrive.__call__(self, method, url, headers, body)
        for fid in set(self.files) - before:
            self.files[fid]["owner"] = user
        return status, data


def _account(tmp_path, name, fake, email):
    sync_, ws, open_db, data = _device(tmp_path, name, fake.as_user(email))
    return sync_, ws, open_db, data


def test_shared_workspace_between_two_accounts(tmp_path):
    import sharing
    from drive_backup import DriveBackup
    fake = SharedFakeDrive()
    yo, yws, yopen, ydir = _account(tmp_path, "yo", fake, "juaquin@x.cl")
    coni, cws, copen, cdir = _account(tmp_path, "coni", fake, "coni@x.cl")
    # Yo: ensayo AUF con un registro, y lo comparto con Coni.
    auf = yws.create("id", "tratamientos", "Urea Foliar", "AUF")
    ydb = yopen(auf)
    ydb.setup_trial(2, 1)
    w = ydb.week_for_date(dt.date(2026, 11, 10))
    t1 = next(v for v in ydb.list_varieties() if v["name"] == "T1R1")
    ydb.update_observation(ydb.get_or_create_observation(t1["id"], w["id"])["id"], bbch_code=61, notes="mía")
    yo.run()                                         # historia previa en mi carpeta personal
    mine = DriveBackup(ydb, authorizer=yo.drive.authorizer, transport=yo.drive.transport,
                       metered=lambda: False)
    with pytest.raises(ValueError):
        sharing.share(mine, "no-es-correo")
    sharing.share(mine, "coni@x.cl")
    yo.run()                                         # sube la historia completa a la carpeta común
    # Coni (otra cuenta) no ve mi Drive personal, pero sí la invitación.
    cdrive = coni.drive
    invs = sharing.invitations(cdrive)
    assert [(i["code"], i["name"]) for i in invs] == [("AUF", "Urea Foliar")]
    sharing.join(cdrive, cws, copen, invs[0])
    coni.run()
    cdb = copen(cws.by_code("AUF"))
    ct1 = next(v for v in cdb.list_varieties() if v["name"] == "T1R1")
    cw = cdb.query_one("SELECT * FROM sampling_weeks WHERE start_date=?", (w["start_date"],))
    assert cdb.get_observation(ct1["id"], cw["id"])["notes"] == "mía"
    # Coni registra T2R1: me llega a mí.
    t2 = next(v for v in cdb.list_varieties() if v["name"] == "T2R1")
    cdb.update_observation(cdb.get_or_create_observation(t2["id"], cw["id"])["id"], bbch_code=65, notes="de Coni")
    coni.run()
    yo.run()
    yt2 = next(v for v in ydb.list_varieties() if v["name"] == "T2R1")
    assert ydb.get_observation(yt2["id"], w["id"])["notes"] == "de Coni"
    assert len([v for v in ydb.list_varieties() if v["name"] == "T2R1"]) == 1
    assert sharing.joined_folders(cws, copen) == {ydb.get_setting("share_folder"): "AUF"}
    assert [m["email"] for m in sharing.members(mine, ydb.get_setting("share_folder"))] == ["coni@x.cl"]


def test_shared_workspace_photos_go_to_common_folder(tmp_path):
    import sharing
    from drive_backup import DriveBackup
    fake = SharedFakeDrive()
    yo, yws, yopen, ydir = _account(tmp_path, "yo", fake, "juaquin@x.cl")
    coni, cws, copen, cdir = _account(tmp_path, "coni", fake, "coni@x.cl")
    for ws_ in (yws, cws):
        ws_.shared.set_setting("drive_enabled", True)
    ydb = yopen(yws.create("id", "tratamientos", "Urea Foliar", "AUF"))
    ydb.setup_trial(1, 1)
    sharing.share(DriveBackup(ydb, authorizer=yo.drive.authorizer, transport=yo.drive.transport,
                              metered=lambda: False), "coni@x.cl")
    folder = ydb.get_setting("share_folder")
    yo.run()
    sharing.join(coni.drive, cws, copen, sharing.invitations(coni.drive)[0])
    coni.run()
    cdb = copen(cws.by_code("AUF"))
    v = next(x for x in cdb.list_varieties() if x["name"] == "T1R1")
    w = cdb.week_for_date(dt.date(2026, 11, 10))
    oid = cdb.get_or_create_observation(v["id"], w["id"])["id"]
    photo = os.path.join(cdir, "photos", "T2026", "S10", "20261110-AUF-T1R1D.jpg")
    os.makedirs(os.path.dirname(photo))
    open(photo, "wb").write(b"FOTO DE CONI")
    pid = cdb.add_photo(oid, "detail", photo)
    DriveBackup(cdb, authorizer=coni.drive.authorizer, transport=coni.drive.transport,
                metered=lambda: False).enqueue(pid, photo, flush=False)
    coni.run()
    def inside(f):
        while f["parents"]:
            if f["parents"][0] == folder:
                return True
            f = fake.files[f["parents"][0]]
        return False
    up = [k for k, f in fake.files.items() if f["name"] == "20261110-AUF-T1R1D.jpg"]
    common = [k for k in up if inside(fake.files[k])]
    assert len(up) == 2 and len(common) == 1                 # en la carpeta común + copia de Coni
    r = yo.run()
    local = os.path.join(ydir, "photos", "T2026", "S10", "20261110-AUF-T1R1D.jpg")
    assert r["downloaded"] == 1 and open(local, "rb").read() == b"FOTO DE CONI"


def test_shared_workspace_photos_end_up_owned_by_the_owner_with_copy(tmp_path):
    """Opción «todo a mi nombre»: la foto que Coni sube al ensayo que yo le compartí pasa a ser
    mía (mi Drive) y ella guarda además una copia en su propio Drive."""
    import sharing
    from drive_backup import DriveBackup
    fake = SharedFakeDrive()
    yo, yws, yopen, ydir = _account(tmp_path, "yo", fake, "juaquin@x.cl")
    coni, cws, copen, cdir = _account(tmp_path, "coni", fake, "coni@x.cl")
    for ws_ in (yws, cws):
        ws_.shared.set_setting("drive_enabled", True)
    ydb = yopen(yws.create("predio", "predio", "El Amanecer 2", "EA"))
    sharing.share(DriveBackup(ydb, authorizer=yo.drive.authorizer, transport=yo.drive.transport,
                              metered=lambda: False), "coni@x.cl")
    assert ydb.get_setting("share_owner") == "juaquin@x.cl"
    yo.run()
    sharing.join(coni.drive, cws, copen, sharing.invitations(coni.drive)[0])
    coni.run()
    cdb = copen(cws.by_code("EA"))
    assert cdb.get_setting("share_owner") == "juaquin@x.cl"
    v = cdb.list_varieties()[0] if cdb.list_varieties() else cdb.query_one("SELECT * FROM varieties")
    if v is None:
        cdb.add_variety("Meeker 2019")
        v = cdb.list_varieties()[0]
    w = cdb.week_for_date(dt.date(2026, 11, 10))
    oid = cdb.get_or_create_observation(v["id"], w["id"])["id"]
    photo = os.path.join(cdir, "photos", "T2026", "S10", "20261110-EA-C.jpg")
    os.makedirs(os.path.dirname(photo))
    open(photo, "wb").write(b"FOTO")
    pid = cdb.add_photo(oid, "canopy", photo)
    cback = DriveBackup(cdb, authorizer=coni.drive.authorizer, transport=coni.drive.transport,
                        metered=lambda: False)
    cback.enqueue(pid, photo, flush=False)
    cback.flush()
    ups = {k: f for k, f in fake.files.items() if f["name"] == "20261110-EA-C.jpg"}
    assert len(ups) == 2                                     # la de la carpeta común + su copia
    folder = ydb.get_setting("share_folder")

    def inside(f):
        while f["parents"]:
            if f["parents"][0] == folder:
                return True
            f = fake.files[f["parents"][0]]
        return False
    common = [k for k, f in ups.items() if inside(f)]
    copy = [k for k, f in ups.items() if not inside(f)]
    assert len(common) == 1 and len(copy) == 1
    assert fake.files[common[0]]["pending"] == "juaquin@x.cl" and fake.files[copy[0]]["owner"] == "coni@x.cl"
    yo.run()                                                 # mi app acepta: queda a mi nombre
    assert fake.files[common[0]]["owner"] == "juaquin@x.cl"
    assert fake.files[copy[0]]["owner"] == "coni@x.cl"       # su copia sigue siendo de ella


def test_no_undefined_names_in_app_code():
    """Un nombre sin importar (p. ej. form_dialog tras dividir pantallas) solo falla al tocar el
    botón en el teléfono: aquí se detecta antes."""
    import glob
    pyflakes = pytest.importorskip("pyflakes.api")
    from pyflakes import reporter as rep
    import io
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    bad = []
    for path in glob.glob(os.path.join(root, "*.py")) + glob.glob(os.path.join(root, "ui", "*.py")):
        if os.path.basename(path) == "screens.py":
            continue                       # solo reúne los módulos con «import *»
        out = io.StringIO()
        pyflakes.checkPath(path, rep.Reporter(out, out))
        bad += [ln for ln in out.getvalue().splitlines() if "undefined name" in ln]
    assert not bad, "\n".join(bad)


def test_local_imports_exist():
    """«from modulo_de_la_app import nombre» (también dentro de funciones) debe existir en ese
    módulo: si no, solo falla al tocar el botón en el teléfono (p. ej. global_set en la versión
    estable). Se revisa el código sin ejecutarlo."""
    import ast
    import glob
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    files = glob.glob(os.path.join(root, "*.py")) + glob.glob(os.path.join(root, "ui", "*.py"))
    defined, stars = {}, {}
    for path in files:
        rel = os.path.relpath(path, root)[:-3].replace(os.sep, ".")
        tree = ast.parse(open(path, encoding="utf-8").read())
        names, star = set(), []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                for t in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                    names |= {n.id for n in ast.walk(t) if isinstance(n, ast.Name)}
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names |= {(a.asname or a.name).split(".")[0] for a in node.names}
                if isinstance(node, ast.ImportFrom) and any(a.name == "*" for a in node.names):
                    star.append(node.module)
            elif isinstance(node, (ast.If, ast.Try)):
                for sub in ast.walk(node):
                    if isinstance(sub, (ast.FunctionDef, ast.ClassDef)):
                        names.add(sub.name)
                    elif isinstance(sub, ast.Assign):
                        names |= {n.id for t in sub.targets for n in ast.walk(t) if isinstance(n, ast.Name)}
                    elif isinstance(sub, (ast.Import, ast.ImportFrom)):
                        names |= {(a.asname or a.name).split(".")[0] for a in sub.names}
        defined[rel], stars[rel] = names, star
    bad = []
    for path in files:
        tree = ast.parse(open(path, encoding="utf-8").read())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and not node.level and node.module in defined:
                if stars[node.module]:
                    continue                        # reúne otros módulos con «import *»
                for a in node.names:
                    sub = f"{node.module}.{a.name}"
                    if a.name != "*" and a.name not in defined[node.module] and sub not in defined:
                        bad.append(f"{os.path.relpath(path, root)}:{node.lineno} {node.module}.{a.name}")
    assert not bad, "\n".join(bad)


def test_drive_sync_ignores_bundles_of_other_workspace(tmp_path):
    """Un paquete del predio (AM) que quedó en la carpeta de Nuevas variedades (NV) no mezcla
    las variedades del predio con las del ensayo."""
    fake = FakeDrive()
    cel, cws, copen, cdir = _device(tmp_path, "cel", fake)
    pc, pws, popen, pdir = _device(tmp_path, "pc", fake)
    am = copen(cws.by_code("AM"))
    am.add_variety("Glen Lyon")
    cel.run()
    folder_of = {f["name"]: k for k, f in fake.files.items() if f["folder"]}
    am_bundles = [f for f in fake.files.values() if not f["folder"] and folder_of["AM"] in f["parents"]
                  and f["name"].endswith(".json")]
    assert am_bundles
    for i, f in enumerate(am_bundles):            # copia mal puesta en la carpeta de NV
        fake.files[f"bad{i}"] = {**f, "name": f"20990101000000000{i}-otro.json", "parents": [folder_of["NV"]]}
    pc.run()
    nv = popen(pws.by_code("NV"))
    assert all(v["name"] != "Glen Lyon" for v in nv.list_varieties())
    pam = popen(pws.by_code("AM"))
    assert any(v["name"] == "Glen Lyon" for v in pam.list_varieties())   # en el predio sí llega


def test_pheno_pick_some_parcels(tmp_path):
    """Fenología solo en algunas parcelas (y plantas): las demás quedan para mediciones."""
    from workspaces import Workspaces
    wss = Workspaces(str(tmp_path / "data"))
    db = wss.open(wss.create("id", "tratamientos", "Cañas", "CP"))
    db.setup_trial(3, 4)
    vs = db.list_varieties()
    assert len(db.pheno_units()) == 12 and db.pheno_pick() == {}
    pick = {v["uid"]: ("3, 7" if v["treatment"] == 1 else "") for v in vs if v["rep"] in (1, 2) and v["treatment"] != 2}
    db.set_pheno_pick(pick)
    units = db.pheno_units()
    assert len(units) == 4 and {(u["treatment"], u["rep"]) for u in units} == {(1, 1), (1, 2), (3, 1), (3, 2)}
    assert db.pick_plants(units[0]) == "3, 7"
    w = db.current_week(dt.date(2026, 10, 5))
    assert len(db.week_overview(w["id"])) == 4
    assert len(db.list_varieties()) == 12                     # mediciones: todas
    db.set_unified_pheno(True)                                # la unificada manda
    assert db.pheno_pick() == {} and len(db.pheno_units()) == 1
    db.set_unified_pheno(False)
    assert len(db.pheno_units()) == 4
    db.set_pheno_pick({})
    assert len(db.pheno_units()) == 12


def test_crashguard_background_kill_is_not_open_crash():
    """Pasó a segundo plano, la sincronización anotó otro paso y Android la cerró: no es un
    cierre al abrir (antes salía «La app se cerró al abrirla» seguido)."""
    import crashguard as cg
    assert cg._ended_ok(["abre", "inicio", "sincroniza", "en segundo plano", "sincroniza"])
    assert cg._ended_ok(["abre", "inicio", cg.DONE, "sincroniza"])
    assert not cg._ended_ok(["abre", "inicio", "sincroniza"])
    assert not cg._ended_ok(["abre", "en segundo plano", "vuelve", "sincroniza"])


def test_measure_options_follow_columns(tmp_path):
    """Listas desplegables propias: por columna y para la descripción de las fotos;
    siguen a la columna al renombrarla y se van al eliminarla."""
    from database import Database
    db = Database(str(tmp_path / "o.db"))
    mid = db.add_measure("Laterales", "table", ["Ubicación", "Flores"])
    assert db.set_measure_options(mid, "Ubicación", "Arriba 1, Arriba 2\nAbajo 1, Arriba 1") == \
        ["Arriba 1", "Arriba 2", "Abajo 1"]
    db.rename_measure_column(mid, "Ubicación", "Posición")
    assert db.get_measure(mid)["options"] == {"Posición": ["Arriba 1", "Arriba 2", "Abajo 1"]}
    db.add_measure_column(mid, "Otra")
    db.delete_measure_column(mid, "Posición")
    assert db.get_measure(mid)["options"] == {}
    img = db.add_measure("Fotos laterales", "images")
    db.set_measure_options(img, "", ["Arriba 1", "Abajo 1"])
    assert db.get_measure(img)["options"][""] == ["Arriba 1", "Abajo 1"]
    db.set_measure_options(img, "", "")
    assert db.get_measure(img)["options"] == {}
