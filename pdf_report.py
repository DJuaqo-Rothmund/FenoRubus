"""
pdf_report.py
=============
Informes en PDF (A4) a partir de los mismos datos que usan las plantillas HTML:
semanal, período/mensual, ficha por variedad y matriz comparativa.

El informe semanal lleva incrustado «aeoncrop_semanal.json» (estado BBCH, notas y
qué foto es cada una) para que «Importar informes» pueda recuperar los registros
desde el PDF, como antes desde el HTML.
"""
from __future__ import annotations

import json
import math

import crops
import phenology as ph
from pdfdoc import PAGE_H, PAGE_W, PDFDoc

INK, INK2, MUTED, RULE = "#22261c", "#4f5546", "#7d8272", "#ddd6c4"
OLIVE, BERRY, CHIP, PAPER = "#5b6b3a", "#9c3350", "#ece7d8", "#fbf9f2"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
CONTEXT = "#c9cdc0"
M = 36                          # margen
CW = PAGE_W - 2 * M             # ancho útil
BOTTOM = PAGE_H - 46            # límite inferior del contenido
WEEKLY_DATA = "aeoncrop_semanal.json"
OLD_WEEKLY_DATA = "phenorubus_semanal.json"     # en los informes ya emitidos

_SEQ_LIGHT, _SEQ_DARK = (0xEE, 0xF0, 0xE2), (0x2B, 0x36, 0x14)


