"""Piezas del diseño «Campo» (mapa y matriz): letras propias, textos que nunca se cortan,
botones, filas, barra deslizante y el editor de una parcela (el mismo en las dos pantallas)."""
from __future__ import annotations

import os

from kivy.core.text import LabelBase
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivymd.app import MDApp

import campo as C
import phenology as ph
from platform_utils import resource_path
from ui import theme
from ui.theme import c

_F = lambda n: resource_path("assets", "fonts", n)   # noqa: E731
LabelBase.register("Campo", _F("Manrope-Medium.ttf"), fn_bold=_F("Manrope-Bold.ttf"))
LabelBase.register("CampoX", _F("Manrope-ExtraBold.ttf"))
LabelBase.register("Inst", _F("IBMPlexSansCondensed-Regular.ttf"), fn_bold=_F("IBMPlexSansCondensed-SemiBold.ttf"))
LabelBase.register("InstMono", _F("IBMPlexMono-Medium.ttf"))

LIGHT = {"font": "Campo", "head": "CampoX", "num": "CampoX", "bg": "#FFFFFF", "ink": "#16241A", "mut": "#55645A",
         "soft": "#EDF2EC", "line": "#E0E7DF", "acc": "#1D6B3F", "on": "#FFFFFF", "sel": "#16241A", "selon": "#FFFFFF",
         "r": 15, "soil": "#D3AC86", "path": "#E9D3B8", "land": ("#5F9149", "#7DA857", "#6A9A66", "#93B26A"),
         "row": "#3F6F37", "dot": "#1D4A22"}
WARM = dict(LIGHT, bg="#FFFBF5", ink="#3A2418", mut="#75594A", soft="#F6EADD", line="#EADBCB", acc="#A9481F",
            sel="#3A2418", soil="#D9A878", path="#F0DCC2", land=("#96954F", "#ADA058", "#878A58", "#B8AC6C"),
            row="#66652F", dot="#45451C")
NIGHT = dict(LIGHT, bg="#141A17", ink="#E9EFE9", mut="#A3B1A7", soft="#232D27", line="#2C3730", acc="#5FCB8A",
             on="#0C140F", sel="#E9EFE9", selon="#141A17", soil="#2B2720", path="#4A4235",
             land=("#28402A", "#314B2F", "#2B4536", "#3A5236"), row="#4F7F4B", dot="#A8D59C")
INST = {"font": "Inst", "head": "Inst", "num": "InstMono", "bg": "#172026", "ink": "#E8EDF0", "mut": "#9AA9B2",
        "soft": "#22303A", "line": "#26323A", "acc": "#FFB547", "on": "#14100A", "sel": "#FFB547", "selon": "#14100A",
        "r": 6, "page": "#0F1519"}


def skin() -> dict:
    """Los colores del mapa según los colores elegidos para la app."""
    if theme.is_dark():
        return NIGHT
    return WARM if theme.style in ("atardecer", "lino") else LIGHT


def app():
    return MDApp.get_running_app()


def fs(v: float) -> float:
    """La letra crece con la del teléfono, hasta donde el diseño la aguanta."""
    return min(sp(v), dp(v * 1.18))


class Tx(Label):
    """Texto a lo ancho: ocupa las líneas que necesite."""

    def __init__(self, text="", size=15, sk=LIGHT, color=None, bold=False, head=False, num=False, halign="left", **kw):
        kw.setdefault("size_hint_y", None)
        super().__init__(text=text, font_size=fs(size), bold=bold, halign=halign, valign="middle",
                         font_name=sk["num"] if num else sk["head"] if head else sk["font"],
                         color=c(color or sk["ink"]), **kw)
        self.text_size = (self.width, None)
        self.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                  texture_size=lambda w, v: setattr(w, "height", v[1]))


def icon(name: str, size=24, color="#16241A", **kw) -> Label:
    from kivymd import fonts_path
    from kivymd.icon_definitions import md_icons
    kw.setdefault("size_hint", (None, None))
    lb = Label(text=md_icons.get(name, ""), font_name=os.path.join(fonts_path, "materialdesignicons-webfont.ttf"),
               font_size=dp(size), color=c(color), **kw)
    if kw["size_hint"] == (None, None):
        lb.size = (dp(size + 6), dp(size + 6))
    return lb


