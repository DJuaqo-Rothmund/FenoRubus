"""
ui/sampling.py
==============
Muestreo semanal: pestaña principal, filas por variedad/parcela, temporada.
(Antes en ui/screens.py; el diseño está en ui/kv/.)
"""
from __future__ import annotations

import datetime as _dt
import perf
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ColorProperty, NumericProperty, StringProperty
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.screen import MDScreen
import phenology as ph
from ui import theme
from ui.theme import c
from ui.common import (GlassButton, LongPress, app, bbch_tag_colors, confirm, fast_clear,
    form_dialog, pick_dialog, themed, thumb_widget)


class SettingsScreen(MDScreen):
    """Ajustes con dos pestañas: «General» y «Registros». Desde la pantalla de inicio se
    abre solo «General» (general_only), sin entrar a un ensayo o predio."""
    general_only = BooleanProperty(False)

    def on_general_only(self, _w, only):
        """Solo «General»: la fila de pestañas se SACA (oculta y desactivada seguía tomando
        los toques junto a la flecha de volver)."""
        row = getattr(self, "_tabs_row", None) or self.ids.tabs.__self__
        # Referencia fuerte a la fila (`__self__`: el objeto real; lo que entrega `ids` es solo
        # una referencia débil): al sacarla de la pantalla, Kivy la borraba de la memoria y
        # Ajustes fallaba al abrirlo de nuevo.
        self._tabs_row = row
        if only and row.parent:
            self._tabs_box = row.parent
            row.parent.remove_widget(row)
        elif not only and not row.parent and getattr(self, "_tabs_box", None):
            self._tabs_box.add_widget(row, index=len(self._tabs_box.children) - 1)

    def on_pre_enter(self, *_):
        self.ids.var_seg.text = "Registros"
        self.show("general" if self.general_only else (self.ids.pages.current or "general"), defer=False)

    def on_enter(self, *_):
        # La lista de variedades se arma en un momento libre, no al tocar la pestaña.
        if not getattr(self.ids.varieties, "_rows", None):
            Clock.schedule_once(lambda *_: self.ids.varieties.refresh(), 0.4)

    def show(self, page: str, defer: bool = True):
        self.ids.pages.current = page   # el cambio de pestaña se ve al instante
        tab = self.ids.settings if page == "general" else self.ids.varieties
        if defer:
            Clock.schedule_once(lambda *_: tab.refresh(), 0)
        else:
            tab.refresh()


@themed(code_bg=("BERRY_SOFT", None), code_fg=("LEAF_DARK", None))
class VarietyRow(LongPress, GlassButton):
    """Fila del muestreo. Mantener presionado 3 s sobre un punto de la fenología unificada:
    cambiar su nombre."""
    kicker = StringProperty()      # parcela «T1R1» (chica) cuando el tratamiento tiene nombre
    title = StringProperty()
    subtitle = StringProperty()
    photos = NumericProperty(0)
    photo_tag = StringProperty()
    code_tag = StringProperty()
    code_bg = ColorProperty(c(theme.BERRY_SOFT))
    code_fg = ColorProperty(c(theme.LEAF_DARK))
    done = BooleanProperty(False)
    variety_id = NumericProperty()
    thumb_src = StringProperty("")
    primo_tag = StringProperty("")    # «P 35» si esa semana se registró primocaña (opcional)
    accent = ColorProperty((0, 0, 0, 0))   # color del tratamiento en el diseño (barra a la izquierda)

    def on_primo_tag(self, *_):
        """La insignia de primocaña existe solo si hay dato (si no, no ocupa lugar)."""
        from kivy.factory import Factory
        tag = getattr(self, "_ptag", None)
        if self.primo_tag and tag is None:
            tag = self._ptag = Factory.Tag(text=self.primo_tag, bg=c("#F8DCE4"), fg=c("#A8184A"),
                                           pos_hint={"right": 1})
            self.ids.tags.add_widget(tag, index=0)
        elif self.primo_tag:
            tag.text = self.primo_tag
        elif tag is not None:
            self.ids.tags.remove_widget(tag)
            self._ptag = None


