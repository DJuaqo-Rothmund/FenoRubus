import datetime as dt

import cosecha as K


D = dt.date


def test_window_and_status():
    s = K.new_site("Bloqueadores")
    assert K.status(s, D(2026, 12, 9))["kind"] == "none"
    K.add_pass(s, "2026-12-09")
    assert K.next_window(s) == (D(2026, 12, 11), D(2026, 12, 12))       # 2 a 3 días después
    assert K.status(s, D(2026, 12, 9))["kind"] == "wait"
    assert K.status(s, D(2026, 12, 10))["kind"] == "soon"                # mañana
    st = K.status(s, D(2026, 12, 11))
    assert st["kind"] == "due" and "hoy o mañana" in st["text"]
    assert K.status(s, D(2026, 12, 12))["kind"] == "due"
    assert K.status(s, D(2026, 12, 13))["kind"] == "late"
    # se confirma la pasada (el 12): la próxima se calcula desde ahí
    K.add_pass(s, D(2026, 12, 12))
    assert K.next_window(s) == (D(2026, 12, 14), D(2026, 12, 15))
    # anotar dos veces el mismo día no la repite; borrar la última vuelve a la anterior
    K.add_pass(s, "2026-12-12")
    assert len(K.pass_dates(s)) == 2
    K.remove_pass(s, s["passes"][-1]["uid"])
    assert K.last_pass(s) == D(2026, 12, 9)


def test_month_marks_and_grid():
    a = K.new_site("A", "#C0392B")
    b = K.new_site("B", "#2E86C1", every_min=3, every_max=4)
    K.add_pass(a, "2026-12-01")
    K.add_pass(a, "2026-12-04")
    K.add_pass(b, "2026-12-30")
    m = K.month_marks([a, b], 2026, 12)
    assert ("{}".format(a["uid"]), "pass") in m[D(2026, 12, 4)]
    assert (a["uid"], "next") in m[D(2026, 12, 6)] and (a["uid"], "next") in m[D(2026, 12, 7)]
    assert D(2027, 1, 2) not in m                                       # fuera del mes
    weeks = K.month_grid(2026, 12)
    assert weeks[0][0] is None and weeks[0][1] == D(2026, 12, 1)       # 1 de dic 2026 = martes
    assert all(len(w) == 7 for w in weeks)


def test_merge_keeps_passes_from_both():
    s = K.new_site("A")
    K.add_pass(s, "2026-12-01")
    phone = K.normalize(dict(s, passes=[dict(p) for p in s["passes"]]))
    web = K.normalize(dict(s, passes=[dict(p) for p in s["passes"]]))
    K.add_pass(phone, "2026-12-03")
    K.add_pass(web, "2026-12-04")
    web["name"] = "A (renombrado)"
    web["updated"] = K.now()
    m = K.merge(phone, web)
    assert [p["date"] for p in m["passes"] if not p["deleted"]] == ["2026-12-01", "2026-12-03", "2026-12-04"]
    assert m["name"] == "A (renombrado)"
    # un borrado gana sobre la versión vieja de la misma pasada
    K.remove_pass(phone, phone["passes"][0]["uid"])
    m = K.merge(phone, web)
    assert K.pass_dates(m)[0] == D(2026, 12, 3)


def test_map_flags_by_sector():
    plan = {"name": "El Amanecer", "sectors": [{"id": "E2-S4", "equipo": 2, "sector": 4}]}
    s = K.new_site("Bloqueadores", "#C0392B", place="El Amanecer", riego="2", sector="4")
    K.add_pass(s, "2026-12-09")
    assert K.map_flags([s], plan, today=D(2026, 12, 9)) == {}                  # aún falta
    assert K.map_flags([s], plan, today=D(2026, 12, 10)) == {"E2-S4": [("Bloqueadores · mañana", "#C0392B")]}
    assert K.map_flags([s], plan, today=D(2026, 12, 11))["E2-S4"][0][0].endswith("toca hoy")