class Btn(ButtonBehavior, Label):
    """Botón de texto. kind: main (color principal) | soft | sel (elegido) | bare."""
    kind = StringProperty("soft")
    dim = NumericProperty(0)          # 1 mientras se aprieta

    def __init__(self, text, cb=None, kind="soft", sk=LIGHT, size=16, height=52, radius=None, **kw):
        self.sk, self._r = sk, sk["r"] if radius is None else radius
        kw.setdefault("size_hint_y", None)
        super().__init__(text=text, font_name=sk["font"], bold=True, font_size=fs(size), halign="center", valign="middle",
                         height=dp(height), shorten="\n" not in text, shorten_from="right", max_lines=2, padding=(dp(8), 0), **kw)
        self.kind = kind
        with self.canvas.before:
            self._col = Color()
            self._bg = RoundedRectangle(radius=[dp(self._r)])
        self.bind(pos=self._lay, size=self._lay, kind=self._lay, dim=self._lay, disabled=self._lay)
        self._lay()
        if cb:
            self.bind(on_release=lambda *_: cb())

    def _lay(self, *_):
        sk, k = self.sk, self.kind
        bg, fg = {"main": (sk["acc"], sk["on"]), "soft": (sk["soft"], sk["ink"]), "sel": (sk["sel"], sk["selon"]),
                  "bare": ("#00000000", sk["ink"])}[k]
        col = c(bg)
        self._col.rgba = [*(x * (1 - .14 * self.dim) for x in col[:3]), (col[3] if len(col) > 3 else 1) * (.4 if self.disabled else 1)]
        self.color = self.disabled_color = c(fg)
        self._bg.pos, self._bg.size = self.pos, self.size
        self.text_size = (self.width, None)

    def on_state(self, *_):
        self.dim = 1 if self.state == "down" else 0


class IconBtn(ButtonBehavior, Widget):
    """Botón cuadrado flotante con un ícono."""

    def __init__(self, name, cb, sk=LIGHT, size=46, color=None, **kw):
        super().__init__(size_hint=(None, None), size=(dp(size), dp(size)), **kw)
        with self.canvas.before:
            Color(0, 0, 0, .16)
            self._sh = RoundedRectangle(radius=[dp(sk["r"])])
            Color(*c(sk["bg"]))
            self._bg = RoundedRectangle(radius=[dp(sk["r"])])
        self.lb = icon(name, 23, color or sk["ink"])
        self.add_widget(self.lb)
        self.bind(pos=self._lay, size=self._lay)
        self.bind(on_release=lambda *_: cb())

    def set(self, name=None, color=None):
        from kivymd.icon_definitions import md_icons
        if name:
            self.lb.text = md_icons.get(name, "")
        if color:
            self.lb.color = c(color)

    def _lay(self, *_):
        self._bg.pos, self._bg.size = self.pos, self.size
        self._sh.pos, self._sh.size = (self.x, self.y - dp(2)), self.size
        self.lb.pos = (self.x + (self.width - self.lb.width) / 2, self.y + (self.height - self.lb.height) / 2)


