"""
Inicio de AeonCrop (por defecto): todo en un panel.

Arriba el logo, el saludo y la semana; debajo, el cultivo (lista desplegable con su fruto
dibujado) y TODOS los módulos en tarjetas, agrupados: el cultivo (Fenología y mediciones,
Cuaderno, Rendimiento, Plantas, Calendario de cosecha, Registros rápidos, Línea de tiempo),
los ensayos en el campo (Diseño, Mapa, Seguimiento GPS, AeonScout) y la IA. Al entrar, las
tarjetas «se abren» una tras otra. Los módulos del cultivo cargan sus datos la primera vez
(main.open_in_crop): ya no hay que pasar por el inicio de cada Pheno.
"""
from __future__ import annotations

import datetime as _dt
import math
import time

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Line, PopMatrix, PushMatrix, Rectangle, RoundedRectangle, Scale
from kivy.metrics import dp, sp
from kivy.properties import NumericProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDIconButton
from kivymd.uix.label import MDLabel
from kivymd.uix.screen import MDScreen

from ui import theme
from ui.theme import c


def app():
    return MDApp.get_running_app()


def _fs(v):
    """Letra de las tarjetas: crece con la del teléfono, pero hasta donde cabe sin cortarse."""
    return min(sp(v), dp(v * 1.08))


def _avatar(num, default):
    try:
        return theme.avatar_file(num) or default
    except Exception:  # noqa: BLE001
        return default


def modules():
    """Secciones con sus tarjetas: (título, [(clave, nombre, detalle, imagen | ícono mdi, color, acción)])."""
    import crops
    crop = crops.get(theme.crop_id) if hasattr(crops, "get") else crops.current()
    cname = crop.name
    nb = theme.START_NOTEBOOK_LIGHT if theme.is_dark() else theme.START_NOTEBOOK
    return [
        (cname, [
            ("feno", "Fenología y mediciones", "Muestreo semanal, fotos y BBCH", _avatar("01", theme.START_ID),
             "#AB1D59", lambda: app().open_in_crop("pheno")),
            ("nb", "Cuaderno", "Notas", _avatar("02", nb), "#6B4423", lambda: app().open_in_crop("open_notebook")),
            ("yield", "Rendimiento", "Estimar kilos", _avatar("03", theme.START_YIELD), "#2F7F92",
             lambda: app().open_in_crop("open_yield")),
            ("plantas", "Plantas", "Fichas", _avatar("04", theme.START_PLANTAS), "#2F6B4F",
             lambda: app().open_in_crop("open_plantas")),
            ("cosecha", "Cosecha", "Pasadas y kilos", _avatar("05", theme.START_COSECHA), "#B5651D",
             lambda: app().open_in_crop("open_cosecha")),
            ("quick", "Registros rápidos", "Tocar y anotar", _avatar("06", theme.START_QUICK), "#5B4FC7",
             lambda: app().open_in_crop("open_quick")),
            ("timeline", "Línea de tiempo", "Curva y fotos", _avatar("14", theme.START_TIMELINE), "#3A8F9E",
             lambda: app().open_in_crop("open_season_timeline")),
        ]),
        ("Ensayos en el campo", [
            ("diseno", "Diseño de ensayos", "Plano", _avatar("08", theme.START_DISENO), "#1F3B2D",
             lambda: app().open_designs()),
            ("mapa", "Mapa de ensayos", "Satélite", _avatar("13", "mdi:map-legend"), "#2E7D5B",
             lambda: app().open_trial_map()),
            ("gps", "Seguimiento GPS", "En terreno", "mdi:crosshairs-gps", "#2F7BEA",
             lambda: app().open_gps_track()),
            ("scout", "AeonScout", "Plagas, malezas y enfermedades", _avatar("07", theme.SCOUT_ICON), "#1D5E63",
             lambda: app().open_scout()),
        ]),
        ("Inteligencia artificial", [
            ("ia", "Juegos IA", "Enseñarle", theme.CYBER_BERRY, "#6A3DE8",
             lambda: app().open_ai_entry("ia")),
            ("iaplus", "IA+", "Marcar fotos", theme.AEON_IAPLUS, "#3B4A9E",
             lambda: app().open_ai_entry("iaplus")),
        ]),
    ]


