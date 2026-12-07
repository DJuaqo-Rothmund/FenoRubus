"""
ui/timeline_ui.py
=================
«Línea de tiempo» (desde Vista previa): un panel tipo dashboard con ventanas.

* `TimelineHub`   — cifras de la temporada (°C·día, semana, fotos), las ventanas y avisos.
* `CurveScreen`   — curva del estado BBCH por días grado (o por fecha) de una o varias
  variedades, con las fotos puestas sobre la curva; tocar una la agranda (estado, fecha,
  °C·día y temperaturas de esa semana) y se recorre la temporada.
* `TimelapseScreen` — la canopia (o el detalle, o las dos) semana a semana como video, con el
  estado, los °C·día, las temperaturas y una mini curva que avanza; se guarda como GIF.

Datos en timeline.py (mismo conteo de días grado que el informe). Se carga recién al entrar.
"""
from __future__ import annotations

import datetime as _dt
import io
import os
import threading

from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.text import Label as CoreLabel
from kivy.factory import Factory
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.graphics.texture import Texture
from kivy.lang import Builder
from kivy.metrics import dp, sp
from kivy.properties import DictProperty, ListProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.modalview import ModalView
from kivy.uix.widget import Widget
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.screen import MDScreen

import phenology as ph
import timeline as TL
from ui import theme
from ui.plantas_ui import PlScreen, app, buttons, card, lbl, pills_row, section
from ui.theme import c

GREEN = "#1F3B2D"
GOLD = "#F2C14E"
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

KV = """
#:import c ui.theme.c
<TlScreen>:
    md_bg_color: 0, 0, 0, 0
    MDBoxLayout:
        orientation: "vertical"
        TopBar:
            id: bar
            title: root.title
            left_action_items: [["arrow-left", lambda x: app.back()]]
            right_action_items: root.actions
        MDBoxLayout:
            id: top
            orientation: "vertical"
            adaptive_height: True
            padding: dp(12), dp(6), dp(12), dp(4)
            spacing: dp(6)
        FloatLayout:
            id: stage
        MDBoxLayout:
            id: bottom
            orientation: "vertical"
            adaptive_height: True
            padding: dp(12), dp(4), dp(12), dp(12)
            spacing: dp(6)

<TlDark>:
    canvas.before:
        Color:
            rgba: c("#0F1512")
        Rectangle:
            pos: self.pos
            size: self.size
"""


def fmt_day(iso: str) -> str:
    d = _dt.date.fromisoformat(iso[:10])
    return f"{d.day} {MESES[d.month - 1]}"


def week_no(iso: str) -> str:
    return f"S{_dt.date.fromisoformat(iso[:10]).isocalendar()[1]}"


def fmt_n(v, dec=0) -> str:
    return "–" if v is None else (f"{v:.{dec}f}".replace(".", ","))


# ============================================================================ datos
_cache: dict = {}


def load(done, force=False):
    """TL.build en segundo plano (temperaturas del predio, sin internet)."""
    a = app()
    key = ((a.workspace or {}).get("id"), a.season)
    if not force and key in _cache:
        done(_cache[key])
        return

    def work():
        try:
            weather = []
            try:
                from ui import degree_days_ui as ddu
                p = ddu.predio_of()
                if p is not None:
                    weather = ddu.season_rows(p, a.season)[0]
            except Exception as exc:  # noqa: BLE001 (sin predio: la curva va por fecha)
                print("línea de tiempo · temperaturas:", exc)
            res = TL.build(a.db, a.season, weather)
            err = None
        except Exception as exc:  # noqa: BLE001
            res, err = None, exc
        def back(*_):
            if err is not None:
                a.toast(f"No se pudo armar la línea de tiempo: {err}")
                return
            _cache[key] = res
            done(res)
        Clock.schedule_once(back)
    threading.Thread(target=work, daemon=True).start()


# ---------------------------------------------------------------- miniaturas
_tex: dict = {}
_pending: dict = {}


def thumb(path: str | None, size: int, cb) -> Texture | None:
    """Textura cuadrada (recortada al centro) de la foto; si aún no está, la arma en segundo
    plano y llama cb() al tenerla."""
    if not path or not os.path.exists(path):
        return None
    key = (path, size)
    if key in _tex:
        return _tex[key]
    if key in _pending:
        if cb not in _pending[key]:
            _pending[key].append(cb)
        return None
    _pending[key] = [cb]

    def work():
        try:
            from PIL import Image as PI, ImageOps
            with PI.open(path) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                im = ImageOps.fit(im, (size, size), PI.BILINEAR)
                data = im.tobytes()
        except Exception:  # noqa: BLE001
            data = None

        def make(*_):
            cbs = _pending.pop(key, [])
            if data is None:
                return
            t = Texture.create(size=(size, size), colorfmt="rgb")
            t.blit_buffer(data, colorfmt="rgb", bufferfmt="ubyte")
            t.flip_vertical()
            _tex[key] = t
            for f in cbs:
                f()
        Clock.schedule_once(make)
    threading.Thread(target=work, daemon=True).start()
    return None


