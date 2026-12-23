"""
ui/design_ui.py
===============
Diseño de ensayos (desde la pantalla de AeonCrop): armar las hileras de un ensayo tramo a
tramo — parcelas de cada tratamiento y repetición, libres, vacíos, chicotes y drenajes — y
sacar el plano «Mapeo en metros» (imagen o PDF). Datos y dibujo en trial_design.py.

* `DesignsHome`  — los diseños (con su miniatura) y «Nuevo ensayo».
* `DesignEditor` — tres pestañas: Hileras (la hilera como una franja de colores y sus tramos),
  Tratamientos (códigos, nombres, colores, repeticiones y ajustes) y Plano (el dibujo final,
  para compartir).
"""
from __future__ import annotations

import os
import threading

from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.factory import Factory
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.properties import ListProperty, ObjectProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.image import Image
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivymd.uix.boxlayout import MDBoxLayout

import trial_design as T
from ui import theme
from ui.common import confirm, form_dialog
from ui.plantas_ui import (PlRow, PlScreen, app, buttons, card, field, ic, lbl, pill, pills_row, section,
                           swatch, _num, _screen)
from ui.theme import c

GREEN = "#1F3B2D"
ACCENT = "#2E7D5B"
KINDS = {"plot": "Parcela", "drain": "Drenaje", "libre": "Libre", "vacio": "Vacío", "chicote": "Chicote"}


def F_row_number(name):
    import re
    m = re.search(r"\d+", str(name or ""))
    return int(m.group()) if m else None


def store() -> T.DesignStore:
    from platform_utils import data_subdir
    st = T.DesignStore(data_subdir("disenos"))
    if not _MIGRATED:
        _MIGRATED.append(True)
        try:
            migrate(st)
        except Exception as exc:  # noqa: BLE001 - nunca impedir abrir los diseños
            print("migración de diseños:", exc)
    return st


_MIGRATED: list = []
def migrate(st: T.DesignStore) -> int:
    """Cambios de código pedidos para diseños ya hechos (también en los kilos de la cosecha)."""
    def harvest(d, old, new):
        import cosecha as K
        from ui.cosecha_ui import store as hstore
        hs = hstore()
        for site in hs.all():
            if site.get("design") == d["uid"] or T.norm_name(site.get("name")) == T.norm_name(d.get("name")):
                if K.rename_code(site, old, new):
                    hs.save(site)
    return T.migrate_renames(st, on_renamed=harvest)


def png_texture(d: dict, scale: float = 1.0, legend: bool = True):
    import io
    data = io.BytesIO(T.to_png(d, scale, legend=legend))
    return CoreImage(data, ext="png").texture


# ============================================================================ franja de la hilera
class RowStrip(ButtonBehavior, Widget):
    """La hilera como una franja horizontal (cabecera a la izquierda): cada tramo con su color y
    su largo real. El tramo elegido se marca con un borde."""
    design = ObjectProperty(None, allownone=True)
    row = ObjectProperty(None, allownone=True)
    selected = ListProperty([])

    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(pos=self.draw, size=self.draw, row=self.draw, selected=self.draw)

    def draw(self, *_):
        self.canvas.clear()
        if not self.row or not self.design:
            return
        d, sp_ = self.design, self.design["spacing"]
        total = max(T.row_length(self.row, sp_), .01)
        x, y, w, h = self.x, self.y, self.width, self.height
        with self.canvas:
            Color(*c("#EDE3D0"))
            RoundedRectangle(pos=(x, y), size=(w, h), radius=[dp(8)])
            pos = T.positions(self.row, sp_)
            for i, (it, (a, b)) in enumerate(zip(self.row["items"], pos)):
                x0, x1 = x + a / total * w, x + b / total * w
                if it["t"] == "plot":
                    rep = d["reps"][min(it["rep"], len(d["reps"]) - 1)]
                    tr = T.treatment(d, it["code"])
                    col = rep["color"] if d["color_by"] == "rep" else (tr["color"] if tr else "#888888")
                    Color(*c(col))
                    RoundedRectangle(pos=(x0 + dp(.6), y + dp(3)), size=(max(dp(1.5), x1 - x0 - dp(1.2)), h - dp(6)),
                                     radius=[dp(3)])
                elif it["t"] == "drain":
                    Color(*c(T.DRAIN_LINE))
                    RoundedRectangle(pos=(x0, y), size=(max(dp(2), x1 - x0), h), radius=[dp(1)])
                elif it["kind"] == "chicote":
                    Color(*c("#B9AA8E"))
                    RoundedRectangle(pos=(x0, y), size=(max(dp(2), x1 - x0), h), radius=[dp(1)])
                elif it["kind"] in ("borde", "sinplanta"):
                    Color(*c(T.BORDE_LINE if it["kind"] == "borde" else "#FFFFFF"))
                    RoundedRectangle(pos=(x0 + dp(.6), y + dp(3)), size=(max(dp(1.5), x1 - x0 - dp(1.2)), h - dp(6)),
                                     radius=[dp(3)])
                if i in self.selected:
                    Color(*c("#1F3B2D"))
                    Line(rounded_rectangle=(x0, y - dp(2), max(dp(4), x1 - x0), h + dp(4), dp(3)), width=dp(1.6))


