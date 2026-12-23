"""
Diseño «Campo»: la app es el terreno. El inicio es el mapa del predio y, según la escala, la ficha
de abajo trae lo que se hace ahí:

* Predio: lo que toca hoy y el buscador de hileras y sectores.
* Sector: la pasada de la máquina, sus ensayos y el muestreo del sector.
* Ensayo: el avance, las parcelas pintadas por capa y el recorrido.
* Parcela: anotar estado, kilos, Brix, hallazgos o fotos; al guardar sigue la próxima.

Con el GPS, al entrar a una parcela se abre su ficha. Desde un ensayo se pasa a su matriz
(ui/campo_matriz.py) y de ahí se vuelve al mapa. Lo demás (Cuaderno, IA, Ajustes…) está en ≡.
"""
from __future__ import annotations

import datetime as _dt
import math

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivymd.uix.screen import MDScreen

import campo as C
import cosecha as K
import trial_design as T
from ui import campo_kit as kit
from ui import trial_map_ui as TM
from ui.campo_kit import Btn, Editor, IconBtn, Item, Seg, Spark, Tx, app, gap, icon, toast, vbox
from ui.campo_map import CampoMap
from ui.theme import c

MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
          "noviembre", "diciembre")
DAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
LENS_BTN = (("feno", "Estado"), ("kg", "Kilos"), ("brix", "Brix"), ("san", "Sanidad"), ("fotos", "Fotos"))
PAINT = (("trat", "Tratamiento"), ("av", "Avance"), ("feno", "BBCH"), ("kg", "Kilos"))
KIND_COL = {"late": "#C0392B", "due": "#E08A1E", "soon": "#2E9E5B"}
RUMBOS = ("N", "NE", "E", "SE", "S", "SO", "O", "NO")


def load_trials() -> list[C.Trial]:
    """Los ensayos (no predios) que tienen un diseño, con sus datos de la temporada."""
    import design_trial as DT
    from ui import cosecha_ui as CU
    from ui.design_ui import store
    designs = store().all()
    sites = CU.store().all()
    out = []
    for ws in app().workspaces.list():
        if ws.get("profile") == "predio":
            continue
        d = DT.find_design(designs, ws.get("code", ""), ws.get("name", ""))
        if not d:
            continue
        site = next((s for s in sites if s.get("uid") == K.ws_uid(ws.get("code", ""))), None) or next(
            (s for s in sites if s.get("design") == d["uid"] or DT.name_key(s.get("name")) == DT.name_key(ws.get("name"))), None)
        try:
            out.append(C.Trial(ws, d, app().open_db(ws), site))
        except Exception as exc:  # noqa: BLE001 - un ensayo dañado no debe cerrar el inicio
            print("campo:", ws.get("name"), exc)
    return out


class Sheet(BoxLayout):
    """La ficha de abajo: se arrastra o se toca su manilla para agrandarla o achicarla."""

    def __init__(self, scr, **kw):
        super().__init__(orientation="vertical", size_hint=(1, None), padding=(dp(14), 0, dp(14), 0), **kw)
        self.scr = scr
        sk = scr.sk
        with self.canvas.before:
            Color(0, 0, 0, .12)
            self._sh = RoundedRectangle(radius=[dp(28), dp(28), 0, 0])
            Color(*c(sk["bg"]))
            self._bg = RoundedRectangle(radius=[dp(26), dp(26), 0, 0])
        self.grab_w = Widget(size_hint_y=None, height=dp(26))
        with self.grab_w.canvas:
            Color(*c(sk["mut"], .45))
            self._gr = RoundedRectangle(size=(dp(44), dp(5)), radius=[dp(3)])
        self.add_widget(self.grab_w)
        self.seg = Seg(list(enumerate(C.LEVELS)), 0, scr.go_level, sk)
        self.add_widget(self.seg)
        self.sv = ScrollView(do_scroll_x=False, bar_width=0)
        self.body = vbox(8, (dp(4), dp(16), dp(4), dp(20)))
        self.sv.add_widget(self.body)
        self.add_widget(self.sv)
        self.bind(pos=self._lay, size=self._lay)

    def _lay(self, *_):
        self._bg.pos, self._bg.size = self.pos, self.size
        self._sh.pos, self._sh.size = (self.x, self.y), (self.width, self.height + dp(3))
        self._gr.pos = (self.x + self.width / 2 - dp(22), self.y + self.height - dp(15))

    def on_touch_down(self, t):
        if not self.collide_point(*t.pos):
            return False
        if self.grab_w.collide_point(*t.pos) and not t.is_mouse_scrolling:
            t.grab(self)
            t.ud["sheet"] = (t.y, self.height)
            Animation.cancel_all(self, "height")
            return True
        super().on_touch_down(t)
        return True                                  # la ficha nunca deja pasar toques al mapa

    def on_touch_move(self, t):
        if t.grab_current is self and "sheet" in t.ud:
            y0, h0 = t.ud["sheet"]
            self.height = max(dp(100), min(self.scr.height - dp(72), h0 + t.y - y0))
            return True
        return super().on_touch_move(t)

    def on_touch_up(self, t):
        if t.grab_current is self and "sheet" in t.ud:
            t.ungrab(self)
            y0, _h = t.ud["sheet"]
            if abs(t.y - y0) < dp(8):
                self.scr.set_size({"mid": "up", "up": "down", "down": "mid"}[self.scr.size_k])
            else:
                hs = {k: self.scr.sheet_height(k) for k in ("down", "mid", "up")}
                self.scr.set_size(min(hs, key=lambda k: abs(hs[k] - self.height)))
            return True
        return super().on_touch_up(t)