_txt: dict = {}


def text_tex(text, size=11, color=(.35, .38, .32, 1), bold=False):
    key = (text, size, tuple(color), bold)
    if key not in _txt:
        lb = CoreLabel(text=text, font_size=sp(size), color=color, bold=bold)
        lb.refresh()
        _txt[key] = lb.texture
    return _txt[key]


def missing_photos(res) -> list[dict]:
    out, seen = [], set()
    code = (app().workspace or {}).get("code", "")
    for u in res["units"]:
        for f in u["frames"]:
            for k in ("canopy", "detail"):
                p = f.get(k)
                if p and p not in seen and not os.path.exists(p):
                    seen.add(p)
                    out.append({"name": os.path.basename(p), "path": p, "code": code})
    return out


def fetch_missing(res, done):
    from ui import boxes
    items = missing_photos(res)
    if not items:
        done()
        return
    if not boxes.drive_ready():
        app().toast("Conecte Google Drive para bajar las fotos que faltan.")
        return
    app().toast(f"Bajando {len(items)} foto(s) de Drive…")
    boxes.fetch_photos(items, done=lambda got, miss: done())


# ============================================================================ panel
class TimelineHub(PlScreen):
    def on_pre_enter(self, *_):
        self.title = "Línea de tiempo"
        self.actions = [["refresh", lambda x: load(self.show, True), "Actualizar"]]
        body = self.clear()
        body.add_widget(lbl("Preparando…", 13, False, theme.MUTED))
        load(self.show)

    def show(self, res):
        self.res = res
        a = app()
        body = self.clear()
        ws = a.workspace or {}
        season = ph.season_title(a.season) if hasattr(ph, "season_title") else f"Temporada {a.season}"
        head = MDBoxLayout(size_hint_y=None, height=dp(84), spacing=dp(12))
        head.add_widget(Image(source=theme.START_TIMELINE, size_hint=(None, None), size=(dp(80), dp(80)),
                              pos_hint={"center_y": .5}))
        txt = MDBoxLayout(orientation="vertical", adaptive_height=True, pos_hint={"center_y": .5})
        txt.add_widget(lbl("Línea de tiempo", 21, True, GREEN))
        txt.add_widget(lbl(f"{ws.get('name', '')} · {season}", 12.5, False, theme.MUTED))
        head.add_widget(txt)
        body.add_widget(head)
        kp = MDBoxLayout(size_hint_y=None, height=dp(74), spacing=dp(8))
        last = max((f["week"] for u in res["units"] for f in u["frames"]), default=None)
        for big, small in ((fmt_n(res["total"]) if res["has_gdd"] else "–", "°C·día"),
                           (week_no(last) if last else "–", "última semana"),
                           (str(res["photos"]), "fotos")):
            k = card()
            k.padding = (dp(12), dp(10), dp(10), dp(8))
            k.spacing = dp(2)
            k.add_widget(lbl(f"[b]{big}[/b]", 20, False, GREEN))
            k.add_widget(lbl(small, 11, False, theme.MUTED))
            kp.add_widget(k)
        body.add_widget(kp)
        tiles = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(10))
        if getattr(a.db, "images_only", False):          # solo fotos: sin curva de estados
            tiles.add_widget(Tile("Time-lapse", "Cada parcela semana a semana: cómo se desarrolla el ensayo",
                                  "#4E7A3A", "#8BB65A", kind="play", res=res, height=dp(150), on_tap=open_timelapse))
            body.add_widget(tiles)
            return
        tiles.add_widget(Tile("Curva con fotos", "Estado BBCH por días grado · las fotos van sobre la curva",
                              GREEN, "#3E7A5A", kind="curve", res=res, height=dp(150), on_tap=open_curve))
        row = MDBoxLayout(size_hint_y=None, height=dp(128), spacing=dp(10))
        row.add_widget(Tile("Time-lapse", "La canopia semana a semana, con sus datos", "#4E7A3A", "#8BB65A",
                            kind="play", res=res, on_tap=open_timelapse))
        row.add_widget(Tile("Cinta", "Canopia semana a semana y una foto por estadio", "#A8184A", "#D9577E",
                            soon=True))
        tiles.add_widget(row)
        row = MDBoxLayout(size_hint_y=None, height=dp(110), spacing=dp(10))
        row.add_widget(Tile("Comparar", "Variedades × estadios", "#5B5FC7", "#8A8EE6", soon=True, height=dp(110)))
        row.add_widget(Tile("Clima", "Temperaturas y días grado de cada estadio", "#D08A2E", GOLD, soon=True,
                            height=dp(110)))
        tiles.add_widget(row)
        body.add_widget(tiles)
        notes = self._notes(res)
        if notes:
            k = card()
            k.add_widget(section("Avisos"))
            for t in notes:
                k.add_widget(lbl(t, 13, False, theme.INK))
            body.add_widget(k)
        miss = missing_photos(res)
        if miss:
            body.add_widget(buttons([(f"Bajar {len(miss)} foto(s) que faltan en este teléfono",
                                      lambda: fetch_missing(res, lambda: load(self.show, True)), "g")], height=42))
        if not res["has_gdd"]:
            body.add_widget(lbl("Sin temperaturas del predio: la curva va por fecha. Los días grado se activan "
                                "en Vista previa › Días grado.", 12, False, theme.MUTED))

    @staticmethod
    def _notes(res):
        out = []
        for u in res["units"][:6]:
            last = next((f for f in reversed(u["frames"]) if f["code"] is not None), None)
            if last:
                from ui.plantas_ui import ic
                out.append(f"{ic('circle', u['color'], 11)} [b]{u['name']}[/b]: {last['stage_name'].lower() or 'estado'} "
                           f"(BBCH {last['label']}) en {week_no(last['week'])}"
                           + (f" con {fmt_n(last['gdd'])} °C·día" if last["gdd"] is not None else ""))
        return out


