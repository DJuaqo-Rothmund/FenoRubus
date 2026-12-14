"""Registros rápidos: se elige el ensayo, se ve su plano del diseño a pantalla completa y, al
tocar una parcela, se anota un dato (peso de cosecha, grados Brix, altura de planta… u otro
con su nombre). Lo anotado queda en el módulo Mediciones del ensayo (una planilla por tipo de
dato, con la fecha exacta) y el peso de cosecha también en el Calendario de cosecha."""
from __future__ import annotations

import datetime as _dt

from kivy.metrics import dp
from kivymd.uix.boxlayout import MDBoxLayout

import quick as Q
import trial_design as T
from ui import theme
from ui.common import form_dialog, pick_dialog
from ui.plantas_ui import PlScreen, _screen, app, card, field, ic, lbl, pill, section

GREEN = "#1F3B2D"
TYPES_KEY = "quick_types"         # tipos de dato agregados a mano
LAST_KEY = "quick_last_type"      # el último usado
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
DAYS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


def _get(key, default):
    from platform_utils import global_get
    try:
        return global_get(key, default)
    except Exception:  # noqa: BLE001
        return default


def _set(key, value):
    from platform_utils import global_set
    try:
        global_set(key, value)
    except Exception:  # noqa: BLE001
        pass


def all_labels() -> list[str]:
    return Q.labels(_get(TYPES_KEY, []) or [])


def day_text(d: _dt.date) -> str:
    t = _dt.date.today()
    pre = "Hoy · " if d == t else "Ayer · " if d == t - _dt.timedelta(days=1) else ""
    return f"{pre}{DAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]}"


def trials() -> list[dict]:
    """Ensayos (no predios) con su diseño enlazado: [{ws, design}] y los diseños sin ensayo."""
    import design_trial as DT
    from ui.design_ui import store
    designs = store().all()
    out, used = [], set()
    for ws in app().workspaces.list():
        if ws.get("profile") == "predio":
            continue
        d = DT.find_design(designs, ws.get("code", ""), ws.get("name", ""))
        if d:
            used.add(d["uid"])
        out.append({"ws": ws, "design": d})
    loose = [d for d in designs if d["uid"] not in used]
    return out, loose


# ============================================================================ inicio
class QuickHome(PlScreen):
    def on_pre_enter(self, *_):
        self.title = "Registros rápidos"
        self.actions = []
        self.refresh()

    def refresh(self, *_):
        body = self.clear()
        k = card()
        k.add_widget(lbl("Elija un ensayo: se abre su plano y, al tocar una parcela, anota el dato "
                         "(peso de cosecha, grados Brix, altura de planta u otro). Queda también en "
                         "Mediciones del ensayo.", 13, False, theme.MUTED))
        body.add_widget(k)
        rows, loose = trials()
        withd = [r for r in rows if r["design"]]
        if withd:
            body.add_widget(section("Ensayos con plano"))
            for r in withd:
                body.add_widget(self._row(r))
        nod = [r for r in rows if not r["design"]]
        if nod:
            body.add_widget(section("Ensayos sin diseño"))
            for r in nod:
                body.add_widget(lbl(f"{r['ws']['name']} · {r['ws']['code']}: sin plano (enlácelo desde Fenología "
                                    "› «Enlazar un diseño de ensayo»).", 12.5, False, theme.MUTED))
        if loose:
            body.add_widget(section("Diseños sin ensayo de muestreo"))
            body.add_widget(lbl(", ".join(d["name"] for d in loose) + ". Conviértalos en ensayo desde Diseño de "
                                "ensayos (botón «Convertir en ensayo») para anotar sus datos.", 12.5, False, theme.MUTED))

    def _row(self, r):
        ws, d = r["ws"], r["design"]
        k = card()
        line = MDBoxLayout(size_hint_y=None, height=dp(52), spacing=dp(8))
        col = MDBoxLayout(orientation="vertical", adaptive_height=True, pos_hint={"center_y": .5})
        col.add_widget(lbl(f"[b]{ws['name']}[/b]", 16, False, GREEN))
        what = f"{len(d['blocks'])} sectores" if T.is_sectors(d) else f"{len(d['rows'])} hileras"
        col.add_widget(lbl(f"{ws['code']} · plano «{d['name']}» · {what}", 12, False, theme.MUTED))
        line.add_widget(col)
        line.add_widget(pill("Abrir", lambda w=ws: open_trial(w["id"]), True, 84, GREEN, 40, 14))
        k.add_widget(line)
        return k