def test_store_sync_with_drive(tmp_path):
    """Dos teléfonos anotan pasadas distintas del mismo ensayo: tras sincronizar, ambos las tienen."""
    from test_core import FakeDrive, _device
    fake = FakeDrive()
    cel, *_ = _device(tmp_path, "cel", fake)
    pc, *_ = _device(tmp_path, "pc", fake)
    a = K.Store(str(tmp_path / "a"))
    b = K.Store(str(tmp_path / "b"))
    s = K.new_site("Cañas", place="El Amanecer")
    K.add_pass(s, "2026-12-01")
    a.save(s)
    assert a.sync(cel.drive)["subidos"] == 1
    assert b.sync(pc.drive)["bajados"] == 1
    sb = b.get(s["uid"])
    K.add_pass(sb, "2026-12-03")
    b.save(sb)
    sa = a.get(s["uid"])
    K.add_pass(sa, "2026-12-04")
    a.save(sa)
    b.sync(pc.drive)
    a.sync(cel.drive)
    b.sync(pc.drive)
    want = [D(2026, 12, 1), D(2026, 12, 3), D(2026, 12, 4)]
    assert K.pass_dates(a.get(s["uid"])) == want and K.pass_dates(b.get(s["uid"])) == want
    # borrar el ensayo en uno lo borra en el otro
    a.delete(s["uid"])
    a.sync(cel.drive)
    b.sync(pc.drive)
    assert b.get(s["uid"]) is None


def test_morning_notification(tmp_path, monkeypatch):
    """El aviso de la mañana: solo si a algún ensayo le toca (o va atrasado); la alarma diaria
    queda programada mientras haya pasadas recientes."""
    base = str(tmp_path / "cosecha")
    st = K.Store(str(tmp_path / "cosecha" / "frambuesa"))
    a = K.new_site("Bloqueadores", rows="250-265")
    K.add_pass(a, "2026-12-09")
    b = K.new_site("Cañas")
    K.add_pass(b, "2026-12-07")
    st.save(a)
    st.save(b)
    sites = K.all_sites(base)
    assert len(sites) == 2
    assert K.harvest_message(sites, D(2026, 12, 8)) is None                  # nada toca el 8
    t, body = K.harvest_message(sites, D(2026, 12, 10))                      # Cañas toca el 9-10
    assert "hoy toca" in t and "Cañas" in body and "Mañana: Bloqueadores" in body
    t, body = K.harvest_message(sites, D(2026, 12, 14))
    assert "(2 ensayos)" in t and "atrasada" in body
    # alarma: hoy a la hora elegida si aún no pasa; si no, mañana
    assert K.next_alarm(dt.datetime(2026, 12, 10, 6, 0), 7) == dt.datetime(2026, 12, 10, 7, 0)
    assert K.next_alarm(dt.datetime(2026, 12, 10, 7, 0), 7) == dt.datetime(2026, 12, 11, 7, 0)
    assert K.apply_alarm(dt.datetime(2026, 12, 10, 8, 0), base) == dt.datetime(2026, 12, 11, 7, 0)
    K.save_settings({"enabled": False, "hour": 7, "minute": 0}, base)
    assert K.apply_alarm(dt.datetime(2026, 12, 10, 8, 0), base) is None       # apagado
    K.save_settings({"enabled": True, "hour": 6, "minute": 0}, base)
    assert K.apply_alarm(dt.datetime(2027, 3, 1, 8, 0), base) is None         # sin pasadas recientes
    sent = []
    import notifications as N
    monkeypatch.setattr(N, "notify", lambda t, m, notif_id=None: sent.append((t, notif_id)))
    assert K.fire(dt.datetime(2026, 12, 10, 6, 0), base) is True
    assert sent and sent[0][1] == N.HARVEST_NOTIFICATION_ID
    assert K.fire(dt.datetime(2026, 12, 8, 6, 0), base) is False


