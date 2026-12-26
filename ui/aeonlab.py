"""
AeonLab: el módulo general y experimental de AeonCrop (no es de ningún cultivo).

Es el lugar para probar ideas de educación agrícola. Se abre desde el selector de cultivos, con
su clave (main.open_aeonlab; 1234 por defecto). Primera sección: «Modelos 3D», con una planta
interactiva por cultivo (lab/frambuesa3d; en la app, assets/lab/<cultivo>3d.html, sin internet).
"""
from __future__ import annotations

from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import StringProperty
from kivy.uix.image import Image
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.screen import MDScreen

from platform_utils import resource_path
from ui.ws_cards import _Card

NAME = "AeonLab"
COLOR = "#3B4A9E"
FACE = resource_path("assets", "avatars", "aeon", "kairo.png")

# (cultivo, nombre, qué trae, degradado). Para sumar otro: su modelo en lab/ y una línea aquí.
MODELS = (
    ("frambuesa", "Frambuesa", "Floricañas y primocañas, hilera, amarre y cosechas", ("#D8436B", "#8E1F47")),
    ("frutilla", "Frutilla", "Corona, estolones, flor y fruto, con todo su ciclo", ("#E4573D", "#A3212B")),
)


def model_path(crop: str) -> str:
    return resource_path("assets", "lab", f"{crop}3d.html")


KV = """
#:import c ui.theme.c
#:import theme ui.theme
<LabPage>:
    md_bg_color: 0, 0, 0, 0
    MDBoxLayout:
        orientation: "vertical"
        TopBar:
            title: root.heading
            left_action_items: [["arrow-left", lambda x: app.back()]]
        MDScrollView:
            MDBoxLayout:
                id: box
                orientation: "vertical"
                adaptive_height: True
                padding: dp(16), dp(14), dp(16), dp(24)
                spacing: dp(14)
                MDLabel:
                    text: root.intro
                    adaptive_height: True
                    theme_text_color: "Custom"
                    text_color: c(theme.LEAF_DARK)
"""


class LabCard(_Card):
    """Tarjeta grande: imagen a la izquierda, nombre y una línea de qué trae."""

    def __init__(self, title: str, sub: str, image: str, colors, on_open, **kw):
        super().__init__(orientation="horizontal", size_hint_y=None, height=dp(116), spacing=dp(14),
                         padding=(dp(16), dp(12)), c1=colors[0], c2=colors[1], **kw)
        self.title = title
        self.add_widget(Image(source=image, fit_mode="contain", mipmap=True, size_hint_x=None, width=dp(84)))
        col = MDBoxLayout(orientation="vertical", spacing=dp(2))
        col.add_widget(MDLabel(text=title, bold=True, font_style="H6", valign="bottom",
                               theme_text_color="Custom", text_color=(1, 1, 1, 1)))
        col.add_widget(MDLabel(text=sub, font_style="Body2", valign="top",
                               theme_text_color="Custom", text_color=(1, 1, 1, .88)))
        self.add_widget(col)
        self.bind(on_release=lambda *_: on_open())


class LabPage(MDScreen):
    heading = StringProperty(NAME)
    intro = StringProperty("")


def _page(name: str, heading: str, intro: str, cards) -> None:
    a = MDApp.get_running_app()
    if not a.sm.has_screen(name):
        if not getattr(LabPage, "_kv", False):
            Builder.load_string(KV)
            LabPage._kv = True
        page = LabPage(name=name, heading=heading, intro=intro)
        for card in cards():
            page.ids.box.add_widget(card)
        a.sm.add_widget(page)
    a.go(name)


def open_home() -> None:
    _page("aeonlab", NAME, "El laboratorio de AeonCrop: ideas nuevas para aprender y enseñar.", lambda: [
        LabCard("Modelos 3D", "Plantas para girar, podar, cosechar y desarmar", FACE, (COLOR, "#232C66"), open_models)])


def open_models() -> None:
    _page("modelos3d", "Modelos 3D", "Elija un cultivo. Funcionan sin internet.", lambda: [
        LabCard(title, sub, resource_path("assets", "crops_fruit", f"{crop}.png"), colors,
                lambda crop=crop, title=title: open_model(crop, title))
        for crop, title, sub, colors in MODELS])


def open_model(crop: str, title: str) -> None:
    MDApp.get_running_app().media.preview(model_path(crop), f"Modelos 3D · {title}")