def season_dialog(on_done=None):
    """Elegir temporada (abril-marzo): cambia la temporada de toda la app."""
    a = app()
    items = []
    for s in a.db.season_list():
        first, last = s["first"], s["last"]
        n = s["records"]
        sub = (f"{first.day} {ph.MESES[first.month - 1][:3]} {first.year} – "
               f"{last.day} {ph.MESES[last.month - 1][:3]} {last.year} · "
               + (f"{n} registro{'s' if n != 1 else ''}" if n else "sin registros")
               + (" · en curso" if s["current"] else ""))

        def choose(season=s["season"]):
            a.set_season(season)
            if on_done:
                on_done()
        accent = c(theme.LEAF) if s["season"] == a.season else None
        items.append((s["title"], sub, choose, accent))
    pick_dialog("Temporada", items)


def rename_unit_dialog(variety_id: int, on_done=None):
    """Nombre propio de un punto de la fenología unificada (p. ej. «T1 · Planta del poste»).
    Vacío = vuelve al nombre automático. Solo los puntos (las parcelas y variedades se
    renombran en Ajustes)."""
    from kivy.factory import Factory
    a = app()
    v = a.db.get_variety(variety_id)
    if not v or not v.get("pheno_unit"):
        a.toast("Solo los puntos de la fenología unificada se renombran aquí (el resto, en Ajustes › Registros).")
        return
    auto = a.db.unit_auto_name(v)
    form = MDBoxLayout(orientation="vertical", adaptive_height=True, spacing=dp(6), padding=(0, dp(8), 0, 0))
    f = Factory.Field(hint_text="Nombre del punto", text=v["name"])
    form.add_widget(f)
    form.add_widget(MDLabel(text=f"Vacío = nombre automático («{auto}»). Los registros y fotos siguen en el punto.",
                            font_style="Caption", adaptive_height=True, theme_text_color="Custom",
                            text_color=c(theme.MUTED)))

    def ok(_f):
        try:
            a.db.rename_pheno_unit(variety_id, f.text)
        except ValueError as exc:
            a.toast(str(exc))
            return False
        a.toast("Nombre del punto guardado")
        if on_done:
            on_done()

    form_dialog("Cambiar nombre del punto", form, ok)


def T_loc(d):
    import trial_design as T
    return T.location(d) or f"{len(d.get('rows', []))} hileras"


