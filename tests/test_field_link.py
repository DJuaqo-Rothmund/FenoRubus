import json
import math

import field_link as F
import plantas as P
import trial_design as T


def _canas():
    d = json.load(open("assets/disenos/CANAS.json", encoding="utf-8"))
    return T.normalize(d)


def test_segment_options_real_rows():
    """Las hileras 669-672 están en El Amanecer en el equipo 1, sectores 3 y 8, tramos N y S."""
    rows = P.load_field("AM")["rows"]
    opts = F.segment_options(_canas(), rows)
    labels = {(o["s"], o["e"], o["ns"]) for o in opts}
    assert {(3, 1, "N"), (3, 1, "S"), (8, 1, "N"), (8, 1, "S")} <= labels
    assert all(len(o["keys"]) == 4 for o in opts)
    # con sector y equipo anotados, esa opción va primero
    d = _canas()
    d.update(sector="8", riego="1")
    assert (F.segment_options(d, rows)[0]["s"], F.segment_options(d, rows)[0]["e"]) == (8, 1)


def test_shapes_follow_real_rows():
    rows = P.load_field("AM")["rows"]
    by_key = {r["key"]: r for r in rows}
    d = _canas()
    opt = next(o for o in F.segment_options(d, rows) if (o["s"], o["ns"]) == (3, "S"))
    F.link(d, opt, "AM", "N")
    sh = F.shapes(d, by_key)
    assert sh and all(len(s["pts"]) == 4 for s in sh)
    # el primer tramo de la hilera 669 parte en el extremo norte de su hilera real
    r669 = by_key[opt["keys"][0]]
    north = max((r669["x0"], r669["y0"]), (r669["x1"], r669["y1"]), key=lambda p: p[1])
    first = next(s for s in sh if s["row"] == 0 and s["u0"] == 0)
    mid = ((first["pts"][0][0] + first["pts"][3][0]) / 2, (first["pts"][0][1] + first["pts"][3][1]) / 2)
    assert math.dist(mid, north) < .01
    # el ancho dibujado: menos que la distancia entre hileras (≈3 m)
    w = math.dist(first["pts"][0], first["pts"][3])
    assert 1 < w < 3
    # metros desde la cabecera (norte) → desde el sur, como Plantas
    L = math.dist((r669["x0"], r669["y0"]), (r669["x1"], r669["y1"]))
    lo, hi = F.from_south(d, by_key, 0, 10, 20)
    assert abs(lo - (L - 20)) < .01 and abs(hi - (L - 10)) < .01


def test_plant_trial_and_parcel_data(tmp_path):
    """El ensayo de Plantas (Nuevas variedades) como diseño sobre sus hileras, y los datos de las
    plantas de una parcela (eventos y mediciones)."""
    pdb = P.PlantDB(str(tmp_path))
    tid = pdb.import_trial("assets/plantas/NV.json")
    trial = pdb.trial(tid)
    by_key = {r["key"]: r for r in P.load_field("AM")["rows"]}
    d = F.plant_trial_design(pdb, trial, by_key)
    assert d and d["source"] == "plantas" and d["field"]["head"] == "S"
    sh = F.shapes(d, by_key)
    plot = next(s for s in sh if s["kind"] == "plot")
    lo, hi = F.from_south(d, by_key, plot["row"], plot["group_a"], plot["group_b"])
    row = pdb.rows_of(tid)[plot["row"]]
    some = [p for p in pdb.plants_of(row["id"]) if lo <= p["pos"] <= hi and p["kind"] == "planta"][:2]
    pdb.add_event(some[0]["id"], "enfermedad", "Botrytis", 2)
    pdb.add_event(some[1]["id"], "enfermedad", "Botrytis", 1)
    pdb.set_measure(some[0]["id"], "2026-12-01", canas=10)
    pdb.set_measure(some[1]["id"], "2026-12-01", canas=14)
    info = F.plants_data(pdb, row["field_key"], lo, hi)
    assert info["plants"] >= 2 and info["events"][0]["name"] == "Botrytis" and info["events"][0]["n"] == 2
    assert info["avg"]["canas"] == 12.0


def test_design_longer_than_real_row_is_fitted():
    """Diseño más largo que la hilera real (172,7 m sobre una de ~163 m): se ajusta al largo
    real; el último tramo termina en el pie de la hilera, no más allá."""
    rows = P.load_field("AM")["rows"]
    by_key = {r["key"]: r for r in rows}
    d = _canas()
    opt = next(o for o in F.segment_options(d, rows) if (o["s"], o["ns"]) == (8, "N"))
    F.link(d, opt, "AM", "N")
    ls = F.lines(d, by_key)
    k = F.row_scales(d, ls)
    assert all(x < 1 for x in k)
    sh = F.shapes(d, by_key)
    last = max((s for s in sh if s["row"] == 0), key=lambda s: s["u1"])
    r = by_key[opt["keys"][0]]
    south = min((r["x0"], r["y0"]), (r["x1"], r["y1"]), key=lambda p: p[1])
    end = ((last["pts"][1][0] + last["pts"][2][0]) / 2, (last["pts"][1][1] + last["pts"][2][1]) / 2)
    assert math.dist(end, south) < .05
    # y los datos de Plantas se buscan en el mismo lugar ajustado
    lo, hi = F.from_south(d, by_key, 0, 0, last["u1"])
    assert lo < .05


