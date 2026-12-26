"""
Asistentes animados de AeonCrop (como el clip de ayuda de los 2000, pero de la familia):

* Crono (reloj de Aeon, magenta): el tiempo que pasa — semanas, calendario, cosecha, línea de tiempo.
* Kairo (reloj de Aeon, azul): el momento justo — diseño, mapas, informes, IA, Drive.
* La mascota del cultivo (Rubi en frambuesa): terreno — registros, fotos, plantas, mediciones.

Al entrar a una pantalla principal aparece el que corresponde, salta junto al borde y dice
una frase corta; a los pocos segundos (o al tocarlo) se va. Modo (Ajustes):
«tocar» (por defecto: solo la primera vez que se entra a cada pantalla en la sesión),
«siempre» (también se queda paseando por abajo) o «nunca».

Etapa 1: una sola imagen por personaje que salta, se estira y camina (sin poses).
"""
from __future__ import annotations

import random

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, PopMatrix, PushMatrix, RoundedRectangle, Scale
from kivy.metrics import dp
from kivy.properties import NumericProperty
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.label import Label

from platform_utils import global_get, global_set, resource_path
from ui import theme

MODES = {"tocar": ("Al entrar a cada pantalla", "Aparecen una vez por pantalla y se van solos"),
         "siempre": ("Siempre a la vista", "Además pasean por abajo de vez en cuando"),
         "nunca": ("Nunca", "Sin asistentes")}
NAMES = {"crono": "Crono", "kairo": "Kairo"}
COLORS = {"crono": "#C02058", "kairo": "#3B4A9E", "cultivo": "#A8184A"}

# pantalla -> (personaje, frase). «cultivo» = la mascota del cultivo elegido.
TIPS = {
    "crops": ("kairo", "¡Hola! Arriba eliges el cultivo; toca cualquier módulo para empezar."),
    "gps_ensayos": ("kairo", "Quédate quieto en cada punto: yo promedio el GPS."),
    "start": ("cultivo", "¿Salimos al campo? Aquí están tus módulos."),
    "home": ("cultivo", "Elige la parcela y toma canopia y detalle."),
    "observation": ("cultivo", "Canopia y detalle; yo renombro las fotos."),
    "measure": ("cultivo", "Planilla lista: toca una celda y anota."),
    "rapidos": ("cultivo", "Elige un ensayo, toca una parcela y anota: ¡rápido!"),
    "rapidos_ensayo": ("cultivo", "Arriba eliges qué dato anotas y el día."),
    "plantas": ("cultivo", "Cada planta con su ficha y su historia."),
    "notebook": ("cultivo", "Anota lo que viste; yo te guardo la hoja."),
    "variety": ("cultivo", "Todo lo de esta variedad, semana a semana."),
    "cosecha": ("crono", "La máquina vuelve cada 2 a 3 días; yo llevo la cuenta."),
    "cosecha_sitio": ("crono", "Marca cuándo pasó y cuántos kilos salieron."),
    "timeline": ("crono", "Mira cómo avanzó cada variedad en la temporada."),
    "yield": ("crono", "Vamos a ver cuánto rindió cada pasada."),
    "heatmap": ("crono", "Toda la temporada de un vistazo."),
    "disenos": ("kairo", "Trazo el plano: tratamientos, bloques y bordes."),
    "diseno": ("kairo", "Toca una parcela para cambiarla."),
    "mapa_ensayos": ("kairo", "Cada ensayo sobre sus hileras reales."),
    "scout": ("kairo", "A buscar plagas, enfermedades y malezas."),
    "ailab": ("kairo", "Enséñame con tus fotos y aprendo."),
    "aeonlab": ("kairo", "Este es nuestro laboratorio: aquí probamos ideas nuevas."),
    "settings": ("kairo", "Aquí cambias colores, íconos y a nosotros."),
}


def mode() -> str:
    m = global_get("assistant_mode", "tocar")
    return m if m in MODES else "tocar"


def set_mode(m: str) -> None:
    global_set("assistant_mode", m)
    layer = _layer
    if layer is not None:
        layer.apply_mode()


def image_for(who: str) -> str:
    """Imagen del personaje: Crono y Kairo siempre; el del cultivo según el cultivo."""
    if who in ("crono", "kairo"):
        return resource_path("assets", "avatars", "aeon", f"{who}.png")
    crop = theme.crop_id
    own = resource_path("assets", "avatars", crop, "avatar.png")
    import os
    return own if os.path.exists(own) else theme.fruit_icon(crop)


def name_for(who: str) -> str:
    if who in NAMES:
        return NAMES[who]
    import crops
    for cid, _n, _g, mascot in crops.CATALOG:
        if cid == theme.crop_id:
            return mascot
    return "Rubi"


class Mascot(Image):
    sx = NumericProperty(1)
    sy = NumericProperty(1)

    def __init__(self, **kw):
        super().__init__(fit_mode="contain", mipmap=True, size_hint=(None, None),
                         size=(dp(78), dp(78)), **kw)
        with self.canvas.before:
            PushMatrix()
            self._sc = Scale(origin=self.center)
        with self.canvas.after:
            PopMatrix()
        self.bind(sx=self._upd, sy=self._upd, pos=self._upd, size=self._upd)

    def _upd(self, *_):
        self._sc.x, self._sc.y = self.sx, self.sy
        self._sc.origin = (self.center_x, self.y)