# ============================================================================ inicio
class DesignsHome(PlScreen):
    def on_pre_enter(self, *_):
        self.title = "Diseño de ensayos"
        self.actions = [["map-outline", lambda x: open_trial_map(), "Mapa de ensayos"],
                        ["cloud-sync-outline", lambda x: self.sync(), "Sincronizar con Drive"]]
        self.refresh()
        # al entrar se trae lo hecho en la web (u otro teléfono) sin tener que tocar sincronizar
        sync_now(lambda *_: self.manager and self.manager.current == self.name and self.refresh())

    def refresh(self):
        body = self.clear()
        head = MDBoxLayout(size_hint_y=None, height=dp(86), spacing=dp(12))
        badge = Widget(size_hint=(None, None), size=(dp(70), dp(70)), pos_hint={"center_y": .5})

        def paint(w, *_):
            w.canvas.clear()
            with w.canvas:
                Color(*c(GREEN))
                RoundedRectangle(pos=w.pos, size=w.size, radius=[dp(20)])
                cols = ["#7FD1AE", "#F2B58C", "#B9B8F0"]
                for i, col in enumerate(cols):            # tres hileras con sus tramos
                    xx = w.x + dp(14) + i * dp(16)
                    for j, (hh, cc) in enumerate(((.30, col), (.06, "#7DB7EC"), (.38, cols[(i + 1) % 3]))):
                        Color(*c(cc))
                        yy = w.y + dp(10) + sum(z for z, _ in ((.30, 0), (.06, 0), (.38, 0))[:j]) * dp(54) + j * dp(2)
                        RoundedRectangle(pos=(xx, yy), size=(dp(10), hh * dp(54)), radius=[dp(3)])
        badge.bind(pos=paint, size=paint)
        head.add_widget(badge)
        txt = MDBoxLayout(orientation="vertical", adaptive_height=True, pos_hint={"center_y": .5})
        txt.add_widget(lbl("Diseño de ensayos", 22, True, GREEN))
        txt.add_widget(lbl("Hileras, tratamientos y repeticiones · el plano listo para compartir", 12.5,
                           False, theme.MUTED))
        head.add_widget(txt)
        body.add_widget(head)
        body.add_widget(buttons([("+  Nuevo ensayo", self.new, "d"), ("Mapa de ensayos", open_trial_map, "g")], height=52))
        body.add_widget(buttons([("Seguimiento GPS · marcar en terreno", open_gps_track, "g")], height=46))
        try:                                           # diseños incluidos (Nuevas variedades 2…)
            from platform_utils import resource_path
            store().add_bundled(resource_path("assets", "disenos"))
        except Exception as exc:  # noqa: BLE001
            print("diseños incluidos:", exc)
        designs = store().all()
        if designs:
            k = card()
            k.add_widget(section("Mis diseños"))
            for d in designs:
                k.add_widget(self._design_row(d))
            body.add_widget(k)
        # desde Plantas: los ensayos con su mapeo hoyo por hoyo
        try:
            import plantas as P
            assets = P.trial_assets()
        except Exception:  # noqa: BLE001
            assets = []
        have = {d.get("from") for d in designs}
        extra = [a for a in assets if a["path"] not in have]
        if extra:
            k = card()
            k.add_widget(section("Desde un ensayo de Plantas"))
            for a in extra:
                item = PlRow(title=f"{a['name']}", subtitle=f"Su mapeo hoyo por hoyo · hileras {', '.join(a['rows'])}",
                             value="Traer ›", swatch=swatch("#C9CFC4"))
                item.bind(on_release=lambda *_, a=a: self.from_plants(a))
                k.add_widget(item)
            body.add_widget(k)
        if not designs:
            body.add_widget(Factory.Muted(
                text="Arme un ensayo nuevo: cuántas hileras, la distancia entre hoyos y las repeticiones. "
                     "Después agrega los tramos de cada hilera (parcelas, drenajes, libres) y la app dibuja el plano."))

    def _design_row(self, d):
        st = [T.row_stats(r, d["spacing"]) for r in d["rows"]]
        box = Factory.PlCard()
        box.padding = (dp(4), dp(6), dp(4), dp(6))
        row = PlRow(title=d["name"], value="Abrir ›", swatch=swatch(theme.readable(GREEN, 3)),
                    subtitle=" · ".join(x for x in (T.location(d), f"{len(d['rows'])} hileras",
                                                    f"{sum(s['plants'] for s in st)} plantas") if x))
        row.bind(on_release=lambda *_: open_editor(d["uid"]))
        box.add_widget(row)
        rows = [r for r in d["rows"] if r["items"]]   # miniatura: las hileras con tramos, como franjas
        if rows:
            longest = max(T.row_length(r, d["spacing"]) for r in rows) or 1
            for r in rows[:6]:
                line_ = MDBoxLayout(size_hint_y=None, height=dp(12), padding=(dp(16), 0, dp(16), 0))
                frac = T.row_length(r, d["spacing"]) / longest
                strip = RowStrip(design=d, row=r, size_hint_x=max(.05, frac))
                strip.bind(on_release=lambda *_: open_editor(d["uid"]))
                line_.add_widget(strip)
                if frac < 1:
                    line_.add_widget(Widget(size_hint_x=1 - frac))
                box.add_widget(line_)
            if len(rows) > 6:
                box.add_widget(lbl(f"   + {len(rows) - 6} hileras más", 11, False, theme.MUTED))
        empty = len(d["rows"]) - len(rows)
        if empty:
            box.add_widget(lbl(f"   {empty} hilera(s) sin tramos todavía", 11, False, theme.MUTED))
        return box

    def new(self):
        from ui.common import pick_dialog
        pick_dialog("¿Cómo es el ensayo?", [
            ("Por hileras", "Parcelas dentro de las hileras (tratamientos o variedades por tramos)", self.new_rows),
            ("Por sectores completos", "Cada sector y equipo de riego es una parcela (p. ej. Equipo 4 · Sector 2 = T1)",
             self.new_sectors)])

    def new_sectors(self):
        from ui.trial_map_ui import predios
        preds = predios()
        if not preds:
            app().toast("No hay predios con mapa de sectores en el teléfono")
            return
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))
        f_name = field("Nombre del ensayo (p. ej. «Bioestimulante por sector»)")
        f_reps = field("¿Cuántas repeticiones?", "2", "int")
        box.add_widget(f_name)
        st = {"p": preds[0]["code"], "term": "trat"}
        pbox = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))
        box.add_widget(pbox)
        box.add_widget(f_reps)

        def draw():
            pbox.clear_widgets()
            pbox.add_widget(section("Predio"))
            pbox.add_widget(pills_row([(x["name"], lambda k=x["code"]: (st.update(p=k), draw()), st["p"] == x["code"], None, GREEN)
                                       for x in preds], 38))
            pbox.add_widget(section("El ensayo compara"))
            pbox.add_widget(pills_row([("Tratamientos", lambda: (st.update(term="trat"), draw()), st["term"] == "trat", 140, GREEN),
                                       ("Variedades", lambda: (st.update(term="var"), draw()), st["term"] == "var", 130, GREEN)], 38))
        draw()

        def ok(_):
            name = f_name.text.strip()
            if not name:
                app().toast("Póngale un nombre al ensayo")
                return False
            d = T.new_design(name, st["p"], .7, 0)
            d.update(layout="sectores", term=st["term"],
                     reps=[{} for _ in range(max(1, min(6, _num(f_reps.text, int) or 1)))])
            d = store().save(T.normalize(d))
            open_editor(d["uid"], tab="trat")
        form_dialog("Nuevo ensayo por sectores", box, ok, ok_text="CREAR")

    def new_rows(self):
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))
        f_name = field("Nombre del ensayo (p. ej. «La Esperanza LE2»)")
        f_place = field("Lugar o predio (opcional)")
        f_sector = field("Sector (opcional)")
        f_riego = field("Equipo de riego (opcional)")
        f_rows = field("¿Cuántas hileras?", "2", "int")
        f_sp = field("Distancia entre hoyos (m)", "0,35")
        f_reps = field("¿Cuántas repeticiones?", "2", "int")
        for w in (f_name, f_place, f_sector, f_riego, f_rows, f_sp, f_reps):
            box.add_widget(w)
        opts = {"term": "var", "unit": "plantas", "head": ""}
        box.add_widget(_choice_block(opts))

        def ok(_):
            name = f_name.text.strip()
            if not name:
                app().toast("Póngale un nombre al ensayo")
                return False
            n = max(1, min(30, _num(f_rows.text, int) or 1))
            d = T.new_design(name, f_place.text.strip(), _num(f_sp.text) or .35, n)
            d["reps"] = [{} for _ in range(max(1, min(6, _num(f_reps.text, int) or 1)))]
            d.update(sector=f_sector.text.strip(), riego=f_riego.text.strip())
            d.update(term=opts["term"], unit=opts["unit"], per_polin=opts.get("per_polin", T.PER_POLIN),
                     head=opts.get("head", ""))
            d = store().save(T.normalize(d))
            open_editor(d["uid"], tab="trat")
        form_dialog("Nuevo ensayo", box, ok, ok_text="CREAR")

    def from_plants(self, a):
        import json
        old = next((d for d in store().all() if d.get("from") == a["path"]), None)
        if old:                                    # ya traído: se abre el mismo
            open_editor(old["uid"], tab="plano")
            return
        try:
            with open(a["path"], encoding="utf-8") as f:
                trial = json.load(f)
            d = T.from_plant_trial(trial, {"Cascade Harvest": "CH", "Wakefield": "W", "Meeker": "M", "Lagorai": "L"})
            d["from"] = a["path"]
            if d.get("place") == "AM":
                d["place"] = "El Amanecer"
            d = store().save(d)
        except Exception as exc:  # noqa: BLE001
            app().toast(f"No se pudo traer: {exc}")
            return
        open_editor(d["uid"], tab="plano")

    def sync(self):
        sync_now(lambda *_: self.refresh(), quiet=False)


def sync_now(done=None, quiet=True):
    """Junta los diseños con Drive (en segundo plano)."""
    a = app()

    def work():
        msg = None
        try:
            import crops
            from drive_backup import DriveBackup
            from ui.plantas_ui import db as plant_db
            drv = DriveBackup(plant_db(), crop=crops.current())     # la misma cuenta que Plantas
            if not drv.enabled or not drv.available:
                msg = "Conecte su cuenta de Google en Ajustes para guardar los diseños en Drive."
            else:
                st = store()
                r = st.sync(drv)
                if r.get("bajados") and migrate(st):     # lo bajado de Drive, con los códigos nuevos
                    st.sync(drv)
                msg = f"Diseños al día · {r['subidos']} subido(s), {r['bajados']} bajado(s)"
        except Exception as exc:  # noqa: BLE001
            msg = f"No se pudo sincronizar: {exc}"
        Clock.schedule_once(lambda *_: (None if quiet else a.toast(msg), done and done()))
    threading.Thread(target=work, daemon=True).start()


