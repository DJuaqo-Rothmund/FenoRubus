"""Muestreo sobre el plano: el dibujo del diseño del ensayo con cada parcela tocable.
Tocar una parcela abre su registro de la semana; las completas quedan con su color lleno y un
visto, las pendientes en color suave con borde."""
from __future__ import annotations

from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.relativelayout import RelativeLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.utils import get_color_from_hex as hexc

import trial_design as T
from ui import theme
from ui.plantas_ui import ic

MIN_PLOT = 40          # alto mínimo de una parcela (dp), para que se pueda tocar
MAX_H = 2600           # alto máximo del dibujo (dp)


def _ink(color: str) -> str:
    r, g, b, _ = hexc(color)
    return "#1C2B22" if (0.299 * r + 0.587 * g + 0.114 * b) > .62 else "#FFFFFF"


class PlotCell(ButtonBehavior, Widget):
    """Una parcela del plano."""

    def __init__(self, color: str, text: str, state: str, **kw):
        super().__init__(**kw)
        self.color, self.state_ = color, state          # state: done | todo | none
        self.lab = Label(text=text, markup=True, font_size=dp(11.5), bold=True, halign="center",
                         valign="middle")
        self.add_widget(self.lab)
        self.bind(pos=self._draw, size=self._draw)
        self._draw()

    def _draw(self, *_):
        self.canvas.before.clear()
        base = hexc(self.color)
        with self.canvas.before:
            if self.state_ == "done":
                Color(*base[:3], 1)
            elif self.state_ == "todo":
                Color(*base[:3], .28)
            else:
                Color(.75, .75, .75, .35)
            RoundedRectangle(pos=(self.x + dp(1), self.y + dp(1)),
                             size=(self.width - dp(2), self.height - dp(2)), radius=[dp(4)])
            if self.state_ == "todo":
                Color(*base[:3], .95)
                Line(rounded_rectangle=(self.x + dp(1.5), self.y + dp(1.5), self.width - dp(3),
                                        self.height - dp(3), dp(4)), width=dp(1.3))
        self.lab.pos, self.lab.size = self.pos, self.size
        self.lab.text_size = self.size
        self.lab.color = hexc(_ink(self.color) if self.state_ == "done" else "#1C2B22")

    def on_press(self):
        self.opacity = .6

    def on_release(self):
        self.opacity = 1


