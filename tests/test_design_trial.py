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