class Crumbs(ScrollView):
    """Dónde estoy: El Amanecer › Sector 3 › Cañas › T2 R4 (tocar uno aleja hasta ahí)."""

    def __init__(self, scr, **kw):
        super().__init__(do_scroll_y=False, bar_width=0, size_hint=(None, None), height=dp(46), **kw)
        self.scr = scr
        with self.canvas.before:
            Color(0, 0, 0, .16)
            self._sh = RoundedRectangle(radius=[dp(scr.sk["r"])])
            Color(*c(scr.sk["bg"]))
            self._bg = RoundedRectangle(radius=[dp(scr.sk["r"])])
        self.row = BoxLayout(size_hint_x=None, padding=(dp(5), 0))
        self.row.bind(minimum_width=self.row.setter("width"))
        self.add_widget(self.row)
        self.bind(pos=self._lay, size=self._lay)

    def _lay(self, *_):
        self._bg.pos, self._bg.size = self.pos, self.size
        self._sh.pos, self._sh.size = (self.x, self.y - dp(2)), self.size

    def set(self, names):
        self.row.clear_widgets()
        for i, n in enumerate(names):
            b = Btn(("›  " if i else "") + n, lambda i=i: self.scr.go_level(i), "bare", self.scr.sk, 14, 46,
                    size_hint_x=None)
            b.shorten = False
            b.bind(texture_size=lambda w, v: setattr(w, "width", v[0] + dp(6)))
            b._lay = lambda *_: None
            b.text_size = (None, None)
            b.color = c(self.scr.sk["ink" if i == len(names) - 1 else "mut"])
            self.row.add_widget(b)
        Clock.schedule_once(lambda *_: setattr(self, "scroll_x", 1 if self.row.width > self.width else 0), .05)