# ============================================================================ tarjetas
class Tile(ButtonBehavior, FloatLayout):
    """Una tarjeta: la ilustración sobre un halo de su color, el nombre y una línea de detalle."""
    pop = NumericProperty(0)          # 0 → 1 al «abrirse» (entrada)
    squeeze = NumericProperty(1)     # (no «press»: chocaría con el evento on_press)
    title = StringProperty()

    def __init__(self, key, title, detail, src, color, action, wide=False, **kw):
        super().__init__(**kw)
        self.key, self.action, self.color, self.wide = key, action, color, wide
        self.title = title
        with self.canvas.before:
            PushMatrix()
            self._sc = Scale(origin=self.center)
            Color(0, 0, 0, .06)
            self._sh = RoundedRectangle(radius=[dp(22)])
            Color(*c(theme.SURFACE, .86 if not theme.is_dark() else .10))
            self._bg = RoundedRectangle(radius=[dp(22)])
            Color(*c(color, .16))
            self._halo = RoundedRectangle(radius=[dp(30)])
            Color(*c(color, .55))
            self._bar = RoundedRectangle(radius=[dp(2)])
            Color(1, 1, 1, .7)
            self._ln = Line(width=dp(1))
        with self.canvas.after:
            PopMatrix()
        if src.startswith("mdi:"):
            from kivymd.uix.label import MDIcon
            self.icon = MDIcon(icon=src[4:], theme_text_color="Custom", text_color=c(color), halign="center",
                               font_size=sp(44 if wide else 36), size_hint=(None, None))
        else:
            self.icon = Image(source=src, fit_mode="contain", mipmap=True, size_hint=(None, None))
        self.add_widget(self.icon)
        big = wide and kw.get("height", 0) > dp(90)
        # Label de Kivy: MDLabel repone la letra de su estilo y no respeta el tamaño pedido.
        from kivy.uix.label import Label
        al = "left" if wide else "center"
        self.lbl = Label(text=title, bold=True, font_size=_fs((17 if big else 15) if wide else 14), line_height=.9,
                         halign=al, valign="middle", color=theme.on_bg(color), size_hint=(None, None))
        self.sub = Label(text=detail, font_size=_fs((13.5 if big else 12.5) if wide else 12), halign=al, valign="middle",
                         color=c(theme.MUTED), size_hint=(None, None))
        self.add_widget(self.lbl)
        self.add_widget(self.sub)
        self.bind(pos=self._lay, size=self._lay, pop=self._anim, squeeze=self._anim)
        self.opacity = 0

    def _lay(self, *_):
        x, y, w, h = self.x, self.y, self.width, self.height
        self._sh.pos, self._sh.size = (x + dp(1), y - dp(2)), (w, h)
        self._bg.pos, self._bg.size = (x, y), (w, h)
        self._ln.rounded_rectangle = (x, y, w, h, dp(22))
        if self.wide:
            s = h - dp(22)
            self._halo.pos, self._halo.size = (x + dp(12), y + dp(11)), (s, s)
            self.icon.size = (s * .92, s * .92)
            self.icon.center = (x + dp(12) + s / 2, y + h / 2)
            self._center_icon(s)
            tx = x + dp(24) + s
            self.lbl.size = (w - (tx - x) - dp(14), dp(24))
            self.lbl.text_size = self.lbl.size
            self.lbl.pos = (tx, y + h / 2 + dp(2))
            self.sub.size = (w - (tx - x) - dp(14), dp(34))
            self.sub.text_size = self.sub.size
            self.sub.valign = "top"
            self.sub.pos = (tx, y + h / 2 - dp(36))
            self._bar.pos, self._bar.size = (tx, y + h / 2 - dp(1)), (dp(28), dp(3))
        else:
            s = min(w - dp(34), h * .46)
            hx, hy = x + (w - s) / 2, y + h - s - dp(12)
            self._halo.pos, self._halo.size = (hx, hy), (s, s)
            self._halo_r = s
            self.icon.size = (s * .9, s * .9)
            self.icon.center = (hx + s / 2, hy + s / 2)
            self._center_icon(s)
            self.lbl.size = (w - dp(10), hy - y - dp(22))
            self.lbl.text_size = self.lbl.size
            self.lbl.valign = "middle"
            self.lbl.pos = (x + dp(5), y + dp(20))
            self.sub.size = (w - dp(8), dp(16))
            self.sub.text_size = self.sub.size
            self.sub.shorten = True
            self.sub.pos = (x + dp(4), y + dp(6))
            self._bar.pos, self._bar.size = (x + w / 2 - dp(10), y + h - dp(5)), (dp(20), dp(3))
        self._anim()

    def _center_icon(self, s):
        if hasattr(self.icon, "icon"):          # ícono de línea (mdi): centrado en su halo
            cx, cy = self.icon.center
            self.icon.font_size = s * .5
            self.icon.text_size = (None, None)
            self.icon.texture_update()
            self.icon.size = self.icon.texture_size
            self.icon.center = (cx, cy)

    def _anim(self, *_):
        k = (.86 + .14 * self.pop) * self.squeeze
        self._sc.origin = self.center
        self._sc.x = self._sc.y = k
        self.opacity = min(1, self.pop * 1.2)

    def on_press(self):
        Animation.cancel_all(self, "squeeze")
        Animation(squeeze=.95, d=.08).start(self)

    def on_release(self):
        Animation.cancel_all(self, "squeeze")
        Animation(squeeze=1, d=.18, t="out_back").start(self)
        Clock.schedule_once(lambda *_: self.action(), .12)


