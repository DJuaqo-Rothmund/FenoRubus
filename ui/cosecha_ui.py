"""
ui/cosecha_ui.py
================
Calendario de cosecha (inicio del cultivo): el día que pasa la máquina por cada ensayo y cuándo
le toca de nuevo (2 a 3 días). Datos y cálculos en cosecha.py; lo mismo en la web.

* `HarvestHome` — hoy (qué ensayo toca, «Pasó hoy» / «Otro día…»), el calendario del mes con
  un color por ensayo (pasadas hechas: punto lleno; próxima: franja suave) y «+ Ensayo».
* `HarvestSite` — la ficha del ensayo: sus pasadas (se pueden borrar), editar y eliminar.
Los recordatorios también salen en el mapa del predio (ui/sectors_ui.design_flags).
"""
from __future__ import annotations

import datetime as _dt
import threading

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.properties import ListProperty, ObjectProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivymd.uix.boxlayout import MDBoxLayout

import cosecha as K
from ui import theme
from ui.common import confirm, form_dialog
from ui.plantas_ui import (PlRow, PlScreen, app, buttons, card, field, ic, lbl, pill, pills_row, section,
                           swatch, _num, _screen)
from ui.theme import c

GREEN = "#1F3B2D"
KIND_COL = {"late": "#C0392B", "due": "#B9770E", "soon": "#2E7D5B", "wait": "#6E7E75", "none": "#9AA39A"}


def store() -> K.Store:
    import crops
    from platform_utils import data_subdir
    return K.Store(data_subdir("cosecha", crops.current().id))


def sync_now(done=None, quiet=True):
    """Junta el calendario con Drive (en segundo plano)."""
    a = app()

    def work():
        msg = None
        try:
            import crops
            from drive_backup import DriveBackup
            from ui.plantas_ui import db as plant_db
            drv = DriveBackup(plant_db(), crop=crops.current())
            if not drv.enabled or not drv.available:
                msg = "Conecte su cuenta de Google en Ajustes para compartir el calendario con la web."
            else:
                r = store().sync(drv)
                msg = f"Calendario al día · {r['subidos']} subido(s), {r['bajados']} bajado(s)"
        except Exception as exc:  # noqa: BLE001
            msg = f"No se pudo sincronizar: {exc}"
        Clock.schedule_once(lambda *_: (None if quiet else a.toast(msg), rearm(), done and done()))
    threading.Thread(target=work, daemon=True).start()


def rearm():
    """Vuelve a programar el aviso de la mañana (cambió una pasada o un ensayo)."""
    try:
        K.apply_alarm()
    except Exception as exc:  # noqa: BLE001
        print("aviso de cosecha:", exc)


def notify_block(refresh):
    """Aviso en el teléfono: sí/no y a qué hora (el día que le toca la máquina a algún ensayo)."""
    cfg = K.load_settings()
    k = card()
    k.add_widget(section("Aviso en el teléfono"))
    k.add_widget(lbl("Cada mañana, si a algún ensayo le toca la máquina (o va atrasado), llega una notificación "
                     "con sus nombres.", 12, False, theme.MUTED))

    def set_(**kw):
        cfg.update(kw)
        K.save_settings(cfg)
        if kw.get("enabled"):
            ask_permission()
        rearm()
        refresh()
    k.add_widget(pills_row([("Avisar", lambda: set_(enabled=True), cfg["enabled"], 100, GREEN),
                            ("No avisar", lambda: set_(enabled=False), not cfg["enabled"], 110, GREEN)], 36))
    if cfg["enabled"]:
        k.add_widget(pills_row([(f"{h}:00", lambda h=h: set_(hour=h, minute=0), cfg["hour"] == h and cfg["minute"] == 0,
                                 70, GREEN) for h in (5, 6, 7, 8, 9, 12)], 34))
        k.add_widget(buttons([("Probar el aviso", test_notification, "g")], height=40))
    return k


def ask_permission():
    from platform_utils import IS_ANDROID, android_api_level
    if IS_ANDROID and android_api_level() >= 33:
        from android.permissions import request_permissions  # type: ignore
        request_permissions(["android.permission.POST_NOTIFICATIONS"])


def test_notification():
    import notifications as N
    ask_permission()
    msg = K.harvest_message(K.all_sites()) or ("Cosecha: así se verá el aviso",
                                               "• Hoy no le toca a ningún ensayo; cuando toque, llegará algo así.")
    try:
        N.notify(*msg, notif_id=N.HARVEST_NOTIFICATION_ID)
        app().toast("Aviso enviado: revise la barra de arriba")
    except Exception as exc:  # noqa: BLE001
        app().toast(f"No se pudo mostrar el aviso: {exc}")


def pick_day(title, on_pick, day=None):
    from kivymd.uix.pickers import MDDatePicker
    d = day or _dt.date.today()
    picker = MDDatePicker(year=d.year, month=d.month, day=d.day, title=title.upper(),
                          primary_color=c(GREEN), accent_color=c("#FFFFFF"), selector_color=c("#2E7D5B"),
                          text_toolbar_color=c("#FFFFFF"), text_button_color=c(theme.readable(GREEN)))
    picker.bind(on_save=lambda _w, value, _r: on_pick(value))
    picker.open()


def wrap_pills(items, height=36):
    """Botones que bajan de línea si no caben: [(texto, acción, elegido, color)]."""
    from kivy.uix.stacklayout import StackLayout
    box = StackLayout(size_hint_y=None, spacing=dp(5))
    box.bind(minimum_height=box.setter("height"))
    for text, fn, sel, col in items:
        box.add_widget(pill(text, fn, sel, max(70, int(7.2 * len(text)) + 30), col, height, 12.5))
    return box


