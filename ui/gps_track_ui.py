"""
Seguimiento GPS (Diseño de ensayos › Seguimiento GPS): caminar el ensayo y marcar con el GPS
dónde empieza y termina cada hilera, sobre la imagen satelital de Esri.

Cada marca promedia muchas lecturas tomadas quieto en el punto (gps_fit.average): con el
teléfono se logra ~1-2 m; con un receptor externo con RTK, centímetros. Las marcas se pueden
volver a tomar, correr a mano de a 10 cm / 50 cm o quitar. Con dos o más marcas se ajusta el
ensayo (posición, rumbo, largo real de las hileras y distancia entre ellas) y se guarda en el
diseño: lo ven el Mapa de ensayos, la app y la web.
"""
from __future__ import annotations

import math
import time

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line
from kivy.metrics import dp
from kivymd.uix.boxlayout import MDBoxLayout

import gps_fit as G
import trial_design as T
from ui import theme
from ui.plantas_ui import PlScreen, _screen, app, buttons, card, lbl, pills_row
from ui.theme import c
from ui.trial_map_ui import TrialMap, _store, field_rows, in_predio, predios, to_plan

GREEN = "#1F3B2D"
BERRY = "#A8184A"
BLUE = "#2F7BEA"
MARK_SECS = 30           # tiempo sugerido quieto en cada punto


def _acc_color(acc):
    return "#2E9E5B" if acc <= 1.5 else "#D08A2E" if acc <= 3 else "#C0392B"


def _fmt_m(m):
    return f"{m:.1f} m" if m < 100 else f"{m:.0f} m"


# ============================================================================ el mapa
class GpsMap(TrialMap):
    """El Mapa de ensayos con mi posición (y su círculo de precisión) y las marcas GPS."""

    def __init__(self, plan, on_pick, **kw):
        super().__init__(plan, on_pick, **kw)
        self.me = None              # (lat, lon, precisión)
        self.mks = []               # [(lat, lon, texto, color, elegida)]
        self.goal = None            # (lat, lon) donde debería estar el punto que se marca

    def set_gps(self, me=None, mks=None, goal=False):
        if me is not None:
            self.me = me
        if mks is not None:
            self.mks = mks
        if goal is not False:
            self.goal = goal
        self._redraw()

    def _overlay(self, ts):
        super()._overlay(ts)
        s = self._base() * self.zoom                       # px por metro
        P = lambda lat, lon: ts(*to_plan(self.plan, lat, lon))   # noqa: E731
        if self.goal:
            x, y = P(*self.goal)
            Color(*c("#FFFFFF", .95))
            Line(circle=(x, y, dp(11)), width=dp(1.6), dash_length=dp(4), dash_offset=dp(3))
            Line(points=[x - dp(6), y, x + dp(6), y], width=dp(1.2))
            Line(points=[x, y - dp(6), x, y + dp(6)], width=dp(1.2))
        for lat, lon, text, col, sel in self.mks:
            x, y = P(lat, lon)
            r = dp(8) if sel else dp(6)
            Color(0, 0, 0, .35)
            Ellipse(pos=(x - r - dp(1), y - r - dp(2)), size=(2 * r + dp(2), 2 * r + dp(2)))
            Color(*c(col))
            Ellipse(pos=(x - r, y - r), size=(2 * r, 2 * r))
            Color(1, 1, 1, 1)
            Line(circle=(x, y, r), width=dp(1.6 if sel else 1.1))
            if text:
                tex = self._tex(text, 10)
                Color(0, 0, 0, .55)
                from kivy.graphics import Rectangle, RoundedRectangle
                RoundedRectangle(pos=(x + r + dp(2), y - tex.height / 2), size=(tex.width + dp(6), tex.height),
                                 radius=[dp(4)])
                Color(1, 1, 1, 1)
                Rectangle(texture=tex, size=tex.size, pos=(x + r + dp(5), y - tex.height / 2))
        if self.me:
            lat, lon, acc = self.me
            x, y = P(lat, lon)
            R = max(dp(7), acc * s)
            Color(*c(BLUE, .18))
            Ellipse(pos=(x - R, y - R), size=(2 * R, 2 * R))
            Color(*c(BLUE, .7))
            Line(circle=(x, y, R), width=dp(1))
            Color(1, 1, 1, 1)
            Ellipse(pos=(x - dp(8), y - dp(8)), size=(dp(16), dp(16)))
            Color(*c(BLUE))
            Ellipse(pos=(x - dp(6), y - dp(6)), size=(dp(12), dp(12)))