def test_web_row_renumber_bundle_reaches_app(tmp_path):
    """El paquete que arma la web (Ajuste de hileras) corrige el número en la app: una hilera
    sin corrección previa y otra que ya tenía una (se conserva lo demás de esa corrección)."""
    import sync
    db = P.PlantDB(str(tmp_path), "frambuesa")
    rows = db.field_rows("AM")
    a, b = rows[10], rows[11]
    db.edit_row("AM", b["key"], estado="ok", nota="revisada")
    cur = db.query_one("SELECT * FROM field_row_edits WHERE row_key=?", (b["key"],))
    ts = "2099-01-01T00:00:00.000"         # posterior a la corrección local
    base = {"ns": None, "sector": None, "equipo": None, "largo": None, "plantas": None, "variedad": None,
            "anio": None, "estado": "", "unida_a": "", "nota": ""}
    data_a = {"predio": "AM", "row_key": a["key"], **base, "n": 9001, "updated_at": ts, "uid": "f" * 32}
    data_b = {**{k: v for k, v in cur.items() if k != "id"}, "n": 9002, "updated_at": ts}
    bundle = {"format": 1, "device": "web-test", "workspace": "", "created": ts, "upto": ts, "settings": {},
              "changes": [{"entity": "field_row_edits", "uid": data_a["uid"], "ts": ts, "deleted": 0, "data": data_a},
                          {"entity": "field_row_edits", "uid": cur["uid"], "ts": ts, "deleted": 0, "data": data_b}]}
    sync.apply_changes(db, bundle, str(tmp_path))
    got = {r["key"]: r for r in db.field_rows("AM")}
    assert got[a["key"]]["n"] == 9001 and got[b["key"]]["n"] == 9002
    assert got[b["key"]]["nota"] == "revisada"


def test_auto_place_shift_and_separate_rows():
    """Ubicación automática por sector y equipo; correr el ensayo a lo largo; y poner una hilera
    del diseño sobre otra hilera real (está en otro lugar)."""
    rows = P.load_field("AM")["rows"]
    by_key = {r["key"]: r for r in rows}
    d = _canas()
    assert F.auto_option(d, rows) is None                       # sin sector ni equipo: a mano
    d.update(sector="3", riego="1")
    o = F.auto_option(d, rows)
    assert o and (o["s"], o["e"]) == (3, 1)
    F.link(d, o, "AM", "N")
    sh0 = F.shapes(d, by_key)
    d["field"]["shift"] = 2.0
    sh1 = F.shapes(d, by_key)
    a, b = sh0[0]["pts"][0], sh1[0]["pts"][0]
    assert abs(math.dist(a, b) - 2.0) < .01
    lo0, _ = F.from_south(dict(d, field=dict(d["field"], shift=0)), by_key, 0, 0, 5)
    lo1, _ = F.from_south(d, by_key, 0, 0, 5)
    assert abs(abs(lo0 - lo1) - 2.0) < .01
    # la hilera 3 del diseño va sobre otra hilera real
    other = next(r for r in rows if r["n"] == 700 and r["key"] not in d["field"]["keys"])
    F.set_row(d, 2, other["key"])
    sh2 = F.shapes(d, by_key)
    p = next(s for s in sh2 if s["row"] == 2)
    assert p["field_key"] == other["key"]


def test_added_and_removed_rows(tmp_path):
    """Hileras que no están en el plano (agregadas en la web, con su trazo) y quitadas."""
    db = P.PlantDB(str(tmp_path), "frambuesa")
    n0 = len([r for r in db.field_rows("AM") if not r["hidden"]])
    db.edit_row("AM", "nueva-abc", n=608, ns="N", sector=1, equipo=1, largo=357.0)
    db.execute("UPDATE field_row_edits SET x0=10, y0=20, x1=10, y1=377 WHERE row_key='nueva-abc'")
    rows = db.field_rows("AM")
    new = next(r for r in rows if r["key"] == "nueva-abc")
    assert new["n"] == 608 and new["added"] and not new["hidden"] and abs(new["L"] - 357) < .1
    k = rows[5]["key"]
    db.edit_row("AM", k, estado="no")
    assert len([r for r in db.field_rows("AM") if not r["hidden"]]) == n0          # +1 nueva, -1 quitada


def test_manual_size_of_trial_and_each_row():
    """Tamaño a mano: el de todo el ensayo y el de cada hilera multiplican el ajuste al largo real,
    y se conservan al volver a ubicarlo en el mismo lugar."""
    rows = P.load_field("AM")["rows"]
    by_key = {r["key"]: r for r in rows}
    d = _canas()
    opt = next(o for o in F.segment_options(d, rows) if (o["s"], o["ns"]) == (8, "N"))
    F.link(d, opt, "AM", "N")
    ls = F.lines(d, by_key)
    k0 = F.row_scales(d, ls)
    d["field"]["size"] = .9
    d["field"]["sizes"] = {"1": 1.1}
    k1 = F.row_scales(d, ls)
    assert abs(k1[0] - k0[0] * .9) < 1e-9 and abs(k1[1] - k0[1] * .9 * 1.1) < 1e-9
    F.link(d, opt, "AM", "N")                       # mismo lugar: se conserva
    assert d["field"]["size"] == .9 and d["field"]["sizes"] == {"1": 1.1}
