"""
Ajustes › Cambiar diseño: los modelos de la app en teléfonos chiquitos que se deslizan hacia el
lado. Al tocar uno se ven varias de sus pantallas en grande, se elige uno de sus tres juegos de
colores y «Usar <nombre>» aplica las dos cosas.

Las imágenes son capturas reales (tools/make_previews.py): assets/previews/<diseño>_<color>_<n>.jpg
"""
from __future__ import annotations

import os

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import BooleanProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivymd.uix.screen import MDScreen

from platform_utils import resource_path
from ui import theme
from ui.campo_kit import LIGHT, NIGHT, Btn, IconBtn, Tx, app, fs, vbox
from ui.theme import c

# diseño -> (en qué se diferencia, pantallas, [(estilo, nombre, (fondo, principal, acento))])
MODELS = {
    "campo": ("El inicio es el mapa de tu predio. Te acercas al sector, al ensayo y a la parcela para anotar, "
              "y cada ensayo tiene su matriz de datos.", ("Mapa", "Parcela", "Matriz"),
              [("pastel", "Verde", ("#FFFFFF", "#1D6B3F", "#D3AC86")),
               ("atardecer", "Tierra", ("#FFFBF5", "#A9481F", "#96954F")),
               ("grafito", "Noche", ("#141A17", "#5FCB8A", "#4A4235"))]),
    "panel": ("Todos los módulos en una sola pantalla, en tarjetas ordenadas por tema.", ("Inicio", "Fenología", "Datos"),
              [("pastel", "Pastel", ("#EAF3EA", "#2F6B4F", "#A8184A")),
               ("atardecer", "Atardecer", ("#FBE9DC", "#8A5A2B", "#C4502E")),
               ("noche", "Noche", ("#1B1830", "#6FCF97", "#FF5C8D"))]),
    "ilustrado": ("El clásico: íconos dibujados que flotan sobre su burbuja.", ("Inicio", "Fenología", "Datos"),
                  [("pastel", "Pastel", ("#EAF3EA", "#2F6B4F", "#A8184A")),
                   ("lino", "Lino", ("#F5EFE2", "#6B6A35", "#A8184A")),
                   ("bosque", "Bosque", ("#16241B", "#7FB58F", "#D6336C"))]),
    "tarjetas": ("Los datos al frente: el avance de la semana y una tarjeta por módulo.", ("Inicio", "Fenología", "Datos"),
                 [("cristal", "Cristal", ("#FFFFFF", "#111111", "#A8184A")),
                  ("menta", "Menta", ("#E6F7F1", "#1F8A70", "#A8184A")),
                  ("aurora", "Aurora", ("#0B1220", "#4FE3B0", "#B08CFF"))]),
    "lista": ("Filas grandes con su dato, para usar la app con una sola mano.", ("Inicio", "Fenología", "Datos"),
              [("pastel", "Pastel", ("#EAF3EA", "#2F6B4F", "#A8184A")),
               ("cristal", "Cristal", ("#FFFFFF", "#111111", "#A8184A")),
               ("grafito", "Grafito", ("#1A1C1E", "#C9CED2", "#E0527F"))]),
}
RATIO = 936 / 432


def image(layout: str, style: str, n: int) -> str:
    return resource_path("assets", "previews", f"{layout}_{style}_{n}.jpg")


class Phone(ButtonBehavior, Widget):
    """Un teléfono con una captura adentro."""

    def __init__(self, src, w, cb=None, **kw):
        super().__init__(size_hint=(None, None), size=(w, w * RATIO), **kw)
        r, b = w * .13, w * .032
        with self.canvas:
            Color(0, 0, 0, .13)
            self._sh = RoundedRectangle(radius=[r])
            Color(*c("#15191C"))
            self._fr = RoundedRectangle(radius=[r])
            Color(1, 1, 1, 1)
            self._im = RoundedRectangle(radius=[r - b])
        self._b = b
        self.show(src)
        self.bind(pos=self._lay, size=self._lay)
        if cb:
            self.bind(on_release=lambda *_: cb())

    def show(self, src):
        if os.path.exists(src):
            self._im.source = src

    def _lay(self, *_):
        b = self._b
        self._sh.pos, self._sh.size = (self.x, self.y - b * .8), self.size
        self._fr.pos, self._fr.size = self.pos, self.size
        self._im.pos, self._im.size = (self.x + b, self.y + b), (self.width - 2 * b, self.height - 2 * b)