# ============================================================================ plano
class QuickTrial(PlScreen):
    ws_id = None
    day = None
    lab = ""

    def on_pre_enter(self, *_):
        a = app()
        if self.ws_id is not None and (a.workspace or {}).get("id") != self.ws_id:
            a.open_workspace(self.ws_id, target=None)      # los datos quedan en ESTE ensayo
        self.title = (a.workspace or {}).get("name", "Registros rápidos")
        self.actions = [["table-large", lambda x: self.open_measures(), "Ver en Mediciones"]]
        self.day = self.day or _dt.date.today()
        labs = all_labels()
        self.lab = self.lab or _get(LAST_KEY, labs[0]) or labs[0]
        self.refresh()

    # ------------------------------------------------------------ datos del ensayo
    def _link(self):
        import design_trial as DT
        from ui.design_ui import store
        a = app()
        ws = a.workspace or {}
        d = DT.find_design(store().all(), ws.get("code", ""), ws.get("name", ""))
        if d is None:
            return None, {}, []
        vs = a.db.list_varieties()
        names = a.db.treatment_names() if a.db.is_trial else {}
        try:
            mapping = DT.parcel_map(d, ws.get("code", ""), vs, names)
        except Exception as exc:  # noqa: BLE001 - un diseño raro no debe cerrar la pantalla
            print("registros rápidos:", exc)
            mapping = {}
        return T.normalize(d), mapping, vs

    def refresh(self, *_):
        from kivy.core.window import Window
        a = app()
        body = self.clear()
        d, mapping, vs = self._link()
        if d is None:
            body.add_widget(lbl("Este ensayo no tiene un diseño enlazado.", 14, True))
            return
        self._d, self._mapping = d, mapping
        self._names = {v["id"]: v["name"] for v in vs}
        self._key_of = {vid: k for k, vid in mapping.items()}
        recs = Q.records(a.db, self.lab, self.day)
        self._recs = recs
        values = {vid: Q.fmt(r[-1][1]) for vid, r in recs.items()}
        done = {vid: True for vid in recs}
        # arriba, compacto: qué dato, qué día y cuántas parcelas lo tienen
        top = MDBoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        top.add_widget(pill(f"Dato: {self.lab}", self.choose_type, True, None, GREEN, 40, 13))
        top.add_widget(pill(day_text(self.day), self.choose_day, False, 130, GREEN, 40, 13))
        body.add_widget(top)
        n = len(set(mapping.values()))
        body.add_widget(lbl(f"{len([v for v in recs if v in set(mapping.values())])}/{n} parcelas con dato este día · "
                            "toque una parcela para anotar", 12, False, theme.MUTED))
        w = max(dp(240), Window.width - dp(28))
        if T.is_sectors(d):
            body.add_widget(self._sectors_map(d, mapping, values, w, Window.height - dp(200)))
        else:
            from ui.plan_sampling import PlanSampling
            body.add_widget(PlanSampling(d, mapping, done, self.tap, width=w, values=values,
                                         min_h=Window.height - dp(200)))
        if not mapping:
            body.add_widget(lbl("Ninguna parcela del plano está enlazada con el ensayo: revise el enlace en "
                                "Fenología (bajo el plano, «Ajustar enlace»).", 12.5, True, "#A8184A"))

    def _sectors_map(self, d, mapping, values, w, h):
        from ui.sector_map import SectorMap, load_map
        from ui.theme import c
        plan = load_map(d.get("place") or "AM")
        if not plan:
            return lbl("No hay mapa de sectores de este predio en el teléfono.", 13, True)
        cols = {t["code"]: t["color"] for t in d["treatments"]}
        self._by_sid = {b["sid"]: mapping.get((b["code"], b["rep"])) for b in d["blocks"]}
        mp = SectorMap(plan, on_select=lambda sid: self._by_sid.get(sid) and self.tap(self._by_sid[sid]),
                       size_hint_y=None, height=max(dp(300), h), zoomable=True)
        mp.satellite = bool(plan.get("geo"))
        mp.fill = {b["sid"]: c(cols.get(b["code"], "#888888"))[:3] for b in d["blocks"]}
        mp.fill_text = {b["sid"]: f"{b['code']} R{b['rep'] + 1}"
                        + (f" · {values[self._by_sid[b['sid']]]}" if values.get(self._by_sid.get(b["sid"])) else "")
                        for b in d["blocks"]}
        return mp

    # ------------------------------------------------------------ elegir dato y día
    def choose_type(self):
        labs = all_labels()
        items = [(x, "", (lambda x=x: self.set_type(x))) for x in labs]
        items.append(("Otro dato…", "Escriba su nombre (p. ej. «Color de fruto» o «Daño por sol (%)»)", self.new_type))
        pick_dialog("¿Qué dato va a anotar?", items)

    def set_type(self, lab):
        self.lab = lab
        _set(LAST_KEY, lab)
        self.refresh()

    def new_type(self):
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))
        f_name = field("Nombre del dato (p. ej. «Color de fruto»)")
        f_unit = field("Unidad (opcional: kg, cm, %…)")
        box.add_widget(f_name)
        box.add_widget(f_unit)

        def ok(_):
            lab = Q.label(f_name.text, f_unit.text)
            if not lab:
                app().toast("Escriba el nombre del dato")
                return False
            custom = list(_get(TYPES_KEY, []) or [])
            if lab not in custom:
                custom.append(lab)
                _set(TYPES_KEY, custom)
            self.set_type(lab)
        form_dialog("Otro dato", box, ok, ok_text="USAR")

    def choose_day(self):
        t = _dt.date.today()
        items = [(day_text(t - _dt.timedelta(days=i)), "", (lambda i=i: self.set_day(t - _dt.timedelta(days=i))))
                 for i in range(0, 8)]
        items.append(("Otra fecha…", "Escríbala como día-mes-año", self.other_day))
        pick_dialog("¿De qué día es el dato?", items)

    def set_day(self, d):
        self.day = d
        self.refresh()

    def other_day(self):
        box = MDBoxLayout(orientation="vertical", adaptive_height=True)
        f = field("Fecha (p. ej. 14-12-2026)", self.day.strftime("%d-%m-%Y"))
        box.add_widget(f)

        def ok(_):
            import re
            m = re.match(r"\s*(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})\s*$", f.text)
            try:
                y = int(m.group(3)) if m else 0
                self.set_day(_dt.date(y + 2000 if y < 100 else y, int(m.group(2)), int(m.group(1))))
            except (AttributeError, ValueError):
                app().toast("Fecha no válida: use día-mes-año")
                return False
        form_dialog("Otra fecha", box, ok, ok_text="LISTO")

    # ------------------------------------------------------------ anotar
    def tap(self, vid):
        a = app()
        key = self._key_of.get(vid)
        tr = T.treatment(self._d, key[0]) if key else None
        reps = self._d["reps"]
        rep_name = reps[key[1]]["name"] if key and key[1] < len(reps) else ""
        title = f"{key[0]} · {rep_name}" if key else self._names.get(vid, "")
        st = {"lab": self.lab}
        box = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6))
        f_val = field("Dato", "")
        f_note = field("Nota (opcional)")

        def draw():
            box.clear_widgets()
            box.add_widget(lbl(f"{ic('square-rounded', (tr or {}).get('color', '#888888'), 16)} "
                               f"{(tr or {}).get('name') or self._names.get(vid, '')} · {day_text(self.day)}", 13))
            box.add_widget(section("Dato"))
            box.add_widget(pill(f"{st['lab']} · cambiar", pick_type, True, None, GREEN, 38, 13))
            f_val.hint_text = st["lab"]
            box.add_widget(f_val)
            box.add_widget(f_note)
            prev = Q.records(a.db, st["lab"], self.day).get(vid) or []
            if prev:
                box.add_widget(lbl("Ya anotado este día: " + " · ".join(Q.fmt(v) + (f" ({n})" if n else "")
                                                                        for _d, v, n, _id in prev), 12, False, theme.MUTED))

        def pick_type():
            pick_dialog("¿Qué dato?", [(x, "", (lambda x=x: (st.update(lab=x), draw()))) for x in all_labels()])

        def ok(_):
            v = Q.parse_value(f_val.text)
            if v is None:
                a.toast("Escriba el dato")
                return False
            Q.save(a.db, vid, st["lab"], v, self.day, f_note.text)
            msg = f"{st['lab']}: {Q.fmt(v)} · guardado también en Mediciones"
            if st["lab"] == Q.HARVEST and key and self._to_calendar(key, v):
                msg += " y en el Calendario de cosecha"
            a.toast(msg)
            if st["lab"] != self.lab:
                self.lab = st["lab"]
                _set(LAST_KEY, self.lab)
            self.refresh()
        draw()
        form_dialog(title, box, ok, ok_text="GUARDAR")

    def _to_calendar(self, key, kg) -> bool:
        """El peso de cosecha de la parcela, a la pasada de ese día del Calendario de cosecha."""
        try:
            import cosecha as K
            from ui import cosecha_ui as CU
            import design_trial as DT
            ws = app().workspace or {}
            st = CU.store()
            site = st.get(K.ws_uid(ws.get("code", "")))
            if site is None:
                site = next((s for s in st.all() if s.get("design") == self._d["uid"]
                             or DT.name_key(s.get("name")) == DT.name_key(ws.get("name"))), None)
            if site is None:
                return False
            if not Q.harvest_into_calendar(site, key[0], key[1], self.day, kg):
                return False
            st.save(site)
            CU.sync_now()
            return True
        except Exception as exc:  # noqa: BLE001
            print("registros rápidos → cosecha:", exc)
            return False

    def open_measures(self):
        """El módulo Mediciones del ensayo (pestaña Datos)."""
        a = app()
        a.open_workspace((a.workspace or {}).get("id"))          # el inicio del ensayo (lo arma si falta)
        try:
            a.sm.get_screen("home").on_tab("data")
        except Exception:  # noqa: BLE001
            pass


def open_home():
    _screen(QuickHome, "rapidos")
    app().go("rapidos")


def open_trial(ws_id):
    s = _screen(QuickTrial, "rapidos_ensayo")
    if s.ws_id != ws_id:
        s.lab, s.day = "", None
    s.ws_id = ws_id
    if app().sm.current == "rapidos_ensayo":
        s.on_pre_enter()
    app().go("rapidos_ensayo")