# ============================================================================ editor
class DesignEditor(PlScreen):
    uid = ""
    tab = "hileras"
    row_i = 0
    sel = -1

    def on_pre_enter(self, *_):
        self.load()

    def on_leave(self, *_):
        old = getattr(self, "_leg", None)
        if old is not None and old.parent is not None:
            old.parent.remove_widget(old)
        sync_now()

    def load(self):
        self.d = store().get(self.uid)
        if self.d is None:
            app().back()
            return
        self.title = self.d["name"]
        self.actions = [["clipboard-arrow-right-outline", lambda x: self.to_trial(), "Convertir en ensayo"],
                        ["pencil-outline", lambda x: self.edit_info(), "Nombre y ajustes"],
                        ["share-variant-outline", lambda x: self.export(), "Compartir el plano"]]
        self.row_i = min(self.row_i, max(0, len(self.d["rows"]) - 1))
        self.refresh()

    def save(self):
        self.d = store().save(T.normalize(self.d))
        self.refresh()

    # ---------------------------------------------------------------- pestañas
    def refresh(self):
        body = self.clear()
        tabs = MDBoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        if T.is_sectors(self.d):            # por sectores: el mapa del predio en vez de hileras y plano
            if self.tab not in ("sectores", "trat"):
                self.tab = "sectores"
            keys = (("sectores", "Sectores"), ("trat", T.term(self.d, True)))
        else:
            if self.tab == "sectores":
                self.tab = "plano"
            keys = (("hileras", "Hileras"), ("trat", T.term(self.d, True)), ("plano", "Plano"))
        for key, text in keys:
            tabs.add_widget(pill(text, lambda k=key: self.go_tab(k), self.tab == key, None, GREEN, 42, 14))
        body.add_widget(tabs)
        {"hileras": self._rows_tab, "trat": self._trat_tab, "plano": self._plan_tab,
         "sectores": self._sectors_tab}[self.tab](body)
        self._legend()

    def go_tab(self, key):
        self.tab = key
        self.refresh()
        self.ids.scroll.scroll_y = 1

    def _legend(self):
        old = getattr(self, "_leg", None)
        if old is not None and old.parent is not None:
            old.parent.remove_widget(old)
        self._leg = None
        if self.tab == "plano" and self.d:
            self._leg = FloatingLegend(self.d)
            self.add_widget(self._leg)

    # ---------------------------------------------------------------- sectores completos
    def _sectors_tab(self, body):
        from kivy.core.window import Window
        from ui.sector_map import SectorMap, load_map
        d = self.d
        plan = load_map(d.get("place") or "AM")
        if not plan:
            body.add_widget(Factory.Muted(text=f"No hay mapa de sectores del predio «{d.get('place')}» en el teléfono."))
            return
        if not d["treatments"]:
            body.add_widget(Factory.Muted(text=f"Primero agregue los {T.term(d, True).lower()} (pestaña de al lado)."))
        k = card()
        k.add_widget(lbl(f"[b]{plan.get('name', d.get('place'))}[/b] · toque un sector para darle su "
                         f"{T.term(d).lower()} y repetición (otra vez, para cambiarlo o quitarlo).", 13))
        cols = {t["code"]: t["color"] for t in d["treatments"]}
        mp = SectorMap(plan, on_select=self.pick_sector, size_hint_y=None, height=max(dp(300), Window.height * .5),
                       zoomable=True)
        mp.satellite = bool(plan.get("geo"))
        mp.fill = {b["sid"]: c(cols.get(b["code"], "#888888"))[:3] for b in d["blocks"]}
        multi = len(d["reps"]) > 1
        mp.fill_text = {b["sid"]: f"{b['code']}{(' · ' + d['reps'][b['rep']]['name']) if multi and b['rep'] < len(d['reps']) else ''}"
                        for b in d["blocks"]}
        k.add_widget(mp)
        body.add_widget(k)
        if not d["blocks"]:
            body.add_widget(Factory.Muted(text="Todavía no hay sectores en el ensayo."))
            return
        tot = T.totals(d)
        k2 = card()
        k2.add_widget(section("Sectores del ensayo"))
        for b in d["blocks"]:
            t = T.treatment(d, b["code"]) or {"color": "#888888", "name": ""}
            line = MDBoxLayout(size_hint_y=None, height=dp(34), spacing=dp(6))
            rn = d["reps"][b["rep"]]["name"] if b["rep"] < len(d["reps"]) else f"Rep. {b['rep'] + 1}"
            line.add_widget(lbl(f"{ic('square-rounded', t['color'], 16)} [b]{b['code']}[/b] · {rn} · {b['name']} · {str(round(b['ha'], 2)).replace('.', ',')} ha", 13))
            line.add_widget(pill("Cambiar", lambda sid=b["sid"]: self.pick_sector(sid), False, 80, GREEN, 30, 12))
            k2.add_widget(line)
        k2.add_widget(lbl("  ·  ".join(f"[b]{code}[/b] {sum(b['ha'] for b in d['blocks'] if b['code'] == code):.2f} ha".replace('.', ',')
                                         for code in tot), 12, False, theme.MUTED))
        body.add_widget(k2)

    def pick_sector(self, sid):
        from ui.sector_map import load_map
        d = self.d
        plan = load_map(d.get("place") or "AM") or {}
        sec = next((x for x in plan.get("sectors", []) if x["id"] == sid), None)
        if sec is None:
            return
        if not d["treatments"]:
            app().toast(f"Primero agregue los {T.term(d, True).lower()}")
            self.go_tab("trat")
            return
        cur = next((b for b in d["blocks"] if b["sid"] == sid), None)
        st = {"code": cur["code"] if cur else d["treatments"][0]["code"], "rep": cur["rep"] if cur else 0}
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))

        def draw():
            box.clear_widgets()
            box.add_widget(lbl(f"{str(sec.get('ha', '')).replace('.', ',')} ha · {sec.get('hileras', '?')} hileras", 12, False, theme.MUTED))
            box.add_widget(section(T.term(d)))
            box.add_widget(pills_row([(f"{t['code']}" + (f" · {t['name']}" if t.get("name") else ""),
                                       lambda code=t["code"]: (st.update(code=code), draw()), st["code"] == t["code"], None,
                                       t["color"]) for t in d["treatments"]], 36))
            if len(d["reps"]) > 1:
                box.add_widget(section("Repetición"))
                box.add_widget(pills_row([(r["name"], lambda i=i: (st.update(rep=i), draw()), st["rep"] == i, None, GREEN)
                                          for i, r in enumerate(d["reps"])], 36))
            if cur:
                box.add_widget(buttons([("Quitar este sector del ensayo", lambda: remove(), "g")], 40))
        dlg = {}

        def remove():
            T.remove_block(self.d, sid)
            if dlg.get("d"):
                dlg["d"].dismiss()
            self.save()

        def ok(_):
            T.set_block(self.d, sec, st["code"], st["rep"])
            self.save()
        draw()
        dlg["d"] = form_dialog(sec.get("nombre") or sid, box, ok, ok_text="GUARDAR")

    # ---------------------------------------------------------------- hileras
    def _rows_tab(self, body):
        d = self.d
        items = [(r["name"].replace("Hilera ", "H"), lambda i=i: self.pick_row(i), i == self.row_i, None, GREEN)
                 for i, r in enumerate(d["rows"])]
        items.append(("+ Hilera", self.add_row, False, 92, ACCENT))
        items.append(("+ Borde", self.add_border, False, 88, "#8E9A82"))
        # cabecera: a la vista, un toque (también en el lápiz)
        hk = MDBoxLayout(size_hint_y=None, height=dp(36), spacing=dp(6))
        hk.add_widget(lbl("[b]Cabecera al[/b]", 13, False, GREEN, size_hint_x=None, width=dp(92)))
        hk.add_widget(pills_row([(n, lambda h=h: self.set_head(h), d["head"] == h, 70, GREEN)
                                 for h, n in (("N", "Norte"), ("S", "Sur"), ("E", "Este"), ("O", "Oeste"))], 34))
        body.add_widget(hk)
        body.add_widget(pills_row(items, 38))
        if not d["rows"]:
            body.add_widget(Factory.Muted(text="Agregue la primera hilera."))
            return
        row = d["rows"][self.row_i]
        st = T.row_stats(row, d["spacing"])
        k = card()
        head = MDBoxLayout(size_hint_y=None, height=dp(30))
        head.add_widget(lbl(row["name"], 18, True, GREEN))
        head.add_widget(lbl(f"[b]{T.fmt_m(st['m'])} m[/b]", 15, False, theme.INK, "right"))
        k.add_widget(head)
        k.add_widget(lbl(f"{st['plants']} plantas · "
                         + (T.polines(st["holes"], d) if d["unit"] == "polines" else f"{st['holes']} hoyos")
                         + (f" · {st['borde']} de borde" if st["borde"] else "")
                         + (f" · {st['empty']} sin planta" if st["empty"] else "")
                         + (f" · {st['free']} libres" if st["free"] else "")
                         + " · la cabecera a la izquierda"
                         + (f" · [b]sector {row['sector'] or d.get('sector') or '—'} · equipo {row['riego'] or d.get('riego') or '—'}[/b]"
                            if row.get("sector") or row.get("riego") else ""), 12.5, False, theme.MUTED))
        strip = RowStrip(design=d, row=row, size_hint_y=None, height=dp(34),
                         selected=[self.sel] if self.sel >= 0 else [])
        k.add_widget(strip)
        k.add_widget(buttons([("‹ Mover", lambda: self.move_row(-1), "g"), ("Mover a…", self.move_row_to, "g"),
                              ("Mover ›", lambda: self.move_row(1), "g")], height=38))
        k.add_widget(buttons([("Nombre y sector", self.rename_row, "g"), ("Duplicar", self.dup_row, "g"),
                              ("Eliminar", self.del_row, "g")], height=38))
        body.add_widget(k)
        # tramos
        k = card()
        k.add_widget(section("Tramos desde la cabecera"))
        pos = T.positions(row, d["spacing"])
        if not row["items"]:
            k.add_widget(Factory.Muted(text="Sin tramos todavía. Agregue parcelas, drenajes o libres con los "
                                            "botones de abajo, en orden desde la cabecera."))
        for i, (it, (a, b)) in enumerate(zip(row["items"], pos)):
            k.add_widget(self._item_row(i, it, a, b))
        body.add_widget(k)
        body.add_widget(buttons([("+ Parcela", lambda: self.edit_item(None, "plot"), "d"),
                                 ("+ Drenaje", lambda: self.edit_item(None, "drain"), "g")], height=48))
        body.add_widget(buttons([("+ Borde", lambda: self.edit_item(None, "borde"), "g"),
                                 ("+ Sin planta", lambda: self.edit_item(None, "sinplanta"), "g")], height=44))
        body.add_widget(buttons([("+ Libre / vacío", lambda: self.edit_item(None, "gap"), "g"),
                                 ("+ Chicote", lambda: self.edit_item(None, "chicote"), "g")], height=44))

    def _item_row(self, i, it, a, b):
        d = self.d
        where = f"de {T.fmt_m(a)} a {T.fmt_m(b)} m"
        if it["t"] == "plot":
            tr = T.treatment(d, it["code"]) or {"name": "", "color": "#888888"}
            rep = d["reps"][min(it["rep"], len(d["reps"]) - 1)]
            col = rep["color"] if d["color_by"] == "rep" else tr["color"]
            title = f"{it['code']}" + (f"  ·  {tr['name']}" if tr["name"] else "")
            sub = f"{it['plants']} plantas · {self._size(it['holes'])} · {where}"
            if it.get("note"):
                sub = f"{it['note']} · {self._size(it['holes'])} · {where}"
            value = rep["name"]
        elif it["t"] == "drain":
            col, title = T.DRAIN_LINE, f"Drenaje{' chico' if it['small'] else ''}"
            sub, value = where, f"{T.fmt_m(it['m'])} m"
        else:
            col = {"chicote": "#B9AA8E", "borde": T.BORDE_LINE, "sinplanta": "#FFFFFF"}.get(it["kind"], "#D8CBB2")
            title = {"borde": "Borde · fuera del estudio", "sinplanta": "Sin planta"}.get(it["kind"], T.GAP_NAMES[it["kind"]])
            sub = where
            value = (f"{it['holes']} plantas" if it["kind"] == "borde" and d["unit"] != "polines"
                     else f"{it['holes']} hoyos" if it["kind"] in ("vacio", "chicote")
                     else self._size(it["holes"]))
        r = PlRow(title=title, subtitle=sub, value=value, swatch=swatch(col), h=58, value_w=84)
        r.bind(on_release=lambda *_: self.edit_item(i))
        return r

    def _size(self, holes):
        return T.polines(holes, self.d) if self.d["unit"] == "polines" else f"{holes} hoyos"

    def pick_row(self, i):
        self.row_i, self.sel = i, -1
        self.refresh()

    def set_head(self, h):
        """Hacia dónde queda la cabecera (un toque de nuevo la quita)."""
        self.d["head"] = "" if self.d["head"] == h else h
        self.save()

    def move_row(self, step):
        """La hilera elegida cambia de lugar (izquierda / derecha en el plano)."""
        rows, i = self.d["rows"], self.row_i
        j = i + step
        if not rows or not 0 <= j < len(rows):
            return
        rows[i], rows[j] = rows[j], rows[i]
        self.row_i = j
        self.save()

    def move_row_to(self):
        from ui.common import pick_dialog
        rows, i = self.d["rows"], self.row_i
        if len(rows) < 2:
            return

        def go(j):
            r = rows.pop(i)
            rows.insert(j, r)
            self.row_i = j
            self.save()
        opts = [(f"{n + 1}.º lugar" + (" (primera)" if n == 0 else " (última)" if n == len(rows) - 1 else ""),
                 f"Donde está «{rows[n]['name']}»" if n != i else "Donde está ahora", lambda n=n: go(n))
                for n in range(len(rows)) if n != i]
        pick_dialog(f"Mover «{rows[i]['name']}» a…", opts)

    def add_row(self):
        n = len(self.d["rows"]) + 1
        self.d["rows"].append({"name": f"Hilera {n}", "items": []})
        self.row_i, self.sel = n - 1, -1
        self.save()

    def add_border(self):
        """Hilera borde (fuera del estudio) a la izquierda o derecha de la elegida, con su largo."""
        d = self.d
        sp = d["spacing"]
        longest = max((T.row_length(r, sp) for r in d["rows"]), default=0)
        cur = d["rows"][self.row_i] if d["rows"] else None
        n0 = F_row_number(cur["name"]) if cur else None
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))
        box.add_widget(lbl("Una hilera completa de borde (fuera del estudio). Por defecto, del largo de la hilera "
                           "más larga; puede anotar otro largo.", 12, False, theme.MUTED))
        f_name = field("Nombre (con su número real, p. ej. Hilera 668)", "")
        unit_pol = d["unit"] == "polines"
        f_len = field("Largo en polines" if unit_pol else "Largo en metros",
                      (T.fmt_m(longest / (sp * d["per_polin"])) if unit_pol else T.fmt_m(longest)) if longest else "")
        box.add_widget(f_name)
        box.add_widget(f_len)
        side = {"v": "der"}
        sel = MDBoxLayout(size_hint_y=None, height=dp(38))

        def draw_side():
            sel.clear_widgets()
            sel.add_widget(pills_row([("A la izquierda", lambda: (side.update(v="izq"), draw_side()), side["v"] == "izq", None, GREEN),
                                      ("A la derecha", lambda: (side.update(v="der"), draw_side()), side["v"] == "der", None, GREEN)], 34))
        draw_side()
        if cur:
            box.add_widget(lbl(f"Junto a {cur['name']}:", 12, False, theme.MUTED))
            box.add_widget(sel)

        def ok(_):
            from ui.plantas_ui import _num
            v = _num(f_len.text)
            meters = (v * sp * d["per_polin"] if unit_pol else v) if v else None
            row = T.border_row(d, f_name.text.strip() or "Borde", meters)
            i = self.row_i + (1 if side["v"] == "der" else 0) if d["rows"] else 0
            d["rows"].insert(i, row)
            self.row_i, self.sel = i, -1
            self.save()
            app().toast(f"{row['name']}: borde de {T.fmt_m(T.row_length(row, sp))} m")
        form_dialog("Hilera borde", box, ok, ok_text="AGREGAR")

    def rename_row(self):
        row = self.d["rows"][self.row_i]
        f = field("Nombre de la hilera", row["name"])
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))
        box.add_widget(f)
        box.add_widget(lbl("Si esta hilera está en otro sector o equipo de riego que el resto del ensayo, "
                           "anótelo aquí (vacío = los del ensayo: "
                           + (T.location(dict(self.d, rows=[])) or "sin anotar") + ").", 12, False, theme.MUTED))
        two = MDBoxLayout(size_hint_y=None, height=dp(56), spacing=dp(8))
        f_se = field("Sector de esta hilera", row.get("sector", ""), "int")
        f_eq = field("Equipo de riego", row.get("riego", ""), "int")
        two.add_widget(f_se)
        two.add_widget(f_eq)
        box.add_widget(two)
        all_rows = {"on": False}
        if self.row_i < len(self.d["rows"]) - 1:
            def tog():
                all_rows["on"] = not all_rows["on"]
                b.selected = all_rows["on"]
            b = pill("Aplicar también a las hileras siguientes", tog, False, None, ACCENT, 34, 12)
            box.add_widget(b)

        def ok(_):
            row["name"] = f.text.strip() or row["name"]
            targets = self.d["rows"][self.row_i:] if all_rows["on"] else [row]
            for r in targets:
                r["sector"], r["riego"] = f_se.text.strip(), f_eq.text.strip()
            self.save()
        form_dialog("Hilera: nombre, sector y equipo", box, ok)

    def dup_row(self):
        import copy
        row = copy.deepcopy(self.d["rows"][self.row_i])
        row["name"] = f"Hilera {len(self.d['rows']) + 1}"
        self.d["rows"].insert(self.row_i + 1, row)
        self.row_i += 1
        self.save()
        app().toast("Hilera duplicada: cambie lo que sea distinto")

    def del_row(self):
        row = self.d["rows"][self.row_i]

        def go():
            self.d["rows"].pop(self.row_i)
            self.row_i = max(0, self.row_i - 1)
            self.save()
        confirm("Eliminar hilera", f"¿Eliminar «{row['name']}» con sus {len(row['items'])} tramos?", [("Eliminar", go)])

    # ---------------------------------------------------------------- un tramo
    def edit_item(self, idx, kind=None):
        """Agregar (idx None) o corregir un tramo. Para parcelas: tratamiento, repetición, hoyos
        y plantas contadas (si se deja vacío = todos los hoyos con planta)."""
        d = self.d
        row = d["rows"][self.row_i]
        it = dict(row["items"][idx]) if idx is not None else None
        if it is None:
            last = next((x for x in reversed(row["items"]) if x["t"] == "plot"), None)
            if kind == "plot":
                it = {"t": "plot", "code": (last or {}).get("code") or (d["treatments"][0]["code"] if d["treatments"] else ""),
                      "rep": (last or {}).get("rep", 0),
                      "holes": d["per_polin"] if d["unit"] == "polines" else "", "plants": ""}   # 1 polín
            elif kind == "drain":
                it = {"t": "drain", "m": 2.0, "small": False}
            else:
                it = {"t": "gap", "kind": kind if kind in ("chicote", "borde", "sinplanta") else "vacio",
                      "holes": d["per_polin"] if d["unit"] == "polines" else 2}      # en polines: 1 polín
        self.sel = idx if idx is not None else -1
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(8))
        state = dict(it)
        if it["t"] == "plot":
            box.add_widget(section(T.term(d)))
            holder = MDBoxLayout(orientation="vertical", adaptive_height=True)

            def trat_pills():
                holder.clear_widgets()
                its = [(t["code"], lambda code=t["code"]: (state.update(code=code), trat_pills()),
                        state.get("code") == t["code"], None, t["color"]) for t in d["treatments"]]
                its.append(("+ Nuevo", new_trat, False, 86, ACCENT))
                holder.add_widget(pills_row(its, 38))

            def new_trat():
                self._trat_dialog(None, lambda code: (state.update(code=code), trat_pills()))
            trat_pills()
            box.add_widget(holder)
            if len(d["reps"]) > 1:
                box.add_widget(section("Repetición"))
                rh = MDBoxLayout(orientation="vertical", adaptive_height=True)

                def rep_pills():
                    rh.clear_widgets()
                    rh.add_widget(pills_row([(r["name"], lambda i=i: (state.update(rep=i), rep_pills()),
                                              state.get("rep", 0) == i, None, r["color"])
                                             for i, r in enumerate(d["reps"])], 38))
                rep_pills()
                box.add_widget(rh)
            pol = d["unit"] == "polines"
            f_holes = _len_field(d, it.get("holes", ""), "largo de la parcela")
            f_plants = field("Plantas contadas (vacío = todos los hoyos)",
                             "" if it.get("plants") in ("", None) or it.get("plants") == it.get("holes") else it["plants"], "int")
            info = lbl(" ", 12.5, False, theme.MUTED)

            def upd(*_):
                h = _holes(d, f_holes.text)
                info.text = (f"= {h} plantas · {T.fmt_m(h * d['spacing'])} m" if pol else
                             f"= {T.fmt_m(h * d['spacing'])} m (hoyos a {T.fmt_m(d['spacing'])} m)") if h else " "
            f_holes.bind(text=upd)
            upd()
            box.add_widget(f_holes)
            box.add_widget(info)
            box.add_widget(f_plants)
        elif it["t"] == "drain":
            f_m = field("Ancho del drenaje (m)", T.fmt_m(it["m"]))
            box.add_widget(f_m)
            sm = MDBoxLayout(orientation="vertical", adaptive_height=True)

            def small_pills():
                sm.clear_widgets()
                sm.add_widget(pills_row([("Drenaje", lambda: (state.update(small=False), small_pills()), not state["small"], 110, T.DRAIN_LINE),
                                         ("Drenaje chico", lambda: (state.update(small=True), small_pills()), state["small"], 140, T.DRAIN_LINE)], 38))
            small_pills()
            box.add_widget(sm)
        else:
            kh = MDBoxLayout(orientation="vertical", adaptive_height=True)

            def kind_pills():
                kh.clear_widgets()
                kh.add_widget(pills_row([(T.GAP_NAMES[k_], lambda k_=k_: (state.update(kind=k_), kind_pills()),
                                          state["kind"] == k_, 104, "#8D7B5A")
                                         for k_ in ("borde", "sinplanta", "vacio", "libre", "chicote")], 38))
                kh.add_widget(lbl({"borde": ("Plantas que no son de ninguna variedad" if d["term"] == "var" else
                                             "Plantas que no son de ningún tratamiento") + " (bordes del estudio).",
                                   "sinplanta": "Hoyos sin planta: espacio en blanco.",
                                   "vacio": "Separación entre parcelas.", "libre": "Hoyos libres al final de la hilera.",
                                   "chicote": "Cruce o pasillo dentro de la hilera."}[state["kind"]], 12, False, theme.MUTED))
            kind_pills()
            box.add_widget(kh)
            f_h = _len_field(d, it.get("holes", 2), "largo")
            box.add_widget(f_h)
        if idx is not None:
            box.add_widget(buttons([("Subir", lambda: self.move_item(idx, -1), "g"),
                                    ("Bajar", lambda: self.move_item(idx, 1), "g"),
                                    ("Eliminar", lambda: self.del_item(idx), "g")], height=40))

        def ok(_):
            new = dict(state)
            if new["t"] == "plot":
                h = _holes(d, f_holes.text)
                if not h:
                    app().toast("¿Cuántos polines tiene la parcela?" if d["unit"] == "polines" else "¿Cuántos hoyos tiene la parcela?")
                    return False
                if not new.get("code"):
                    app().toast(f"Elija o cree {'la variedad' if d['term'] == 'var' else 'el tratamiento'}")
                    return False
                p = _num(f_plants.text, int)
                new["holes"], new["plants"] = h, min(h, p) if p is not None else h
            elif new["t"] == "drain":
                new["m"] = _num(f_m.text) or 0
            else:
                new["holes"] = _holes(d, f_h.text)
            if idx is None:
                row["items"].append(new)
                self.sel = len(row["items"]) - 1
            else:
                row["items"][idx] = new
            self.save()
        title = {"plot": "Parcela", "drain": "Drenaje", "gap": "Espacio"}[it["t"]]
        self._dlg = form_dialog(("Nueva " if idx is None and it["t"] == "plot" else "Nuevo " if idx is None else "")
                                + title.lower() if idx is None else title, box, ok,
                                ok_text="AGREGAR" if idx is None else "GUARDAR")

    def move_item(self, idx, step):
        items = self.d["rows"][self.row_i]["items"]
        j = idx + step
        if 0 <= j < len(items):
            items[idx], items[j] = items[j], items[idx]
            self.sel = j
        self._close()
        self.save()

    def del_item(self, idx):
        self.d["rows"][self.row_i]["items"].pop(idx)
        self.sel = -1
        self._close()
        self.save()

    def _close(self):
        dlg = getattr(self, "_dlg", None)
        if dlg is not None:
            dlg.dismiss()
            self._dlg = None

    # ---------------------------------------------------------------- tratamientos
    def _trat_tab(self, body):
        d = self.d
        tot = T.totals(d)
        k = card()
        k.add_widget(section(T.term(d, True)))
        if not d["treatments"]:
            k.add_widget(Factory.Muted(text=f"Agregue {'las variedades' if d['term'] == 'var' else 'los tratamientos'}: "
                                            "un código corto para el plano y su nombre completo."))
        for t in d["treatments"]:
            n = tot.get(t["code"], {}).get("plants", 0)
            r = PlRow(title=f"{t['code']}" + (f"  ·  {t['name']}" if t["name"] else ""),
                      subtitle=f"{n} plantas en el ensayo" if n else "Aún sin parcelas",
                      value="Editar", swatch=swatch(t["color"]), h=56, value_w=70)
            r.bind(on_release=lambda *_, t=t: self._trat_dialog(t))
            k.add_widget(r)
        k.add_widget(buttons([(f"+ {T.term(d)}", lambda: self._trat_dialog(None), "d")], height=44))
        body.add_widget(k)
        k = card()
        k.add_widget(section("Repeticiones"))
        for i, rep in enumerate(d["reps"]):
            r = PlRow(title=rep["name"], subtitle={"solid": "Borde continuo", "dashed": "Borde de trazos",
                                                   "dotted": "Borde de puntos"}[rep["style"]],
                      value="Editar", swatch=swatch(rep["color"]), h=52, value_w=70)
            r.bind(on_release=lambda *_, i=i: self._rep_dialog(i))
            k.add_widget(r)
        k.add_widget(buttons([("+ Repetición", self.add_rep, "g")], height=40))
        body.add_widget(k)
        k = card()
        k.add_widget(section("Colores del plano"))
        k.add_widget(pills_row([(f"Por {T.term(d).lower()}", lambda: self.set_color_by("trat"), d["color_by"] == "trat", 150, GREEN),
                                ("Por repetición", lambda: self.set_color_by("rep"), d["color_by"] == "rep", 150, GREEN)], 38))
        k.add_widget(lbl("Por tratamiento: cada variedad con su color y la repetición en el borde. "
                         "Por repetición: cada bloque de un color (como el plano de El Amanecer).",
                         12, False, theme.MUTED))
        body.add_widget(k)

    def _trat_dialog(self, t, done=None):
        d = self.d
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(8))
        f_code = field("Código corto (p. ej. «B11»)", (t or {}).get("code", ""))
        f_name = field("Nombre (p. ej. «SDNB11»)", (t or {}).get("name", ""))
        box.add_widget(f_code)
        box.add_widget(f_name)
        box.add_widget(section("Color"))
        state = {"color": (t or {}).get("color") or T.PALETTE[len(d["treatments"]) % len(T.PALETTE)]}
        ch = MDBoxLayout(orientation="vertical", adaptive_height=True)

        def colors():
            ch.clear_widgets()
            ch.add_widget(pills_row([("•" if state["color"] == col else " ", lambda col=col: (state.update(color=col), colors()),
                                      True, 40, col) for col in T.PALETTE], 38))
        colors()
        box.add_widget(ch)
        if t is not None:
            box.add_widget(buttons([(f"Eliminar {T.term(d).lower()}", lambda: self._del_trat(t), "g")], height=40))

        def ok(_):
            code = f_code.text.strip()
            if not code:
                app().toast("Falta el código")
                return False
            if t is None:
                if T.treatment(d, code):
                    app().toast("Ese código ya existe")
                    return False
                d["treatments"].append({"code": code, "name": f_name.text.strip(), "color": state["color"]})
            else:
                old = t["code"]
                t.update(code=code, name=f_name.text.strip(), color=state["color"])
                if old != code:                    # las parcelas siguen al código nuevo
                    for row in d["rows"]:
                        for it in row["items"]:
                            if it["t"] == "plot" and it["code"] == old:
                                it["code"] = code
                    for b in d.get("blocks") or []:
                        if b["code"] == old:
                            b["code"] = code
            self.d = store().save(T.normalize(d))
            if done:
                done(code)
            else:
                self.refresh()
        nt = T.term(d)
        self._dlg_t = form_dialog((("Nueva " if d["term"] == "var" else "Nuevo ") + nt.lower()) if t is None else nt, box, ok)

    def _del_trat(self, t):
        used = sum(1 for r in self.d["rows"] for it in r["items"] if it["t"] == "plot" and it["code"] == t["code"]) + sum(1 for b in self.d["blocks"] if b["code"] == t["code"])
        if used:
            app().toast(f"Está en {used} parcela(s): cámbielas o elimínelas primero")
            return
        self.d["treatments"] = [x for x in self.d["treatments"] if x is not t]
        if getattr(self, "_dlg_t", None):
            self._dlg_t.dismiss()
        self.save()

    def _rep_dialog(self, i):
        rep = self.d["reps"][i]
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(8))
        f = field("Nombre (p. ej. «Rep. I» o «Bloque 1»)", rep["name"])
        box.add_widget(f)
        box.add_widget(section("Borde en el plano"))
        state = {"style": rep["style"], "color": rep["color"]}
        sh = MDBoxLayout(orientation="vertical", adaptive_height=True)

        def styles():
            sh.clear_widgets()
            sh.add_widget(pills_row([(n, lambda s=s: (state.update(style=s), styles()), state["style"] == s, 104, GREEN)
                                     for s, n in (("solid", "Continuo"), ("dashed", "Trazos"), ("dotted", "Puntos"))], 38))
            sh.add_widget(Widget(size_hint_y=None, height=dp(6)))
            sh.add_widget(pills_row([("•" if state["color"] == col else " ", lambda col=col: (state.update(color=col), styles()),
                                      True, 40, col) for col in T.REP_COLORS + T.PALETTE[:4]], 38))
        styles()
        box.add_widget(sh)
        if len(self.d["reps"]) > 1:
            box.add_widget(buttons([("Eliminar repetición", lambda: self._del_rep(i), "g")], height=40))

        def ok(_):
            rep.update(name=f.text.strip() or rep["name"], **state)
            self.save()
        self._dlg_r = form_dialog("Repetición", box, ok)

    def _del_rep(self, i):
        if any(it["t"] == "plot" and it["rep"] == i for r in self.d["rows"] for it in r["items"]):
            app().toast("Hay parcelas en esta repetición: cámbielas primero")
            return
        self.d["reps"].pop(i)
        for r in self.d["rows"]:
            for it in r["items"]:
                if it["t"] == "plot" and it["rep"] > i:
                    it["rep"] -= 1
        if getattr(self, "_dlg_r", None):
            self._dlg_r.dismiss()
        self.save()

    def add_rep(self):
        self.d["reps"].append({})
        self.save()

    def set_color_by(self, v):
        self.d["color_by"] = v
        self.save()

    # ---------------------------------------------------------------- plano
    def _plan_tab(self, body):
        k = card()
        try:
            tex = png_texture(self.d, 1.0, legend=False)
        except Exception as exc:  # noqa: BLE001
            k.add_widget(lbl(f"No se pudo dibujar: {exc}", 13, False, theme.BERRY))
            body.add_widget(k)
            return
        img = _TapImage(texture=tex, size_hint_y=None, fit_mode="contain")
        img.bind(width=lambda w, *_: setattr(w, "height", w.width * tex.height / max(1, tex.width)))
        img.bind(on_release=lambda *_: open_viewer(self.d))
        k.add_widget(img)
        k.add_widget(lbl("Toque el plano para verlo en grande (pellizque para acercar).", 12, False, theme.MUTED,
                         "center"))
        body.add_widget(k)
        d = self.d
        if d["head"]:
            cab, pie = T.HEADS[d["head"]], T.HEADS[T.OPPOSITE[d["head"]]]
            row = MDBoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
            row.add_widget(pill(f"Desde la cabecera · {cab}", lambda: self.set_flip(False), not d["flip"], None, GREEN, 40))
            row.add_widget(pill(f"Desde el pie · {pie}", lambda: self.set_flip(True), d["flip"], None, GREEN, 40))
            body.add_widget(row)
        else:
            body.add_widget(buttons([("Dar vuelta el plano", lambda: self.set_flip(not d["flip"]), "g"),
                                     ("Orientar…", self.edit_info, "g")], height=42))
        body.add_widget(buttons([("Compartir imagen", lambda: self.export("png"), "d"),
                                 ("PDF", lambda: self.export("pdf"), "g")], height=48))
        wsl = app().workspaces.by_code(d.get("ws") or "") if d.get("ws") else None
        if wsl:
            body.add_widget(Factory.Muted(text=f"Enlazado con el ensayo «{wsl['name']}» ({wsl['code']}): mismos colores y "
                                               "plano en su muestreo y sus datos."))
        body.add_widget(buttons([("Enlazar con un ensayo que ya existe" if not wsl else "Cambiar el enlace",
                                  self.link_dialog, "g")], height=44))
        body.add_widget(buttons([("Actualizar el ensayo de muestreo" if d.get("ws") else "Convertir en ensayo de muestreo",
                                  self.to_trial, "p")], height=46))
        body.add_widget(Factory.Muted(text="El plano se arma solo con los tramos de cada hilera. Las parcelas "
                                           "cortadas por un drenaje o un chicote salen juntas («46 + 98»)."))

    def set_flip(self, on: bool):
        """Ver el plano entrando por el pie (girado 180°) o por la cabecera."""
        self.d["flip"] = bool(on)
        self.save()

    def export(self, kind=None):
        if kind is None:
            from ui.common import pick_dialog
            pick_dialog("Compartir el plano", [
                ("Imagen (PNG)", "Para WhatsApp o una presentación", lambda: self.export("png")),
                ("PDF", "Una hoja, a escala, para imprimir", lambda: self.export("pdf"))])
            return
        from platform_utils import data_subdir
        name = "".join(ch if ch.isalnum() or ch in " ._-," else "-" for ch in self.d["name"]).strip() or "ensayo"
        path = os.path.join(data_subdir("exports"), f"{name} · plano.{kind}")
        try:
            data = T.to_png(self.d, 2.0) if kind == "png" else T.to_pdf(self.d)
            with open(path, "wb") as f:
                f.write(data)
        except Exception as exc:  # noqa: BLE001
            app().toast(f"No se pudo armar el plano: {exc}")
            return
        app().report_actions(path, title="Plano listo", info=f"{os.path.basename(path)} · {len(data) // 1024} KB",
                             viewable=kind == "pdf")

    def link_dialog(self):
        """Enlazar el diseño con un ensayo de muestreo que YA existe, sin cambiar nada del ensayo:
        el diseño anota cuál es su ensayo y qué tratamiento es cuál (se puede afinar después en el
        muestreo › Plano › Ajustar enlace)."""
        import design_trial as DT
        from ui.common import pick_dialog
        a = app()
        wss = [w for w in a.workspaces.list() if w.get("profile") != "predio" and w.get("kind") != "predio"]
        if not wss:
            a.toast("No hay ensayos I+D creados")
            return

        def pick(w):
            try:
                db = a.db if (getattr(a, "workspace", None) or {}).get("code") == w["code"] else a.workspaces.open(w)
                nums = sorted({v["treatment"] for v in db.list_varieties()
                               if v.get("treatment") is not None and v["treatment"] >= 0})
                names = db.treatment_names() if db.is_trial else {}
            except Exception:  # noqa: BLE001
                nums, names = [], {}
            DT.link_to_workspace(self.d, w["code"], nums, names)
            self.save()
            tm = self.d.get("ws_map") or {}
            pairs = ", ".join(f"{c} = T{n}" + (f" {names[n]}" if names.get(n) else "") for c, n in tm.items())
            miss = [t["code"] for t in T.normalize(self.d)["treatments"] if t["code"] not in tm]
            from ui.common import confirm
            confirm(f"Enlazado con «{w['name']}»",
                    "El ensayo no se modificó. " + (f"Tratamientos: {pairs}." if pairs else "")
                    + (f"\nSin pareja: {', '.join(miss)} (ajústelo en Fenología › Plano › Ajustar enlace)." if miss else "")
                    + "\n\nEn su muestreo verá el plano y los colores del diseño.", [("Listo", None)])
        pick_dialog("Enlazar con un ensayo", [(w["name"], f"{w['code']} · {w.get('kind', '')}", lambda w=w: pick(w))
                                             for w in wss],
                    subtitle="Solo se anota el enlace en el diseño: el ensayo y sus registros quedan iguales.")

    def to_trial(self):
        """Crea (o pone al día) el ensayo de la app con las parcelas del diseño: tratamientos,
        repeticiones y el detalle de cada parcela (sin bordes, vacíos ni drenajes)."""
        import design_trial as DT
        a = app()
        p = DT.plan(self.d)
        if not p["parcels"]:
            a.toast("El diseño aún no tiene parcelas de tratamiento")
            return
        wss = a.workspaces
        linked = wss.by_code(self.d.get("ws") or "") if self.d.get("ws") else None
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))
        box.add_widget(lbl(DT.summary(p), 13, True, GREEN))
        trats = ", ".join((f"T{t['num']}" if p["kind"] == "tratamientos" else t["code"])
                          + (f" {t['label'] if p['kind'] == 'tratamientos' else t['name']}" if (t["label"] or t["name"]) else "")
                          for t in p["treatments"][:8])
        box.add_widget(lbl(trats + (" …" if len(p["treatments"]) > 8 else ""), 12, False, theme.MUTED))
        box.add_widget(lbl("Cada parcela lleva su detalle (hileras, metros desde la cabecera y plantas) en sus notas.",
                           12, False, theme.MUTED))
        if linked:
            box.add_widget(lbl(f"Ya existe el ensayo «{linked['name']}» ({linked['code']}): se pondrá al día "
                               "(sin borrar sus registros).", 12.5, True, ACCENT))
            f_name = f_code = None
        else:
            f_name = field("Nombre del ensayo", self.d["name"])
            f_code = field("Código (2 a 4 letras o números)", DT.suggest_code(self.d["name"], wss.codes()))
            box.add_widget(f_name)
            box.add_widget(f_code)

        def ok(_):
            try:
                ws = linked or wss.create("id", p["kind"], f_name.text.strip() or self.d["name"], f_code.text.strip())
            except ValueError as exc:
                a.toast(str(exc))
                return False
            db = wss.open(ws)
            try:
                res = DT.apply(db, p)
            finally:
                if db is not getattr(a, "db", None):
                    try:
                        db.close()
                    except Exception:  # noqa: BLE001
                        pass
            self.d["ws"] = ws["code"]
            self.save()
            sync_now()
            confirm("Ensayo listo", f"«{ws['name']}» ({ws['code']}): {res['parcels']} parcelas con su detalle.",
                    [("Abrir el ensayo", lambda: a.open_workspace(ws["id"]))])
        form_dialog("Convertir en ensayo", box, ok, ok_text="ACTUALIZAR" if linked else "CREAR ENSAYO")

    def edit_info(self):
        d = self.d
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))
        f_name = field("Nombre del ensayo", d["name"])
        f_place = field("Lugar o predio", d.get("place", ""))
        f_sector = field("Sector", d.get("sector", ""))
        f_riego = field("Equipo de riego", d.get("riego", ""))
        f_sp = field("Distancia entre hoyos (m)", T.fmt_m(d["spacing"]))
        f_notes = field("Notas para el plano (opcional)", d.get("notes", ""), multiline=True)
        f_notes.height = dp(90)
        for w in (f_name, f_place, f_sector, f_riego, f_sp, f_notes):
            box.add_widget(w)
        opts = {"term": d["term"], "unit": d["unit"], "per_polin": d["per_polin"], "head": d["head"]}
        box.add_widget(_choice_block(opts))
        box.add_widget(buttons([("Eliminar este diseño", self.delete, "g")], height=40))

        def ok(_):
            d.update(name=f_name.text.strip() or d["name"], place=f_place.text.strip(),
                     sector=f_sector.text.strip(), riego=f_riego.text.strip(),
                     spacing=_num(f_sp.text) or d["spacing"], notes=f_notes.text.strip(), **opts)
            self.title = d["name"]
            self.save()
        self._dlg_i = form_dialog("Ensayo", box, ok)

    def delete(self):
        def go():
            if getattr(self, "_dlg_i", None):
                self._dlg_i.dismiss()
            store().delete(self.uid)
            app().back()
        confirm("Eliminar diseño", f"¿Eliminar «{self.d['name']}»? Se borra también de Drive.", [("Eliminar", go)])


