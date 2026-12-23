"""Interruptor «Lista / Plano» del muestreo: dos mitades con íconos dibujados (tarjetas con su
miniatura; hileras con parcelas) y el botón chico «Hoy»."""
from __future__ import annotations

from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import BooleanProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.utils import get_color_from_hex as hexc

from ui import theme

BERRY = "#A8184A"


def draw_icon(canvas, kind: str, cx: float, cy: float, s: float, color):
    """Ícono de 24×24 (escalado a s) centrado en (cx, cy)."""
    k = s / 24.0
    x0, y0 = cx - s / 2, cy - s / 2

    def r(x, y, w, h, a=1.0):           # coordenadas del ícono (y hacia abajo)
        Color(*color[:3], a)
        RoundedRectangle(pos=(x0 + x * k, y0 + (24 - y - h) * k), size=(w * k, h * k), radius=[k])

    with canvas:
        if kind == "list":
            for y in (4, 10, 16):
                r(3, y, 4, 4)
                r(9, y + 1, 12 if y < 16 else 9, 2)
        else:
            for x, cells in ((3, ((3, 6, 1), (11, 4, .5), (17, 4, 1))),
                             (10, ((3, 3, .5), (8, 7, 1), (17, 4, .5))),
                             (17, ((3, 5, 1), (10, 5, .5), (17, 4, 1)))):
                for y, h, a in cells:
                    r(x, y, 4, h, a)


class _Half(ButtonBehavior, Widget):
    kind = StringProperty("list")
    selected = BooleanProperty(False)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(pos=self._draw, size=self._draw, selected=self._draw)

    def _draw(self, *_):
        self.canvas.clear()
        if self.selected:
            with self.canvas:
                Color(*hexc(BERRY))
                RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(10)] * 4)
        draw_icon(self.canvas, self.kind, self.center_x, self.center_y, dp(20),
                  (1, 1, 1, 1) if self.selected else hexc(BERRY))


class ViewToggle(BoxLayout):
    """mode: "lista" | "plano"; on_mode(mode) al tocar."""
    mode = StringProperty("lista")

    def __init__(self, on_mode=None, **kw):
        kw.setdefault("size_hint", (None, None))
        kw.setdefault("size", (dp(92), dp(36)))
        super().__init__(padding=dp(2), spacing=dp(2), **kw)
        self.on_mode_cb = on_mode
        self.a = _Half(kind="list")
        self.b = _Half(kind="plan")
        for h, m in ((self.a, "lista"), (self.b, "plano")):
            h.bind(on_release=lambda _w, m=m: self._pick(m))
            self.add_widget(h)
        self.bind(pos=self._frame, size=self._frame, mode=self._sel)
        self._sel()

    def _sel(self, *_):
        self.a.selected, self.b.selected = self.mode == "lista", self.mode == "plano"

    def _frame(self, *_):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*hexc(BERRY))
            Line(rounded_rectangle=(self.x + dp(.75), self.y + dp(.75), self.width - dp(1.5),
                                    self.height - dp(1.5), dp(12)), width=dp(1.2))

    def _pick(self, m):
        self.mode = m
        if self.on_mode_cb:
            self.on_mode_cb(m)


class TodayChip(ButtonBehavior, BoxLayout):
    """Botón chico «Hoy» (va a la semana actual)."""

    def __init__(self, **kw):
        kw.setdefault("size_hint", (None, None))
        kw.setdefault("size", (dp(62), dp(28)))
        super().__init__(padding=(dp(8), 0), spacing=dp(4), **kw)
        from ui.plantas_ui import ic
        self.add_widget(Label(text=ic("calendar-today", theme.INK, 14) + " [b]Hoy[/b]", markup=True,
                              color=hexc(theme.INK), font_size=dp(12)))
        self.bind(pos=self._draw, size=self._draw)

    def _draw(self, *_):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*hexc("#CFE3D4"))
            Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(14)), width=dp(1))

    def on_press(self):
        self.opacity = .6

    def on_release(self):
        self.opacity = 1
