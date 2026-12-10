"""
ui/trial_map_ui.py
==================
Mapa de ensayos (Diseño de ensayos › mapa): la imagen satelital del predio con SOLO los ensayos,
cada uno dibujado en su lugar real con las parcelas del color de su tratamiento. Tocar un ensayo
lo acerca; tocar una parcela muestra sus datos y los de su tratamiento (trial_design.plot_info).
«Ubicar» deja girar y mover el plano sobre las hileras del satélite; queda en el diseño (y la web
lo ve igual: web/trialmap.js).
"""
from __future__ import annotations

import math

from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Line, Mesh, Rectangle, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.properties import DictProperty, ListProperty, StringProperty
from kivymd.uix.boxlayout import MDBoxLayout

import trial_design as T
from ui import theme
from ui.plantas_ui import (PlRow, PlScreen, app, buttons, card, field, ic, lbl, pills_row, section, swatch,
                           _num, _screen)
from ui.sector_map import SectorMap, _point_in
from ui.theme import c

GREEN = "#1F3B2D"
KIND = {"borde": ("#E6E9DF", "Borde (fuera del estudio)"), "sinplanta": ("#FFFFFF", "Sin planta"),
        "libre": ("#F7F2E7", "Libre"), "vacio": ("#EDE3D0", "Vacío"), "chicote": ("#D9CDB5", "Chicote"),
        "drain": ("#B6D5F2", "Drenaje")}


def _store():
    from ui.design_ui import store
    return store()


def predios() -> list[dict]:
    """Predios del teléfono con plano satelital: [{code, name, plan}]."""
    from ui.sector_map import load_map
    out = []
    try:
        wss = [w for w in app().workspaces.list() if w.get("profile") == "predio"]
    except Exception:  # noqa: BLE001
        wss = []
    for w in wss:
        plan = load_map(w["code"])
        if plan and plan.get("geo"):
            out.append({"code": w["code"], "name": w.get("name") or plan.get("name", w["code"]), "plan": plan})
    if not out:
        plan = load_map("AM")
        if plan and plan.get("geo"):
            out.append({"code": "AM", "name": plan.get("name", "El Amanecer"), "plan": plan})
    return out


def _norm(s):
    import unicodedata
    return unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().lower().strip()


def in_predio(d: dict, p: dict) -> bool:
    plan = p["plan"]
    if d.get("geo"):
        x, y = to_plan(plan, d["geo"]["lat"], d["geo"]["lon"])
        return 0 <= x <= plan["w"] and 0 <= y <= plan["h"]
    pl = _norm(d.get("place"))
    names = [_norm(x) for x in (plan.get("name"), p["name"], p["code"])]
    return bool(pl) and any(n == pl or n in pl or pl in n for n in names if n)


def to_plan(plan, lat, lon):
    g = plan["geo"]
    return lon * g["kx"] - g["x0"], lat * g["ky"] - g["y0"]


def to_latlon(plan, x, y):
    g = plan["geo"]
    return (y + g["y0"]) / g["ky"], (x + g["x0"]) / g["kx"]