def test_harvest_weight_and_yield():
    """Kilos por pasada a distintos niveles → kg/ha con las plantas del diseño (4.666 pl/ha)."""
    import json
    import trial_design as T
    d = T.normalize(json.load(open("assets/disenos/CANAS.json", encoding="utf-8")))   # 146 plantas por tratamiento
    s = K.new_site("Cañas", design=d["uid"])
    p1 = K.add_pass(s, "2026-12-01")
    p2 = K.add_pass(s, "2026-12-04")
    p3 = K.add_pass(s, "2026-12-07")
    K.set_pass_kg(s, p1["uid"], "total", kg="43,8")                          # todo el ensayo (438 plantas)
    K.set_pass_kg(s, p2["uid"], "trat", kg_by={"T1": 14.6, "T2": 7.3, "T3": "2,92"})
    K.set_pass_kg(s, p3["uid"], "parcela", kg_by={"T1|0": 1.3, "T1|1": 1.3, "T2|0": 1.0})
    s = K.normalize(s)
    ser = K.harvest_series(s, d)
    assert [r["date"] for r in ser] == ["2026-12-01", "2026-12-04", "2026-12-07"]
    assert ser[0]["kg"] == 43.8 and ser[0]["kg_ha"] == round(43.8 / 438 * 4666, 1)
    assert ser[1]["trat"]["T1"]["kg_ha"] == round(14.6 / 146 * 4666, 1)          # 466,6 kg/ha
    assert ser[2]["trat"]["T1"]["kg"] == 2.6                                       # parcelas sumadas
    plots = K.plants_of(s, d)["parcela"]
    assert ser[2]["parcela"]["T1|0"]["kg_ha"] == round(1.3 / plots["T1|0"] * 4666, 1)
    assert ser[2]["acc_kg"] == round(43.8 + 24.82 + 3.6, 3)
    assert ser[2]["trat"]["T1"]["acc_kg"] == 17.2                                  # 14,6 + 2,6
    csv = K.harvest_csv(s, d)
    assert "Kg/ha" in csv and "tratamiento;T1" in csv and "parcela;T1;Más de 10 cañas/m lineal;Rep. 1" in csv
    # sin diseño: con las plantas anotadas a mano
    s2 = K.new_site("Sin diseño", plants=100)
    q = K.add_pass(s2, "2026-12-02")
    K.set_pass_kg(s2, q["uid"], "total", kg=10)
    assert K.harvest_series(K.normalize(s2), None)[0]["kg_ha"] == 466.6


def test_preload_trials_not_predios():
    wss = [{"profile": "id", "kind": "variedades", "name": "Nuevas variedades", "code": "NV"},
           {"profile": "predio", "kind": "predio", "name": "El Amanecer", "code": "AM"},
           {"profile": "id", "kind": "imagenes", "name": "Bloqueadores solares", "code": "BS"}]
    new = K.preload([], wss)
    assert [s["name"] for s in new] == ["Nuevas variedades", "Bloqueadores solares"]
    assert new[0]["uid"] == "ws-nv" and new[0]["ws"] == "NV"
    # ya están (o uno se borró, o ya había uno con ese nombre): no se repiten
    have = [new[0], {"uid": "ws-bs", "deleted": True}]
    assert K.preload(have, wss) == []
    assert K.preload([K.new_site("bloqueadores solares")], wss)[0]["name"] == "Nuevas variedades"


def test_preload_links_design_of_converted_trial():
    d = {"uid": "dz", "name": "Cañas por metro lineal", "ws": "CPM", "place": "El Amanecer", "sector": "4", "riego": "2",
         "rows": [{"name": "Hilera 669"}, {"name": "Hilera 672"}]}
    new = K.preload([], [{"profile": "id", "kind": "tratamientos", "name": "Cañas (muestreo)", "code": "CPM"}], [d])
    assert new[0]["design"] == "dz" and new[0]["rows"] == "669-672" and new[0]["sector"] == "4"