class Snap(ScrollView):
    """Fila que se desliza y siempre se detiene con un teléfono al centro."""

    def __init__(self, step, n, on_index, **kw):
        super().__init__(do_scroll_y=False, bar_width=0, scroll_type=["content"], **kw)
        self.step, self.n, self.on_index, self.i = step, n, on_index, 0
        self._down = False

    def _x(self, i):
        span = (self.n - 1) * self.step
        return i * self.step / span if span > 0 else 0

    def go(self, i, animate=True):
        self.i = max(0, min(self.n - 1, i))
        if self.effect_x:
            self.effect_x.velocity = 0
        Animation.cancel_all(self, "scroll_x")
        if animate:
            Animation(scroll_x=self._x(self.i), d=.22, t="out_cubic").start(self)
        else:
            self.scroll_x = self._x(self.i)
        self.on_index(self.i)

    def on_touch_down(self, t):
        if self.collide_point(*t.pos):
            Animation.cancel_all(self, "scroll_x")
            t.ud["snap"] = (t.x, self.i)
        return super().on_touch_down(t)

    def on_touch_up(self, t):
        r = super().on_touch_up(t)
        if "snap" in t.ud:
            x0, i0 = t.ud.pop("snap")
            d = x0 - t.x
            if abs(d) > dp(24):
                k = max(1, round(abs(d) / self.step))
                Clock.schedule_once(lambda *_: self.go(i0 + (k if d > 0 else -k)), 0)
            else:
                Clock.schedule_once(lambda *_: self.go(self.i), 0)
        return r


class Swatch(ButtonBehavior, BoxLayout):
    """Un juego de colores: sus tres colores y su nombre."""
    on = BooleanProperty(False)

    def __init__(self, cols, name, cb, sk, **kw):
        super().__init__(orientation="vertical", size_hint_y=None, height=dp(82), spacing=dp(4), **kw)
        self.cols, self.sk = cols, sk
        self.w = Widget()
        self.add_widget(self.w)
        self.add_widget(Tx(name, 15, sk, bold=True, halign="center"))
        self.w.bind(pos=self._draw, size=self._draw)
        self.bind(on=self._draw)
        self.bind(on_release=lambda *_: cb())

    def _draw(self, *_):
        w = self.w
        w.canvas.clear()
        x, y, r = w.x + w.width / 2, w.y + w.height / 2, dp(21)
        a, b, d = self.cols
        with w.canvas:
            Color(*c(a))
            Ellipse(pos=(x - r, y - r), size=(2 * r, 2 * r))
            Color(*c(b))
            Ellipse(pos=(x - r, y - r), size=(2 * r, 2 * r), angle_start=0, angle_end=130)
            Color(*c(d))
            Ellipse(pos=(x - r, y - r), size=(2 * r, 2 * r), angle_start=130, angle_end=200)
            Color(*c(self.sk["ink"] if self.on else self.sk["line"]))
            Line(circle=(x, y, r + dp(4 if self.on else 0)), width=dp(1.6 if self.on else 1))