class CropButton(ButtonBehavior, MDBoxLayout):
    """El cultivo elegido como lista desplegable: el fruto dibujado, su nombre y ▾."""

    def __init__(self, on_pick, **kw):
        super().__init__(size_hint=(1, None), height=dp(52), padding=(dp(12), 0, dp(14), 0), spacing=dp(10), **kw)
        self.on_pick = on_pick
        with self.canvas.before:
            Color(*c(theme.SURFACE, .9 if not theme.is_dark() else .12))
            self._bg = RoundedRectangle(radius=[dp(26)])
            Color(*c(theme.BERRY, .35))
            self._ln = Line(width=dp(1.1))
        self.bind(pos=self._lay, size=self._lay)
        self.img = Image(size_hint=(None, None), size=(dp(42), dp(42)), fit_mode="contain", pos_hint={"center_y": .5}, mipmap=True)
        # Label de Kivy (no MDLabel): el ancho sale del texto y nunca se parte en líneas,
        # tampoco con la letra grande del teléfono.
        from kivy.uix.label import Label
        self.name = Label(bold=True, font_size=sp(16), color=c(theme.LEAF_DARK), size_hint=(None, 1))
        self.name.bind(texture_size=lambda w, v: setattr(w, "width", v[0]))
        self.kind = Label(font_size=sp(12.5), color=c(theme.MUTED), halign="left", valign="middle",
                          shorten=True, shorten_from="right", max_lines=1)
        self.kind.bind(size=lambda w, v: setattr(w, "text_size", v))
        from kivymd.uix.label import MDIcon
        arrow = MDIcon(icon="chevron-down", theme_text_color="Custom", text_color=c(theme.BERRY),
                       size_hint=(None, None), size=(dp(24), dp(24)), pos_hint={"center_y": .5})
        for w in (self.img, self.name, self.kind, arrow):
            self.add_widget(w)
        self.refresh()

    def refresh(self):
        import crops
        cid = theme.crop_id
        row = next((x for x in crops.CATALOG if x[0] == cid), crops.CATALOG[0])
        self.img.source = theme.crop_face(cid)
        self.name.text = row[1]
        self.kind.text = f"{row[2]} · {row[3]}"

    def _lay(self, *_):
        self._bg.pos, self._bg.size = self.pos, self.size
        self._ln.rounded_rectangle = (self.x, self.y, self.width, self.height, dp(26))

    def on_release(self):
        self.on_pick()


def week_progress(a) -> dict | None:
    """Avance del muestreo de la semana en el último ensayo o predio usado."""
    from workspaces import Workspaces
    import phenology as ph
    ws, units = a.workspace, a.db.pheno_units()
    if not ws or not units:
        return None
    ids = {v["id"] for v in units}
    done = sum(1 for r in a.db.query("SELECT variety_id FROM observations WHERE week_id=? AND bbch_code IS NOT NULL",
                                     (a.week["id"],)) if r["variety_id"] in ids)
    return {"text": f"Semana {ph.week_of_year(a.week)} · {done} de {len(units)}", "ws": Workspaces.title(ws),
            "frac": done / len(units)}