class Item(ButtonBehavior, BoxLayout):
    """Fila de lista: punto de color o ícono, título, detalle y algo a la derecha."""

    def __init__(self, title, sub="", cb=None, dot=None, ico=None, right="", sk=LIGHT, **kw):
        super().__init__(size_hint_y=None, spacing=dp(12), padding=(dp(2), dp(9)), **kw)
        if dot:
            w = Widget(size_hint=(None, 1), width=dp(14))
            with w.canvas:
                Color(*c(dot))
                e = Ellipse(size=(dp(13), dp(13)))
            put = lambda w, *_: setattr(e, "pos", (w.x, w.y + w.height - dp(24)))   # a la altura del título  # noqa: E731
            w.bind(pos=put, size=put)
            self.add_widget(w)
        if ico:
            self.add_widget(icon(ico, 23, sk["acc"], pos_hint={"center_y": .5}))
        col = BoxLayout(orientation="vertical", size_hint_y=None, pos_hint={"center_y": .5}, spacing=dp(1))
        col.bind(minimum_height=col.setter("height"))
        col.add_widget(Tx(title, 16, sk, bold=True))
        if sub:
            col.add_widget(Tx(sub, 14, sk, sk["mut"]))
        self.add_widget(col)
        if right:
            self.add_widget(Tx(right, 15, sk, sk["mut"], halign="right", size_hint_x=None, width=dp(108),
                               pos_hint={"center_y": .5}))
        col.bind(height=lambda _w, h: setattr(self, "height", max(dp(56), h + dp(18))))
        with self.canvas.before:
            self._pc = Color(*c(sk["soft"], 0))
            self._pr = Rectangle()
            Color(*c(sk["line"]))
            self._ln = Rectangle()
        self._sk = sk
        self.bind(pos=self._lay, size=self._lay)
        if cb:
            self.bind(on_release=lambda *_: cb())

    def _lay(self, *_):
        self._pr.pos, self._pr.size = self.pos, self.size
        self._ln.pos, self._ln.size = (self.x, self.y + self.height - dp(1)), (self.width, dp(1))

    def on_state(self, *_):
        self._pc.a = 1 if self.state == "down" else 0


class Seg(BoxLayout):
    """Botones pegados en una barra: se elige uno."""

    def __init__(self, items, chosen, on_pick, sk=LIGHT, height=44, size=15, prop=False, **kw):
        super().__init__(size_hint_y=None, height=dp(height + 8), padding=dp(4), **kw)
        with self.canvas.before:
            Color(*c(sk["soft"]))
            bg = RoundedRectangle(radius=[dp(sk["r"] + 2)])
        self.bind(pos=lambda *_: setattr(bg, "pos", self.pos), size=lambda *_: setattr(bg, "size", self.size))
        self.btns = {}
        for key, name in items:
            b = Btn(name, lambda k=key: on_pick(k), "sel" if key == chosen else "bare", sk, size, height)
            b.padding = (dp(2), 0)
            if prop:                               # ancho según el largo del nombre
                b.size_hint_x = len(name) + 3
            self.btns[key] = b
            self.add_widget(b)

    def choose(self, key):
        for k, b in self.btns.items():
            b.kind = "sel" if k == key else "bare"


class Slide(Widget):
    """Barra deslizante por pasos (semanas o estados)."""
    value = NumericProperty(0)
    dragging = BooleanProperty(False)

    def __init__(self, n, value, on_value, sk=LIGHT, color=None, **kw):
        super().__init__(size_hint_y=None, height=dp(46), **kw)
        self.n, self.cb, self.sk, self.col = max(1, n), on_value, sk, color or sk["acc"]
        self.value = value
        self.bind(pos=self._draw, size=self._draw, value=self._draw)

    def _draw(self, *_):
        self.canvas.clear()
        # right y center_y pueden venir atrasados mientras se acomoda la pantalla
        x0, x1, y = self.x + dp(12), self.x + self.width - dp(12), self.y + self.height / 2
        k = self.value / (self.n - 1) if self.n > 1 else 1
        x = x0 + (x1 - x0) * k
        with self.canvas:
            Color(*c(self.sk["soft"] if self.sk is not INST else "#3A4852"))
            RoundedRectangle(pos=(x0, y - dp(3)), size=(x1 - x0, dp(6)), radius=[dp(3)])
            Color(*c(self.col))
            RoundedRectangle(pos=(x0, y - dp(3)), size=(max(dp(6), x - x0), dp(6)), radius=[dp(3)])
            Ellipse(pos=(x - dp(11), y - dp(11)), size=(dp(22), dp(22)))

    def _at(self, px):
        k = (px - self.x - dp(12)) / max(1, self.width - dp(24))
        return int(round(max(0, min(1, k)) * (self.n - 1)))

    def _set(self, v):
        if v != self.value:
            self.value = v
            self.cb(v)

    def on_touch_down(self, t):
        if not self.collide_point(*t.pos) or t.is_mouse_scrolling:
            return False
        t.grab(self)
        self._set(self._at(t.x))
        return True

    def on_touch_move(self, t):
        if t.grab_current is self:
            self._set(self._at(t.x))
            return True
        return False

    def on_touch_up(self, t):
        if t.grab_current is self:
            t.ungrab(self)
            return True
        return False