class Tile(ButtonBehavior, FloatLayout):
    """Ventana del panel: fondo en degradé, título, texto y un dibujo (curva o ▶)."""

    def __init__(self, title, text, c1, c2, kind="", res=None, soon=False, on_tap=None, height=None, **kw):
        super().__init__(size_hint_y=None, height=height or dp(128), **kw)
        self.c1, self.c2, self.kind, self.res, self.soon, self.on_tap = c1, c2, kind, res, soon, on_tap
        self.add_widget(lbl(f"[b]{title}[/b]" + ("  [size=11sp](pronto)[/size]" if soon else ""), 15.5, False,
                            "#FFFFFF", pos_hint={"x": .06, "top": .93}, size_hint_x=.9))
        self.add_widget(lbl(text, 11.5, False, "#F2F2F2", pos_hint={"x": .06, "top": .74}, size_hint_x=.88))
        self.bind(pos=self.draw, size=self.draw)

    def on_release(self):
        if self.soon:
            app().toast("Esta ventana viene en la próxima entrega")
        elif self.on_tap:
            self.on_tap()

    def draw(self, *_):
        self.canvas.before.clear()
        x, y, w, h = self.x, self.y, self.width, self.height
        with self.canvas.before:
            Color(0, 0, 0, .12)
            RoundedRectangle(pos=(x, y - dp(2)), size=(w, h), radius=[dp(20)])
            Color(*c(self.c1, .5 if self.soon else 1))
            RoundedRectangle(pos=(x, y), size=(w, h), radius=[dp(20)])
            from kivy.graphics import StencilPop, StencilPush, StencilUnUse, StencilUse
            StencilPush()
            RoundedRectangle(pos=(x, y), size=(w, h), radius=[dp(20)])
            StencilUse()
            Color(*c(self.c2, .45 if self.soon else .85))        # adorno: dos círculos claros
            Ellipse(pos=(x + w - h * .9, y + h * .25), size=(h * 1.2, h * 1.2))
            Color(*c(self.c2, .3 if self.soon else .5))
            Ellipse(pos=(x - h * .3, y - h * .55), size=(h * .9, h * .9))
            StencilUnUse()
            RoundedRectangle(pos=(x, y), size=(w, h), radius=[dp(20)])
            StencilPop()
            if self.kind == "curve" and self.res and self.res["units"]:
                self._mini_curve(x + dp(14), y + dp(10), w - dp(28), h * .42)
            if self.kind == "play":
                Color(1, 1, 1, .92)
                Ellipse(pos=(x + w - dp(52), y + dp(12)), size=(dp(40), dp(40)))
                Color(*c(GREEN))
                cx, cy = x + w - dp(32), y + dp(32)
                from kivy.graphics import Triangle
                Triangle(points=[cx - dp(6), cy - dp(9), cx - dp(6), cy + dp(9), cx + dp(10), cy])

    def _mini_curve(self, x, y, w, h):
        res = self.res
        allf = [f for u in res["units"] for f in u["frames"] if f["value"] is not None]
        if not allf:
            return
        d0 = min(_dt.date.fromisoformat(f["day"]) for f in allf)
        d1 = max(_dt.date.fromisoformat(f["day"]) for f in allf)
        span = max(1, (d1 - d0).days)
        for u in res["units"][:4]:
            pts = []
            for f in u["frames"]:
                if f["value"] is None:
                    continue
                pts += [x + w * (_dt.date.fromisoformat(f["day"]) - d0).days / span, y + h * f["value"] / 100]
            if len(pts) >= 4:
                Color(1, 1, 1, .9) if u is res["units"][0] else Color(*c("#F7C6D6"))
                Line(points=pts, width=dp(1.6))
                Color(1, 1, 1, 1)
                for i in range(0, len(pts), 2):
                    Ellipse(pos=(pts[i] - dp(3.5), pts[i + 1] - dp(3.5)), size=(dp(7), dp(7)))


# ============================================================================ curva con fotos
class TlScreen(MDScreen):
    title = StringProperty("")
    actions = ListProperty()


