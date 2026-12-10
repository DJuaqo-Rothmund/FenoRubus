import json

import design_trial as DT
import trial_design as T
from workspaces import Workspaces


def _load(name):
    return T.normalize(json.load(open(f"assets/disenos/{name}.json", encoding="utf-8")))


def test_plan_treatments_skips_non_trial():
    """Cañas: T1-T3 × 11 repeticiones = 33 parcelas; bordes y drenajes no cuentan."""
    p = DT.plan(_load("CANAS"))
    assert p["kind"] == "tratamientos" and (p["n_t"], p["n_r"], p["t0"]) == (3, 11, False)
    assert [t["num"] for t in p["treatments"]] == [1, 2, 3]
    assert len(p["parcels"]) == 33 and p["total_plants"] == 438
    t2r4 = next(x for x in p["parcels"] if (x["t"], x["r"]) == (2, 4))
    assert t2r4["where"][0]["row"] == "Hilera 669" and "Hilera 669" in t2r4["detail"]
    assert all(x["plants"] > 0 for x in p["parcels"])


def test_plan_varieties_with_blocks():
    """Nuevas variedades 2 (variedades): una unidad por variedad y repetición; las parcelas de
    una variedad partidas por drenajes o chicotes se juntan."""
    p = DT.plan(_load("NV2"))
    assert p["kind"] == "variedades" and p["n_r"] == 2
    assert {x["code"] for x in p["parcels"]} == {"ED", "CL", "B11", "B12", "VR", "CT", "MG"}
    assert len(p["parcels"]) == 14


def test_apply_creates_trial(tmp_path):
    wss = Workspaces(str(tmp_path))
    d = _load("CANAS")
    d.update(sector="4", riego="2")
    p = DT.plan(d)
    code = DT.suggest_code(d["name"], wss.codes())
    assert code == "CPM"
    ws = wss.create("id", p["kind"], d["name"], code)
    db = wss.open(ws)
    res = DT.apply(db, p)
    assert res["parcels"] == 33
    parcels = db.query("SELECT * FROM varieties WHERE active=1 AND treatment >= 0 AND pheno_unit=0")
    assert len(parcels) == 33 and {v["name"] for v in parcels} >= {"T1R1", "T3R11"}
    v = next(v for v in parcels if v["name"] == "T2R4")
    assert "Hilera 669" in v["notes"] and v["sector"] == 4 and v["irrigation"] == 2
    assert db.treatment_names()[1].startswith("Más de 10")
    # volver a aplicar no duplica
    assert DT.apply(db, p)["parcels"] == 33
    assert len(db.query("SELECT * FROM varieties WHERE active=1 AND treatment >= 0 AND pheno_unit=0")) == 33
    # variedades
    p2 = DT.plan(_load("NV2"))
    ws2 = wss.create("id", p2["kind"], "Nuevas variedades 2", DT.suggest_code("Nuevas variedades 2", wss.codes()))
    db2 = wss.open(ws2)
    assert DT.apply(db2, p2)["parcels"] == 14
    names = {v["name"] for v in db2.query("SELECT * FROM varieties WHERE active=1")}
    assert "Santa Eduvina · Rep. I" in names


def test_parcel_map_linked_and_manual():
    """Vista «Plano»: cada parcela del diseño apunta a su registro, con el ensayo convertido o
    armado a mano (tratamientos por su significado)."""
    import design_trial as DT
    d = T.normalize({"name": "Bloqueadores solares", "spacing": 0.7, "treatments": [
        {"code": "ST", "name": "Suntec"}, {"code": "TE", "name": "Testigo"}],
        "reps": [{"name": "Rep. 1"}, {"name": "Rep. 2"}],
        "rows": [{"name": "Hilera 1", "items": [
            {"t": "plot", "code": "ST", "rep": 0, "plants": 5, "holes": 5},
            {"t": "plot", "code": "TE", "rep": 0, "plants": 5, "holes": 5},
            {"t": "gap", "kind": "libre", "holes": 3},
            {"t": "plot", "code": "ST", "rep": 1, "plants": 5, "holes": 5},
            {"t": "plot", "code": "TE", "rep": 1, "plants": 5, "holes": 5}]}]})
    assert DT.find_design([{"name": "Otro"}, d], "BS", "bloqueadores  SOLARES") is d
    assert DT.find_design([d], "XX", "Nada") is None
    # a mano: T0 = Testigo, T1 = Suntec
    vs = [{"id": 10 + t * 2 + r, "treatment": t, "rep": r, "name": ""} for t in (0, 1) for r in (1, 2)]
    m = DT.parcel_map(d, "BS", vs, {0: "Testigo", 1: "Suntec"})
    assert m == {("TE", 0): 11, ("TE", 1): 12, ("ST", 0): 13, ("ST", 1): 14}
    # convertido: los números del plan (ST = 1, TE = 2)
    d2 = dict(d, ws="BS")
    vs2 = [{"id": t * 10 + r, "treatment": t, "rep": r, "name": ""} for t in (1, 2) for r in (1, 2)]
    m2 = DT.parcel_map(d2, "BS", vs2, {})
    assert m2 == {("ST", 0): 11, ("ST", 1): 12, ("TE", 0): 21, ("TE", 1): 22}


