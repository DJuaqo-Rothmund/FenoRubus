import os
"""Diseño de ensayos: modelo, plano y sincronización de los diseños."""
import json

import trial_design as T

NV = "assets/plantas/NV.json"


def _amanecer():
    return T.from_plant_trial(json.load(open(NV, encoding="utf-8")),
                              {"Cascade Harvest": "CH", "Wakefield": "W", "Meeker": "M", "Lagorai": "L"})


def test_from_plants_matches_field_lengths():
    d = _amanecer()
    st = [T.row_stats(r, d["spacing"]) for r in d["rows"]]
    assert [s["m"] for s in st] == [386.3, 389.7]              # = lo medido en el campo
    assert [s["plants"] for s in st] == [467, 526]
    assert [r["name"] for r in d["reps"]] == ["Bloque 1", "Bloque 2", "Bloque 3"]
    assert T.totals(d)["CH"]["plants"] == 43 + 8 + 33 + 19 + 51


def test_groups_join_plots_split_by_drains():
    row = {"items": [{"t": "plot", "code": "B11", "rep": 0, "holes": 46, "plants": 46},
                     {"t": "drain", "m": 2},
                     {"t": "plot", "code": "B11", "rep": 0, "holes": 98, "plants": 98},
                     {"t": "gap", "kind": "vacio", "holes": 2},
                     {"t": "plot", "code": "B11", "rep": 0, "holes": 10, "plants": 9}]}
    g = T.groups(T.normalize({"rows": [row]})["rows"][0])
    assert [x["parts"] for x in g] == [[0, 2], [4]]


def test_plan_outputs():
    d = _amanecer()
    svg = T.to_svg(d)
    assert svg.startswith("<svg") and "43 + 8" in svg and "386,3 m" in svg and "eliminada" in svg
    pdf = T.to_pdf(d)
    assert pdf.startswith(b"%PDF")
    png = T.to_png(d, 1)
    assert png[:4] == b"\x89PNG"
    out = json.loads(T.svg_json(json.dumps(d)))
    assert out["rows"][0]["plants"] == 467


def test_new_design_and_fmt():
    d = T.new_design("LE2", "La Esperanza", .35, 4)
    T.add_treatment(d, "ED", "Santa Eduvina")
    d["rows"][0]["items"] = [{"t": "plot", "code": "ED", "holes": 36}, {"t": "gap", "kind": "libre", "holes": 53}]
    d = T.normalize(d)
    assert d["rows"][0]["items"][0]["plants"] == 36            # sin contar: = hoyos
    assert T.fmt_m(T.row_length(d["rows"][0], .35)) == "31,15"
    assert T.fmt_m(189.95) == "189,95" and T.fmt_m(30.8) == "30,8" and T.fmt_m(12.0) == "12"


class FakeDrive:
    def __init__(self):
        self.files = {}

    def root_id(self):
        return "root"

    def _folder(self, name, parent):
        return "dir"

    def _call(self, method, url, body=None, ctype=None):
        if method == "GET":
            return {"files": [{"id": k, "name": k} for k in self.files]}
        b = body.decode("utf-8", "replace")
        meta = json.loads(b.split("\r\n\r\n")[1].split("\r\n--")[0])
        data = b.split("\r\n\r\n")[2].rsplit("\r\n--", 1)[0]
        name = meta.get("name")
        self.files[name] = data.encode()
        return {"id": name}

    def _download(self, fid):
        return self.files[fid]


def test_store_sync_between_phone_and_web(tmp_path):
    drive = FakeDrive()
    a = T.DesignStore(str(tmp_path / "a"))
    d = a.save(T.new_design("LE2"))
    assert a.sync(drive) == {"bajados": 0, "subidos": 1}
    b = T.DesignStore(str(tmp_path / "b"))
    assert b.sync(drive)["bajados"] == 1 and b.get(d["uid"])["name"] == "LE2"
    d2 = b.get(d["uid"])
    d2["name"] = "La Esperanza"
    b.save(d2)
    b.sync(drive)
    a.sync(drive)
    assert a.get(d["uid"])["name"] == "La Esperanza"
    a.delete(d["uid"])
    a.sync(drive)
    b.sync(drive)
    assert b.get(d["uid"]) is None and b.all() == []