class WeekProgress(ButtonBehavior, FloatLayout):
    """Una línea con el avance de la semana; tocarla abre ese ensayo."""

    def __init__(self, on_open, **kw):
        super().__init__(size_hint=(1, None), height=0, opacity=0, **kw)
        from kivy.uix.label import Label
        self.on_open, self.frac = on_open, 0
        with self.canvas.before:
            Color(*c(theme.LEAF_DARK, .12))
            self._bg = Line(width=dp(2.6), cap="round")
            Color(*c(theme.LEAF))
            self._fg = Line(width=dp(2.6), cap="round")
        self.lbl = Label(bold=True, font_size=_fs(13), color=c(theme.LEAF_DARK), halign="left", valign="middle",
                         size_hint=(None, None))
        self.sub = Label(font_size=_fs(12.5), color=c(theme.MUTED), halign="right", valign="middle",
                         shorten=True, shorten_from="right", size_hint=(None, None))
        self.add_widget(self.lbl)
        self.add_widget(self.sub)
        self.bind(pos=self._lay, size=self._lay)

    def show(self, info):
        self.height, self.opacity, self.disabled = (dp(38), 1, False) if info else (0, 0, True)
        if info:
            self.lbl.text, self.sub.text, self.frac = info["text"], info["ws"], info["frac"]
        self._lay()

    def _lay(self, *_):
        x, w, y = self.x + dp(6), self.width - dp(12), self.y + dp(5)
        self._bg.points = [x, y, x + w, y]
        self._fg.points = [x, y, x + w * self.frac, y] if self.frac else []
        self.lbl.size = self.lbl.text_size = (w * .5, dp(22))
        self.lbl.pos = (x, y + dp(9))
        self.sub.size = self.sub.text_size = (w * .5, dp(22))
        self.sub.pos = (x + w * .5, y + dp(9))

    def on_release(self):
        self.on_open()