def test_reps_inferred_and_testigo_mapped():
    """Diseño sin repeticiones marcadas: la n.ª vez de cada tratamiento es la Rep. n; el
    testigo («T») va con T0 «Testigo» del ensayo armado a mano."""
    import design_trial as DT
    trs = [("ST", "Suntec"), ("SS", "SunScreen"), ("T", "Testigo"), ("SP", "Stop Sun"), ("Vp", "VP Filter")]
    rows = []
    for k in range(5):
        items = [{"t": "gap", "kind": "borde", "holes": 3}]
        for c, _n in trs[k:] + trs[:k]:
            items += [{"t": "plot", "code": c, "rep": 0, "plants": 6, "holes": 6}, {"t": "gap", "kind": "libre", "holes": 2}]
        rows += [{"name": f"Hilera {3 * k + 1}", "items": [{"t": "gap", "kind": "borde", "holes": 40}]},
                 {"name": f"Hilera {3 * k + 2}", "items": items}]
    d = T.normalize({"name": "Bloqueadores solares", "spacing": 0.7, "rows": rows,
                     "treatments": [{"code": c, "name": n} for c, n in trs]})
    assert sorted({it["rep"] for r in d["rows"] for it in r["items"] if it["t"] == "plot"}) == [0, 1, 2, 3, 4]
    assert len(d["reps"]) == 5
    names = {0: "Testigo", 1: "Suntec", 2: "SunScreen", 3: "Stop Sun", 4: "VP Filter"}
    vs = [{"id": t * 10 + r, "treatment": t, "rep": r, "name": ""} for t in range(5) for r in range(1, 6)]
    m = DT.parcel_map(d, "BS", vs, names)
    assert len(m) == 25 and m[("T", 0)] == 1 and m[("T", 4)] == 5 and m[("ST", 2)] == 13
    # sin nombres en el ensayo: el testigo igual va con T0
    tm = DT.treatment_map(d, "BS", [0, 1, 2, 3, 4], {})
    assert tm["T"] == 0


def test_rename_code_design_and_harvest(tmp_path):
    """SunScreen: SS → SC en el diseño (parcelas y enlace) y en los kilos de la cosecha."""
    import cosecha as K
    st = T.DesignStore(str(tmp_path / "d"))
    d = T.normalize({"uid": "b1", "name": "Bloqueadores Solares", "treatments": [{"code": "SS", "name": "SunScreen"},
                                                                              {"code": "T", "name": "Testigo"}],
                     "rows": [{"name": "Hilera 1", "items": [{"t": "plot", "code": "SS", "rep": 0, "plants": 5},
                                                             {"t": "plot", "code": "T", "rep": 0, "plants": 5}]}],
                     "ws": "BS", "ws_map": {"SS": 2, "T": 0}})
    st.save(d)
    assert T.migrate_renames(st) == 1 and T.migrate_renames(st) == 0
    d2 = st.get("b1")
    assert [t["code"] for t in d2["treatments"]] == ["SC", "T"] and d2["ws_map"] == {"T": 0, "SC": 2}
    assert {it["code"] for it in d2["rows"][0]["items"]} == {"SC", "T"}
    s = K.new_site("Bloqueadores solares", design="b1")
    p = K.add_pass(s, "2026-12-01")
    K.set_pass_kg(s, p["uid"], "parcela", kg_by={"SS|0": 1.5, "T|0": 2})
    assert K.rename_code(s, "SS", "SC") and set(s["passes"][0]["kg_by"]) == {"SC|0", "T|0"}