def maybe_dialog(s: dict, done=None):
    """Posible pasada: elegir uno o varios días (jue o vie…). Se ven con borde punteado y la
    próxima se calcula desde ellos hasta que se confirme el día real."""
    today = _dt.date.today()
    cur0 = store().get(s["uid"]) or s
    have = set(K.maybe_dates(cur0))
    sel = set(have)
    box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))

    def build():
        box.clear_widgets()
        box.add_widget(lbl("Marque los días en que posiblemente pase la máquina. Al confirmar el día real, "
                           "los otros se borran solos.", 12.5, False, theme.MUTED))
        days = [today + _dt.timedelta(days=i) for i in range(-1, 9)]
        for i in range(0, len(days), 2):
            pair = days[i:i + 2]
            box.add_widget(pills_row([(("hoy · " if d == today else "mañana · " if d == today + _dt.timedelta(days=1) else "")
                                       + f"{K.DAYS[d.weekday()]} {d.day}",
                                       lambda d=d: (sel.symmetric_difference_update({d}), build()),
                                       d in sel, None, s["color"]) for d in pair], 36))
    build()

    def ok(_):
        cur = store().get(s["uid"]) or s
        for p in cur["passes"]:
            if p.get("maybe") and not p["deleted"] and _dt.date.fromisoformat(p["date"]) in have - sel:
                K.remove_pass(cur, p["uid"])
        K.add_maybe(cur, sorted(sel - have))
        store().save(cur)
        sync_now()
        if done:
            done()
    form_dialog(f"Posible pasada · {s['name']}", box, ok)


def _long(d: _dt.date) -> str:
    return f"{K.DAYS[d.weekday()]} {d.day} de {K.MONTHS[d.month - 1]}"


def record_pass(s: dict, day, done=None):
    """Anota la pasada y pregunta los kilos cosechados (se pueden dejar para después)."""
    s = store().get(s["uid"]) or s
    p = K.add_pass(s, day)
    store().save(s)
    app().toast(f"Pasada anotada: {s['name']} · {_long(day)}")
    if done:
        done()
    sync_now()
    if not s.get("no_kg"):                    # ensayo sin kilos: solo la pasada
        weight_dialog(s, p["uid"], done)


def design_of(s: dict) -> dict | None:
    """El diseño enlazado al ensayo (de ahí salen las plantas para el rendimiento)."""
    try:
        from ui.design_ui import store as dstore
        if s.get("design"):
            d = dstore().get(s["design"])
            if d:
                return d
        import unicodedata
        norm = lambda t: unicodedata.normalize("NFD", str(t or "")).encode("ascii", "ignore").decode().lower().strip()  # noqa: E731
        return next((d for d in dstore().all() if norm(d["name"]) == norm(s["name"])), None)
    except Exception:  # noqa: BLE001
        return None


def weight_dialog(site: dict, puid: str, done=None):
    """Kilos cosechados en una pasada: del ensayo completo, por tratamiento o por parcela."""
    from kivy.uix.scrollview import ScrollView
    s = store().get(site["uid"]) or site
    p = next((x for x in s["passes"] if x["uid"] == puid), None)
    if not p:
        return
    d = design_of(s)
    pl = K.plants_of(s, d)
    st = {"level": p.get("level") or "total"}
    vals = {"total": p.get("kg")} if p.get("level") == "total" else dict(p.get("kg_by") or {})
    fields = {}
    outer = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))

    def keep():
        for k, f in fields.items():
            vals[k] = f.text

    def draw():
        keep()
        fields.clear()
        outer.clear_widgets()
        outer.add_widget(lbl(f"{_long(_dt.date.fromisoformat(p['date'])).capitalize()} · {s['name']}", 13, True, GREEN))
        if not pl["total"]:
            outer.add_widget(lbl("Sin plantas para el rendimiento: enlace el ensayo a su diseño o anote sus plantas "
                                 "(editar ensayo).", 11.5, False, theme.MUTED))
        var = (d or {}).get("term") == "var" or (s.get("term") == "var")
        rep_word = "bloque" if any("bloque" in (r or "").lower() for r in pl.get("reps") or []) else "repetición"
        levels = [("total", "Todo el ensayo")]
        if pl["trat"]:
            levels += [("trat", "Por variedad" if var else "Por tratamiento"),
                       ("parcela", f"{'Var.' if var else 'Trat.'} × {'bloque' if rep_word == 'bloque' else 'rep.'}")]
        seg = GridLayout(cols=len(levels), size_hint_y=None, height=dp(44), spacing=dp(6))
        for k, n in levels:                 # los niveles, todos a la vista y del mismo ancho
            seg.add_widget(pill(n, lambda k=k: (st.update(level=k), draw()), st["level"] == k, None, GREEN, 44, 12.5))
        outer.add_widget(seg)
        if st["level"] == "total":
            v = vals.get("total")
            f = field(f"Kilos de todo el ensayo ({pl['total']} plantas)", "" if v in (None, "") else T_fmt(v))
            fields["total"] = f
            outer.add_widget(f)
        elif st["level"] == "trat":
            outer.add_widget(_trat_sheet(pl, vals, fields))
        else:
            outer.add_widget(_parcel_sheet(pl, vals, fields))
        nk = pill("No se registran kilos en este ensayo", no_kg, False, None, "#8A968E", 30, 11)
        nk.size_hint_x, nk.pos_hint = None, {"right": 1}
        nk.width = dp(230)
        outer.add_widget(nk)
    dlg = {}

    def no_kg():
        """Ensayo que no se pesa (no lo cosecha uno con la máquina): solo se anotan las pasadas."""
        cur = store().get(s["uid"]) or s
        cur["no_kg"] = True
        store().save(K.normalize(cur))
        sync_now()
        if dlg.get("d"):
            dlg["d"].dismiss()
        app().toast(f"{s['name']}: sin kilos, solo las pasadas (se cambia al editar el ensayo)")
        if done:
            done()
    draw()

    def ok(_):
        keep()
        cur = store().get(s["uid"]) or s
        if st["level"] == "total":
            K.set_pass_kg(cur, puid, "total", kg=vals.get("total"))
        else:
            want = set(pl["trat"]) if st["level"] == "trat" else set(pl["parcela"])
            K.set_pass_kg(cur, puid, st["level"], kg_by={k: v for k, v in vals.items() if k in want})
        store().save(K.normalize(cur))
        kg = K.pass_kg(next(x for x in K.normalize(cur)["passes"] if x["uid"] == puid))
        if kg is not None:
            kh = K.kg_ha(kg, K.pass_plants(next(x for x in K.normalize(cur)["passes"] if x["uid"] == puid), pl), cur.get("plants_ha") or K.PLANTS_HA)
            app().toast(f"Cosecha: {T_fmt(kg)} kg" + (f" · {T_fmt(kh)} kg/ha" if kh is not None else ""))
        sync_now()
        if done:
            done()
    dlg["d"] = form_dialog("Kilos cosechados", outer, ok, ok_text="GUARDAR")