def test_varieties_polines_borde_and_floating_legend():
    d = T.new_design("Polines", spacing=.35, rows=1)
    d.update(term="var", unit="polines", per_polin=13)
    T.add_treatment(d, "A", "Aurora")
    d["rows"][0]["items"] = [{"t": "gap", "kind": "borde", "holes": 13},
                             {"t": "plot", "code": "A", "holes": 39, "plants": 37},
                             {"t": "gap", "kind": "sinplanta", "holes": 26}]
    d = T.normalize(d)
    st = T.row_stats(d["rows"][0], d["spacing"])
    assert (st["borde"], st["empty"], st["plants"]) == (13, 26, 37)
    assert T.polines(39, d) == "3 polines" and T.polines(13, d) == "1 polín"
    L = T.legend_data(d)
    assert L["title"] == "Variedades" and [m[0] for m in L["marks"]] == ["borde", "sinplanta", "polin"]
    svg = T.to_svg(d, legend=False)
    assert "Variedades" not in svg and "polín = 13 plantas" in svg and "Sin planta" in svg
    assert "Variedades" in T.to_svg(d)                      # el plano exportado lleva su leyenda


def test_orientation_and_flip():
    """Cabecera al norte: brújula y rótulos; «entrar por el pie» gira el plano 180° (hileras al
    revés, 0 m abajo) con los textos derechos y cada rótulo en su orden."""
    d = T.new_design("Orientado", spacing=.5, rows=2)
    T.add_treatment(d, "A")
    d["rows"][0]["items"] = [{"t": "plot", "code": "A", "holes": 100}]
    d["rows"][1]["items"] = [{"t": "plot", "code": "A", "holes": 60}]
    d["head"] = "N"

    def pills(L):
        return [(p[1], p[3]) for p in L["prims"] if p[0] == "text" and str(p[3]).startswith("Hilera")]
    a = T.layout(d, legend=False)
    txt = [p[3] for p in a["prims"] if p[0] == "text"]
    assert "CABECERA · NORTE" in txt and "PIE · SUR" in txt and "N" in txt
    assert [n for _, n in sorted(pills(a))] == ["Hilera 1", "Hilera 2"]
    d["flip"] = True
    b = T.layout(d, legend=False)
    assert [n for _, n in sorted(pills(b))] == ["Hilera 2", "Hilera 1"]
    ys = {p[3]: p[2] for p in b["prims"] if p[0] == "text"}
    assert ys["CABECERA · NORTE"] > ys["PIE · SUR"]                 # la cabecera, abajo
    assert ys["0 m"] > ys["40 m"]                                    # 0 m abajo
    code, plants = [p for p in b["prims"] if p[0] == "text" and p[3] in ("A", "100")][:2]
    assert code[2] < plants[2]                                       # el código sigue arriba de las plantas
    assert T.normalize({"head": "X"})["head"] == "" and T.to_pdf(d).startswith(b"%PDF")


def test_bundled_nv2_design(tmp_path):
    """«Nuevas variedades 2» (La Esperanza 2) viene incluido: calza con el plano de referencia
    y se agrega una sola vez (si se borra, no vuelve)."""
    st = T.DesignStore(str(tmp_path / "d"))
    n = len([f for f in os.listdir("assets/disenos") if f.endswith(".json")])
    assert st.add_bundled("assets/disenos") == n and st.add_bundled("assets/disenos") == 0
    d = next(x for x in st.all() if x["name"] == "Nuevas variedades 2")
    assert [T.row_stats(r, d["spacing"])["m"] for r in d["rows"]] == [189.95, 186.8, 182.6, 180.15]
    assert T.mark_positions(d) == {"chicote": [[82.95], [83.3], [82.95], [86.45]],
                                   "drain": [[130.9], [131.25], [130.55], [133.7]]}
    assert [g["code"] for g in T.groups(d["rows"][0])] == ["ED", "CL", "B11", "B12"]
    st.delete(d["uid"])
    assert st.add_bundled("assets/disenos") == 0 and all(x["name"] != "Nuevas variedades 2" for x in st.all())


def test_rows_follow_compass():
    """Las hileras se numeran de oeste a este: con el sur arriba la Hilera 1 queda a la derecha."""
    import trial_design as T
    d = T.new_design("Orden", rows=4)
    for r in d["rows"]:
        r["items"] = [{"t": "plot", "code": "A", "rep": 0, "holes": 10, "plants": 10}]
    d["treatments"] = [{"code": "A"}]

    def order(**kw):
        P = T.layout(dict(d, **kw))["prims"]
        return [t for _, t in sorted((p[1], p[3]) for p in P
                                     if p[0] == "text" and str(p[3]).startswith("Hilera"))]
    up = ["Hilera 1", "Hilera 2", "Hilera 3", "Hilera 4"]
    down = up[::-1]
    assert order(head="N", flip=False) == up
    assert order(head="N", flip=True) == down
    assert order(head="S", flip=False) == down
    assert order(head="S", flip=True) == up
    assert order(head="E", flip=False) == down
    assert order(head="O", flip=False) == up
    assert order(head="", flip=True) == down


