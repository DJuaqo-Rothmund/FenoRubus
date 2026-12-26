"""
AeonCrop — Cuaderno de campo digital para el seguimiento fenológico y
biométrico de ensayos (frambueso, arándano y cranberry).

Punto de entrada y navegación KivyMD.

    python main.py                 # escritorio (PC)
    buildozer android debug        # APK (ver README.md)
"""
from __future__ import annotations

import perf
import gc
import hashlib
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
import datetime as _dt
from functools import cached_property

os.environ.setdefault("KIVY_LOG_MODE", "PYTHON")
if os.name == "nt":
    # Windows: gráficos por ANGLE (DirectX), como Chrome. Funciona también en PCs de empresa,
    # escritorios remotos o máquinas virtuales que solo traen OpenGL 1.1.
    os.environ.setdefault("KIVY_GL_BACKEND", "angle_sdl2")

# Lo primero: la pantalla de carga animada de Android se queda hasta que la app termine de
# precargar (si no, el sistema la quitaría a los 5 s, en medio de la carga).
import splash_native  # noqa: E402

splash_native.hold()

from kivy.config import Config  # noqa: E402

# Rendimiento en gama media/baja: sin antialiasing multisample (MSAA duplica el
# costo de relleno en GPUs modestas; en pantallas de alta densidad no se nota).
Config.set("graphics", "multisamples", "0")
Config.set("kivy", "exit_on_escape", "0")
# Menos registro: cada línea de log de Kivy pasa por logcat y cuesta en teléfonos básicos.
Config.set("kivy", "log_level", "warning")

from kivy.clock import Clock, mainthread  # noqa: E402
from kivy.core.window import Window  # noqa: E402
from kivy.lang import Builder  # noqa: E402
from kivy.metrics import dp  # noqa: E402
from kivy.utils import platform  # noqa: E402
from kivymd.app import MDApp  # noqa: E402
from kivymd.uix.label import MDLabel  # noqa: E402
from kivymd.uix.screenmanager import MDScreenManager  # noqa: E402
from kivymd.uix.snackbar import MDSnackbar  # noqa: E402
from kivy.uix.floatlayout import FloatLayout  # noqa: E402
from kivy.uix.image import Image  # noqa: E402
from kivy.uix.screenmanager import FadeTransition, NoTransition  # noqa: E402

from kivy.base import EventLoopBase  # noqa: E402

from ui import theme  # noqa: E402

# Kivy quita la pantalla de carga en su primer cuadro; aquí la quita la app, cuando todo
# está precargado y el logo de Kivy va en el mismo cuadro que la animación nativa.
# Función con su nombre real (no lambda): el reloj de Kivy la busca por nombre en el
# objeto; con una lambda («<lambda>») fallaba en cada apertura.


def remove_android_splash(self, *args):
    """No hace nada: la pantalla de carga la quita splash_native.remove()."""


EventLoopBase.remove_android_splash = remove_android_splash

# Recolector de basura: menos revisiones de objetos nuevos (cada widget crea cientos) y
# lo ya cargado (pantallas, KivyMD) se congela para que las revisiones completas no lo
# recorran (ver _gc_freeze).
gc.set_threshold(5000, 15, 15)


def _gc_freeze():
    gc.collect(1)        # solo lo reciente (rápido); luego todo lo vivo queda fuera
    gc.freeze()

theme.install_palette()  # antes de cargar widgets KivyMD con color

from android_bridge import create_media, make_thumbnail, request_runtime_permissions  # noqa: E402
from notifications import ReminderManager  # noqa: E402
from platform_utils import data_subdir, get_data_dir, resource_path  # noqa: E402
from ui.screens import (AILabScreen, CropScreen, HomeScreen, LaunchScreen,  # noqa: E402
                        MeasureScreen, ObservationScreen,
                        PinForm, SectorsScreen, SettingsScreen, SplashScreen, StartScreen, TimelineScreen,
                        VarietyScreen,
                        WorkspacesScreen, form_dialog)
from workspaces import Workspaces  # noqa: E402
import crashguard  # noqa: E402
import background  # noqa: E402
from crashguard import PAUSED, step as _step  # noqa: E402

MIME = {".html": "text/html", ".zip": "application/zip", ".sqlite3": "application/x-sqlite3",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".pdf": "application/pdf"}