class PlanSampling(RelativeLayout):
    """El plano del diseño para el muestreo.
    mapping: {(código, repetición del diseño): id de la parcela}; done: {id: bool};
    on_pick(id) al tocar una parcela del ensayo."""

    def __init__(self, design: dict, mapping: dict, done: dict, on_pick, width: float, values=None,
                 min_h: float | None = None, **kw):
        super().__init__(size_hint=(1, None), **kw)
        self.d = T.normalize(design)
        self.mapping, self.done, self.on_pick = mapping, done, on_pick
        self.values = values or {}           # {id de la parcela: texto} (Registros rápidos)
        self.min_h = min_h                   # alto mínimo del plano (ocupar la pantalla)
        self.build(width)

    def build(self, width: float):
        self.clear_widgets()
        self.canvas.clear()
        d = self.d
        rows = d["rows"]
        if not rows:
            self.height = dp(40)
            return
        sp = d["spacing"]
        cols = rows[::-1] if T.rows_reversed(d) else rows
        # solo las hileras del ensayo: las de borde (sin parcelas) no se dibujan
        cols = [r for r in cols if any(it["t"] == "plot" for it in r["items"])] or cols
        flip = bool(d.get("flip"))
        geo = []                     # por hilera: [(a, b, item|grupo)]
        min_len, longest = None, 0.0
        for row in cols:
            pos = T.positions(row, sp)
            grp = {}
            for g in T.groups(row):
                for k in g["parts"]:
                    grp[k] = g
            segs, seen = [], set()
            for k, (it, (a, b)) in enumerate(zip(row["items"], pos)):
                if b - a <= 0:
                    continue
                g = grp.get(k)
                if it["t"] == "plot" and g is not None:
                    if id(g) in seen:
                        continue
                    seen.add(id(g))
                    ga, gb = pos[g["parts"][0]][0], pos[g["parts"][-1]][1]
                    segs.append((ga, gb, "plot", g))
                    min_len = (gb - ga) if min_len is None else min(min_len, gb - ga)
                elif k not in grp:
                    segs.append((a, b, it["t"] if it["t"] != "gap" else it["kind"], it))
            geo.append((row, segs))
            longest = max(longest, pos[-1][1] if pos else 0)
        head_h, foot_h = dp(30), dp(22)
        # Escala por tramos, igual para todas las hileras (quedan alineadas): donde alguna hilera
        # tiene parcela, a escala; donde ninguna tiene (bordes, cabeceras), apretado.
        cuts = sorted({0.0, longest} | {round(x, 3) for _, segs in geo for a, b, _k, _o in segs for x in (a, b)})
        plots = [(a, b) for _, segs in geo for a, b, kind, _o in segs if kind == "plot"]
        active = [any(a < (m0 + m1) / 2 < b for a, b in plots) for m0, m1 in zip(cuts, cuts[1:])]
        act_len = sum(m1 - m0 for (m0, m1), on in zip(zip(cuts, cuts[1:]), active) if on) or longest
        k = dp(MIN_PLOT) / min_len if min_len else dp(3)
        k = max(k, dp(360) / act_len)
        k = min(k, dp(MAX_H) / act_len)
        if self.min_h:                       # que ocupe al menos ese alto (pantalla completa)
            k = max(k, (self.min_h - dp(52)) / act_len)
        ys, y = [0.0], 0.0
        for (m0, m1), on in zip(zip(cuts, cuts[1:]), active):
            y += (m1 - m0) * k if on else min((m1 - m0) * k, dp(10))
            ys.append(y)
        body = y

        def scale(m):
            import bisect
            i = min(max(bisect.bisect_right(cuts, m) - 1, 0), len(cuts) - 2)
            m0, m1 = cuts[i], cuts[i + 1]
            f = (m - m0) / (m1 - m0) if m1 > m0 else 0
            return ys[i] + f * (ys[i + 1] - ys[i])
        self.height = head_h + body + foot_h
        pad = dp(4)
        n = len(geo)
        col_w = (width - pad * 2) / n
        gap = min(dp(6), col_w * .12)
        top = self.height - head_h            # y de la cabecera (si no está dada vuelta)

        def y_of(m):                          # metros desde la cabecera → y de Kivy
            return (foot_h + scale(m)) if flip else (top - scale(m))

        with self.canvas:
            Color(*hexc("#F4F1EA"))
            Rectangle(pos=(0, foot_h), size=(width, body))
        head = d.get("head") or ""
        heads = getattr(T, "HEADS", {})
        cab = "Cabecera" + (f" ({heads[head]})" if head in heads else "") + (" abajo" if flip else " arriba")
        self.add_widget(self._text(cab, 0, 0, width, foot_h, 10.5, "#5B6B60"))
        for i, (row, segs) in enumerate(geo):
            x = pad + i * col_w + gap / 2
            w = col_w - gap
            name = row["name"].replace("Hilera ", "H") if n > 6 else row["name"]
            self.add_widget(self._text(name, x, top + dp(4), w, dp(20), 10.5, "#1C2B22", bold=True))
            for a, b, kind, obj in segs:
                y1, y2 = y_of(a), y_of(b)
                y0, h = min(y1, y2), abs(y2 - y1)
                if kind != "plot":
                    with self.canvas:
                        Color(*hexc("#BFC6BC" if kind == "drain" else "#E2DED4"))
                        Rectangle(pos=(x + w * .3, y0), size=(w * .4, h))
                    continue
                g = obj
                tr = T.treatment(d, g["code"]) or {}
                vid = self.mapping.get((g["code"], g["rep"]))
                state = "none" if vid is None else ("done" if self.done.get(vid) else "todo")
                label = f"{g['code']}\nR{g['rep'] + 1}" if w < dp(46) else f"{g['code']} R{g['rep'] + 1}"
                if state == "done" and h >= dp(30):
                    label = ic("check-circle", None, 13) + "\n" + label
                elif state == "done":
                    label = ic("check-circle", None, 11) + " " + label
                if vid is not None and self.values.get(vid):
                    label += ("\n" if h >= dp(30) else " ") + f"[b]{self.values[vid]}[/b]"
                cell = PlotCell(tr.get("color", "#888888"), label, state, size_hint=(None, None),
                                size=(w, h), pos=(x, y0))
                if vid is not None:
                    cell.bind(on_release=lambda _w, v=vid: self.on_pick(v))
                self.add_widget(cell)

    @staticmethod
    def _text(t, x, y, w, h, size, color, bold=False):
        lab = Label(text=t, font_size=dp(size), bold=bold, color=hexc(color), size_hint=(None, None),
                    pos=(x, y), size=(w, h), halign="center", valign="middle", shorten=True)
        lab.text_size = (w, h)
        return lab