# ============================================================================ pantalla
class GpsTrackScreen(PlScreen):
    predio_i = 0
    uid = ""

    def on_pre_enter(self, *_):
        self.title = "Seguimiento GPS"
        self.actions = [["crosshairs-gps", lambda x: self.center_me(), "Centrar en mí"],
                        ["fit-to-screen-outline", lambda x: self.show_trial(), "Ver el ensayo"]]
        self.me = None
        self.fixes = []          # lecturas de la marca en curso: (lat, lon, precisión, t)
        self.marking = None      # clave de la marca en curso
        self.preview = None      # resultado del ajuste aún sin guardar
        self.sel = ""
        self.build()
        self.start_gps()

    def on_leave(self, *_):
        self.stop_gps()

    # ----------------------------------------------------------- GPS
    def start_gps(self):
        import geo
        self.stop_gps()

        def go(ok):
            if not ok:
                self.gps_state("Sin permiso de ubicación: actívelo para la app en Ajustes.")
                return
            self._stream = geo.LocationStream(self.on_fix, lambda msg: self.gps_state(msg))
            self._stream.start()
            if not geo.IS_ANDROID:
                self.gps_state("El GPS funciona en el teléfono. Aquí puede revisar las marcas guardadas.")
        geo.request_location_permission(go)

    def stop_gps(self):
        st = getattr(self, "_stream", None)
        if st:
            st.stop()
        self._stream = None

    def on_fix(self, lat, lon, acc, t=None):
        self.me = (lat, lon, acc)
        if self.marking:
            self.fixes.append((lat, lon, acc, t or time.time()))
            self._mark_tick()
        self.map.set_gps(me=self.me)
        self.gps_state()
        if getattr(self, "_follow", True) and not getattr(self, "_centered", False):
            self._centered = True
            self.center_me()

    def gps_state(self, msg=None):
        w = getattr(self, "gps_lbl", None)
        if not w:
            return
        if msg:
            w.text = msg
            return
        if not self.me:
            w.text = "Buscando satélites… (al aire libre, lejos de techos)"
            return
        lat, lon, acc = self.me
        txt = f"GPS [color={_acc_color(acc)}]±{acc:.1f} m[/color]"
        t = self._target(self.sel)
        p = G.predicted(self.d, self.sel) if self.sel and self.d.get("geo") else None
        if t and p:
            dist = G.distance_m(lat, lon, *p)
            br = G.bearing_deg(lat, lon, *p)
            arrow = "↑↗→↘↓↙←↖"[int((br + 22.5) % 360 // 45)]
            txt += f"  ·  {t['label']}: a {_fmt_m(dist)} {arrow}"
        w.markup = True
        w.text = txt

    # ----------------------------------------------------------- datos
    def designs(self):
        out = []
        for d in _store().all():
            if T.is_sectors(d) or not d.get("rows"):
                continue
            if in_predio(d, self.p) or d.get("gps"):
                out.append(d)
        return out

    def _target(self, key):
        return {t["key"]: t for t in G.targets(self.d)}.get(key) if key else None

    def save(self):
        _store().save(T.normalize(self.d))
        try:
            from ui.design_ui import sync_now
            sync_now()
        except Exception:  # noqa: BLE001
            pass

    # ----------------------------------------------------------- armado
    def build(self):
        body = self.clear()
        self.preds = predios()
        if not self.preds:
            k = card()
            k.add_widget(lbl("No hay predios con mapa satelital en el teléfono.", 14, True))
            body.add_widget(k)
            return
        self.p = self.preds[min(self.predio_i, len(self.preds) - 1)]
        ds = self.designs()
        if len(self.preds) > 1:
            body.add_widget(pills_row([(x["name"], lambda i=i: self.set_predio(i), x is self.p, None, GREEN)
                                       for i, x in enumerate(self.preds)], 34))
        if not ds:
            k = card()
            k.add_widget(lbl("Este predio no tiene diseños de ensayo por hileras.", 14, True))
            body.add_widget(k)
            return
        self.d = next((d for d in ds if d["uid"] == self.uid), ds[0])
        self.uid = self.d["uid"]
        body.add_widget(pills_row([(d["name"], lambda u=d["uid"]: self.set_design(u), d["uid"] == self.uid, None, BERRY)
                                   for d in ds], 34))
        from kivy.core.window import Window
        self.map = GpsMap(self.p["plan"], self.on_pick, size_hint_y=None, height=max(dp(300), Window.height * .5))
        self.map.rows_by_key = field_rows(self.p["code"])
        body.add_widget(self.map)
        self.gps_lbl = lbl("Buscando satélites…", 13.5, True, GREEN)
        body.add_widget(self.gps_lbl)
        self.panel = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(8))
        body.add_widget(self.panel)
        self.refresh()
        Clock.schedule_once(lambda *_: self.show_trial(animate=False), 0)

    def set_predio(self, i):
        self.predio_i = i
        self.uid = ""
        self.build()

    def set_design(self, uid):
        self.uid = uid
        self.sel = ""
        self.preview = None
        self.build()

    def refresh(self):
        """Redibuja el ensayo, las marcas y la lista."""
        geo = (self.preview or {}).get("geo")
        d = dict(self.d, geo=geo, row_gap=self.preview["row_gap"], field=None) if self.preview else self.d
        self.map.trials = [(T.normalize(d), T.normalize(d)["geo"])]
        self.map.chosen = self.uid
        res = (self.preview or {}).get("res") or (G.fit(self.d) or {}).get("res") or {}
        mks = []
        for k, m in G.marks(self.d).items():
            t = self._target(k)
            if not t:
                continue
            short = f"{'I' if t['end'] == 'head' else 'F'} {t['row_name'].replace('Hilera ', '')}"
            mks.append((m["lat"], m["lon"], short, _acc_color(m.get("acc") or 9), k == self.sel))
        goal = G.predicted(self.d, self.sel) if self.sel and self.sel not in G.marks(self.d) else None
        self.map.set_gps(mks=mks, goal=goal)
        self.fill_panel(res)
        self.gps_state()

    def fill_panel(self, res):
        P = self.panel
        P.clear_widgets()
        ms = G.marks(self.d)
        if self.preview:
            r = self.preview
            k = card()
            k.add_widget(lbl("Ajuste con las marcas GPS (sin guardar)", 15, True, GREEN))
            g = r["geo"]
            lines = [f"Calculado: {', '.join(r['solved'])}.",
                     f"Diferencia media de las marcas: ±{r['rms']:.2f} m.",
                     f"Rumbo de las hileras: {g['bearing']:.1f}°"]
            if "largo real" in r["solved"]:
                lines.append(f"Largo real: {g.get('k', 1) * 100:.1f} % del diseño")
            if "distancia entre hileras" in r["solved"]:
                lines.append(f"Distancia entre hileras: {r['row_gap']:.2f} m")
            k.add_widget(lbl("\n".join(lines), 13, False, theme.MUTED))
            k.add_widget(buttons([("Guardar ubicación", self.save_fit, "d"), ("Cancelar", self.cancel_fit, "g")], 44))
            P.add_widget(k)
        k = card()
        n = len(ms)
        k.add_widget(lbl(f"Marcas: {n} de {len(G.targets(self.d))}", 15, True, GREEN))
        k.add_widget(lbl("Párese en el punto, toque «Marcar» y quédese quieto ~30 s: se promedian las "
                         "lecturas. Marque el inicio y el fin de la primera y la última hilera (mínimo 2 "
                         "puntos; con 4, el ajuste es más fino).", 12.5, False, theme.MUTED))
        if n:
            k.add_widget(buttons([("Ajustar el ensayo a las marcas", self.do_fit, "p")], 46))
        P.add_widget(k)
        for t in G.targets(self.d):
            P.add_widget(self.mark_row(t, ms.get(t["key"]), res.get(t["key"])))

    def mark_row(self, t, m, r):
        sel = t["key"] == self.sel
        k = card()
        if sel:
            k.md_bg_color = c(theme.LEAF_SOFT if theme.is_dark() else "#EEF5EF")
        head = MDBoxLayout(size_hint_y=None, height=dp(24))
        head.add_widget(lbl(t["label"], 14, True, GREEN))
        k.add_widget(head)
        if m:
            sub = f"Marcada [color={_acc_color(m.get('acc') or 9)}]±{(m.get('acc') or 0):.2f} m[/color] · {m.get('n', 1)} lecturas"
            if m.get("edited"):
                sub += " · corregida a mano"
            if r is not None:
                sub += f" · se aleja {r:.2f} m del ensayo"
            w = lbl(sub, 12.5, False, theme.MUTED)
            w.markup = True
            k.add_widget(w)
            k.add_widget(buttons([("Repetir", lambda: self.start_mark(t["key"]), "g"),
                                  ("Corregir", lambda: self.nudge_dialog(t["key"]), "g"),
                                  ("Quitar", lambda: self.remove_mark(t["key"]), "g")], 40))
        else:
            k.add_widget(lbl(f"Sin marcar · a {_fmt_m(t['u'])} de la cabecera" if t["u"] else "Sin marcar · cabecera",
                             12.5, False, theme.MUTED))
            k.add_widget(buttons([("Marcar aquí", lambda: self.start_mark(t["key"]), "d"),
                                  ("Guiarme", lambda: self.select(t["key"]), "g")], 40))
        return k

    # ----------------------------------------------------------- mapa
    def on_pick(self, uid, sh):
        pass

    def select(self, key):
        self.sel = key
        self.refresh()
        p = G.predicted(self.d, key)
        if p:
            self.map.focus_box(*self._box([p] + ([self.me[:2]] if self.me else []), 15), fill=.7)

    def _box(self, pts, pad):
        xy = [to_plan(self.p["plan"], la, lo) for la, lo in pts]
        xs, ys = [p[0] for p in xy], [p[1] for p in xy]
        return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad

    def center_me(self):
        if not self.me:
            app().toast("Aún no hay señal GPS")
            return
        self.map.focus_box(*self._box([self.me[:2]], 25), fill=.8)

    def show_trial(self, animate=True):
        b = self.map.bounds_of(self.uid)
        pts = [(m["lat"], m["lon"]) for m in G.marks(self.d).values()]
        if b:
            pad = 12
            box = (b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad)
            if pts:
                bx = self._box(pts, pad)
                box = (min(box[0], bx[0]), min(box[1], bx[1]), max(box[2], bx[2]), max(box[3], bx[3]))
            self.map.focus_box(*box, fill=.85, animate=animate)
        elif pts:
            self.map.focus_box(*self._box(pts, 20), fill=.85, animate=animate)
        elif self.me:
            self.center_me()

    # ----------------------------------------------------------- marcar
    def start_mark(self, key):
        from kivymd.uix.dialog import MDDialog
        from kivymd.uix.button import MDFlatButton, MDRaisedButton
        self.sel = key
        self.marking = key
        self.fixes = []
        self._t0 = time.time()
        t = self._target(key)
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))
        self.mk_main = lbl("Esperando lecturas…", 20, True, GREEN, halign="center")
        self.mk_sub = lbl("Quédese quieto sobre el punto, con el teléfono a la altura del pecho.", 12.5, False,
                          theme.MUTED, halign="center")
        self.mk_bar = MDBoxLayout(size_hint_y=None, height=dp(8))
        box.add_widget(self.mk_main)
        box.add_widget(self.mk_sub)
        box.add_widget(self.mk_bar)
        self.mk_ok = MDRaisedButton(text="GUARDAR MARCA", disabled=True, md_bg_color=c(theme.fill(GREEN)),
                                    theme_text_color="Custom", text_color=c(theme.on(theme.fill(GREEN))),
                                    on_release=lambda *_: self.finish_mark())
        from ui.common import dialog_bg
        self.mk_dialog = MDDialog(title=f"Marcando: {t['label']}", type="custom", content_cls=box,
                                  auto_dismiss=False, md_bg_color=dialog_bg(),
                                  buttons=[MDFlatButton(text="CANCELAR", on_release=lambda *_: self.cancel_mark()),
                                           self.mk_ok])
        self.mk_dialog.open()
        self._mk_ev = Clock.schedule_interval(lambda *_: self._mark_tick(), .5)
        self.refresh()

    def _mark_tick(self):
        if not self.marking:
            return False
        secs = time.time() - self._t0
        a = G.average(self.fixes)
        if not a:
            self.mk_main.text = f"Esperando lecturas… {secs:.0f} s"
            return True
        self.mk_main.markup = True
        self.mk_main.text = f"[color={_acc_color(a['acc'])}]±{a['acc']:.2f} m[/color]"
        extra = f" · {a['dropped']} descartada(s)" if a["dropped"] else ""
        self.mk_sub.text = (f"{a['n']} lecturas en {secs:.0f} s{extra} · dispersión {a['spread']:.1f} m\n"
                            + ("Listo: puede guardar (esperar más afina el promedio)." if secs >= MARK_SECS else
                               f"Siga quieto… quedan {MARK_SECS - secs:.0f} s"))
        self.mk_ok.disabled = a["n"] < 5
        bar = self.mk_bar
        bar.canvas.clear()
        with bar.canvas:
            Color(*c(theme.LEAF_SOFT if theme.is_dark() else "#E3E9E2"))
            from kivy.graphics import RoundedRectangle
            RoundedRectangle(pos=bar.pos, size=bar.size, radius=[dp(4)])
            Color(*c(_acc_color(a["acc"])))
            RoundedRectangle(pos=bar.pos, size=(bar.width * min(1, secs / MARK_SECS), bar.height), radius=[dp(4)])
        return True

    def finish_mark(self):
        a = G.average(self.fixes)
        key = self.marking
        self._end_mark()
        if not a:
            return
        G.set_mark(self.d, key, a)
        self.save()
        app().toast(f"Marca guardada · ±{a['acc']:.2f} m")
        self.preview = None
        self.refresh()

    def cancel_mark(self):
        self._end_mark()
        self.refresh()

    def _end_mark(self):
        self.marking = None
        ev = getattr(self, "_mk_ev", None)
        if ev:
            ev.cancel()
        if getattr(self, "mk_dialog", None):
            self.mk_dialog.dismiss()
            self.mk_dialog = None

    def remove_mark(self, key):
        from ui.common import confirm
        t = self._target(key)

        def go():
            G.set_mark(self.d, key, None)
            self.save()
            self.preview = None
            self.refresh()
        confirm("Quitar marca", f"¿Quitar la marca «{t['label']}»?", [("CANCELAR", None), ("QUITAR", go)])

    def nudge_dialog(self, key):
        """Corrección fina a mano: correr la marca de a 10 o 50 cm (N/S/E/O)."""
        from kivymd.uix.dialog import MDDialog
        from kivymd.uix.button import MDFlatButton
        t = self._target(key)
        self.sel = key
        state = {"de": 0.0, "dn": 0.0}
        info = lbl("Sin cambios", 14, True, GREEN, halign="center")
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))
        box.add_widget(lbl("Corra la marca hasta donde corresponde (se ve en el mapa).", 12.5, False,
                           theme.MUTED, halign="center"))
        box.add_widget(info)

        def mv(de, dn):
            state["de"] += de
            state["dn"] += dn
            G.nudge(self.d, key, de, dn)
            parts = []
            if abs(state["dn"]) > 1e-6:
                parts.append(f"{abs(state['dn']):.1f} m al {'norte' if state['dn'] > 0 else 'sur'}")
            if abs(state["de"]) > 1e-6:
                parts.append(f"{abs(state['de']):.1f} m al {'este' if state['de'] > 0 else 'oeste'}")
            info.text = " · ".join(parts) or "Sin cambios"
            self.preview = None
            self.refresh()

        for step in (.1, .5):
            box.add_widget(buttons([(f"N {step:g}", lambda s=step: mv(0, s), "g"),
                                    (f"S {step:g}", lambda s=step: mv(0, -s), "g"),
                                    (f"E {step:g}", lambda s=step: mv(s, 0), "g"),
                                    (f"O {step:g}", lambda s=step: mv(-s, 0), "g")], 40))

        def done(save):
            if save:
                self.save()
            else:
                G.nudge(self.d, key, -state["de"], -state["dn"])
                if not (state["de"] or state["dn"]):
                    pass
            dlg.dismiss()
            self.refresh()
        from ui.common import dialog_bg
        dlg = MDDialog(title=f"Corregir: {t['label']}", type="custom", content_cls=box, auto_dismiss=False,
                       md_bg_color=dialog_bg(),
                       buttons=[MDFlatButton(text="DESHACER", on_release=lambda *_: done(False)),
                                MDFlatButton(text="LISTO", on_release=lambda *_: done(True))])
        dlg.open()

    # ----------------------------------------------------------- ajuste
    def do_fit(self):
        r = G.fit(self.d)
        if not r:
            app().toast("Marque al menos un punto")
            return
        if len(G.marks(self.d)) == 1 and not self.d.get("geo"):
            app().toast("Con 1 marca solo se mueve: ubique antes el ensayo en el mapa o marque otro punto")
        self.preview = r
        self.refresh()
        Clock.schedule_once(lambda *_: self.show_trial(), 0)

    def save_fit(self):
        G.apply(self.d, self.preview)
        self.preview = None
        self.save()
        app().toast("Ensayo ubicado con GPS")
        self.refresh()

    def cancel_fit(self):
        self.preview = None
        self.refresh()


def open_gps(uid: str = ""):
    _screen(GpsTrackScreen, "gps_ensayos")
    scr = app().sm.get_screen("gps_ensayos")
    if uid:
        scr.uid = uid
    app().go("gps_ensayos")