class SamplingTab(MDBoxLayout):
    extra = BooleanProperty(False)        # se ve el muestreo extra («Semana 44.5»)
    extra_text = StringProperty("+ Muestreo extra")

    def pick_season(self):
        season_dialog(self.refresh)

    @perf.timed("muestreo.refrescar lista")
    def refresh(self):
        a = app()
        week = a.week
        self.ids.season_chip.text = ph.season_title(a.season)
        start = _dt.date.fromisoformat(week["start_date"])
        end = a.db.week_end(week)
        self.extra = ph.is_extra(week)
        self.extra_text = ("Muestreo extra…" if self.extra
                           else ("Muestreo extra ›" if a.db.extra_week(week) else "+ Muestreo extra"))
        self.ids.week_kicker.text = ph.week_title(week).upper() + (" · MUESTREO EXTRA" if self.extra else "")
        self.ids.week_title.text = ph.week_label(start, extra=self.extra)
        self.ids.week_range.text = (f"{start.day} {ph.MESES[start.month - 1][:3]} – "
                                    f"{end.day} {ph.MESES[end.month - 1][:3]} {end.year}")
        rows = a.db.week_overview(week["id"])
        box = self.ids.rows
        # Las filas se reutilizan: crear/destruir widgets KivyMD es lo más costoso.
        cache = getattr(self, "_rows", {})
        if not rows:
            fast_clear(box)
            self._rows = {}
            is_predio = (getattr(a, "workspace", None) or {}).get("profile") == "predio"
            box.add_widget(MDLabel(
                text=("Aún no hay sectores en este predio. Agréguelos en Ajustes › Registros "
                      "(variedad, sector y equipo de riego)." if is_predio else
                      "Aún no hay variedades en este ensayo. Agréguelas en Ajustes › Registros."),
                font_style="Body2", adaptive_height=True, halign="center",
                theme_text_color="Custom", text_color=c(theme.MUTED)))
        elif list(cache) != [r["variety"]["id"] for r in rows]:
            fast_clear(box)
            cache = {}
            for r in rows:
                row = VarietyRow(variety_id=r["variety"]["id"])
                row.bind(on_release=lambda w: a.open_observation(w.variety_id, a.week["id"]))
                row.bind(on_long_press=lambda w: rename_unit_dialog(w.variety_id, self.refresh))
                cache[r["variety"]["id"]] = row
                box.add_widget(row)
            self._rows = cache
        complete = 0
        only_img = a.db.images_only          # ensayo «Solo imágenes»: basta una foto general
        self.ids.rows_caption.text = ("PARCELAS · toque para agregar fotos" if only_img else
                                      "VARIEDADES · toque para registrar")
        counts = {r["variety_id"]: r["n"] for r in a.db.query(
            "SELECT o.variety_id, COUNT(*) AS n FROM photos p JOIN observations o ON o.id = p.observation_id "
            "WHERE o.week_id=? GROUP BY o.variety_id", (week["id"],))} if only_img else {}
        names = a.db.bbch_names()
        pick = a.db.pheno_pick()
        self._link = self._design_link(rows)          # diseño del ensayo: colores y plano
        colors = self._link["colors"] if self._link else {}
        trt_names = a.db.treatment_names() if a.db.is_trial else {}
        from ui.common import _crop
        primo = a.db.primo_week_codes(a.week["id"]) if _crop().id == "frambuesa" else {}
        for r in rows:
            obs, photos, v = r["observation"], r["photos"], r["variety"]
            code = obs["bbch_code"] if obs else None
            n = len(photos)
            complete += (n >= 1) if only_img else (code is not None and n >= 1)   # basta una foto
            bg, fg = bbch_tag_colors(code)
            row = cache[v["id"]]
            row.title, row.kicker = a.db.parcel_labels(v, trt_names)
            if ph.is_unit(v):   # predio: la variedad (y su año) grande; equipo y sector, chico
                row.title, row.kicker = ph.unit_main(v), ph.unit_place(v)
            row.accent = c(colors[v["id"]]) if v["id"] in colors else (0, 0, 0, 0)
            if pick.get(v.get("uid")):          # fenología solo en algunas plantas de la parcela
                row.kicker = f"{row.kicker} · plantas {pick[v['uid']]}".strip(" ·")
            row.subtitle = (obs["bbch_label"] or ph.bbch_label(code, names)) if code is not None \
                else ("Foto sin estado asignado" if n else "Pendiente de registro")
            row.photos, row.photo_tag = n, ("SIN FOTOS" if not n else f"{n} FOTO" + ("S" if n > 1 else ""))
            row.code_tag = f"BBCH {ph.code_str(code)}" if code is not None else "BBCH —"
            row.code_bg, row.code_fg, row.done = bg, fg, code is not None
            if only_img:
                n = counts.get(v["id"], n)
                row.photos, row.photo_tag = n, ("SIN FOTOS" if not n else f"{n} FOTO" + ("S" if n > 1 else ""))
                row.subtitle = ((obs or {}).get("notes") or "Fotos de esta semana").split("\n")[0] if n \
                    else "Pendiente: sin fotos esta semana"
                row.code_tag = "LISTA" if n else "FALTA"
                row.code_bg, row.code_fg = ((c("#E3F1E7"), c("#2E7D5B")) if n else (c("#F8E5EA"), c("#A8184A")))
                row.done = bool(n)
            pc = primo.get(v["id"])        # primocaña: no cuenta para «completas» (es opcional)
            row.primo_tag = f"P {ph.code_str(pc)}" if pc is not None else ""
            thumb = photos.get("detail") or photos.get("canopy")
            src = thumb["path"] if thumb else ""
            if src != row.thumb_src or not row.ids.thumb_box.children:
                row.thumb_src = src
                fast_clear(row.ids.thumb_box)
                row.ids.thumb_box.add_widget(thumb_widget(src or None, icon="sprout-outline"))
        self._plan_view(rows, only_img, counts, box)
        total = max(1, len(rows))
        self.ids.progress.value = complete / total
        self.ids.progress_text.text = f"{complete}/{len(rows)} completas"
        # Semana no muestreada: casilla marcada, aviso y lista atenuada.
        skipped = bool(week.get("skipped"))
        self._loading_skip = True
        self.ids.skip_box.active = skipped
        self._loading_skip = False
        if skipped:
            self.ids.week_kicker.text += " · NO MUESTREADA"
            self.ids.progress_text.text = "omitida"
        if not box.disabled:
            box.opacity = .45 if skipped else 1
        # Semana recién completada (pasó de incompleta a completa mientras se registraba):
        # serpentinas y «SEMANA x · COMPLETADA». Abrir una semana ya completa no lo repite.
        done = bool(rows) and complete == len(rows) and not skipped
        state = self.__dict__.setdefault("_week_done", {})
        key = (getattr(a.db, "code", ""), week["id"])
        if done and state.get(key) is False:
            from ui import celebrate
            Clock.schedule_once(lambda *_: celebrate.week_completed(
                str(ph.iso_week(_dt.date.fromisoformat(week["start_date"]))[0])), .25)
        state[key] = done

    # ---------------------------------------------------------------- vista «Plano»
    def _design(self):
        """El diseño de este ensayo (si tiene), con su relación parcela → registro."""
        a = app()
        ws = getattr(a, "workspace", None) or {}
        if ws.get("profile") == "predio" or not ws:
            return None
        try:
            from ui.design_ui import store
            import design_trial as DT
            d = DT.find_design(store().all(), ws.get("code", ""), ws.get("name", ""))
        except Exception:
            return None
        return d

    def _show_list(self, box, show: bool):
        """Esconde la lista sin destruirla. Se saca del diseño (no basta con alto 0 y
        «disabled»: sus tarjetas quedaban en su lugar, invisibles, y se tragaban los toques
        del encabezado, como «Lista» o «Hoy»)."""
        holder = self.ids.plan_box.parent
        if show:
            if box.parent is None:
                holder.add_widget(box, index=holder.children.index(self.ids.plan_box) + 1)
            box.opacity, box.disabled = 1, False
        elif box.parent is not None:
            box.parent.remove_widget(box)

    def set_view(self, mode: str):
        self._mode = mode
        self.refresh()

    def _plan_view(self, rows, only_img, counts, box):
        a = app()
        tog, pbox = self.ids.view_toggle, self.ids.plan_box
        link = getattr(self, "_link", None)
        d = link["design"] if link else None
        fast_clear(pbox)
        if not self.ids.today_box.children:
            from ui.view_toggle import TodayChip
            chip = TodayChip()
            chip.bind(on_release=lambda *_: self.go_current())
            self.ids.today_box.add_widget(chip)
        if d is None:
            fast_clear(tog)
            tog.width, tog.opacity, tog.disabled = 0, 0, True
            self._show_list(box, True)
            ws = getattr(a, "workspace", None) or {}
            if rows and ws.get("profile") != "predio" and not a.db.images_only:
                from kivy.factory import Factory
                b = Factory.GhostButton(icon="link-variant", text="Enlazar un diseño de ensayo (plano y colores)")
                b.bind(on_release=lambda *_: self.link_design())
                pbox.add_widget(b)
            return
        mode = getattr(self, "_mode", "lista")
        tog.opacity, tog.disabled = 1, False
        tog.width = dp(92)
        if not tog.children:
            from ui.view_toggle import ViewToggle
            tog.add_widget(ViewToggle(on_mode=self.set_view))
        tog.children[0].mode = mode
        self._show_list(box, mode != "plano")     # la lista se esconde sin destruirla
        if mode != "plano":
            return
        import trial_design as T
        from ui.plan_sampling import PlanSampling
        mapping = link["mapping"]
        done = {}
        for r in rows:
            v, obs = r["variety"], r["observation"]
            n = len(r["photos"])
            if only_img:
                n = counts.get(v["id"], n)
                done[v["id"]] = n >= 1
            else:
                done[v["id"]] = bool(obs and obs["bbch_code"] is not None and n >= 1)
        n_ok = sum(1 for vid in set(mapping.values()) if done.get(vid))
        pbox.add_widget(MDLabel(
            text=(f"{d['name']} · {n_ok}/{len(set(mapping.values()))} parcelas completas · toque una parcela "
                  "para registrar"), font_style="Caption", adaptive_height=True,
            theme_text_color="Custom", text_color=c(theme.MUTED)))
        week_id = a.week["id"]
        plan = PlanSampling(d, mapping, done, lambda vid: a.open_observation(vid, week_id),
                            width=max(dp(200), self.width - dp(32)))
        pbox.add_widget(plan)
        legend = MDLabel(markup=True, adaptive_height=True, font_style="Caption",
                         theme_text_color="Custom", text_color=c(theme.MUTED))
        from ui.plantas_ui import ic
        legend.text = (f"{ic('check-circle', '#2E7D5B', 12)} Completa (color lleno)    "
                       f"{ic('checkbox-blank-outline', '#A8184A', 12)} Pendiente (color suave)")
        if len(mapping) < sum(len(T.groups(row)) for row in T.normalize(d)["rows"]):
            legend.text += ("    Gris: sin fenología (solo mediciones)" if a.db.pheno_pick()
                            else "    Gris: sin parcela en el ensayo")
        pbox.add_widget(legend)
        pbox.add_widget(self._link_card(link))

    # ---------------------------------------------------------------- enlace con el diseño
    def _design_link(self, rows):
        """{design, mapping {(código, rep): id}, tmap {código: n.º de tratamiento}, colors {id: hex}}."""
        a = app()
        d = self._design() if rows else None
        if d is None:
            return None
        import design_trial as DT
        import trial_design as T
        code = (a.workspace or {}).get("code", "")
        names = a.db.treatment_names() if a.db.is_trial else {}
        varieties = [r["variety"] for r in rows]
        try:
            mapping = DT.parcel_map(d, code, varieties, names)
            nums = sorted({v["treatment"] for v in a.db.list_varieties()
                           if v.get("treatment") is not None and v["treatment"] >= 0})
            tmap = DT.treatment_map(d, code, nums, names) if a.db.is_trial else {}
        except Exception as exc:  # noqa: BLE001 - un diseño raro no debe romper el muestreo
            print("enlace con el diseño:", exc)
            return None
        cols = {t["code"]: t["color"] for t in T.normalize(d)["treatments"]}
        colors = {vid: cols.get(k[0], "#888888") for k, vid in mapping.items()}
        # el resto de las parcelas de un tratamiento enlazado (p. ej. sin fenología) también
        by_num = {n: cols.get(cd) for cd, n in tmap.items()}
        for v in varieties:
            if v["id"] not in colors and v.get("treatment") in by_num and by_num[v["treatment"]]:
                colors[v["id"]] = by_num[v["treatment"]]
        return {"design": d, "mapping": mapping, "tmap": tmap, "colors": colors}

    def _link_card(self, link):
        """«Enlazado con el diseño…»: qué tratamiento del diseño es cuál del ensayo."""
        from kivy.factory import Factory
        from ui.plantas_ui import ic
        a = app()
        d, tmap = link["design"], link["tmap"]
        import trial_design as T
        nd = T.normalize(d)
        names = a.db.treatment_names() if a.db.is_trial else {}
        k = Factory.PaperCard()
        k.add_widget(Factory.SectionLabel(text="ENLACE CON EL DISEÑO"))
        lines = []
        for t in nd["treatments"]:
            n = tmap.get(t["code"])
            right = (f"T{n}" + (f" {names[n]}" if names.get(n) else "")) if n is not None else "[color=#A8184A]sin enlazar[/color]"
            lines.append(f"{ic('square-rounded', t['color'], 13)} [b]{t['code']}[/b] {t.get('name', '')}  {ic('arrow-right', '#5B6B60', 12)}  {right}")
        k.add_widget(MDLabel(text=f"«{nd['name']}» · mismos colores en la lista, el plano y los datos.\n"
                                  + "\n".join(lines), markup=True, font_style="Caption", adaptive_height=True,
                             theme_text_color="Custom", text_color=c(theme.INK)))
        if a.db.is_trial:
            b = Factory.GhostButton(icon="link-variant", text="Ajustar enlace")
            b.bind(on_release=lambda *_: self.link_dialog(link))
            k.add_widget(b)
        return k

    def link_design(self):
        """Elegir el diseño de este ensayo (sin cambiar el ensayo: solo se anota en el diseño)."""
        import design_trial as DT
        from ui.common import pick_dialog
        from ui.design_ui import store, sync_now
        a = app()
        ds = [d for d in store().all() if not d.get("plant_trial")]
        if not ds:
            a.toast("No hay diseños de ensayo todavía (Inicio › Diseño de ensayos)")
            return
        code = (a.workspace or {}).get("code", "")

        def pick(d):
            nums = sorted({v["treatment"] for v in a.db.list_varieties()
                           if v.get("treatment") is not None and v["treatment"] >= 0})
            DT.link_to_workspace(d, code, nums, a.db.treatment_names() if a.db.is_trial else {})
            store().save(d)
            sync_now()
            self._mode = "plano"
            a.toast(f"Enlazado con «{d['name']}» · revise el enlace bajo el plano")
            self.refresh()
        pick_dialog("Diseño de este ensayo", [(d["name"], ("enlazado con otro ensayo: " + d["ws"]) if d.get("ws") and d["ws"] != code
                                                else T_loc(d), lambda d=d: pick(d)) for d in ds],
                    subtitle="El ensayo y sus registros no cambian: solo se anota el enlace en el diseño.")

    def link_dialog(self, link):
        """Elegir, para cada tratamiento del diseño, su tratamiento del ensayo. Queda guardado en
        el diseño (viaja a la web y a los otros teléfonos)."""
        from kivymd.uix.boxlayout import MDBoxLayout as Box
        from ui.common import form_dialog
        from ui.plantas_ui import ic
        import trial_design as T
        a = app()
        d = link["design"]
        nd = T.normalize(d)
        names = a.db.treatment_names()
        nums = a.db.trial_nums()
        sel = dict(link["tmap"])
        form = Box(orientation="vertical", adaptive_height=True, spacing=dp(6), padding=(0, dp(8), 0, 0))

        def build():
            fast_clear(form)
            for t in nd["treatments"]:
                form.add_widget(MDLabel(text=f"{ic('square-rounded', t['color'], 14)} [b]{t['code']}[/b] {t.get('name', '')}",
                                        markup=True, adaptive_height=True, font_style="Body2"))
                from kivy.uix.stacklayout import StackLayout
                from ui.plantas_ui import pill
                wrap = StackLayout(size_hint_y=None, spacing=dp(4))
                wrap.bind(minimum_height=wrap.setter("height"))
                for n in nums:
                    lab = f"T{n}" + (f" {names[n][:12]}" if names.get(n) else "")
                    b = pill(lab, lambda n=n, code=t["code"]: (sel.update({code: n}), build()),
                             sel.get(t["code"]) == n, max(64, 7 * len(lab) + 24), t["color"], 32, 12)
                    wrap.add_widget(b)
                form.add_widget(wrap)
        build()

        def ok(_):
            from ui.design_ui import store, sync_now as sync_designs
            cur = store().get(d["uid"]) or d
            cur["ws"] = (a.workspace or {}).get("code", "")
            cur["ws_map"] = {k: int(v) for k, v in sel.items()}
            store().save(cur)
            try:
                sync_designs()
            except Exception:  # noqa: BLE001
                pass
            a.toast("Enlace guardado")
            self.refresh()
        form_dialog("Enlace con el diseño", form, ok)

    def set_skipped(self, active: bool):
        """Marca/desmarca la semana como «no muestreada»: se excluye de los informes de
        período, por variedad y matriz (los datos, si los hubiera, no se borran)."""
        if getattr(self, "_loading_skip", False):
            return
        a = app()
        if bool(a.week.get("skipped")) == bool(active):
            return
        a.db.set_week_skipped(a.week["id"], active)
        a.week = a.db.get_week(a.week["id"])
        a.toast(f"{ph.week_title(a.week)} marcada como no muestreada: no aparecerá en los informes"
                if active else f"{ph.week_title(a.week)} vuelve a incluirse en los informes")
        self.refresh()

    def open_measures(self):
        open_measures_menu()

    def shift_week(self, delta: int):
        """Semana anterior / siguiente sin tope (2020-2050), pasando por el muestreo extra
        si lo hay (44 → 44.5 → 45): al cruzar el 1 de abril pasa sola a la temporada que
        corresponde."""
        a = app()
        nxt = a.db.next_week(a.week, delta)
        start = _dt.date.fromisoformat(nxt["start_date"])
        if start + _dt.timedelta(days=6) < ph.FIRST_BROWSE or start > ph.LAST_BROWSE:
            a.toast("Las semanas van de 2020 a 2050.")
            return
        a.week = nxt
        a.season = a.week["season"]
        self.refresh()

    # ------------------------------------------------------- muestreo extra
    def extra_action(self):
        a = app()
        if self.extra:
            week = a.week
            pick_dialog(f"Muestreo extra · {ph.format_date_es(_dt.date.fromisoformat(week['start_date']))}", [
                ("Cambiar la fecha", "Otro día de la misma semana", lambda: self.pick_extra_date(week)),
                (f"Ir a la {ph.week_title(a.db.regular_week(week)).split(',')[0]}", "El primer muestreo de la semana",
                 lambda: self._go(a.db.regular_week(week))),
                ("Quitar el muestreo extra", "Se borra lo registrado en él", self.delete_extra, theme.BERRY),
            ])
            return
        ex = a.db.extra_week(a.week)
        if ex:
            self._go(ex)
        else:
            self.pick_extra_date(a.week)

    def _go(self, week):
        a = app()
        a.week = week
        a.season = week["season"]
        self.refresh()

    def pick_extra_date(self, week):
        """Fecha del segundo muestreo: un día de la misma semana, después del primero."""
        a = app()
        from android_bridge import pick_date
        base = a.db.regular_week(week)
        first = _dt.date.fromisoformat(base["start_date"]) + _dt.timedelta(days=1)
        last = first + _dt.timedelta(days=5)
        today = _dt.date.today()
        cur = _dt.date.fromisoformat(week["start_date"]) if ph.is_extra(week) else \
            (today if first <= today <= last else first)

        def done(day):
            try:
                ex = a.db.add_extra_week(base, day)
            except ValueError as exc:
                a.toast(str(exc))
                return
            a.toast(f"{ph.week_title(ex)}: muestreo extra del {ph.format_date_es(day, False)}")
            self._go(ex)
        pick_date(cur, done, f"Fecha del muestreo extra ({ph.week_title(base).split(',')[0]})",
                  min_day=first, max_day=last)

    def delete_extra(self):
        a = app()
        week = a.week
        n = a.db.query_one("SELECT COUNT(*) AS n FROM observations WHERE week_id=? AND "
                           "(bbch_code IS NOT NULL OR EXISTS (SELECT 1 FROM photos p WHERE p.observation_id=observations.id))",
                           (week["id"],))["n"]

        def go():
            base = a.db.regular_week(week)
            a.db.delete_extra_week(week)
            a.toast(f"Muestreo extra quitado ({ph.week_title(week).split(',')[0]})")
            self._go(base)
        confirm("Quitar el muestreo extra",
                (f"Tiene {n} registro(s) con estado o fotos: se borran junto con el muestreo extra. "
                 if n else "") + "¿Quitar el muestreo extra de esta semana?",
                [("Quitar", go)])

    def pick_week_date(self):
        """Tocar «Semana del …»: calendario; cualquier día lleva a la semana que lo contiene
        (el título muestra su primer día)."""
        a = app()
        from android_bridge import pick_date
        start = _dt.date.fromisoformat(a.week["start_date"])

        def go(day):
            if day < ph.FIRST_BROWSE or day > ph.LAST_BROWSE:
                a.toast("Las semanas van de 2020 a 2050.")
                return
            a.week = a.db.week_for_date(day)
            a.season = a.week["season"]
            self.refresh()
        pick_date(start, go, "Ir a la semana de…")

    def move_week_dialog(self):
        """Mantener 3 s «Semana del …»: mover TODO lo de esta semana a otra (se muestreó
        esta semana pero se anotó en la hoja de otra)."""
        a = app()
        src = a.week
        info = a.db.week_data_summary(src["id"])
        if not info["total"]:
            a.toast("Esta semana no tiene datos para mover.")
            return

        def name(w):
            return f"{w['label']} · {ph.week_title(w).split(',')[0]}"

        def ask(dst):
            if dst["id"] == src["id"]:
                a.toast("Elija una semana distinta.")
                return
            have = a.db.week_data_summary(dst["id"])
            what = self._week_what(info)
            if not have["total"]:
                confirm("Mover datos de semana",
                        f"Pasar {what} de «{name(src)}» a «{name(dst)}» (que está vacía).",
                        [("Mover", lambda: self._do_move(src, dst))])
                return
            names = ", ".join(have["names"][:6]) + ("…" if len(have["names"]) > 6 else "")
            confirm("¿Está seguro?",
                    f"«{name(dst)}» YA TIENE DATOS: {self._week_what(have)}"
                    + (f" ({names})" if names else "") + ".\n\n"
                    f"Si mueve igual, {what} pasan allá; si una parcela tiene registro en ambas "
                    "semanas, se JUNTAN: las fotos se suman, el estado BBCH se completa si faltaba "
                    "(si ambos tienen, queda el de destino y el otro se anota en las notas). "
                    "No se pierde nada.",
                    [("Revisar destino", lambda: self._go(dst)),
                     ("Mover igual", lambda: self._do_move(src, dst))])

        def pick_other():
            from android_bridge import pick_date
            start = _dt.date.fromisoformat(src["start_date"][:10])

            def go(day):
                if day < ph.FIRST_BROWSE or day > ph.LAST_BROWSE:
                    a.toast("Las semanas van de 2020 a 2050.")
                    return
                ask(a.db.week_for_date(day))
            pick_date(start, go, "Mover a la semana de…")

        prev, nxt = a.db.next_week(src, -1), a.db.next_week(src, 1)

        def sub(w):
            n = a.db.week_data_summary(w["id"])["total"]
            return "Vacía" if not n else f"Tiene {n} dato(s): pedirá confirmación"
        pick_dialog(f"Mover {self._week_what(info)}", [
            (f"A la anterior: {name(prev)}", sub(prev), lambda: ask(prev)),
            (f"A la siguiente: {name(nxt)}", sub(nxt), lambda: ask(nxt)),
            ("Elegir otra semana…", "Calendario: cualquier día de la semana de destino", pick_other),
        ])

    @staticmethod
    def _week_what(info: dict) -> str:
        parts = [f"{info['records']} registro(s)" if info["records"] else "",
                 f"{info['photos']} foto(s)" if info["photos"] else "",
                 f"{info['entries']} medición(es)" if info["entries"] else "",
                 f"{info['attachments']} adjunto(s)" if info["attachments"] else ""]
        return ", ".join(p for p in parts if p) or "sin datos"

    def _do_move(self, src, dst):
        a = app()
        try:
            res = a.db.move_week_data(src["id"], dst["id"])
        except ValueError as exc:
            a.toast(str(exc))
            return
        from ui.measures_ui import follow_labels
        follow_labels(getattr(a.db, "last_renames", []))        # las marcas de IA+ siguen a sus fotos
        self._go(a.db.get_week(dst["id"]))
        if a.db.get_setting("drive_enabled", False):
            a.drive.flush_async()      # en Drive, los archivos pasan a la carpeta de la nueva semana
        a.toast(f"Movidos a {dst['label']}: {res['records']} registro(s), {res['entries']} medición(es)"
                + (f". {res['merged']} se juntaron con el registro que ya había" if res["merged"] else ""))
        if a.home is not None:
            a.refresh_home()

    def go_current(self):
        a = app()
        a.week = a.db.current_week()
        a.season = a.week["season"]
        self.refresh()


# Referencias a otras pantallas (al final: así no hay importaciones circulares).
from ui.measures_ui import open_measures_menu  # noqa: E402