class CurveChart(Widget):
    """Curva BBCH (vertical) por °C·día o por fecha (horizontal) con las fotos encima."""
    res = ObjectProperty(None, allownone=True)
    xmode = StringProperty("gdd")                  # gdd | date
    names = ListProperty([])                       # variedades a mostrar
    kind = StringProperty("detail")                # foto en la curva: detail | canopy

    def __init__(self, **kw):
        super().__init__(**kw)
        self._hits = []
        self.redraw = Clock.create_trigger(self.draw, .05)       # una sola vez por tanda de cambios
        self.bind(pos=self.redraw, size=self.redraw, res=self.redraw, xmode=self.redraw, names=self.redraw,
                  kind=self.redraw)

    def _x(self, f):
        if self.xmode == "gdd" and f.get("gdd") is not None:
            return f["gdd"]
        return (_dt.date.fromisoformat(f["day"]) - self._d0).days

    def draw(self, *_):
        self.canvas.clear()
        self._hits = []
        res = self.res
        if not res or self.width < 50:
            return
        units = [u for u in res["units"] if u["name"] in self.names]
        frames = [f for u in units for f in u["frames"] if f["value"] is not None]
        if not frames:
            return
        if self.xmode == "gdd" and not res["has_gdd"]:
            self.xmode = "date"
            return
        self._d0 = min(_dt.date.fromisoformat(f["day"]) for f in frames)
        xs = [self._x(f) for f in frames]
        x0, x1 = min(xs), max(xs)
        if x1 - x0 < 1:
            x1 = x0 + 1
        pad = (x1 - x0) * .06
        x0, x1 = max(0, x0 - pad), x1 + pad
        L, B, R, T = self.x + dp(34), self.y + dp(26), self.right - dp(14), self.top - dp(14)
        W, H = R - L, T - B

        def X(v):
            return L + (v - x0) / (x1 - x0) * W

        def Y(v):
            return B + v / 100 * H
        with self.canvas:
            Color(1, 1, 1, .96)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(18)])
            for m, lo, hi, name, col in TL.stage_bands():
                Color(*c(col, .16))
                Rectangle(pos=(L, Y(lo)), size=(W, Y(hi) - Y(lo)))
                t = text_tex(name, 8.5, (.42, .44, .38, 1))
                if Y(hi) - Y(lo) > t.height + dp(2):
                    Color(1, 1, 1, 1)
                    Rectangle(texture=t, pos=(R - t.width - dp(4), Y(lo) + dp(2)), size=t.size)
            for v in range(0, 101, 20):
                Color(.85, .85, .82, 1)
                Line(points=[L, Y(v), R, Y(v)], width=1)
                t = text_tex(str(v), 9)
                Color(1, 1, 1, 1)
                Rectangle(texture=t, pos=(L - t.width - dp(5), Y(v) - t.height / 2), size=t.size)
            # eje horizontal
            n = 4
            for i in range(n + 1):
                v = x0 + (x1 - x0) * i / n
                lab = (f"{v:.0f} °D" if i == n else f"{v:.0f}") if self.xmode == "gdd" else \
                    fmt_day((self._d0 + _dt.timedelta(days=round(v))).isoformat())
                t = text_tex(lab, 9)
                Color(1, 1, 1, 1)
                Rectangle(texture=t, pos=(min(R - t.width, max(L, X(v) - t.width / 2)), B - t.height - dp(6)), size=t.size)
            for u in units:
                fr = [f for f in u["frames"] if f["value"] is not None]
                pts = []
                for f in fr:
                    pts += [X(self._x(f)), Y(f["value"])]
                Color(*c(u["color"]))
                if len(pts) >= 4:
                    Line(points=pts, width=dp(1.8), cap="round", joint="round")
                # fotos sobre la curva (sin encimarse)
                last = None
                r = dp(17)
                for f in reversed(fr):
                    path = f.get(self.kind) or f.get("detail" if self.kind == "canopy" else "canopy")
                    px, py = X(self._x(f)), Y(f["value"])
                    if last and abs(last[0] - px) < r * 1.9 and abs(last[1] - py) < r * 1.9:
                        Color(*c(u["color"]))
                        Ellipse(pos=(px - dp(3), py - dp(3)), size=(dp(6), dp(6)))
                        self._hits.append((px, py, dp(8), u, f))
                        continue
                    last = (px, py)
                    Color(*c(u["color"]))
                    Ellipse(pos=(px - r - dp(2), py - r - dp(2)), size=(2 * r + dp(4), 2 * r + dp(4)))
                    tex = thumb(path, 96, self.redraw) if path else None
                    Color(1, 1, 1, 1)
                    if tex is not None:
                        Ellipse(pos=(px - r, py - r), size=(2 * r, 2 * r), texture=tex)
                    else:
                        Ellipse(pos=(px - r, py - r), size=(2 * r, 2 * r))
                        t = text_tex(f["label"], 8, (.3, .3, .3, 1), True)
                        Rectangle(texture=t, pos=(px - t.width / 2, py - t.height / 2), size=t.size)
                    self._hits.append((px, py, r + dp(4), u, f))
            t = text_tex("BBCH ↑", 9, (.45, .45, .4, 1), True)
            Color(1, 1, 1, 1)
            Rectangle(texture=t, pos=(L, T - t.height + dp(8)), size=t.size)

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        best = None
        for px, py, r, u, f in self._hits:
            d = ((touch.x - px) ** 2 + (touch.y - py) ** 2) ** .5
            if d <= r + dp(6) and (best is None or d < best[0]):
                best = (d, u, f)
        if best:
            open_photo(best[1], best[2], self.kind)
            return True
        return super().on_touch_down(touch)