def _cell(text, hint):
    """Casilla chica de planilla para los kilos (acepta coma decimal)."""
    from kivy.uix.textinput import TextInput
    t = TextInput(text=text, hint_text=hint, multiline=False, write_tab=False, font_size=sp(14),
                  halign="center", size_hint=(None, None), size=(dp(62), dp(38)), padding=(dp(4), dp(10)),
                  background_normal="", background_active="", background_color=c(theme.SPLASH_BG[:7] if theme.is_dark() else "#FFFFFF"),
                  foreground_color=c(theme.INK), hint_text_color=c("#A7B0AA"), cursor_color=c(theme.readable(GREEN)),
                  input_filter=lambda ch, undo: ch if (ch.isdigit() or ch in ",.") else "")

    def frame(*_):
        t.canvas.after.clear()
        with t.canvas.after:
            Color(*c(theme.readable(GREEN) if t.focus else theme.LINE if theme.is_dark() else "#CFD8D1"))
            Line(rounded_rectangle=(t.x, t.y, t.width, t.height, dp(6)), width=dp(1.4) if t.focus else 1)
    t.bind(pos=frame, size=frame, focus=frame)
    return t


def _sheet_lbl(text, w, bold=False, color=None, halign="left"):
    lb = Label(text=text, markup=True, bold=bold, font_size=sp(12.5), color=c(color or theme.INK),
               size_hint=(None, None), size=(w, dp(38)), halign=halign, valign="middle", shorten=True)
    lb.text_size = lb.size
    return lb


def _trat_sheet(pl, vals, fields):
    """Por tratamiento: una fila por tratamiento (color, nombre, kilos y plantas)."""
    from kivy.core.window import Window
    from kivy.uix.scrollview import ScrollView
    rows = list(pl["trat"].items())
    name_w = max(dp(120), min(dp(210), Window.width - dp(230)))
    g = GridLayout(cols=3, size_hint=(None, None), spacing=(dp(6), dp(5)), padding=(0, dp(2)))
    g.add_widget(_sheet_lbl("", name_w))
    g.add_widget(_sheet_lbl("[b]kg[/b]", dp(62), color=theme.MUTED, halign="center"))
    g.add_widget(_sheet_lbl("[b]plantas[/b]", dp(58), color=theme.MUTED, halign="center"))
    for code, n in rows:
        col = (pl.get("colors") or {}).get(code) or "#888888"
        g.add_widget(_sheet_lbl(f"{ic('square-rounded', col, 14)} [b]{code}[/b]  {pl['names'].get(code, '')}", name_w))
        v = vals.get(code)
        f = _cell("" if v in (None, "") else T_fmt(v), "kg")
        fields[code] = f
        g.add_widget(f)
        g.add_widget(_sheet_lbl(str(n), dp(58), color=theme.MUTED, halign="center"))
    g.width = name_w + dp(62) + dp(58) + dp(12)
    g.height = (len(rows) + 1) * dp(38) + len(rows) * dp(5) + dp(4)
    sv = ScrollView(size_hint=(1, None), height=min(g.height, dp(340)), do_scroll_x=False)
    sv.add_widget(g)
    return sv


def _parcel_sheet(pl, vals, fields):
    """Por tratamiento y repetición: una planilla (tratamientos en filas, repeticiones o bloques en
    columnas) con casillas chicas; bajo cada una, las plantas de esa parcela como guía."""
    from kivy.uix.scrollview import ScrollView
    trats = list(pl["trat"])
    reps = sorted({int(k.split("|")[1]) for k in pl["parcela"]})
    names = pl.get("reps") or []
    short = lambda r: (names[r] if r < len(names) else f"Rep. {r + 1}").replace("Repetición ", "R").replace("Rep. ", "R").replace("Bloque ", "B")
    first_w = dp(64)
    g = GridLayout(cols=len(reps) + 1, size_hint=(None, None), spacing=(dp(5), dp(5)), padding=(0, dp(2)))
    g.add_widget(_sheet_lbl("", first_w))
    for r in reps:
        g.add_widget(_sheet_lbl(f"[b]{short(r)}[/b]", dp(62), color=theme.MUTED, halign="center"))
    for code in trats:
        col = (pl.get("colors") or {}).get(code) or "#888888"
        g.add_widget(_sheet_lbl(f"{ic('square-rounded', col, 13)} [b]{code}[/b]", first_w))
        for r in reps:
            key = f"{code}|{r}"
            if key not in pl["parcela"]:
                g.add_widget(_sheet_lbl("–", dp(62), color="#C9D0CB", halign="center"))
                continue
            v = vals.get(key)
            f = _cell("" if v in (None, "") else T_fmt(v), f"{pl['parcela'][key]} pl")
            fields[key] = f
            g.add_widget(f)
    g.width = first_w + len(reps) * (dp(62) + dp(5))
    g.height = (len(trats) + 1) * (dp(38) + dp(5)) + dp(4)
    box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(4))
    sv = ScrollView(size_hint=(1, None), height=min(g.height, dp(330)), do_scroll_x=True, do_scroll_y=True,
                    bar_width=dp(3))
    sv.add_widget(g)
    box.add_widget(sv)
    box.add_widget(lbl("Kilos por parcela. En gris, las plantas de cada parcela; «–»: esa combinación no está "
                       "en el diseño.", 11, False, theme.MUTED))
    return box


def T_fmt(v) -> str:
    try:
        v = float(str(v).replace(",", "."))
    except ValueError:
        return str(v)
    return (f"{v:.2f}".rstrip("0").rstrip(".")).replace(".", ",")