# ============================================================================ pantalla
class AeonHome(MDScreen):
    sync_angle = NumericProperty(0)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.md_bg_color = (0, 0, 0, 0)
        with self.canvas.before:
            Color(1, 1, 1, 1)
            self._bgimg = Rectangle(source=theme.START_BG)
        self.bind(pos=lambda *_: setattr(self._bgimg, "pos", self.pos),
                  size=lambda *_: setattr(self._bgimg, "size", self.size))
        self._built = False
        self.tiles = []

    # ------------------------------------------------------------ armado
    def build(self):
        self.clear_widgets()
        self.tiles = []
        sv = ScrollView(do_scroll_x=False, bar_width=0)
        self.body = MDBoxLayout(orientation="vertical", adaptive_height=True,
                                padding=(dp(16), dp(4), dp(16), dp(22)), spacing=dp(12))
        sv.add_widget(self.body)
        self.add_widget(sv)
        b = self.body
        bar = FloatLayout(size_hint=(1, None), height=dp(44))
        b.add_widget(bar)
        from kivy.factory import Factory
        # cabecera: logo, saludo y semana
        head = MDBoxLayout(size_hint_y=None, height=dp(96), spacing=dp(12))
        self.logo = Image(source=theme.AEON_LOGO, size_hint=(None, None), size=(dp(92), dp(92)), mipmap=True,
                          fit_mode="contain", pos_hint={"center_y": .5})
        head.add_widget(self.logo)
        col = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(4), pos_hint={"center_y": .5})
        self.hi = MDLabel(font_style="H6", bold=True, adaptive_height=True, theme_text_color="Custom",
                          text_color=c(theme.LEAF_DARK))
        self.hi.bind(on_touch_down=lambda w, t: self.ask_name() if w.collide_point(*t.pos) else None)
        self.week = MDLabel(font_size=sp(12.5), adaptive_height=True, theme_text_color="Custom",
                            text_color=c(theme.MUTED))
        col.add_widget(self.hi)
        col.add_widget(self.week)
        head.add_widget(col)
        b.add_widget(head)
        # cultivo
        self.crop_btn = CropButton(self.pick_crop)
        b.add_widget(self.crop_btn)
        self.weekbar = WeekProgress(lambda: app().open_in_crop("enter_home"))
        b.add_widget(self.weekbar)
        # secciones
        from kivy.core.window import Window
        W = Window.width - dp(32)
        gap = dp(10)
        tw = (W - 2 * gap) / 3
        for si, (title, items) in enumerate(modules()):
            b.add_widget(self._section(title))
            first = 0
            if si == 0:                              # la tarjeta grande: Fenología y mediciones
                k, t, d, src, colr, act = items[0]
                big = Tile(k, t, d, src, colr, act, wide=True, size_hint=(1, None), height=dp(104))
                b.add_widget(big)
                self.tiles.append(big)
                first = 1
            rest = items[first:]
            wide_n = len(rest) % 3 if len(rest) > 3 else (len(rest) if len(rest) < 3 else 0)
            tail, rest = (rest[len(rest) - wide_n:], rest[:len(rest) - wide_n]) if wide_n else ([], rest)
            for i in range(0, len(rest), 3):
                line = MDBoxLayout(size_hint_y=None, height=tw * 1.3, spacing=gap)
                for k, t, d, src, colr, act in rest[i:i + 3]:
                    tl = Tile(k, t, d, src, colr, act, size_hint=(None, None), size=(tw, tw * 1.3))
                    line.add_widget(tl)
                    self.tiles.append(tl)
                for _ in range(3 - len(rest[i:i + 3])):
                    line.add_widget(Widget(size_hint=(None, None), size=(tw, 1)))
                b.add_widget(line)
            if tail:
                line = MDBoxLayout(size_hint_y=None, height=dp(84), spacing=gap)
                for k, t, d, src, colr, act in tail:
                    tl = Tile(k, t, d, src, colr, act, wide=True, size_hint=(1, None), height=dp(84))
                    line.add_widget(tl)
                    self.tiles.append(tl)
                b.add_widget(line)
        # cuenta
        foot = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6), padding=(0, dp(10), 0, 0))
        self.account = MDLabel(halign="center", font_size=sp(11.5), adaptive_height=True, theme_text_color="Custom",
                               text_color=c(theme.MUTED))
        foot.add_widget(self.account)
        try:
            self.google = Factory.GoogleButton()
            self.google.bind(on_release=lambda *_: self.connect_google())
            foot.add_widget(self.google)
        except Exception:  # noqa: BLE001
            self.google = None
        b.add_widget(foot)
        # arriba: ajustes y sincronizar
        gear = MDIconButton(icon="cog-outline", icon_size=sp(25), theme_icon_color="Custom",
                            icon_color=c(theme.LEAF_DARK, .85), pos_hint={"x": -.03, "center_y": .5})
        gear.bind(on_release=lambda *_: app().open_settings(general_only=True))
        self.syncbtn = MDIconButton(icon="sync", icon_size=sp(25), theme_icon_color="Custom",
                                    icon_color=c(theme.LEAF_DARK, .85), pos_hint={"x": .1, "center_y": .5})
        self.syncbtn.bind(on_release=lambda *_: self.sync_all())
        with self.syncbtn.canvas.before:
            PushMatrix()
            self._rot = __import__("kivy.graphics", fromlist=["Rotate"]).Rotate(angle=0)
        with self.syncbtn.canvas.after:
            PopMatrix()
        self.syncbtn.bind(center=lambda w, v: setattr(self._rot, "origin", v))
        self.bind(sync_angle=lambda *_: setattr(self._rot, "angle", self.sync_angle))
        bar.add_widget(gear)
        bar.add_widget(self.syncbtn)
        self.bell = Factory.BellButton(pos_hint={"right": 1, "center_y": .5})
        self.bell.bind(on_release=lambda *_: self.open_tasks())
        bar.add_widget(self.bell)
        self._built = True

    def _section(self, title):
        box = MDBoxLayout(size_hint_y=None, height=dp(28), spacing=dp(8), padding=(dp(4), dp(6), 0, 0))
        lb = MDLabel(text=title.upper(), bold=True, font_size=sp(12), theme_text_color="Custom",
                     text_color=c(theme.LEAF_DARK, .75), adaptive_width=True)
        box.add_widget(lb)
        ln = Widget()
        with ln.canvas:
            Color(*c(theme.LEAF_DARK, .15))
            rr = Rectangle()
        ln.bind(pos=lambda w, *_: setattr(rr, "pos", (w.x, w.center_y - dp(2))),
                size=lambda w, *_: setattr(rr, "size", (w.width, dp(1))))
        box.add_widget(ln)
        return box

    # ------------------------------------------------------------ ciclo
    def on_pre_enter(self, *_):
        if not self._built:
            self.build()
        self.crop_btn.refresh()
        self.refresh_greeting()
        self.refresh_account()
        Clock.schedule_once(lambda *_: self.refresh_today(), .1)     # consultas: después de verse

    def refresh_today(self):
        """Campana (lo que falta hoy) y avance del muestreo de la semana en el último ensayo."""
        import crops
        a = app()
        if a._loaded[0] != crops.current().id:       # cultivo elegido, aún sin abrir
            self.bell.pending = 0
            self.weekbar.show(None)
            return
        try:
            from ui.pending import today_tasks
            self.bell.pending = sum(1 for t in today_tasks() if not t["done"])
        except Exception as exc:  # noqa: BLE001 - nunca bloquear el inicio
            __import__("crashguard").quiet(exc, "inicio: pendientes")
        try:
            self.weekbar.show(week_progress(a))
        except Exception as exc:  # noqa: BLE001
            __import__("crashguard").quiet(exc, "inicio: avance de la semana")

    def open_tasks(self):
        from ui.home import NotifSheet
        from ui.pending import today_tasks
        app()._with_crop(theme.crop_id, lambda: NotifSheet(today_tasks(), on_close=self.refresh_today).open())

    def on_enter(self, *_):
        self.open_tiles()
        self._t0 = time.monotonic()
        from ui.idle_anim import IdleLoop
        self._loop = getattr(self, "_loop", None) or IdleLoop(self._float)
        self._loop.start()

    def on_leave(self, *_):
        if getattr(self, "_loop", None):
            self._loop.stop()

    def _float(self, *_):
        t = time.monotonic() - self._t0
        self.logo.size = (dp(92) * (1 + .02 * math.sin(t * 2.2)),) * 2

    def open_tiles(self):
        """Las tarjetas se abren una tras otra (de arriba hacia abajo)."""
        for i, tl in enumerate(self.tiles):
            Animation.cancel_all(tl, "pop")
            tl.pop = 0
            Clock.schedule_once(lambda *_, tl=tl: Animation(pop=1, d=.42, t="out_back").start(tl), .05 + i * .045)

    # ------------------------------------------------------------ datos
    def refresh_greeting(self):
        from ui.home import StartBase
        st = None
        try:
            st = app().workspaces.shared
            name = (st.get_setting("user_name") or "").strip()
        except Exception:  # noqa: BLE001
            name = ""
        hi = StartBase._greeting()
        self.hi.text = f"{hi}, {name}" if name else f"{hi}"
        d = _dt.date.today()
        days = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
        months = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
                  "octubre", "noviembre", "diciembre"]
        self.week.text = f"Semana {d.isocalendar()[1]} · {days[d.weekday()]} {d.day} de {months[d.month - 1]}"
        if not name:
            self.week.text += "  ·  toque el saludo para poner su nombre"

    def ask_name(self):
        from ui.home import CropScreen
        CropScreen.ask_name(self)            # usa self.refresh_greeting

    _name_store = staticmethod(lambda: getattr(app(), "workspaces", None) and app().workspaces.shared)

    def refresh_account(self):
        from platform_utils import global_get
        acc = global_get("drive_account")
        on = bool(global_get("drive_enabled", False))
        self.account.text = (f"Google Drive conectado · {acc or 'cuenta de Google'}" if on else
                             "Sin cuenta: se guarda en el teléfono hasta conectarla")
        if self.google is not None:
            self.google.text = "Cambiar cuenta de Google" if on else "Inicia sesión con Google"

    def connect_google(self):
        from ui.home import CropScreen
        CropScreen.connect_google(self)

    def sync_all(self):
        from ui.home import CropScreen
        CropScreen.sync_all(self)

    def _spin(self, *_):
        from ui.home import CropScreen
        CropScreen._spin(self)

    # ------------------------------------------------------------ cultivo
    def pick_crop(self):
        from ui.home import CropPicker
        CropPicker(self.set_crop).open()

    def set_crop(self, cid):
        if cid == theme.crop_id:
            return
        app().choose_crop_quiet(cid)
        self._built = False
        self.on_pre_enter()
        self.open_tiles()