class CampoHome(MDScreen):
    """Inicio del diseño «Campo»."""
    predio_i = 0
    # la ubicación de los diseños sobre las hileras es la misma del Mapa de ensayos
    designs = TM.TrialMapScreen.designs
    _auto_place = TM.TrialMapScreen._auto_place

    def __init__(self, **kw):
        super().__init__(**kw)
        self.sk = kit.skin()
        self.md_bg_color = c(self.sk["soil"])
        self.trials: dict = {}
        self.tid = None                 # ensayo
        self.key = None                 # parcela
        self.sid = ""                   # sector
        self.lens, self.paint = "feno", "trat"
        self.size_k = "mid"
        self._k = None
        self._stream = None
        self._follow = True             # el GPS abre la parcela donde se está
        self._gps_msg = ""
        self.map = None
        self.menu = None

    # ------------------------------------------------------------ armado
    def build(self):
        self.clear_widgets()
        self.preds = TM.predios()
        root = FloatLayout()
        self.root_w = root
        self.add_widget(root)
        if not self.preds:
            b = vbox(12, dp(24))
            b.pos_hint = {"center_y": .5}
            b.add_widget(Tx("No hay un predio con mapa en el teléfono.", 20, self.sk, head=True))
            b.add_widget(Btn("Ver todas las funciones", self.open_menu, "main", self.sk))
            root.add_widget(b)
            return
        self.p = self.preds[min(self.predio_i, len(self.preds) - 1)]
        self.rbk = TM.field_rows(self.p["code"])
        self.map = CampoMap(self.p["plan"], self.tap, self.view_changed, size_hint=(1, 1))
        self.map.sk = self.sk
        self.map.set_rows(self.rbk)
        self.map.sheet_h = self.sheet_height("mid")
        self.map.color_of, self.map.label_of = self._color, self._label
        root.add_widget(self.map)
        self.b_sat = IconBtn("satellite-variant", self.toggle_sat, self.sk)
        root.add_widget(self.b_sat)                  # la ficha agrandada lo tapa
        self.sheet = Sheet(self, height=self.sheet_height("mid"), pos_hint={"x": 0, "y": 0})
        root.add_widget(self.sheet)
        self.sheet.bind(height=self._sheet_moved)
        self.b_menu = IconBtn("menu", self.open_menu, self.sk)
        self.b_me = IconBtn("crosshairs-gps", self.go_me, self.sk, color="#2563EB")
        self.crumbs = Crumbs(self)
        for w in (self.b_menu, self.crumbs, self.b_me):
            root.add_widget(w)
        root.bind(pos=self._place, size=self._place)
        self._place()

    def _place(self, *_):
        r = self.root_w
        y = r.top - dp(12) - dp(46)
        self.b_menu.pos = (r.x + dp(12), y)
        self.b_me.pos = (r.right - dp(58), y)
        self.b_sat.pos = (r.right - dp(58), y - dp(54))
        self.crumbs.pos = (r.x + dp(66), y)
        self.crumbs.width = max(dp(60), r.width - dp(66) - dp(66))
        if not getattr(self, "_dragging", False):
            self.sheet.height = self.sheet_height(self.size_k)

    def sheet_height(self, k) -> float:
        from kivy.core.window import Window
        H = self.height if self.height > dp(200) else Window.height
        lv = self.map.level() if self.map else 0
        mid = {0: .52, 1: .46, 2: .50, 3: .60}[lv]
        return {"down": dp(100), "mid": max(dp(300), min(H - dp(180), max(H * mid, dp(430) if lv == 3 else 0))), "up": H - dp(72)}[k]

    def set_size(self, k):
        self.size_k = k
        Animation.cancel_all(self.sheet, "height")
        Animation(height=self.sheet_height(k), d=.22, t="out_cubic").start(self.sheet)

    def _sheet_moved(self, _w, h):
        # el mapa se recentra sobre la parte que queda a la vista
        m = self.map
        if h < self.height * .75:
            d = (h - m.sheet_h) / 2
            m.sheet_h = h
            m._pan[1] += d
            m._fast()

    # ------------------------------------------------------------ ciclo
    def on_pre_enter(self, *_):
        if self.map is None:
            self.build()
        if self.map is not None:
            Clock.schedule_once(self.reload, 0)

    def on_enter(self, *_):
        self.start_gps(ask=False)

    def on_leave(self, *_):
        self.stop_gps()

    def reload(self, *_):
        """Lee los diseños y los datos (al entrar y al volver de otra pantalla)."""
        first = not self.trials and self._k is None
        try:
            ds = self.designs()
        except Exception as exc:  # noqa: BLE001
            print("campo: diseños:", exc)
            ds = []
        self.trials = {t.uid: t for t in load_trials()}
        import design_trial as DT
        have = {DT.name_key(d["name"]) for d in ds if d["uid"] in self.trials}
        ds = [d for d in ds if d["uid"] in self.trials or DT.name_key(d["name"]) not in have]
        self.des = {d["uid"]: T.normalize(d) for d in ds}
        self.map.trials = [(d, d.get("geo")) for d in ds]
        self.map.names = {uid: self._name(uid) for uid in self.des}
        self._sectors = {}
        for uid, _k, poly, _s in self.map.parcels():
            if uid not in self._sectors:
                self._sectors[uid] = self.map.in_sector(*C.center(poly)) or ""
        if first:
            Clock.schedule_once(lambda *_: self.go_level(0, animate=False), 0)
        self.refresh()

    def _name(self, uid):
        t = self.trials.get(uid)
        return t.name if t else self.des[uid]["name"] if uid in self.des else ""

    @property
    def t(self) -> C.Trial | None:
        return self.trials.get(self.tid)

    # ------------------------------------------------------------ colores del mapa
    def _label(self, uid, key):
        t = self.trials.get(uid)
        if t:
            return t.label(key)
        d = self.des.get(uid) or {}
        return f"{key[0]} R{key[1] + 1}" if len(d.get("reps", [])) > 1 else key[0]

    def _color(self, uid, sh, d):
        key, t = (sh["code"], sh["rep"]), self.trials.get(uid)
        if self.paint == "trat" or t is None:
            return (T.treatment(d, sh["code"]) or {}).get("color", "#888888")
        if self.paint == "av":
            return "#C9CFC8" if not t.needs(key) else "#1D6B3F" if t.done(key) else "#FFFFFF"
        v = t.number(self.paint, t.value(self.paint, key))
        if v is None:
            return "#FFFFFF"
        return C.shade("#C4174F", v, *t.bounds(self.paint), base=(255, 232, 190))[0]

    # ------------------------------------------------------------ moverse
    def view_changed(self):
        """Se movió o acercó el mapa: qué hay en el centro y en qué escala."""
        m = self.map
        lv = m.level()
        x, y = m.center_m()
        if lv >= 1 and not self._hold("sid"):
            self.sid = m.in_sector(x, y) or self.sid
        if lv >= 2 and not self._hold("key"):
            near = m.parcel_near(x, y, 60 if lv == 2 else 1.4)
            if lv == 2:
                self.tid = near[0] if near else None
                if self.key and self.tid != self._key_uid:
                    self.key = None
            elif near:
                self._pick(*near)
            else:
                self.key = None
                if not m.spot:
                    m.spot = None
        self._holding = None
        if self._state() != self._k:
            self.refresh()

    def _state(self) -> tuple:
        """Lo que muestra la ficha: solo se rehace si esto cambia."""
        m, lv = self.map, self.map.level()
        row = None
        if lv == 3 and not self.key:
            r = C.nearest_row(m.row_list, *(m.spot or m.center_m()), 1.6)
            row = r["key"] if r else None
        return (lv, self.sid if lv else "", self.tid if lv > 1 else None, self.key if lv == 3 else None, row)

    _holding = None
    _key_uid = None

    def _hold(self, what):
        return self._holding and what in self._holding

    def _pick(self, uid, key):
        if (uid, key) != (self._key_uid, self.key):
            self.lens = "fotos" if self.trials.get(uid) and self.trials[uid].only_photos else "feno"
        self.tid, self.key, self._key_uid = uid, key, uid
        self.map.spot = None
        self.map.sel = (uid, key)

    def go_level(self, k, animate=True):
        m, plan = self.map, self.p["plan"]
        self._holding = ("sid", "key") if k < 2 else None
        if self.size_k == "down":
            self.size_k = "mid"
        if k == 0:
            m.goal = None
            m.fit(0, 0, plan["w"], plan["h"], animate=animate, hi=C.LEVEL_AT[0] * .98)
        elif k == 1:
            if not self.sid:
                self.sid = (m.me and m.in_sector(*m.me[:2])) or next(iter(self._sectors.values()), "") or \
                    plan["sectors"][0]["id"]
            self.go_sector(self.sid)
        elif k == 2:
            uid = self.tid if self.tid in self.des else None
            if uid is None or (self.sid and self._sectors.get(uid) != self.sid and self.sid in self._sectors.values()):
                uid = next((u for u, s in self._sectors.items() if s == self.sid), uid)
            uid = uid or next(iter(self._sectors), None)
            if uid is None:
                toast(self, "Todavía no hay ensayos ubicados en el mapa", None, self.sk)
                return
            self.go_trial(uid)
        else:
            if m.level() < 2 and self._sectors.get(self.tid) != self.sid:     # el ensayo de este sector
                self.tid, self.key = next((u for u, s in self._sectors.items() if s == self.sid), None), None
            t = self.t
            key = self.key or (t.next_pending() or t.walk[0] if t else None)
            if t and key and m.parcel_box(self.tid, key):
                self.go_parcel(self.tid, key)
            else:
                x, y = m.me[:2] if m.me and self.tid is None else m.center_m()
                m.fly(x, y, 16)

    def go_sector(self, sid):
        rs = [r for i, r, _m, _a in self.map._parts if i == sid]
        self.sid = sid
        self._holding = ("sid", "key")
        xs, ys = [v for r in rs for v in r[0::2]], [v for r in rs for v in r[1::2]]
        self.map.fit(min(xs), min(ys), max(xs), max(ys), lo=C.LEVEL_AT[0] * 1.1, hi=C.LEVEL_AT[1] * .95)

    def go_trial(self, uid):
        self.tid = uid
        t = self.trials.get(uid)
        self.sid = self._sectors.get(uid) or self.sid
        b = self.map.bounds_of(uid)
        if not b:
            return
        key = self.key if self._key_uid == uid else None
        at = self.map.parcel_box(uid, key or (t.next_pending() if t else None) or (t.walk[0] if t else None)) or \
            ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
        self._holding = ("sid", "key")
        if t is None or T.is_sectors(self.des[uid]):
            self.map.fit(*b, lo=C.LEVEL_AT[1] * 1.05, hi=C.LEVEL_AT[2] * .9)
        else:
            self.map.fly(*at, 4.4)

    def go_parcel(self, uid, key, animate=True):
        self._pick(uid, key)
        at = self.map.parcel_box(uid, key)
        self.sid = self._sectors.get(uid) or self.sid
        self._holding = ("sid", "key")
        if at:
            self.map.goal = at if self.map.me else None
            self.map.fly(*at, max(18, min(24, self.map.scale())), animate=animate)
        self._k = None

    def tap(self, x, y):
        """Un toque en el mapa, según la escala."""
        m = self.map
        lv, s = m.level(), m.scale()
        if self.size_k == "up":
            self.set_size("mid")
        if lv == 0:
            sid = m.in_sector(x, y)
            if sid:
                self.go_sector(sid)
            return
        near = m.parcel_near(x, y, max(1.2, 14 / s))
        if near:
            if lv < 2:
                self.key = None
                self.go_trial(near[0])
            else:
                self.go_parcel(*near)
            return
        if lv == 3:
            m.spot, self.key = (x, y), None
            m._redraw()
            self._holding = ("sid", "key")
            self._k = None
            self.refresh()
            return
        if lv == 1 and m.in_sector(x, y) not in (None, self.sid):
            self.go_sector(m.in_sector(x, y))
            return
        self._holding = None
        m.fly(x, y, 14 if lv == 2 else 4.4)

    def toggle_sat(self):
        m = self.map
        m.satellite = not m.satellite
        self.b_sat.set("sprout-outline" if m.satellite else "satellite-variant")
        m._redraw()

    # ------------------------------------------------------------ GPS
    def start_gps(self, ask=True):
        import geo
        if self._stream is not None or self.map is None:
            return
        if geo.IS_ANDROID and not ask:
            from android.permissions import check_permission  # type: ignore
            if not any(check_permission(p) for p in geo.LOCATION_PERMISSIONS):
                return

        def go(ok):
            if not ok:
                self._gps_msg = "Falta el permiso de ubicación: actívalo para la app en Ajustes del teléfono"
                toast(self, self._gps_msg, None, self.sk)
                return
            self._stream = geo.LocationStream(self.on_fix, self._gps_error)
            self._stream.start()
        geo.request_location_permission(go)

    def _gps_error(self, msg):
        self._gps_msg = msg
        self._stream = None

    def stop_gps(self):
        if self._stream is not None:
            self._stream.stop()
            self._stream = None

    def on_fix(self, lat, lon, acc, _t=None):
        m = self.map
        m.set_me(lat, lon, acc)
        x, y, _a = m.me
        if getattr(self, "_want_me", False):
            self._want_me = False
            self.go_me()
        if m._touches or m.flying or m.level() != 3 or not self._follow or acc > 6:
            self._live()
            return
        near = m.parcel_near(x, y, 1.2)
        # entrar a otra parcela abre su ficha (si no se está escribiendo en la actual)
        if near and near != (self._key_uid, self.key) and not self._busy():
            self.go_parcel(*near)
        self._live()

    def _busy(self) -> bool:
        ed = getattr(self, "ed", None)
        return bool(ed is not None and (ed.txt or ed.pick))

    def _live(self):
        lb = getattr(self, "l_dist", None)
        if lb is not None and lb.parent is not None:
            lb.text = self._where_text()

    def _where_text(self) -> str:
        m = self.map
        at = m.parcel_box(self.tid, self.key) if self.key else None
        if not m.me or not at:
            return ""
        polys = [p for u, k, p, _s in m.parcels() if (u, k) == (self.tid, self.key)]
        d = min(C.poly_distance(p, *m.me[:2]) for p in polys)
        if d < max(1.5, min(4, m.me[2])):
            return "Estás aquí"
        br = math.degrees(math.atan2(at[0] - m.me[0], at[1] - m.me[1])) % 360
        return (f"{d:.0f} m" if d < 1000 else f"{d / 1000:.1f} km".replace(".", ",")) + " al " + RUMBOS[int((br + 22.5) % 360 // 45)]

    def go_me(self):
        m = self.map
        if m.me is None:
            self._want_me = True
            self.start_gps()
            if self._stream is not None or not self._gps_msg:
                toast(self, "Buscando tu ubicación…", None, self.sk)
            elif self._gps_msg:
                toast(self, self._gps_msg, None, self.sk)
            return
        plan = self.p["plan"]
        if not (0 <= m.me[0] <= plan["w"] and 0 <= m.me[1] <= plan["h"]):
            toast(self, f"Estás fuera de {self.p['name']}", None, self.sk)
            return
        self._holding = None
        self._follow = True
        m.fly(*m.me[:2], 18)

    # ------------------------------------------------------------ la ficha
    def refresh(self):
        m = self.map
        if m is None:
            return
        lv = m.level()
        self._k = self._state()
        m.sid = self.sid
        m.sel = (self.tid, self.key) if self.key else None
        if lv < 3 and m.spot:
            m.spot = None
        m._redraw()
        names = [self.p["name"]]
        if lv > 0 and self.sid:
            s = m._info[self.sid]
            names.append(f"Sector {s['sector']}, equipo {s['equipo']}")
        if lv > 1 and self.tid:
            names.append(self._name(self.tid))
        if lv > 2 and self.key:
            names.append(self._label(self.tid, self.key))
        self.crumbs.set(names)
        self.sheet.seg.choose(lv)
        b = self.sheet.body
        b.clear_widgets()
        self.ed = self.l_dist = None
        (self._predio, self._sector, self._ensayo, self._parcela)[lv](b)
        self.sheet.sv.scroll_y = 1
        if self.size_k != "up":
            self.set_size("mid" if self.size_k == "mid" else self.size_k)

    def head(self, b, title, sub="", right=None):
        row = BoxLayout(size_hint_y=None, spacing=dp(8))
        col = vbox(2)
        col.bind(height=lambda _w, h: setattr(row, "height", max(h, dp(34))))
        col.pos_hint = {"top": 1}
        col.add_widget(Tx(title, 25, self.sk, head=True))
        if sub:
            col.add_widget(Tx(sub, 15, self.sk, self.sk["mut"]))
        row.add_widget(col)
        if right is not None:
            row.add_widget(right)
        b.add_widget(row)

    # ---- predio
    def _predio(self, b):
        d = _dt.date.today()
        self.head(b, f"Hoy en {self.p['name']}", f"{DAYS[d.weekday()].capitalize()} {d.day} de {MONTHS[d.month - 1]}, "
                                                 f"semana {d.isocalendar()[1]}")
        sk = self.sk
        self.q = TextInput(hint_text="Ir a una hilera o sector, ej. 521", multiline=False, input_type="number",
                           size_hint_y=None, height=dp(50), font_name=sk["font"], font_size=kit.fs(16),
                           background_normal="", background_active="", background_color=c(sk["soft"]),
                           foreground_color=c(sk["ink"]), hint_text_color=c(sk["mut"]), cursor_color=c(sk["acc"]),
                           padding=(dp(16), dp(14)))
        self.q.bind(text=lambda _w, t: self._search(t), focus=lambda _w, f: f and self.set_size("up"))
        b.add_widget(self.q)
        self.res = vbox(0)
        b.add_widget(self.res)
        self._search("")

    def _search(self, text):
        r = self.res
        r.clear_widgets()
        if text.strip():
            hits = C.find_rows(self.map.row_list, self.p["plan"]["sectors"], text)
            for h in hits[:20]:
                r.add_widget(Item(h["title"], h["sub"], lambda h=h: self._go_hit(h), dot="#2563EB", sk=self.sk))
            if not hits:
                r.add_widget(Tx("No hay hilera ni sector con ese número.", 15, self.sk, self.sk["mut"]))
            return
        for t in self.tasks():
            r.add_widget(Item(t[1], t[2], t[3], dot=t[0], sk=self.sk))

    def _go_hit(self, h):
        self.q.focus = False
        self.set_size("mid")
        if h["kind"] == "sector":
            self.go_sector(h["sid"])
            return
        w = h["row"]
        x, y = (w["x0"] + w["x1"]) / 2, (w["y0"] + w["y1"]) / 2
        self.key = None
        self.map.spot = (x, y)
        self.sid = self.map.in_sector(x, y) or self.sid
        self._holding = ("sid", "key")
        self.map.fly(x, y, 15)

    def tasks(self) -> list[tuple]:
        """Lo que toca hoy: [(color, título, detalle, acción)]."""
        out = []
        from ui import cosecha_ui as CU
        for s in CU.store().all():
            st = K.status(s)
            if st["kind"] in ("late", "due", "soon"):
                sid = self._site_sector(s)
                out.append((KIND_COL[st["kind"]], f"Cosecha: {s['name']}", st["text"],
                            (lambda sid=sid: self.go_sector(sid)) if sid else app().open_cosecha))
        for t in self.trials.values():
            n, tot = t.progress()
            if n < tot:
                placed = self.map.bounds_of(t.uid) is not None
                out.append(("#1D6B3F" if self.sk["bg"] == "#FFFFFF" else self.sk["acc"],
                            f"{t.name}: falta{'n' if tot - n > 1 else ''} {tot - n}",
                            f"{'Fotos' if t.only_photos else 'Fenología'} de la semana" + ("" if placed else ", sin ubicar en el mapa"),
                            (lambda u=t.uid: (setattr(self, "key", None), self.go_trial(u))) if placed else
                            (lambda t=t: self.open_matrix(t))))
        for t in self.trials.values():
            for k in t.walk:
                f = t.findings(k)
                if f:
                    out.append(("#C4174F", f"{f[-1]} en {t.label(k)}", t.name, lambda u=t.uid, k=k: self._go_san(u, k)))
        try:
            from ui.pending import today_tasks
            for x in today_tasks():
                if x["key"] in ("notebook", "backup") and not x["done"]:
                    out.append(("#7A8B80", x["title"], x["detail"], x["run"] if x["key"] == "backup" else
                                (lambda: app().open_in_crop("open_notebook"))))
        except Exception as exc:  # noqa: BLE001
            print("campo: pendientes:", exc)
        if not out:
            out.append((self.sk["acc"], "Todo al día", "No queda nada pendiente para hoy", None))
        return out

    def _go_san(self, uid, key):
        if self.map.parcel_box(uid, key):
            self.go_parcel(uid, key)
            self.lens = "san"
        else:
            self.open_matrix(self.trials[uid], "san")

    def _site_sector(self, s) -> str:
        """El sector del mapa donde está ese ensayo del calendario de cosecha."""
        uid = s.get("design")
        if uid in self._sectors and self._sectors[uid]:
            return self._sectors[uid]
        t = next((t for t in self.trials.values() if t.site is not None and t.site["uid"] == s["uid"]), None)
        if t and self._sectors.get(t.uid):
            return self._sectors[t.uid]
        e, n = T.where(s)
        sid = f"E{e}-S{n}"
        return sid if sid in self.map._info and TM.in_predio(dict(s, field=None, geo=None), self.p) else ""

    # ---- sector
    def _sector(self, b):
        s = self.map._info.get(self.sid)
        if not s:
            self.head(b, self.p["name"], "Toca un sector del mapa")
            return
        self.head(b, f"Sector {s['sector']}, equipo {s['equipo']}",
                  f"{s.get('ha', 0):.2f} ha, ".replace(".", ",") + f"{s.get('hileras', 0)} hileras"
                  + (f", {' y '.join(s['variedades'])}" if s.get("variedades") else ""))
        from ui import cosecha_ui as CU
        today = _dt.date.today()
        for site in [x for x in CU.store().all() if self._site_sector(x) == self.sid]:
            st = K.status(site)
            p = next((p for p in site["passes"] if p["date"] == today.isoformat() and not p["deleted"] and not p.get("maybe")), None)
            b.add_widget(gap(2))
            b.add_widget(Tx(f"Cosecha de {site['name']}", 16, self.sk, bold=True))
            b.add_widget(Tx(st["text"], 15, self.sk, self.sk["mut"]))
            if p:
                two = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(8))
                two.add_widget(Btn("Anotar kilos", lambda u=site["uid"]: self._site(u), "main", self.sk, 15.5, 50))
                two.add_widget(Btn("No pasó hoy", lambda x=site, p=p: self._pass(x, p), "soft", self.sk, 15.5, 50))
                b.add_widget(two)
            else:
                b.add_widget(Btn("Confirmar que pasó la máquina hoy", lambda x=site: self._pass(x), "main", self.sk, 16, 52))
        b.add_widget(gap(4))
        for uid, sid in self._sectors.items():
            if sid == self.sid:
                t = self.trials.get(uid)
                n = t.progress() if t else None
                b.add_widget(Item(self._name(uid), f"{n[0]} de {n[1]} parcelas esta semana" if n else "Diseño sin ensayo de muestreo",
                                  lambda u=uid: (setattr(self, "key", None), self.go_trial(u)), dot=self.sk["acc"], sk=self.sk))
        ws = next((w for w in app().workspaces.list() if w.get("profile") == "predio" and w["code"] == self.p["code"]), None)
        if ws:
            b.add_widget(Item("Muestreo del predio", "Fenología por sector", lambda: self._predio_ws(ws), ico="sprout-outline", sk=self.sk))
        b.add_widget(Item("Plagas y malezas", "Registrar en AeonScout", lambda: app().open_scout(), ico="magnify", sk=self.sk))

    def _predio_ws(self, ws):
        app().open_workspace(ws["id"], target="sectors")
        app()._history = ["crops"]

    def _site(self, uid):
        from ui.cosecha_ui import open_site
        open_site(uid)

    def _pass(self, site, p=None):
        from ui import cosecha_ui as CU
        st = CU.store()
        if p is None:
            q = K.add_pass(site, _dt.date.today())
        else:
            K.remove_pass(site, p["uid"])
        st.save(site)
        CU.sync_now()
        for t in self.trials.values():
            if t.site is not None and t.site["uid"] == site["uid"]:
                t.site = site
        self.refresh()
        toast(self, "Pasada anotada" if p is None else "Pasada quitada",
              (lambda: self._pass(st.get(site["uid"]), q)) if p is None else None, self.sk)

    # ---- ensayo
    def _ensayo(self, b):
        if not self.tid:
            s = self.map._info.get(self.sid)
            self.head(b, f"Sector {s['sector']}, equipo {s['equipo']}" if s else self.p["name"],
                      "No hay un ensayo aquí. Acércate para ver las hileras o elige uno:")
            for uid in self._sectors:
                b.add_widget(Item(self._name(uid), "", lambda u=uid: self.go_trial(u), dot=self.sk["acc"], sk=self.sk))
            return
        t = self.t
        if t is None:
            self.head(b, self._name(self.tid), "Este diseño aún no tiene ensayo de muestreo")
            b.add_widget(Btn("Abrir en Diseño de ensayos", app().open_designs, "main", self.sk))
            return
        n, tot = t.progress()
        self.head(b, t.name, f"{n} de {tot} parcelas esta semana" if tot else "La fenología no va por parcela en este ensayo")
        if tot:
            bar = Widget(size_hint_y=None, height=dp(12))
            with bar.canvas:
                Color(*c(self.sk["line"]))
                r0 = RoundedRectangle(radius=[dp(6)])
                Color(*c(self.sk["acc"]))
                r1 = RoundedRectangle(radius=[dp(6)])

            def lay(w, *_):
                r0.pos = r1.pos = w.pos
                r0.size, r1.size = w.size, (max(dp(12) if n else 0, w.width * n / tot), w.height)
            bar.bind(pos=lay, size=lay)
            b.add_widget(bar)
        b.add_widget(Seg(PAINT, self.paint, self.set_paint, self.sk, 42, 14, prop=True))
        if self.paint == "trat":
            g = GridLayout(cols=2, size_hint_y=None, spacing=(dp(10), dp(4)))
            g.bind(minimum_height=g.setter("height"))
            for x in t.treats:
                g.add_widget(self._chip(x["color"], x["name"] or x["code"]))
            b.add_widget(g)
        else:
            b.add_widget(Tx("Verde: registrada. Blanco: falta." if self.paint == "av" else
                            "De claro a frambuesa: de menos a más. Blanco: sin dato esta semana.", 14.5, self.sk, self.sk["mut"]))
        nx = t.next_pending()
        if nx:
            b.add_widget(Btn(f"Ir a {t.label(nx)}", lambda: self.go_parcel(t.uid, nx), "main", self.sk, 17, 54))
        two = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(8))
        two.add_widget(Btn("Ver su matriz", lambda: self.open_matrix(t), "main" if not nx else "soft", self.sk, 15.5, 50))
        two.add_widget(Btn("Ajustar con GPS", lambda: app_gps(t.uid), "soft", self.sk, 15.5, 50))
        b.add_widget(two)

    def _chip(self, col, text):
        row = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(7))
        w = Widget(size_hint=(None, None), size=(dp(13), dp(13)), pos_hint={"center_y": .5})
        with w.canvas:
            Color(*c(col))
            r = RoundedRectangle(size=w.size, radius=[dp(4)])
        w.bind(pos=lambda w, v: setattr(r, "pos", v))
        row.add_widget(w)
        lb = Tx(text, 14, self.sk, self.sk["mut"], pos_hint={"center_y": .5}, max_lines=1, shorten=True, shorten_from="right")
        row.add_widget(lb)
        return row

    def set_paint(self, k):
        self.paint = k
        self.refresh()

    # ---- parcela
    def _parcela(self, b):
        t = self.t
        if not self.key:
            self._spot(b)
            return
        if t is None:
            self.head(b, self._label(self.tid, self.key), self._name(self.tid))
            b.add_widget(Tx("Este diseño aún no tiene ensayo de muestreo: conviértelo en Diseño de ensayos.", 15, self.sk, self.sk["mut"]))
            b.add_widget(Btn("Abrir Diseño de ensayos", app().open_designs, "main", self.sk))
            return
        self.l_dist = Tx(self._where_text(), 15, self.sk, "#1E4FC2" if self.sk["bg"] != kit.NIGHT["bg"] else "#8FB4FF", bold=True,
                         halign="right", size_hint_x=None, width=dp(106))
        self.l_dist.pos_hint = {"top": .92}
        row = t.row_name(self.key)
        self.head(b, t.label(self.key), t.treat_name(self.key[0]) + (f", {row[:1].lower()}{row[1:]}" if row else ""), self.l_dist)
        g = GridLayout(cols=5, size_hint_y=None, height=dp(58), spacing=dp(6))
        for k, name in LENS_BTN:
            v = t.value(k, self.key)
            btn = Btn(f"{name}\n[b]{C.fmt(k, v) if v else '–'}[/b]", lambda k=k: self.set_lens(k), "sel" if k == self.lens else "soft",
                      self.sk, 13, 58)
            btn.markup, btn.bold, btn.padding = True, False, (dp(1), 0)
            g.add_widget(btn)
        b.add_widget(g)
        nx = t.next_pending(self.key)
        main = f"Guardar e ir a {t.label(nx)}" if nx and self.lens == "feno" else "Guardar"
        self.ed = Editor(t, self.key, self.lens, self.saved, self.sk, main)
        b.add_widget(self.ed)
        h = t.history("feno", self.key)
        if len(h) > 1:
            b.add_widget(gap(6))
            b.add_widget(Tx("Su temporada", 16, self.sk, bold=True))
            b.add_widget(Tx(f"BBCH, {len(h)} semanas con registro", 14, self.sk, self.sk["mut"]))
            b.add_widget(Spark(h, len(t.weeks), self.sk["acc"], 2, True, size_hint_y=None, height=dp(64)))
        b.add_widget(Btn("Ver en la matriz", lambda: self.open_matrix(t), "soft", self.sk, 15.5, 48))

    def set_lens(self, k):
        self.lens = k
        self.refresh()

    def saved(self, u):
        t, key = self.t, self.key

        def back():
            kit.undo(t, u)
            self.lens = {"feno": "feno"}.get(u["kind"], u.get("lens", "feno"))
            self.go_parcel(t.uid, key)
            self.refresh()
        nx = t.next_pending(key) if u["kind"] == "feno" else None
        if nx and self.map.parcel_box(t.uid, nx):
            self.go_parcel(t.uid, nx)
        else:
            self.refresh()
        toast(self, f"{t.label(key)} guardado", back, self.sk)

    def _spot(self, b):
        x, y = self.map.spot or self.map.center_m()
        r = C.nearest_row(self.map.row_list, x, y, 1.6)
        s = self.map._info.get(self.sid)
        self.head(b, f"Hilera {r['n']}" if r else "Entre hileras",
                  (f"Sector {s['sector']}, equipo {s['equipo']}, " if s else "") + "fuera de un ensayo")
        if r:
            bits = [f"{r['L']:.0f} m" if r.get("L") else "", f"{r['pl']} plantas" if r.get("pl") else "", r.get("var") or "",
                    f"plantada {r['anio']}" if r.get("anio") else ""]
            b.add_widget(Tx(", ".join(x for x in bits if x), 15.5, self.sk))
            from ui.plantas_ui import open_row_edit
            b.add_widget(Btn("Ver o corregir esta hilera", lambda: open_row_edit(r["key"]), "soft", self.sk, 16, 52))
        b.add_widget(Btn("Registrar plaga, enfermedad o maleza", lambda: app().open_scout(), "main", self.sk, 16, 52))
        b.add_widget(Btn("Anotar en el cuaderno", lambda: app().open_in_crop("open_notebook"), "soft", self.sk, 16, 52))

    # ------------------------------------------------------------ matriz y menú
    def open_matrix(self, t, lens=None):
        from ui.campo_matriz import open_matrix
        open_matrix(t.uid, lens or (self.lens if self.map.level() == 3 else None))

    def open_menu(self):
        if self.menu is None:
            self.menu = Menu(self)
            self.add_widget(self.menu)
            Animation(opacity=1, d=.16).start(self.menu)

    def close_menu(self):
        if self.menu is not None:
            self.remove_widget(self.menu)
            self.menu = None

    def on_back(self) -> bool:
        """«Atrás» del teléfono: cierra el menú, achica la ficha o se aleja una escala."""
        if self.menu is not None:
            self.close_menu()
            return True
        if self.map is None:
            return False
        if self.size_k == "up":
            self.set_size("mid")
            return True
        lv = self.map.level()
        if lv:
            self.go_level(lv - 1)
            return True
        return False