class Spark(Widget):
    """Curva chica: [(posición, valor)] sobre n posiciones."""

    def __init__(self, pts, n, color, width=1.6, dots=False, **kw):
        super().__init__(**kw)
        self.pts, self.n, self.col, self.w, self.dots = pts, n, color, width, dots
        self.bind(pos=self._draw, size=self._draw)

    def _draw(self, *_):
        self.canvas.clear()
        if len(self.pts) < 2:
            return
        ys = [v for _i, v in self.pts]
        lo, hi = min(ys), max(ys)
        if lo == hi:                                # sin cambios: al medio
            lo, hi = lo - 1, hi + 1
        m = min(dp(12), self.height * .2)
        xy = [(self.x + dp(5) + i / max(1, self.n - 1) * (self.width - dp(10)),
               self.y + m + (v - lo) / (hi - lo) * (self.height - 2 * m)) for i, v in self.pts]
        with self.canvas:
            Color(*c(self.col))
            Line(points=[q for p in xy for q in p], width=dp(self.w), joint="round", cap="round")
            if self.dots:
                for x, y in xy:
                    Ellipse(pos=(x - dp(3.5), y - dp(3.5)), size=(dp(7), dp(7)))


def vbox(spacing=8, padding=0) -> BoxLayout:
    b = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(spacing), padding=padding)
    b.bind(minimum_height=b.setter("height"))
    return b


def gap(h=8) -> Widget:
    return Widget(size_hint_y=None, height=dp(h))


