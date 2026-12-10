"""
ui/sector_map.py
================
Mapa de sectores de un predio (vista previa «Por sector»).

* `load_map(code)`: el plano del predio (`assets/maps/<código>.json`, hecho con
  `tools/make_maps.py`) o None si ese predio no tiene plano.
* `SectorMap`: dibuja los sectores (polígonos cóncavos teselados), los pinta según su
  estado y los selecciona al tocarlos. Con `zoomable` se acerca con dos dedos y se mueve
  con uno (vista a pantalla completa); con `rotate` el plano gira 90° para aprovechar
  una pantalla vertical (el norte queda a la derecha).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from kivy.clock import Clock
from kivy.core.text import Label as CoreLabel
from kivy.graphics import (Color, Ellipse, InstructionGroup, Line, Mesh, PopMatrix, PushMatrix,
                           Rectangle, RoundedRectangle, Scale, Translate)
from kivy.graphics.tesselator import TYPE_POLYGONS, WINDING_ODD, Tesselator
from kivy.metrics import dp, sp
from kivy.properties import BooleanProperty, DictProperty, ListProperty, NumericProperty, StringProperty
from kivy.uix.stencilview import StencilView

from ui import theme
from ui.theme import c

# Cada equipo de riego con su tono; dentro de él, del sector 1 (claro) al 10 (oscuro).
EQUIPO_RAMP = {
    1: ("#F2978B", "#7A1414"),   # rojos
    2: ("#F2D266", "#8A5A06"),   # amarillos ocre
    3: ("#93C0EC", "#163F78"),   # azules
    4: ("#A3D88F", "#235A20"),   # verdes
}
# Destello neón del sector elegido (por equipo de riego).
NEON = {1: "#FF3B3B", 2: "#FFC21A", 3: "#2E9BFF", 4: "#36E05A"}
EMPTY = "#E6E8E3"       # sector sin datos: su color, muy desvaído hacia este gris
N_SECTORS = 10


def _hex(col):
    col = col.lstrip("#")
    return [int(col[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def sector_color(equipo, sector, faded: bool = False):
    """(rgba, texto claro encima) del sector según su equipo de riego y número."""
    lo, hi = EQUIPO_RAMP.get(int(equipo or 0), ("#DDDDDD", "#555555"))
    t = min(1.0, max(0.0, (int(sector or 1) - 1) / (N_SECTORS - 1)))
    rgb = [a + (b - a) * t for a, b in zip(_hex(lo), _hex(hi))]
    if faded:
        rgb = [x * .14 + e * .86 for x, e in zip(rgb, _hex(EMPTY))]
    lum = .299 * rgb[0] + .587 * rgb[1] + .114 * rgb[2]
    return [*rgb, 1.0], (lum < .55 and not faded)


def _strip(pts, width):
    """Trazo grueso como Mesh de cuadriláteros (admite transparencia sin usar el stencil,
    a diferencia de Line). pts = [(x, y), …]."""
    verts, idx, hw = [], [], width / 2
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        if ln < 1e-6:
            continue
        nx, ny = -dy / ln * hw, dx / ln * hw
        ex, ey = dx / ln * hw * .5, dy / ln * hw * .5      # un poco de solape en las uniones
        n = len(verts) // 4
        verts += [x0 - ex + nx, y0 - ey + ny, 0, 0, x0 - ex - nx, y0 - ey - ny, 0, 0,
                  x1 + ex - nx, y1 + ey - ny, 0, 0, x1 + ex + nx, y1 + ey + ny, 0, 0]
        idx += [n, n + 1, n + 2, n, n + 2, n + 3]
    return verts, idx


def _mix(rgb, other, k):
    return [a + (b - a) * k for a, b in zip(rgb, other)]


def equipo_chip(equipo):
    """Color medio del equipo (leyenda)."""
    return sector_color(equipo, 6)


MAPS_DIR = Path(__file__).resolve().parent.parent / "assets" / "maps"
_cache: dict = {}


def load_map(code: str | None) -> dict | None:
    code = (code or "").upper()
    if code not in _cache:
        path = MAPS_DIR / f"{code}.json"
        try:
            _cache[code] = json.loads(path.read_text(encoding="utf-8")) if code and path.exists() else None
        except Exception:  # noqa: BLE001
            _cache[code] = None
    return _cache[code]


def _point_in(ring, x, y) -> bool:
    inside = False
    n = len(ring) // 2
    j = n - 1
    for i in range(n):
        xi, yi, xj, yj = ring[2 * i], ring[2 * i + 1], ring[2 * j], ring[2 * j + 1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _area_centroid(ring):
    a = cx = cy = 0.0
    n = len(ring) // 2
    for i in range(n):
        x0, y0 = ring[2 * i], ring[2 * i + 1]
        x1, y1 = ring[2 * ((i + 1) % n)], ring[2 * ((i + 1) % n) + 1]
        cr = x0 * y1 - x1 * y0
        a += cr
        cx += (x0 + x1) * cr
        cy += (y0 + y1) * cr
    if abs(a) < 1e-9:
        return 0.0, ring[0], ring[1]
    return abs(a) / 2, cx / (3 * a), cy / (3 * a)


def _label_point(ring):
    """Punto para el rótulo: el centroide, o (en formas en «C») el centro de la franja
    horizontal más ancha que cruza el polígono a esa altura."""
    _a, cx, cy = _area_centroid(ring)
    if _point_in(ring, cx, cy):
        return cx, cy
    xs = []
    n = len(ring) // 2
    for i in range(n):
        x0, y0 = ring[2 * i], ring[2 * i + 1]
        x1, y1 = ring[2 * ((i + 1) % n)], ring[2 * ((i + 1) % n) + 1]
        if (y0 > cy) != (y1 > cy):
            xs.append(x0 + (cy - y0) * (x1 - x0) / (y1 - y0))
    xs.sort()
    spans = [(xs[i + 1] - xs[i], (xs[i] + xs[i + 1]) / 2) for i in range(0, len(xs) - 1, 2)]
    return (max(spans)[1], cy) if spans else (cx, cy)


class SectorMap(StencilView):
    """Plano de sectores (recortado a su recuadro al acercar), cada uno con el tono de su
    equipo de riego; los que no tienen datos quedan desvaídos.
    `status` = {id_sector: {"data": tiene registros o mediciones, "dot": tiene mediciones}}."""
    selected = StringProperty("")
    rotate = BooleanProperty(False)
    zoomable = BooleanProperty(False)
    status = DictProperty()
    zoom = NumericProperty(1.0)
    satellite = BooleanProperty(False)   # imagen satelital debajo (si el plano trae «geo»)
    # Mapa de rendimiento: color propio por sector ({id: (r, g, b)}; los demás, desvaídos) y
    # puntos encima ([{x, y (metros del plano), kind: foto | real}]).
    fill = DictProperty()
    marks = ListProperty()
    fill_text = DictProperty()          # {id: "1,9 t/ha"}: se agrega al rótulo al acercar
    fill_k = NumericProperty(1.0)       # opacidad del relleno de los sectores (hileras encima: menos)
    flags = DictProperty()              # {id: ["Bloqueadores solares" | ("Cosecha: … · mañana", "#color"), …]}
    clean = BooleanProperty(False)      # solo el fondo (satélite): sin sectores, rótulos ni banderitas

    MAX_ZOOM = 14.0

    def __init__(self, plan: dict, on_select=None, **kw):
        super().__init__(**kw)
        self.plan = plan
        self.on_select = on_select
        self._pan = [0.0, 0.0]
        self._touches: dict = {}
        self._pinch = None
        self._multi: set = set()   # dedos que hicieron zoom (no cuentan como toque)
        self._parts = []         # (id, anillo, [(vértices, índices)], área)
        self._labels = {}        # id -> (x, y) en metros
        self._bbox = {}          # id -> (ancho, alto) en metros de su parte más grande
        self._textures = {}
        for s in plan["sectors"]:
            best = None
            for ring in s["parts"]:
                tess = Tesselator()
                tess.add_contour(ring)
                meshes = []
                if tess.tesselate(WINDING_ODD, TYPE_POLYGONS):
                    meshes = [(list(v), list(i)) for v, i in tess.meshes]
                area = _area_centroid(ring)[0]
                self._parts.append((s["id"], ring, meshes, area))
                if best is None or area > best[0]:
                    best = (area, ring)
            self._labels[s["id"]] = _label_point(best[1])
            r = best[1]
            self._bbox[s["id"]] = (max(r[0::2]) - min(r[0::2]), max(r[1::2]) - min(r[1::2]))
        self._shift = None
        self._redraw = Clock.create_trigger(self._draw, -1)
        # Al mover o pellizcar no se redibuja: se desplaza y escala lo ya dibujado (una sola
        # matriz, ver _fast) y el dibujo fino se rehace al soltar (_settle).
        self._settle = Clock.create_trigger(self._draw, .14)
        self._drawn = None
        self._view = None
        self._tiles = None
        if plan.get("geo"):
            from kivymd.app import MDApp
            from ui.mapview import TileCache
            self._tiles = TileCache(getattr(MDApp.get_running_app(), "workers", None), self._redraw)
        self.bind(pos=self._move)
        self.bind(size=lambda *_: self.focused and self.focus(self.focused, animate=False))
        self.bind(size=self._redraw, selected=self._redraw,
                  status=self._redraw, rotate=self._redraw,
                  satellite=self._redraw, fill=self._redraw, marks=self._redraw,
                  fill_text=self._redraw, focused=self._redraw, fill_k=self._redraw,
                  flags=self._redraw, clean=self._redraw)

    # ----------------------------------------------------------- coordenadas
    def _dims(self):
        w, h = self.plan["w"], self.plan["h"]
        return (h, w) if self.rotate else (w, h)

    def _base(self):
        mw, mh = self._dims()
        if not self.width or not self.height:
            return 1.0
        return min(self.width / mw, self.height / mh) * .97

    def _local(self, x, y):
        """Metros del plano -> coordenadas dentro del widget (el canvas se traslada a pos)."""
        if self.rotate:       # 90° horario: el norte (arriba) queda a la derecha
            x, y = y, self.plan["w"] - x
        mw, mh = self._dims()
        s = self._base() * self.zoom
        return (self.width / 2 + (x - mw / 2) * s + self._pan[0],
                self.height / 2 + (y - mh / 2) * s + self._pan[1])

    def _affine(self):
        """(ax, ay, s, rotate, w_plano): _local precalculado para dibujar miles de puntos."""
        mw, mh = self._dims()
        s = self._base() * self.zoom
        return (self.width / 2 - mw / 2 * s + self._pan[0], self.height / 2 - mh / 2 * s + self._pan[1],
                s, self.rotate, self.plan["w"])

    def _fast_local(self):
        ax, ay, s, rot, pw = self._affine()
        if rot:
            return lambda x, y: (ax + y * s, ay + (pw - x) * s)
        return lambda x, y: (ax + x * s, ay + y * s)

    def _xform(self, v, step=4):
        """Vértices [x, y, …] (cada `step` valores) del plano a la pantalla, de una vez."""
        ax, ay, s, rot, pw = self._affine()
        xs, ys = v[0::step], v[1::step]
        if rot:
            xs, ys = ys, [pw - x for x in xs]
        v[0::step] = [ax + x * s for x in xs]
        v[1::step] = [ay + y * s for y in ys]
        return v

    def to_screen(self, x, y):
        lx, ly = self._local(x, y)
        return lx + self.x, ly + self.y

    def _move(self, *_):
        # Al desplazarse (scroll, cambio de pestaña) solo se mueve el dibujo, sin rehacerlo.
        if self._shift is not None:
            self._shift.xy = self.pos

    def to_map(self, sx, sy):
        mw, mh = self._dims()
        s = self._base() * self.zoom
        x = (sx - self.center_x - self._pan[0]) / s + mw / 2
        y = (sy - self.center_y - self._pan[1]) / s + mh / 2
        if self.rotate:
            x, y = self.plan["w"] - y, x
        return x, y

    def _clamp_pan(self):
        mw, mh = self._dims()
        s = self._base() * self.zoom
        lim_x = max(0.0, (mw * s - self.width) / 2 + dp(24))
        lim_y = max(0.0, (mh * s - self.height) / 2 + dp(24))
        self._pan[0] = max(-lim_x, min(lim_x, self._pan[0]))
        self._pan[1] = max(-lim_y, min(lim_y, self._pan[1]))

    # ------------------------------------------------------- enfoque (sector)
    focused = StringProperty("")      # sector enfocado ("" = vista general)

    def focus(self, sid: str = "", animate: bool = True):
        """Acerca el plano a un sector («E2-S7»), a un equipo de riego entero («E2») o
        vuelve a la vista general («»), sin salir de la pantalla. Se anima en ~0,35 s."""
        self.focused = sid or ""
        if not self.width or not self.height:
            Clock.schedule_once(lambda *_: self.focus(sid, animate), 0)
            return
        target_zoom, target_pan = 1.0, [0.0, 0.0]
        whole = bool(sid) and "-" not in sid           # equipo completo
        rings = [r for i, r, _m, _a in self._parts
                 if (i.startswith(sid + "-") if whole else i == sid)]
        if rings:
            old_zoom, old_pan = self.zoom, list(self._pan)
            self.zoom, self._pan = 1.0, [0.0, 0.0]
            pts = [self._local(r[k], r[k + 1]) for r in rings for k in range(0, len(r), 2)]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            bw, bh = max(xs) - min(xs) or 1, max(ys) - min(ys) or 1
            fill = .92 if whole else .62
            target_zoom = max(1.0, min(self._max_zoom(), fill * min(self.width / bw, self.height / bh)))
            self.zoom = target_zoom
            pts = [self._local(r[k], r[k + 1]) for r in rings for k in range(0, len(r), 2)]
            cx = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
            cy = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
            target_pan = [self.width / 2 - cx, self.height / 2 - cy]
            self.zoom, self._pan = old_zoom, old_pan
        ev = getattr(self, "_focus_ev", None)
        if ev is not None:
            ev.cancel()
        if not animate:
            self.zoom, self._pan = target_zoom, target_pan
            self._redraw()
            return
        start = (self.zoom, list(self._pan))
        state = {"t": 0.0}

        def step(dt):
            state["t"] = min(1.0, state["t"] + dt / .35)
            k = 1 - (1 - state["t"]) ** 3          # sale rápido y frena suave
            self._pan = [start[1][i] + (target_pan[i] - start[1][i]) * k for i in (0, 1)]
            self.zoom = start[0] + (target_zoom - start[0]) * k
            self._fast()
            return state["t"] < 1.0

        self._focus_ev = Clock.schedule_interval(step, 1 / 60)

    def focus_box(self, x0, y0, x1, y1, fill=.8, animate=True):
        """Acerca el plano a un rectángulo en metros del plano (p. ej. un ensayo)."""
        if not self.width or not self.height:
            Clock.schedule_once(lambda *_: self.focus_box(x0, y0, x1, y1, fill, animate), 0)
            return
        old_zoom, old_pan = self.zoom, list(self._pan)
        self.zoom, self._pan = 1.0, [0.0, 0.0]
        (ax, ay), (bx, by) = self._local(x0, y0), self._local(x1, y1)
        bw, bh = abs(bx - ax) or 1, abs(by - ay) or 1
        tz = max(1.0, min(self._max_zoom(), fill * min(self.width / bw, self.height / bh)))
        self.zoom = tz
        (ax, ay), (bx, by) = self._local(x0, y0), self._local(x1, y1)
        tp = [self.width / 2 - (ax + bx) / 2, self.height / 2 - (ay + by) / 2]
        self.zoom, self._pan = old_zoom, old_pan
        ev = getattr(self, "_focus_ev", None)
        if ev is not None:
            ev.cancel()
        if not animate:
            self.zoom, self._pan = tz, tp
            self._redraw()
            return
        start = (self.zoom, list(self._pan))
        state = {"t": 0.0}

        def step(dt):
            state["t"] = min(1.0, state["t"] + dt / .35)
            k = 1 - (1 - state["t"]) ** 3
            self._pan = [start[1][i] + (tp[i] - start[1][i]) * k for i in (0, 1)]
            self.zoom = start[0] + (tz - start[0]) * k
            self._fast()
            return state["t"] < 1.0
        self._focus_ev = Clock.schedule_interval(step, 1 / 60)

    # ------------------------------------------------------- fondo satelital
    def _satellite(self):
        """Teselas satelitales bajo el plano: cada una se ubica por sus esquinas (lon/lat →
        metros del plano → pantalla), así sigue al plano al acercar, mover o girar."""
        import geo
        g = self.plan["geo"]
        to_xy = lambda lat, lon: (lon * g["kx"] - g["x0"], lat * g["ky"] - g["y0"])   # noqa: E731
        s = self._base() * self.zoom                     # px de pantalla por metro
        lat_c = (self.plan["h"] / 2 + g["y0"]) / g["ky"]
        z = int(math.ceil(math.log2(max(1.0, 156543.03 * math.cos(math.radians(lat_c)) * s))))
        z = max(10, min(20, z))
        # Con margen: al arrastrar, lo de alrededor ya está dibujado hasta soltar.
        corners = [self.to_map(self.x + a * self.width, self.y + b * self.height)
                   for a in (-.35, 1.35) for b in (-.35, 1.35)]
        lons = [(x + g["x0"]) / g["kx"] for x, _y in corners]
        lats = [(y + g["y0"]) / g["ky"] for _x, y in corners]
        tx0, ty0 = geo.latlon_to_tile(max(lats), min(lons), z)
        tx1, ty1 = geo.latlon_to_tile(min(lats), max(lons), z)
        if (tx1 - tx0) * (ty1 - ty0) > 700:            # demasiadas: no dibujar
            return
        Color(1, 1, 1, 1)
        for ty in range(int(ty0), int(ty1) + 1):
            for tx in range(int(tx0), int(tx1) + 1):
                tex = self._tiles.get(z, tx, ty, "sat")
                for up in (1, 2, 3):        # mientras baja: la tesela de un nivel menos, ampliada
                    if tex is not None:
                        break
                    parent = self._tiles.get(z - up, tx >> up, ty >> up, "sat")
                    if parent is not None:
                        k = 2 ** up
                        sub = parent.width / k
                        tex = parent.get_region((tx % k) * sub, (k - 1 - ty % k) * sub, sub, sub)
                if tex is None:
                    continue
                pts = []
                for dx, dy in ((0, 1), (1, 1), (1, 0), (0, 0)):   # abajo-izq, abajo-der, arriba-der, arriba-izq
                    lat, lon = geo.tile_to_latlon(tx + dx, ty + dy, z)
                    pts.append(self._local(*to_xy(lat, lon)))
                uv = tex.tex_coords
                verts = []
                for i, (px, py) in enumerate(pts):
                    verts += [px, py, uv[2 * i], uv[2 * i + 1]]
                Mesh(vertices=verts, indices=[0, 1, 2, 3], mode="triangle_fan", texture=tex)

    # ---------------------------------------------------------------- dibujo
    def _texture(self, sid, text: str | None = None):
        key = (sid, text)
        if key not in self._textures:
            se = text or sid.split("-S")[-1]       # el equipo ya se reconoce por el color
            lb = CoreLabel(text=se, font_size=sp(11), bold=True, halign="center")
            lb.refresh()
            self._textures[key] = lb.texture
        return self._textures[key]

    def _fill_label(self, sid, s):
        """Mapa de rendimiento: «2-7» (equipo-sector, el color ya es el rendimiento) y, si se
        acercó lo bastante, también sus t/ha debajo."""
        eq, se = sid[1:].split("-S")
        txt = f"{eq}-{se}"
        extra = self.fill_text.get(sid)
        if extra and (self.zoom >= 2.2 or (self.focused and "-" not in self.focused)):
            txt += "\n" + extra
        return self._texture(sid, txt)

    def _draw(self, *_):
        self.canvas.clear()
        if not self.width or not self.height:
            return
        sel = self.selected
        info = {x["id"]: x for x in self.plan["sectors"]}
        sat = self.satellite and self._tiles is not None
        # Sobre la imagen satelital: siempre el color de su equipo (más transparente si no
        # tiene datos); en el plano solo, los sin datos van desvaídos.
        colors = {sid: sector_color(info[sid]["equipo"], info[sid]["sector"],
                                    faded=not sat and not (self.status.get(sid) or {}).get("data"))
                  for sid in info}
        if self.fill:            # mapa de rendimiento: su color; sin dato, gris claro
            for sid in info:
                rgb = self.fill.get(sid)
                colors[sid] = ([*rgb, 1.0], True) if rgb else (c("#E6E8E3"), False)
        ts = self._fast_local()
        w, h = self.size
        with self.canvas:
            PushMatrix()
            self._shift = Translate(*self.pos)
            self._view = (Translate(0, 0), Scale(1, 1, 1), Translate(0, 0))
            self._drawn = (self._base() * self.zoom, list(self._pan), tuple(self.size))
            if sat:
                Color(0.16, 0.2, 0.16, 1)                     # mientras bajan las teselas
                Rectangle(pos=(0, 0), size=self.size)
                self._satellite()
            for sid, ring, meshes, _a in ([] if self.clean else self._parts):
                rgba = colors[sid][0]
                faded = (sid not in self.fill) if self.fill else not (self.status.get(sid) or {}).get("data")
                other = bool(self.fill and self.focused and "-" not in self.focused
                             and not sid.startswith(self.focused + "-"))
                if self.fill and (sat or other):
                    Color(*rgba[:3], (.15 if faded else .7) * (.35 if other else 1))
                else:
                    Color(*rgba[:3], ((.38 if faded else .62) if sat else (rgba[3] if len(rgba) > 3 else 1))
                          * self.fill_k)
                for verts, idx in meshes:
                    Mesh(vertices=self._xform(list(verts)), indices=idx, mode="triangle_fan")
            # Las líneas van SIEMPRE opacas: una Line con transparencia usa el stencil por
            # dentro y se saldría del recorte del plano.
            Color(1, 1, 1, 1)
            outlines = {}
            for sid, ring, _m, _a in ([] if self.clean else self._parts):
                pts = self._xform(list(ring), 2)
                outlines.setdefault(sid, []).append(pts)
                if self.fill:        # rendimiento en el relleno; el equipo, en el borde
                    eq = info[sid]["equipo"]
                    Color(*_hex(EQUIPO_RAMP.get(eq, ("#999999", "#333333"))[1]), 1)
                    Line(points=pts, close=True, width=dp(1.7))
                    Color(1, 1, 1, 1)
                    Line(points=pts, close=True, width=dp(.5))
                else:
                    Line(points=pts, close=True, width=dp(.9))
            self._overlay(ts)           # hileras del módulo Plantas (ui/plant_maps.py), bajo los rótulos
            # Rótulos «equipo-sector» donde caben; un punto si tiene mediciones.
            s = self._base() * self.zoom
            for sid, (lx, ly) in ([] if self.clean else self._labels.items()):
                x, y = ts(lx, ly)
                if self.fill:
                    # Mapa de rendimiento: «2-7» (y sus t/ha) solo donde cabe a lo ancho y
                    # a lo alto del sector; si no caben los t/ha, solo «2-7»; si ni eso, nada.
                    bw, bh = self._bbox[sid]
                    fits = lambda t: bw * s >= t.width + dp(3) and bh * s >= t.height  # noqa: E731
                    tex = self._fill_label(sid, s)
                    if not fits(tex):
                        eq_, se_ = sid[1:].split("-S")
                        tex = self._texture(sid, f"{eq_}-{se_}")
                        if not fits(tex):
                            continue
                else:
                    tex = self._texture(sid)
                    area = max(a for i, _r, _m, a in self._parts if i == sid)
                    if math.sqrt(area) * s < tex.width * .9:
                        continue
                st = self.status.get(sid) or {}
                if sat or sid in self.fill:     # sobre la imagen o el rendimiento: blanco con sombra
                    Color(0, 0, 0, .6)
                    Rectangle(texture=tex, size=tex.size, pos=(x - tex.width / 2 + dp(1), y - tex.height / 2 - dp(1)))
                Color(*(c("#FFFFFF") if colors[sid][1] or sat or (self.fill and sid in self.fill) else
                        c(theme.INK, .9) if st.get("data") else c(theme.MUTED, .75)))
                Rectangle(texture=tex, size=tex.size, pos=(x - tex.width / 2, y - tex.height / 2))
                if st.get("dot"):        # mediciones: punto blanco con borde oscuro
                    r = dp(3.4)
                    ex, ey = x + tex.width / 2 + dp(2), y + tex.height / 2 - r * 1.7
                    Color(*c(theme.INK, .8))
                    Ellipse(pos=(ex - dp(1), ey - dp(1)), size=(r * 2 + dp(2), r * 2 + dp(2)))
                    Color(1, 1, 1, 1)
                    Ellipse(pos=(ex, ey), size=(r * 2, r * 2))
            # Ensayos diseñados (módulo Diseño de ensayos): una banderita blanca con su nombre.
            for sid, names in ([] if self.clean else self.flags.items()):
                if sid not in self._labels or not names:
                    continue
                x, y = ts(*self._labels[sid])
                texts = tuple(n[0] if isinstance(n, (tuple, list)) else n for n in names)
                tone = next((n[1] for n in names if isinstance(n, (tuple, list))), "#2E7D5B")
                tex = self._flag_tex(texts)
                bw, bh = tex.width + dp(22), tex.height + dp(8)
                bx, by = x - bw / 2, y + dp(10)
                Color(0, 0, 0, .28)
                RoundedRectangle(pos=(bx + dp(1), by - dp(2)), size=(bw, bh), radius=[dp(9)])
                Color(*c(tone))
                RoundedRectangle(pos=(bx - dp(2), by - dp(2)), size=(bw + dp(4), bh + dp(4)), radius=[dp(11)])
                Color(1, 1, 1, 1)
                RoundedRectangle(pos=(bx, by), size=(bw, bh), radius=[dp(9)])
                Color(*c(tone))
                Ellipse(pos=(bx + dp(7), by + bh / 2 - dp(4)), size=(dp(8), dp(8)))
                Color(*c("#1F3B2D"))
                Rectangle(texture=tex, size=tex.size, pos=(bx + dp(18), by + dp(4)))
                Line(points=[x, by - dp(2), x, y + dp(2)], width=dp(1.4))
            # Puntos de muestreo: círculo (foto) o rombo (foto + conteo real).
            for m in self.marks:
                x, y = ts(m["x"], m["y"])
                r = dp(6)
                if m.get("kind") == "real":
                    Color(*c(theme.INK, .9))
                    Mesh(vertices=[x, y + r + dp(2), 0, 0, x + r + dp(2), y, 0, 0, x, y - r - dp(2), 0, 0,
                                   x - r - dp(2), y, 0, 0], indices=[0, 1, 2, 3], mode="triangle_fan")
                    Color(1, 1, 1, 1)
                    Mesh(vertices=[x, y + r, 0, 0, x + r, y, 0, 0, x, y - r, 0, 0, x - r, y, 0, 0],
                         indices=[0, 1, 2, 3], mode="triangle_fan")
                    Color(*c(theme.INK, .9))
                    Ellipse(pos=(x - dp(2), y - dp(2)), size=(dp(4), dp(4)))
                else:
                    Color(*c(theme.INK, .9))
                    Ellipse(pos=(x - r * .8 - dp(1.5), y - r * .8 - dp(1.5)), size=(r * 1.6 + dp(3), r * 1.6 + dp(3)))
                    Color(1, 1, 1, 1)
                    Ellipse(pos=(x - r * .8, y - r * .8), size=(r * 1.6, r * 1.6))
            # Sector elegido: contorno fino en el tono oscuro de su equipo y un brillo neón
            # que «respira» (sube y baja), ver _neon_tick.
            self._neon_layers = []
            if sel in outlines:
                eq = info[sel]["equipo"]
                rgb = _hex(NEON.get(eq, "#FFFFFF"))
                core = _mix(rgb, [1, 1, 1], .5)
                for width, color, lo, hi in ((dp(9), rgb, .04, .26), (dp(5), rgb, .10, .5),
                                             (dp(2.2), core, .35, 1.0)):
                    col = Color(*color, lo)
                    self._neon_layers.append((col, lo, hi))
                    for pts in outlines[sel]:
                        xy = [(pts[k], pts[k + 1]) for k in range(0, len(pts), 2)]
                        verts, idx = _strip(xy + xy[:1], width)
                        if verts:
                            self._neon_layers.append((Mesh(vertices=verts, indices=idx,
                                                           mode="triangles"), None, None))
                Color(*_hex(EQUIPO_RAMP.get(eq, ("#999999", "#333333"))[1]), 1)
                for pts in outlines[sel]:
                    Line(points=pts, close=True, width=dp(1.1))
            self._neon = InstructionGroup()      # dentro del Translate del plano
            for instr, _lo, _hi in self._neon_layers:
                self._neon.add(instr)
            self.canvas.add(self._neon)
            if self.rotate:          # norte
                nx, ny = w - dp(26), h - dp(26)
                Color(*c(theme.LEAF_DARK))
                Line(points=[nx - dp(10), ny, nx + dp(10), ny], width=dp(1.6))
                Line(points=[nx + dp(4), ny + dp(5), nx + dp(10), ny, nx + dp(4), ny - dp(5)],
                     width=dp(1.6))
                tex = self._north()
                Rectangle(texture=tex, size=tex.size, pos=(nx - tex.width / 2, ny + dp(6)))
            PopMatrix()
        ev = getattr(self, "_neon_ev", None)
        if self._neon_layers and ev is None:
            self._neon_t = 0.0
            self._neon_ev = Clock.schedule_interval(self._neon_tick, 1 / 30)
        elif not self._neon_layers and ev is not None:
            ev.cancel()
            self._neon_ev = None
        self._neon_tick(0)

    def _fast(self):
        """Mover o acercar sin redibujar: ajusta la matriz de vista sobre lo ya dibujado y
        deja el dibujo fino (rótulos, hileras, teselas nuevas) para cuando se suelta."""
        if self._view is None or self._drawn is None or self._drawn[2] != tuple(self.size):
            self._redraw()
            return
        s0, p0, _size = self._drawn
        k = (self._base() * self.zoom) / s0
        if not .55 < k < 1.8:          # pellizco largo: detalle nuevo sin esperar a soltar
            self._redraw()
            return
        cx, cy = self.width / 2, self.height / 2
        t1, sc, t2 = self._view
        t1.xy = (cx + self._pan[0], cy + self._pan[1])
        sc.xyz = (k, k, 1)
        t2.xy = (-(cx + p0[0]), -(cy + p0[1]))
        self._settle.cancel()
        self._settle()

    def _overlay(self, ts):
        """Dibujo extra entre los sectores y sus rótulos (lo usan las subclases)."""

    BREATH_S = 2.2      # una respiración completa (sube y baja el brillo)

    def _neon_tick(self, dt):
        if self.parent is None and getattr(self, "_neon_ev", None) is not None:
            self._neon_ev.cancel()
            self._neon_ev = None
            return False
        self._neon_t = (getattr(self, "_neon_t", 0.0) + dt) % self.BREATH_S
        k = .5 - .5 * math.cos(2 * math.pi * self._neon_t / self.BREATH_S)   # 0 → 1 → 0
        k = k * k * (3 - 2 * k)                                               # suave en los extremos
        for instr, lo, hi in getattr(self, "_neon_layers", []):
            if lo is not None:
                instr.a = lo + (hi - lo) * k

    def _flag_tex(self, names: tuple):
        key = ("_flag", names)
        if key not in self._textures:
            lb = CoreLabel(text="\n".join(names), font_size=sp(11), bold=True)
            lb.refresh()
            self._textures[key] = lb.texture
        return self._textures[key]

    def _north(self):
        if "_N" not in self._textures:
            lb = CoreLabel(text="N", font_size=sp(11), bold=True)
            lb.refresh()
            self._textures["_N"] = lb.texture
        return self._textures["_N"]

    # ---------------------------------------------------------------- toques
    def sector_at(self, sx, sy):
        x, y = self.to_map(sx, sy)
        hits = [(a, sid) for sid, ring, _m, a in self._parts if _point_in(ring, x, y)]
        if hits:
            return min(hits)[1]   # la parte más chica (sectores encajados)
        best, dist = None, dp(26)  # toque cerca de un sector pequeño
        for sid, (lx, ly) in self._labels.items():
            px, py = self.to_screen(lx, ly)
            d = math.hypot(px - sx, py - sy)
            if d < dist:
                best, dist = sid, d
        return best

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        if self.zoomable and touch.is_mouse_scrolling:
            f = 1.15 if touch.button == "scrolldown" else 1 / 1.15
            self._zoom_at(f, touch.pos)
            return True
        touch.grab(self)
        self._touches[touch.uid] = list(touch.pos)
        touch.ud["sector_map_start"] = touch.pos
        if len(self._touches) == 2:
            self._pinch = self._pinch_state()
            self._multi |= set(self._touches)
        return True

    def _pinch_state(self):
        (x0, y0), (x1, y1) = list(self._touches.values())[:2]
        return math.hypot(x1 - x0, y1 - y0) or 1.0

    def _max_zoom(self) -> float:
        """Zoom máximo: con fondo satelital, hasta la resolución real de las imágenes (nivel
        SAT_MAX_ZOOM + 1); más cerca la imagen se pixelaba y quedaba en blanco."""
        g = self.plan.get("geo")
        if not (self.satellite and g and self.width and self.height):
            return self.MAX_ZOOM
        import geo
        lat_c = (self.plan["h"] / 2 + g["y0"]) / g["ky"]
        per_z = 156543.03 * math.cos(math.radians(lat_c)) * self._base()   # 2**z a zoom 1
        return max(1.0, min(self.MAX_ZOOM, 2 ** (geo.SAT_MAX_ZOOM + 1) / per_z))

    def _zoom_at(self, factor, pos):
        old = self.zoom
        new = max(1.0, min(self._max_zoom(), old * factor))
        if new == old:
            return
        # El punto bajo los dedos queda fijo.
        k = new / old
        self._pan[0] = (pos[0] - self.center_x) - (pos[0] - self.center_x - self._pan[0]) * k
        self._pan[1] = (pos[1] - self.center_y) - (pos[1] - self.center_y - self._pan[1]) * k
        self.zoom = new
        self._clamp_pan()
        self._fast()

    def on_touch_move(self, touch):
        if touch.grab_current is not self:
            return False
        if not self.zoomable or touch.uid not in self._touches:
            return True
        prev = self._touches[touch.uid]
        self._touches[touch.uid] = list(touch.pos)
        if len(self._touches) >= 2 and self._pinch:
            d = self._pinch_state()
            (x0, y0), (x1, y1) = list(self._touches.values())[:2]
            self._zoom_at(d / self._pinch, ((x0 + x1) / 2, (y0 + y1) / 2))
            self._pinch = d
        elif self.zoom > 1.0:
            self._pan[0] += touch.x - prev[0]
            self._pan[1] += touch.y - prev[1]
            self._clamp_pan()
            self._fast()
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return False
        touch.ungrab(self)
        multi = touch.uid in self._multi
        self._multi.discard(touch.uid)
        self._touches.pop(touch.uid, None)
        if len(self._touches) < 2:
            self._pinch = None
        start = touch.ud.get("sector_map_start", touch.pos)
        if multi or math.hypot(touch.x - start[0], touch.y - start[1]) > dp(12):
            return True
        if touch.is_double_tap and self.zoomable:
            self._zoom_at(2.5 if self.zoom < 1.5 else 1 / self.zoom, touch.pos)
            return True
        sid = self.sector_at(*touch.pos)
        if sid:
            self.selected = sid
            if self.on_select:
                self.on_select(sid)
        return True