class CurveScreen(TlScreen):
    def on_pre_enter(self, *_):
        self.title = "Curva con fotos"
        self.actions = [["help-circle-outline", lambda x: app().toast(
            "Toque una foto de la curva: se agranda con su estado, fecha, días grado y clima."), "Ayuda"]]
        load(self.show)

    def show(self, res):
        self.res = res
        if not getattr(self, "chart", None):
            self.chart = CurveChart(size_hint=(1, 1), pos_hint={"x": 0, "y": 0})
            holder = MDBoxLayout(padding=(dp(10), dp(4), dp(10), dp(4)), pos_hint={"x": 0, "y": 0})
            holder.add_widget(self.chart)
            self.ids.stage.add_widget(holder)
        if not self.chart.names:
            self.chart.names = [u["name"] for u in res["units"][:2]]
        self.chart.res = res
        if not res["has_gdd"]:
            self.chart.xmode = "date"
        self.controls()

    def controls(self):
        top = self.ids.top
        top.clear_widgets()
        ch, res = self.chart, self.res
        items = [("Días grado", lambda: self.set("xmode", "gdd"), ch.xmode == "gdd", 116, GREEN),
                 ("Fechas", lambda: self.set("xmode", "date"), ch.xmode == "date", 96, GREEN),
                 ("Foto: detalle", lambda: self.set("kind", "detail"), ch.kind == "detail", 124, "#7A4E9E"),
                 ("Canopia", lambda: self.set("kind", "canopy"), ch.kind == "canopy", 100, "#7A4E9E")]
        if not res["has_gdd"]:
            items = items[1:]
        top.add_widget(pills_row(items, 36))
        top.add_widget(pills_row([(u["name"], lambda n=u["name"]: self.toggle(n), u["name"] in ch.names, None,
                                   u["color"]) for u in res["units"]], 34))
        self.ids.bottom.clear_widgets()
        self.ids.bottom.add_widget(lbl("Toque una foto para verla en grande · los colores de fondo son los estadios",
                                       11.5, False, theme.MUTED, "center"))

    def set(self, prop, v):
        if prop == "xmode" and v == "gdd" and not self.res["has_gdd"]:
            app().toast("Sin temperaturas del predio todavía")
            return
        setattr(self.chart, prop, v)
        self.controls()

    def toggle(self, name):
        names = list(self.chart.names)
        if name in names:
            if len(names) > 1:
                names.remove(name)
        else:
            names.append(name)
        self.chart.names = names
        self.controls()


def open_photo(unit, frame, kind="detail"):
    """La foto en grande, con sus datos; ‹ › recorre la temporada de esa variedad."""
    frames = [f for f in unit["frames"] if f.get("detail") or f.get("canopy")]
    if frame not in frames:
        frames.append(frame)
    state = {"i": frames.index(frame), "kind": kind}
    mv = ModalView(size_hint=(.94, None), height=dp(520), background_color=(0, 0, 0, .55))
    box = MDBoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
    with box.canvas.before:
        Color(1, 1, 1, 1)
        bg = RoundedRectangle(radius=[dp(22)])
    box.bind(pos=lambda w, *_: setattr(bg, "pos", w.pos), size=lambda w, *_: setattr(bg, "size", w.size))
    img = Image(fit_mode="contain")
    title = lbl("", 15, True, GREEN)
    info = lbl("", 12.5, False, theme.MUTED)
    nav = MDBoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))

    def paint():
        f = frames[state["i"]]
        path = f.get(state["kind"]) or f.get("canopy" if state["kind"] == "detail" else "detail")
        img.source = path if path and os.path.exists(path) else ""
        title.text = f"{unit['name']} · {f['stage_name'] or 'sin estado'}" + (f" (BBCH {f['label']})" if f["label"] else "")
        bits = [f"{week_no(f['week'])} · {fmt_day(f['day'])}"]
        if f["gdd"] is not None:
            bits.append(f"{fmt_n(f['gdd'])} °C·día")
        if f["tmax"] is not None:
            bits.append(f"máx {fmt_n(f['tmax'])}° · mín {fmt_n(f['tmin'])}°")
        if path and not os.path.exists(path):
            bits.append("la foto no está en este teléfono")
        info.text = " · ".join(bits)
        nav.clear_widgets()
        other = "canopia" if state["kind"] == "detail" else "detalle"
        for text, cb, sel in (("‹", lambda: step(-1), True), (f"Ver {other}", flip, False), ("›", lambda: step(1), True)):
            nav.add_widget(Factory.PillButton(text=text, bold=True, font_size=sp(14), selected=sel,
                                              on_release=lambda *_, cb=cb: cb()))

    def step(d):
        state["i"] = (state["i"] + d) % len(frames)
        paint()

    def flip():
        state["kind"] = "canopy" if state["kind"] == "detail" else "detail"
        paint()
    for w in (img, title, info, nav):
        box.add_widget(w)
    paint()
    mv.add_widget(box)
    mv.open()