class GalleryScreen(MDScreen):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.sk = NIGHT if theme.is_dark() else LIGHT
        self.md_bg_color = c(self.sk["bg"])
        self.keys = list(MODELS)
        self.at = self.keys.index(theme.layout) if theme.layout in MODELS else 0
        self.key = None                      # diseño abierto en grande
        self.style = ""

    def on_pre_enter(self, *_):
        self.key = None
        Clock.schedule_once(self.build, 0)

    def on_back(self) -> bool:
        if self.key:
            self.key = None
            self.build()
            return True
        return False

    def _style_of(self, key) -> str:
        """El color con que se muestra: el que está en uso, si el diseño lo ofrece."""
        styles = [s for s, _n, _c in MODELS[key][2]]
        return theme.style if key == theme.layout and theme.style in styles else styles[0]

    def _top(self, title, back):
        top = BoxLayout(size_hint_y=None, height=dp(62), padding=(dp(10), dp(8), dp(16), 0), spacing=dp(10))
        top.add_widget(IconBtn("arrow-left", back, self.sk, 46, pos_hint={"center_y": .5}))
        top.add_widget(Tx(title, 24, self.sk, head=True, pos_hint={"center_y": .5}))
        return top

    def _row(self, srcs, w, cb, on_index, sep, caps=None):
        """La fila de teléfonos, con el primero y el último pudiendo quedar al centro."""
        side = max(0, (self.width - w) / 2)
        cap = dp(30) if caps else 0
        sv = Snap(w + sep, len(srcs), on_index, size_hint_y=None, height=w * RATIO + dp(16) + cap)
        row = BoxLayout(size_hint=(None, 1), spacing=sep, padding=(side, dp(8), side, dp(8)))
        row.width = side * 2 + len(srcs) * w + (len(srcs) - 1) * sep
        sv.phones = []
        for i, s in enumerate(srcs):
            ph = Phone(s, w, lambda i=i: cb(i))
            sv.phones.append(ph)
            col = BoxLayout(orientation="vertical", size_hint_x=None, width=w)
            col.add_widget(ph)
            if caps:
                col.add_widget(Tx(caps[i], 15, self.sk, self.sk["mut"], halign="center"))
            row.add_widget(col)
        sv.add_widget(row)
        return sv

    def build(self, *_):
        self.clear_widgets()
        if self.key:
            self._detail()
        else:
            self._list()

    # ------------------------------------------------------------ la fila de diseños
    def _list(self):
        sk = self.sk
        root = BoxLayout(orientation="vertical")
        root.add_widget(self._top("Elige tu diseño", app().back))
        text = fs(26) * 1.4 + fs(16) * 1.4 * 4 + dp(18)          # nombre y hasta 4 líneas
        w = min(self.width * .62, (self.height - dp(62 + 16 + 24 + 76) - text) / RATIO)
        root.add_widget(Widget(size_hint_y=.4))
        self.row = self._row([image(k, self._style_of(k), 1) for k in self.keys], w, self._tap, self._index, dp(20))
        root.add_widget(self.row)
        self.dots = Dots(len(self.keys), sk)
        root.add_widget(self.dots)
        info = vbox(6, (dp(26), dp(4), dp(26), dp(8)))
        self.l_name = Tx("", 26, sk, head=True, halign="center")
        self.l_desc = Tx("", 16, sk, sk["mut"], halign="center")
        info.add_widget(self.l_name)
        info.add_widget(self.l_desc)
        root.add_widget(info)
        root.add_widget(Widget(size_hint_y=.6))
        foot = BoxLayout(size_hint_y=None, height=dp(76), padding=(dp(20), dp(4), dp(20), dp(18)))
        self.b_open = Btn("", lambda: self._tap(self.at), "main", sk, 17, 54)
        foot.add_widget(self.b_open)
        root.add_widget(foot)
        self.add_widget(root)
        self._index(self.at)
        Clock.schedule_once(lambda *_: self.row.go(self.at, False), 0)

    def _index(self, i):
        self.at = i
        k = self.keys[i]
        self.l_name.text = theme.LAYOUTS[k][0]
        self.l_desc.text = ("En uso. " if k == theme.layout else "") + MODELS[k][0]
        self.b_open.text = f"Ver {theme.LAYOUTS[k][0]}"
        self.dots.at(i)

    def _tap(self, i):
        if i != self.row.i:                  # uno de los lados: primero al centro
            self.row.go(i)
            return
        self.key = self.keys[i]
        self.style = self._style_of(self.key)
        self.build()

    # ------------------------------------------------------------ un diseño en grande
    def _detail(self):
        sk, k = self.sk, self.key
        name = theme.LAYOUTS[k][0]
        _desc, caps, cols = MODELS[k]
        root = BoxLayout(orientation="vertical")
        root.add_widget(self._top(name, self.on_back))
        w = min(self.width * .74, (self.height - dp(62 + 30 + 16 + 24 + 30 + 82 + 84)) / RATIO)
        root.add_widget(Widget())
        self.row = self._row([image(k, self.style, n) for n in (1, 2, 3)], w, lambda i: self.row.go(i),
                             lambda i: self.dots.at(i), dp(18), caps)
        root.add_widget(self.row)
        self.dots = Dots(3, sk)
        root.add_widget(self.dots)
        root.add_widget(Widget())
        root.add_widget(Tx("Colores", 16, sk, bold=True, halign="center"))
        sw = BoxLayout(size_hint_y=None, height=dp(82), padding=(dp(24), 0))
        self.sw = {}
        for st, nm, cc in cols:
            self.sw[st] = Swatch(cc, nm, lambda st=st: self._color(st), sk, on=st == self.style)
            sw.add_widget(self.sw[st])
        root.add_widget(sw)
        foot = BoxLayout(size_hint_y=None, height=dp(82), padding=(dp(20), dp(10), dp(20), dp(18)))
        self.b_use = Btn("", self.use, "main", sk, 17, 54)
        foot.add_widget(self.b_use)
        root.add_widget(foot)
        self.add_widget(root)
        self._button()

    def _color(self, st):
        self.style = st
        for s, w in self.sw.items():
            w.on = s == st
        for n, ph in enumerate(self.row.phones, 1):
            ph.show(image(self.key, st, n))
        self._button()

    def _button(self):
        same = self.key == theme.layout and self.style == theme.style
        self.b_use.text = "Ya lo estás usando" if same else f"Usar {theme.LAYOUTS[self.key][0]}"
        self.b_use.disabled = same

    def use(self):
        app().use_design(self.key, self.style)


class Dots(Widget):
    """Puntos: en cuál voy."""

    def __init__(self, n, sk, **kw):
        super().__init__(size_hint_y=None, height=dp(24), **kw)
        self.n, self.sk, self.i = n, sk, 0
        self.bind(pos=self._draw, size=self._draw)

    def at(self, i):
        self.i = i
        self._draw()

    def _draw(self, *_):
        self.canvas.clear()
        x = self.x + self.width / 2 - (self.n - 1) * dp(8)
        y = self.y + self.height / 2
        with self.canvas:
            for k in range(self.n):
                Color(*c(self.sk["ink"] if k == self.i else self.sk["mut"], 1 if k == self.i else .4))
                r = dp(4 if k == self.i else 3)
                Ellipse(pos=(x + k * dp(16) - r, y - r), size=(2 * r, 2 * r))


def open_gallery():
    a = app()
    if a.sm.has_screen("gallery"):
        a.sm.remove_widget(a.sm.get_screen("gallery"))
    a.sm.add_widget(GalleryScreen(name="gallery"))
    a.go("gallery")
