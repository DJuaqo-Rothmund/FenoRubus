"""
La matriz de un ensayo (diseño «Campo»): tratamientos × repeticiones en una pantalla. La matriz no
cambia; cambia la capa que la pinta (Fenología, Cosecha, Brix, Sanidad, Fotos) y la semana.
Vistas: Matriz, Plano (como están las hileras) y Curvas (promedio por tratamiento).
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivymd.uix.screen import MDScreen

import campo as C
import phenology as ph
import trial_design as T
from ui import campo_kit as kit
from ui.campo_kit import INST, Btn, Editor, IconBtn, Item, Seg, Slide, Spark, Tx, app, gap, icon, toast, vbox
from ui.theme import c

VIEWS = (("m", "Matriz"), ("p", "Plano"), ("c", "Curvas"))
_tex: dict = {}


def tex(text, size, font="InstMono", bold=False):
    k = (text, round(kit.fs(size), 1), font, bold)
    if k not in _tex:
        if len(_tex) > 900:
            _tex.clear()
        lb = CoreLabel(text=text, font_size=kit.fs(size), font_name=font, bold=bold)
        lb.refresh()
        _tex[k] = lb.texture
    return _tex[k]


class Board(Widget):
    """Dibuja celdas de una vez (cientos sin un widget por cada una) y avisa cuál se tocó.
    cells: [(x, y, ancho, alto, fondo | None, texto, color, borde | None, clave)] desde arriba."""

    def __init__(self, layout, on_tap, **kw):
        super().__init__(**kw)
        self.fn, self.on_tap_key = layout, on_tap
        self._hits = []
        tr = Clock.create_trigger(self.draw, -1)
        self.bind(pos=tr, size=tr)
        self.redraw = tr

    def draw(self, *_):
        self.canvas.clear()
        self._hits = []
        if self.width < dp(40) or self.height < dp(40):
            return
        with self.canvas:
            for x, y, w, h, bg, text, fg, edge, key in self.fn(self.width, self.height):
                X, Y = self.x + x, self.top - y - h
                if bg:
                    Color(*c(bg))
                    RoundedRectangle(pos=(X, Y), size=(w, h), radius=[dp(4)])
                if edge and h > dp(8):
                    Color(*c(edge[0]))
                    Line(rounded_rectangle=(X + dp(1), Y + dp(1), w - dp(2), h - dp(2), dp(4)), width=dp(edge[1]))
                if text:
                    size = 15 if h > dp(26) and w > dp(38) else 12
                    t = tex(text, size)
                    if t.width > w - dp(2):
                        t = tex(text, max(8, size * (w - dp(3)) / t.width))
                    if t.width > w:                      # no cabe ni achicado
                        t = tex("›" if text == "sigue" else "", size)
                    if t.height <= h + dp(3):
                        Color(*c(fg))
                        Rectangle(texture=t, size=t.size, pos=(X + (w - t.width) / 2, Y + (h - t.height) / 2))
                if key is not None:
                    self._hits.append((X, Y, w, h, key))

    def on_touch_down(self, t):
        if self.collide_point(*t.pos) and not t.is_mouse_scrolling:
            t.grab(self)
            t.ud["board"] = t.pos
        return super().on_touch_down(t)

    def on_touch_up(self, t):
        if t.grab_current is self:
            t.ungrab(self)
            x0, y0 = t.ud["board"]
            if abs(t.x - x0) < dp(10) and abs(t.y - y0) < dp(10):
                for x, y, w, h, key in self._hits:
                    if x - dp(1) <= t.x <= x + w + dp(1) and y - dp(1) <= t.y <= y + h + dp(1):
                        self.on_tap_key(key)
                        return True
        return super().on_touch_up(t)


class MatrixScreen(MDScreen):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.md_bg_color = c(INST["page"])
        self.tid, self.lens, self.view, self.wk, self.foc = None, "feno", "m", None, None
        self.trials: dict = {}
        self.pan = None
        self._play = None

    @property
    def t(self) -> C.Trial:
        return self.trials[self.tid]

    @property
    def col(self):
        return C.LENSES[self.lens]["color"]

    @property
    def sk(self):
        return dict(INST, acc=self.col, sel=self.col)

    def on_pre_enter(self, *_):
        from ui.campo_ui import load_trials
        self.trials = {t.uid: t for t in load_trials()}
        if self.tid not in self.trials:
            self.tid = next(iter(self.trials), None)
        self.wk = None
        self.build()

    def on_leave(self, *_):
        self.stop()

    # ------------------------------------------------------------ armado
    def build(self):
        self.clear_widgets()
        self.pan = None
        if self.tid is None:
            b = vbox(14, dp(24))
            b.pos_hint = {"center_y": .5}
            b.add_widget(Tx("Ningún ensayo tiene un diseño enlazado", 22, INST, bold=True))
            b.add_widget(Btn("Volver", app().back, "main", INST))
            self.add_widget(b)
            return
        t = self.t
        self.w = len(t.weeks) - 1 if self.wk is None else min(self.wk, len(t.weeks) - 1)
        root = BoxLayout(orientation="vertical", padding=(dp(14), dp(8), dp(14), dp(12)), spacing=dp(8))
        top = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(4))
        back = Btn("", app().back, "bare", INST, 16, 46, size_hint_x=None, width=dp(40))
        bi = icon("arrow-left", 24, INST["ink"])
        back.add_widget(bi)
        back.bind(center=lambda w, v: setattr(bi, "center", v))
        top.add_widget(back)
        nm = Btn(t.name + ("  ▾" if len(self.trials) > 1 else ""), self.pick_trial, "bare", INST, 18, 46)
        nm.halign, nm.max_lines = "left", 1
        nm.text = t.name
        top.add_widget(nm)
        if len(self.trials) > 1:
            top.add_widget(icon("chevron-down", 22, INST["mut"], size_hint=(None, 1), width=dp(28)))
            nm.size_hint_x = None
            nm.bind(texture_size=lambda w, *_: None)
            lb = tex(t.name, 18, "Inst", True)
            nm.width = min(lb.width + dp(20), dp(250))
            top.add_widget(Widget())
        top.add_widget(self._flat("map-outline", self.to_map))
        root.add_widget(top)
        head = BoxLayout(size_hint_y=None, height=dp(56), spacing=dp(8))
        col = vbox(2)
        col.pos_hint = {"center_y": .5}
        L = C.LENSES[self.lens]
        col.add_widget(Tx(L["name"], 27, INST, bold=True))
        col.add_widget(Tx(L["sub"], 15, INST, INST["mut"]))
        head.add_widget(col)
        self.l_big = Tx("", 27, INST, self.col, num=True, halign="right", pos_hint={"center_y": .5}, size_hint_x=.8)
        head.add_widget(self.l_big)
        root.add_widget(head)
        root.add_widget(Seg(VIEWS, self.view, self.set_view, self.sk, 38, 15.5))
        self.main = BoxLayout()
        root.add_widget(self.main)
        n = len(t.weeks)
        wk = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        self.b_play = self._flat("play", self.play, self.col)
        self.sl = Slide(n, self.w, self.set_week, INST, self.col)
        self.l_wk = Tx("", 14, INST, num=True, halign="right", size_hint_x=None, width=dp(74), pos_hint={"center_y": .5})
        if n > 1:
            wk.add_widget(self.b_play)
            wk.add_widget(self.sl)
        else:
            wk.add_widget(Widget())
        wk.add_widget(self.l_wk)
        root.add_widget(wk)
        root.add_widget(Seg([(k, v["name"]) for k, v in C.LENSES.items()], self.lens, self.set_lens, self.sk, 48, 14.5, prop=True))
        self.add_widget(root)
        self.body()

    def _flat(self, name, cb, color=None):
        b = IconBtn(name, cb, dict(INST, bg=INST["page"]), 44, color or INST["ink"], pos_hint={"center_y": .5})
        return b

    def week(self) -> dict:
        return self.t.weeks[self.w]

    def is_now(self) -> bool:
        return self.week()["id"] == self.t.week["id"]

    def body(self):
        t = self.t
        self.l_big.text = t.total(self.lens, self.week()["id"])
        self.l_wk.text = f"S{ph.week_of_year(self.week())}" + (" hoy" if self.is_now() else "")
        self.main.clear_widgets()
        if self.view == "c":
            self._curves()
            return
        rows = len(t.reps) + 1 if self.view == "m" else 0
        fn = self._matrix if self.view == "m" else self._plano
        if self.view == "p" and T.is_sectors(t.d):
            fn, rows = self._list_sectors, len(t.walk)
        self.board = Board(fn, self.tap_cell)
        need = dp(34) * rows + dp(30)
        if self.view == "p" and not T.is_sectors(t.d):
            need = dp(17) * max(len(r["items"]) for r in t.d["rows"]) + dp(26)
        sv = ScrollView(do_scroll_x=False, bar_width=dp(2))
        self.board.size_hint_y = None
        fit = lambda *_: setattr(self.board, "height", max(need, sv.height))   # noqa: E731
        sv.bind(height=fit)
        fit()
        sv.add_widget(self.board)
        self.main.add_widget(sv)

    # ------------------------------------------------------------ vistas
    def _cell(self, key, short=False):
        """(fondo, texto, color del texto, borde) de una parcela en la capa y semana elegidas."""
        t, wid = self.t, self.week()["id"]
        v = t.value(self.lens, key, wid)
        nx = self.lens == "feno" and self.is_now() and key == self._next
        name = t.label(key).replace(" ", "")
        if v is None or (v == 0 and self.lens in ("san", "fotos")):
            if t.map.get(key) is None or (self.lens == "feno" and not t.needs(key)):
                return "#131A1F", name if short else "", "#5B6B75", None
            return "#151D23", name if short else "sigue" if nx else "", self.col if nx else "#7F8E97", (self.col, 1.6) if nx else ("#2C3943", .8)
        bg, fg = C.shade(self.col, t.number(self.lens, v), *self._bounds)
        return bg, name if short else C.fmt(self.lens, v), fg, None

    def _prep(self):
        self._bounds = self.t.bounds(self.lens)
        self._next = self.t.next_pending()

    def _matrix(self, W, H):
        t = self.t
        self._prep()
        g, left, top = dp(4), dp(34), dp(28)
        n, m = len(t.treats), len(t.reps)
        w = (W - left - g * (n - 1)) / n
        h = min(dp(110), (H - top - g * (m - 1)) / m)
        have = set(t.walk)
        for j, x in enumerate(t.treats):
            yield left + j * (w + g), 0, w, top, None, x["code"], INST["mut"], None, ("t", x["code"])
        for i, r in enumerate(t.reps):
            y = top + i * (h + g)
            yield 0, y, left - g, h, None, t.rep(r) if m > 1 else "", INST["mut"], None, None
            for j, x in enumerate(t.treats):
                k = (x["code"], r)
                if k in have:
                    bg, tx_, fg, ed = self._cell(k)
                    yield left + j * (w + g), y, w, h, bg, tx_, fg, ed, k

    def _plano(self, W, H):
        t = self.t
        self._prep()
        rows = t.d["rows"]
        g, top = dp(6), dp(24)
        w = (W - g * (len(rows) - 1)) / len(rows)
        sp = t.d["spacing"]
        L = max((T.row_length(r, sp) for r in rows), default=1) or 1
        k = (H - top) / L
        north = (t.d.get("head") or "N") == "S"           # la cabecera al sur va abajo
        for i, r in enumerate(rows):
            x = i * (w + g)
            yield x, 0, w, top, None, r["name"].replace("Hilera ", ""), INST["mut"], None, None
            for it, (a, b) in zip(r["items"], T.positions(r, sp)):
                if b <= a:
                    continue
                y0, y1 = (L - b, L - a) if north else (a, b)
                y, h = top + y0 * k + dp(1), max(dp(1), (y1 - y0) * k - dp(2))
                if it["t"] == "plot":
                    key = (it["code"], it["rep"])
                    bg, tx_, fg, ed = self._cell(key, True)
                    yield x, y, w, h, bg, tx_, fg, ed, key
                else:
                    yield x, y, w, h, "#24485E" if it["t"] == "drain" else "#131A1F", "", "#000000", None, None

    def _list_sectors(self, W, H):
        t = self.t
        self._prep()
        h = min(dp(64), H / max(1, len(t.walk)) - dp(4))
        names = {(b["code"], b["rep"]): b["name"] for b in t.d["blocks"]}
        for i, k in enumerate(t.walk):
            bg, tx_, fg, ed = self._cell(k)
            yield 0, i * (h + dp(4)), W * .68, h, "#151D23", f"{t.label(k)}  {names.get(k, '')}", INST["ink"], None, k
            yield W * .69, i * (h + dp(4)), W * .31, h, bg, tx_, fg, ed, k

    def _curves(self):
        t, lens = self.t, self.lens
        sv = ScrollView(do_scroll_x=False, bar_width=0)
        b = vbox(4, (0, dp(4), 0, dp(8)))
        sv.add_widget(b)
        self.main.add_widget(sv)
        se = {x["code"]: t.series(lens, x["code"]) for x in t.treats}
        vals = [v for s in se.values() for _i, v in s]
        if not vals:
            b.add_widget(gap(20))
            b.add_widget(Tx("Todavía no hay datos de esta capa en la temporada. Toca una celda de la matriz para anotar el primero.", 17, INST))
            return
        hi, lo = max(vals), min(vals)
        lo = 0 if lens in ("kg", "san", "fotos") else max(0, lo - max(.5, (hi - lo) * .1))
        hi = hi + max(.05, (hi - lo) * .06)
        chart = Widget(size_hint_y=None, height=dp(236))
        lab = lambda v: (ph.code_str(int(round(v))) if lens == "feno" else f"{v:.{1 if hi < 20 else 0}f}".replace(".", ","))   # noqa: E731

        def draw(w, *_):
            w.canvas.clear()
            n = len(t.weeks)
            x0, x1, y0, y1 = w.x + dp(36), w.x + w.width - dp(10), w.y + dp(26), w.y + w.height - dp(8)
            X = lambda i: x0 + (x1 - x0) * (i / (n - 1) if n > 1 else .5)      # noqa: E731
            Y = lambda v: y0 + (y1 - y0) * (v - lo) / ((hi - lo) or 1)         # noqa: E731
            with w.canvas:
                for q in range(4):
                    v = lo + (hi - lo) * q / 3
                    Color(*c("#26323A"))
                    Rectangle(pos=(x0, Y(v)), size=(x1 - x0, dp(1)))
                    tx_ = tex(lab(v), 13)
                    Color(*c(INST["mut"]))
                    Rectangle(texture=tx_, size=tx_.size, pos=(w.x, Y(v) - tx_.height / 2))
                Color(*c("#5B6B75"))
                Rectangle(pos=(X(self.w), y0), size=(dp(1), y1 - y0))
                step = max(1, round(n / 6))
                for i in range(0, n, step):
                    tx_ = tex(str(ph.week_of_year(t.weeks[i])), 13)
                    Color(*c(INST["mut"]))
                    Rectangle(texture=tx_, size=tx_.size, pos=(X(i) - tx_.width / 2, w.y))
                order = sorted(t.treats, key=lambda x: x["code"] == self.foc)
                for x in order:
                    s, on = se[x["code"]], self.foc in (None, x["code"])
                    Color(*c(self.tcol(x) if on else "#3A4852"))
                    if len(s) > 1:
                        Line(points=[q for i, v in s for q in (X(i), Y(v))], width=dp(2.4 if self.foc == x["code"] else 1.5), joint="round")
                    for i, v in s:
                        r = dp(5 if i == self.w else 2.6)
                        Ellipse(pos=(X(i) - r, Y(v) - r), size=(2 * r, 2 * r))
        chart.bind(pos=draw, size=draw)
        b.add_widget(chart)
        b.add_widget(gap(6))
        # el último promedio hasta la semana elegida (esta semana puede no tener datos todavía)
        at = max((i for s in se.values() for i, _v in s if i <= self.w), default=self.w)
        b.add_widget(Tx(f"Promedio por tratamiento, semana {ph.week_of_year(t.weeks[at])}", 15, INST, INST["mut"]))
        cur = [(x, dict(se[x["code"]]).get(at)) for x in t.treats]
        mx = max((v for _x, v in cur if v is not None), default=1) or 1
        for x, v in sorted(cur, key=lambda q: -(q[1] if q[1] is not None else -1)):
            on = self.foc in (None, x["code"])
            k = 0 if v is None else max(.03, (v - lo) / ((mx - lo) or 1))
            val = "–" if v is None else lab(v) if lens == "feno" else f"{v:.{2 if lens == 'kg' else 1}f}".replace(".", ",")
            b.add_widget(Bar(x["name"] or x["code"], k, val, self.tcol(x) if on else "#3A4852", lambda cd=x["code"]: self.focus_t(cd)))

    def tcol(self, x) -> str:
        """El color del tratamiento en el diseño, aclarado si no se distingue del fondo oscuro."""
        r = C._rgb(x["color"])
        while C.luminance(r) < .16:
            r = tuple(round(v + (255 - v) * .22) for v in r)
        return "#%02X%02X%02X" % r

    def focus_t(self, code):
        self.foc = None if self.foc == code else code
        self.body()

    # ------------------------------------------------------------ acciones
    def set_view(self, v):
        self.view, self.foc = v, None
        self.build_keep()

    def set_lens(self, k):
        self.lens = k
        t = self.t
        # si esta semana aún no hay datos de la capa, muestra la última que tiene
        if k in ("kg", "brix") and not t.all_values(k, self.week()["id"]):
            for i in range(len(t.weeks) - 1, -1, -1):
                if t.all_values(k, t.weeks[i]["id"]):
                    self.w = i
                    toast(self, f"Semana {ph.week_of_year(t.weeks[i])}: la última con datos", None, INST)
                    break
        self.build_keep()

    def build_keep(self):
        self.stop()
        self.wk = self.w
        self.build()

    def set_week(self, i):
        self.w = i
        self.body()

    def play(self):
        if self._play:
            self.stop()
            return
        self.b_play.set("pause")
        self.sl.value = self.w = 0
        self.body()

        def step(_dt):
            if self.w >= len(self.t.weeks) - 1:
                self.stop()
                return False
            self.w += 1
            self.sl.value = self.w
            self.body()
        self._play = Clock.schedule_interval(step, .7)

    def stop(self):
        if self._play:
            self._play.cancel()
            self._play = None
            self.b_play.set("play")

    def tap_cell(self, key):
        self.stop()
        if key[0] == "t" and isinstance(key[1], str):
            self.view, self.foc = "c", key[1]
            self.build_keep()
            return
        self.open_cell(key)

    def pick_trial(self):
        if len(self.trials) < 2:
            return
        p = self.panel("Ensayos")
        for t in self.trials.values():
            n = t.progress()
            p.add_widget(Item(t.name, f"{len(t.treats)} × {len(t.reps)}" + (f", {n[0]} de {n[1]} esta semana" if n[1] else ""),
                              lambda u=t.uid: self.set_trial(u), sk=INST, right="abierto" if t.uid == self.tid else ""))

    def set_trial(self, uid):
        self.tid, self.wk, self.foc = uid, None, None
        self.build()

    def to_map(self):
        """Al mapa, en este ensayo."""
        a = app()
        a.open_crops()
        s = a.sm.get_screen("crops")
        if hasattr(s, "go_trial"):
            uid = self.tid
            Clock.schedule_once(lambda *_: s.map is not None and s.map.bounds_of(uid) and s.go_trial(uid), .1)

    # ------------------------------------------------------------ ficha de una parcela
    def panel(self, title, sub=""):
        self.close()
        ov = FloatLayout()
        veil = Veil(self.close)
        with veil.canvas:
            Color(0, 0, 0, .6)
            vr = Rectangle()
        veil.bind(pos=lambda *_: setattr(vr, "pos", veil.pos), size=lambda *_: setattr(vr, "size", veil.size))
        ov.add_widget(veil)
        box = Solid(orientation="vertical", size_hint=(1, None), pos_hint={"x": 0, "y": 0}, padding=(dp(16), dp(10), dp(16), 0))
        with box.canvas.before:
            Color(*c(INST["bg"]))
            br = RoundedRectangle(radius=[dp(14), dp(14), 0, 0])
        box.bind(pos=lambda *_: setattr(br, "pos", box.pos), size=lambda *_: setattr(br, "size", box.size))
        hd = BoxLayout(size_hint_y=None, height=dp(58))
        col = vbox(0)
        col.pos_hint = {"center_y": .5}
        col.add_widget(Tx(title, 22, INST, bold=True))
        if sub:
            col.add_widget(Tx(sub, 15, INST, INST["mut"]))
        hd.add_widget(col)
        hd.add_widget(IconBtn("close", self.close, INST, 46, pos_hint={"center_y": .5}))
        box.add_widget(hd)
        sv = ScrollView(do_scroll_x=False, bar_width=0)
        b = vbox(6, (0, dp(6), 0, dp(18)))
        sv.add_widget(b)
        box.add_widget(sv)
        b.bind(height=lambda *_: setattr(box, "height", min(self.height * .9, b.height + dp(70))))
        ov.add_widget(box)
        self.add_widget(ov)
        self.pan = ov
        return b

    def close(self, *_):
        if self.pan is not None:
            self.remove_widget(self.pan)
            self.pan = None

    def open_cell(self, key):
        t = self.t
        row = t.row_name(key)
        b = self.panel(t.label(key), t.treat_name(key[0]) + (f", {row[:1].lower()}{row[1:]}" if row else ""))
        if not self.is_now():
            v = t.value(self.lens, key, self.week()["id"])
            b.add_widget(Tx(f"Semana {ph.week_of_year(self.week())}: {C.fmt(self.lens, v) or 'sin dato'}", 18, INST, bold=True))
            b.add_widget(Btn("Anotar en la semana de hoy", lambda: self._now(key), "main", self.sk, 17, 54))
        else:
            b.add_widget(Editor(t, key, self.lens, lambda u: self.saved(key, u), self.sk,
                                "Guardar y seguir" if self.lens == "feno" and t.next_pending(key) else "Guardar", self.col))
        b.add_widget(gap(4))
        for k, L in C.LENSES.items():
            if k == self.lens:
                continue
            h = t.history(k, key)
            v = t.value(k, key)
            last = next((t.value(k, key, w["id"]) for w in reversed(t.weeks) if t.value(k, key, w["id"])), None)
            b.add_widget(Hist(L["name"], h, len(t.weeks), L["color"], C.fmt(k, v) if v else C.fmt(k, last) if last else "–", bool(v),
                              lambda k=k: self._other(k, key)))

    def _other(self, k, key):
        self.lens = k
        self.w = len(self.t.weeks) - 1
        self.build_keep()
        self.open_cell(key)

    def _now(self, key):
        self.w = len(self.t.weeks) - 1
        self.build_keep()
        self.open_cell(key)

    def saved(self, key, u):
        t = self.t

        def back():
            kit.undo(t, u)
            self.build_keep()
        nx = t.next_pending(key) if u["kind"] == "feno" else None
        self.build_keep()
        if nx:
            self.open_cell(nx)
        toast(self, f"{t.label(key)} guardado" + (f". Sigue {t.label(nx)}" if nx else ""), back, INST)

    def on_back(self) -> bool:
        if self.pan is not None:
            self.close()
            return True
        return False


class Veil(ButtonBehavior, Widget):
    def __init__(self, cb, **kw):
        super().__init__(**kw)
        self.bind(on_release=lambda *_: cb())


class Solid(BoxLayout):
    """Caja que no deja pasar los toques a lo que está detrás."""

    def on_touch_down(self, t):
        if not self.collide_point(*t.pos):
            return False
        super().on_touch_down(t)
        return True


class Bar(ButtonBehavior, BoxLayout):
    """Nombre, barra y valor de un tratamiento."""

    def __init__(self, name, k, val, color, cb, **kw):
        super().__init__(orientation="vertical", size_hint_y=None, height=dp(48), padding=(0, dp(4)), spacing=dp(3), **kw)
        r = BoxLayout(size_hint_y=None, height=dp(22))
        r.add_widget(Tx(name, 15, INST, max_lines=1, shorten=True, shorten_from="right"))
        r.add_widget(Tx(val, 15, INST, num=True, halign="right", size_hint_x=None, width=dp(70)))
        self.add_widget(r)
        w = Widget(size_hint_y=None, height=dp(12))
        with w.canvas:
            Color(*c("#1B252C"))
            a = RoundedRectangle(radius=[dp(3)])
            Color(*c(color))
            z = RoundedRectangle(radius=[dp(3)])

        def lay(w, *_):
            a.pos, a.size, z.pos, z.size = w.pos, w.size, w.pos, (w.width * k, w.height)
        w.bind(pos=lay, size=lay)
        self.add_widget(w)
        self.bind(on_release=lambda *_: cb())


class Hist(ButtonBehavior, BoxLayout):
    """Una capa de la parcela: su curva y el último valor (gris si no es de esta semana)."""

    def __init__(self, name, h, n, color, val, now, cb, **kw):
        super().__init__(size_hint_y=None, height=dp(48), spacing=dp(10), **kw)
        with self.canvas.before:
            Color(*c(INST["line"]))
            ln = Rectangle()
        self.bind(pos=lambda *_: setattr(ln, "pos", (self.x, self.y + self.height)), size=lambda *_: setattr(ln, "size", (self.width, dp(1))))
        self.add_widget(Tx(name, 16, INST, size_hint_x=None, width=dp(86), pos_hint={"center_y": .5}))
        self.add_widget(Spark(h, n, color))
        self.add_widget(Tx(val, 16, INST, INST["ink"] if now else INST["mut"], num=True, halign="right", size_hint_x=None, width=dp(66),
                           pos_hint={"center_y": .5}))
        self.bind(on_release=lambda *_: cb())


def open_matrix(uid=None, lens=None):
    from ui.plantas_ui import _screen
    s = _screen(MatrixScreen, "campo_matriz")
    s.tid = uid or s.tid
    s.view, s.foc = "m", None
    if lens:
        s.lens = lens
    app().go("campo_matriz")