# ============================================================================ time-lapse
class TlDark(FloatLayout):
    pass


class MiniGdd(Widget):
    """Curva de °C·día de la temporada con un punto en la semana que se ve."""
    curve = ListProperty([])
    day = StringProperty("")

    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(pos=self.draw, size=self.draw, curve=self.draw, day=self.draw)

    def draw(self, *_):
        self.canvas.clear()
        cv = self.curve
        if len(cv) < 2:
            return
        d0 = _dt.date.fromisoformat(cv[0][0])
        span = max(1, (_dt.date.fromisoformat(cv[-1][0]) - d0).days)
        top = max(v for _, v in cv) or 1
        pts = []
        for d, v in cv:
            pts += [self.x + self.width * (_dt.date.fromisoformat(d) - d0).days / span, self.y + self.height * v / top]
        with self.canvas:
            Color(*c(GOLD))
            Line(points=pts, width=dp(1.4))
            if self.day:
                v = TL.gdd_at(cv, self.day)
                if v is not None:
                    px = self.x + self.width * min(1, max(0, (_dt.date.fromisoformat(self.day) - d0).days / span))
                    Color(1, 1, 1, 1)
                    Ellipse(pos=(px - dp(4), self.y + self.height * v / top - dp(4)), size=(dp(8), dp(8)))