# ============================================================================ calendario del mes
class DayCell(ButtonBehavior, Widget):
    """Un día del calendario: número, puntos llenos (pasó la máquina) y franjas suaves (le toca)."""
    day = ObjectProperty(None, allownone=True)
    marks = ListProperty([])          # [(color, "pass" | "next" | "maybe")]
    off = ObjectProperty(False)       # día sin cosecha (lluvia, orden de jefatura…)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(pos=self._draw, size=self._draw, marks=self._draw, day=self._draw, off=self._draw)
        self._lbl = Label(font_size=sp(12.5), color=c(theme.INK))
        self.add_widget(self._lbl)

    def _draw(self, *_):
        self.canvas.before.clear()
        lb = self._lbl
        lb.text = str(self.day.day) if self.day else ""
        lb.size = (self.width, dp(18))
        lb.pos = (self.x, self.top - dp(22))
        if not self.day:
            return
        today = self.day == _dt.date.today()
        nexts = [col for col, k in self.marks if k == "next"]
        done = [(col, k) for col, k in self.marks if k in ("pass", "maybe")]
        lb.bold = today
        x, y, w, h = self.x + dp(1.5), self.y + dp(1.5), self.width - dp(3), self.height - dp(3)
        with self.canvas.before:
            dark = theme.is_dark()
            if dark:
                Color(*(c("#B9B2A3", .24) if self.off else c(theme.SPLASH_BG[:7], .6)))
            else:
                Color(*c("#EAE6DD" if self.off else "#FFFFFF", .95))
            RoundedRectangle(pos=(x, y), size=(w, h), radius=[dp(9)])
            Color(*c(theme.LINE if dark else "#EFE7D8"))
            Line(rounded_rectangle=(x, y, w, h, dp(9)), width=1)
            if self.off:              # sin cosecha: rayado suave
                Color(*c("#B9B2A3", .7))
                step = dp(8)
                i = 0.0
                while i < w + h:
                    x1, y1 = x + max(0, i - h), y + min(i, h)
                    x2, y2 = x + min(i, w), y + max(0, i - w)
                    Line(points=[x1, y1, x2, y2], width=1)
                    i += step
            # le toca: franjas finas, una por ensayo (como en la web)
            for i, col in enumerate(nexts[:4]):
                Color(*c(col, .45))
                RoundedRectangle(pos=(x + dp(4), y + dp(22) + i * dp(5)), size=(w - dp(8), dp(3.5)), radius=[dp(2)])
            # pasó la máquina (lleno) / posible pasada (tenue y punteado)
            r = dp(9)
            n = len(done)
            for i, (col, k) in enumerate(done[:4]):
                cx = self.center_x - (min(n, 4) - 1) * (r + dp(3)) / 2 + i * (r + dp(3))
                cy = y + dp(6) + r / 2
                if k == "maybe":
                    Color(*c(col, .3))
                    Ellipse(pos=(cx - r / 2, cy - r / 2), size=(r, r))
                    Color(*c(col))
                    Line(circle=(cx, cy, r / 2), width=1, dash_length=dp(2), dash_offset=dp(1.5))
                else:
                    Color(*c(col))
                    Ellipse(pos=(cx - r / 2, cy - r / 2), size=(r, r))
            if today:
                Color(*c(theme.readable(GREEN)))
                Line(rounded_rectangle=(x, y, w, h, dp(9)), width=dp(1.6))


def month_widget(sites, year, month, on_day):
    colors = {s["uid"]: s["color"] for s in sites}
    marks = K.month_marks(sites, year, month)
    box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(2))
    head = GridLayout(cols=7, size_hint_y=None, height=dp(20))
    for dname in K.DAYS:
        head.add_widget(Label(text=dname, font_size=sp(11), bold=True, color=c(theme.MUTED)))
    box.add_widget(head)
    weeks = K.month_grid(year, month)
    grid = GridLayout(cols=7, size_hint_y=None, height=dp(60) * len(weeks), spacing=dp(3))
    for wk in weeks:
        for d in wk:
            cell = DayCell(day=d, marks=[(colors.get(u, "#888888"), k) for u, k in marks.get(d, [])],
                           off=bool(d and K.is_off(d)))
            if d:
                cell.bind(on_release=lambda w, d=d: on_day(d))
            grid.add_widget(cell)
    box.add_widget(grid)
    return box


