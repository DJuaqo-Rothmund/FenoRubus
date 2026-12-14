"""Registros rápidos: lo anotado tocando el plano queda en Mediciones y en el Calendario."""
import datetime as dt

import cosecha as K
import quick as Q
from database import Database


def test_quick_record_goes_to_measures_with_exact_date(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    db.setup_trial(2, 2, t0=True)
    v = db.list_varieties()[0]
    day = dt.date(2026, 12, 11)
    lab = Q.label("Grados Brix", "°Bx")
    Q.save(db, v["id"], lab, Q.parse_value("12,5"), day, "fruto maduro")
    Q.save(db, v["id"], lab, Q.parse_value("13"), dt.date(2026, 12, 14))
    m = next(m for m in db.list_measures() if m["name"] == lab)
    assert m["kind"] == "table" and m["columns"] == [lab, Q.NOTE]
    es = db.list_entries(m["id"])
    assert [(e["taken_on"], e["data"][lab]) for e in es] == [("2026-12-11", 12.5), ("2026-12-14", 13)]
    assert es[0]["data"][Q.NOTE] == "fruto maduro" and es[0]["variety_id"] == v["id"]
    assert Q.records(db, lab, day) == {v["id"]: [("2026-12-11", 12.5, "fruto maduro", es[0]["id"])]}
    assert lab in Q.labels(["Color"]) and "Color" in Q.labels(["Color"])
    db.close()


def test_harvest_weight_adds_to_calendar_pass_by_parcel():
    s = K.new_site("Cañas", "669-672") if hasattr(K, "new_site") else {"uid": "x", "name": "Cañas", "passes": [],
                                                                     "every_min": 2, "every_max": 3}
    s = K.normalize(s) if hasattr(K, "normalize") else s
    day = dt.date(2026, 12, 11)
    assert Q.harvest_into_calendar(s, "T1", 0, day, 2.5)
    assert Q.harvest_into_calendar(s, "T1", 0, day, 1.0)
    assert Q.harvest_into_calendar(s, "T2", 1, day, 3.0)
    p = next(p for p in s["passes"] if p["date"] == "2026-12-11" and not p["deleted"])
    assert p["level"] == "parcela" and p["kg_by"] == {"T1|0": 3.5, "T2|1": 3.0}


def test_sector_design_parcels_link_to_trial(tmp_path):
    """Diseño por sectores: cada sector completo se enlaza con su parcela del ensayo."""
    import design_trial as DT
    import trial_design as T
    db = Database(str(tmp_path / "t.sqlite3"))
    db.setup_trial(2, 2, t0=True)
    d = T.normalize({"name": "Bio", "layout": "sectores", "treatments": [{"code": "T0"}, {"code": "T1"}], "reps": [{}, {}]})
    for sid, code, r in (("E4-S2", "T1", 0), ("E4-S3", "T0", 0), ("E4-S4", "T1", 1), ("E4-S5", "T0", 1)):
        T.set_block(d, {"id": sid, "nombre": sid, "ha": 2}, code, r)
    m = DT.parcel_map(T.normalize(d), "BIO", db.list_varieties(), db.treatment_names())
    vs = {v["id"]: (v["treatment"], v["rep"]) for v in db.list_varieties()}
    assert {k: vs[v] for k, v in m.items()} == {("T1", 0): (1, 1), ("T0", 0): (0, 1), ("T1", 1): (1, 2), ("T0", 1): (0, 2)}
    db.close()