def _holes(d: dict, text: str) -> int:
    """Lo anotado (plantas u hoyos, o polines) → hoyos."""
    v = _num(text) or 0
    return max(0, round(v * d["per_polin"])) if d["unit"] == "polines" else max(0, int(round(v)))


def _len_field(d: dict, holes, what: str):
    if d["unit"] == "polines":
        val = "" if holes in ("", None) else T.fmt_m(round(int(holes) / d["per_polin"], 2))
        return field(f"Polines (1 polín = {d['per_polin']} plantas)", val)
    return field(f"Hoyos o plantas ({what})", holes, "int")


def _choice_block(opts: dict):
    """Variedades o tratamientos · trabajar en plantas o en polines (y plantas por polín)."""
    box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))

    def draw():
        box.clear_widgets()
        box.add_widget(section("El ensayo compara"))
        box.add_widget(pills_row([("Variedades", lambda: (opts.update(term="var"), draw()), opts["term"] == "var", 130, GREEN),
                                  ("Tratamientos", lambda: (opts.update(term="trat"), draw()), opts["term"] == "trat", 140, GREEN)], 38))
        box.add_widget(section("Largos en"))
        box.add_widget(pills_row([("Plantas", lambda: (opts.update(unit="plantas"), draw()), opts["unit"] == "plantas", 110, GREEN),
                                  ("Polines", lambda: (opts.update(unit="polines"), draw()), opts["unit"] == "polines", 110, GREEN)], 38))
        if opts["unit"] == "polines":
            f = field("Plantas entre dos polines", opts.get("per_polin", T.PER_POLIN), "int")
            f.bind(text=lambda w, t: opts.update(per_polin=max(1, _num(t, int) or T.PER_POLIN)))
            box.add_widget(f)
        box.add_widget(section("La cabecera de las hileras queda al"))
        box.add_widget(pills_row([(n, lambda h=h: (opts.update(head=h), draw()), opts.get("head", "") == h, 84, GREEN)
                                  for h, n in (("N", "Norte"), ("S", "Sur"), ("E", "Este"), ("O", "Oeste"),
                                               ("", "No sé"))], 38))
    draw()
    return box


