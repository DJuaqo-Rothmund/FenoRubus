"""
ui/data_tab.py
==============
Pestaña «Datos» del ensayo: mediciones (planillas e imágenes) con la fecha exacta en que se
tomaron, y el rendimiento (kilos de cada pasada de la máquina, del Calendario de cosecha).
Reemplaza al botón flotante de Mediciones.
"""
from __future__ import annotations

import datetime as _dt
from kivy.factory import Factory
from kivy.metrics import dp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.screen import MDScreen
import phenology as ph
from ui import theme
from ui.theme import c
from ui.common import app, fast_clear

GREEN = "#1F3B2D"


def _long(d: _dt.date) -> str:
    dias = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
    return f"{dias[d.weekday()]} {d.day} de {ph.MESES[d.month - 1]} {d.year}"


def harvest_site(ws: dict | None):
    """El ensayo de este espacio en el Calendario de cosecha (por su código o su nombre)."""
    if not ws:
        return None
    try:
        import cosecha as K
        from ui.cosecha_ui import store
        sites = store().all()
    except Exception:  # noqa: BLE001
        return None
    uid = K.ws_uid(ws.get("code"))
    import unicodedata

    def norm(t):
        return unicodedata.normalize("NFD", str(t or "")).encode("ascii", "ignore").decode().lower().strip()
    return (next((s for s in sites if s["uid"] == uid), None)
            or next((s for s in sites if norm(s["name"]) == norm(ws.get("name"))), None))