def app_gps(uid):
    from ui.design_ui import open_gps_track
    open_gps_track(uid)


class Menu(BoxLayout):
    """≡: el cultivo, el predio y todas las funciones que no dependen del lugar."""

    def __init__(self, scr, **kw):
        super().__init__(orientation="vertical", **kw)
        self.scr, sk = scr, scr.sk
        self.opacity = 0
        with self.canvas.before:
            Color(*c(sk["bg"]))
            r = RoundedRectangle(radius=[0])
        self.bind(pos=lambda *_: setattr(r, "pos", self.pos), size=lambda *_: setattr(r, "size", self.size))
        top = BoxLayout(size_hint_y=None, height=dp(66), padding=(dp(18), dp(10), dp(10), 0))
        top.add_widget(Tx("AeonCrop", 25, sk, head=True, pos_hint={"center_y": .5}))
        x = Btn("Cerrar", scr.close_menu, "bare", sk, 16, 48, size_hint_x=None, width=dp(90), pos_hint={"center_y": .5})
        top.add_widget(x)
        self.add_widget(top)
        sv = ScrollView(do_scroll_x=False, bar_width=0)
        b = vbox(0, (dp(16), dp(4), dp(16), dp(30)))
        sv.add_widget(b)
        self.add_widget(sv)
        import crops
        from ui import theme
        row = next((x for x in crops.CATALOG if x[0] == theme.crop_id), crops.CATALOG[0])
        b.add_widget(Item(f"Cultivo: {row[1]}", f"{row[2]}, {row[3]}", self.pick_crop, ico="fruit-cherries", sk=sk))
        if len(getattr(scr, "preds", [])) > 1:
            b.add_widget(Item(f"Predio: {scr.p['name']}", "Tocar para cambiar", self.pick_predio, ico="map-outline", sk=sk))
        C_ = lambda f: (lambda: app().open_in_crop(f))   # noqa: E731
        for title, items in (
                ("Datos", (("grid", "Matrices de los ensayos", "Todas las parcelas en una pantalla", self.matrix),
                           ("chart-timeline-variant", "Línea de tiempo", "Curva y fotos de cada variedad", C_("open_season_timeline")),
                           ("file-chart-outline", "Fenología e informes", "Muestreo, vista previa y PDF", C_("pheno")),
                           ("scale-balance", "Rendimiento", "Estimaciones de kilos", C_("open_yield")),
                           ("calendar-check-outline", "Calendario de cosecha", "Pasadas, días sin cosecha y kilos", C_("open_cosecha")))),
                ("Campo", (("ruler-square", "Diseño de ensayos", "Hileras, tratamientos y planos", lambda: app().open_designs()),
                           ("crosshairs-gps", "Seguimiento GPS", "Marcar dónde empieza cada hilera", lambda: app().open_gps_track()),
                           ("sprout-outline", "Plantas", "Ficha de cada planta", C_("open_plantas")),
                           ("magnify", "AeonScout", "Plagas, malezas y enfermedades", lambda: app().open_scout()),
                           ("pencil-outline", "Cuaderno", "Notas y dibujos del día", C_("open_notebook")))),
                ("Inteligencia artificial", (("creation", "IA+", "Marcar fotos y entrenar", lambda: app().open_ai_entry("iaplus")),
                                             ("gamepad-variant-outline", "Juegos IA", "Enseñarle jugando", lambda: app().open_ai_entry("ia")))),
                ("App", (("cog-outline", "Ajustes", "Diseño, colores y cuenta de Google", lambda: app().open_settings(general_only=True)),
                         ("sync", "Sincronizar", "Juntar con Google Drive", lambda: app().sync_all_crops())))):
            b.add_widget(gap(18))
            b.add_widget(Tx(title, 14.5, sk, sk["mut"], bold=True))
            b.add_widget(gap(6))
            for ico, name, sub, run in items:
                b.add_widget(Item(name, sub, lambda run=run: self.run(run), ico=ico, sk=sk))

    def run(self, fn):
        self.scr.close_menu()
        fn()

    def on_touch_down(self, t):
        super().on_touch_down(t)
        return True

    def matrix(self):
        ts = list(self.scr.trials.values())
        if not ts:
            app().toast("Todavía no hay ensayos con diseño")
            return
        t = self.scr.t or ts[0]
        self.scr.open_matrix(t)

    def pick_crop(self):
        import crops
        from ui.common import pick_dialog
        from ui.home import crops_enabled
        items = []
        for cid, name, kind, _m in crops.CATALOG:
            ok = cid in crops.CROPS and cid in crops_enabled()
            items.append((name, kind + ("" if ok else ", próximamente"),
                          (lambda cid=cid: app().choose_crop(cid)) if ok else (lambda: app().toast("Próximamente")), None))
        pick_dialog("Cultivo", items)

    def pick_predio(self):
        from ui.common import pick_dialog

        def go(i):
            s = self.scr
            s.close_menu()
            s.predio_i, s.map, s.trials, s._k, s.sid, s.tid, s.key = i, None, {}, None, "", None, None
            s.on_pre_enter()
        pick_dialog("Predio", [(p["name"], p["code"], lambda i=i: go(i)) for i, p in enumerate(self.scr.preds)])