class Bubble(Label):
    def __init__(self, **kw):
        super().__init__(markup=True, font_size="13.5sp", color=theme.c("#2A1520"),
                         size_hint=(None, None), halign="left", valign="middle",
                         padding=(dp(12), dp(8)), **kw)
        self.text_size = (dp(210), None)
        self.bind(texture_size=lambda *_: setattr(self, "size", self.texture_size))
        with self.canvas.before:
            Color(1, 1, 1, .97)
            self._bg = RoundedRectangle(radius=[dp(14)])
        self.bind(pos=self._bgupd, size=self._bgupd)

    def _bgupd(self, *_):
        self._bg.pos, self._bg.size = self.pos, self.size


class AssistantLayer(FloatLayout):
    """Capa transparente sobre toda la app: solo atrapa el toque sobre el personaje."""

    def __init__(self, **kw):
        super().__init__(size=Window.size, **kw)
        Window.bind(size=lambda w, s: setattr(self, "size", s))
        self.who = None
        self.seen: set[str] = set()
        self.mascot = Mascot(opacity=0)
        self.bubble = Bubble(opacity=0)
        self.add_widget(self.mascot)
        self.add_widget(self.bubble)
        self._hide_ev = None
        self._wander_ev = None
        self._bob = None
        self.apply_mode()

    # ------------------------------------------------------------------ toques
    def on_touch_down(self, touch):
        if self.mascot.opacity > .5 and self.mascot.collide_point(*touch.pos):
            self.hide()
            return True
        return False

    def on_touch_move(self, touch):
        return False

    def on_touch_up(self, touch):
        return False

    # ------------------------------------------------------------------ modo
    def apply_mode(self):
        m = mode()
        if self._wander_ev is not None:
            self._wander_ev.cancel()
            self._wander_ev = None
        if m == "nunca":
            self.hide(now=True)
        elif m == "siempre":
            self._wander_ev = Clock.schedule_interval(lambda *_: self.wander(), 28)

    # ------------------------------------------------------------------ acciones
    def on_screen(self, name: str):
        if mode() == "nunca" or name not in TIPS:
            return
        from ui import theme
        if name == "crops" and theme.layout == "campo":   # taparía la ficha del mapa
            return
        if mode() == "tocar" and name in self.seen:
            return
        self.seen.add(name)
        who, text = TIPS[name]
        Clock.schedule_once(lambda *_: self.say(who, text), .45)

    def say(self, who: str, text: str, duration: float = 4.2):
        if mode() == "nunca":
            return
        m = self.mascot
        m.source = image_for(who)
        self.who = who
        # entra desde el borde derecho, sobre la barra de abajo
        y = dp(112)
        x_end = self.width - m.width - dp(14)
        if m.opacity < .5:
            m.pos = (self.width + dp(10), y)
        Animation.cancel_all(m)
        m.opacity = 1
        (Animation(x=x_end, y=y, d=.45, t="out_back")).start(m)
        Clock.schedule_once(lambda *_: self.hop(), .45)
        col = COLORS.get(who, COLORS["cultivo"])
        b = self.bubble
        b.text = f"[b][color={col}]{name_for(who)}:[/color][/b] {text}"
        b.texture_update()
        b.size = b.texture_size
        b.pos = (max(dp(10), x_end - b.width + dp(30)), y + m.height + dp(4))
        Animation.cancel_all(b)
        b.opacity = 0
        Animation(opacity=1, d=.25).start(b)
        self._start_bob()
        if self._hide_ev is not None:
            self._hide_ev.cancel()
        self._hide_ev = Clock.schedule_once(lambda *_: self.hide(), duration)

    def hop(self):
        m = self.mascot
        Animation.cancel_all(m, "sx", "sy")
        (Animation(sx=.9, sy=1.12, d=.12) + Animation(sx=1.1, sy=.9, d=.12)
         + Animation(sx=1, sy=1, d=.18, t="out_back")).start(m)

    def _start_bob(self):
        if self._bob is not None:
            return
        m = self.mascot
        self._bob = (Animation(sy=1.04, sx=.98, d=.9, t="in_out_sine")
                     + Animation(sy=1, sx=1, d=.9, t="in_out_sine"))
        self._bob.repeat = True
        self._bob.start(m)

    def _stop_bob(self):
        if self._bob is not None:
            self._bob.stop(self.mascot)
            self._bob = None

    def hide(self, now: bool = False):
        b, m = self.bubble, self.mascot
        Animation.cancel_all(b)
        if now:
            b.opacity = m.opacity = 0
            self._stop_bob()
            return
        Animation(opacity=0, d=.2).start(b)
        if mode() == "siempre":           # se queda abajo, chico, sin burbuja
            return
        self._stop_bob()
        a = Animation(x=self.width + dp(20), d=.5, t="in_back")
        a.bind(on_complete=lambda *_: setattr(m, "opacity", 0))
        a.start(m)

    def wander(self):
        """Modo «siempre»: pasea por abajo y a ratos saluda."""
        m = self.mascot
        if self.bubble.opacity > .1:
            return
        if m.opacity < .5:
            m.source = image_for(random.choice(["crono", "kairo", "cultivo"]))
            m.pos = (self.width + dp(10), dp(112))
            m.opacity = 1
            self._start_bob()
        x = random.uniform(dp(14), self.width - m.width - dp(14))
        Animation.cancel_all(m, "x")
        Animation(x=x, d=2.4, t="in_out_sine").start(m)
        Clock.schedule_once(lambda *_: self.hop(), 2.4)


_layer: AssistantLayer | None = None


def install(app) -> AssistantLayer:
    """Pone la capa sobre la app y escucha los cambios de pantalla."""
    global _layer
    if _layer is None:
        _layer = AssistantLayer()
        Window.add_widget(_layer)
        app.sm.bind(current=lambda sm, name: _layer.on_screen(name))
    return _layer


def layer() -> AssistantLayer | None:
    return _layer