# ============================================================================ inicio
class HarvestHome(PlScreen):
    month = None

    def on_pre_enter(self, *_):
        self.title = "Calendario de cosecha"
        self.actions = [["cloud-sync-outline", lambda x: sync_now(self.refresh, quiet=False), "Sincronizar"],
                        ["plus", lambda x: edit_site(None, self.refresh), "Nuevo ensayo"]]
        if self.month is None:
            t = _dt.date.today()
            self.month = (t.year, t.month)
        self.refresh()
        sync_now(lambda *_: self.manager and self.manager.current == self.name and self.refresh())

    def refresh(self, *_):
        body = self.clear()
        try:                     # los ensayos ya creados (no los predios) entran solos al calendario
            from ui.design_ui import store as dstore
            new = K.preload(store().all(deleted=True), app().workspaces.list(), dstore().all())
            for s_ in new:
                store().save(s_)
            if new:
                sync_now()
        except Exception as exc:  # noqa: BLE001
            print("ensayos al calendario:", exc)
        sites = store().all()
        today = _dt.date.today()
        tab = getattr(self, "tab", "cal")
        body.add_widget(pills_row([("Calendario", lambda: self.set_tab("cal"), tab == "cal", None, GREEN),
                                   ("Hoy y kilos", lambda: self.set_tab("hoy"), tab == "hoy", None, GREEN)], 40))
        if not sites:
            e = card()
            e.add_widget(lbl("Todavía no hay ensayos en el calendario.", 14, True))
            e.add_widget(buttons([("+  Agregar ensayo", lambda: edit_site(None, self.refresh), "d")], height=48))
            body.add_widget(e)
            return
        if tab == "cal":
            self._calendar(body, sites)
            return
        # ---------------------------------------------------------- hoy
        h = card()
        h.add_widget(section(f"Hoy · {_long(today)}"))
        order = {"late": 0, "due": 1, "soon": 2, "wait": 3, "none": 4}
        for s in sorted(sites, key=lambda s: (order[K.status(s, today)["kind"]], s["name"].lower())):
            st = K.status(s, today)
            row = PlRow(title=s["name"] + (f"  ·  hileras {s['rows']}" if s["rows"] else ""),
                        subtitle=f"[color={KIND_COL[st['kind']]}]{st['text']}[/color]",
                        value="Ver ›", swatch=swatch(s["color"]))
            row.bind(on_release=lambda *_, u=s["uid"]: open_site(u))
            h.add_widget(row)
            h.add_widget(pills_row([("Pasó hoy", lambda s=s: record_pass(s, today, self.refresh), st["kind"] in ("due", "late"),
                                     104, s["color"]),
                                    ("Otro día…", lambda s=s: pick_day(f"¿Qué día pasó por {s['name']}?",
                                                                       lambda d, s=s: record_pass(s, d, self.refresh)),
                                     False, 100, s["color"]),
                                    ("Posible…", lambda s=s: maybe_dialog(s, self.refresh), bool(st.get("maybe")),
                                     96, s["color"])], 34))
        body.add_widget(h)
        k = card()
        k.add_widget(lbl("Toque un ensayo para ver sus pasadas, anotar los kilos (por ensayo, tratamiento o parcela) "
                         "y su curva. Los kilos son los mismos que se ven en Datos de cada ensayo.", 12.5, False,
                         theme.MUTED))
        body.add_widget(k)
        body.add_widget(notify_block(self.refresh))
        body.add_widget(buttons([("+  Agregar ensayo", lambda: edit_site(None, self.refresh), "g")], height=46))

    def set_tab(self, t):
        self.tab = t
        self.refresh()

    def _calendar(self, body, sites):
        """El mes (como en la web): toque un día para anotar, corregir o quitar."""
        # ---------------------------------------------------------- mes
        y, m = self.month
        cal = card()
        nav = MDBoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        nav.add_widget(pill("‹", lambda: self.shift(-1), False, 44, GREEN, 38))
        nav.add_widget(lbl(f"{K.MONTHS[m - 1].capitalize()} {y}", 17, True, GREEN, "center"))
        nav.add_widget(pill("›", lambda: self.shift(1), False, 44, GREEN, 38))
        cal.add_widget(nav)
        cal.add_widget(month_widget(sites, y, m, self.day_dialog))
        leg = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(2), padding=(0, dp(6), 0, 0))
        leg.add_widget(lbl(f"{ic('circle', '#6E7E75', 11)} pasó la máquina    {ic('circle-outline', '#6E7E75', 11)} posible pasada"
                           f"    {ic('square-rounded', '#C9CFC8', 11)} le toca (2 a 3 días después)"
                           f"    {ic('weather-pouring', '#8A8275', 11)} sin cosecha (no cuenta)", 11.5, False, theme.MUTED))
        names = GridLayout(cols=2, size_hint_y=None, spacing=(dp(6), dp(2)))
        names.bind(minimum_height=names.setter("height"))
        for s in sites:
            names.add_widget(lbl(f"{ic('square-rounded', s['color'], 13)} {s['name']}", 12, False, theme.INK))
        leg.add_widget(names)
        cal.add_widget(leg)
        body.add_widget(cal)
        tip = card()
        tip.add_widget(lbl("Toque un día: anotar que pasó la máquina, marcar una posible pasada o un día sin "
                           "cosecha (lluvia, orden de jefatura). Si ya está anotada, tóquela para cambiar la fecha, "
                           "anotar los kilos o quitarla.", 12, False, theme.MUTED))
        body.add_widget(tip)

    def shift(self, step):
        y, m = self.month
        m += step
        if m < 1:
            y, m = y - 1, 12
        elif m > 12:
            y, m = y + 1, 1
        self.month = (y, m)
        self.refresh()

    def day_dialog(self, day):
        """Un día del calendario: una fila por ensayo con «Pasó» y «Posible»; si ya pasó, tocarlo
        abre sus opciones (kilos, cambiar fecha, quitar). Arriba, si ese día no hubo cosecha."""
        from kivy.uix.scrollview import ScrollView
        sites = store().all()
        today = _dt.date.today()
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(4))
        dlg = {}

        def close():
            if dlg.get("d"):
                dlg["d"].dismiss()

        def set_off(reason):
            st_ = store()
            off = st_.get_off()
            on = K.toggle_off_day(off, day, reason)
            st_.save_off(off)
            sync_now()
            app().toast(f"{_long(day).capitalize()}: sin cosecha ({reason.lower()}) · se corrió la próxima pasada"
                        if on else f"{_long(day).capitalize()}: vuelve a contar")
            close()
            self.refresh()
        if K.is_off(day):
            why = K.off_reason(day)
            box.add_widget(lbl(f"{ic('weather-pouring', '#8A8275', 14)} [b]Sin cosecha[/b]" + (f" · {why}" if why else "")
                               + " · no cuenta para la próxima pasada", 13))
            box.add_widget(wrap_pills([("Quitar: sí trabajan", lambda: set_off(""), False, GREEN)]))
        else:
            box.add_widget(lbl("¿No trabajan las máquinas este día?", 12, False, theme.MUTED))
            box.add_widget(wrap_pills([(r, lambda r=r: set_off(r), False, "#8A8275") for r in K.OFF_REASONS], 32))
        box.add_widget(section("Ensayos"))

        def mark(s):
            close()
            record_pass(s, day, self.refresh)

        def maybe(s):
            cur = store().get(s["uid"]) or s
            had = [p for p in cur["passes"] if p.get("maybe") and not p["deleted"] and p["date"] == day.isoformat()]
            for p in had:
                K.remove_pass(cur, p["uid"])
            if not had:
                K.add_maybe(cur, [day])
            store().save(cur)
            sync_now()
            close()
            self.refresh()

        def actions(s):
            close()
            p = next((x for x in s["passes"] if not x["deleted"] and not x.get("maybe") and x["date"] == day.isoformat()), None)
            if p:
                pass_actions(s, p, self.refresh)

        for s in sites:
            did = day in K.pass_dates(s)
            isq = day in K.maybe_dates(s)
            w = K.next_window(s)
            due = bool(w and w[0] <= day <= w[1]) and not did
            blk = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(3), padding=(0, dp(4), 0, dp(6)))
            blk.add_widget(lbl(f"{ic('square-rounded', s['color'], 14)}  [b]{s['name']}[/b]"
                               + ("   [color=#B7791F]le toca[/color]" if due else "")
                               + ("   [color=#2E7D5B]pasó[/color]" if did else ""), 14))
            btns = []
            if did:
                btns.append(("Ya pasó · kilos, fecha o quitar", lambda s=s: actions(s), True, s["color"]))
            else:
                if day <= today:
                    btns.append(("Pasó", lambda s=s: mark(s), False, s["color"]))
                btns.append(("Posible", lambda s=s: maybe(s), isq, s["color"]))
            blk.add_widget(wrap_pills(btns, 34))
            box.add_widget(blk)
        sv = ScrollView(size_hint_y=None, do_scroll_x=False)
        sv.add_widget(box)
        from kivy.core.window import Window
        box.bind(height=lambda *_: setattr(sv, "height", min(box.height, Window.height * .62)))
        sv.height = min(box.height or dp(300), Window.height * .62)
        dlg["d"] = form_dialog(_long(day).capitalize(), sv, lambda _: True, ok_text="CERRAR")