class TimelapseScreen(TlScreen):
    unit = StringProperty("")
    mode = StringProperty("canopy")              # canopy | detail | both
    i = NumericProperty(0)
    speed = NumericProperty(1.0)

    def on_pre_enter(self, *_):
        self.title = "Time-lapse"
        self.actions = [["file-gif-box", lambda x: self.save_gif(), "Guardar GIF"]]
        load(self.show)

    def on_leave(self, *_):
        self.pause()

    def show(self, res):
        self.res = res
        if not res["units"]:
            app().toast("Todavía no hay fotos esta temporada")
            return
        if self.unit not in [u["name"] for u in res["units"]]:
            self.unit = res["units"][0]["name"]
        self.build()
        self.go(0)

    # ---------------------------------------------------------------- armado
    def frames(self):
        u = next(u for u in self.res["units"] if u["name"] == self.unit)
        if self.mode == "canopy":
            return [f for f in u["frames"] if f.get("canopy")]
        if self.mode == "detail":
            return [f for f in u["frames"] if f.get("detail")]
        return [f for f in u["frames"] if f.get("canopy") or f.get("detail")]

    def build(self):
        st = self.ids.stage
        st.clear_widgets()
        dark = TlDark(pos_hint={"x": 0, "y": 0})
        self.big = Image(fit_mode="cover", pos_hint={"x": .03, "y": .03}, size_hint=(.94, .94))
        self.half = Image(fit_mode="cover", pos_hint={"x": .03, "y": .03}, size_hint=(.94, .46), opacity=0)
        dark.add_widget(self.big)
        dark.add_widget(self.half)
        self.inset = Image(fit_mode="cover", size_hint=(None, None), size=(dp(96), dp(96)),
                           pos_hint={"right": .94, "top": .86})
        dark.add_widget(self.inset)
        self.head = Factory.TlPill(pos_hint={"x": .06, "top": .96}, size_hint=(.88, None), height=dp(36))
        dark.add_widget(self.head)
        self.foot = Factory.TlPill(pos_hint={"x": .06, "y": .06}, size_hint=(.88, None), height=dp(74),
                                   valign="top")
        self.mini = MiniGdd(size_hint=(.8, None), height=dp(28), pos_hint={"center_x": .5, "y": .072},
                            curve=self.res["gdd"])
        dark.add_widget(self.foot)
        dark.add_widget(self.mini)
        st.add_widget(dark)
        top = self.ids.top
        top.clear_widgets()
        top.add_widget(pills_row([(u["name"], lambda n=u["name"]: self.pick_unit(n), u["name"] == self.unit, None,
                                   u["color"]) for u in self.res["units"]], 34))
        top.add_widget(pills_row([(t, lambda m=m: self.pick_mode(m), self.mode == m, w, "#7A4E9E")
                                  for m, t, w in (("canopy", "Canopia", 100), ("detail", "Detalle", 96),
                                                  ("both", "Las dos", 96))], 34))
        bot = self.ids.bottom
        bot.clear_widgets()
        self.bar = Factory.TlBar(size_hint_y=None, height=dp(14))
        self.bar.bind(on_touch_down=self._seek)
        bot.add_widget(self.bar)
        row = MDBoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        from kivymd.uix.button import MDIconButton
        for icon, cb in (("skip-previous", lambda: self.go(self.i - 1)), ("play", self.toggle),
                         ("skip-next", lambda: self.go(self.i + 1))):
            b = MDIconButton(icon=icon, icon_size=dp(28), theme_icon_color="Custom", icon_color=c(GREEN),
                             md_bg_color=c("#FFFFFF", .9), on_release=lambda *_, cb=cb: cb())
            row.add_widget(b)
            if icon == "play":
                self.play_btn = b
        self.speed_btn = Factory.PillButton(text="1×", bold=True, size_hint=(None, None), size=(dp(56), dp(38)),
                                            on_release=lambda *_: self.cycle_speed())
        row.add_widget(self.speed_btn)
        row.add_widget(Widget())
        row.add_widget(Factory.PillButton(text="Guardar GIF", bold=True, selected=True, size_hint=(None, None),
                                          size=(dp(130), dp(40)), on_release=lambda *_: self.save_gif()))
        bot.add_widget(row)

    def pick_unit(self, n):
        self.unit = n
        self.build()
        self.go(0)

    def pick_mode(self, m):
        self.mode = m
        self.build()
        self.go(min(self.i, max(0, len(self.frames()) - 1)))

    # ---------------------------------------------------------------- reproducir
    def go(self, i):
        fr = self.frames()
        if not fr:
            self.head.text = "Sin fotos de este tipo"
            return
        self.i = i % len(fr)
        f = fr[self.i]
        main = f.get("canopy") if self.mode != "detail" else f.get("detail")
        main = main or f.get("detail") or f.get("canopy")
        ok = lambda p: p if p and os.path.exists(p) else ""  # noqa: E731
        self.big.source = ok(main)
        if self.mode == "both":
            self.big.size_hint, self.big.pos_hint = (.94, .46), {"x": .03, "y": .51}
            self.half.opacity, self.half.source = 1, ok(f.get("detail"))
            self.inset.opacity = 0
        else:
            self.big.size_hint, self.big.pos_hint = (.94, .94), {"x": .03, "y": .03}
            self.half.opacity = 0
            ins = f.get("detail") if self.mode == "canopy" else None
            self.inset.opacity = 1 if ok(ins) else 0
            self.inset.source = ok(ins)
        self.head.text = (f"[b]{week_no(f['week'])}[/b] · {fmt_day(f['day'])}      "
                          + (f"{f['stage_name']} · BBCH {f['label']}" if f["label"] else "sin estado"))
        self.foot.text = ((f"{fmt_n(f['gdd'])} °C·día acumulados" if f["gdd"] is not None else "sin días grado")
                          + (f"     máx {fmt_n(f['tmax'])}° · mín {fmt_n(f['tmin'])}°" if f["tmax"] is not None else ""))
        self.mini.day = f["day"]
        self.mini.opacity = 1 if self.res["has_gdd"] else 0
        self.bar.frac = (self.i + 1) / len(fr)
        if not ok(main):
            self.head.text += "   (la foto no está en este teléfono)"

    def toggle(self):
        if getattr(self, "_ev", None):
            self.pause()
        else:
            self._ev = Clock.schedule_interval(lambda *_: self.go(self.i + 1), .9 / self.speed)
            self.play_btn.icon = "pause"

    def pause(self):
        ev = getattr(self, "_ev", None)
        if ev:
            ev.cancel()
        self._ev = None
        if getattr(self, "play_btn", None):
            self.play_btn.icon = "play"

    def cycle_speed(self):
        self.speed = {1.0: 2.0, 2.0: 0.5, 0.5: 1.0}[self.speed]
        self.speed_btn.text = {1.0: "1×", 2.0: "2×", 0.5: "½×"}[self.speed]
        if getattr(self, "_ev", None):
            self.pause()
            self.toggle()

    def _seek(self, w, touch):
        if w.collide_point(*touch.pos):
            n = len(self.frames())
            if n:
                self.go(min(n - 1, int((touch.x - w.x) / max(1, w.width) * n)))
            return True

    # ---------------------------------------------------------------- GIF
    def save_gif(self):
        fr = [f for f in self.frames()]
        if not fr:
            return
        a = app()
        a.toast("Armando el GIF…")
        unit, mode, curve, has = self.unit, self.mode, self.res["gdd"], self.res["has_gdd"]

        def work():
            try:
                path = make_gif(unit, fr, mode, curve if has else [])
                err = None
            except Exception as exc:  # noqa: BLE001
                path, err = None, exc

            def back(*_):
                if err is not None or not path:
                    a.toast(f"No se pudo armar el GIF: {err or 'sin fotos en este teléfono'}")
                    return
                a.report_actions(path, title="Time-lapse listo",
                                 info=f"{os.path.basename(path)} · {os.path.getsize(path) // 1024} KB", viewable=False)
            Clock.schedule_once(back)
        threading.Thread(target=work, daemon=True).start()