LEGEND_POS = "design_legend_pos"      # (x, y) como fracción de la pantalla


class LegendSwatch(Widget):
    """Muestra de color de la leyenda: relleno claro y borde (continuo, trazos o puntos)."""

    def __init__(self, fill, stroke, style="solid", kind="box", **kw):
        super().__init__(size_hint=(None, None), size=(dp(26), dp(18)), **kw)
        self.f, self.s, self.st, self.kind = fill, stroke, style, kind
        self.bind(pos=self.draw, size=self.draw)

    def draw(self, *_):
        self.canvas.clear()
        x, y, w, h = self.x, self.y, self.width, self.height
        with self.canvas:
            if self.kind == "polin":
                Color(*c("#6B5A3E"))
                RoundedRectangle(pos=(x + dp(4), y + h / 2 - dp(2)), size=(dp(14), dp(4)), radius=[dp(2)])
                return
            if self.kind in ("drain", "chicote"):
                Color(*c(self.f))
                RoundedRectangle(pos=(x, y + h / 2 - dp(4)), size=(w, dp(8)), radius=[dp(2)])
                return
            Color(*c(self.f))
            RoundedRectangle(pos=(x, y), size=(w, h), radius=[dp(5)])
            Color(*c(self.s))
            if self.st == "solid":
                Line(rounded_rectangle=(x, y, w, h, dp(5)), width=dp(1.2))
            else:
                Line(rectangle=(x, y, w, h), width=1, dash_length=dp(4 if self.st == "dashed" else 1.5),
                     dash_offset=dp(3 if self.st == "dashed" else 2))     # (Kivy solo raya con ancho 1)


