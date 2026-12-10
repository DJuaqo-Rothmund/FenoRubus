"""Vista previa › Datos: mediciones de la temporada (promedios por tratamiento) y rendimiento."""
from __future__ import annotations

from kivy.factory import Factory
from kivy.metrics import dp
from kivymd.uix.label import MDLabel
from ui import theme
from ui.theme import c
from ui.common import app, fast_clear

GREEN = "#1F3B2D"


def _num(v):
    try:
        return float(str(v).replace(",", ".").strip())
    except (TypeError, ValueError):
        return None


def _fmt(v: float) -> str:
    return (f"{v:,.2f}".rstrip("0").rstrip(".") if abs(v) < 100 else f"{v:,.1f}").replace(",", "X").replace(".", ",").replace("X", ".")


def measure_summary(db, measure: dict, season: int) -> dict:
    """{"n", "first", "last", "cols": {col: {"all": prom, "trat": {T: prom}}}} de una planilla."""
    entries = [e for e in db.list_entries(measure["id"], season=season)
               if e.get("path") or any(str(v).strip() for v in e["data"].values())]
    dates = sorted((e.get("taken_on") or e["created_at"])[:10] for e in entries)
    out = {"n": len(entries), "first": dates[0] if dates else "", "last": dates[-1] if dates else "", "cols": {}}
    if measure["kind"] != "table":
        return out
    vmap = {v["id"]: v for v in db.list_varieties(include_archived=True)}
    for col in measure["columns"]:
        vals, by_t = [], {}
        for e in entries:
            x = _num(e["data"].get(col))
            if x is None:
                continue
            vals.append(x)
            v = vmap.get(e["variety_id"]) or {}
            t = v.get("treatment")
            if t is not None and t >= 0:
                by_t.setdefault(t, []).append(x)
        if vals:
            out["cols"][col] = {"all": sum(vals) / len(vals), "n": len(vals),
                                "trat": {t: sum(xs) / len(xs) for t, xs in sorted(by_t.items())}}
    return out


def fill(box):
    a = app()
    db = a.db
    fast_clear(box)

    def cap(text, color=None, style="Caption"):
        return MDLabel(text=text, markup=True, font_style=style, adaptive_height=True,
                       theme_text_color="Custom", text_color=c(color or theme.MUTED))

    k = Factory.PaperCard()
    k.add_widget(Factory.SectionLabel(text="MEDICIONES DE LA TEMPORADA"))
    measures = db.list_measures()
    if not measures:
        k.add_widget(cap("Aún no hay mediciones. Se agregan en la pestaña Datos."))
    names = db.treatment_names() if db.is_trial else {}
    d = lambda s: f"{s[8:10]}-{s[5:7]}-{s[:4]}" if s else ""   # noqa: E731
    for m in measures:
        sm = measure_summary(db, m, a.season)
        k.add_widget(cap(f"[b]{m['name']}[/b]", theme.INK, "Subtitle1"))
        k.add_widget(cap(f"{'Imágenes' if m['kind'] == 'images' else 'Planilla'} · {sm['n']} dato(s)"
                         + (f" · del {d(sm['first'])} al {d(sm['last'])}" if sm["first"] else "")))
        for col, st in sm["cols"].items():
            line = f"{col}: promedio [b]{_fmt(st['all'])}[/b]"
            if st["trat"]:
                line += " · " + " · ".join(f"T{t}{(' ' + names[t]) if names.get(t) and len(names[t]) < 14 else ''} "
                                           f"{_fmt(v)}" for t, v in st["trat"].items())
            k.add_widget(cap(line, theme.INK))
    if measures:
        b = Factory.GhostButton(icon="microsoft-excel", text="Excel de todas las mediciones")
        from ui.measures_ui import export_measures_xlsx
        b.bind(on_release=lambda *_: export_measures_xlsx([m["id"] for m in measures]))
        k.add_widget(b)
    box.add_widget(k)

    if (getattr(a, "workspace", None) or {}).get("profile") == "predio":
        return
    from ui.data_tab import harvest_site
    k2 = Factory.PaperCard()
    k2.add_widget(Factory.SectionLabel(text="RENDIMIENTO"))
    s = harvest_site(a.workspace)
    if s is None:
        k2.add_widget(cap("Este ensayo no está en el Calendario de cosecha (se agrega desde la pestaña Datos)."))
        box.add_widget(k2)
        return
    import cosecha as K
    from ui.cosecha_ui import YieldChart, design_of
    des = design_of(s)
    pl = K.plants_of(s, des)
    ser = K.harvest_series(s, des)
    if not ser:
        k2.add_widget(cap("Aún no hay kilos anotados."))
        box.add_widget(k2)
        return
    last = ser[-1]
    k2.add_widget(cap(f"Acumulado: [b]{_fmt(last['acc_kg'])} kg[/b]"
                      + (f" · [b]{_fmt(last['acc_kg_ha'])} kg/ha[/b]" if last["acc_kg_ha"] is not None else "")
                      + f" · {len(ser)} cosecha(s)", GREEN, "Subtitle1"))
    acc = {}
    for r in ser:
        for code, v in r["trat"].items():
            acc[code] = v
    from ui.plantas_ui import ic
    for code, v in acc.items():
        col = pl["colors"].get(code) or "#6E7E75"
        k2.add_widget(cap(f"{ic('square-rounded', col, 12)} [b]{code}[/b] {pl['names'].get(code, '')}: "
                          f"{_fmt(v['acc_kg'])} kg" + (f" · {_fmt(v['acc_kg_ha'])} kg/ha" if v["acc_kg_ha"] is not None else ""),
                          theme.INK))
    k2.add_widget(YieldChart(series=ser, plants=pl, mode="acc", color=s["color"], size_hint_y=None, height=dp(200)))
    k2.add_widget(cap("kg/ha acumulados por fecha · línea gruesa = todo el ensayo"))
    box.add_widget(k2)
