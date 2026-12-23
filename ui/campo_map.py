"""El mapa del diseño «Campo»: el predio dibujado (o el satélite) con zoom continuo desde el
predio entero hasta las plantas de una parcela, los ensayos sobre sus hileras y mi posición."""
from __future__ import annotations

import math
import time

import numpy as np
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Mesh, Rectangle, RoundedRectangle
from kivy.metrics import dp

import campo as C
import trial_design as T
from ui.campo_kit import LIGHT, app
from ui.theme import c
from ui.trial_map_ui import TrialMap, _fill_poly, to_plan

MAX_DP_M = 30.0           # lo más cerca: 30 dp por metro


class CampoMap(TrialMap):
    def __init__(self, plan, on_tap, on_view, **kw):
        self.sk = LIGHT
        self.on_tap_m, self.on_view = on_tap, on_view
        self.sheet_h = 0.0           # lo que tapa la ficha de abajo
        self.me = None               # (x, y, precisión m) en metros del plano
        self.goal = None             # parcela a la que se va: (x, y)
        self.spot = None             # punto tocado fuera de un ensayo
        self.sel = None              # (uid, clave de la parcela)
        self.sid = ""                # sector elegido
        self.color_of = None         # (uid, tramo) -> color
        self.label_of = None
        self.names = {}
        self._rows = None
        self.flying = False
        super().__init__(plan, on_pick=lambda *_: None, **kw)
        self.satellite = False
        self._info = {s["id"]: s for s in plan["sectors"]}

    # ------------------------------------------------------------ escala y centro
    def scale(self) -> float:
        """dp por metro."""
        return self._base() * self.zoom / dp(1)

    def level(self) -> int:
        return C.level_of(self.scale())

    def _max_zoom(self) -> float:
        return MAX_DP_M * dp(1) / self._base()

    def focal(self) -> tuple[float, float]:
        """El centro de lo que se ve, entre la barra de arriba y la ficha (coordenadas locales)."""
        return self.width / 2, self.sheet_h + (self.height - self.sheet_h - dp(64)) / 2

    def center_m(self) -> tuple[float, float]:
        fx, fy = self.focal()
        return self.to_map(self.x + fx, self.y + fy)

    def _clamp_pan(self):
        mw, mh = self._dims()
        s = self._base() * self.zoom
        off = self.focal()[1] - self.height / 2
        self._pan[0] = max(-mw * s / 2, min(mw * s / 2, self._pan[0]))
        self._pan[1] = max(off - mh * s / 2, min(off + mh * s / 2, self._pan[1]))

    def _pan_for(self, x, y, zoom):
        mw, mh = self._dims()
        s = self._base() * zoom
        return [(mw / 2 - x) * s, self.focal()[1] - self.height / 2 + (mh / 2 - y) * s]

    def fly(self, x, y, dp_m, then=None, animate=True):
        """Vuela al punto (metros del plano) a esa escala."""
        if self.width < dp(50):
            Clock.schedule_once(lambda *_: self.fly(x, y, dp_m, then, False), 0)
            return
        z1 = max(1.0, min(self._max_zoom(), dp_m * dp(1) / self._base()))
        ev = getattr(self, "_focus_ev", None)
        if ev is not None:
            ev.cancel()
        z0, (x0, y0) = self.zoom, self.center_m()

        def end():
            self.flying = False
            self._redraw()
            if then:
                then()
            self.on_view()
        if not animate:
            self.zoom, self._pan = z1, self._pan_for(x, y, z1)
            end()
            return
        self.flying = True
        far = math.hypot(x - x0, y - y0) * min(z0, z1) * self._base() / max(1, self.width)
        dur = min(1.0, .28 + .12 * abs(math.log(z1 / z0)) + .12 * far)
        st = time.monotonic()

        def step(_dt):
            u = min(1.0, (time.monotonic() - st) / dur)
            e = 4 * u ** 3 if u < .5 else 1 - (-2 * u + 2) ** 3 / 2
            z = z0 * (z1 / z0) ** e
            q = e if abs(z1 / z0 - 1) < 1e-3 else (1 / z0 - 1 / z) / (1 / z0 - 1 / z1)
            self.zoom, self._pan = z, self._pan_for(x0 + (x - x0) * q, y0 + (y - y0) * q, z)
            if u >= 1:
                end()
                return False
            self._fast()
            return True
        self._focus_ev = Clock.schedule_interval(step, 1 / 60)

    def fit(self, x0, y0, x1, y1, then=None, animate=True, lo=.0, hi=MAX_DP_M):
        h = max(dp(120), self.height - self.sheet_h - dp(84))
        s = min((self.width - dp(40)) / max(1, x1 - x0), h / max(1, y1 - y0)) / dp(1)
        self.fly((x0 + x1) / 2, (y0 + y1) / 2, max(lo, min(hi, s)), then, animate)

    # ------------------------------------------------------------ toques
    def sector_at(self, sx, sy):
        self.on_tap_m(*self.to_map(sx, sy))
        return None

    def on_touch_down(self, touch):
        ev = getattr(self, "_focus_ev", None)
        if ev is not None and self.collide_point(*touch.pos):
            ev.cancel()
            self.flying = False
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        if touch.grab_current is self and touch.is_double_tap and touch.uid not in self._multi:
            start = touch.ud.get("sector_map_start", touch.pos)
            if math.hypot(touch.x - start[0], touch.y - start[1]) <= dp(12):
                touch.ungrab(self)
                self._touches.pop(touch.uid, None)
                self._zoom_at(2.4, touch.pos)
                return True
        return super().on_touch_up(touch)

    def _draw(self, *_):
        super()._draw()
        if not self.flying:
            Clock.unschedule(self._tell)
            Clock.schedule_once(self._tell, 0)

    def _tell(self, *_):
        if not self._touches and not self.flying:
            self.on_view()

    # ------------------------------------------------------------ datos
    def set_rows(self, rows: dict):
        """Las hileras reales del predio como arreglo (para dibujar miles de una vez)."""
        self.rows_by_key = rows
        self.row_list = list(rows.values())
        self._rows = np.array([(r["x0"], r["y0"], r["x1"], r["y1"]) for r in self.row_list], dtype=float).reshape(-1, 4)

    def parcels(self):
        """[(uid, clave, polígono, tramo)] de las parcelas ubicadas."""
        return [(uid, (sh["code"], sh["rep"]), poly, sh) for uid, sh, poly, _d in self._shapes if sh["kind"] == "plot"]

    def parcel_box(self, uid, key):
        """Centro de una parcela (el tramo más largo, si está cortada)."""
        ps = [poly for u, k, poly, _s in self.parcels() if u == uid and k == key]
        return C.center(max(ps, key=lambda p: math.dist(p[0], p[1]))) if ps else None

    def parcel_near(self, x, y, m):
        best, bd = None, m
        for uid, key, poly, _s in self.parcels():
            cx, cy = poly[0]
            if abs(cx - x) > 400 or abs(cy - y) > 400:
                continue
            q = C.poly_distance(poly, x, y)
            if q <= bd:
                best, bd = (uid, key), q
                if q == 0:
                    break
        return best

    def in_sector(self, x, y):
        from ui.sector_map import _point_in
        return next((sid for sid, ring, _m, _a in self._parts if _point_in(ring, x, y)), None)

    # ------------------------------------------------------------ dibujo
    def _quads(self, a, half):
        """Franjas de `half` metros a cada lado de cada segmento, en pantalla."""
        d = a[:, 2:] - a[:, :2]
        n = np.stack([-d[:, 1], d[:, 0]], 1) / np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-6)[:, None] * half
        p = np.stack([a[:, :2] + n, a[:, :2] - n, a[:, 2:] - n, a[:, 2:] + n], 1).reshape(-1, 2)
        ax, ay, s, _r, _w = self._affine()
        v = np.zeros((len(p), 4), dtype=float)
        v[:, 0], v[:, 1] = ax + p[:, 0] * s, ay + p[:, 1] * s
        i = (np.arange(len(a))[:, None] * 4 + np.array([0, 1, 2, 0, 2, 3])).reshape(-1)
        return v.reshape(-1).tolist(), i.tolist()

    def _view_box(self, m=.6):
        """Lo visible en metros, con margen (al arrastrar no quedan huecos)."""
        x0, y0 = self.to_map(self.x - self.width * m, self.y - self.height * m)
        x1, y1 = self.to_map(self.right + self.width * m, self.top + self.height * m)
        return x0, y0, x1, y1

    def _pill(self, text, x, y, bg, fg, size=12, pad=7, alpha=1):
        tex = self._tex(text, size)
        w, h = tex.width + dp(pad * 2), tex.height + dp(5)
        Color(*c(bg, alpha))
        RoundedRectangle(pos=(x - w / 2, y - h / 2), size=(w, h), radius=[dp(8)])
        Color(*c(fg))
        Rectangle(texture=tex, size=tex.size, pos=(x - tex.width / 2, y - tex.height / 2))

    def _tex(self, text, size=10, bold=True):
        key = ("_c", text, size)
        if key not in self._textures:
            from kivy.core.text import Label as CoreLabel
            from ui.campo_kit import fs, _F
            lb = CoreLabel(text=text, font_size=fs(size), font_name=_F("Manrope-Bold.ttf"))
            lb.refresh()
            self._textures[key] = lb.texture
        return self._textures[key]

    def _overlay(self, ts):
        sk, s = self.sk, self.scale()
        px = self._base() * self.zoom                      # px por metro
        lv = C.level_of(s)
        vx0, vy0, vx1, vy1 = self._view_box()
        sat = self.satellite and self._tiles is not None
        if not sat:
            m = 2
            Color(*c(sk["soil"]))
            Rectangle(pos=(-self.width * m, -self.height * m), size=(self.width * (2 * m + 1), self.height * (2 * m + 1)))
            for sid, _ring, meshes, _a in self._parts:
                Color(*c(sk["land"][(int(self._info[sid]["equipo"]) - 1) % 4]))
                for verts, idx in meshes:
                    Mesh(vertices=self._xform(list(verts)), indices=idx, mode="triangle_fan")
        for sid, ring, _m, _a in self._parts:
            on = sid == self.sid and lv == 1
            Color(*c("#FFFFFF" if on or sat else sk["path"]))
            Line(points=self._xform(list(ring), 2), close=True, width=dp(1.8 if on else .8))
        # hileras
        if s > .5 and self._rows is not None and len(self._rows):
            a = self._rows
            k = ((np.maximum(a[:, 0], a[:, 2]) > vx0) & (np.minimum(a[:, 0], a[:, 2]) < vx1)
                 & (np.maximum(a[:, 1], a[:, 3]) > vy0) & (np.minimum(a[:, 1], a[:, 3]) < vy1))
            vis = a[k]
            if len(vis):
                Color(*c("#FFFFFF" if sat else sk["row"], (min(.4, (s - .5) * .3) if sat else min(1, (s - .5) * 1.1))))
                v, i = self._quads(vis, .28 if sat else .62)
                Mesh(vertices=v, indices=i, mode="triangles")
        self._plots(lv, s, px, ts, (vx0, vy0, vx1, vy1))
        if s > 9 and self._rows is not None:
            self._plants(vis if len(vis) else self._rows[:0], (vx0, vy0, vx1, vy1), "#FFFFFF" if sat else sk["dot"])
        self._names_layer(lv, s, ts)
        if lv == 3:
            self._row_numbers(ts)
        self._me_layer(ts, px)

    def _plots(self, lv, s, px, ts, box):
        if lv == 0:
            return
        for uid, sh, poly, d in self._shapes:
            plot = sh["kind"] == "plot"
            if not plot and not (sh["kind"] == "drain" and lv >= 2):
                continue
            xs, ys = [p[0] for p in poly], [p[1] for p in poly]
            if max(xs) < box[0] or min(xs) > box[2] or max(ys) < box[1] or min(ys) > box[3]:
                continue
            key = (sh.get("code"), sh.get("rep"))
            col = self.color_of(uid, sh, d) if plot and self.color_of else "#8FB8D8"
            pts = [ts(x, y) for x, y in poly]
            on = plot and self.sel == (uid, key) and lv >= 2
            Color(*c(col))
            if len(pts) == 4:
                Mesh(vertices=[v for p in pts for v in (p[0], p[1], 0, 0)], indices=[0, 1, 2, 3], mode="triangle_fan")
            else:
                _fill_poly(pts)
            if on or lv >= 2:
                Color(*c("#FFFFFF"))
                Line(points=[v for p in pts for v in p], close=True, width=dp(2.4 if on else .7))
            if plot and lv >= 2 and not (on and lv == 3):
                h = max(p[1] for p in pts) - min(p[1] for p in pts)
                w = max(p[0] for p in pts) - min(p[0] for p in pts)
                txt = self.label_of(uid, key) if self.label_of else key[0]
                tex = self._tex(txt, 12)
                if h > tex.height * 1.6 and (w > tex.width * .62 or T.is_sectors(d)):
                    self._pill(txt, *C.center(pts), "#FFFFFF", "#16241A", 12, 5, .92)

    def _plants(self, rows, box, col):
        """Las plantas, cada 0,7 m, como rombos chicos."""
        ps = []
        for x0, y0, x1, y1 in rows:
            L = math.hypot(x1 - x0, y1 - y0) or 1
            ux, uy = (x1 - x0) / L, (y1 - y0) / L
            if abs(uy) < 1e-3:
                continue
            a, b = sorted(((box[1] - y0) / uy, (box[3] - y0) / uy))
            m = np.arange(max(0, math.ceil(max(0, a) / .7)) * .7, min(L, b), .7)
            if len(m):
                ps.append(np.stack([x0 + ux * m, y0 + uy * m], 1))
        if not ps:
            return
        p = np.concatenate(ps)[:9000]
        ax, ay, s, _r, _w = self._affine()
        q = np.stack([ax + p[:, 0] * s, ay + p[:, 1] * s], 1)
        r = max(dp(1.6), .2 * s)
        off = np.array([(0, r), (r, 0), (0, -r), (-r, 0)])
        v = np.zeros((len(q), 4, 4))
        v[:, :, :2] = q[:, None, :] + off[None]
        i = (np.arange(len(q))[:, None] * 4 + np.array([0, 1, 2, 0, 2, 3])).reshape(-1)
        Color(*c(col, .85))
        Mesh(vertices=v.reshape(-1).tolist(), indices=i.tolist(), mode="triangles")

    def _names_layer(self, lv, s, ts):
        if lv == 0:
            for sid, (x, y) in self._labels.items():
                tex = self._tex(str(self._info[sid]["sector"]), 12)
                if self._bbox[sid][0] * self._base() * self.zoom < tex.width * 1.05:
                    continue
                X, Y = ts(x, y)
                Color(*c("#FFFFFF" if self.satellite or self.sk["bg"] != "#FFFFFF" else "#12301A"))
                Rectangle(texture=tex, size=tex.size, pos=(X - tex.width / 2, Y - tex.height / 2))
        if lv > 1:
            return
        for uid, name in self.names.items():
            b = self.bounds_of(uid)
            if not b:
                continue
            x, y = ts((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
            if lv == 0:
                Color(1, 1, 1, 1)
                Ellipse(pos=(x - dp(7), y - dp(7)), size=(dp(14), dp(14)))
                Color(*c("#C4174F"))
                Ellipse(pos=(x - dp(4.5), y - dp(4.5)), size=(dp(9), dp(9)))
            else:
                self._pill(name, x, y, self.sk["bg"], self.sk["ink"], 13, 9)

    def _row_numbers(self, ts):
        yy = self.sheet_h + (self.height - self.sheet_h) * .74
        my = self.to_map(self.x, self.y + yy)[1]
        for (x0, y0, x1, y1), r in zip(self._rows, self.row_list):
            if not min(y0, y1) <= my <= max(y0, y1):
                continue
            X, _y = ts(x0 + (x1 - x0) * (my - y0) / ((y1 - y0) or 1), my)
            if -dp(60) < X < self.width + dp(60):
                self._pill(str(r["n"]), X, yy, "#16241A", "#FFFFFF", 12, 7, .86)

    def _me_layer(self, ts, px):
        if self.spot:
            x, y = ts(*self.spot)
            Color(1, 1, 1, 1)
            Line(circle=(x, y, dp(11)), width=dp(1.8))
            Line(points=[x - dp(18), y, x + dp(18), y], width=dp(1.2))
            Line(points=[x, y - dp(18), x, y + dp(18)], width=dp(1.2))
        if self.me and self.goal:
            a, b = ts(*self.me[:2]), ts(*self.goal)
            L = math.dist(a, b)
            n = int(min(60, L / dp(12)))
            Color(1, 1, 1, 1)
            for i in range(1, n):
                x, y = a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n
                Ellipse(pos=(x - dp(2.4), y - dp(2.4)), size=(dp(4.8), dp(4.8)))
        if self.me:
            x, y = ts(*self.me[:2])
            R = max(dp(13), min(self.width, self.me[2] * px))
            Color(*c("#2563EB", .2))
            Ellipse(pos=(x - R, y - R), size=(2 * R, 2 * R))
            Color(1, 1, 1, 1)
            Ellipse(pos=(x - dp(10), y - dp(10)), size=(dp(20), dp(20)))
            Color(*c("#2563EB"))
            Ellipse(pos=(x - dp(7.5), y - dp(7.5)), size=(dp(15), dp(15)))

    def set_me(self, lat, lon, acc):
        x, y = to_plan(self.plan, lat, lon)
        self.me = (x, y, acc)
        self._redraw()