# ============================================================================ el mapa
class TrialMap(SectorMap):
    """El satélite (modo limpio) con los ensayos encima. trials: [(diseño, geo)]."""
    trials = ListProperty()
    picked = ListProperty([])          # [uid, hilera, tramo, código]
    chosen = StringProperty("")        # ensayo elegido
    pins = DictProperty()              # uid -> (x, y) en metros del plano (sin ubicar)

    def __init__(self, plan, on_pick, **kw):
        super().__init__(plan, on_select=None, zoomable=True, **kw)
        self.clean = True
        self.satellite = True
        self.on_pick = on_pick
        self._shapes = []              # (uid, tramo, polígono en metros del plano)
        self._name_hits = []           # (uid, x, y, w, h) en pantalla local
        self.bind(trials=self._rebuild, picked=self._redraw, chosen=self._redraw, pins=self._redraw)

    def _rebuild(self, *_):
        self._shapes = []
        for d, geo in self.trials:
            if not geo:
                continue
            for sh in T.footprint_geo(d, geo):
                self._shapes.append((d["uid"], sh, [to_plan(self.plan, la, lo) for la, lo in sh["poly"]], d))
        self._redraw()

    def bounds_of(self, uid):
        pts = [p for u, _s, poly, _d in self._shapes if u == uid for p in poly]
        if not pts:
            return None
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)

    def _tex(self, text, size=10, bold=True):
        key = ("_t", text, size)
        if key not in self._textures:
            lb = CoreLabel(text=text, font_size=sp(size), bold=bold)
            lb.refresh()
            self._textures[key] = lb.texture
        return self._textures[key]

    def _overlay(self, ts):
        self._name_hits = []
        s = self._base() * self.zoom
        heads = {}
        for uid, sh, poly, d in self._shapes:
            plot = sh["kind"] == "plot"
            col = (T.treatment(d, sh.get("code", "")) or {}).get("color", "#888888") if plot else KIND.get(sh["kind"], ("#DDDDDD",))[0]
            focus = uid == self.chosen
            pk = self.picked
            sel = bool(pk) and pk[0] == uid and pk[1] == sh["row"] and pk[2] == sh["item"]
            same = plot and bool(pk) and pk[0] == uid and pk[3] == sh.get("code")
            pts = [ts(x, y) for x, y in poly]
            Color(*c(col, (.82 if focus else .62) if plot else (.6 if focus else .38)))
            Mesh(vertices=[v for p in pts for v in (p[0], p[1], 0, 0)], indices=[0, 1, 2, 3], mode="triangle_fan")
            Color(*c("#FFFFFF" if sel else col if plot else "#8E9A82"))
            Line(points=[v for p in pts for v in p], close=True, width=dp(2.4) if sel else dp(1.3) if same else dp(.8))
            if plot:          # el código, si cabe
                w = math.dist(pts[0], pts[1])
                h = math.dist(pts[1], pts[2])
                tex = self._tex(f"{sh['code']}{'R%d' % (sh['rep'] + 1) if len(d['reps']) > 1 else ''}")
                if max(w, h) > tex.width + dp(4) and min(w, h) > tex.height * .9:
                    cx, cy = sum(p[0] for p in pts) / 4, sum(p[1] for p in pts) / 4
                    Color(1, 1, 1, .85)
                    RoundedRectangle(pos=(cx - tex.width / 2 - dp(3), cy - tex.height / 2), size=(tex.width + dp(6), tex.height),
                                     radius=[dp(4)])
                    Color(*c(GREEN))
                    Rectangle(texture=tex, size=tex.size, pos=(cx - tex.width / 2, cy - tex.height / 2))
            if sh["row"] == 0 and sh["item"] == 0:
                heads[uid] = (pts[0], d)
        # el nombre de cada ensayo junto a su cabecera (o un pin si no está ubicado)
        items = [(uid, p, d) for uid, (p, d) in heads.items()]
        for d, geo in self.trials:
            if not geo and d["uid"] in self.pins:
                items.append((d["uid"], ts(*self.pins[d["uid"]]), d))
        for uid, (x, y), d in items:
            placed = uid in heads
            tex = self._tex(d["name"] if placed else f"{d['name']} · sin ubicar", 11)
            bw, bh = tex.width + dp(16), tex.height + dp(8)
            bx, by = x - bw / 2, y + dp(8)
            col = (d["treatments"][0]["color"] if d["treatments"] else "#2E7D5B") if placed else "#6E7E75"
            Color(0, 0, 0, .3)
            RoundedRectangle(pos=(bx + dp(1), by - dp(2)), size=(bw, bh), radius=[dp(9)])
            Color(*c(col))
            RoundedRectangle(pos=(bx - dp(2), by - dp(2)), size=(bw + dp(4), bh + dp(4)), radius=[dp(11)])
            Color(1, 1, 1, 1)
            RoundedRectangle(pos=(bx, by), size=(bw, bh), radius=[dp(9)])
            Color(*c(GREEN))
            Rectangle(texture=tex, size=tex.size, pos=(bx + dp(8), by + dp(4)))
            self._name_hits.append((uid, bx, by, bw, bh))

    def sector_at(self, sx, sy):
        """Un toque: nombre de un ensayo, una parcela o nada (los sectores no se eligen aquí)."""
        lx, ly = sx - self.x, sy - self.y
        for uid, bx, by, bw, bh in self._name_hits:
            if bx - dp(6) <= lx <= bx + bw + dp(6) and by - dp(6) <= ly <= by + bh + dp(6):
                self.on_pick(uid, None)
                return None
        x, y = self.to_map(sx, sy)
        for uid, sh, poly, _d in reversed(self._shapes):
            if _point_in([v for p in poly for v in p], x, y):
                self.on_pick(uid, sh)
                return None
        self.on_pick(None, None)
        return None