class FloatingLegend(MDBoxLayout):
    """Leyenda del plano: un panel que se despliega o se recoge con un toque en su título y se
    arrastra a cualquier parte de la pantalla (queda donde se deje)."""

    def __init__(self, d: dict, **kw):
        super().__init__(orientation="vertical", size_hint=(None, None), width=dp(252),
                         padding=(dp(12), dp(8), dp(12), dp(10)), spacing=dp(4), **kw)
        self.d = d
        self.open_ = True
        self._drag = None
        with self.canvas.before:
            Color(0, 0, 0, .16)
            self._sh = RoundedRectangle(radius=[dp(16)])
            Color(*c(theme.panel(), .97))
            self._bg = RoundedRectangle(radius=[dp(16)])
        self.bind(pos=self._bgd, size=self._bgd)
        self.build()
        Clock.schedule_once(self.place, 0)

    def _bgd(self, *_):
        self._sh.pos, self._sh.size = (self.x + dp(1), self.y - dp(3)), self.size
        self._bg.pos, self._bg.size = self.pos, self.size

    def build(self):
        self.clear_widgets()
        L = T.legend_data(self.d)
        head = MDBoxLayout(size_hint_y=None, height=dp(30), spacing=dp(6))
        head.add_widget(lbl(f"[b]Leyenda[/b] · {L['title'].lower()}", 14, False, GREEN))
        from kivymd.uix.label import MDIcon
        head.add_widget(MDIcon(icon="chevron-up" if self.open_ else "chevron-down", size_hint=(None, None),
                               size=(dp(24), dp(24)), pos_hint={"center_y": .5}, theme_text_color="Custom",
                               text_color=c(theme.readable(GREEN))))
        self.head = head
        self.add_widget(head)
        if self.open_:
            for it in L["items"]:
                col = it["color"] if L["color_by"] == "trat" else "#6F7B5E"
                self.add_widget(self._line(LegendSwatch(T._mix(col, .8), col),
                                           f"[b]{it['code']}[/b]" + (f" · {it['name']}" if it["name"] else "")
                                           + f"  [color=#7D8272]{it['plants']}[/color]"))
            if len(L["reps"]) > 1 or L["color_by"] == "rep":
                for r in L["reps"]:
                    col = r["color"] if L["color_by"] == "rep" else "#7D8272"
                    fill = T._mix(col, .8) if L["color_by"] == "rep" else "#FFFFFF"
                    self.add_widget(self._line(LegendSwatch(fill, col, r["style"]), r["name"]))
            fills = {"borde": (T.BORDE, T.BORDE_LINE), "sinplanta": ("#FFFFFF", "#9AA39A"),
                     "drain": (T.DRAIN_FILL, T.DRAIN_LINE), "chicote": ("#D9CDB5", "#B9AA8E"),
                     "libre": ("#F7F2E7", "#D8CBB2"), "vacio": ("#EDE3D0", "#D8CBB2"), "polin": ("#6B5A3E", "#6B5A3E")}
            for k_, name in L["marks"]:
                f, st = fills.get(k_, ("#EEE", "#CCC"))
                self.add_widget(self._line(LegendSwatch(f, st, "dashed" if k_ == "sinplanta" else "solid", k_), name))
        self.height = sum(ch.height for ch in self.children) + dp(4) * (len(self.children) - 1) + dp(18)

    def _line(self, sw, text):
        row = MDBoxLayout(size_hint_y=None, height=dp(24), spacing=dp(8))
        sw.pos_hint = {"center_y": .5}
        row.add_widget(sw)
        t = lbl(text, 12.5, False, theme.INK)
        t.shorten, t.shorten_from = True, "right"
        t.pos_hint = {"center_y": .5}
        row.add_widget(t)
        return row

    def place(self, *_):
        from platform_utils import global_get
        p = self.parent
        if p is None:
            return
        fx, fy = global_get(LEGEND_POS, None) or (1.0, 0.0)
        top_free = dp(130)        # la barra de arriba (volver) y las pestañas quedan siempre libres
        if self.open_ and self.height > p.height - top_free - dp(16):
            self.open_ = False    # una leyenda muy larga parte recogida: no tapa la pantalla
            self.build()
        self.x = min(max(dp(6), fx * p.width - (self.width if fx >= .99 else 0) - (dp(10) if fx >= .99 else 0)),
                     p.width - self.width - dp(6))
        self.y = max(0, min(max(dp(10), fy * p.height + (dp(16) if fy <= .01 else 0)),
                            p.height - self.height - top_free))

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            touch.grab(self)
            self._drag = (touch.x, touch.y, self.x, self.y, False)
            return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if touch.grab_current is self and self._drag:
            x0, y0, bx, by, moved = self._drag
            if moved or abs(touch.x - x0) + abs(touch.y - y0) > dp(8):
                self._drag = (x0, y0, bx, by, True)
                p = self.parent
                self.x = min(max(0, bx + touch.x - x0), p.width - self.width)
                self.y = max(0, min(max(0, by + touch.y - y0), p.height - self.height - dp(130)))
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch.grab_current is self:
            touch.ungrab(self)
            moved = self._drag and self._drag[4]
            self._drag = None
            if moved:
                from platform_utils import global_set
                p = self.parent
                global_set(LEGEND_POS, [self.x / p.width, self.y / p.height])
            else:                                  # un toque: desplegar o recoger
                top = self.top
                self.open_ = not self.open_
                self.build()
                self.top = top
                if self.parent is not None:     # sin tapar la barra de arriba ni las pestañas
                    self.top = min(self.top, self.parent.height - dp(130))
                    self.y = max(0, self.y)
            return True
        return super().on_touch_up(touch)