def test_maybe_pass_window_and_confirm():
    """Posible pasada (jue o vie): la próxima se calcula desde esos días; al confirmar el día
    real, las posibles se borran y vuelve a contar desde la real."""
    import datetime as dt
    s = K.new_site("Cañas", every_min=2, every_max=3)
    K.add_pass(s, "2026-12-07")
    assert K.next_window(s) == (dt.date(2026, 12, 9), dt.date(2026, 12, 10))
    K.add_maybe(s, ["2026-12-10", "2026-12-11"])
    assert K.maybe_dates(s) == [dt.date(2026, 12, 10), dt.date(2026, 12, 11)]
    assert K.pass_dates(s) == [dt.date(2026, 12, 7)]                     # las posibles no cuentan como hechas
    assert K.next_window(s) == (dt.date(2026, 12, 12), dt.date(2026, 12, 14))
    st = K.status(s, dt.date(2026, 12, 9))
    assert st["kind"] == "soon" and "Posible pasada" in st["text"] and st["maybe"]
    assert K.status(s, dt.date(2026, 12, 10))["kind"] == "due"
    assert K.status(s, dt.date(2026, 12, 13))["kind"] == "due"           # ventana estimada desde las posibles
    marks = K.month_marks([s], 2026, 12)
    assert (s["uid"], "maybe") in marks[dt.date(2026, 12, 11)]
    K.add_pass(s, "2026-12-11")                                          # confirmada: se borran las posibles
    assert K.maybe_dates(s) == [] and K.last_pass(s) == dt.date(2026, 12, 11)
    assert K.next_window(s) == (dt.date(2026, 12, 13), dt.date(2026, 12, 14))
    assert K.harvest_series(s, None) == []


def test_off_days_shift_next_pass(tmp_path):
    """Días sin cosecha (domingos y un feriado): no cuentan y la próxima pasada se corre."""
    import datetime as dt
    st = K.Store(str(tmp_path / "c"))
    s = K.new_site("Cañas", every_min=2, every_max=3)
    K.add_pass(s, "2026-12-11")                       # vie
    st.save(s)
    st.all()
    assert K.next_window(s) == (dt.date(2026, 12, 13), dt.date(2026, 12, 14))
    off = st.get_off()
    off["weekdays"] = [6]                             # domingos
    assert K.toggle_off_day(off, "2026-12-14")        # lun feriado
    st.save_off(off)
    assert [x["name"] for x in st.all()] == ["Cañas"]                    # el especial no se lista
    assert K.is_off(dt.date(2026, 12, 13)) and K.is_off(dt.date(2026, 12, 14))
    assert K.next_window(s) == (dt.date(2026, 12, 15), dt.date(2026, 12, 16))
    marks = K.month_marks([s], 2026, 12)
    assert (s["uid"], "next") not in marks.get(dt.date(2026, 12, 13), [])
    assert K.harvest_message([s], dt.date(2026, 12, 13)) is None         # domingo: sin aviso
    assert not K.toggle_off_day(off, "2026-12-14")                       # se quita
    st.save_off(off)
    assert K.next_window(s) == (dt.date(2026, 12, 14), dt.date(2026, 12, 15))
    off["weekdays"] = []
    st.save_off(off)
    assert K.next_window(s) == (dt.date(2026, 12, 13), dt.date(2026, 12, 14))


def test_kg_ha_uses_weighed_plants():
    """Se pesó solo un tratamiento: el kg/ha del ensayo es el de lo pesado (no se diluye en
    todas las plantas del diseño); el acumulado suma los kg/ha de cada pasada."""
    s = K.new_site("NV", trats=[{"code": "R", "name": "Regina"}, {"code": "M", "name": "Maravilla"}], nreps=1,
                   pparc={"R|0": 51, "M|0": 993})
    p = K.add_pass(s, "2026-12-07")
    K.set_pass_kg(s, p["uid"], "trat", kg_by={"R": 0.73})
    ser = K.harvest_series(s, None)
    assert ser[0]["plants"] == 51 and ser[0]["kg_ha"] == ser[0]["trat"]["R"]["kg_ha"] == 66.8
    assert ser[0]["acc_kg_ha"] == 66.8
    p2 = K.add_pass(s, "2026-12-10")
    K.set_pass_kg(s, p2["uid"], "total", kg=10.44)
    ser = K.harvest_series(s, None)
    assert ser[1]["plants"] == 1044 and ser[1]["kg_ha"] == 46.7 and ser[1]["acc_kg_ha"] == 113.4


def test_move_pass():
    s = K.new_site("X")
    a = K.add_pass(s, "2026-12-07")
    K.add_pass(s, "2026-12-09")
    assert not K.move_pass(s, a["uid"], "2026-12-09")            # ya hay una ese día
    assert K.move_pass(s, a["uid"], "2026-12-08")
    assert [d.isoformat() for d in K.pass_dates(s)] == ["2026-12-08", "2026-12-09"]