# ============================================================================ pantalla
class TrialMapScreen(PlScreen):
    predio_i = 0

    def on_pre_enter(self, *_):
        self.title = "Mapa de ensayos"
        self.actions = [["fit-to-screen-outline", lambda x: self.show_all(), "Ver todos"]]
        self.placing = None
        self.build()

    def build(self):
        body = self.clear()
        self.preds = predios()
        if not self.preds:
            k = card()
            k.add_widget(lbl("No hay predios con mapa satelital en el teléfono.", 14, True))
            body.add_widget(k)
            return
        p = self.preds[min(self.predio_i, len(self.preds) - 1)]
        self.p = p
        if len(self.preds) > 1:
            body.add_widget(pills_row([(x["name"], lambda i=i: self.set_predio(i), x is p, None, GREEN)
                                       for i, x in enumerate(self.preds)], 34))
        from kivy.core.window import Window
        self.map = TrialMap(p["plan"], self.on_pick, size_hint_y=None, height=max(dp(320), Window.height * .58))
        body.add_widget(self.map)
        self.panel = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(8))
        body.add_widget(self.panel)
        self.load_trials()
        self.info()
        self.show_all(animate=False)

    def set_predio(self, i):
        self.predio_i = i
        self.build()

    def designs(self):
        return [d for d in _store().all() if in_predio(d, self.p)]

    def load_trials(self):
        mine = self.designs()
        trials = []
        pins = {}
        for d in mine:
            geo = (self.placing or {}).get("geo") if self.placing and self.placing["d"]["uid"] == d["uid"] else d.get("geo")
            if self.placing and self.placing["d"]["uid"] == d["uid"]:
                d = self.placing["d"]
            trials.append((d, geo))
            if not geo:
                w = T.where(d)
                sid = f"E{w[0]}-S{w[1]}"
                if sid in self.map._labels:
                    pins[d["uid"]] = self.map._labels[sid]
        if self.placing and not any(d["uid"] == self.placing["d"]["uid"] for d, _g in trials):
            trials.append((self.placing["d"], self.placing["geo"]))
        self.map.pins = pins
        self.map.trials = trials

    def show_all(self, animate=True):
        boxes = [self.map.bounds_of(d["uid"]) for d, g in self.map.trials if g]
        boxes = [b for b in boxes if b]
        if boxes:
            pad = 30
            self.map.focus_box(min(b[0] for b in boxes) - pad, min(b[1] for b in boxes) - pad,
                               max(b[2] for b in boxes) + pad, max(b[3] for b in boxes) + pad, .9, animate)
        else:
            self.map.focus("", animate)
        self.map.chosen, self.map.picked = "", []
        self.info()

    # ---------------------------------------------------------------- toques
    def on_pick(self, uid, sh):
        if self.placing:
            return
        if uid is None:
            self.map.picked = []
            self.info(self.map.chosen or None)
            return
        if self.map.chosen != uid:
            self.map.chosen = uid
            b = self.map.bounds_of(uid)
            if b:
                self.map.focus_box(*b, fill=.85)
        self.map.picked = [uid, sh["row"], sh["item"], sh.get("code", "")] if sh else []
        self.info(uid, sh)

    # ---------------------------------------------------------------- panel
    def info(self, uid=None, sh=None):
        if self.placing:
            return self.place_ui()
        box = self.panel
        box.clear_widgets()
        mine = self.designs()
        if not uid:
            k = card()
            k.add_widget(section(f"Ensayos en {self.p['name']}"))
            if not mine:
                k.add_widget(lbl("Ningún diseño está en este predio todavía.", 13, False, theme.MUTED))
            for d in mine:
                k.add_widget(self._trial_row(d))
            others = [d for d in _store().all() if not in_predio(d, self.p)]
            if others:
                k.add_widget(section("Otros diseños (ubicar aquí)"))
                for d in others:
                    k.add_widget(self._trial_row(d, other=True))
            k.add_widget(lbl("Toque un ensayo para acercarse; toque una parcela para ver sus datos.", 12, False, theme.MUTED))
            box.add_widget(k)
            return
        d = _store().get(uid)
        if not d:
            return
        k = card()
        k.add_widget(lbl(d["name"], 19, True, GREEN))
        k.add_widget(lbl(" · ".join(x for x in (d.get("place"), d.get("sector") and f"sector {d['sector']}",
                                                 d.get("riego") and f"equipo {d['riego']}", f"{len(d['rows'])} hileras") if x),
                         12.5, False, theme.MUTED))
        hv = harvest_text(d)
        if hv:
            k.add_widget(lbl(f"{ic('tractor', '#B9770E', 14)} Cosecha: {hv}", 13, True, "#7A5A12"))
        box.add_widget(k)
        if sh and sh["kind"] == "plot":
            i = T.plot_info(d, sh)
            pc = card()
            pc.add_widget(lbl(f"{ic('square-rounded', i['color'], 18)} [b]{i['code']}[/b]  {i['name']}   ·   {i['rep']}", 16, False, GREEN))
            grid = MDBoxLayout(adaptive_height=True, spacing=dp(10))
            for t, v in (("Hilera", i["row"]), ("Plantas", str(i["plants"])),
                         ("Desde la cabecera", f"{T.fmt_m(i['from'])} – {T.fmt_m(i['to'])} m")):
                col = MDBoxLayout(orientation="vertical", adaptive_height=True)
                col.add_widget(lbl(t, 11, False, theme.MUTED))
                col.add_widget(lbl(v, 14.5, True, GREEN))
                grid.add_widget(col)
            pc.add_widget(grid)
            if i["polines"]:
                pc.add_widget(lbl(f"Largo: {i['polines']}", 12.5, False, theme.MUTED))
            pc.add_widget(lbl(f"Todo el {i['term']} {i['code']}: [b]{i['total_plants']}[/b] plantas en [b]{i['total_plots']}[/b] "
                              f"parcelas ({i['reps']} repeticiones) · hileras "
                              + ", ".join(r.replace("Hilera ", "") for r in i["rows"]), 12.5, False, theme.INK))
            box.add_widget(pc)
        elif sh:
            pc = card()
            pc.add_widget(lbl(f"[b]{KIND.get(sh['kind'], ('', sh['kind']))[1]}[/b] · {sh['row_name']}", 15, False, GREEN))
            pc.add_widget(lbl(f"Desde la cabecera: {T.fmt_m(sh['a'])} – {T.fmt_m(sh['b'])} m", 13, False, theme.MUTED))
            box.add_widget(pc)
        else:
            box.add_widget(lbl("  Toque una parcela para ver sus datos.", 12.5, False, theme.MUTED))
        tot = T.totals(d)
        tk = card()
        tk.add_widget(section(T.term(d, True)))
        for t in d["treatments"]:
            if t["code"] in tot:
                tk.add_widget(lbl(f"{ic('square-rounded', t['color'], 14)} [b]{t['code']}[/b]  {t['name']}   "
                                  f"[color=#6E7E75]{tot[t['code']]['plants']} plantas[/color]", 13))
        box.add_widget(tk)
        box.add_widget(buttons([("Ajustar ubicación" if d.get("geo") else "Ubicar en el mapa", lambda: self.start_place(d), "d"),
                                ("Abrir plano", lambda: self.open_plan(d["uid"]), "g")], 44))
        box.add_widget(buttons([("Ver todos los ensayos", self.show_all, "g")], 40))

    def _trial_row(self, d, other=False):
        col = d["treatments"][0]["color"] if d["treatments"] else "#2E7D5B"
        row = PlRow(title=d["name"], subtitle=(d.get("place") or "sin predio") if other else
                    ("en el mapa" if d.get("geo") else "sin ubicar · toque para ubicar"),
                    value="Ubicar" if other or not d.get("geo") else "Ver ›", swatch=swatch(col))
        row.bind(on_release=lambda *_: self.start_place(d) if other or not d.get("geo") else self.on_pick(d["uid"], None))
        return row

    def open_plan(self, uid):
        from ui.design_ui import open_editor
        open_editor(uid, tab="plano")

    # ---------------------------------------------------------------- ubicar
    def start_place(self, d):
        d = _store().get(d["uid"]) or d
        geo = d.get("geo")
        if not geo:
            w = T.where(d)
            sid = f"E{w[0]}-S{w[1]}"
            x, y = self.map._labels.get(sid) or self.map.to_map(self.map.center_x, self.map.center_y)
            lat, lon = to_latlon(self.p["plan"], x, y)
            geo = T.default_geo(d, lat, lon)
        self.placing = {"d": d, "geo": dict(geo)}
        self.map.chosen = d["uid"]
        self.map.picked = []
        self.load_trials()
        b = self.map.bounds_of(d["uid"])
        if b:
            self.map.focus_box(*b, fill=.75)
        self.place_ui()

    def _center(self):
        d, geo = self.placing["d"], self.placing["geo"]
        u0, v0, u1, v1 = T.extent(d)
        return T.to_latlon(geo, (u0 + u1) / 2, (v0 + v1) / 2)

    def _recenter(self, lat, lon, bearing=None):
        p = self.placing
        g = T.default_geo(p["d"], lat, lon)
        g["bearing"] = p["geo"]["bearing"] if bearing is None else bearing % 360
        g["side"] = p["geo"]["side"]
        # default_geo centra con su propio rumbo: se vuelve a centrar con el elegido
        u0, v0, u1, v1 = T.extent(p["d"])
        e, n = T.offset(g, (u0 + u1) / 2, (v0 + v1) / 2)
        g["lat"] = lat - n / T.M_LAT
        g["lon"] = lon - e / (T.M_LAT * math.cos(math.radians(lat)))
        p["geo"] = g
        self.load_trials()
        self.place_ui()

    def rotate(self, deg):
        lat, lon = self._center()
        self._recenter(lat, lon, self.placing["geo"]["bearing"] + deg)

    def nudge(self, de, dn):
        g = self.placing["geo"]
        g["lat"] += dn / T.M_LAT
        g["lon"] += de / (T.M_LAT * math.cos(math.radians(g["lat"])))
        self.load_trials()

    def bring_here(self):
        x, y = self.map.to_map(self.map.center_x, self.map.center_y)
        self._recenter(*to_latlon(self.p["plan"], x, y))

    def flip_side(self):
        self.placing["geo"]["side"] = -self.placing["geo"].get("side", 1)
        lat, lon = self._center()
        self._recenter(lat, lon)

    def place_ui(self):
        box = self.panel
        box.clear_widgets()
        p = self.placing
        k = card()
        k.add_widget(lbl(f"Ubicar «{p['d']['name']}»", 17, True, GREEN))
        k.add_widget(lbl("Mueva el mapa hasta que el centro de la pantalla quede sobre el ensayo y toque «Traer al "
                         "centro»; después gírelo y ajústelo hasta que calce con las hileras.", 12, False, theme.MUTED))
        k.add_widget(buttons([("Traer al centro", self.bring_here, "d")], 40))
        k.add_widget(section(f"Girar · {round(p['geo']['bearing'])}°"))
        k.add_widget(pills_row([("-15°", lambda: self.rotate(-15), False, 62, GREEN), ("-5°", lambda: self.rotate(-5), False, 56, GREEN),
                                ("-1°", lambda: self.rotate(-1), False, 54, GREEN), ("+1°", lambda: self.rotate(1), False, 54, GREEN),
                                ("+5°", lambda: self.rotate(5), False, 56, GREEN), ("+15°", lambda: self.rotate(15), False, 62, GREEN)], 36))
        k.add_widget(section("Mover 1 m"))
        k.add_widget(pills_row([("Norte", lambda: self.nudge(0, 1), False, 72, GREEN), ("Sur", lambda: self.nudge(0, -1), False, 60, GREEN),
                                ("Oeste", lambda: self.nudge(-1, 0), False, 72, GREEN), ("Este", lambda: self.nudge(1, 0), False, 64, GREEN)], 36))
        f_gap = field("Metros entre hileras", T.fmt_m(p["d"].get("row_gap", T.ROW_GAP)))

        def gap(*_):
            v = _num(f_gap.text)
            if v and v > 0 and v != p["d"].get("row_gap"):
                p["d"]["row_gap"] = v
                self.load_trials()
        f_gap.bind(focus=lambda w, f: None if f else gap())
        k.add_widget(f_gap)
        k.add_widget(buttons([("Hileras al otro lado", self.flip_side, "g")], 40))
        k.add_widget(buttons([("Cancelar", self.cancel_place, "g"), ("Guardar ubicación", self.save_place, "p")], 46))
        box.add_widget(k)

    def cancel_place(self):
        self.placing = None
        self.load_trials()
        self.info(self.map.chosen or None)

    def save_place(self):
        from ui.design_ui import sync_now
        p = self.placing
        d = _store().get(p["d"]["uid"]) or p["d"]
        d["geo"] = dict(p["geo"])
        d["row_gap"] = p["d"].get("row_gap", T.ROW_GAP)
        _store().save(T.normalize(d))
        self.placing = None
        app().toast("Ubicación guardada")
        sync_now()
        self.load_trials()
        self.on_pick(d["uid"], None)


def harvest_text(d) -> str:
    try:
        import cosecha as K
        from ui.cosecha_ui import store
        s = next((x for x in store().all() if x.get("design") == d["uid"] or _norm(x["name"]) == _norm(d["name"])), None)
    except Exception:  # noqa: BLE001
        return ""
    if not s:
        return ""
    return K.status(s)["text"]


def open_map():
    _screen(TrialMapScreen, "mapa_ensayos")
    app().go("mapa_ensayos")