def seq_color(code):
    t = max(0.0, min(1.0, ph.bbch_value(code) / 99.0)) ** 0.85
    c = tuple(round(a + (b - a) * t) for a, b in zip(_SEQ_LIGHT, _SEQ_DARK))
    lum = (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255
    return c, ("#ffffff" if lum < 0.5 else "#1f2413")


def macro_name(code) -> str:
    return ph.MACRO_STAGES.get(ph.macro_of(code), "") if code is not None else ""


def macro_color(code) -> str:
    return ph.MACRO_COLORS.get(ph.macro_of(code), "#cccccc")


class Report(PDFDoc):
    """Hoja con encabezado, pie «Página n de N» y un cursor vertical (self.y)."""

    def __init__(self, title: str, subtitle: str, meta: list[str], generated: str,
                 bbch_names: dict | None = None, num=None):
        super().__init__(title=title)
        self.subtitle, self.meta, self.generated = subtitle, meta, generated
        self.names = bbch_names or {}
        self.num = num or (lambda v: "—" if v in (None, "") else str(v))
        self.y = M
        self.page_hook = self._running_header
        self.footer = self._footer

    # ------------------------------------------------------------ hojas
    plain = False   # PDF simple: sin logo ni nombre de la app (solo la información e imágenes)

    def _running_header(self, doc):
        self.y = M
        if len(self.pages) > 1:
            self.text(M, M - 8, self.fit(self.title, CW * .75, 8, True), 8, True, MUTED)
            if not self.plain:
                self.text(M + CW, M - 8, "AeonCrop", 8, False, MUTED, "right")
            self.line(M, M - 3, M + CW, M - 3, RULE, .6)
            self.y = M + 10

    def _footer(self, doc, n, total):
        y = PAGE_H - 26
        self.line(M, y - 10, M + CW, y - 10, RULE, .5)
        if self.plain:
            left = f"Generado {self.generated}" if self.generated else ""
        else:
            left = f"AeonCrop · {crops.MODULE.lower()} · {crops.current().name.lower()}" + (
                f" · generado {self.generated}" if self.generated else "")
        if left:
            self.text(M, y, left, 7.5, False, MUTED)
        self.text(M + CW, y, f"Página {n} de {total}", 7.5, False, MUTED, "right")

    # ------------------------------------------------- bloques sin cortar
    # Cada sección se mide primero «en seco» (sin dibujar) y, si no cabe en lo que queda
    # de la hoja pero sí en una hoja completa, pasa entera a la siguiente. Los títulos
    # (h2) quedan pendientes y se dibujan junto con el primer contenido de su sección.
    _dry = 0
    _pending = None          # (título, bajada) de un h2 aún no dibujado
    _heading_now = False

    FULL = BOTTOM - (M + 10)   # alto útil de una hoja que no es la primera

    def add_page(self):
        if self._dry:
            return
        super().add_page()

    def _heading_h(self) -> float:
        if not self._pending:
            return 0
        _t, lead = self._pending
        h = 32
        if lead:
            h += len(self.wrap(lead, CW, 8.8)) * 8.8 * 1.32 + 4
        return h

    def _draw_heading(self):
        text, lead = self._pending
        self._pending = None
        self._heading_now = True
        try:
            self.y += 18
            self.text(M, self.y, text, 13.5, True, INK)
            self.y += 6
            self.line(M, self.y, M + CW, self.y, RULE, .8)
            self.y += 8
            if lead:
                self.para(lead, 8.8, INK2)
                self.y += 4
        finally:
            self._heading_now = False

    def ensure(self, h: float):
        if self._dry:
            return
        if self._pending and not self._heading_now:
            if self.y + self._heading_h() + h > BOTTOM:   # el título baja con su contenido
                self.add_page()
            self._draw_heading()
        if self.y + h > BOTTOM:
            self.add_page()

    def measure(self, fn) -> float:
        """Alto que ocuparía fn() (sin dibujar nada)."""
        y, pending = self.y, self._pending
        self._pending = None
        self._dry += 1
        self.y = 0
        try:
            fn()
            return self.y
        finally:
            self._dry -= 1
            self.y, self._pending = y, pending

    def keep(self, fn):
        """Dibuja fn() sin cortarlo entre hojas si cabe en una hoja completa."""
        if self._dry:
            return fn()
        h = self.measure(fn)
        self.ensure(min(h, self.FULL - self._heading_h()))
        return fn()

    # Primitivas: no dibujan nada mientras se mide.
    def text(self, *a, **k):
        if not self._dry:
            super().text(*a, **k)

    def rect(self, *a, **k):
        if not self._dry:
            super().rect(*a, **k)

    def line(self, *a, **k):
        if not self._dry:
            super().line(*a, **k)

    def polyline(self, *a, **k):
        if not self._dry:
            super().polyline(*a, **k)

    def circle(self, *a, **k):
        if not self._dry:
            super().circle(*a, **k)

    def polygon(self, *a, **k):
        if not self._dry:
            super().polygon(*a, **k)

    def image(self, *a, **k):
        return True if self._dry else super().image(*a, **k)

    def link(self, *a, **k):
        if not self._dry:
            super().link(*a, **k)

    def output(self) -> bytes:
        if self._pending:            # título sin contenido al final
            self.ensure(0)
        return super().output()

    LOGO = 80   # logo a línea de la app (esquina superior derecha de la primera hoja)

    def start(self):
        self.add_page()
        logo = 0 if self.plain else self.LOGO
        if not self.plain:
            from platform_utils import resource_path
            self.image(resource_path("assets", "ui", "logo_line_report.png"), M + CW - self.LOGO, M - 6,
                       self.LOGO, self.LOGO, mode="contain", max_px=400, bg=None)
            self.text(M, self.y + 8, f"AEONCROP · {crops.current().name.upper()} · INFORME FENOLÓGICO", 8, True, OLIVE)
            self.y += 16
        tw = CW - logo - (10 if logo else 0)   # el texto del encabezado no pisa el logo
        for line in self.wrap(self.title, tw, 20, True):
            self.y += 22
            self.text(M, self.y, line, 20, True, INK)
        if self.subtitle:
            for line in self.wrap(self.subtitle, tw, 10.5):
                self.y += 15
                self.text(M, self.y, line, 10.5, False, INK2)
        if self.meta:
            self.y += 14
            self.text(M, self.y, self.fit("  ·  ".join(self.meta), tw, 8.5), 8.5, False, MUTED)
        if logo:
            self.y = max(self.y, M - 6 + logo - 8)
        self.y += 10
        self.line(M, self.y, M + CW, self.y, INK, 1.4)
        self.y += 8

    # ----------------------------------------------------------- texto
    def h2(self, text: str, lead: str | None = None):
        if self._pending:            # dos títulos seguidos: el primero va sin contenido
            self.ensure(0)
        self._pending = (text, lead)  # se dibuja junto con el primer contenido

    def para(self, text: str, size: float = 9, color=INK, bold: bool = False, x: float = M,
             w: float = CW, leading: float = 1.32):
        for line in self.wrap(text, w, size, bold):
            self.ensure(size * leading)
            self.y += size * leading
            self.text(x, self.y - size * .28, line, size, bold, color)

    def chip(self, x: float, y: float, code, max_w: float = CW, size: float = 8.5) -> float:
        """Etiqueta del estado BBCH (con el color del estadio). y = borde superior."""
        if code is None:
            label, fill, sw = "Sin estado registrado", CHIP, None
        else:
            label, fill, sw = ph.bbch_label(code, self.names), "#f1efe6", macro_color(code)
        pad = 12 if sw else 6
        label = self.fit(label, max_w - pad - 8, size, True)
        w = self.width(label, size, True) + pad + 8
        self.rect(x, y, w, size + 8, fill=fill, radius=(size + 8) / 2)
        if sw:
            self.circle(x + 8, y + (size + 8) / 2, 3.2, fill=sw)
        self.text(x + pad + 2, y + size + 2.4, label, size, True, INK)
        return w

    # ------------------------------------------------------------ tablas
    def table(self, headers: list, rows: list[list], widths: list[float], size: float = 8.2,
              aligns: list[str] | None = None):
        """Tabla con salto de página (repite el encabezado). Celda: texto o dict con
        text / fill / color / bold / draw(doc, x, y, w, h)."""
        total = sum(widths)
        widths = [w * CW / total for w in widths]
        aligns = aligns or ["left"] * len(headers)
        pad = 4

        def cell(v):
            return v if isinstance(v, dict) else {"text": "" if v is None else str(v)}

        def row_h(cells, bold=False):
            h = size + 2 * pad
            for c, w in zip(cells, widths):
                if c.get("draw"):
                    h = max(h, c.get("h", 16))
                    continue
                n = len(self.wrap(c.get("text", ""), w - 2 * pad, size, bold or c.get("bold")))
                h = max(h, n * size * 1.25 + 2 * pad - size * .25)
            return h

        def draw_row(cells, header=False):
            h = row_h(cells, header)
            x = M
            for c, w, al in zip(cells, widths, aligns):
                fill = "#efece2" if header else c.get("fill")
                if fill:
                    self.rect(x, self.y, w, h, fill=fill)
                if c.get("draw"):
                    c["draw"](self, x, self.y, w, h)
                else:
                    lines = self.wrap(c.get("text", ""), w - 2 * pad, size, header or c.get("bold"))
                    ty = self.y + pad + size * .82
                    for line in lines:
                        tx = {"left": x + pad, "center": x + w / 2, "right": x + w - pad}[al]
                        self.text(tx, ty, line, size, header or bool(c.get("bold")),
                                  c.get("color", INK2 if header else INK), al)
                        ty += size * 1.25
                x += w
            self.line(M, self.y + h, M + CW, self.y + h, RULE, .5)
            self.y += h

        head = [cell({"text": h} if isinstance(h, str) else h) for h in headers]
        body = [[cell(v) for v in r] for r in rows]
        hh = row_h(head, True)
        heights = [row_h(cells) for cells in body]
        total = hh + sum(heights) + 6
        # Entera en una hoja si cabe; si es más larga que una hoja, empieza aquí (con al
        # menos el encabezado y unas filas) y se corta solo ENTRE filas.
        if total <= self.FULL - self._heading_h():
            self.ensure(total)
        else:
            self.ensure(hh + sum(heights[:3]) + 6)
        draw_row(head, True)
        for cells, h in zip(body, heights):
            if not self._dry and self.y + h > BOTTOM:
                self.add_page()
                self.text(M, self.y + 7, "(continuación)", 7, False, MUTED)
                self.y += 11
                draw_row(head, True)
            draw_row(cells)
        self.y += 6

    # ----------------------------------------------------------- fotos
    def photo(self, src, x, y, w, h, caption: str | None = None, name: str | None = None) -> float:
        """Foto (completa, sobre fondo claro) con leyenda opcional. Devuelve el alto usado."""
        if not src or not self.image(src, x, y, w, h, mode="contain", radius=4, name=name):
            self.rect(x, y, w, h, fill=CHIP, radius=4)
            self.text(x + w / 2, y + h / 2 + 3, "Sin foto", 8, False, MUTED, "center")
        if caption:
            self.text(x, y + h + 10, self.fit(caption.upper(), w, 7, True), 7, True, MUTED)
            return h + 14
        return h

    def gallery(self, items: list[dict], cols: int = 4, ratio: float = .75, size: float = 7.6):
        """items: {src, caption, when}. Fotos en grilla con leyenda (2 líneas máx.)."""
        gap = 8
        w = (CW - gap * (cols - 1)) / cols
        h = w * ratio
        rows = []
        for i in range(0, len(items), cols):
            row = items[i:i + cols]
            caps = [self.wrap(it.get("caption") or "", w, size)[:2] for it in row]
            extra = max(len(c) for c in caps) * size * 1.25 + (11 if any(it.get("when") for it in row) else 0)
            rows.append((row, caps, extra))
        total = sum(h + extra + 10 for _r, _c, extra in rows)
        if total <= self.FULL - self._heading_h():
            self.ensure(total)          # la galería completa en una sola hoja
        for row, caps, extra in rows:
            self.ensure(h + extra + 10)   # si es más larga que una hoja: corta entre filas
            for j, it in enumerate(row):
                x = M + j * (w + gap)
                self.photo(it.get("src"), x, self.y, w, h)
                ty = self.y + h + size + 3
                for line in caps[j]:
                    self.text(x, ty, line, size, False, INK)
                    ty += size * 1.25
                if it.get("when"):
                    self.text(x, ty, self.fit(it["when"], w, 7), 7, False, MUTED)
            self.y += h + extra + 10

    # --------------------------------------------------------- gráfico
    def chart(self, raw: dict, h: float = 220, title: str | None = None):
        """BBCH (0-99) vs. semana: variedades seleccionadas en color, el resto en gris."""
        if not raw:
            return
        self.ensure(h + 40)
        x0, y0 = M + 34, self.y + 6
        w, hh = CW - 34 - 70, h - 28
        wmin, wmax = raw["wmin"], max(raw["wmax"], raw["wmin"] + 1)
        labels = raw.get("labels", {})

        def X(wk):
            return x0 + (wk - wmin) / (wmax - wmin) * w

        from reporter import flori_axis
        axis = raw.get("axis") or flori_axis()

        def Y(code):   # código BBCH o promedio de repeticiones (float)
            return y0 + (1 - axis.frac(code)) * hh

        for i, (lo, hi, name) in enumerate(axis.bands()):
            top, bot = Y(min(hi + .5, axis.hi)), Y(max(lo - .5, axis.lo))
            self.rect(x0, top, w, bot - top, fill="#f4f2ea" if i % 2 else "#faf8f2")
            self.text(x0 - 4, (top + bot) / 2 + 2.5, name, 6, False, MUTED, "right")
        self.line(x0, y0 + hh, x0 + w, y0 + hh, MUTED, .6)
        span = wmax - wmin
        step = 1 if span <= 14 else (2 if span <= 28 else 4)
        for wk in range(int(wmin), int(math.ceil(wmax)) + 1, step):
            self.text(X(wk), y0 + hh + 10, f"S{labels.get(wk, labels.get(str(wk), wk))}", 6.5, False,
                      MUTED, "center")
        sel = raw.get("sel", [])
        ordered = sorted(raw["series"], key=lambda s_: s_["id"] in sel)
        ends = []
        for s_ in ordered:
            pts = sorted(s_["points"])
            if not pts:
                continue
            on = s_["id"] in sel
            color = SERIES[sel.index(s_["id"]) % len(SERIES)] if on else CONTEXT
            self.polyline([(X(a), Y(b)) for a, b in pts], color, 1.8 if on else .8)
            if on:
                for a, b in pts:
                    self.circle(X(a), Y(b), 2.2, fill=color)
                ends.append((Y(pts[-1][1]), X(pts[-1][0]), s_["name"], color))
        last_y = -99
        for ey, ex, name, color in sorted(ends):
            ey = max(ey, last_y + 9)
            self.text(min(ex + 5, x0 + w + 4), ey + 2.5, self.fit(name, 64, 7, True), 7, True, color)
            last_y = ey
        self.y += h + 4
        if raw.get("note") or any(s_["id"] in sel for s_ in raw["series"]):
            self.text(M, self.y, raw.get("note") or
                      "En color: variedades destacadas · en gris: el resto de las variedades.", 7, False, MUTED)
            self.y += 6

    def spark(self, x, y, w, h, pts, wmin, wmax, color=OLIVE):
        if not pts:
            return
        wmax = max(wmax, wmin + 1)
        from reporter import flori_axis
        axis = flori_axis()
        coords = [(x + (a - wmin) / (wmax - wmin) * w, y + (1 - axis.frac(b)) * h)
                  for a, b in sorted(pts)]
        self.polyline(coords, color, 1.1)
        self.circle(*coords[-1], 1.6, fill=color)

    # ---------------------------------------------------------- bloques
    def heatmap(self, heat: list[dict], weeks: list[dict], per_table: int = 16, label: str = "Variedad"):
        for i in range(0, max(1, len(weeks)), per_table):
            chunk = weeks[i:i + per_table]
            headers = [label] + [ph.week_short(w) for w in chunk]
            rows = []
            for r in heat:
                row = [{"text": r["variety"]["name"], "bold": True}]
                for c in r["cells"][i:i + per_table]:
                    if c["code"] is None:
                        row.append({"text": "·", "color": MUTED})
                    else:
                        fill, fg = seq_color(c["code"])
                        row.append({"text": f"{ph.code_str(c['code'])}", "fill": fill, "color": fg, "bold": True})
                rows.append(row)
            self.table(headers, rows, [3.4] + [1] * len(chunk), 7.6, ["left"] + ["center"] * len(chunk))

    def measures(self, measures: list[dict], show_week: bool = False, show_variety: bool = True):
        for m in measures:
            self.keep(lambda m=m: self._measure(m, show_week, show_variety))

    def _measure(self, m: dict, show_week: bool, show_variety: bool):
        if True:
            self.ensure(40)
            self.y += 10
            self.text(M, self.y, m["name"], 11, True, INK)
            kind = "Planilla" if m["kind"] == "table" else "Imágenes"
            self.text(M + self.width(m["name"], 11, True) + 6, self.y, f"· {kind}", 8.5, False, MUTED)
            self.y += 8
            if m["kind"] == "table":
                headers = (["Semana"] if show_week else []) + (["Variedad"] if show_variety else []) \
                    + list(m["columns"])
                rows = [([r["week"]] if show_week else []) + ([r["variety"]] if show_variety else [])
                        + [str(v) for v in r["values"]] for r in m["rows"]]
                widths = ([1] if show_week else []) + ([1.6] if show_variety else []) + [1.4] * len(m["columns"])
                self.table(headers, rows, widths, 8)
            else:
                self.gallery(m["pics"], cols=4)

    def ai_geo_notes(self, item: dict, x: float, w: float):
        if item.get("ai_code") is not None:
            t = f"Sugerencia IA: BBCH {ph.code_str(item['ai_code'])}"
            if item.get("ai_conf") is not None:
                t += f" ({round(item['ai_conf'] * 100)} % conf.)"
            if item.get("ai_accepted") == 1:
                t += " · aceptada"
            elif item.get("ai_accepted") == 0:
                t += " · corregida"
            self.para(t, 8, INK2, x=x, w=w)
        geo = item.get("geo")
        if geo:
            t = f"Ubicación: {geo['text']}" + (f" · ±{round(geo['acc'])} m" if geo.get("acc") else "")
            self.para(t + "  (ver mapa)", 8, "#3e6a8a", x=x, w=w)
            self.link(x, self.y - 10, min(w, self.width(t + "  (ver mapa)", 8) + 2), 11, geo["link"])
        if item.get("notes"):
            self.y += 2
            self.para(item["notes"], 8.6, INK, x=x, w=w)


# ===========================================================================
# Informes
# ===========================================================================
def _doc(ctx, meta, names, num) -> Report:
    r = Report(ctx["title"], ctx.get("subtitle", ""), meta, ctx["generated"], names, num)
    r.plain = bool(ctx.get("plain"))
    r.no_date = not ctx.get("generated")      # sin fecha: tampoco en las propiedades del PDF
    if r.plain:
        r.author = ""
    r.start()
    return r


def weekly(ctx: dict, names: dict, num=None) -> Report:
    cards, st = ctx["cards"], ctx["stats"]
    sec = ctx.get("sec")
    if sec is None:      # contexto antiguo (sin configuración): el informe de siempre
        sec = {"bbch_table", "photos", "notes", "ai", "attachments", "gps", "measures"}
    num = num or (lambda x, d=1: "—" if x in (None, "") else str(x))
    r = _doc(ctx, [f"{st['done']}/{st['varieties']} variedades con estado BBCH", f"{st['photos']} fotos"],
             names, num)
    if ctx.get("summary"):
        r.h2("Resumen ejecutivo")
        for line in ctx["summary"]:
            lines = r.wrap(line, CW - 14, 9.4)
            r.ensure(len(lines) * 12.5 + 4)
            r.circle(M + 3, r.y + 6.5, 1.8, fill=OLIVE)
            for k, ln in enumerate(lines):
                r.text(M + 12, r.y + 10, ln, 9.4, False, INK)
                r.y += 12.5
            r.y += 3
    if "bbch_table" in sec:
        r.h2("Resumen inter-varietal")
        rows = []
        for c in cards:
            n = c.get("n_photos")
            if n is None:
                n = (1 if c["img"]["canopy"] else 0) + (1 if c["img"]["detail"] else 0) + len(c.get("extras") or [])
            row = [{"text": c["variety"]["name"], "bold": True},
                   ph.bbch_label(c["code"], names) if c["code"] is not None else "Sin estado",
                   {"text": macro_name(c["code"]) or "—", "color": MUTED}, str(n)]
            if "ai" in sec:
                ia = "—"
                if c.get("ai_code") is not None:
                    ia = f"BBCH {ph.code_str(c['ai_code'])}" + {1: " · aceptada", 0: " · corregida"}.get(
                        c.get("ai_accepted"), "")
                row.append({"text": ia, "color": MUTED})
            rows.append(row)
        heads = ["Variedad", "Estado fenológico", "Estadio principal", "Fotos"] + (["IA"] if "ai" in sec else [])
        r.table(heads, rows, [2.2, 3.6, 2.4, .8] + ([1.8] if "ai" in sec else []),
                aligns=["left", "left", "left", "center", "left"][:len(heads)])
    if ctx.get("change"):
        prev = ctx["prev"]
        r.h2("Cambio respecto de la semana anterior",
             f"Estado BBCH de {ph.week_short(prev)} y de esta semana; la diferencia en unidades BBCH.")
        rows = []
        for c in ctx["change"]:
            d = c["delta"]
            cell = ({"text": "—", "color": MUTED} if d is None else
                    {"text": f"+{num(d)}", "color": BERRY, "bold": True} if d > 0 else
                    {"text": f"{num(d)}", "color": "#3e6a8a", "bold": True} if d < 0 else "= 0")
            rows.append([{"text": c["variety"]["name"], "bold": True},
                         ph.bbch_label(c["before"], names) if c["before"] is not None else {"text": "—", "color": MUTED},
                         ph.bbch_label(c["now"], names) if c["now"] is not None else {"text": "—", "color": MUTED},
                         cell])
        r.table(["Variedad", ph.week_short(prev), "Esta semana", "Cambio"], rows, [2.2, 3.2, 3.2, 1.2],
                aligns=["left", "left", "left", "center"])
    if "missing" in sec and ctx.get("missing"):
        r.h2("Variedades sin registro", "Lo que falta para dar por completo el registro de la semana.")
        r.table(["Variedad", "Falta"], [[{"text": m["variety"]["name"], "bold": True}, {"text": m["what"], "color": BERRY}]
                                        for m in ctx["missing"]], [3, 5])

    if "photos" in sec:
        _photo_cards(r, ctx, sec)
    if ctx.get("measures"):
        r.h2("Mediciones de la semana")
        r.measures(ctx["measures"])
    _progress(r, ctx.get("progress"))
    if ctx.get("evo"):
        _evo(r, ctx["evo"], names, sec)
    _primo(r, ctx.get("primo"))
    if ctx.get("trial"):
        _trial(r, ctx["trial"], names)
    if ctx.get("parcels"):
        _parcels(r, ctx["parcels"])
    sc = ctx.get("scout")
    if sc and sc.get("groups"):
        r.h2("Plagas y enfermedades (AeonScout)", "Registros de AeonScout de esta semana en este ensayo o predio.")
        for g in sc["groups"]:
            r.ensure(40)
            r.y += 10
            r.text(M, r.y, f"{g['name']} · {len(g['records'])}", 10.5, True, INK)
            r.y += 6
            for rec in g["records"]:
                def item(rec=rec):
                    top = r.y
                    r.photo(rec.get("src"), M, top, 72, 54)
                    x = M + 82
                    r.text(x, top + 11, r.fit(rec["species"] + (f"  ({rec['scientific']})" if rec.get("scientific") else ""),
                                              CW - 82, 9.4, True), 9.4, True, INK)
                    meta = " · ".join(v for v in (rec["when"], rec.get("sector"), rec.get("stage"), rec.get("organ"),
                                                  rec.get("abundance")) if v)
                    r.text(x, top + 24, r.fit(meta, CW - 82, 7.8), 7.8, False, MUTED)
                    for k, ln in enumerate(r.wrap(rec.get("notes") or "", CW - 82, 8)[:2]):
                        r.text(x, top + 36 + k * 10, ln, 8, False, INK2)
                    r.y = top + 60
                r.keep(item)
    y = ctx.get("yields")
    if y and y.get("rows"):
        r.h2("Rendimiento estimado",
             "Estimaciones de la temporada hasta esta semana"
             + (f" · promedio {num(y['mean'])} t/ha" if y.get("mean") is not None else "")
             + ". «Conteo real» corrige la estimación por foto con frutos contados en planta.")
        if y.get("map"):
            _map(r, y["map"], "Color por t/ha: rojo = menos, verde = más · ● foto · ◆ foto + conteo real",
                 legend=y["map"].get("legend"))
        r.table(["Fecha", "Sector", "Tipo", "Fotos", "t/ha (foto)", "t/ha (real)"],
                [[rr["when"], rr["sector"], "Foto + conteo real" if rr["kind"] == "real" else "Foto",
                  str(rr["photos"]), num(rr["photo_t"]), num(rr["real_t"])] for rr in y["rows"]],
                [1.4, 3.4, 1.8, .8, 1.2, 1.2], 8, ["left", "left", "left", "center", "center", "center"])
    if ctx.get("notebook"):
        r.h2("Cuaderno de campo de la semana")
        for d in ctx["notebook"]:
            r.ensure(40)
            r.y += 12
            r.text(M, r.y, d["day"], 10.5, True, INK)
            r.y += 4
            if d["text"]:
                for para in d["text"].split("\n"):
                    r.para(para or " ", 9, INK)
            if d["pics"]:
                r.y += 4
                _gallery_at(r, d["pics"], M, CW, cols=4)
    if ctx.get("smap"):
        r.h2("Mapa de los muestreos")
        kinds = ctx["smap"].get("kinds") or []
        cap = " · ".join(t for k, t in (("pheno", "azul = fenología"), ("scout", "burdeo = AeonScout"),
                                        ("yield", "negro = rendimiento")) if k in kinds)
        _map(r, ctx["smap"], cap)
    w = ctx["week"]
    iso_w, iso_y = ph.iso_week(w["start_date"])
    r.attach(WEEKLY_DATA, json.dumps({
        "app": "AeonCrop", "kind": "weekly", "season": w["season"], "week_number": w["week_number"],
        "start_date": w["start_date"], "iso_week": iso_w, "iso_year": iso_y, "cards": [
            {"name": c["variety"]["name"], "code": c["variety"].get("code") or "", "bbch": c["code"],
             "notes": c.get("raw_notes", c.get("notes")) or "", "photos": ctx.get("_names", {}).get(i, {})}
            for i, c in enumerate(cards)],
    }, ensure_ascii=False).encode("utf-8"), "application/json")
    return r


MAP_COLORS = {"pheno": "#2a78d6", "scout": BERRY, "yield": INK, "foto": INK, "real": INK}


def _map(r: Report, m: dict, caption: str = "", legend=None, max_h: float = 330):
    """Plano del predio (o puntos en metros) con sectores pintados y puntos."""
    W, H = m["w"], m["h"]
    k = min(CW / W, max_h / H)
    w, h = W * k, H * k
    r.ensure(h + 26)
    x0, y0 = M + (CW - w) / 2, r.y + 4
    r.rect(x0, y0, w, h, fill=PAPER, stroke=RULE, radius=4)
    for p in m["polys"]:
        ring = p["ring"]
        pts = [(x0 + ring[i] * k, y0 + (H - ring[i + 1]) * k) for i in range(0, len(ring) - 1, 2)]
        r.polygon(pts, fill=p["fill"] or "#eef0e6", stroke=MUTED, lw=.4)
    for p in m["points"]:
        cx, cy = x0 + p["x"] * k, y0 + (H - p["y"]) * k
        col = MAP_COLORS.get(p["kind"], INK)
        if p["kind"] == "real":
            r.polygon([(cx, cy - 4), (cx + 4, cy), (cx, cy + 4), (cx - 4, cy)], fill="#ffffff", stroke=col, lw=1.2)
        else:
            r.circle(cx, cy, 2.8, fill=col, stroke="#ffffff", lw=.8)
    for lb in m.get("labels") or []:        # t/ha de cada sector, sobre los puntos con fondo claro
        tx, ty = x0 + lb["x"] * k, y0 + (H - lb["y"]) * k
        tw = r.width(lb["text"], 6.6, True)
        r.rect(tx - tw / 2 - 2, ty - 4.5, tw + 4, 9, fill="#ffffff", radius=2)
        r.text(tx, ty + 2.4, lb["text"], 6.6, True, INK, "center")
    r.y = y0 + h + 12
    if caption:
        r.text(M, r.y, r.fit(caption, CW, 7.6), 7.6, False, MUTED)
        r.y += 8


PRIMO_INK = "#A8184A"


def _len(v) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _primo_line(r: Report, p: dict, x: float, w: float):
    """En la tarjeta semanal: foto chica + BBCH y largos de la primocaña (opcional)."""
    st = p.get("stats")
    lines = ["Primocaña" + (f" · {ph.bbch_label(p['code'], r.names)}" if p.get("code") is not None else "")]
    if st:
        lines.append(f"Largo: n = {st['n']} · promedio {_len(st['mean'])} cm · máx. {_len(st['max'])} cm")
    if p.get("notes"):
        lines.append(p["notes"][:140])
    img = 52 if p.get("src") else 0
    h = max(img * .75, 12 * len(lines)) + 10
    r.rect(x, r.y, w, h, fill="#FBE6EC", radius=4)
    r.rect(x, r.y, 2.5, h, fill=PRIMO_INK)
    if img:
        r.image(p["src"], x + 8, r.y + 5, img, img * .75, radius=3)
    tx = x + 10 + (img + 8 if img else 0)
    for i, t in enumerate(lines):
        r.text(tx, r.y + 14 + i * 12, r.fit(t, w - (tx - x) - 6, 8.2, i == 0), 8.2, i == 0,
               PRIMO_INK if i == 0 else INK2)
    r.y += h + 6


def _primo(r: Report, primo: dict | None):
    """Sección primocaña: gráfico (eje desde BBCH 30) y tabla de largos. Solo si hay datos."""
    if not primo:
        return
    r.h2("Primocaña · brotes del año",
         "Registro opcional, aparte de la floricaña (caña de la temporada pasada). Escala BBCH desde 30.")
    if primo.get("compare"):
        r.chart(primo["compare"]["raw"])
    if primo.get("rows"):
        weeks = primo["weeks"]
        r.y += 4
        r.para("Largo de primocañas (cm): promedio / máximo de las medidas de cada semana (n = cantidad).",
               8.4, MUTED)
        r.table(["Variedad"] + [ph.week_short(w) for w in weeks] + ["Máx. temporada"],
                [[{"text": rr["variety"]["name"], "bold": True}]
                 + [f"{_len(c['mean'])} / {_len(c['max'])} (n={c['n']})" if c else {"text": "—", "color": MUTED}
                    for c in rr["cells"]]
                 + [{"text": f"{_len(rr['season_max'])} cm" if rr["season_max"] else "—", "bold": True}]
                 for rr in primo["rows"]],
                [2.2] + [1.4] * len(weeks) + [1.3], 7.4, ["left"] + ["center"] * (len(weeks) + 1))


def _photo_cards(r: Report, ctx: dict, sec):
    cards = ctx["cards"]
    size = ctx.get("photo_size") or "normal"
    r.h2("Registro fotográfico por variedad",
         "Foto general de canopia y foto de detalle, con el estado fenológico asignado"
         + (" y las observaciones técnicas." if "notes" in sec else "."))
    large = size == "large"
    pw = (CW - 24) if large else (CW - 24 - 10) / 2
    ph_h = pw * (.62 if large else .42 if size == "compact" else .6)

    def draw_card(i, c):
        photos = [(k, lab) for k, lab in (("canopy", "Canopia"), ("detail", "Detalle")) if c["img"][k]]
        att = c.get("attachments") or []
        top, page = r.y, r._page
        x = M + 12
        r.y += 18
        r.text(x, r.y, c["variety"]["name"], 12, True, INK)
        if c["variety"].get("code"):
            r.text(M + CW - 12, r.y, c["variety"]["code"], 8.5, True, OLIVE, "right")
        r.y += 8
        names_map = {}
        if photos:
            for j, (k, lab) in enumerate(photos):
                name = f"V{i}{k[0]}"
                if large:
                    r.photo(c["img"][k], x, r.y, pw, ph_h, lab, name=name)
                    r.y += ph_h + 16
                else:
                    r.photo(c["img"][k], x + j * (pw + 10), r.y, pw, ph_h, lab, name=name)
                names_map[k] = name
            if not large:
                r.y += ph_h + 16
        elif ctx.get("photo_mode") != "none":
            r.rect(x, r.y, CW - 24, 18, fill=CHIP, radius=4)
            r.text(x + 6, r.y + 12, "Sin fotos", 8, False, MUTED)
            r.y += 24
        extras = c.get("extras") or []
        if extras:
            for j, src in enumerate(extras[:9]):
                r.image(src, x + j * 52, r.y, 46, 46, radius=3)
            r.y += 52
        r.chip(x, r.y, c["code"], CW - 24)
        r.y += 20
        if c.get("primo"):
            _primo_line(r, c["primo"], x, CW - 24)
        r.ai_geo_notes(c, x, CW - 24)
        if att:
            r.y += 6
            _gallery_at(r, att, x, CW - 24, cols=4)
        r.y += 8
        if r._page == page:      # marco de la tarjeta (si no se cortó entre hojas)
            r.rect(M, top, CW, r.y - top, stroke=RULE, lw=.8, radius=6)
        r.y += 10
        return names_map

    for i, c in enumerate(cards):
        ctx.setdefault("_names", {})[i] = r.keep(lambda i=i, c=c: draw_card(i, c))   # la tarjeta entera en una hoja


def _gallery_at(r: Report, items, x, width, cols=4):
    """Galería dentro de una tarjeta (con sangría)."""
    gap = 8
    w = (width - gap * (cols - 1)) / cols
    h = w * .75
    for i in range(0, len(items), cols):
        row = items[i:i + cols]
        caps = [r.wrap(it.get("caption") or "", w, 7.4)[:2] for it in row]
        extra = max(len(cp) for cp in caps) * 9.3
        r.ensure(h + extra + 8)
        for j, it in enumerate(row):
            xx = x + j * (w + gap)
            r.photo(it.get("src"), xx, r.y, w, h)
            ty = r.y + h + 10
            for line in caps[j]:
                r.text(xx, ty, line, 7.4, False, INK)
                ty += 9.3
        r.y += h + extra + 8


def _progress(r: Report, progress: list[dict]):
    """Mediciones resumidas: una tabla por variable (filas = variedad o sector, columnas =
    promedio de cada semana, y el avance entre la primera y la última)."""
    if not progress:
        return
    r.h2("Mediciones · avance semanal",
         "Promedio de cada semana por variedad o sector. Avance = última semana − primera. El detalle "
         "de cada registro está en el informe semanal y en el Excel de mediciones.")
    for p in progress:
        head = [p.get("who", "Variedad")] + p["weeks"] + (["Avance"] if p["advance"] else [])
        widths = [2.6] + [1] * len(p["weeks"]) + ([1.2] if p["advance"] else [])
        rows = [[{"text": row[0], "bold": True}] + row[1:] for row in p["rows"]]
        if not rows:
            continue

        def block(p=p, head=head, widths=widths, rows=rows):
            r.ensure(40)
            r.y += 8
            r.text(M, r.y, f"{p['name']} · {p['variable']}", 9.6, True, INK)
            r.y += 6
            r.table(head, rows, widths, 7.6, ["left"] + ["center"] * (len(head) - 1))
        r.keep(block)


def period(ctx: dict, names: dict, num=None) -> Report:
    r = _doc(ctx, [f"{len(ctx['weeks'])} semanas", f"{len(ctx['strips'])} variedades"], names, num)
    r.h2("Avance fenológico por semana",
         "Código BBCH registrado para cada variedad y semana. El tono se oscurece a medida que avanza "
         "el ciclo (yema → hoja → flor → fruto → maduración).")
    r.heatmap(ctx["heat"], ctx["weeks"])
    if ctx.get("compare"):
        r.h2("Estado BBCH por semana")
        r.chart(ctx["compare"]["raw"])
    r.h2("Evolución por variedad", "Fotos de cada semana: general arriba y detalle abajo (según lo "
                                    "elegido en Informes).")
    cols, gap = 6, 6
    w = (CW - gap * (cols - 1)) / cols
    h = w * .75
    def draw_strip(s):
        r.ensure(30 + h * 2 + 27)
        r.y += 14
        r.text(M, r.y, s["variety"]["name"], 11, True, INK)
        if s["first"] is not None:
            t = f"BBCH {ph.code_str(s['first'])} → {ph.code_str(s['last'])}" + (
                f" · avance {s['advance']} unidades BBCH" if s["advance"] is not None else "")
        else:
            t = "Sin registros en el período"
        r.text(M + CW, r.y, t, 8, False, MUTED, "right")
        r.y += 6
        tiles = s["tiles"]
        for i in range(0, len(tiles), cols):
            row = tiles[i:i + cols]
            # Con general y detalle (Full), cada semana lleva las dos: general arriba.
            kinds = [k for k in ("canopy", "detail") if any(t["img"].get(k) for t in row)] or ["detail"]
            hh = h * len(kinds) + 3 * (len(kinds) - 1)
            r.ensure(hh + 24)
            for j, t in enumerate(row):
                x = M + j * (w + gap)
                for n, k in enumerate(kinds):
                    r.photo(t["img"].get(k), x, r.y + n * (h + 3), w, h)
                lab = t["week"]["label"].replace("Semana del ", "")
                r.text(x, r.y + hh + 9, r.fit(f"{ph.week_short(t['week'])} · {lab}", w, 6.8), 6.8, False, MUTED)
                r.text(x, r.y + hh + 18, f"BBCH {ph.code_str(t['code'])}" if t["code"] is not None else "—", 7.4,
                       True, INK if t["code"] is not None else MUTED)
            r.y += hh + 24

    for s in ctx["strips"]:
        r.keep(lambda s=s: draw_strip(s))   # la franja de cada variedad sin cortar
    _primo(r, ctx.get("primo"))
    _progress(r, ctx.get("progress"))
    return r


def variety(ctx: dict, names: dict, num=None) -> Report:
    v, m = ctx["variety"], ctx["metrics"]
    num = num or (lambda x: "—" if x in (None, "") else str(x))
    meta = ([f"Código: {v['code']}"] if v.get("code") else []) + [f"{len(ctx['timeline'])} semanas registradas"]
    r = _doc(ctx, meta, names, num)
    r.h2("Parámetros biométricos y productivos")
    stats = [("historical_yield", "Rendimiento histórico"), ("projected_yield", "Proyección temporada"),
             ("basal_canes", "Cañas basales"), ("laterals", "Laterales reproductivos")]
    bw = (CW - 3 * 8) / 4
    r.ensure(60)
    for i, (k, lab) in enumerate(stats):
        x = M + i * (bw + 8)
        r.rect(x, r.y, bw, 50, fill=PAPER, stroke=RULE, radius=5)
        val = num(m.get(k))
        r.text(x + 8, r.y + 22, val, 15, True, INK)
        r.text(x + 10 + r.width(val, 15, True), r.y + 22, r.fit(m.get(f"{k}_unit") or "", bw - 20 - r.width(val, 15, True), 7.5), 7.5, False, MUTED)
        r.text(x + 8, r.y + 40, r.fit(lab, bw - 12, 7.5), 7.5, False, INK2)
    r.y += 58
    if m.get("historical_note"):
        r.para(f"Nota rendimiento histórico: {m['historical_note']}", 8, MUTED)
    if ctx.get("custom"):
        r.y += 4
        r.table(["Parámetro adicional", "Valor", "Unidad"],
                [[f["key"], {"text": f["value"], "bold": True}, {"text": f["unit"], "color": MUTED}]
                 for f in ctx["custom"]], [3, 2, 1.5])
    if ctx.get("attachments"):
        r.h2("Fotos adjuntas generales")
        r.gallery(ctx["attachments"], cols=4)

    r.h2("Progresión fenológica")
    timeline = ctx["timeline"]
    if ctx.get("compare"):
        r.chart(ctx["compare"]["raw"])
    else:
        pts = [(t["week_number"], t["code"]) for t in timeline if t["code"] is not None]
        if pts:
            lo = min(p[0] for p in pts)
            hi = max(max(p[0] for p in pts), lo + 1)
            labels = {t["week_number"]: ph.week_of_year(t) for t in timeline}
            r.chart({"series": [{"id": v["id"], "name": v["name"], "points": pts}], "sel": [v["id"]],
                     "wmin": lo, "wmax": hi, "labels": labels})
    if any(t["code"] is not None for t in timeline):
        r.table([f"{name} (>= {ph.code_str(code)})" for code, name in [(mm["code"], mm["name"]) for mm in ctx["milestones"]]],
                [[f"Semana {mm['week']}" if mm["week"] else {"text": "—", "color": MUTED}
                  for mm in ctx["milestones"]]], [1] * len(ctx["milestones"]), 7.6,
                ["center"] * len(ctx["milestones"]))
    else:
        r.para("Aún no hay estados BBCH registrados para esta variedad.", 9, MUTED)

    _primo(r, ctx.get("primo"))
    r.h2("Timeline de brotación a cosecha")
    lw = 92
    pw = (CW - lw - 12 - 8) / 2
    ph_h = pw * .72
    def draw_week(t):
        photos = [(k, lab) for k, lab in (("canopy", "Canopia"), ("detail", "Detalle")) if t["img"][k]]
        top = r.y + 4
        r.y = top
        r.text(M, top + 10, ph.week_title(t["start_date"]), 8.5, True, INK)
        for k, line in enumerate(r.wrap(t["week_label"], lw - 4, 7.5)[:3]):
            r.text(M, top + 21 + k * 9.5, line, 7.5, False, MUTED)
        x = M + lw + 12
        if photos:
            for j, (k, lab) in enumerate(photos):
                r.photo(t["img"][k], x + j * (pw + 8), r.y, pw, ph_h, lab)
            r.y += ph_h + 16
        r.chip(x, r.y, t["code"], CW - lw - 12)
        r.y += 20
        r.ai_geo_notes(t, x, CW - lw - 12)
        if t.get("attachments"):
            r.y += 4
            _gallery_at(r, t["attachments"], x, CW - lw - 12, cols=3)
        r.y += 6
        r.line(M, r.y, M + CW, r.y, RULE, .5)

    for t in timeline:
        r.keep(lambda t=t: draw_week(t))   # cada semana completa en una hoja
    if not timeline:
        r.para("Sin registros.", 9, MUTED)
    if ctx.get("measures"):
        r.h2("Mediciones")
        r.measures(ctx["measures"], show_week=True, show_variety=False)
    return r


def matrix(ctx: dict, names: dict, num=None) -> Report:
    rows, weeks = ctx["rows"], ctx["weeks"]
    r = _doc(ctx, [f"{len(rows)} variedades", f"{len(weeks)} semanas"], names, num)
    _evo(r, ctx, names, EVO)
    _primo(r, ctx.get("primo"))
    _progress(r, ctx.get("progress"))
    return r


EVO = ("matrix", "chart", "precocity", "milestones", "gallery")


def _evo(r: Report, ctx: dict, names: dict, sec):
    """Matriz, gráfico, precocidad, hitos y galería paralela (matriz y semanal)."""
    rows, weeks = ctx["rows"], ctx["weeks"]
    if "matrix" in sec:
        r.h2("Matriz fenológica", "Estado BBCH por variedad (filas) y semana de muestreo (columnas).")
        r.heatmap(ctx["heat"], weeks)
    if ctx.get("compare") and "chart" in sec:
        r.h2("Estado BBCH por semana")
        r.chart(ctx["compare"]["raw"])
    max_abs = ctx.get("max_abs") or 1.0
    wmin = weeks[0]["week_number"] if weeks else 0
    wmax = weeks[-1]["week_number"] if weeks else 1

    def bar(delta):
        def draw(doc, x, y, w, h):
            mid, cy = x + (w - 34) / 2 + 2, y + h / 2
            doc.line(x + 4, cy, x + w - 34, cy, RULE, 3)
            doc.line(mid, y + 4, mid, y + h - 4, MUTED, .6)
            span = abs(delta) / max_abs * ((w - 38) / 2)
            doc.rect(mid if delta >= 0 else mid - span, cy - 3, span, 6,
                     fill=BERRY if delta >= 0 else "#3e6a8a", radius=2)
            doc.text(x + w - 4, cy + 3, f"{delta:+.1f}", 8, True, INK, "right")
        return {"draw": draw, "h": 18}

    def spark(pts):
        return {"draw": lambda doc, x, y, w, h: doc.spark(x + 4, y + 3, w - 8, h - 6, pts, wmin, wmax),
                "h": 18}

    rank_rows = [[{"text": str(i + 1), "color": MUTED}, {"text": rr["variety"]["name"], "bold": True},
                  bar(rr["delta"]), ph.bbch_label(rr["last"], names) if rr["last"] is not None else "—",
                  spark(rr.get("pts") or [])] for i, rr in enumerate(ctx["ranking"])]
    if "precocity" in sec:
        r.h2("Precocidad relativa",
             "Diferencia media, en unidades BBCH, entre cada variedad y el promedio de todas las variedades "
             "en las mismas semanas. Positivo = adelantada; negativo = tardía.")
        if rank_rows:
            r.table(["#", "Variedad", "Dif. BBCH vs. promedio", "Último estado", "Trayectoria"], rank_rows,
                    [.4, 2, 2.6, 3, 1.6], 8)
        else:
            r.para("Se necesitan al menos dos variedades registradas en una misma semana.", 9, MUTED)
    ms = ctx["milestones"]
    if "milestones" in sec:
        r.h2("Hitos fenológicos", "Primera semana en que cada variedad alcanzó (o superó) el estado indicado.")
        r.table(["Variedad"] + [f"{name} (>= {ph.code_str(code)})" for code, name in ms],
                [[{"text": rr["variety"]["name"], "bold": True}]
                 + [f"S{h}" if h else {"text": "—", "color": MUTED} for h in rr["hits"]] for rr in rows],
                [2.2] + [1] * len(ms), 7.6, ["left"] + ["center"] * len(ms))
    if "gallery" not in sec:
        return
    r.h2(f"Galería paralela ({ctx.get('gallery_label') or 'fotos de detalle'})")
    cols, gap = 8, 5
    w = (CW - gap * (cols - 1)) / cols
    h = w * .75
    def draw_gallery(rr):
        r.ensure(16 + h + 14)
        r.y += 12
        r.text(M, r.y, rr["variety"]["name"], 9.5, True, INK)
        r.y += 5
        gal = rr["gallery"]
        for i in range(0, len(gal), cols):
            r.ensure(h + 14)
            for j, g in enumerate(gal[i:i + cols]):
                x = M + j * (w + gap)
                r.photo(g["src"], x, r.y, w, h)
                cap = ph.week_short(g["week"]) + (f" · {ph.code_str(g['code'])}" if g["code"] is not None else "")
                r.text(x, r.y + h + 8, cap, 6.6, False, MUTED)
            r.y += h + 13

    for rr in rows:
        r.keep(lambda rr=rr: draw_gallery(rr))


def treatments(ctx: dict, names: dict, num=None) -> Report:
    weeks, rows = ctx["weeks"], ctx["rows"]
    r = _doc(ctx, [f"{ctx['n_t']} tratamientos", f"{ctx['n_r']} repeticiones", f"{len(weeks)} semanas"],
             names, num)
    _trial(r, ctx, names)
    _parcels(r, ctx)
    return r


def _trial(r: Report, ctx: dict, names: dict):
    """Tratamientos, BBCH medio, ANOVA, precocidad, hitos y mediciones (también en el semanal)."""
    weeks, rows = ctx["weeks"], ctx["rows"]
    r.h2("Tratamientos")
    r.table(["Tratamiento", "Variedad", "Descripción", "Parcelas"],
            [[{"text": t["label"], "bold": True}, t.get("variety") or "—", t.get("description") or "—",
              ", ".join(p["name"] for p in t["parcels"])] for t in ctx["treatments"]], [1.5, 1.3, 2.6, 2.2], 8)

    if ctx.get("unified"):
        # Fenología unificada: ningún tratamiento la cambia; una sola fila para el ensayo.
        r.h2("Fenología del ensayo (unificada)",
             "En este ensayo ningún tratamiento cambia la fenología: el estado BBCH se registra en "
             "los puntos de fenología del ensayo. La comparación de tratamientos queda en las mediciones.")
        r.heatmap(ctx["heat"], weeks, label="Punto")
    else:
        r.h2("Estado BBCH medio por tratamiento",
             (ctx["unit_note"] + " " if ctx.get("unit_note") else "")
             + "Promedio de las repeticiones en cada semana. Letras distintas = diferencias significativas "
             "(LSD de Fisher, p < 0,05), solo en las semanas en que el ANOVA es significativo.")
        per = 12
        for i in range(0, max(1, len(weeks)), per):
            chunk = weeks[i:i + per]
            trows = []
            for row in rows:
                cells = [{"text": row["t"]["label"], "bold": True}]
                for c in row["cells"][i:i + per]:
                    if c["mean"] is None:
                        cells.append({"text": "·", "color": MUTED})
                    else:
                        fill, fg = seq_color(int(round(c["mean"])))
                        cells.append({"text": c["text"] + (f" {c['letter']}" if c["letter"] else ""),
                                      "fill": fill, "color": fg, "bold": True})
                trows.append(cells)
            r.table(["Tratamiento"] + [ph.week_short(w) for w in chunk], trows, [2.6] + [1] * len(chunk), 7.4,
                    ["left"] + ["center"] * len(chunk))
        if ctx.get("compare"):
            r.h2("Evolución BBCH por tratamiento")
            r.chart(ctx["compare"]["raw"])

        r.h2("ANOVA por semana",
             "Bloques completos al azar (repetición = bloque); si faltan parcelas, ANOVA de un factor. "
             "ns = sin diferencias; * p < 0,05; ** p < 0,01; *** p < 0,001.")
        if ctx["tests"]:
            r.table(["Semana", "F", "gl", "p", "CV", "LSD 5 %"],
                    [[ph.week_title(a["week"]), a["f"], a["df"], {"text": a["p"], "bold": True}, a["cv"], a["lsd"]]
                     for a in ctx["tests"]], [2.4, 1, 1, 1.3, 1, 1], 8)
        else:
            r.para("Se necesitan al menos dos tratamientos con repeticiones registradas en una misma semana.", 9, MUTED)

        r.h2("Precocidad relativa",
             "Diferencia media, en unidades BBCH, entre cada tratamiento y el promedio de todos los "
             "tratamientos en las mismas semanas. Positivo = adelantado; negativo = tardío.")
        max_abs = ctx.get("max_abs") or 1.0

        def bar(delta):
            def draw(doc, x, y, w, h):
                mid, cy = x + (w - 34) / 2 + 2, y + h / 2
                doc.line(x + 4, cy, x + w - 34, cy, RULE, 3)
                doc.line(mid, y + 4, mid, y + h - 4, MUTED, .6)
                span = abs(delta) / max_abs * ((w - 38) / 2)
                doc.rect(mid if delta >= 0 else mid - span, cy - 3, span, 6,
                         fill=BERRY if delta >= 0 else "#3e6a8a", radius=2)
                doc.text(x + w - 4, cy + 3, f"{delta:+.1f}", 8, True, INK, "right")
            return {"draw": draw, "h": 18}

        if ctx["ranking"]:
            r.table(["#", "Tratamiento", "Dif. BBCH vs. promedio", "Último BBCH medio"],
                    [[{"text": str(i + 1), "color": MUTED}, {"text": rr["t"]["label"], "bold": True},
                      bar(rr["delta"]), rr["last"]] for i, rr in enumerate(ctx["ranking"])], [.4, 2.4, 3, 1.4], 8)
        else:
            r.para("Sin datos suficientes.", 9, MUTED)

        if ctx["milestones"]:
            r.h2("Hitos fenológicos",
                 "Semana del año (promedio de las repeticiones) en que cada tratamiento alcanzó el estado; "
                 "entre paréntesis, cuántas repeticiones lo alcanzaron.")
            trts = ctx["treatments"]
            r.table(["Hito"] + [t["label"] for t in trts] + ["p"],
                    [[{"text": f"{m['name']} (>= {ph.code_str(m['code'])})", "bold": True}]
                     + [f"{c['text']} ({c['n']})" for c in m["cells"]] + [m["p"]] for m in ctx["milestones"]],
                    [2.4] + [1.3] * len(trts) + [1.1], 7.4, ["left"] + ["center"] * (len(trts) + 1))

    for m in ctx["measures"]:
        r.h2(m["name"], "Promedio ± error estándar de las repeticiones (las submuestras de una parcela "
                        "se promedian primero). Letras: LSD de Fisher, p < 0,05.")
        def block(b, m=m):
            r.ensure(50)
            r.y += 10
            r.text(M, r.y, ph.week_title(b["week"]), 10, True, INK)
            r.y += 6
            r.table(["Tratamiento"] + list(m["columns"]),
                    [[{"text": row["t"], "bold": True}] + list(row["values"]) for row in b["rows"]]
                    + [[{"text": "p (ANOVA)", "color": MUTED}] + [{"text": p, "color": MUTED} for p in b["p"]]],
                    [2] + [1.6] * len(m["columns"]), 7.8)

        for b in m["blocks"]:
            r.keep(lambda b=b: block(b))



def _parcels(r: Report, ctx: dict):
    if not ctx.get("unified"):
        r.h2("Detalle por parcela", "Código BBCH registrado en cada parcela (T = tratamiento, R = repetición).")
        r.heatmap(ctx["heat"], ctx["weeks"], label="Parcela")


def _gdd_temp_chart(r: Report, ctx: dict, h: float = 190):
    """Barras de T media diaria, línea de T base y curva de °C·día (y la temporada anterior)."""
    s, prev = ctx["res"]["series"], ctx["res"]["prev_series"]
    n = len(s.days)
    shown = prev.days[:n] if prev.days else []
    tmax = max(25, max(d["tmean"] for d in s.days) + 2)
    tmin = min(0, min(d["tmean"] for d in s.days) - 1)
    gtop = max(s.total, shown[-1]["acc"] if shown else 0)
    gmax = max(100, (int(gtop / 100) + 1) * 100)
    r.ensure(h + 24)
    x0, y0, w, hh = M + 26, r.y + 8, CW - 26 - 34, h - 26
    span = max(n - 1, 1)

    def X(i):
        return x0 + w * i / span

    def YT(t):
        return y0 + hh - hh * (t - tmin) / (tmax - tmin)

    def YG(g):
        return y0 + hh - hh * g / gmax
    for t in range(int(tmin // 5 * 5), int(tmax) + 1, 5):
        r.line(x0, YT(t), x0 + w, YT(t), "#ece8dc", .4)
        r.text(x0 - 4, YT(t) + 2.5, f"{t}°", 6.5, False, "#2E86C1", "right")
    bw = max(.6, w / max(n, 1) * .7)
    for i, d in enumerate(s.days):
        top, base = YT(max(d["tmean"], tmin)), YT(max(0, tmin))
        if d["filled"]:
            r.rect(X(i) - bw / 2, min(top, base), bw, abs(base - top), stroke="#7FB3D5", lw=.4)
        else:
            r.rect(X(i) - bw / 2, min(top, base), bw, abs(base - top),
                   fill="#7FB3D5" if d["gdd"] > 0 else "#C9D1D3")
    r.line(x0, YT(s.tbase), x0 + w, YT(s.tbase), INK2, .6, dash=(3, 2))
    r.text(x0 + w - 2, YT(s.tbase) - 3, f"T base {ctx['tbase_txt']} °C", 6.5, True, INK2, "right")
    if shown:
        pts = [(X(i), YG(d["acc"])) for i, d in enumerate(shown)]
        for a, b in zip(pts[::2], pts[1::2]):       # punteada
            r.line(a[0], a[1], b[0], b[1], MUTED, 1)
    r.polyline([(X(i), YG(d["acc"])) for i, d in enumerate(s.days)], "#B0124B", 1.8)
    step = max(50, gmax // 5 // 50 * 50)
    for g in range(0, gmax + 1, step):
        r.text(x0 + w + 4, YG(g) + 2.5, str(g), 6.5, False, "#B0124B")
    for i, d in enumerate(s.days):
        if d["day"].day in (1, 15):
            r.text(X(i), y0 + hh + 10, f"{d['day'].day}/{d['day'].month}", 6.5, False, MUTED, "center")
    r.y += h
    leg = [("#7FB3D5", "T media diaria (°C)"), ("#C9D1D3", "bajo la T base"), ("#B0124B", "°C·día acumulados")]
    if shown:
        leg.append((MUTED, "temporada anterior (misma fecha)"))
    _gdd_legend(r, leg)


def _gdd_legend(r: Report, items):
    x = M
    r.ensure(14)
    for color, label in items:
        lw = r.width(label, 7.2) + 22
        if x + lw > M + CW:
            x = M
            r.y += 11
        r.rect(x, r.y + 2, 9, 7, fill=color, radius=1.5)
        r.text(x + 12, r.y + 8.5, label, 7.2, False, INK2)
        x += lw
    r.y += 16


def _gdd_stage_chart(r: Report, ctx: dict, h: float = 210):
    import degree_days as gd
    units = ctx["res"]["units"]
    gtop = max([ctx["res"]["series"].total] + [p["gdd"] for u in units for p in u["points"] if p["gdd"] is not None])
    gmax = max(100, (int(gtop / 100) + 1) * 100)
    r.ensure(h + 30)
    x0, y0, w, hh = M + 26, r.y + 6, CW - 40, h - 30

    def X(g):
        return x0 + w * g / gmax

    def Y(v):
        return y0 + hh - hh * min(v, 90) / 90
    for b in range(0, 91, 10):
        r.line(x0, Y(b), x0 + w, Y(b), "#ece8dc", .4)
        r.text(x0 - 4, Y(b) + 2.5, str(b), 6.5, False, MUTED, "right")
    step = 100 if gmax <= 1000 else 200
    for g in range(0, gmax + 1, step):
        r.text(X(g), y0 + hh + 10, str(g), 6.5, False, MUTED, "center")
    r.text(x0 + w / 2, y0 + hh + 21, "Días grado acumulados desde el 1 de septiembre (°C·día)", 7, False, INK2, "center")
    for i, u in enumerate(units):
        col = gd.PALETTE[i % len(gd.PALETTE)]
        pts = [(X(p["gdd"]), Y(p["value"])) for p in u["points"] if p["gdd"] is not None]
        if len(pts) > 1:
            r.polyline(pts, col, 1.5)
        for p in pts:
            r.circle(*p, 1.9, fill=col)
    r.y += h
    _gdd_legend(r, [(row["color"], row["name"]) for row in ctx["d"]["rows"]])


def degree_days(ctx: dict, names: dict, num=None) -> Report:
    d = ctx["d"]
    r = _doc(ctx, [f"T base {ctx['tbase_txt']} °C", f"desde el {ctx['start_txt']}",
                   ("Open-Meteo (estimación)" if ctx["res"]["ref_days"] else "datos propios") + f" · {ctx['predio']}"],
              names, num)
    if d["kpis"]:
        n = len(d["kpis"])
        gap = 6
        bw = (CW - gap * (n - 1)) / n
        r.ensure(48)
        for i, (v, u, label) in enumerate(d["kpis"]):
            x = M + i * (bw + gap)
            r.rect(x, r.y, bw, 42, fill="#f6f3ec", radius=5)
            r.text(x + 7, r.y + 16, v, 13, True, BERRY)
            r.text(x + 9 + r.width(v, 13, True), r.y + 16, u, 6.5, False, MUTED)
            for k, line in enumerate(r.wrap(label, bw - 12, 6.8)[:2]):
                r.text(x + 7, r.y + 27 + k * 8, line, 6.8, False, INK2)
        r.y += 50
    if not ctx["has_weather"]:
        r.para(f"Aún no hay temperaturas de {ctx['predio']} desde el {ctx['start_txt']}: cárguelas en "
               "Informes › Fenología y días grado › Temperaturas.", 9.5, BERRY, True)
    else:
        r.h2("1 · Temperatura media diaria y días grado acumulados",
             f"Cada día suma la temperatura media menos {ctx['tbase_txt']} °C (si es menor, suma 0). "
             f"La curva es el calor acumulado desde el {ctx['start_txt']}.")
        r.keep(lambda: _gdd_temp_chart(r, ctx))
        r.h2("2 · Avance fenológico según días grado",
             "Estado BBCH según el calor acumulado (no según la fecha): quien llega al mismo estado "
             "con menos °C·día es más temprano, aunque el clima cambie entre semanas o temporadas.")
        r.keep(lambda: _gdd_stage_chart(r, ctx))
    r.h2("3 · Días grado para alcanzar cada hito",
         "°C·día acumulados (y fecha) al alcanzar cada estado, interpolados entre muestreos. Fondo amarillo: "
         f"pronóstico según la temporada anterior (o {ctx['unit_others']}) y el ritmo de los últimos 7 días; "
         "rosado: ya debería haberse alcanzado (revisar en terreno).")

    def two(main, sub, color=INK, sub_color=MUTED):
        def draw(doc, x, y, w, h):
            doc.text(x + w / 2, y + 11, main, 8.6, True, color, "center")
            if sub:
                doc.text(x + w / 2, y + 20.5, doc.fit(sub, w - 4, 6.3), 6.3, False, sub_color, "center")
        return draw
    fills = {"pred": "#fbf1dc", "pred late": "#f7e1e8"}
    rows = []
    for row in d["rows"]:
        cells = [{"text": row["name"], "bold": True}]
        for c in row["cells"]:
            col = "#8a5a00" if c["cls"] == "pred" else (BERRY if c["cls"] == "pred late" else MUTED)
            cells.append({"draw": two(c["main"], c["sub"], INK if c["cls"] == "hit" else col, col), "h": 26,
                          "fill": fills.get(c["cls"])})
        rows.append(cells)
    hdr = [{"text": ctx["unit_title"]}] + [{"text": f"BBCH {c} · {lab}"} for c, lab in d["heads"]]
    r.table(hdr, rows, [1.5] + [1] * len(d["heads"]), size=7, aligns=["left"] + ["center"] * len(d["heads"]))
    r.h2("4 · Estado actual y próximo hito")
    r.table(["", "Último estado", "Próximo hito"],
            [[{"text": row["name"], "bold": True}, row["now"], row["next"]] for row in d["rows"]],
            [1.3, 2, 3.4], size=7.6)
    r.h2("5 · Comparación con la temporada anterior",
         "°C·día de esta temporada y, abajo, de la anterior. Si se parecen, el hito depende del calor y "
         "sirve para pronosticar." if d["prev_rows"] else None)
    if d["prev_rows"]:
        prow = []
        for row in d["prev_rows"]:
            cells = [{"text": row["name"], "bold": True}]
            for c in row["cells"]:
                cells.append({"draw": two(c["now"], f"antes {c['prev']}" + (f" · {c['diff']}" if c["diff"] else "")),
                              "h": 26})
            prow.append(cells)
        r.table([{"text": ctx["unit_title"]}] + [{"text": f"BBCH {c}"} for c, _l in d["heads"]], prow,
                [1.5] + [1] * len(d["heads"]), size=7, aligns=["left"] + ["center"] * len(d["heads"]))
    else:
        r.para("Sin datos de la temporada anterior para comparar: se necesitan sus estados BBCH en este "
               f"ensayo y las temperaturas de {ctx['predio']} desde el {ctx['prev_start_txt']}.", 8.8, INK2)
    for note in d["notes"]:
        r.para("• " + note, 7.6, MUTED)
    return r


def _cmp_thermal_chart(r: Report, ctx: dict, h: float = 180):
    res = ctx["res"]
    cur = res["series"][res["season"]]
    refs = [res["series"][x] for x in res["refs"] if res["series"][x].days]
    n = max(122, len(cur.days) + 30)
    shown = {s.season: s.days[:n] for s in refs}
    top = max([cur.total] + [d[-1]["acc"] for d in shown.values() if d])
    gmax = max(100, (int(top / 200) + 1) * 200)
    r.ensure(h + 26)
    x0, y0, w, hh = M + 26, r.y + 6, CW - 34, h - 24

    def X(i):
        return x0 + w * i / (n - 1)

    def Y(g):
        return y0 + hh - hh * g / gmax
    for g in range(0, gmax + 1, 200 if gmax > 600 else 100):
        r.line(x0, Y(g), x0 + w, Y(g), "#ece8dc", .4)
        r.text(x0 - 4, Y(g) + 2.5, str(g), 6.5, False, MUTED, "right")
    import datetime as _dt
    for i in range(n):
        d = cur.start + _dt.timedelta(days=i)
        if d.day == 1:
            r.text(X(i), y0 + hh + 10, f"1/{d.month}", 6.5, False, MUTED, "center")
    for s in refs:
        pts = [(X(i), Y(x["acc"])) for i, x in enumerate(shown[s.season])]
        for a, b in zip(pts[::2], pts[1::2]):
            r.line(a[0], a[1], b[0], b[1], MUTED, 1)
    r.polyline([(X(i), Y(x["acc"])) for i, x in enumerate(cur.days)], "#B0124B", 1.9)
    r.circle(X(len(cur.days) - 1), Y(cur.total), 2.6, fill="#B0124B")
    r.y += h
    d = ctx["d"]
    _gdd_legend(r, [("#B0124B", d["cur_name"])] + [(MUTED, f"{n_} (punteada)") for n_ in d["ref_names"]])


def _cmp_unit_charts(r: Report, ctx: dict, cols: int = 3, h: float = 120):
    res, d = ctx["res"], ctx["d"]
    gap = 8
    bw = (CW - gap * (cols - 1)) / cols
    units = [(u, du) for u, du in zip(res["units"], d["units"])
             if any(p["gdd"] is not None for ps in u["points"].values() for p in ps)]
    for k in range(0, len(units), cols):
        r.ensure(h + 8)
        for j, (u, du) in enumerate(units[k:k + cols]):
            x = M + j * (bw + gap)
            curg = [p["gdd"] for p in u["points"].get(res["season"], []) if p["gdd"] is not None]
            allg = [p["gdd"] for ps in u["points"].values() for p in ps if p["gdd"] is not None]
            top = max(curg) * 1.35 + 60 if curg else max(allg)
            gmax = max(200, (int(min(top, max(allg)) / 200) + 1) * 200)
            x0, y0, w, hh = x + 18, r.y + 14, bw - 24, h - 30

            def X(g, x0=x0, w=w, gmax=gmax):
                return x0 + w * g / gmax

            def Y(v, y0=y0, hh=hh):
                return y0 + hh - hh * min(v, 90) / 90
            r.rect(x, r.y, bw, h, stroke=RULE, lw=.5, radius=4)
            r.text(x + 6, r.y + 10, r.fit(du["name"], bw - 12, 7.5, True), 7.5, True, du["color"])
            for b in (0, 30, 60, 90):
                r.line(x0, Y(b), x0 + w, Y(b), "#ece8dc", .3)
                r.text(x0 - 3, Y(b) + 2, str(b), 5.5, False, MUTED, "right")
            for g in range(0, gmax + 1, 200 if gmax <= 1000 else 400):
                r.text(X(g), y0 + hh + 8, str(g), 5.5, False, MUTED, "center")
            for ref in res["refs"]:
                ps = [(X(p["gdd"]), Y(p["value"])) for p in u["points"].get(ref, [])
                      if p["gdd"] is not None and p["gdd"] <= gmax]
                for a, b in zip(ps, ps[1:]):
                    r.line(a[0], a[1], b[0], b[1], MUTED, .9, dash=(3, 2))
            ps = [(X(p["gdd"]), Y(p["value"])) for p in u["points"].get(res["season"], []) if p["gdd"] is not None]
            if len(ps) > 1:
                r.polyline(ps, du["color"], 1.4)
            for p in ps:
                r.circle(*p, 1.5, fill=du["color"])
        r.y += h + 8


def season_compare(ctx: dict, names: dict, num=None) -> Report:
    d = ctx["d"]
    r = _doc(ctx, [], names, num)
    if d["kpis"]:
        n = len(d["kpis"])
        gap = 6
        bw = (CW - gap * (n - 1)) / n
        r.ensure(48)
        for i, (v, u, label) in enumerate(d["kpis"]):
            x = M + i * (bw + gap)
            r.rect(x, r.y, bw, 42, fill="#f6f3ec", radius=5)
            r.text(x + 7, r.y + 16, r.fit(v, bw - 30, 12, True), 12, True, BERRY)
            if u:
                r.text(x + 9 + r.width(r.fit(v, bw - 30, 12, True), 12, True), r.y + 16, u, 6.5, False, MUTED)
            for k, line in enumerate(r.wrap(label, bw - 12, 6.8)[:2]):
                r.text(x + 7, r.y + 27 + k * 8, line, 6.8, False, INK2)
        r.y += 50
    if d["ahead_txt"]:
        r.para(d["ahead_txt"], 9.5, BERRY, True)
    r.h2(f"1 · Calor acumulado: {d['cur_name']} vs {d['base_name']}",
         "°C·día acumulados desde el 1 de septiembre de cada temporada. El punto es hoy.")
    r.keep(lambda: _cmp_thermal_chart(r, ctx))
    if d["months"]:
        r.table(["Mes", f"T media {d['cur_name']}", f"T media {d['base_name']}", f"°C·día {d['cur_name']}",
                 f"°C·día {d['base_name']}", "Diferencia"],
                [[{"text": m["name"], "bold": True}, m["t"] + " °C", m["t_ref"] + " °C", {"text": m["g"], "bold": True},
                  m["g_ref"], {"text": m["d"], "bold": True, "color": BERRY if m["up"] else "#2E6A8A"}]
                 for m in d["months"]], [1.6, 1, 1, 1, 1, 1], size=7.6,
                aligns=["left"] + ["center"] * 5)
    r.h2("2 · Cada hito: fecha y °C·día",
         f"¿Por qué? Si la fecha cambió ({ctx['days_t']} días o más) pero el calor necesario fue casi el mismo "
         f"(menos de {ctx['gdd_t']} °C·día de diferencia), lo explica el CLIMA. Si el calor necesario también "
         "cambió, es algo propio de la VARIEDAD o del MANEJO (poda, riego, carga, sanidad…).")
    tag = {"clima": ("#e3eef7", "#2E6A8A"), "manejo": ("#f7e1e8", BERRY), "igual": ("#eef0e6", OLIVE),
           "pred": ("#fbf1dc", "#8a5a00")}
    rows = []
    for u in d["units"]:
        for k, row in enumerate(u["rows"]):
            fill, color = tag.get(row["verdict"], (None, MUTED))
            rows.append([{"text": u["name"] if k == 0 else "", "bold": True},
                         f"BBCH {row['code']} · {row['label']}", row["ref_day"], row["cur_day"], row["d_days"],
                         row["ref_g"], {"text": row["cur_g"], "bold": True}, row["d_gdd"],
                         {"text": row["verdict_txt"], "fill": fill, "color": color, "bold": True}])
    r.table([ctx["unit_title"], "Hito", f"Fecha {d['base_name']}", f"Fecha {d['cur_name']}", "Δ fecha",
             f"°C·día {d['base_name']}", f"°C·día {d['cur_name']}", "Δ °C·día", "¿Por qué?"], rows,
            [1.3, 1.9, .9, .9, .9, .9, .9, .8, 1.2], size=6.8, aligns=["left", "left"] + ["center"] * 7)
    same = [u for u in d["units"] if u["same"]]
    if same:
        r.h2("3 · A la misma fecha")
        r.table([ctx["unit_title"], f"Último registro {d['cur_name']}", f"{d['ref_names'][0]} a esa altura", "Diferencia"],
                [[{"text": u["name"], "bold": True}, f"{u['same']['cur']} ({u['same']['day']})", u["same"]["ref"],
                  {"text": u["same"]["diff"], "bold": True,
                   "color": BERRY if u["same"]["cls"] == "up" else ("#2E6A8A" if u["same"]["cls"] == "dn" else INK)}]
                 for u in same], [1.4, 1.6, 1.6, 1.2], size=7.6)
    r.h2("4 · Curva fenológica según °C·día",
         f"Estado BBCH según calor acumulado: en color {d['cur_name']}, punteado {', '.join(d['ref_names'])}. "
         "Si las curvas se superponen, el calor explica el avance.")
    _cmp_unit_charts(r, ctx)
    if ctx.get("pairs"):
        r.h2("5 · El mismo estado, un año y otro")
        cols = 3
        gap = 8
        bw = (CW - gap * (cols - 1)) / cols
        ph_w = (bw - 6) / 2
        ph_h = ph_w * .75
        for p in ctx["pairs"]:
            items = p["items"]
            for k in range(0, len(items), cols):
                block_h = 14 + ph_h + 18 + (12 if k == 0 else 0)
                r.ensure(block_h)
                if k == 0:
                    r.text(M, r.y + 9, p["name"], 9, True, INK)
                    r.y += 12
                for j, it in enumerate(items[k:k + cols]):
                    x = M + j * (bw + gap)
                    r.text(x, r.y + 8, r.fit(f"BBCH {it['code']} · {it['label']}", bw, 7, True), 7, True, INK2)
                    for q, (key, nm) in enumerate((("ref", d["ref_names"][0]), ("cur", d["cur_name"]))):
                        im = it[key]
                        r.photo(im["src"] if im else None, x + q * (ph_w + 6), r.y + 12, ph_w, ph_h,
                                caption=f"{nm} · {im['day']}" if im else nm)
                r.y += 14 + ph_h + 16
    if ctx["res"].get("ref_days"):
        r.para("Temperaturas de Open-Meteo: estimación de la zona (modelo y satélite), no la estación del campo.",
               7.6, MUTED)
    return r


RENDERERS = {"weekly.html": weekly, "period.html": period, "variety.html": variety, "matrix.html": matrix,
             "treatments.html": treatments, "degree_days.html": degree_days,
             "season_compare.html": season_compare}


def render(template: str, ctx: dict, names: dict, num=None) -> bytes:
    return RENDERERS[template](ctx, names, num).output()