class _TapImage(ButtonBehavior, Image):
    pass


def open_viewer(d: dict):
    """El plano a pantalla completa: pellizcar para acercar, arrastrar para moverse."""
    from kivy.core.window import Window
    from kivy.uix.modalview import ModalView
    from kivy.uix.scatter import Scatter
    tex = png_texture(d, 2.0, legend=False)
    mv = ModalView(background_color=(0, 0, 0, .92), auto_dismiss=True)
    k = min(Window.width / tex.width, Window.height * .9 / tex.height)
    sc = Scatter(do_rotation=False, scale_min=k * .8, scale_max=k * 8, size=tex.size, size_hint=(None, None))
    sc.add_widget(Image(texture=tex, size=tex.size, fit_mode="fill"))
    sc.scale = k
    sc.center = Window.center
    from kivy.uix.floatlayout import FloatLayout
    root = FloatLayout()
    root.add_widget(sc)
    from kivymd.uix.button import MDIconButton
    root.add_widget(MDIconButton(icon="close", theme_icon_color="Custom", icon_color=(1, 1, 1, 1),
                                 md_bg_color=(1, 1, 1, .16), pos_hint={"right": .97, "top": .98},
                                 on_release=lambda *_: mv.dismiss()))
    root.add_widget(FloatingLegend(d))
    mv.add_widget(root)
    mv.open()


# ============================================================================ abrir
def open_gps_track(uid: str = ""):
    from ui.gps_track_ui import open_gps
    open_gps(uid)


def open_trial_map():
    from ui.trial_map_ui import open_map
    open_map()


def open_home():
    _screen(DesignsHome, "disenos")
    app().go("disenos")


def open_editor(uid, tab="hileras"):
    s = _screen(DesignEditor, "diseno")
    if s.uid != uid:
        s.row_i, s.sel = 0, -1
    s.uid, s.tab = uid, tab
    if app().sm.current == "diseno":
        s.load()
    app().go("diseno")