def test_rows_in_different_sectors():
    """Hileras de un mismo ensayo en distintos sectores/equipos: el ensayo aparece en cada
    sector del mapa del predio, cada parcela queda con el suyo y se ubica cada hilera en el suyo."""
    import design_trial as DT
    import field_link as F
    import plantas as P
    d = json.load(open("assets/disenos/CANAS.json", encoding="utf-8"))
    d = T.normalize(d)
    d.update(sector="3", riego="1", place="El Amanecer")
    for r in d["rows"][2:]:
        r["sector"] = "8"
    assert T.places(d) == [(1, 3), (1, 8)]
    assert "Sector 3 (equipo 1) / Sector 8 (equipo 1)" in T.location(d)
    plan = {"name": "El Amanecer", "sectors": [{"id": "a", "equipo": 1, "sector": 3}, {"id": "b", "equipo": 1, "sector": 8}]}
    by = T.designs_by_sector([d], plan)
    assert set(by) == {"a", "b"}
    p = DT.plan(d)
    secs = {x["sector"] for x in p["parcels"]}
    assert secs == {3, 8}
    rows = P.load_field("AM")["rows"]
    opts = F.segment_options(d, rows)
    assert opts[0]["match"] == 3 and "Sector 3" in opts[0]["label"] and "Sector 8" in opts[0]["label"]
    by_key = {r["key"]: r for r in rows}
    assert [by_key[k]["s"] for k in opts[0]["keys"]] == [3, 3, 8, 8]


def test_border_row():
    """Hilera borde completa: del largo de la más larga o del anotado; no cuenta como parcelas."""
    d = T.normalize(json.load(open("assets/disenos/CANAS.json", encoding="utf-8")))
    longest = max(T.row_length(r, d["spacing"]) for r in d["rows"])
    b = T.border_row(d, "Hilera 668")
    assert b["name"] == "Hilera 668" and b["items"][0]["kind"] == "borde"
    assert abs(T.row_length(b, d["spacing"]) - longest) < d["spacing"]
    b2 = T.border_row(d, "", 20)
    assert abs(T.row_length(b2, d["spacing"]) - 20) < d["spacing"]
    d["rows"].insert(0, b)
    import design_trial as DT
    assert len(DT.plan(d)["parcels"]) == 33


def test_link_existing_workspace_without_touching_it():
    """Enlazar un diseño con un ensayo ya hecho: solo se anota en el diseño (ws y ws_map); con
    significados distintos de orden se emparejan por nombre."""
    import design_trial as DT
    d = T.normalize({"name": "Otro nombre", "treatments": [{"code": "A", "name": "Suntec"}, {"code": "B", "name": "Testigo"}],
                     "rows": [{"name": "Hilera 1", "items": [{"t": "plot", "code": "A", "rep": 0, "plants": 4},
                                                             {"t": "plot", "code": "B", "rep": 0, "plants": 4}]}]})
    DT.link_to_workspace(d, "BS", [0, 1], {0: "Testigo", 1: "Suntec"})
    assert d["ws"] == "BS" and d["ws_map"] == {"A": 1, "B": 0}
    vs = [{"id": 10, "treatment": 0, "rep": 1, "name": ""}, {"id": 11, "treatment": 1, "rep": 1, "name": ""}]
    assert DT.parcel_map(d, "BS", vs, {0: "Testigo", 1: "Suntec"}) == {("A", 0): 11, ("B", 0): 10}
    assert DT.find_design([d], "BS", "nada que ver") is d


def test_variety_design_matches_names_written_differently():
    """Diseño de variedades con códigos («31», «W», «CH») y el ensayo con nombres («#31»,
    «Wakefield», «Cascade Harvest»): se emparejan igual (antes quedaba todo en gris)."""
    import design_trial as DT
    trs = [("31", ""), ("W", "Wakefield"), ("CH", "Cascade Harvest"), ("11", "")]
    d = T.normalize({"name": "Nuevas variedades", "term": "var", "treatments": [{"code": c, "name": n} for c, n in trs],
                     "reps": [{}, {}],
                     "rows": [{"name": "Hilera 521", "items": [{"t": "plot", "code": c, "rep": r, "plants": 10}
                                                               for r in (0, 1) for c, _n in trs]}]})
    vs = [{"id": i, "name": n, "code": "", "treatment": None, "rep": None}
          for i, n in enumerate(["#31", "Wakefield", "Cascade Harvest", "#11", "Meeker"], start=1)]
    m = DT.parcel_map(d, "NV", vs, {})
    assert m[("31", 0)] == 1 and m[("W", 1)] == 2 and m[("CH", 0)] == 3 and m[("11", 1)] == 4
