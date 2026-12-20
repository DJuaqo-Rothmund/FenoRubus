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

import field_link as F
import trial_design as T
from ui import theme
from ui.plantas_ui import (PlRow, PlScreen, app, buttons, card, field, ic, lbl, pill, pills_row, section, swatch,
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
    if (d.get("field") or {}).get("predio") == p["code"]:
        return True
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
def _fill_poly(pts):
    """Relleno de un polígono (cóncavo también) con el teselador de Kivy."""
    from kivy.graphics.tesselator import Tesselator, WINDING_ODD, TYPE_POLYGONS
    tess = Tesselator()
    tess.add_contour([v for p in pts for v in p])
    if not tess.tesselate(WINDING_ODD, TYPE_POLYGONS):
        return
    for vertices, indices in tess.meshes:
        Mesh(vertices=vertices, indices=indices, mode="triangle_fan")


class TrialMap(SectorMap):
    """El satélite (modo limpio) con los ensayos encima. trials: [(diseño, geo)]."""
    trials = ListProperty()
    picked = ListProperty([])          # [uid, hilera, tramo, código]
    chosen = StringProperty("")        # ensayo elegido
    pins = DictProperty()              # uid -> (x, y) en metros del plano (sin ubicar)
    rows_by_key = DictProperty()       # hileras reales del predio (Plantas): ubicar por hileras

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
        secs = {x["id"]: x for x in self.plan.get("sectors", [])}
        for d, geo in self.trials:
            if T.is_sectors(d):                            # por sectores: el sector completo
                for i, b in enumerate(d.get("blocks") or []):
                    sec = secs.get(b["sid"])
                    if not sec or not sec.get("parts"):
                        continue
                    ring = max(sec["parts"], key=len)
                    poly = [(ring[k], ring[k + 1]) for k in range(0, len(ring) - 1, 2)]
                    sh = {"kind": "plot", "code": b["code"], "rep": b["rep"], "row": i, "item": 0, "sid": b["sid"],
                          "block": b, "row_name": b["name"]}
                    self._shapes.append((d["uid"], sh, poly, d))
                continue
            if d.get("field") and self.rows_by_key:        # sobre sus hileras reales
                fs = F.shapes(d, self.rows_by_key)
                if fs:
                    self._shapes += [(d["uid"], sh, sh["pts"], d) for sh in fs]
                    continue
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
            if len(pts) == 4:
                Mesh(vertices=[v for p in pts for v in (p[0], p[1], 0, 0)], indices=[0, 1, 2, 3], mode="triangle_fan")
            else:                                          # un sector completo: polígono cualquiera
                _fill_poly(pts)
            Color(*c("#FFFFFF" if sel else col if plot else "#8E9A82"))
            Line(points=[v for p in pts for v in p], close=True, width=dp(2.4) if sel else dp(1.3) if same else dp(.8))
            if plot:          # el código, si cabe
                if len(pts) == 4:
                    w = math.dist(pts[0], pts[1])
                    h = math.dist(pts[1], pts[2])
                else:
                    w = max(p[0] for p in pts) - min(p[0] for p in pts)
                    h = max(p[1] for p in pts) - min(p[1] for p in pts)
                tex = self._tex(f"{sh['code']}{'R%d' % (sh['rep'] + 1) if len(d['reps']) > 1 else ''}")
                if max(w, h) > tex.width + dp(4) and min(w, h) > tex.height * .9:
                    cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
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
        self.rbk = field_rows(p["code"])
        if len(self.preds) > 1:
            body.add_widget(pills_row([(x["name"], lambda i=i: self.set_predio(i), x is p, None, GREEN)
                                       for i, x in enumerate(self.preds)], 34))
        from kivy.core.window import Window
        self.map = TrialMap(p["plan"], self.on_pick, size_hint_y=None, height=max(dp(320), Window.height * .58))
        self.map.rows_by_key = self.rbk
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
        """Los diseños de este predio y los ensayos de Plantas (sobre sus hileras reales)."""
        out = []
        for d in _store().all():
            if in_predio(d, self.p):
                out.append(self._auto_place(d))
            elif not d.get("place") and not d.get("geo") and not d.get("field"):
                d2 = self._auto_place(d)           # sin predio anotado: si sus hileras están aquí
                if d2.get("field"):
                    out.append(d2)
        self.extra = {}
        try:
            from ui.plantas_ui import db as plant_db
            pdb = plant_db()
            for t in pdb.trials():
                if (t.get("predio") or "").upper() != self.p["code"].upper():
                    continue
                d = F.plant_trial_design(pdb, t, self.rbk)
                if d:
                    self.extra[d["uid"]] = d
                    out.append(d)
        except Exception as exc:  # noqa: BLE001 (sin Plantas: solo los diseños)
            print("ensayos de Plantas:", exc)
        return out

    def _auto_place(self, d):
        if T.is_sectors(d):
            return d
        """Diseño sin ubicar con sector y equipo anotados: se ubica solo sobre sus hileras reales
        (después se puede ajustar). Se intenta una vez por diseño."""
        if d.get("geo") or d.get("field") or not self.rbk or d.get("map_off"):
            return d
        o = F.auto_option(d, list(self.rbk.values()))
        if not o:
            return d
        dd = _store().get(d["uid"]) or d
        F.link(dd, o, self.p["code"], d.get("head") or "N")
        dd["field"]["auto"] = True
        _store().save(T.normalize(dd))
        from ui.design_ui import sync_now
        sync_now()
        return T.normalize(dd)

    def _design(self, uid):
        return (getattr(self, "extra", {}) or {}).get(uid) or _store().get(uid)

    def load_trials(self):
        mine = self.designs()
        trials = []
        pins = {}
        for d in mine:
            geo = (self.placing or {}).get("geo") if self.placing and self.placing["d"]["uid"] == d["uid"] else d.get("geo")
            if self.placing and self.placing["d"]["uid"] == d["uid"]:
                d = dict(self.placing["d"], field=None)       # a mano: manda la ubicación nueva
            trials.append((d, geo))
            if not geo and not d.get("field") and not T.is_sectors(d):
                w = T.where(d)
                sid = f"E{w[0]}-S{w[1]}"
                if sid in self.map._labels:
                    pins[d["uid"]] = self.map._labels[sid]
        if self.placing and not any(d["uid"] == self.placing["d"]["uid"] for d, _g in trials):
            trials.append((self.placing["d"], self.placing["geo"]))
        self.map.pins = pins
        self.map.trials = trials

    def show_all(self, animate=True):
        boxes = [self.map.bounds_of(d["uid"]) for d, _g in self.map.trials]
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
        d = self._design(uid)
        if not d:
            return
        k = card()
        k.add_widget(lbl(d["name"], 19, True, GREEN))
        k.add_widget(lbl(" · ".join(x for x in (d.get("place"), d.get("sector") and f"sector {d['sector']}",
                                                 d.get("riego") and f"equipo {d['riego']}", (f"{len(d['blocks'])} sectores completos" if T.is_sectors(d) else f"{len(d['rows'])} hileras")) if x),
                         12.5, False, theme.MUTED))
        hv = harvest_text(d)
        if hv:
            k.add_widget(lbl(f"{ic('tractor', '#B9770E', 14)} Cosecha: {hv}", 13, True, "#7A5A12"))
        box.add_widget(k)
        if sh and sh.get("block"):                        # un sector completo del ensayo
            b = sh["block"]
            t = T.treatment(d, b["code"]) or {"color": "#888888", "name": ""}
            rn = d["reps"][b["rep"]]["name"] if b["rep"] < len(d["reps"]) else f"Rep. {b['rep'] + 1}"
            pc = card()
            pc.add_widget(lbl(f"{ic('square-rounded', t['color'], 18)} [b]{b['code']}[/b]  {t.get('name', '')}   ·   {rn}", 16, False, GREEN))
            pc.add_widget(lbl(f"{b['name']} completo · {str(round(b['ha'], 2)).replace('.', ',')} ha · ~{b['plants']} plantas "
                              f"({int(d['density'])} por ha)", 13, False, theme.INK))
            same = [x for x in d["blocks"] if x["code"] == b["code"]]
            pc.add_widget(lbl(f"Todo {b['code']}: {len(same)} sector(es) · "
                              f"{str(round(sum(x['ha'] for x in same), 2)).replace('.', ',')} ha", 12.5, False, theme.MUTED))
            box.add_widget(pc)
        elif sh and sh["kind"] == "plot":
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
            pl = self.plants_card(d, sh)
            if pl:
                box.add_widget(pl)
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
        if d.get("source") == "plantas":
            box.add_widget(buttons([("Abrir en Plantas", lambda: self.open_plantas(d), "d")], 44))
        elif T.is_sectors(d):
            box.add_widget(lbl("Ensayo por sectores completos: se marca en el diseño, tocando cada sector.", 12, False, theme.MUTED))
            box.add_widget(buttons([("Abrir el diseño", lambda: self.open_plan(d["uid"]), "d")], 44))
        else:
            opts = F.segment_options(d, list(self.rbk.values())) if self.rbk else []
            if opts:
                box.add_widget(buttons([("Ubicar por hileras" if not d.get("field") else "Cambiar hileras",
                                         lambda: self.field_dialog(d), "d")], 44))
            box.add_widget(buttons([("Elegir sus hileras reales…", lambda: self.pick_rows_dialog(d),
                                     "g" if opts else "d")], 44))
            if d.get("field"):
                f = d["field"]
                aj = card()
                aj.add_widget(section("Ajustar sobre las hileras"))
                aj.add_widget(lbl(("Se ubicó solo por su sector y equipo. " if f.get("auto") else "")
                                  + f"Corrido {T.fmt_m(float(f.get('shift') or 0))} m hacia el pie. "
                                  "Si no calza, córralo a lo largo o ponga cada hilera donde corresponde.",
                                  12, False, theme.MUTED))
                aj.add_widget(pills_row([(t, lambda m=m: self.shift_field(d, m), False, None, GREEN)
                                         for t, m in (("‹ 5 m", -5), ("‹ 1 m", -1), ("1 m ›", 1), ("5 m ›", 5))], 36))
                aj.add_widget(buttons([("Separar hileras (hilera por hilera)…", lambda: self.rows_dialog(d), "g")], 40))
                aj.add_widget(lbl(f"Tamaño de todo el ensayo: [b]{round(float(f.get('size') or 1) * 100)} %[/b] "
                                  "(cada hilera se ajusta en «Separar hileras»)", 12, False, theme.MUTED))
                aj.add_widget(pills_row([(t, lambda k=k: self.size_field(d, k), False, None, GREEN)
                                         for t, k in (("− 5 %", .95), ("− 1 %", .99), ("+ 1 %", 1.01),
                                                      ("+ 5 %", 1.05), ("100 %", 1))], 36))
                box.add_widget(aj)
            box.add_widget(buttons([("Ajustar a mano" if (d.get("geo") or d.get("field")) else "Ubicar a mano",
                                     lambda: self.start_place(d), "g"),
                                    ("Abrir plano", lambda: self.open_plan(d["uid"]), "g")], 44))
            box.add_widget(buttons([("Reposicionar por sector y equipo", lambda: self.reposition(d), "g"),
                                    ("Quitar del mapa", lambda: self.remove_from_map(d), "g")], 42))
            from ui.design_ui import open_gps_track
            box.add_widget(buttons([("Seguimiento GPS (marcar en terreno)", lambda: open_gps_track(d["uid"]), "d")], 42))
        box.add_widget(buttons([("Ver todos los ensayos", self.show_all, "g")], 40))

    def _trial_row(self, d, other=False):
        col = d["treatments"][0]["color"] if d["treatments"] else "#2E7D5B"
        placed = bool(d.get("geo") or d.get("field"))
        sub = ((d.get("place") or "sin predio") if other else
               "ensayo de Plantas · sobre sus hileras" if d.get("source") == "plantas" else
               "sobre sus hileras reales" if d.get("field") else "en el mapa" if placed else "sin ubicar · toque para ubicar")
        row = PlRow(title=d["name"], subtitle=sub, value="Ubicar" if other or not placed else "Ver ›", swatch=swatch(col))
        row.bind(on_release=lambda *_: self.locate(d) if other or not placed else self.on_pick(d["uid"], None))
        return row

    def locate(self, d):
        """Sin ubicar: por sus hileras si existen en el predio; si no, a mano."""
        if self.rbk and F.segment_options(d, list(self.rbk.values())):
            self.field_dialog(d)
        else:
            self.start_place(d)

    # ---------------------------------------------------------------- hileras reales
    def field_dialog(self, d):
        """Elegir en qué hileras reales va el ensayo (sector · equipo · tramo) y su cabecera."""
        from ui.common import form_dialog
        opts = F.segment_options(d, list(self.rbk.values()))
        cur = (d.get("field") or {}).get("keys")
        st = {"opt": next((o for o in opts if o["keys"] == cur), opts[0] if opts else None),
              "head": (d.get("field") or {}).get("head") or d.get("head") or "N"}
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))
        nums = ", ".join(str(F.row_number(r["name"])) for r in d["rows"])

        def draw():
            box.clear_widgets()
            box.add_widget(lbl(f"Hileras {nums}: están en estos lugares del predio. Elija el del ensayo.", 12.5,
                               False, theme.MUTED))
            for o in opts:
                box.add_widget(pills_row([(o["label"], lambda o=o: (st.update(opt=o), draw()), st["opt"] is o, None, GREEN)], 36))
            box.add_widget(section("La cabecera (donde parte el ensayo) queda al"))
            box.add_widget(pills_row([(n, lambda h=h: (st.update(head=h), draw()), st["head"] == h, 80, GREEN)
                                      for h, n in (("N", "Norte"), ("S", "Sur"), ("E", "Este"), ("O", "Oeste"))], 36))
        draw()

        def ok(_):
            if not st["opt"]:
                return False
            dd = _store().get(d["uid"]) or d
            dd.pop("map_off", None)
            F.link(dd, st["opt"], self.p["code"], st["head"])
            _store().save(T.normalize(dd))
            from ui.design_ui import sync_now
            sync_now()
            app().toast("Ensayo ubicado sobre sus hileras")
            self.load_trials()
            self.on_pick(dd["uid"], None)
        form_dialog("Ubicar por hileras", box, ok, ok_text="UBICAR")

    def reposition(self, d):
        """Vuelve a ubicarlo solo, según su sector y equipo (y los de cada hilera), sin los ajustes."""
        dd = _store().get(d["uid"]) or d
        o = F.auto_option(dd, list(self.rbk.values())) if self.rbk else None
        if not o:
            app().toast("Anote su sector y equipo de riego (en el diseño) para ubicarlo solo")
            return
        dd.pop("geo", None)
        dd.pop("map_off", None)
        dd["field"] = None
        F.link(dd, o, self.p["code"], dd.get("head") or "N")
        dd["field"]["auto"] = True
        _store().save(T.normalize(dd))
        from ui.design_ui import sync_now
        sync_now()
        app().toast("Ubicado de nuevo según su sector y equipo")
        self.load_trials()
        self.on_pick(dd["uid"], None)

    def remove_from_map(self, d):
        """Lo saca del mapa (queda sin ubicar y no se vuelve a ubicar solo)."""
        from ui.common import confirm

        def go():
            dd = _store().get(d["uid"]) or d
            dd.pop("geo", None)
            dd["field"] = None
            dd["map_off"] = True
            _store().save(T.normalize(dd))
            from ui.design_ui import sync_now
            sync_now()
            self.map.chosen = ""
            self.load_trials()
            self.show_all()
            app().toast("Ensayo quitado del mapa")
        confirm("Quitar del mapa", f"«{d['name']}» queda sin ubicar (el diseño no se borra). Puede volver a "
                "ubicarlo cuando quiera.", [("Quitar", go)])

    def shift_field(self, d, m):
        dd = _store().get(d["uid"]) or d
        f = dd.get("field") or {}
        f["shift"] = round(float(f.get("shift") or 0) + m, 2)
        f.pop("auto", None)
        _store().save(T.normalize(dd))
        from ui.design_ui import sync_now
        sync_now()
        self.load_trials()
        self.info(dd["uid"])

    def pick_rows_dialog(self, d):
        """La hilera real de cada hilera del diseño, a mano (sirve aunque se llamen «Hilera 1…4»).
        Al elegir una, las siguientes se llenan con las correlativas del mismo sector, equipo y tramo."""
        from ui.common import form_dialog
        from kivy.uix.scrollview import ScrollView
        dd = _store().get(d["uid"]) or d
        f = dd.get("field") or {}
        allr = [r for r in self.rbk.values() if not r.get("hidden")]
        st = {"keys": [(f.get("keys") or [None] * len(dd["rows"]))[i] if i < len(f.get("keys") or []) else None
                       for i in range(len(dd["rows"]))],
              "head": f.get("head") or dd.get("head") or "N", "manual": set()}
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(4))

        def label(k):
            r = self.rbk.get(k) if k else None
            if not r:
                return "sin elegir"
            return f"{r.get('n')}{(' ' + r['ns']) if r.get('ns') else ''} · S{r.get('s')} E{r.get('e')} · {round(float(r.get('L') or 0))} m"

        def draw():
            box.clear_widgets()
            box.add_widget(lbl("Elija la hilera real de cada hilera del diseño. Al elegir una, las siguientes se "
                               "llenan con las correlativas; cámbielas si alguna está en otra parte.", 12, False, theme.MUTED))
            for i, row in enumerate(dd["rows"]):
                line = MDBoxLayout(size_hint_y=None, height=dp(36), spacing=dp(4))
                line.add_widget(lbl(f"[b]{row['name']}[/b] {ic('arrow-right', '#5B6B60', 12)} {label(st['keys'][i])}", 12))
                line.add_widget(pill("Elegir", lambda i=i: choose(i), False, 66, GREEN, 32, 12))
                box.add_widget(line)
            box.add_widget(lbl("[b]La cabecera queda al[/b]", 12, False, GREEN))
            box.add_widget(pills_row([(n, lambda h=h: head(h), st["head"] == h, 70, GREEN)
                                      for h, n in (("N", "Norte"), ("S", "Sur"), ("E", "Este"), ("O", "Oeste"))], 32))

        def head(h):
            st["head"] = h
            draw()

        def choose(i):
            from ui.common import form_dialog as fd
            fld = field("Número de la hilera real", "", "int")
            b2 = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(4))
            b2.add_widget(fld)
            res = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(4))
            b2.add_widget(res)
            dlg = {}

            def find(*_):
                res.clear_widgets()
                try:
                    n = int(fld.text)
                except ValueError:
                    return
                hits = [r for r in allr if r["n"] == n][:8]
                if not hits:
                    res.add_widget(lbl(f"No hay una hilera {n} en este predio.", 12, False, theme.MUTED))
                for r in hits:
                    res.add_widget(pills_row([(label(r["key"]), lambda k=r["key"]: pick(k), False, None, GREEN)], 34))

            def pick(k):
                r0 = self.rbk[k]
                st["keys"][i] = k
                st["manual"].add(i)
                prev = self.rbk.get(st["keys"][i - 1]) if i > 0 and st["keys"][i - 1] else None
                step = 1 if prev is None or r0["n"] >= prev["n"] else -1
                n2 = r0["n"] + step
                for j in range(i + 1, len(st["keys"])):
                    if j in st["manual"]:
                        break
                    nx = next((r for r in allr if r["n"] == n2 and r.get("s") == r0.get("s") and r.get("e") == r0.get("e")
                               and (r.get("ns") or "") == (r0.get("ns") or "")), None)
                    if nx is None:
                        break
                    st["keys"][j] = nx["key"]
                    n2 += step
                draw()
                if dlg.get("d"):
                    dlg["d"].dismiss()
            fld.bind(text=find)
            dlg["d"] = fd(f"{dd['rows'][i]['name']}: ¿qué hilera real es?", b2, lambda _: True, ok_text="CERRAR")

        draw()
        sv = ScrollView(size_hint_y=None, do_scroll_x=False)
        sv.add_widget(box)
        from kivy.core.window import Window
        box.bind(height=lambda *_: setattr(sv, "height", min(box.height, Window.height * .6)))
        sv.height = min(box.height or dp(300), Window.height * .6)

        def ok(_):
            missing = [dd["rows"][i]["name"] for i, k in enumerate(st["keys"]) if not k]
            if missing:
                app().toast("Falta elegir la hilera real de: " + ", ".join(missing))
                return False
            cur = _store().get(d["uid"]) or dd
            old = cur.get("field") or {}
            same = old.get("keys") == st["keys"]
            nf = {"predio": self.p["code"], "keys": list(st["keys"]), "head": st["head"],
                  "shift": float(old.get("shift") or 0) if same else 0,
                  "shifts": dict(old.get("shifts") or {}) if same else {}}
            if old.get("size"):
                nf["size"] = old["size"]
            if same and old.get("sizes"):
                nf["sizes"] = old["sizes"]
            cur["field"] = nf
            cur.pop("geo", None)
            cur.pop("map_off", None)
            if not cur.get("head"):
                cur["head"] = st["head"]
            _store().save(T.normalize(cur))
            from ui.design_ui import sync_now
            sync_now()
            self.load_trials()
            self.info(cur["uid"])
        form_dialog(f"«{dd['name']}» · sus hileras reales", sv, ok)

    def size_field(self, d, k):
        """Tamaño a mano de todo el ensayo sobre sus hileras (1 = vuelve al 100 %)."""
        dd = _store().get(d["uid"]) or d
        f = dd.get("field") or {}
        f["size"] = 1 if k == 1 else round(float(f.get("size") or 1) * k, 3)
        if f["size"] == 1:
            f.pop("size")
        f.pop("auto", None)
        _store().save(T.normalize(dd))
        from ui.design_ui import sync_now
        sync_now()
        self.load_trials()
        self.info(dd["uid"])

    def rows_dialog(self, d):
        """Cada hilera del diseño: sobre qué hilera real va (para separar las que están en otro
        lugar) y cuánto se corre a lo largo."""
        from ui.common import form_dialog
        from kivy.uix.scrollview import ScrollView
        dd = _store().get(d["uid"]) or d
        f = dd["field"]
        allr = list(self.rbk.values())
        st = {"keys": list(f["keys"]), "shifts": dict(f.get("shifts") or {}), "sizes": dict(f.get("sizes") or {})}
        lens = {}
        try:
            for sh in T.footprint(dd):
                lens[sh["row"]] = max(lens.get(sh["row"], 0), sh["u1"])
        except Exception:  # noqa: BLE001 - sin largo no se ofrece «Al largo real»
            pass

        def pct(i):
            return round(float(f.get("size") or 1) * float(st["sizes"].get(str(i), 1)) * 100)

        def fit(i):
            r, ln = self.rbk.get(st["keys"][i]) or {}, lens.get(i, 0)
            L = float(r.get("L") or 0)
            if ln > 0 and L > 0:
                st["sizes"][str(i)] = round(L / (ln * min(1.0, L / ln) * float(f.get("size") or 1)), 3)
            draw()

        def zoom(i, k):
            st["sizes"][str(i)] = round(float(st["sizes"].get(str(i), 1)) * k, 3)
            draw()
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(4))

        def label(k):
            r = self.rbk.get(k) or {}
            return f"{r.get('n', '?')}{(' ' + r['ns']) if r.get('ns') else ''} · S{r.get('s', '?')} E{r.get('e', '?')}"

        def draw():
            box.clear_widgets()
            box.add_widget(lbl("Toque «Otra» para poner esa hilera del diseño sobre otra hilera real; "
                               "‹ › la corren 1 m a lo largo; − + cambian su tamaño y «Al largo real» "
                               "hace que ocupe toda su hilera.", 12, False, theme.MUTED))
            for i, row in enumerate(dd["rows"]):
                line = MDBoxLayout(size_hint_y=None, height=dp(36), spacing=dp(4))
                mv = float(st["shifts"].get(str(i), 0))
                line.add_widget(lbl(f"[b]{row['name'].replace('Hilera ', 'H')}[/b] {ic('arrow-right', '#5B6B60', 12)} {label(st['keys'][i])}"
                                    + (f"  ({'+' if mv > 0 else ''}{T.fmt_m(mv)} m)" if mv else ""), 12))
                line.add_widget(pill("‹", lambda i=i: move(i, -1), False, 34, GREEN, 32))
                line.add_widget(pill("›", lambda i=i: move(i, 1), False, 34, GREEN, 32))
                line.add_widget(pill("Otra", lambda i=i: other(i), False, 58, GREEN, 32, 12))
                box.add_widget(line)
                l2 = MDBoxLayout(size_hint_y=None, height=dp(34), spacing=dp(4), padding=(dp(22), 0, 0, 0))
                l2.add_widget(lbl(f"Tamaño [b]{pct(i)} %[/b]", 12, False, theme.MUTED))
                l2.add_widget(pill("−", lambda i=i: zoom(i, .95), False, 34, GREEN, 30))
                l2.add_widget(pill("+", lambda i=i: zoom(i, 1.05), False, 34, GREEN, 30))
                l2.add_widget(pill("Al largo real", lambda i=i: fit(i), False, 104, GREEN, 30, 12))
                box.add_widget(l2)

        def move(i, m):
            st["shifts"][str(i)] = round(float(st["shifts"].get(str(i), 0)) + m, 2)
            draw()

        def other(i):
            from ui.common import form_dialog as fd
            n0 = (self.rbk.get(st["keys"][i]) or {}).get("n")
            fld = field("Número de la hilera real", n0 or "", "int")
            b2 = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(4))
            b2.add_widget(fld)
            res = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(4))
            b2.add_widget(res)

            def find(*_):
                res.clear_widgets()
                try:
                    n = int(fld.text)
                except ValueError:
                    return
                for r in [r for r in allr if r["n"] == n][:8]:
                    res.add_widget(pills_row([(label(r["key"]) + f" · {round(float(r.get('L') or 0))} m",
                                               lambda k=r["key"]: pick(k), r["key"] == st["keys"][i], None, GREEN)], 34))
            fld.bind(text=find)
            find()
            dlg = {}

            def pick(k):
                st["keys"][i] = k
                draw()
                if dlg.get("d"):
                    dlg["d"].dismiss()
            dlg["d"] = fd(f"{dd['rows'][i]['name']}: ¿sobre qué hilera real?", b2, lambda _: True, ok_text="CERRAR")
        draw()
        sv = ScrollView(size_hint_y=None, do_scroll_x=False)
        sv.add_widget(box)
        from kivy.core.window import Window
        box.bind(height=lambda *_: setattr(sv, "height", min(box.height, Window.height * .6)))
        sv.height = min(box.height or dp(300), Window.height * .6)

        def ok(_):
            cur = _store().get(d["uid"]) or dd
            cur["field"]["keys"] = st["keys"]
            cur["field"]["shifts"] = {k: v for k, v in st["shifts"].items() if v}
            cur["field"]["sizes"] = {k: v for k, v in st["sizes"].items() if v and v != 1}
            cur["field"].pop("auto", None)
            _store().save(T.normalize(cur))
            from ui.design_ui import sync_now
            sync_now()
            self.load_trials()
            self.info(cur["uid"])
        form_dialog("Separar hileras", sv, ok)

    # ---------------------------------------------------------------- Plantas
    def plants_card(self, d, sh):
        """Lo que Plantas sabe de las plantas de esta parcela (eventos y mediciones)."""
        key = sh.get("field_key")
        if not key or not self.rbk:
            return None
        try:
            from ui.plantas_ui import db as plant_db
            lo, hi = F.from_south(d, self.rbk, sh["row"], sh.get("group_a", sh["a"]), sh.get("group_b", sh["b"]))
            data = F.plants_data(plant_db(), key, lo, hi)
        except Exception as exc:  # noqa: BLE001
            print("datos de Plantas:", exc)
            return None
        k = card()
        k.add_widget(section("En Plantas"))
        if not data:
            k.add_widget(lbl("Esta hilera no tiene plantas registradas en el módulo Plantas.", 12.5, False, theme.MUTED))
            return k
        k.add_widget(lbl(f"[b]{data['plants']}[/b] plantas · {data['alive']} vivas"
                         + (f" · {data['dead']} muertas" if data["dead"] else "")
                         + (f" · {data['fails']} fallas" if data["fails"] else ""), 13.5))
        import plantas as P
        if data["events"]:
            for e in data["events"][:6]:
                k.add_widget(lbl(f"{ic('alert-circle-outline', '#8E24AA', 13)} [b]{e['name'] or P.KIND_NAME.get(e['kind'], e['kind'])}[/b]"
                                 f" · {e['plants']} planta{'s' if e['plants'] != 1 else ''} · último {e['last'][8:10]}/{e['last'][5:7]}", 13))
        else:
            k.add_widget(lbl("Sin enfermedades, plagas ni daños anotados.", 12.5, False, theme.MUTED))
        if data["avg"]:
            names = dict(F.MEASURES)
            k.add_widget(lbl("Promedio (última medición): " + " · ".join(f"{names[x]} {T.fmt_m(v)}" for x, v in data["avg"].items()),
                             12.5, False, theme.INK))
        ids = data["ids"]
        if ids:
            def go():
                from ui import plantas_ui
                plantas_ui.open_plant(ids[0])
            k.add_widget(buttons([("Ver sus plantas en Plantas", go, "g")], 40))
        return k

    def open_plantas(self, d):
        from ui import plantas_ui
        plantas_ui.open_trial(d["plant_trial"])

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
        d.pop("field", None)                    # a mano: ya no sigue las hileras reales
        d.pop("map_off", None)
        d["row_gap"] = p["d"].get("row_gap", T.ROW_GAP)
        _store().save(T.normalize(d))
        self.placing = None
        app().toast("Ubicación guardada")
        sync_now()
        self.load_trials()
        self.on_pick(d["uid"], None)


def field_rows(code: str) -> dict:
    """Hileras reales del predio (con lo corregido en Plantas), por clave."""
    try:
        from ui.plantas_ui import db as plant_db
        rows = plant_db().field_rows(code)
    except Exception:  # noqa: BLE001
        import plantas as P
        f = P.load_field(code)
        rows = f["rows"] if f else []
    return {r["key"]: r for r in rows if not r.get("hidden")}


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