class AeonCropApp(MDApp):
    title = "AeonCrop"
    # Escala de los botones grandes del inicio: 1 en teléfono, hasta 1,6 en tablet.
    from kivy.properties import NumericProperty as _NP
    ui_k = _NP(1.0)

    def _ui_scale(self, *_):
        from kivy.metrics import dp as _dp
        self.ui_k = max(1.0, min(1.6, min(Window.size) / _dp(412)))

    # ------------------------------------------------------------ build
    def build(self):
        import crashguard
        crashguard.begin()     # rastro del arranque: si la vez anterior se cerró, modo seguro
        crashguard.install(notify=lambda text: self.toast(text))
        background.prepare()   # sincronizar con la app minimizada
        self.safe_mode = crashguard.previous_failure() is not None
        import native_input
        native_input.install()   # Android: campos de texto con el teclado real del teléfono
        try:
            import clip
            clip.install()       # copiar/pegar en español y con el portapapeles real de Android
        except Exception as exc:  # noqa: BLE001
            print("clip:", exc)
        # Cultivo (frambuesa, arándano o cranberry) y estilo: los últimos elegidos. Al abrir
        # se muestra igual la pantalla de cultivos; el último queda precargado detrás.
        import crops
        from platform_utils import global_get
        crops.activate(global_get("crop", crops.DEFAULT))
        style = global_get("style", theme.DEFAULT_STYLE)
        from platform_utils import global_set
        if not global_get("panel_v1", False):     # el Panel pasa a ser el diseño por defecto (una vez)
            global_set("panel_v1", True)
            if global_get("layout", None) in (None, "ilustrado"):
                global_set("layout", "panel")
        theme.configure(crops.current().id, style, global_get("layout", None) or theme.default_layout(style),
                        global_get("avatar", "ninguno"))
        self._loaded = (crops.current().id, theme.style, theme.avatar)
        theme.apply(self.theme_cls)
        theme.speed_up_theme_bindings()   # crear pantallas no se vuelve más lento con el uso
        Clock.schedule_interval(lambda *_: theme.purge_theme_observers(self.theme_cls), 20)
        if platform not in ("android", "ios"):
            Window.size = (412, 860)
        # Ensayos y predios: cada uno con su base; la común guarda IA, escala y ajustes.
        self.workspaces = Workspaces(get_data_dir())
        self._dbs: dict = {}
        self.workspace = self.workspaces.last()
        crashguard.step(f"base {self.workspace.get('code')}")
        self.db = self.open_db(self.workspace)
        self.reminders = ReminderManager(self.db)
        self.media = create_media(data_subdir("tmp"), self._desktop_file_chooser)
        self.week = self.db.current_week()
        self.season = self.week["season"]
        self._history: list[str] = []
        self.workers = ThreadPoolExecutor(max_workers=2)  # miniaturas y fotos
        self._file_manager = None

        crashguard.step("interfaz")
        # Solo la pantalla de apertura ahora; el resto del diseño se compila en segundo plano
        # mientras se ve su animación (antes, ~4 s con la pantalla de carga quieta).
        from ui import kvload
        Builder.load_file(resource_path("ui", "launch.kv"))
        kvload.start(kvload.design_files(resource_path("ui", "kv")))
        # Fundido corto: con pantallas translúcidas un deslizamiento superpondría contenidos.
        # Cambio de pantalla instantáneo: un fundido dibuja las DOS pantallas en texturas
        # intermedias en cada cuadro, lo más costoso para GPUs modestas.
        self.sm = MDScreenManager(transition=NoTransition())
        # Primero solo la pantalla de apertura (los tres frutos, igual a la de Android): el
        # primer cuadro aparece de inmediato; la de cultivos se arma en on_start.
        self.sm.add_widget(LaunchScreen(name="launch"))
        self.home = None
        Window.bind(on_keyboard=self._on_keyboard)
        Window.bind(size=self._ui_scale)
        self._ui_scale()
        Window.clearcolor = theme.c(theme.SPLASH_BG)  # sin destello entre presplash e inicio
        # Fondo difuminado (color de la fruta o del estilo) detrás de las pantallas translúcidas.
        root = FloatLayout()
        self._bg = Image(source=theme.BACKGROUND, fit_mode="fill")
        root.add_widget(self._bg)
        root.add_widget(self.sm)
        self._root = root
        self._mono = None
        self._apply_mono()
        return root

    def _apply_mono(self) -> None:
        """Colores «Contraste»: toda la app (íconos y fotos incluidos) pasa a blanco y negro con
        un efecto sobre las pantallas; con otros colores no hay efecto (no cuesta nada)."""
        want = theme.is_mono()
        if want and self._mono is None:
            # El fondo va dentro del efecto: lo translúcido se mezcla con él (sobre un fondo
            # vacío las tarjetas blancas salían grises).
            from kivy.uix.effectwidget import EffectWidget, MonochromeEffect
            for w in (self.sm, self._bg):
                self._root.remove_widget(w)
            self._mono = EffectWidget(effects=[MonochromeEffect()])
            self._mono.add_widget(self._bg)
            self._mono.add_widget(self.sm)
            self._root.add_widget(self._mono)
        elif not want and self._mono is not None:
            for w in (self.sm, self._bg):
                self._mono.remove_widget(w)
            self._root.remove_widget(self._mono)
            self._root.add_widget(self._bg)
            self._root.add_widget(self.sm)
            self._mono = None

    # ------------------------------------------------------- cultivos y estilos
    @perf.timed("cultivo.abrir")
    def _load_module(self, crop_id: str) -> None:
        """Abre los datos del cultivo y rehace la interfaz con sus colores (las pantallas
        se vuelven a construir: precarga en _preload_steps)."""
        import crops
        # Las bases del cultivo anterior no se cierran a la fuerza: una subida a Drive en
        # curso podría estar usándolas (se liberan solas).
        self._dbs = {}
        import sys
        if "ui.boxes" in sys.modules:       # IA+: las marcas son de cada cultivo
            sys.modules["ui.boxes"]._store = None
        for name in ("classifier", "reports", "drive", "pin", "sync"):
            self.__dict__.pop(name, None)
        for name in list(self.sm.screen_names):
            if name not in ("crops", "launch", "splash"):
                self.sm.remove_widget(self.sm.get_screen(name))
        self.home = None
        self._history = []
        crops.activate(crop_id)
        theme.configure(crop_id, None)
        theme.apply(self.theme_cls)
        self._bg.source = theme.BACKGROUND
        Window.clearcolor = theme.c(theme.SPLASH_BG)
        self.workspaces = Workspaces(get_data_dir())
        self.workspace = self.workspaces.last()
        self.db = self.open_db(self.workspace)
        self.reminders = ReminderManager(self.db)
        self.week = self.db.current_week()
        self.season = self.week["season"]
        self._loaded = (crop_id, theme.style, theme.avatar)
        self._preloaded = False
        self._preload = self._preload_steps()

    def _make_crops(self):
        """Pantalla principal: el inicio nuevo (todo en un panel) o el clásico (Ajustes)."""
        if theme.layout == "campo":
            from ui.campo_ui import CampoHome
            return CampoHome(name="crops")
        if theme.layout != "panel":
            return CropScreen(name="crops")
        from ui.aeon_home import AeonHome
        return AeonHome(name="crops")

    def open_in_crop(self, target: str) -> None:
        """Abre un módulo del cultivo desde el inicio de AeonCrop. La primera vez (o con otro
        cultivo) se cargan sus datos con la pantalla de carga; al volver, se regresa al inicio."""
        import crops
        cid = crops.current().id
        if self.home is not None and getattr(self, "_loaded", None) == (cid, theme.style, theme.avatar):
            self._history = []
            self._run_crop_target(target)
            return
        self._crop_target = target
        self.choose_crop(cid)

    def _run_crop_target(self, target: str) -> None:
        if target == "pheno":
            from ui.home import PhenoChooser
            PhenoChooser(self.start.open_profile).open()
            return
        getattr(self, target)()
        if self._history and self._history[0] != "crops":
            self._history = ["crops"]

    def choose_crop_quiet(self, crop_id: str) -> None:
        """Cambia el cultivo desde el inicio sin entrar: sus datos se cargan al abrir un módulo."""
        from platform_utils import global_set
        global_set("crop", crop_id)
        import crops
        crops.activate(crop_id)
        theme.crop_id = crop_id
        self.home = None

    def open_trial_map(self):
        from ui.design_ui import open_trial_map
        open_trial_map()

    def open_gps_track(self):
        from ui.design_ui import open_gps_track
        open_gps_track()

    def open_crops(self):
        """Pantalla de cultivos (desde el inicio de un módulo o con «atrás»)."""
        self._history = []
        if not self.sm.has_screen("crops"):
            self.sm.add_widget(self._make_crops())
        self.sm.current = "crops"

    def choose_crop(self, crop_id: str) -> None:
        """Entra al módulo del cultivo: su pantalla de carga (con su logo animado) y luego
        su inicio. Si es otro cultivo, sus datos e interfaz se preparan detrás."""
        import crops
        from platform_utils import global_set
        global_set("crop", crop_id)
        if self._loaded != (crop_id, theme.style, theme.avatar):
            self._load_module(crop_id)
        if self.sm.has_screen("splash"):
            self.sm.remove_widget(self.sm.get_screen("splash"))
        splash = SplashScreen(name="splash")
        self.sm.add_widget(splash)
        self.sm.current = "splash"
        # Más rápida y siguiendo el reloj (una traba de la carga no la pone en cámara lenta).
        splash.ids.logo.start(0.0, speed=self.MODULE_SPEED, realtime=True)
        self._t_enter = time.monotonic()
        self.title = "AeonCrop"
        Clock.schedule_once(self._enter_next, 0)

    def _enter_next(self, *_):
        """Un paso de precarga por cuadro mientras se ve el logo; luego, el inicio."""
        elapsed = time.monotonic() - self._t_enter
        if self._preload and elapsed < self.SPLASH_MAX_S:
            # Mientras los dibujos giran (≈0,8 s) no se carga nada: el giro va fluido. La
            # carga va después, con el logo ya armado (ahí una traba no se nota).
            if elapsed >= self.MODULE_ANIM_S:
                self._run_preload_step()
            Clock.schedule_once(self._enter_next, 0)
            return
        if self.home is None:          # se agotó el tiempo: lo mínimo para entrar
            self.home = HomeScreen(name="home")
            self.sm.add_widget(self.home)
            self.home.refresh_current()
        wait = self.MODULE_MIN_S - (time.monotonic() - self._t_enter)
        Clock.schedule_once(self._enter_module, max(0, wait))

    def _enter_module(self, *_):
        self.sm.get_screen("splash").ids.logo.stop()
        self.sm.transition = FadeTransition(duration=0.25)
        target = getattr(self, "_crop_target", None)
        self._crop_target = None
        if target:                     # desde el inicio de AeonCrop, directo al módulo
            self.open_crops()
            self._run_crop_target(target)
        else:
            self.open_start()
        Clock.schedule_once(lambda *_: setattr(self.sm, "transition", NoTransition()), 0.3)
        Clock.schedule_once(lambda *_: self.sm.has_screen("splash")
                            and self.sm.remove_widget(self.sm.get_screen("splash")), 0.6)
        Clock.schedule_once(lambda *_: _gc_freeze(), 1)
        self._after_enter()

    def pick_style(self):
        """Ajustes › Colores de la app (también en la pantalla de cultivos)."""
        from ui.screens import pick_dialog
        opts = []
        for key, (name, desc) in theme.STYLES.items():
            mark = "✓ " if key == theme.style else ""
            opts.append((mark + name, desc, lambda key=key: self.set_style(key)))
        pick_dialog("Colores de la app", opts)

    def pick_layout(self):
        """Ajustes › Cambiar diseño: la galería de modelos, con capturas y colores."""
        from ui.gallery import open_gallery
        open_gallery()

    def use_design(self, layout: str, style: str) -> None:
        """Aplica un modelo de la galería con sus colores y muestra el inicio."""
        from platform_utils import global_set
        global_set("layout", layout)
        global_set("style", style)
        theme.configure(None, style, layout)
        self._redraw_style(home=True)
        self.toast(f"Diseño: {theme.LAYOUTS[layout][0]}")

    def pick_avatar(self):
        """Ajustes › Avatar: el personaje de los íconos (y sus colores)."""
        from ui.screens import pick_dialog
        opts = []
        for key in theme.avatars():
            name, desc = theme.AVATARS[key]
            mark = "✓ " if key == theme.avatar else ""
            label = name if key == "ninguno" else f"Set 2027 · {name}"
            opts.append((mark + label, desc, lambda key=key: self.set_avatar(key)))
        pick_dialog("Íconos de la app", opts,
                    subtitle="El estilo de siempre queda; el Set 2027 trae los avatares nuevos")

    def set_avatar(self, avatar: str) -> None:
        from platform_utils import global_set
        if avatar == theme.avatar:
            return
        global_set("avatar", avatar)
        theme.configure(None, None, None, avatar)
        self._redraw_style()
        self.toast(f"Avatar: {theme.AVATARS[avatar][0]}")

    def set_layout(self, layout: str) -> None:
        from platform_utils import global_set
        if layout == theme.layout:
            return
        global_set("layout", layout)
        theme.configure(None, None, layout)
        if self.sm.has_screen("settings"):
            for w in self.sm.get_screen("settings").walk():
                if type(w).__name__ == "SettingsTab":
                    w.refresh()
                    break
        if self.sm.has_screen("start"):
            self.sm.remove_widget(self.sm.get_screen("start"))
        if self.sm.has_screen("crops") and self.sm.current != "crops":     # el inicio de AeonCrop
            self.sm.remove_widget(self.sm.get_screen("crops"))
            self.sm.add_widget(self._make_crops())
        self.toast(f"Diseño: {theme.LAYOUTS[layout][0]}")

    def set_style(self, style: str) -> None:
        from platform_utils import global_set
        if style == theme.style:
            return
        global_set("style", style)
        theme.configure(None, style)
        self._redraw_style()

    def _redraw_style(self, home: bool = False) -> None:
        """Rehace las pantallas con los colores e íconos nuevos (estilo o avatar).
        home: termina en el inicio de la app, no en el del cultivo."""
        inside = not home and self.sm.current not in ("crops", "launch")
        theme.apply(self.theme_cls)
        self._bg.source = theme.BACKGROUND
        self._apply_mono()
        Window.clearcolor = theme.c(theme.SPLASH_BG)
        if self.sm.has_screen("crops"):
            self.sm.remove_widget(self.sm.get_screen("crops"))
        self.sm.add_widget(self._make_crops())
        if inside:
            import crops
            self.choose_crop(crops.current().id)     # se rehace el módulo con el estilo nuevo
        else:
            self._load_module(theme.crop_id)
            self.sm.current = "crops"

    # --------------------------------------- carga diferida (arranque rápido)
    @cached_property
    def classifier(self):
        from ai_classifier import PhenologyClassifier  # numpy: solo al usar la IA
        return PhenologyClassifier(self.db)

    @cached_property
    def pin(self):
        from ai_classifier import PinGuard
        return PinGuard(self.db)

    @cached_property
    def reports(self):
        from reporter import ReportGenerator  # Jinja2: solo al generar informes
        return ReportGenerator(self.db, data_subdir("reports"))

    def configured_reports(self):
        """Generador de informes con las preferencias del teléfono (fotos a incluir)."""
        import report_config as rc
        r = self.reports
        r.set_config(rc.load(self.db))      # «Configuración de informes» del ensayo
        for attr, get in (("scout_db", lambda: self.scout), ("yield_db", lambda: self.yields)):
            try:        # secciones de AeonScout y Rendimiento (si sus bases abren)
                setattr(r, attr, get())
            except Exception as exc:  # noqa: BLE001
                print(f"informes: sin {attr}:", exc)
                setattr(r, attr, None)
        return r

    @cached_property
    def drive(self):
        from drive_backup import DriveBackup  # respaldo de fotos en Google Drive
        return DriveBackup(self.db)

    # ------------------------------------------------------------ AeonScout
    @cached_property
    def scout(self):
        """Base de AeonScout (plagas, malezas y enfermedades; común a todos los cultivos)."""
        from platform_utils import get_base_dir
        from scout import ScoutDB
        return ScoutDB(get_base_dir())

    @cached_property
    def scout_drive(self):
        from scout import ScoutDrive
        return ScoutDrive(self.scout)

    def scout_backup(self, manual: bool = False) -> None:
        """Sube a «AeonCrop/AeonScout» lo pendiente (en segundo plano)."""
        d = self.scout_drive
        if not d.enabled:
            if manual:
                self.toast("Conecte su cuenta de Google en la pantalla principal.")
            return
        if not d.backup.available:       # crea el acceso a la cuenta en el hilo principal
            return
        from ui import task_badges
        if manual:
            task_badges.start("backup", "AeonScout")

        def work():
            from drive_backup import _detach
            try:
                def prog(f, t=""):
                    job.update(f, t)
                    if manual:
                        task_badges.update("backup", f, f"AeonScout · {t}")
                d.last_sync = None
                with background.task("Respaldando AeonScout", minor=True) as job:
                    d.backup.progress_cb = prog
                    n = d.run()
                got = (d.last_sync or {}).get("applied", 0) + (d.last_sync or {}).get("downloaded", 0)
                if got:      # llegaron capturas o fotos de otro teléfono / cuenta
                    from ui import scout_ai_ui
                    Clock.schedule_once(lambda *_: scout_ai_ui._refresh_scout_screens())
                if manual:
                    extra = f" · {got} cambio(s) recibido(s)" if got else ""
                    task_badges.finish("backup", "done" if n or got else "empty",
                                       (f"AeonScout: {n} foto(s) subidas{extra}" if n else
                                        f"AeonScout: al día{extra}" if got else "AeonScout: todo estaba respaldado"))
            except Exception as exc:  # noqa: BLE001
                if manual:
                    task_badges.finish("backup", "error", f"AeonScout: {exc}")
            finally:
                d.backup.progress_cb = None
                _detach()
        threading.Thread(target=work, daemon=True).start()

    def _scout_tick(self, *_):
        """AeonScout compartido con otra cuenta: se sincroniza cada 3 minutos (si no, cada 10)."""
        import time as _t
        try:
            shared = bool(self.scout.get_setting("share_folder"))
        except Exception:  # noqa: BLE001
            return
        every = 170 if shared else 590
        if _t.monotonic() - getattr(self, "_scout_last", -1e9) >= every:
            self._scout_last = _t.monotonic()
            self.scout_backup()

    def backup_now(self) -> None:
        """Botón «Respaldar»: sube a Drive lo pendiente del ensayo abierto (y reintenta lo que
        falló), con la insignia flotante de avance."""
        from ui import task_badges
        d = self.drive
        if not d.enabled:
            self.toast("Conecte su cuenta de Google para respaldar en Drive.")
            return
        if not d.available or task_badges.active("backup"):
            return
        task_badges.start("backup")

        def work():
            from drive_backup import _detach, explain
            try:
                d._skip_missing()
                d.db.execute("UPDATE drive_queue SET status='pending', attempts=0 WHERE status='error'")
                waited = 0
                while d.running and waited < 600:        # hay una subida automática en curso
                    time.sleep(1)
                    waited += 1
                moved = d.relocate_weeks()
                pending = d.db.query_one("SELECT COUNT(*) AS n FROM drive_queue WHERE status='pending'")["n"]
                if not pending:
                    task_badges.finish("backup", "done" if moved else "empty",
                                       f"{moved} archivo(s) ordenados en Drive" if moved
                                       else "Todo estaba respaldado en Google Drive")
                    return
                with background.task("Respaldando en Google Drive") as job:
                    d.progress_cb = lambda f, t="": (task_badges.update("backup", f, t), job.update(f, t))
                    n = d.flush()
                    st = d.status()
                    job.done("Respaldo terminado", f"{n} archivo(s) subidos · faltan {st['pending'] + st['errors']}")
                left = st["pending"] + st["errors"]
                if left:
                    task_badges.finish("backup", "error",
                                       f"{n} subida(s); faltan {left}: {st.get('message') or 'se reintenta luego'}")
                else:
                    task_badges.finish("backup", "done", f"{n} archivo(s) respaldados en Google Drive")
            except Exception as exc:  # noqa: BLE001
                task_badges.finish("backup", "error", explain(str(exc)))
            finally:
                d.progress_cb = None
                _detach()
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ Estimaciones de rendimiento
    @property
    def yields(self):
        """Base de las estimaciones de rendimiento del cultivo abierto."""
        import crops
        from platform_utils import get_data_dir
        import rendimiento
        return rendimiento.open_db(get_data_dir(), crops.current().id)

    def yield_backup(self, manual: bool = False) -> None:
        """Sube a «AeonCrop/<módulo>/Estimaciones de rendimiento» lo pendiente (en segundo plano)."""
        import crops
        from rendimiento import YieldDrive
        d = YieldDrive(self.yields, crop=crops.current())
        if not d.enabled:
            if manual:
                self.toast("Conecte su cuenta de Google en la pantalla principal.")
            return
        if not d.backup.available:
            return
        from ui import task_badges
        if manual:
            task_badges.start("backup", "Rendimiento")

        def work():
            from drive_backup import _detach
            try:
                def prog(f, t=""):
                    job.update(f, t)
                    if manual:
                        task_badges.update("backup", f, f"Rendimiento · {t}")
                with background.task("Respaldando estimaciones", minor=True) as job:
                    d.backup.progress_cb = prog
                    n = d.run()
                if manual:
                    task_badges.finish("backup", "done" if n else "empty",
                                       f"Rendimiento: {n} foto(s) subidas" if n else "Rendimiento: todo estaba respaldado")
            except Exception as exc:  # noqa: BLE001
                if manual:
                    task_badges.finish("backup", "error", f"Rendimiento: {exc}")
            finally:
                d.backup.progress_cb = None
                _detach()
        threading.Thread(target=work, daemon=True).start()

    def open_yield(self):
        """Estimaciones de rendimiento (inicio del cultivo)."""
        from ui import yield_ui
        yield_ui.open_home()

    def open_quick(self):
        """Registros rápidos: el plano del diseño a pantalla completa; tocar una parcela y anotar."""
        from ui import quick_ui
        quick_ui.open_home()

    def open_cosecha(self):
        """Calendario de cosecha: el día que pasa la máquina por cada ensayo y la próxima pasada."""
        from ui import cosecha_ui
        cosecha_ui.open_home()

    def open_plantas(self):
        """Módulo Plantas: hileras del campo y la ficha de cada planta de los ensayos."""
        from ui import plantas_ui
        plantas_ui.open_home()

    def open_scout(self):
        """AeonScout desde la pantalla principal."""
        from ui import scout_ui
        self.title = "AeonCrop"
        scout_ui.open_home()

    @cached_property
    def sync(self):
        from sync_drive import DriveSync   # celular <-> PC por Google Drive
        return DriveSync(self.drive, self.workspaces, self.open_db, get_data_dir())

    def run_sync(self, manual: bool = False, only: list | None = None) -> None:
        """Recibe los cambios del otro equipo y envía los de aquí (en segundo plano).
        only: códigos de ensayos compartidos (vuelta rápida, ver _share_tick)."""
        if not (self.db.get_setting("drive_enabled", False) and self.drive.available):
            if manual:
                self.toast("Conecte Google Drive (Ajustes) para sincronizar con su PC.")
            return
        from ui import task_badges
        if getattr(self, "_syncing", False):
            if manual and not task_badges.active("sync"):
                task_badges.start("sync", "Sincronización en curso")   # la automática ya corre
                self._sync_badge = True
            return
        self._syncing = True
        self._sync_badge = manual
        if manual:
            task_badges.start("sync")

        job = background.task("Sincronizando con Google Drive")

        def progress(f, text=""):
            job.update(f, text)
            if getattr(self, "_sync_badge", False):
                task_badges.update("sync", f, text)

        def work():
            if only:                 # vuelta rápida de un ensayo compartido: dura un instante
                sync_once()
                return
            with job:
                sync_once()

        def sync_once():
            from drive_backup import Offline, explain
            from sync_drive import summary
            res = None
            try:
                # Sin red por un momento (al abrir o volver a la app el Wi-Fi/datos aún no
                # está listo: «No address associated with hostname»): se reintenta enseguida.
                for wait in (4, 12, 30, None):
                    try:
                        _step("sincroniza")
                        with perf.timed("sync.total", "manual" if manual else "automática"):
                            res = self.sync.run(manual=manual, progress=progress, only=only)
                        # Minimizada, el reloj de la app no corre: las fotos que faltan se
                        # siguen bajando aquí mismo y no recién al volver.
                        while (background.paused and not only and res.get("downloaded")
                               and res.get("pending_photos")):
                            more = self.sync.run(manual=manual, progress=progress)
                            for k in ("received", "sent", "applied", "created", "downloaded",
                                      "uploaded", "moved"):
                                more[k] = more.get(k, 0) + res.get(k, 0)
                            again, res = more["downloaded"] > res["downloaded"], more
                            if not again:
                                break
                        msg = summary(res)
                        if not only:
                            _step("cuaderno → PDF")
                            self._export_notebooks()
                        _step("sincronizado")
                        break
                    except Offline as exc:
                        if wait is None:
                            msg = f"No se pudo sincronizar: {explain(str(exc))} · se reintenta en 10 min"
                            break
                        progress(0, f"Sin conexión: reintentando en {wait} s…")
                        time.sleep(wait)
            except Exception as exc:  # noqa: BLE001 (sin permiso…: se reintenta luego)
                msg = f"No se pudo sincronizar: {explain(str(exc))}"
            finally:
                self._syncing = False
            stamp = _dt.datetime.now().strftime("%d/%m %H:%M")
            self.workspaces.shared.set_setting("sync_last", f"{stamp} · {msg}")
            job.done("No se pudo sincronizar" if msg.startswith("No se pudo") else "Sincronización terminada", msg)
            Clock.schedule_once(lambda *_: self._after_sync(res, msg, manual))
        self.workers.submit(work)

    SHARE_POLL_S = 120      # con la app abierta, se mira si la otra persona subió algo
    SHARE_PUSH_S = 20       # lo guardado aquí se sube como mucho ~20 s después

    def _share_tick(self, *_):
        """Ensayo compartido abierto: sube lo guardado (a los ~20 s) y revisa lo de la otra
        persona cada 2 min. Vuelta rápida: solo ese ensayo, sin ordenar Drive."""
        db = self.db
        if db is None or getattr(self, "_syncing", False) or not db.get_setting("share_folder"):
            return
        now = time.monotonic()
        last = getattr(self, "_share_last", 0.0)
        try:
            dirty = db.query_one("SELECT COUNT(*) AS n FROM sync_dirty")["n"]
        except Exception:  # noqa: BLE001
            dirty = 0
        if (dirty and now - last >= self.SHARE_PUSH_S) or now - last >= self.SHARE_POLL_S:
            self._share_last = now
            self.run_sync(only=[db.code])

    def _export_notebooks(self) -> None:
        """Páginas del cuaderno que cambiaron (aquí o en otro equipo) → PDF en Drive, carpeta
        «Cuaderno de campo» (notebook_export.py). Un error aquí no frena la sincronización."""
        try:
            from notebook_export import export_pending
            for db in self.all_dbs():
                export_pending(db, self.drive, data_subdir("cuaderno_pdf"))
        except Exception as exc:  # noqa: BLE001
            print("cuaderno → Drive:", exc)

    def backup_notebook(self, path: str) -> None:
        """Foto del cuaderno → Drive, carpeta exclusiva «Cuaderno de campo»."""
        if not self.db.get_setting("drive_enabled", False):
            return
        from notebook_export import photo_remote
        self.drive.enqueue(None, path, remote=photo_remote(path))

    def _after_sync(self, res, msg, manual):
        if getattr(self, "_sync_badge", False):
            self._sync_badge = False
            from ui import task_badges
            if res is None or msg.startswith("No se pudo"):
                task_badges.finish("sync", "error", msg)
            elif not any(res.get(k) for k in ("received", "sent", "applied", "created", "downloaded",
                                              "uploaded", "moved")):
                task_badges.finish("sync", "empty", "No había nada nuevo que sincronizar")
            else:
                task_badges.finish("sync", "done", msg)
        if manual:
            self.toast(msg)
        if res and res.get("downloaded") and res.get("pending_photos"):
            Clock.schedule_once(lambda *_: self.run_sync(), 20)   # quedan fotos: sigue pronto
        if res and (res["applied"] or res["created"] or res["downloaded"]) and self.home is not None:
            self.refresh_home()       # lo que llegó del otro equipo se ve ya
        if self.sm.has_screen("settings"):
            for w in self.sm.get_screen("settings").walk():
                if type(w).__name__ == "SettingsTab":
                    w.refresh_sync()
                    break

    def _screen(self, cls, name):
        if not self.sm.has_screen(name):
            with perf.timed(f"pantalla.crear {name}"):
                self.sm.add_widget(cls(name=name))
        return self.sm.get_screen(name)

    @property
    def observation(self):
        return self._screen(ObservationScreen, "observation")

    @property
    def variety(self):
        return self._screen(VarietyScreen, "variety")

    @property
    def measure(self):
        return self._screen(MeasureScreen, "measure")

    def open_designs(self):
        """Diseño de ensayos (desde la pantalla de AeonCrop)."""
        from ui import design_ui
        design_ui.open_home()

    def open_measure(self, measure_id: int, week_id: int):
        self.measure.load(measure_id, week_id)
        self.go("measure")

    @property
    def workspaces_screen(self):
        return self._screen(WorkspacesScreen, "workspaces")

    def open_db(self, ws: dict):
        """Base del ensayo/predio (se reutiliza la conexión si ya estaba abierta)."""
        db = self._dbs.get(ws["id"])
        if db is None:
            db = self._dbs[ws["id"]] = self.workspaces.open(ws)
        db.workspace = dict(ws)
        return db

    def all_dbs(self) -> list:
        """Bases de todos los ensayos y predios activos (el entrenador IA es uno solo)."""
        dbs = [self.open_db(ws) for ws in self.workspaces.list()]
        if self.db is not None and all(d is not self.db for d in dbs):
            dbs.append(self.db)
        return dbs

    def open_workspaces(self, profile: str | None = None):
        """profile: «id» o «predio» desde la pantalla de inicio (menú solo de ese perfil)."""
        scr = self.workspaces_screen
        scr.menu_mode = profile is not None
        if profile:
            scr.profile = profile
        self.go("workspaces")

    @property
    def heatmap(self):
        from ui.heatmap import HeatmapScreen
        return self._screen(HeatmapScreen, "heatmap")

    def open_season_timeline(self):
        """Panel «Línea de tiempo» (desde «Vista previa»): curva con fotos y time-lapse."""
        from ui import timeline_ui
        timeline_ui.open_hub()

    def open_heatmap(self):
        """Mapa de calor de dónde se tomaron las fotos (desde «Vista previa»)."""
        self.heatmap
        self.go("heatmap")

    @property
    def notebook(self):
        from ui.notebook import NotebookScreen
        return self._screen(NotebookScreen, "notebook")

    @property
    def note_page(self):
        from ui.notebook import NoteScreen
        return self._screen(NoteScreen, "note_page")

    def open_notebook(self):
        """Cuaderno de campo (bitácora diaria del ensayo o predio)."""
        self.go("notebook")

    @property
    def sectors(self):
        return self._screen(SectorsScreen, "sectors")

    @property
    def start(self):
        """Inicio del cultivo según el diseño elegido (Ajustes › Diseño)."""
        if self.sm.has_screen("start") and getattr(self.sm.get_screen("start"), "layout_key", None) != theme.layout:
            self.sm.remove_widget(self.sm.get_screen("start"))
        if theme.is_tech():                 # Tarjetas: avance de la semana y datos al frente
            from ui.start_tech import StartTech
            scr = self._screen(StartTech, "start")
        elif theme.layout in ("lista", "mosaico", "terreno"):
            from ui import start_layouts
            scr = self._screen(start_layouts.CLASSES[theme.layout], "start")
        else:
            scr = self._screen(StartScreen, "start")
        scr.layout_key = theme.layout
        return scr

    def open_start(self):
        """Pantalla de inicio (I+D, Predio, Entrenador IA, cuenta de Google)."""
        self.start
        self._history = []
        self.sm.current = "start"

    @perf.timed("inicio.entrar a muestreo")
    def enter_home(self):
        self._history = []
        self.sm.current = "home"
        self.refresh_home()

    def workspace_renamed(self, ws_id: int):
        ws = self.workspaces.get(ws_id)
        if ws_id in self._dbs:
            self._dbs[ws_id].workspace = dict(ws)
        if self.workspace and self.workspace["id"] == ws_id:
            self.workspace = ws
            if self.home is not None:
                self.home.update_banner()

    def move_to_predio(self, src: dict, dst: dict):
        """Traspasa un ensayo de I+D a un predio vacío (ver Workspaces.move_to_predio)."""
        if "drive" in self.__dict__ and self.drive.running:
            self.toast("Espere a que termine la subida a Google Drive y vuelva a intentarlo.")
            return
        for ws_id in (src["id"], dst["id"]):   # se cierran: sus archivos cambian de dueño
            db = self._dbs.pop(ws_id, None)
            if db is not None:
                if db is self.db:
                    self.db = None
                try:
                    db.close()
                except Exception:  # noqa: BLE001
                    pass
        try:
            res = self.workspaces.move_to_predio(src, dst)
        except Exception as exc:  # noqa: BLE001
            self.toast(str(exc))
            self.open_workspace((self.workspace or src)["id"])
            return
        self.open_workspace(dst["id"], target="sectors")
        # Galería del teléfono («Imágenes de Fenología»): …-NV-… -> …-AM-… (hilo principal).
        from photo_rename import recode_name
        try:
            self.media.rename_public_legacy(lambda n: recode_name(n, res["old"], res["new"]))
        except Exception as exc:  # noqa: BLE001 - nunca impedir el traspaso
            print("gallery recode:", exc)
        self.toast(f"Listo: {res['units']} sectores y {res['photos']} fotos ahora en "
                   f"{dst['name']} ({res['new']}).")

    @perf.timed("ensayo.abrir")
    def open_workspace(self, ws_id: int, target: str | None = "home"):
        """Cambia de ensayo o predio: todas las pantallas se rehacen con sus datos.
        target=None: solo cambia de ensayo, sin moverse de la pantalla actual (cuaderno)."""
        ws = self.workspaces.get(ws_id)
        if ws is None:
            return
        self.workspace = ws
        self.workspaces.remember(ws)
        self.db = self.open_db(ws)
        self.reminders = ReminderManager(self.db)
        for name in ("classifier", "reports", "drive", "pin"):
            self.__dict__.pop(name, None)
        self.week = self.db.current_week()
        self.season = self.week["season"]
        # Las pantallas ya construidas se REUTILIZAN (rehacerlas tomaba más de 1 s en
        # teléfonos básicos): cada una vuelve a leer la base al mostrarse; solo se olvidan
        # las selecciones que eran del ensayo anterior.
        if target is not None:
            self._history = []
        if self.home is None:
            self.home = HomeScreen(name="home")
            self.sm.add_widget(self.home)
        ids = self.home.ids
        ids.reports.sel_week = ids.reports.sel_variety = ids.reports.sel_month = None
        ids.preview._season = None
        self.home.refresh_current()
        if target is None:
            pass
        elif target == "sectors":   # predio: lista de sectores; «atrás» vuelve a la lista de predios
            self.sectors
            self._history = ["start", "workspaces"]
            self.sm.current = "sectors"
        else:
            self.sm.current = "home"
        # Sin aviso emergente con el nombre: ya se ve en el banner del muestreo.
        self.workers.submit(self._rename_photos)
        if self.db.get_setting("drive_enabled", False):
            Clock.schedule_once(lambda *_: self.workers.submit(self._drive_daily), 3)

    @property
    def ailab(self):
        return self._screen(AILabScreen, "ailab")

    @property
    def settings(self):
        return self._screen(SettingsScreen, "settings")

    # --------------------------------------------- apertura y precarga
    SPLASH_MAX_S = 12.0   # pase lo que pase, a los 12 s se entra a la app
    MODULE_SPEED = 1.5    # al entrar a un módulo: el logo gira 1,5× más rápido
    MODULE_ANIM_S = 0.85  # …y sus dibujos llegan a su sitio en ≈0,8 s (sin cargar nada)
    MODULE_MIN_S = 1.25   # se ve al menos esto (el logo completo un instante)

    def on_start(self):
        """La pantalla de carga de Android (los tres frutos) se quita apenas está lista la
        pantalla de cultivos. El módulo elegido la última vez se precarga detrás, de a un
        paso por cuadro, para entrar al instante si se vuelve a elegir."""
        self._t_start = time.monotonic()
        # Seguro: pase lo que pase, la pantalla de carga nativa no tapa la app para siempre.
        Clock.schedule_once(lambda *_: splash_native.remove(), self.SPLASH_MAX_S + 3)
        self.workers.submit(self._preload_modules)
        self._preloaded = False
        self._preload = self._preload_steps()
        self._crops_ready = False
        from app_flavor import is_scout
        if is_scout():
            # App AeonScout sola: directo a su inicio (sin cultivos ni animación de AeonCrop).
            Clock.schedule_once(self._scout_start, 0)
            return
        Clock.schedule_once(self._add_crops, 0)
        Clock.schedule_once(self._install_assistant, 5)   # asistentes (Crono, Kairo, cultivo)
        # La pantalla de carga de Android es el primer cuadro de la animación de AeonCrop:
        # se quita y sigue la animación (la huella se dibuja, la planta crece).
        Clock.schedule_once(lambda *_: splash_native.remove(), 0)
        self._frame = 0
        self._anim_ev = Clock.schedule_interval(self._launch_frame, 1 / 20)

    def _install_assistant(self, *_):
        try:
            from ui import assistant
            assistant.install(self).on_screen(self.sm.current)
        except Exception as exc:  # noqa: BLE001
            print("asistentes:", exc)

    def pick_assistant(self):
        """Ajustes › Asistentes: cuándo aparecen Crono, Kairo y la mascota del cultivo."""
        from ui import assistant
        from ui.screens import pick_dialog
        cur = assistant.mode()

        def put(m):
            assistant.set_mode(m)
            if self.sm.has_screen("settings"):
                for w in self.sm.get_screen("settings").walk():
                    if type(w).__name__ == "SettingsTab":
                        w.refresh()
                        break
            lay = assistant.layer()
            if lay is not None and m != "nunca":
                lay.say("kairo", "¡Listo! Aquí estaremos." if m == "siempre" else "Aparecemos una vez por pantalla.")

        pick_dialog("Asistentes", [(("✓ " if k == cur else "") + n, d, lambda k=k: put(k))
                                   for k, (n, d) in assistant.MODES.items()],
                    subtitle="Crono y Kairo, y la mascota del cultivo")

    def _scout_start(self, *_):
        """App AeonScout: su inicio apenas el diseño está listo; respaldo cada 10 minutos."""
        from ui import kvload
        if not kvload.ready():
            Clock.schedule_once(self._scout_start, 1 / 20)
            return
        kvload.apply()
        from ui import scout_ui
        self.title = "AeonScout"
        scout_ui.open_home()
        self._history = []
        splash_native.remove()
        Clock.schedule_once(lambda *_: self.sm.has_screen("launch")
                            and self.sm.remove_widget(self.sm.get_screen("launch")), 0.6)
        _step("permisos")
        request_runtime_permissions()
        if self.safe_mode:
            Clock.schedule_once(lambda *_: self._show_safe_mode(), 1.5)
            Clock.schedule_once(lambda *_: self._finish_start(), 20)
            return
        Clock.schedule_once(self._scout_tick, 8)
        Clock.schedule_interval(self._scout_tick, 60)
        Clock.schedule_once(lambda *_: self._finish_start(), 30)

    def _add_crops(self, *_):
        """La pantalla de cultivos, apenas el diseño terminó de compilarse."""
        from ui import kvload
        if not kvload.ready():
            Clock.schedule_once(self._add_crops, 1 / 20)
            return
        kvload.apply()
        if not self.sm.has_screen("crops"):
            self.sm.add_widget(self._make_crops())
        self._crops_ready = True

    def _launch_frame(self, *_):
        if not self.sm.has_screen("launch"):
            self._anim_ev.cancel()
            return
        self._frame += 1
        if self._frame < len(theme.AEON_FRAMES):
            # Sin caché: cada cuadro se usa una vez (no se juntan 52 texturas en memoria).
            from kivy.core.image import Image as CoreImage
            img = self.sm.get_screen("launch").ids.anim
            img.texture = CoreImage(theme.AEON_FRAMES[self._frame], nocache=True).texture
            return
        if self._frame >= len(theme.AEON_FRAMES) + 6 and getattr(self, "_crops_ready", True):
            self._anim_ev.cancel()      # el logo completo un momento (y el diseño ya listo)
            self._show_crops()

    def _show_crops(self, *_):
        _step("cultivos")
        splash_native.remove()
        self.sm.transition = FadeTransition(duration=0.25)
        self.sm.current = "crops"
        Clock.schedule_once(lambda *_: setattr(self.sm, "transition", NoTransition()), 0.3)
        Clock.schedule_once(lambda *_: self.sm.has_screen("launch")
                            and self.sm.remove_widget(self.sm.get_screen("launch")), 0.6)
        Clock.schedule_once(lambda *_: self._after_launch(), 0.4)

    def _run_preload_step(self):
        step = self._preload.pop(0)
        _step(f"precarga {len(self._preload)}")
        try:
            step()
        except Exception as exc:  # noqa: BLE001 (la precarga nunca debe cerrar la app)
            print("preload:", exc)
        if not self._preload:
            self._preloaded = True

    def _preload_steps(self):
        """Pasos de la precarga, del más necesario al menos (uno por cuadro)."""
        def home():
            self.home = HomeScreen(name="home")
            self.sm.add_widget(self.home)

        # Solo lo necesario para entrar (mientras corre la animación del módulo): cada
        # pantalla tarda 40-250 ms en armarse y trababa la animación. Las demás (registro,
        # ajustes, ficha, mediciones, línea de tiempo, IA…) se arman al abrirlas.
        return [lambda: self.start, home, lambda: self.home.refresh_current(),
                lambda: self.workspaces_screen, self._preload_images]

    def _preload_modules(self):
        for mod in ("numpy", "ai_classifier", "jinja2", "reporter", "pdf_report"):
            try:
                __import__(mod)
            except Exception as exc:  # noqa: BLE001
                print("preload", mod, exc)

    def _preload_images(self):
        """Imágenes de la interfaz y frambuesas a la caché de Kivy (se abren al instante)."""
        from kivy.core.image import Image as CoreImage
        for parts in (("assets", "ui"), ("assets", "ui", "berries")):
            path = resource_path(*parts)
            for name in sorted(os.listdir(path)) if os.path.isdir(path) else []:
                if name.endswith(".png"):
                    try:
                        CoreImage(os.path.join(path, name))
                    except Exception:  # noqa: BLE001
                        pass

    def _after_launch(self):
        """Una vez, al ver la pantalla de cultivos."""
        _step("permisos")
        request_runtime_permissions()
        if self.safe_mode:
            # La apertura anterior se cerró a medias: esta vez nada automático en segundo
            # plano (Drive, sincronización, renombres) y se muestra dónde se quedó.
            Clock.schedule_once(lambda *_: self._show_safe_mode(), 1.5)
            Clock.schedule_once(lambda *_: self._finish_start(), 20)
            return
        # Primera vez en este teléfono: la guía de inicio.
        from platform_utils import global_get
        if not global_get("onboarding_seen", False):
            Clock.schedule_once(lambda *_: self.open_onboarding(), 1.2)
        # La apertura termina cuando acabó la primera sincronización (o a los 45 s).
        Clock.schedule_once(lambda *_: self._finish_start(), 45)

    def _after_enter(self):
        """Cada vez que se entra a un módulo (cultivo)."""
        _step("inicio")
        _step("recordatorios")
        self.reminders.apply()
        try:                        # aviso diario del calendario de cosecha (si hay pasadas recientes)
            import cosecha
            cosecha.apply_alarm()
        except Exception as exc:  # noqa: BLE001
            print("aviso de cosecha:", exc)
        if not getattr(self, "_timers", False):
            self._timers = True
            Clock.schedule_interval(lambda *_: self._check_reminder(), 60)
            if not self.safe_mode:
                # Sincronización con el PC: cada 10 minutos (la del módulo abierto).
                Clock.schedule_interval(lambda *_: self.run_sync(), 600)
                # Ensayos compartidos con otra cuenta: casi en tiempo real (ver _share_tick).
                Clock.schedule_interval(self._share_tick, 20)
                # AeonScout compartido: cada 3 minutos (ver _scout_tick).
                Clock.schedule_interval(self._scout_tick, 60)
        if self.safe_mode:
            return
        # Nombres de foto «ddmmaaaa-…» (hasta la 1.1.30) -> «aaaammdd-…»: archivos de la app,
        # galería del teléfono y (al respaldar) Google Drive.
        Clock.schedule_once(lambda *_: self.workers.submit(self._rename_photos), 4)
        # Sube lo que haya quedado en cola (sin red la última vez).
        # y respalda la base en Drive una vez al día (las fotos ya se suben solas).
        if self.db.get_setting("drive_enabled", False):
            Clock.schedule_once(lambda *_: self.workers.submit(self._drive_daily), 6)
            # IA+ (Lab): las marcas de Drive se precargan apenas se conoce la cuenta.
            Clock.schedule_once(lambda *_: self._preload_iaplus(), 3)
        Clock.schedule_once(lambda *_: self.run_sync(), 10)

    def _finish_start(self):
        import crashguard
        if not getattr(self, "_syncing", False):
            crashguard.finish()
        else:
            Clock.schedule_once(lambda *_: self._finish_start(), 15)

    def _show_safe_mode(self):
        import crashguard
        from ui.screens import text_dialog
        steps = crashguard.previous_failure() or []
        text_dialog("La app se cerró al abrirla la vez anterior",
                    ["Esta vez abrió en modo seguro: sin sincronizar ni subir a Drive hasta la "
                     "próxima apertura. Envíe una captura de esta pantalla para encontrar la causa.",
                     "Últimos pasos:"] + steps[-8:]
                    + ["Detalle: Ajustes › Registro de errores."], small=True)

    def _rename_photos(self):
        _step("renombra fotos")
        try:
            from photo_rename import migrate_local
            res = migrate_local(self.db)
        except Exception as exc:  # noqa: BLE001 (nunca debe impedir usar la app)
            print("rename photos:", exc)
            return
        Clock.schedule_once(lambda *_: self._rename_public(res["renamed"]), 0)

    def _rename_public(self, local: int):
        """Galería («Imágenes de Fenología»): en el hilo principal (Java), una sola vez."""
        public = 0
        if not self.db.get_setting("public_names_v34", False):
            # Fotos de versiones anteriores (todas de «Nuevas variedades»): fecha aaaammdd
            # y código NV. Las que ya tienen el código de algún ensayo no se tocan.
            from photo_rename import new_name
            known = self.workspaces.codes()
            try:
                public, _failed = self.media.rename_public_legacy(lambda n: new_name(n, "NV", known))
                self.db.set_setting("public_names_v34", True)
            except Exception as exc:  # noqa: BLE001
                print("rename public:", exc)
        if local or public:
            self.toast(f"Fotos renombradas (fecha año-mes-día y código del ensayo): {max(local, public)}")
        if self.db.get_setting("drive_enabled", False):
            self.drive.flush_async()   # renombra también las ya subidas a Drive

    def on_pause(self):
        _step(PAUSED)    # en segundo plano: no cuenta como cierre al abrir
        background.set_paused(True)      # lo que esté sincronizando sigue (background.py)
        return True

    def on_resume(self):
        # Kivy llama on_resume desde dentro del filtro de eventos nativo de SDL, con la
        # Activity todavía volviendo: una llamada a Java ahí (p. ej. AlarmManager al
        # refrescar Ajustes) cerraba la app con un fallo nativo. Todo se hace un momento
        # después, ya en un cuadro normal de Kivy.
        _step("vuelve")
        background.set_paused(False)
        Clock.schedule_once(self._after_resume, .4)

    def _after_resume(self, *_):
        background.clear_done()
        self.week = self.db.current_week() if self.week is None else self.week
        if "drive" in self.__dict__:
            self.drive.flush_async()
            self.run_sync()
        if self.home is not None:
            self.refresh_home()

    def on_stop(self):
        self.workers.shutdown(wait=False)
        self.db.close()

    # ------------------------------------------------------- navegación
    def go(self, name: str, direction: str = "left"):
        if not self.sm.has_screen(name):
            getattr(self, name)  # carga diferida de la pantalla
            Clock.schedule_once(lambda *_: _gc_freeze(), .5)
        if self.sm.current != name:
            self._history.append(self.sm.current)
        with perf.timed(f"pantalla.ir {name}"):
            self.sm.current = name

    def back(self):
        if self.sm.current == "settings" and getattr(self, "_settings_return", None):
            # Ajustes vuelve siempre a donde se abrió (inicio o el ensayo).
            target = self._settings_return
            self._settings_return = None
            while self._history and self._history[-1] != target:
                self._history.pop()
            if self._history:
                self._history.pop()
            if target == "start":
                self.open_start()
                return
            if target == "crops":
                self.open_crops()
                return
            self.sm.current = target
            if target == "home":
                self.refresh_home()
            return
        target = self._history.pop() if self._history else "home"
        if target == "crops":
            self.open_crops()
            return
        self.sm.current = target
        if target == "home":
            self.refresh_home()

    def _on_keyboard(self, _window, key, *_args):
        if key == 27:  # botón «atrás» de Android / Esc
            if self.media.close_preview():  # cierra la vista previa del informe
                return True
            if self._file_manager and self._file_manager._window_manager_open:
                self._file_manager.close()
                return True
            handler = getattr(self.sm.current_screen, "on_back", None)   # p. ej. alejar el mapa
            if handler is not None and handler():
                return True
            if self.sm.current == "home":   # desde el inicio de un ensayo -> pantalla de inicio
                self.open_start()
                return True
            if self.sm.current == "start":  # del inicio del módulo -> pantalla de cultivos
                self.open_crops()
                return True
            if self.sm.current in ("splash", "launch"):
                return True
            from app_flavor import is_scout
            if is_scout() and self.sm.current == "scout":
                from android_bridge import to_background   # inicio de la app AeonScout
                return bool(platform == "android" and to_background())
            if self.sm.current != "crops":
                self.back()
                return True
            if platform == "android":
                # En el inicio: la app pasa a segundo plano, como cualquier app de Android.
                # Cerrarla del todo dejaba el proceso a medio terminar y la siguiente
                # apertura podía cerrarse sola.
                from android_bridge import to_background
                if to_background():
                    return True
        return False

    def refresh_home(self):
        # Solo la pestaña visible; las demás se refrescan al seleccionarlas.
        self.home.refresh_current()

    @perf.timed("registro.abrir")
    def open_observation(self, variety_id: int, week_id: int):
        self.observation.load(variety_id, week_id)
        self.go("observation")

    @property
    def timeline(self):
        return self._screen(TimelineScreen, "timeline")

    def open_timeline(self, variety_id: int, week_id: int | None = None):
        self.timeline.load(variety_id, week_id)
        self.go("timeline")

    def open_variety(self, variety_id: int):
        self.variety.load(variety_id)
        self.go("variety")

    def open_onboarding(self):
        """Guía de inicio ilustrada (ui/onboarding.py)."""
        from ui import onboarding
        onboarding.open_screen()

    def open_settings(self, general_only: bool = False):
        """general_only: desde el inicio, solo los ajustes generales (sin la pestaña de
        registros del ensayo)."""
        home = self.sm.current == "crops"
        if getattr(self, "_settings_home", None) != home and self.sm.has_screen("settings"):
            self.sm.remove_widget(self.sm.get_screen("settings"))   # otras tarjetas
        self._settings_home = home
        self.settings.general_only = general_only
        self._settings_return = self.sm.current
        self.go("settings")

    def open_ai_entry(self, kind: str):
        """IA o IA+ desde la pantalla principal: PIN, luego el cultivo a entrenar (cada IA
        aprende por separado). Al volver, se regresa a la pantalla principal."""
        def go_crop(crop_id):
            import crops
            if self._loaded != (crop_id, theme.style, theme.avatar):
                self._load_module(crop_id)
            from platform_utils import global_set
            global_set("crop", crop_id)
            self.title = "AeonCrop"
            self._history = ["crops"]
            if kind == "iaplus":
                from ui import boxes
                boxes.open_screen()
            else:                              # la frambuesa cibernética: solo los juegos
                self.ailab.games_only = True
                self.go("ailab")
            self._history = ["crops"]
            self.toast(f"{'IA+' if kind == 'iaplus' else 'Juegos IA'} · {crops.get(crop_id).name}")

        self._ask_pin(lambda: self.pick_crop("Juegos IA · ¿qué cultivo?" if kind == "ia"
                                             else "IA+ · ¿de qué cultivo?", go_crop))

    def pick_crop(self, title: str, on_pick) -> None:
        """Los tres cultivos con su logo, para elegir uno."""
        import crops
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.modalview import ModalView
        from ui.screens import FloatCrop, GlassCard
        view = ModalView(size_hint=(.94, None), height=dp(196), background="",
                         background_color=(0, 0, 0, .45))
        card = GlassCard(orientation="vertical", padding=(dp(12), dp(14), dp(12), dp(10)),
                         spacing=dp(6), md_bg_color=theme.c(theme.GLASS_STRONG), radius=[dp(26)])
        card.add_widget(MDLabel(text=title, halign="center", font_style="Subtitle1", bold=True,
                                theme_text_color="Custom", text_color=theme.c(theme.LEAF_DARK),
                                size_hint_y=None, height=dp(30)))
        row = BoxLayout(spacing=dp(4), size_hint_y=None, height=dp(118))
        for crop in crops.CROPS.values():
            w = FloatCrop(crop_id=crop.id, app_name=crop.name, logo=theme.crop_logo(crop.id),
                          accent=theme.crop_accent(crop.id), side=dp(96))
            w.size_hint = (1, None)

            def pick(btn):
                view.dismiss()
                Clock.schedule_once(lambda *_: on_pick(btn.crop_id), 0.05)
            w.bind(on_release=pick)
            row.add_widget(w)
        card.add_widget(row)
        view.add_widget(card)
        view.open()

    def _ask_pin(self, on_ok) -> None:
        form = PinForm()

        def ok(f):
            if self.pin.verify(f.ids.pin.text):
                Clock.schedule_once(lambda *_: on_ok(), 0.1)
                return True
            wait = self.pin.locked_seconds
            f.ids.msg.text = (f"Demasiados intentos. Espere {wait} s." if wait
                              else "PIN incorrecto.")
            f.ids.pin.text = ""
            return False

        dialog = form_dialog("Acceso restringido · IA", form, ok, "INGRESAR")
        form.ids.pin.bind(on_text_validate=lambda *_: ok(form) and dialog.dismiss())

    def sync_all_crops(self) -> None:
        """Botón sincronizar de la pantalla principal: los tres cultivos, uno tras otro (en
        segundo plano). Sin cuenta de Google, avisa: todo sigue guardado en el teléfono."""
        from platform_utils import global_get
        if not global_get("drive_enabled", False):
            self.toast("Conecte su cuenta de Google: mientras, todo queda guardado en el teléfono.")
            return
        if getattr(self, "_syncing", False):
            return
        self._syncing = True
        self.toast("Sincronizando los tres cultivos con Google Drive…")
        loaded = self._loaded[0]
        from ui import task_badges
        task_badges.start("sync")
        try:
            self.scout_backup()            # AeonScout también
            self.yield_backup()            # y las estimaciones de rendimiento del cultivo abierto
        except Exception as exc:  # noqa: BLE001
            crashguard.quiet(exc, "sync: respaldo AeonScout / rendimiento")

        def work():
            import crops
            from drive_backup import DriveBackup, explain
            from platform_utils import crop_data_dir
            from sync_drive import DriveSync, summary
            msgs, did, failed = [], False, False
            all_crops = list(crops.CROPS.values())
            job = background.task("Sincronizando con Google Drive")
            job.__enter__()
            try:
                for k, crop in enumerate(all_crops):
                    def prog(f, text="", k=k, name=crop.name):
                        task_badges.update("sync", (k + f) / len(all_crops), f"{name}: {text}" if text else name)
                        job.update((k + f) / len(all_crops), f"{name}: {text}" if text else name)
                    try:
                        if crop.id == loaded:
                            res = self.sync.run(manual=True, progress=prog)
                        else:
                            # Sin cambiar el cultivo activo: antes se cambiaba un momento (y la
                            # base de otro cultivo podía recibir las variedades del abierto).
                            data_dir = crop_data_dir(crop.subdir)
                            wss = Workspaces(data_dir, crop_id=crop.id)
                            db = wss.open(wss.last())
                            res = DriveSync(DriveBackup(db, crop=crop), wss, wss.open, data_dir).run(
                                manual=True, progress=prog)
                        msgs.append(f"{crop.name}: {summary(res)}")
                        did = did or any(res.get(x) for x in ("received", "sent", "applied", "created",
                                                              "downloaded", "uploaded", "moved"))
                    except Exception as exc:  # noqa: BLE001
                        failed = True
                        msgs.append(f"{crop.name}: {explain(str(exc))}")
            finally:
                self._syncing = False
                text = " · ".join(msgs)
                job.done("Sincronización con errores" if failed else "Sincronización terminada", text)
                job.__exit__()
            task_badges.finish("sync", "error" if failed else "done" if did else "empty",
                               text if (failed or did) else "No había nada nuevo que sincronizar")
            Clock.schedule_once(lambda *_: self.toast(text))
        self.workers.submit(work)

    def open_ai_lab(self):
        """Módulo de calibración: requiere PIN (por defecto 1234)."""
        form = PinForm()

        def ok(f):
            if self.pin.verify(f.ids.pin.text):
                self.ailab.games_only = False      # desde Ajustes: el entrenador completo
                self.go("ailab")
                return True
            wait = self.pin.locked_seconds
            f.ids.msg.text = (f"Demasiados intentos. Espere {wait} s." if wait
                              else "PIN incorrecto.")
            f.ids.pin.text = ""
            return False

        dialog = form_dialog("Acceso restringido · Calibración IA", form, ok, "INGRESAR")
        # «Listo» en el teclado también entra.
        form.ids.pin.bind(on_text_validate=lambda *_: ok(form) and dialog.dismiss())

    # ---------------------------------------------------------- utilidades
    def toast(self, text: str):
        MDSnackbar(MDLabel(text=text, theme_text_color="Custom", text_color=(1, 1, 1, 1)),
                   md_bg_color=theme.c(theme.FILL_DARK, .94), radius=[dp(18)] * 4,
                   y=dp(108), pos_hint={"center_x": .5}, size_hint_x=.9, duration=2.5).open()

    def _thumb_dest(self, path: str, size: int) -> str | None:
        try:
            key = hashlib.md5(f"{path}|{os.path.getmtime(path)}|{size}".encode()).hexdigest()
        except OSError:
            return None
        return os.path.join(data_subdir("thumbs"), key + ".jpg")

    def set_season(self, season: int) -> None:
        """Temporada que muestran muestreo, vista previa e informes (sin mezclar registros):
        en la temporada en curso, la semana actual; en otra, su última semana con datos."""
        if season == self.db.current_season():
            self.week = self.db.current_week()
        else:
            self.week = self.db.last_week(season) or self.db.ensure_week(season, 1)
        self.season = self.week["season"]

    def thumb(self, path: str, size: int = 320) -> str:
        """Miniatura cacheada (síncrona; usar thumb_async desde la interfaz)."""
        dest = self._thumb_dest(path, size)
        if dest is None:
            return path
        if not os.path.exists(dest):
            try:
                make_thumbnail(path, dest, size)
            except Exception:
                return path
        return dest

    def thumb_async(self, path: str, size: int, callback) -> None:
        """Entrega la miniatura a `callback` sin bloquear la interfaz."""
        dest = self._thumb_dest(path, size)
        if dest and os.path.exists(dest):
            callback(dest)
            return

        def work():
            result = self.thumb(path, size)
            Clock.schedule_once(lambda *_: callback(result))

        self.workers.submit(work)

    def run_report(self, job, on_done=None):
        self.toast("Generando informe…")

        def work():
            res = None
            try:
                with perf.timed("informe.bajar fotos"):
                    self._fetch_report_photos()
                with perf.timed("informe.generar", lambda: os.path.basename(getattr(res, "path", "") or "")):
                    res = job()
                self._report_done(res, None, on_done)
            except Exception as exc:  # noqa: BLE001
                self._report_done(None, exc, on_done)
            finally:
                try:
                    from drive_backup import _detach
                    _detach()
                except Exception:  # noqa: BLE001
                    pass

        threading.Thread(target=work, daemon=True).start()

    def _fetch_report_photos(self) -> None:
        """Antes de un informe: las fotos del ensayo que no están en el teléfono (tomadas
        en otro equipo y aún no bajadas) se bajan de Drive, para que el informe las traiga."""
        try:
            missing = self.db.register_missing_photos()
            if not missing or not self.db.get_setting("drive_enabled", False) or "drive" not in self.__dict__:
                return
            Clock.schedule_once(lambda *_: self.toast(f"Bajando de Drive {missing} foto(s) para el informe…"))
            self.sync.fetch_missing(self.db, None)
        except Exception as exc:  # noqa: BLE001 (sin red: el informe sale con lo que hay)
            print("fotos del informe:", exc)

    @mainthread
    def _report_done(self, res, error, on_done):
        if error:
            self.toast(f"Error al generar: {error}")
            return
        if getattr(res, "missing", 0):
            self.toast(f"Atención: {res.missing} foto(s) no están en el teléfono y no salen en el informe "
                       "(sincronice con Wi-Fi para bajarlas)")
        if on_done:
            on_done(res)
        self.report_actions(res.path, title="Informe listo",
                            info=f"{os.path.basename(res.path)} · {res.size_kb} KB")

    # ------------------------------------------- enviar / guardar informes
    def report_actions(self, path: str, title: str = "Informe", info: str = "", viewable: bool = True):
        """Menú: WhatsApp, correo, guardar en el teléfono, ver u otras apps."""
        from ui.screens import pick_dialog
        size_mb = os.path.getsize(path) / 1e6
        heavy = size_mb > 20
        mail_note = (f"{size_mb:.0f} MB: puede superar el límite de adjuntos del correo" if heavy
                     else "Gmail, Outlook u otra app de correo")
        options = [
            ("WhatsApp", "Enviar como documento", lambda: self.share_file(path, target="whatsapp")),
            ("Correo electrónico", mail_note, lambda: self.send_email(path)),
            ("Guardar en el teléfono", "Descargas › AeonCrop", lambda: self.save_file(path)),
            ("Guardar en Google Drive", "Carpeta de la semana en «AeonCrop»"
             if self.db.get_setting("drive_enabled", False) else "Primero conecte Drive en Ajustes",
             lambda: self.save_to_drive(path)),
            ("Ver informe", "Abrir en el lector de PDF" if path.endswith(".pdf") else "Abrir en el navegador",
             lambda: self.open_file(path)),
            ("Otras apps…", "Drive, Telegram, Bluetooth…", lambda: self.share_file(path)),
        ]
        if not viewable:
            options = [o for o in options if o[0] != "Ver informe"]
        pick_dialog(f"{title}" + (f"\n{info}" if info else ""), options)

    def _mime(self, path: str) -> str:
        return MIME.get(os.path.splitext(path)[1], "*/*")

    def open_file(self, path: str):
        try:
            self.media.open(path, self._mime(path))
        except Exception as exc:  # noqa: BLE001
            self.toast(f"No se pudo abrir: {exc}")

    def save_file(self, path: str):
        try:
            where = self.media.save_public(path, self._mime(path))
            self.toast(f"Guardado en {where}")
        except Exception as exc:  # noqa: BLE001
            self.toast(f"No se pudo guardar: {exc}")

    def send_email(self, path: str):
        """Una app de correo → directo; varias → el usuario elige; ninguna → menú general."""
        try:
            apps = self.media.email_apps()
        except Exception:  # noqa: BLE001
            apps = []
        if len(apps) == 1:
            self.share_file(path, target=f"email:{apps[0][1]}")
        elif apps:
            from ui.screens import pick_dialog
            pick_dialog("Enviar por correo con…", [
                (label, "", lambda pkg=pkg: self.share_file(path, target=f"email:{pkg}"))
                for label, pkg in apps])
        else:
            self.share_file(path, target="email")

    def save_to_drive(self, path: str):
        if not self.db.get_setting("drive_enabled", False):
            self.toast("Conecte Google Drive en Ajustes › Respaldo en Google Drive")
            return
        remote = self.drive.enqueue_report(path)
        self.toast(f"Se sube a Drive: {remote.rsplit('/', 1)[0]}")

    def share_file(self, path: str, mime: str | None = None, target: str | None = None):
        name = os.path.splitext(os.path.basename(path))[0]
        try:
            self.media.share(path, mime or self._mime(path), target=target,
                             subject=f"AeonCrop · {name}",
                             text="Informe fenológico generado con AeonCrop. Ábralo con el "
                                  "navegador del teléfono o del computador.")
        except Exception as exc:  # noqa: BLE001
            self.toast(f"No se pudo compartir: {exc}")

    def _preload_iaplus(self):
        from ui import boxes
        boxes.preload()

    def _drive_daily(self):
        _step("respaldo diario")
        try:
            with perf.timed("drive.respaldo diario de la base"):
                done = self.drive.backup_database()
            if done is None:
                self.drive.flush_async()
        except Exception as exc:  # noqa: BLE001
            print("drive daily backup:", exc)

    def reload_data(self):
        """Tras restaurar un respaldo: descarta cachés y vuelve a leer todo (el registro de
        ensayos también pudo cambiar)."""
        ws = self.workspaces.get(self.workspace["id"]) if self.workspace else None
        if ws is None or ws["archived"]:
            ws = self.workspaces.last()
        self.open_workspace(ws["id"])
        self.reminders.apply()

    def backup_photo(self, photo_id: int, path: str) -> None:
        """Encola la foto para respaldo en Google Drive (si está activado)."""
        if not self.db.get_setting("drive_enabled", False):
            return
        self.drive.enqueue(photo_id, path)

    def backup_extra(self, path: str, start_date: str, folder: str) -> None:
        """Fotos adjuntas o de mediciones → carpeta de la semana en Drive («…/Adjuntas», «…/<medición>»)."""
        if not self.db.get_setting("drive_enabled", False):
            return
        safe = folder.replace("/", "-").strip() or "Otras"
        # Con su registro ya guardado, va a «semana/variedad o parcela (I+D)/<carpeta>/».
        remote = self.drive._target_for(path) or (f"{self.drive.week_path(start_date)}/{safe}/"
                                                  f"{os.path.basename(path)}")
        self.drive.enqueue(None, path, remote=remote)

    def _check_reminder(self):
        if self.reminders.check_due():
            self.toast("Recordatorio: hoy corresponde el muestreo semanal.")

    def _desktop_file_chooser(self, callback, exts):
        from kivymd.uix.filemanager import MDFileManager

        def select(path):
            self._file_manager.close()
            callback(path if os.path.isfile(path) else None)

        def exit_manager(*_):
            self._file_manager.close()
            callback(None)

        self._file_manager = MDFileManager(select_path=select, exit_manager=exit_manager,
                                           ext=list(exts), preview=False)
        self._file_manager.show(os.path.expanduser("~"))


if __name__ == "__main__":
    AeonCropApp().run()
