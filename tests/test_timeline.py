"""Línea de tiempo: estados, días grado, temperaturas y fotos de cada semana por variedad."""
import datetime as dt

import timeline as TL
from database import Database


def test_timeline_frames(tmp_path):
    db = Database(str(tmp_path / "NV.sqlite3"), code="NV", seed=False)
    db.set_season_start(2026, dt.date(2026, 9, 7))
    v1 = db.add_variety("Meeker", code="MEE")
    v2 = db.add_variety("Wakefield", code="WAK")
    weeks = [db.week_for_date(dt.date(2026, 10, 5) + dt.timedelta(days=7 * i)) for i in range(4)]
    for i, (w, code) in enumerate(zip(weeks, (51, 61, 57, 65))):       # 57 < 61: no retrocede
        o = db.get_or_create_observation(v1, w["id"])
        db.update_observation(o["id"], bbch_code=code)
        for kind in ("canopy", "detail"):
            p = tmp_path / f"{kind}{i}.jpg"
            p.write_bytes(b"jpg")
            db.add_photo(o["id"], kind, str(p))
    o = db.get_or_create_observation(v2, weeks[0]["id"])
    db.update_observation(o["id"], bbch_code=31)
    rows = [{"day": (dt.date(2026, 9, 1) + dt.timedelta(days=i)).isoformat(), "tmean": 13.0,
             "tmin": 6.0, "tmax": 20.0 + (i % 3)} for i in range(70)]
    res = TL.build(db, 2026, rows)
    assert [u["name"] for u in res["units"]] == ["Meeker", "Wakefield"]
    f = res["units"][0]["frames"]
    assert [x["code"] for x in f] == [51, 61, 61, 65]
    assert f[1]["stage_name"] == "Floración" and f[0]["canopy"].endswith("canopy0.jpg")
    assert f[0]["gdd"] == 8.0 * (dt.date(2026, 10, 5) - dt.date(2026, 9, 1)).days + 8.0
    assert f[0]["tmax"] == 22.0 and f[0]["tmin"] == 6.0 and f[0]["tmean"] == 13.0
    assert res["has_gdd"] and res["total"] == 8.0 * 70 and res["photos"] == 8
    assert abs(TL.gdd_at(res["gdd"], "2026-09-11") - 88.0) < 1e-6
    sin = TL.build(db, 2026, [])
    assert not sin["has_gdd"] and sin["units"][0]["frames"][0]["gdd"] is None
    assert TL.stage_bands()[0][:3] == (0, 0, 10)


def test_images_only_trial(tmp_path):
    """Ensayo «Solo imágenes»: parcelas por tratamiento y repetición; fotos sin estado BBCH
    entran igual a la línea de tiempo (time-lapse)."""
    ws = {"profile": "id", "kind": "imagenes", "name": "Coberturas", "code": "COB"}
    db = Database(str(tmp_path / "COB.sqlite3"), code="COB", workspace=ws, seed=False)
    assert db.images_only and not db.is_trial
    assert db.setup_images_trial(["Trébol", " Avena", "", "Testigo"], 2) == 6
    assert [v["name"] for v in db.list_varieties()][:3] == ["Trébol R1", "Trébol R2", "Avena R1"]
    w = db.week_for_date(dt.date(2026, 10, 5))
    v = db.list_varieties()[0]["id"]
    o = db.get_or_create_observation(v, w["id"])
    p = tmp_path / "g.jpg"
    p.write_bytes(b"jpg")
    db.add_photo(o["id"], "canopy", str(p))
    res = TL.build(db, 2026, [])
    f = res["units"][0]["frames"][0]
    assert f["code"] is None and f["canopy"].endswith("g.jpg")
    db2 = Database(str(tmp_path / "X.sqlite3"), code="X", workspace=ws, seed=False)
    assert db2.setup_images_trial([], 1) == 1 and db2.list_varieties()[0]["name"] == "General"