class DataTab(MDScreen):
    """Mediciones con fecha exacta + rendimiento."""

    def __init__(self, **kw):
        super().__init__(**kw)
        from kivymd.uix.scrollview import MDScrollView
        sv = MDScrollView(do_scroll_x=False)
        self.box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(12),
                               padding=(dp(16), dp(10), dp(16), dp(24)))
        sv.add_widget(self.box)
        self.add_widget(sv)
        self.day = _dt.date.today()

    # ------------------------------------------------------------------ armado
    def refresh(self):
        a = app()
        if getattr(a, "db", None) is None:
            return
        box = self.box
        fast_clear(box)
        box.add_widget(self._date_card())
        box.add_widget(self._measures_card())
        if (getattr(a, "workspace", None) or {}).get("profile") != "predio":
            box.add_widget(self._yield_card())

    def _card(self, title):
        k = Factory.PaperCard()
        k.add_widget(Factory.SectionLabel(text=title))
        return k

    def _caption(self, text, color=None):
        return MDLabel(text=text, markup=True, font_style="Caption", adaptive_height=True,
                       theme_text_color="Custom", text_color=c(color or theme.MUTED))

    def _date_card(self):
        k = self._card("FECHA DE LOS DATOS")
        row = MDBoxLayout(adaptive_height=True, spacing=dp(8))
        lab = MDLabel(text=f"[b]{_long(self.day)}[/b]" + ("  · hoy" if self.day == _dt.date.today() else ""),
                      markup=True, font_style="Subtitle1", adaptive_height=True, pos_hint={"center_y": .5},
                      theme_text_color="Custom", text_color=c(GREEN))
        row.add_widget(lab)
        b = Factory.GhostButton(icon="calendar-edit", text="Cambiar")
        b.size_hint_x = None
        b.width = dp(120)
        b.bind(on_release=lambda *_: self.pick_day())
        row.add_widget(b)
        k.add_widget(row)
        k.add_widget(self._caption("Lo que anote ahora queda con esta fecha exacta (y en su semana para los informes)."))
        return k

    def pick_day(self):
        from ui.cosecha_ui import pick_day

        def got(d):
            self.day = d
            self.refresh()
        pick_day("Fecha de los datos", got, self.day)

    def _measures_card(self):
        a = app()
        db = a.db
        k = self._card("MEDICIONES")
        week = db.week_for_date(self.day)
        measures = db.list_measures(week["id"])
        if not measures:
            k.add_widget(self._caption("Aún no hay mediciones. Cree una planilla (largo de brotes, cañas por "
                                       "metro, calibre…) o un registro de imágenes."))
        for m in measures:
            tot = db.query_one("SELECT COUNT(*) AS n, MAX(COALESCE(taken_on, substr(created_at,1,10))) AS last "
                               "FROM measure_entries WHERE measure_id=? AND (path IS NOT NULL OR data NOT IN ('', '{}'))",
                               (m["id"],))
            kind = "Imágenes" if m["kind"] == "images" else "Planilla"
            last = (tot or {}).get("last")
            sub = f"{kind} · {tot['n']} dato(s) en total" + (f" · último {last[8:10]}-{last[5:7]}-{last[:4]}" if last else "") \
                + (f" · {m['n']} en la semana de esta fecha" if m["n"] else "")
            btn = Factory.GlassButton(size_hint_y=None, height=dp(62), padding=(dp(14), dp(8)))
            inner = MDBoxLayout(orientation="vertical", spacing=dp(2))
            inner.add_widget(MDLabel(text=f"[b]{m['name']}[/b]", markup=True, font_style="Subtitle1",
                                     theme_text_color="Custom", text_color=c(theme.INK)))
            inner.add_widget(MDLabel(text=sub, font_style="Caption", theme_text_color="Custom",
                                     text_color=c(theme.MUTED)))
            btn.add_widget(inner)
            btn.bind(on_release=lambda _w, m=m: self.open_measure(m))
            k.add_widget(btn)
        bar = MDBoxLayout(adaptive_height=True, spacing=dp(8))
        b1 = Factory.PrimaryButton(text="+ Nueva medición")
        b1.bind(on_release=lambda *_: self.new_measure())
        bar.add_widget(b1)
        if measures:
            b2 = Factory.GhostButton(icon="microsoft-excel", text="Excel")
            b2.bind(on_release=lambda *_: self.export([m["id"] for m in measures]))
            bar.add_widget(b2)
        k.add_widget(bar)
        return k

    def open_measure(self, m):
        a = app()
        week = a.db.week_for_date(self.day)
        a.db.entry_date = self.day.isoformat()
        a.open_measure(m["id"], week["id"])

    def new_measure(self):
        from ui.measures_ui import new_measure_dialog
        new_measure_dialog()

    def export(self, ids):
        from ui.measures_ui import export_measures_xlsx
        export_measures_xlsx(ids)

    def _yield_card(self):
        a = app()
        k = self._card("RENDIMIENTO · COSECHA")
        s = harvest_site(getattr(a, "workspace", None))
        if s is None:
            k.add_widget(self._caption("Este ensayo aún no está en el Calendario de cosecha."))
            b = Factory.GhostButton(icon="calendar-plus", text="Agregar al calendario de cosecha")
            b.bind(on_release=lambda *_: self.add_site())
            k.add_widget(b)
            return k
        import cosecha as K
        from ui.cosecha_ui import design_of
        des = design_of(s)
        pl = K.plants_of(s, des)
        ser = K.harvest_series(s, des)
        n_pass = len([p for p in s["passes"] if not p.get("deleted")])
        last = ser[-1] if ser else None
        fmt = lambda v: f"{v:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")   # noqa: E731
        k.add_widget(MDLabel(
            text=(f"Acumulado: [b]{fmt(last['acc_kg'])} kg[/b]" + (f" · [b]{fmt(last['acc_kg_ha'])} kg/ha[/b]"
                                                                  if last["acc_kg_ha"] is not None else "")
                  if last else "Sin kilos anotados aún"),
            markup=True, font_style="Subtitle1", adaptive_height=True, theme_text_color="Custom",
            text_color=c(GREEN)))
        k.add_widget(self._caption(
            f"{n_pass} pasada(s) de la máquina · {pl['total']} plantas"
            + (f" · {len(pl['trat'])} tratamientos × {len(pl['reps'])} repeticiones" if pl["trat"] else "")))
        if last:
            acc = {}
            for r in ser:
                for code, v in r["trat"].items():
                    acc[code] = v
            from ui.plantas_ui import ic
            for code, v in acc.items():
                col = pl["colors"].get(code) or "#6E7E75"
                k.add_widget(self._caption(f"{ic('square-rounded', col, 12)} [b]{code}[/b] {pl['names'].get(code, '')}: "
                                           f"{fmt(v['acc_kg'])} kg" + (f" · {fmt(v['acc_kg_ha'])} kg/ha"
                                                                       if v["acc_kg_ha"] is not None else ""),
                                           theme.INK))
        bar = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(8))
        b1 = Factory.PrimaryButton(text="Anotar cosecha de esta fecha")
        b1.bind(on_release=lambda *_: self.record(s))
        bar.add_widget(b1)
        b2 = Factory.GhostButton(icon="chart-line", text="Curva y planillas")
        b2.bind(on_release=lambda *_: self.open_site(s))
        bar.add_widget(b2)
        k.add_widget(bar)
        return k

    def record(self, s):
        from ui.cosecha_ui import record_pass
        record_pass(s, self.day, done=lambda *_: self.refresh())

    def open_site(self, s):
        from ui.cosecha_ui import open_site
        open_site(s["uid"])

    def add_site(self):
        import cosecha as K
        from ui.cosecha_ui import store, sync_now
        a = app()
        ws = a.workspace or {}
        n = len(store().all())
        s = K.new_site(ws.get("name") or ws.get("code") or "Ensayo", K.COLORS[n % len(K.COLORS)],
                       uid=K.ws_uid(ws.get("code")), ws=ws.get("code", ""))
        store().save(s)
        sync_now()
        a.toast("Ensayo agregado al Calendario de cosecha")
        self.refresh()