def test_location_sector_riego():
    import trial_design as T
    d = T.normalize({"name": "X", "place": "El Amanecer", "sector": " 3 ", "riego": "2", "rows": []})
    assert T.location(d) == "El Amanecer · Sector 3 · Equipo de riego 2"
    assert "Sector 3" in T.to_svg(d) if hasattr(T, "to_svg") else True


def test_screen_views():
    """En pantalla: sin la franja del título; acostado, la cabecera a la izquierda y todo dentro."""
    import json
    import trial_design as T
    d = T.new_design("Vista", rows=3)
    d["treatments"] = [{"code": "A", "name": "Alfa"}]
    for r in d["rows"]:
        r["items"] = [{"t": "plot", "code": "A", "rep": 0, "holes": 40, "plants": 40},
                      {"t": "gap", "kind": "libre", "holes": 20}]
    d.update(head="N", flip=True)
    texts = lambda L: [p[3] for p in L["prims"] if p[0] == "text"]          # noqa: E731
    assert "Vista" in texts(T.layout(d))                                     # exportado: con título
    assert "Vista" not in texts(T.layout(d, legend=False, banner=False))     # en pantalla: sin él
    L = T.layout(d, legend=False, banner=False, horizontal=True)
    assert L["w"] > 0 and L["h"] > 0
    for p in L["prims"]:
        if p[0] == "rect":
            assert p[1] >= -0.5 and p[2] >= -0.5 and p[1] + p[3] <= L["w"] + .5 and p[2] + p[4] <= L["h"] + .5
    # las hileras quedan una debajo de otra (sus nombres alineados en x)
    names = [p for p in L["prims"] if p[0] == "text" and str(p[3]).startswith("Hilera")]
    assert len({round(p[1]) for p in names}) == 1 and len({round(p[2]) for p in names}) == 3
    out = json.loads(T.svg_json(json.dumps(d), json.dumps({"horizontal": True})))
    assert out["svg"].startswith("<svg")


def test_designs_by_sector():
    import trial_design as T
    plan = {"name": "El Amanecer", "sectors": [{"id": "E2-S4", "equipo": 2, "sector": 4},
                                               {"id": "E1-S4", "equipo": 1, "sector": 4}]}
    ds = [{"name": "Bloq", "place": "El Amanecer", "riego": "Equipo 2", "sector": "4"},
          {"name": "Otro predio", "place": "La Esperanza", "riego": "2", "sector": "4"},
          {"name": "Sin sector", "place": "El Amanecer", "riego": "1", "sector": ""},
          {"name": "Sin predio", "place": "", "riego": "1", "sector": "Sector 4"}]
    by = T.designs_by_sector(ds, plan, ["AM"])
    assert [d["name"] for d in by["E2-S4"]] == ["Bloq"]
    assert [d["name"] for d in by["E1-S4"]] == ["Sin predio"]
    assert T.where({"riego": "Equipo 12", "sector": "S3"}) == (12, 3)


def test_bundled_canas_design():
    """«Cañas por metro lineal»: 4 hileras de 19 polines, drenajes de 9 m en los polines 7 y 14,
    3 tratamientos × 11 repeticiones (cada una una sola vez) y las plantas contadas."""
    import json
    d = T.normalize(json.load(open("assets/disenos/CANAS.json", encoding="utf-8")))
    assert [r["name"] for r in d["rows"]] == ["Hilera 669", "Hilera 670", "Hilera 671", "Hilera 672"]
    seen = sorted((it["code"], it["rep"]) for r in d["rows"] for it in r["items"] if it["t"] == "plot")
    assert seen == sorted((f"T{t}", r) for t in (1, 2, 3) for r in range(11))
    assert all(sum(1 for it in r["items"] if it["t"] == "drain" and it["m"] == 9) == 2 for r in d["rows"])
    dr = T.mark_positions(d)["drain"]
    assert all(x == dr[0] for x in dr) and len(dr[0]) == 2          # a la misma altura en las 4 hileras
    assert d["spacing"] == 0.7
    tot = T.totals(d)
    assert {k: v["plants"] for k, v in tot.items()} == {"T1": 146, "T2": 146, "T3": 146}


def test_now_is_utc_like_the_web():
    """La web marca las ediciones en UTC («toISOString»); la app debe usar la misma hora o la
    sincronización da por más nuevo lo de la web aunque sea más viejo."""
    import datetime as dt
    t = dt.datetime.fromisoformat(T.now())
    utc = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    assert abs((t - utc).total_seconds()) < 60


