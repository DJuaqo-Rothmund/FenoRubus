"""Diseño «Campo»: capas por parcela, recorrido, guardar y deshacer."""
import datetime as dt

import campo as C
import cosecha as K
import trial_design as T
from database import Database

DAY = dt.date(2026, 12, 23)


def _trial(tmp_path):
    db = Database(str(tmp_path / "t.sqlite3"))
    db.setup_trial(2, 2, t0=False)
    db.workspace = {"code": "BIO", "name": "Bio", "kind": "tratamientos"}
    P = lambda c, r: {"t": "plot", "code": c, "rep": r, "holes": 10, "plants": 10}   # noqa: E731
    G = {"t": "gap", "kind": "borde", "holes": 5}
    d = T.normalize({"uid": "u", "name": "Bio", "treatments": [{"code": "T1"}, {"code": "T2"}], "reps": [{}, {}],
                     "rows": [{"name": "Hilera 1", "items": [P("T1", 0), G, P("T2", 0)]},
                              {"name": "Hilera 2", "items": [P("T2", 1), G, P("T1", 1)]}]})
    site = K.normalize(K.new_site("Bio"))
    return C.Trial(db.workspace, d, db, site, DAY), db


def test_walk_goes_and_comes_back():
    d = {"treatments": [{"code": "A"}], "reps": [{}, {}, {}, {}], "rows": [
        {"name": "1", "items": [{"t": "plot", "code": "A", "rep": r, "holes": 3, "plants": 3} for r in (0, 1)]},
        {"name": "2", "items": [{"t": "plot", "code": "A", "rep": r, "holes": 3, "plants": 3} for r in (2, 3)]}]}
    assert C.walk(d) == [("A", 0), ("A", 1), ("A", 3), ("A", 2)]


def test_save_advance_and_undo(tmp_path):
    t, db = _trial(tmp_path)
    assert t.progress() == (0, 4) and t.next_pending() == ("T1", 0)
    u = t.save_bbch(("T1", 0), 65)
    assert t.value("feno", ("T1", 0)) == 65 and t.next_pending(("T1", 0)) == ("T2", 0)
    assert t.total("feno") == "1/4"
    # es el mismo registro del muestreo de siempre
    o = db.get_observation(t.map[("T1", 0)], t.week["id"])
    assert o["bbch_code"] == 65 and "65" in o["bbch_label"]
    t.undo(u)
    assert t.value("feno", ("T1", 0)) is None and t.progress() == (0, 4)
    db.close()


def test_kilos_go_once_to_measures_and_calendar(tmp_path):
    t, db = _trial(tmp_path)
    u = t.save_value(("T2", 1), "kg", 1.5)
    t.save_value(("T2", 1), "kg", .5)
    assert t.value("kg", ("T2", 1)) == 2.0                      # no se cuenta doble
    p = next(p for p in t.site["passes"] if not p["deleted"])
    assert p["kg_by"] == {"T2|1": 2.0}
    t.undo(u)
    assert t.value("kg", ("T2", 1)) == .5 and p["kg_by"] == {"T2|1": .5}
    db.close()


def test_other_layers_means_and_colors(tmp_path):
    t, db = _trial(tmp_path)
    t.save_value(("T1", 0), "brix", 10)
    t.save_value(("T1", 1), "brix", 12)
    t.save_value(("T1", 1), "san", "Botrytis")
    assert t.mean("brix", "T1") == 11 and t.mean("brix", "T2") is None
    assert t.value("san", ("T1", 1)) == 1 and t.findings(("T1", 1)) == ["Botrytis"]
    lo, hi = t.bounds("brix")
    dark, light = C.shade("#8FDDB4", lo, lo, hi), C.shade("#8FDDB4", hi, lo, hi)
    assert dark[1] == "#F2F5F6" and light == ("#8FDDB4", "#10120F")
    db.close()


def test_levels_and_geometry():
    assert [C.level_of(s) for s in (.1, 1, 4, 20)] == [0, 1, 2, 3]
    sq = [(0, 0), (10, 0), (10, 4), (0, 4)]
    assert C.poly_distance(sq, 5, 2) == 0 and C.poly_distance(sq, 5, 7) == 3
    rows = [{"n": 521, "s": 1, "e": 2, "ns": "N", "x0": 0, "y0": 0, "x1": 0, "y1": 100},
            {"n": 522, "s": 1, "e": 2, "ns": "", "x0": 3, "y0": 0, "x1": 3, "y1": 100}]
    assert C.nearest_row(rows, 2.4, 50, 1.6)["n"] == 522 and C.nearest_row(rows, 9, 50, 1.6) is None
    hits = C.find_rows(rows, [{"id": "E2-S1", "sector": 1, "equipo": 2}], "521")
    assert [h["title"] for h in hits] == ["Hilera 521"] and "tramo N" in hits[0]["sub"]