# ============================================================================ editor de una parcela
class Editor(BoxLayout):
    """Anotar una capa de una parcela. on_saved(undo) después de guardar."""

    def __init__(self, trial: C.Trial, key: tuple, lens: str, on_saved, sk=LIGHT, main="Guardar", color=None, **kw):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(8), **kw)
        self.bind(minimum_height=self.setter("height"))
        self.t, self.key, self.lens, self.done, self.sk, self.main = trial, key, lens, on_saved, sk, main
        self.col = color or sk["acc"]
        self.txt, self.pick = "", ""
        if trial.map.get(key) is None:
            self.add_widget(Tx("Esta parcela del plano no está enlazada con el ensayo. Ajústalo en Fenología, bajo el "
                               "plano.", 15, sk, sk["mut"]))
            return
        getattr(self, {"feno": "_feno", "kg": "_num", "brix": "_num", "san": "_san", "fotos": "_fotos"}[lens])()

    def _prev(self):
        """El último valor de una semana anterior."""
        h = [w for w in self.t.weeks if w["id"] != self.t.week["id"]]
        for w in reversed(h):
            v = self.t.value(self.lens, self.key, w["id"])
            if v:
                return v
        return None

    # ---------------------------------------------------------------- fenología
    def _feno(self):
        if self.t.only_photos:
            self._fotos()
            return
        db = self.t.db
        self.codes = [r["code"] for r in ph.bbch_sorted(db.list_bbch())]
        self.names = db.bbch_names()
        prev = self._prev()
        cur = self.t.value("feno", self.key)
        start = cur if cur is not None else prev if prev is not None else 65
        self.i = self.codes.index(start) if start in self.codes else len(self.codes) // 2
        head = BoxLayout(size_hint_y=None, height=dp(92), spacing=dp(10))
        col = vbox(2)
        col.bind(height=lambda _w, v: setattr(head, "height", max(dp(92), v + dp(12))))
        col.pos_hint = {"center_y": .5}
        self.l_name = Tx("", 17, self.sk, bold=True)
        col.add_widget(self.l_name)
        col.add_widget(Tx("BBCH" + (f", antes {ph.code_str(prev)}" if prev is not None else ""), 14.5, self.sk, self.sk["mut"]))
        head.add_widget(col)
        self.l_code = Label(font_name=self.sk["num"], font_size=dp(58), color=c(self.col), size_hint_x=None, width=dp(118),
                            halign="right", text_size=(dp(118), None))
        head.add_widget(self.l_code)
        self.add_widget(head)
        row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(8))
        row.add_widget(Btn("−", lambda: self._step(self.i - 1), "soft", self.sk, 24, 52, size_hint_x=None, width=dp(56)))
        self.slide = Slide(len(self.codes), self.i, self._step, self.sk, self.col, pos_hint={"center_y": .5})
        row.add_widget(self.slide)
        row.add_widget(Btn("+", lambda: self._step(self.i + 1), "soft", self.sk, 24, 52, size_hint_x=None, width=dp(56)))
        self.add_widget(row)
        self.add_widget(Btn(self.main, lambda: self.done(self.t.save_bbch(self.key, self.codes[self.i])), "main", self.sk, 17, 54))
        two = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        two.add_widget(Btn("Ver la escala", self._scale, "soft", self.sk, 14.5, 46))
        two.add_widget(Btn("Fotos y ficha", lambda: open_full(self.t, self.key), "soft", self.sk, 14.5, 46))
        self.add_widget(two)
        self._step(self.i)

    def _step(self, i):
        self.i = max(0, min(len(self.codes) - 1, i))
        self.slide.value = self.i
        code = self.codes[self.i]
        self.l_code.text = ph.code_str(code)
        self.l_name.text = self.names.get(code, "")

    def _scale(self):
        from ui.common import bbch_dialog
        import crops
        bbch_dialog(f"Escala BBCH · {crops.current().fruit}", self.t.db,
                    lambda code: code in self.codes and self._step(self.codes.index(code)), current=self.codes[self.i])

    # ---------------------------------------------------------------- kilos y Brix
    def _num(self):
        prev, cur = self._prev(), self.t.value(self.lens, self.key)
        head = BoxLayout(size_hint_y=None, height=dp(66), spacing=dp(10))
        col = vbox(2)
        col.bind(height=lambda _w, v: setattr(head, "height", max(dp(66), v + dp(12))))
        col.pos_hint = {"center_y": .5}
        col.add_widget(Tx("Kilos cosechados" if self.lens == "kg" else "Grados Brix", 17, self.sk, bold=True))
        info = [f"esta semana {C.fmt(self.lens, cur)}"] if cur is not None else []
        info += [f"antes {C.fmt(self.lens, prev)}"] if prev is not None else []
        if info:
            col.add_widget(Tx(", ".join(info).capitalize(), 14.5, self.sk, self.sk["mut"]))
        head.add_widget(col)
        self.l_num = Label(text="0", font_name=self.sk["num"], font_size=dp(48), color=c(self.col), size_hint_x=None,
                           width=dp(140), halign="right", text_size=(dp(140), None))
        head.add_widget(self.l_num)
        self.add_widget(head)
        g = GridLayout(cols=3, spacing=dp(6), size_hint_y=None, height=dp(48 * 4 + 18))
        for k in ("1", "2", "3", "4", "5", "6", "7", "8", "9", ",", "0", "←"):
            g.add_widget(Btn(k, lambda k=k: self._key(k), "soft", self.sk, 20, 48))
        self.add_widget(g)
        self.b_ok = Btn(self.main, self._ok_num, "main", self.sk, 17, 54, disabled=True)
        self.add_widget(self.b_ok)

    def _key(self, k):
        t = self.txt
        if k == "←":
            t = t[:-1]
        elif k == ",":
            t = t if "," in t else (t or "0") + ","
        elif len(t) < 6:
            t = k if t == "0" else t + k
        self.txt = t
        self.l_num.text = t or "0"
        self.b_ok.disabled = not self._val()

    def _val(self) -> float:
        try:
            return float(self.txt.replace(",", ".") or 0)
        except ValueError:
            return 0

    def _ok_num(self):
        u = self.t.save_value(self.key, self.lens, self._val())
        if u.get("calendar"):
            save_site(self.t)
        self.done(u)

    # ---------------------------------------------------------------- hallazgos
    def _san(self):
        now = self.t.findings(self.key)
        if now:
            self.add_widget(Tx("Esta semana: " + ", ".join(map(str, now)), 15, self.sk, self.sk["mut"]))
        g = GridLayout(cols=2, spacing=dp(6), size_hint_y=None, height=dp(50 * 3 + 12))
        self.opts = {}
        for n in C.FINDINGS:
            self.opts[n] = Btn(n, lambda n=n: self._pick(n), "soft", self.sk, 15.5, 50)
            g.add_widget(self.opts[n])
        self.add_widget(g)
        self.b_ok = Btn("Anotar hallazgo", lambda: self.done(self.t.save_value(self.key, "san", self.pick)), "main",
                        self.sk, 17, 54, disabled=True)
        self.add_widget(self.b_ok)

    def _pick(self, n):
        self.pick = n
        for k, b in self.opts.items():
            b.kind = "sel" if k == n else "soft"
        self.b_ok.disabled = False

    # ---------------------------------------------------------------- fotos
    def _fotos(self):
        n = self.t.value("fotos", self.key) or 0
        self.add_widget(Tx("Sin fotos esta semana" if not n else "1 foto esta semana" if n == 1 else f"{n} fotos esta semana",
                           17, self.sk, bold=True))
        self._thumbs()
        self.add_widget(Btn("Tomar fotos" if not n else "Ver y tomar más", lambda: open_full(self.t, self.key), "main", self.sk, 17, 54))

    def _thumbs(self):
        from kivy.uix.image import AsyncImage
        o = self.t.db.get_observation(self.t.map[self.key], self.t.week["id"])
        ps = [p["path"] for p in self.t.db.list_photos(o["id"]) if os.path.exists(p["path"])][:4] if o else []
        if ps:
            row = BoxLayout(size_hint_y=None, height=dp(96), spacing=dp(6))
            for p in ps:
                row.add_widget(AsyncImage(source=p, fit_mode="cover"))
            for _ in range(4 - len(ps)):
                row.add_widget(Widget())
            self.add_widget(row)