def pass_actions(s: dict, p: dict, done=None):
    """Una pasada ya anotada: anotar o corregir los kilos, cambiarle la fecha o quitarla."""
    d = _dt.date.fromisoformat(p["date"])
    kg = K.pass_kg(p)

    def kilos():
        weight_dialog(s, p["uid"], done)

    def move():
        def got(nd):
            cur = store().get(s["uid"]) or s
            if K.move_pass(cur, p["uid"], nd):
                store().save(cur)
                sync_now()
                app().toast(f"Pasada movida al {_long(nd)}")
            else:
                app().toast("Ese día ya tiene una pasada anotada")
            if done:
                done()
        pick_day(f"Nueva fecha de la pasada ({s['name']})", got, d)

    def quitar():
        cur = store().get(s["uid"]) or s
        K.remove_pass(cur, p["uid"])
        store().save(cur)
        sync_now()
        app().toast(f"Pasada del {_long(d)} quitada")
        if done:
            done()
    if s.get("no_kg"):                       # ensayo sin kilos: solo la fecha
        confirm(f"{s['name']} · {_long(d)}", "¿Qué quiere hacer con esta pasada?",
                [("Cambiar fecha", move), ("Quitar", quitar)])
        return
    confirm(f"{s['name']} · {_long(d)}",
            ("Kilos: " + (f"{T_fmt(kg)} kg" if kg is not None else "sin pesar")) + "\n¿Qué quiere hacer con esta pasada?",
            [("Kilos", kilos), ("Cambiar fecha", move), ("Quitar", quitar)])


# ============================================================================ ficha del ensayo
class HarvestSite(PlScreen):
    uid = ""

    def on_pre_enter(self, *_):
        self.refresh()

    def refresh(self, *_):
        s = store().get(self.uid)
        if s is None:
            app().back()
            return
        self.title = s["name"]
        self.actions = [["pencil-outline", lambda x: edit_site(s, self.refresh), "Editar"]]
        body = self.clear()
        today = _dt.date.today()
        st = K.status(s, today)
        k = card()
        k.add_widget(lbl(f"{ic('square-rounded', s['color'], 20)}  {s['name']}", 20, True, GREEN))
        info = " · ".join(x for x in (s["rows"] and f"hileras {s['rows']}", s["place"],
                                     s["sector"] and f"sector {s['sector']}", s["riego"] and f"equipo {s['riego']}") if x)
        if info:
            k.add_widget(lbl(info, 13, False, theme.MUTED))
        k.add_widget(lbl(f"[color={KIND_COL[st['kind']]}]{st['text']}[/color]", 14.5, True))
        k.add_widget(lbl(f"La máquina vuelve cada {s['every_min']} a {s['every_max']} días.", 12, False, theme.MUTED))
        k.add_widget(buttons([("Pasó hoy", lambda: record_pass(s, today, self.refresh), "p"),
                              ("Otro día…", lambda: pick_day(f"¿Qué día pasó por {s['name']}?",
                                                             lambda d: record_pass(s, d, self.refresh)), "g")], 46))
        k.add_widget(buttons([("Posible pasada…", lambda: maybe_dialog(s, self.refresh), "g")], 42))
        body.add_widget(k)
        des = design_of(s)
        pl = K.plants_of(s, des)
        p = card()
        p.add_widget(section("Pasadas de la máquina y cosecha"))
        ps = [x for x in s["passes"] if not x["deleted"] and not x.get("maybe")]
        if not ps:
            p.add_widget(lbl("Aún no hay pasadas anotadas.", 13, False, theme.MUTED))
        prev = None
        for x in ps:
            d = _dt.date.fromisoformat(x["date"])
            gap = f" · {(d - prev).days} día{'' if (d - prev).days == 1 else 's'} después" if prev else ""
            prev = d
            kg = K.pass_kg(x)
            kh = K.kg_ha(kg, K.pass_plants(x, pl), s["plants_ha"]) if kg is not None else None
            sub = (("pasó la máquina" if s.get("no_kg") else
                    f"[b]{T_fmt(kg)} kg[/b]" + (f" · {T_fmt(kh)} kg/ha" if kh is not None else "")
                    + {"trat": " · por tratamiento", "parcela": " · por parcela"}.get(x.get("level"), "")
                    if kg is not None else "sin pesar · toque para anotar los kilos") + gap)
            row = PlRow(title=_long(d).capitalize(), subtitle=sub, value="›" if s.get("no_kg") else "Kilos ›",
                        swatch=swatch(s["color"]))
            row.bind(on_release=lambda *_, x=x: self.pass_menu(x))
            p.add_widget(row)
        body.add_widget(p)
        if not s.get("no_kg"):
            body.add_widget(self.yield_card(s, des, pl))
        body.add_widget(buttons([("Eliminar del calendario", self.delete, "g")], height=44))

    def pass_menu(self, x):
        pass_actions(store().get(self.uid), x, self.refresh)

    def yield_card(self, s, des, pl):
        """Rendimiento de la temporada: acumulado (ensayo y tratamientos), la curva por fecha y exportar."""
        k = card()
        k.add_widget(section("Rendimiento"))
        ser = K.harvest_series(s, des)
        src = f"plantas del diseño «{des['name']}»" if des else ("plantas anotadas" if s["plants"] else "sin plantas")
        pha = f"{round(s['plants_ha']):,}".replace(",", ".")
        k.add_widget(lbl(f"{pl['total']} plantas ({src}) · {pha} plantas/ha · {ic('circle', theme.readable(GREEN), 10)} línea gruesa = todo el ensayo",
                         12, False, theme.MUTED))
        exp = [("Ensayo: tratamientos, repeticiones y plantas (CSV)", lambda: self.export(s, des, True), "g")] \
            if pl["parcela"] else []
        if not ser:
            k.add_widget(lbl("Anote los kilos de cada pasada para ver la curva de cosecha.", 13, False, theme.MUTED))
            if exp:
                k.add_widget(buttons(exp, 40))
            return k
        last = ser[-1]
        k.add_widget(lbl(f"Acumulado: [b]{T_fmt(last['acc_kg'])} kg[/b]"
                         + (f" · [b]{T_fmt(last['acc_kg_ha'])} kg/ha[/b]" if last["acc_kg_ha"] is not None else ""), 15, False, GREEN))
        acc = {}
        for r in ser:
            for c, v in r["trat"].items():
                acc[c] = v
        for c, v in acc.items():
            col = pl["colors"].get(c) or "#6E7E75"
            k.add_widget(lbl(f"{ic('square-rounded', col, 13)} [b]{c}[/b] {pl['names'].get(c, '')}: {T_fmt(v['acc_kg'])} kg"
                             + (f" · {T_fmt(v['acc_kg_ha'])} kg/ha" if v["acc_kg_ha"] is not None else ""), 13))
        mode = getattr(self, "chart_mode", "pass")
        k.add_widget(pills_row([("Por pasada", lambda: self.set_mode("pass"), mode == "pass", 120, GREEN),
                                ("Acumulado", lambda: self.set_mode("acc"), mode == "acc", 120, GREEN)], 34))
        k.add_widget(YieldChart(series=ser, plants=pl, mode=mode, color=s["color"], size_hint_y=None, height=dp(220)))
        k.add_widget(buttons([("Cosecha por fecha (CSV)", lambda: self.export(s, des), "g")], 40))
        if exp:
            k.add_widget(buttons(exp, 40))
        return k

    def set_mode(self, m):
        self.chart_mode = m
        self.refresh()

    def export(self, s, des, parcels: bool = False):
        import os
        from platform_utils import data_subdir
        name = "".join(ch if ch.isalnum() or ch in " ._-" else "-" for ch in s["name"]).strip() or "cosecha"
        path = os.path.join(data_subdir("exportados"), f"{name} · {'parcelas' if parcels else 'cosecha'}.csv")
        with open(path, "w", encoding="utf-8-sig") as f:
            f.write(K.parcels_csv(s, des) if parcels else K.harvest_csv(s, des))
        app().report_actions(path, title="Parcelas del ensayo" if parcels else "Planilla de cosecha",
                             info=f"{os.path.basename(path)}", viewable=False)

    def remove(self, x):
        def go():
            s = store().get(self.uid)
            K.remove_pass(s, x["uid"])
            store().save(s)
            self.refresh()
            sync_now()
        confirm("Quitar pasada", f"¿Quitar la pasada del {_long(_dt.date.fromisoformat(x['date']))}?", [("Quitar", go)])

    def delete(self):
        s = store().get(self.uid)

        def go():
            store().delete(self.uid)
            sync_now()
            app().back()
        confirm("Eliminar del calendario", f"¿Eliminar «{s['name']}» y sus pasadas? Se borra también de Drive.",
                [("Eliminar", go)])