def make_gif(unit: str, frames: list[dict], mode: str, curve: list) -> str | None:
    """GIF animado (720 px) con los mismos datos que la pantalla."""
    from PIL import Image as PI, ImageDraw, ImageOps
    from photo_zip import _font
    from platform_utils import data_subdir
    W, H = 720, 900
    out = []
    f_big, f_sm = _font(30), _font(24)
    top = max([v for _, v in curve] + [1])
    d0 = _dt.date.fromisoformat(curve[0][0]) if curve else None
    span = max(1, (_dt.date.fromisoformat(curve[-1][0]) - d0).days) if curve else 1

    def load_img(p, size):
        if not p or not os.path.exists(p):
            return None
        with PI.open(p) as im:
            return ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), size, PI.BILINEAR)
    for f in frames:
        canvas = PI.new("RGB", (W, H), (15, 21, 18))
        main = f.get("detail") if mode == "detail" else (f.get("canopy") or f.get("detail"))
        if mode == "both":
            a_ = load_img(f.get("canopy"), (W - 24, (H - 36) // 2))
            b_ = load_img(f.get("detail"), (W - 24, (H - 36) // 2))
            if a_ is None and b_ is None:
                continue
            if a_:
                canvas.paste(a_, (12, 12))
            if b_:
                canvas.paste(b_, (12, 24 + (H - 36) // 2))
        else:
            im = load_img(main, (W - 24, H - 24))
            if im is None:
                continue
            canvas.paste(im, (12, 12))
            ins = load_img(f.get("detail"), (180, 180)) if mode == "canopy" else None
            if ins:
                canvas.paste(ins, (W - 212, 90))
        g = ImageDraw.Draw(canvas, "RGBA")
        g.rounded_rectangle([28, 24, W - 28, 76], 18, fill=(0, 0, 0, 120))
        g.text((44, 36), f"{unit} · {week_no(f['week'])} · {fmt_day(f['day'])}", fill="white", font=f_big)
        g.rounded_rectangle([28, H - 150, W - 28, H - 28], 18, fill=(0, 0, 0, 120))
        g.text((44, H - 140), (f"{f['stage_name']} · BBCH {f['label']}" if f["label"] else "sin estado"),
               fill="white", font=f_big)
        g.text((44, H - 100), (f"{fmt_n(f['gdd'])} °C·día" if f["gdd"] is not None else "")
               + (f"   máx {fmt_n(f['tmax'])}° · mín {fmt_n(f['tmin'])}°" if f["tmax"] is not None else ""),
               fill=(242, 193, 78), font=f_sm)
        if curve:
            x0, x1, yb, hh = 44, W - 44, H - 40, 26
            pts = [(x0 + (x1 - x0) * (_dt.date.fromisoformat(d) - d0).days / span, yb - hh * v / top) for d, v in curve]
            g.line(pts, fill=(242, 193, 78), width=3)
            v = TL.gdd_at(curve, f["day"])
            if v is not None:
                px = x0 + (x1 - x0) * min(1, max(0, (_dt.date.fromisoformat(f["day"]) - d0).days / span))
                py = yb - hh * v / top
                g.ellipse([px - 6, py - 6, px + 6, py + 6], fill="white")
        out.append(canvas.convert("P", palette=PI.ADAPTIVE, colors=128))
    if not out:
        return None
    name = "".join(ch if ch.isalnum() or ch in " ._-" else "-" for ch in f"{unit} time-lapse").strip()
    path = os.path.join(data_subdir("exports"), f"{name}.gif")
    out[0].save(path, save_all=True, append_images=out[1:], duration=900, loop=0, optimize=True)
    return path


Builder.load_string(KV + """
<TlPill@Label>:
    markup: True
    font_size: "13sp"
    color: 1, 1, 1, 1
    halign: "left"
    valign: "middle"
    text_size: self.width - dp(24), self.height - dp(14)
    padding: dp(12), dp(7)
    canvas.before:
        Color:
            rgba: 0, 0, 0, .48
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(14)]

<TlBar@Widget>:
    frac: 0
    canvas:
        Color:
            rgba: c("#1F3B2D", .18)
        RoundedRectangle:
            pos: self.x, self.center_y - dp(3)
            size: self.width, dp(6)
            radius: [dp(3)]
        Color:
            rgba: c("#F2C14E")
        RoundedRectangle:
            pos: self.x, self.center_y - dp(3)
            size: self.width * self.frac, dp(6)
            radius: [dp(3)]
""")


# ============================================================================ abrir
def _screen(cls, name):
    a = app()
    if not a.sm.has_screen(name):
        a.sm.add_widget(cls(name=name))
    return a.sm.get_screen(name)


def open_hub():
    _screen(TimelineHub, "tl_panel")
    app().go("tl_panel")


def open_curve():
    _screen(CurveScreen, "tl_curva")
    app().go("tl_curva")


def open_timelapse():
    _screen(TimelapseScreen, "tl_video")
    app().go("tl_video")