def test_footprint_on_real_map():
    """El diseño sobre el satélite: centrado donde se pide, hileras de oeste a este (cabecera al
    norte) y los largos en metros iguales a los del plano."""
    import json
    import math
    d = json.load(open("assets/disenos/CANAS.json", encoding="utf-8"))
    d["head"] = "N"
    fp = T.footprint(d)
    assert {s["kind"] for s in fp} >= {"plot", "borde", "drain"}
    plot = next(s for s in fp if s["kind"] == "plot")
    assert plot["code"] in ("T1", "T2", "T3") and plot["plants"] > 0
    geo = T.default_geo(d, -37.5, -72.3)
    assert geo["bearing"] == 180.0                                  # de la cabecera (norte) al sur
    u0, v0, u1, v1 = T.extent(d)
    lat, lon = T.to_latlon(geo, (u0 + u1) / 2, (v0 + v1) / 2)
    assert abs(lat + 37.5) < 1e-7 and abs(lon + 72.3) < 1e-7      # centrado
    # Hilera 2 queda al este de la 1 (las hileras se numeran de oeste a este)
    _, lon1 = T.to_latlon(geo, 0, 0)
    _, lon2 = T.to_latlon(geo, 0, d.get("row_gap", T.ROW_GAP))
    assert lon2 > lon1
    # largo de la hilera en el mapa = largo del plano
    la, lo = T.to_latlon(geo, 0, 0)
    lb, lo2 = T.to_latlon(geo, u1, 0)
    dist = math.hypot((lb - la) * T.M_LAT, (lo2 - lo) * T.M_LAT * math.cos(math.radians(la)))
    assert abs(dist - u1) < .01
    shapes = T.footprint_geo(dict(d, geo=geo))
    assert len(shapes) == len(fp) and len(shapes[0]["poly"]) == 4
    info = T.plot_info(d, plot)
    assert info["total_plants"] == 146 and info["total_plots"] == 11 and info["reps"] == 11
    out = json.loads(T.footprint_json(json.dumps(d)))
    assert out["bearing"] == 180.0 and out["side"] == -1 and out["geo"] is None


def test_sector_design_blocks_totals_and_trial_plan():
    """Diseño por sectores: cada sector completo es una parcela; plantas = ha × 4.666; el plan
    del ensayo trae cada sector con su equipo y sector."""
    import design_trial as DT
    d = T.normalize({"name": "Bioestimulante por sector", "layout": "sectores",
                     "treatments": [{"code": "T0", "name": "Testigo"}, {"code": "T1", "name": "Bio"}],
                     "reps": [{}, {}]})
    T.set_block(d, {"id": "E4-S3", "nombre": "Equipo 4 · Sector 3", "ha": 2.0}, "T1", 0)
    T.set_block(d, {"id": "E4-S2", "nombre": "Equipo 4 · Sector 2", "ha": 1.5}, "T0", 0)
    T.set_block(d, {"id": "E4-S2", "nombre": "Equipo 4 · Sector 2", "ha": 1.5}, "T0", 1)   # cambia, no duplica
    d = T.normalize(d)
    assert [b["sid"] for b in d["blocks"]] == ["E4-S2", "E4-S3"]
    assert T.totals(d)["T1"]["plants"] == 9332 and T.totals(d)["T0"]["reps"] == {1: 6999}
    p = DT.plan(d)
    assert len(p["parcels"]) == 2
    x = next(v for v in p["parcels"] if v["code"] == "T0")
    assert x["sector"] == "2" and x["irrigation"] == "4" and "Equipo 4 · Sector 2 completo" in x["detail"]
    T.remove_block(d, "E4-S3")
    assert [b["sid"] for b in d["blocks"]] == ["E4-S2"]


def test_variety_trial_links_plantas_design_by_numbers_and_names():
    """Ensayo de variedades («Código 11», «Cascade Harvest»…) y el diseño hecho desde Plantas
    («11», «CH»…, aunque el diseño viejo diga «tratamientos»): todas las variedades se enlazan."""
    import json
    import design_trial as DT
    d = T.normalize(T.from_plant_trial(json.load(open("assets/plantas/NV.json")),
                                       {"Cascade Harvest": "CH", "Wakefield": "W", "Meeker": "M", "Lagorai": "L"}))
    assert d["term"] == "var"
    d["term"] = "trat"                                  # como quedaron los diseños hechos antes
    names = ["Código 11", "Código 31", "Código 24", "Código 55", "Código 81", "Cascade Harvest", "Lagorai",
             "Meeker", "Regina", "Wakefield"]
    vs = [{"id": i + 1, "name": n, "code": "", "treatment": None, "rep": None} for i, n in enumerate(names)]
    m = DT.parcel_map(d, "NV", vs, {})
    assert {k[0] for k in m} == {t["code"] for t in d["treatments"]}
    assert DT.find_design([dict(d, name="Otro nombre", **{"from": "asset:NV"})], "NV", "Nuevas variedades")