# ============================================================================ curva de cosecha
class YieldChart(Widget):
    """kg/ha por fecha (cada pasada, o acumulado): el ensayo (línea gruesa) y cada tratamiento."""
    series = ListProperty([])
    plants = ObjectProperty(None, allownone=True)
    mode = ObjectProperty("pass")
    color = ObjectProperty("#2E7D5B")

    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(pos=self._draw, size=self._draw, series=self._draw, mode=self._draw)

    def _lines(self):
        key = "acc_kg_ha" if self.mode == "acc" else "kg_ha"
        out = [("Ensayo", "#1F3B2D", [(r["date"], r[key]) for r in self.series if r[key] is not None], dp(2.6))]
        pl = self.plants or {}
        for c in (pl.get("trat") or {}):
            pts = [(r["date"], r["trat"][c][key]) for r in self.series if c in r["trat"] and r["trat"][c][key] is not None]
            if pts:
                out.append((c, (pl.get("colors") or {}).get(c) or "#6E7E75", pts, dp(1.6)))
        return out

    def _draw(self, *_):
        self.canvas.clear()
        for w in list(self.children):
            self.remove_widget(w)
        lines = self._lines()
        pts_all = [p for _n, _c, pts, _w in lines for p in pts]
        if not pts_all:
            return
        days = sorted({_dt.date.fromisoformat(d) for d, _v in pts_all})
        d0, d1 = days[0], days[-1]
        span = max(1, (d1 - d0).days)
        vmax = max(v for _d, v in pts_all) or 1
        L, B, R, Tp = dp(46), dp(26), dp(10), dp(10)
        W, H = self.width - L - R, self.height - B - Tp
        X = lambda d: self.x + L + ((_dt.date.fromisoformat(d) - d0).days / span) * W if span else self.x + L + W / 2  # noqa: E731
        Y = lambda v: self.y + B + v / vmax * H * .92                                                                      # noqa: E731
        with self.canvas:
            Color(*(c(theme.LINE) if theme.is_dark() else c("#1F3B2D", .12)))
            for i in range(5):
                y = self.y + B + H * .92 * i / 4
                Line(points=[self.x + L, y, self.x + L + W, y], width=1)
            for name, col, pts, w in lines:
                Color(*c(theme.readable(col, 3)))
                xy = [v for d, val in pts for v in (X(d), Y(val))]
                if len(xy) >= 4:
                    Line(points=xy, width=w)
                for d, val in pts:
                    Ellipse(pos=(X(d) - dp(3), Y(val) - dp(3)), size=(dp(6), dp(6)))
        for i in range(5):                       # eje: kg/ha
            v = vmax * i / 4
            self.add_widget(Label(text=T_fmt(round(v)), font_size=sp(10), color=c(theme.MUTED), size=(L - dp(4), dp(14)),
                                  pos=(self.x, self.y + B + H * .92 * i / 4 - dp(7)), halign="right", text_size=(L - dp(6), None)))
        for d in (days if len(days) <= 6 else days[::max(1, len(days) // 5)]):
            self.add_widget(Label(text=f"{d.day}/{d.month}", font_size=sp(10), color=c(theme.MUTED), size=(dp(40), dp(14)),
                                  pos=(X(d.isoformat()) - dp(20), self.y + dp(4))))
        self.add_widget(Label(text="kg/ha" + (" acumulado" if self.mode == "acc" else ""), font_size=sp(10),
                              color=c(theme.MUTED), size=(dp(120), dp(14)), pos=(self.x + L, self.top - dp(12)),
                              halign="left", text_size=(dp(120), None)))


# ============================================================================ nuevo / editar
def edit_site(s: dict | None, done=None):
    """Datos del ensayo: nombre, color, hileras, ubicación (para el mapa) y cada cuántos días."""
    new = s is None
    n_sites = len(store().all())
    s = dict(s or K.new_site("", K.COLORS[n_sites % len(K.COLORS)]))
    box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))
    f_name = field("Nombre del ensayo", s["name"])
    f_rows = field("Hileras (p. ej. 669-672)", s["rows"])
    f_place = field("Predio", s["place"])
    f_sector = field("Sector", s["sector"])
    f_riego = field("Equipo de riego", s["riego"])
    f_min = field("Vuelve desde (días)", s["every_min"], "int")
    f_max = field("Vuelve hasta (días)", s["every_max"], "int")
    f_pha = field("Plantas por hectárea", T_fmt(s.get("plants_ha") or K.PLANTS_HA))
    f_pl = field("Plantas del ensayo (si no tiene diseño)", s.get("plants") or "", "int")
    try:                                     # tomar los datos de un diseño de ensayo
        from ui.design_ui import store as dstore
        designs = dstore().all()
    except Exception:  # noqa: BLE001
        designs = []
    if designs:
        box.add_widget(section("Tomar los datos de un diseño"))

        def use(d):
            nums = [r["name"].replace("Hilera ", "") for r in d["rows"]]
            f_name.text = d["name"]
            f_rows.text = f"{nums[0]}-{nums[-1]}" if len(nums) > 1 else (nums[0] if nums else "")
            f_place.text, f_sector.text, f_riego.text = d.get("place", ""), d.get("sector", ""), d.get("riego", "")
            s["design"] = d["uid"]
        box.add_widget(pills_row([(d["name"], lambda d=d: use(d), False, None, GREEN) for d in designs], 36))
    for w in (f_name, f_rows, f_place, f_sector, f_riego):
        box.add_widget(w)
    two = MDBoxLayout(size_hint_y=None, height=dp(56), spacing=dp(8))
    two.add_widget(f_min)
    two.add_widget(f_max)
    box.add_widget(two)
    from ui.varieties_ui import check_row
    nk_row, nk_cb = check_row("No se registran kilos (solo las pasadas de la máquina)", bool(s.get("no_kg")))
    box.add_widget(nk_row)
    box.add_widget(section("Para el rendimiento (kg/ha)"))
    two2 = MDBoxLayout(size_hint_y=None, height=dp(56), spacing=dp(8))
    two2.add_widget(f_pha)
    two2.add_widget(f_pl)
    box.add_widget(two2)
    # sin diseño: tratamientos × repeticiones (para pesar por tratamiento y por parcela)
    box.add_widget(section("Tratamientos y repeticiones (si no tiene diseño)"))
    box.add_widget(lbl("Un tratamiento por línea: código y significado (p. ej. «T0 Testigo»). Las plantas de "
                       "cada parcela se pueden ajustar una a una en la web.", 12, False, theme.MUTED))
    f_trats = field("Tratamientos", K.trats_text(s.get("trats")), multiline=True)
    f_trats.height = dp(96)
    f_nreps = field("Repeticiones", s.get("nreps") or "", "int")
    pp_vals = set((s.get("pparc") or {}).values())
    f_pp = field("Plantas por parcela", (next(iter(pp_vals)) if len(pp_vals) == 1 else ""), "int")
    box.add_widget(f_trats)
    two3 = MDBoxLayout(size_hint_y=None, height=dp(56), spacing=dp(8))
    two3.add_widget(f_nreps)
    two3.add_widget(f_pp)
    box.add_widget(two3)
    ws_code = s.get("ws") or (s["uid"][3:].upper() if str(s.get("uid", "")).startswith("ws-") else "")
    if ws_code:
        def from_ws():
            a = app()
            try:
                if (getattr(a, "workspace", None) or {}).get("code") == ws_code:
                    db = a.db
                else:
                    ws = a.workspaces.by_code(ws_code)
                    db = a.workspaces.open(ws) if ws else None
            except Exception:  # noqa: BLE001
                db = None
            if db is None or not db.is_trial:
                app().toast("Ese ensayo no tiene tratamientos")
                return
            names = db.treatment_names()
            nums = sorted({r["treatment"] for r in db.query(
                "SELECT DISTINCT treatment FROM varieties WHERE treatment >= 0 AND pheno_unit=0 AND active=1")})
            nr = db.query_one("SELECT MAX(rep) AS m FROM varieties WHERE treatment >= 0 AND pheno_unit=0 AND active=1")
            f_trats.text = "\n".join(f"T{n} {names.get(n, '')}".strip() for n in nums)
            f_nreps.text = str((nr or {}).get("m") or "")
            app().toast("Tratamientos y repeticiones tomados del ensayo de muestreo")
        box.add_widget(buttons([("Tomar del ensayo de muestreo", from_ws, "g")], 38))
    box.add_widget(section("Color en el calendario"))
    col_box = MDBoxLayout(adaptive_height=True)

    def colors():
        col_box.clear_widgets()
        row = MDBoxLayout(size_hint_y=None, height=dp(36), spacing=dp(6))
        for col in K.COLORS:
            b = pill("", lambda col=col: (s.update(color=col), colors()), s["color"] == col, 25, col, 36)
            b.bg_off = c(col, .35)                    # se ve el color aunque no esté elegido
            row.add_widget(b)
        col_box.add_widget(row)
    colors()
    box.add_widget(col_box)

    def ok(_):
        name = f_name.text.strip()
        if not name:
            app().toast("Póngale un nombre al ensayo")
            return False
        cur = store().get(s["uid"]) or s
        cur.update(name=name, rows=f_rows.text.strip(), place=f_place.text.strip(), sector=f_sector.text.strip(),
                   riego=f_riego.text.strip(), color=s["color"], design=s.get("design", ""),
                   every_min=_num(f_min.text, int) or K.EVERY_MIN, every_max=_num(f_max.text, int) or K.EVERY_MAX,
                   plants_ha=_num(f_pha.text) or K.PLANTS_HA, plants=_num(f_pl.text, int) or 0,
                   no_kg=bool(nk_cb.active))
        ts, nr = K.parse_trats(f_trats.text), _num(f_nreps.text, int) or 0
        pp = dict(cur.get("pparc") or {})
        ppv = _num(f_pp.text, int)
        keys = [f"{t['code']}|{r}" for t in ts for r in range(nr)]
        if ppv is not None and f_pp.text.strip():
            pp = {k: ppv for k in keys}
        cur.update(trats=ts, nreps=nr, pparc={k: v for k, v in pp.items() if k in set(keys)})
        store().save(K.normalize(cur))
        sync_now()
        if done:
            done()
    form_dialog("Nuevo ensayo" if new else "Ensayo", box, ok)


# ============================================================================ abrir
def open_home():
    _screen(HarvestHome, "cosecha")
    app().go("cosecha")


def open_site(uid):
    s = _screen(HarvestSite, "cosecha_sitio")
    s.uid = uid
    if app().sm.current == "cosecha_sitio":
        s.refresh()
    app().go("cosecha_sitio")