def save_site(t: C.Trial) -> None:
    """Guarda en el Calendario de cosecha y lo junta con Drive."""
    from ui import cosecha_ui as CU
    CU.store().save(t.site)
    CU.sync_now()


def undo(t: C.Trial, u: dict) -> None:
    t.undo(u)
    if u.get("calendar"):
        save_site(t)


def use_ws(t: C.Trial) -> None:
    """Deja ese ensayo como el abierto (sus pantallas y fotos quedan en él)."""
    a = app()
    if (a.workspace or {}).get("id") != t.ws["id"] or a.home is None:
        a.open_workspace(t.ws["id"], target=None)


def open_full(t: C.Trial, key: tuple) -> None:
    """La ficha completa del registro de la semana (fotos, IA, notas, ubicación)."""
    use_ws(t)
    app().open_observation(t.map[key], t.week["id"])


class Toast(BoxLayout):
    """Aviso con «Deshacer» arriba de la pantalla."""

    def __init__(self, text, on_undo=None, sk=LIGHT, **kw):
        super().__init__(size_hint=(None, None), height=dp(54), padding=(dp(16), 0, dp(4), 0), spacing=dp(6), **kw)
        fg, bg = (sk["selon"], sk["sel"]) if sk is not INST else ("#10171C", "#E8EDF0")
        with self.canvas.before:
            Color(*c(bg))
            r = RoundedRectangle(radius=[dp(sk["r"])])
        self.bind(pos=lambda *_: setattr(r, "pos", self.pos), size=lambda *_: setattr(r, "size", self.size))
        self.add_widget(Tx(text, 15, sk, fg, bold=True, pos_hint={"center_y": .5}))
        if on_undo:
            b = Btn("Deshacer", on_undo, "bare", sk, 15, 46, size_hint_x=None, width=dp(104), pos_hint={"center_y": .5})
            b.bind(color=lambda *_: None)
            b.color = c(fg)
            b._lay = lambda *_: None
            b.underline = True
            self.add_widget(b)


def toast(screen, text, on_undo=None, sk=LIGHT):
    from kivy.clock import Clock
    old = getattr(screen, "_toast", None)
    if old is not None and old.parent:
        old.parent.remove_widget(old)

    def un():
        t.parent and t.parent.remove_widget(t)
        on_undo()
    t = Toast(text, un if on_undo else None, sk)
    t.width = screen.width - dp(24)
    t.pos = (screen.x + dp(12), screen.top - dp(66))
    screen._toast = t
    screen.add_widget(t)
    Clock.schedule_once(lambda *_: t.parent and t.parent.remove_widget(t), 4.5)
