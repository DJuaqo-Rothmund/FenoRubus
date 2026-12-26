"""
AeonLab: el módulo general y experimental de AeonCrop (no es de ningún cultivo).

Es el lugar para probar ideas de educación agrícola. Primer experimento: la planta de
frambuesa en 3D (lab/frambuesa3d; en la app, assets/lab/frambuesa3d.html, sin internet). Se abre desde el selector de cultivos, con su clave
(main.open_aeonlab; 1234 por defecto).
"""
from __future__ import annotations

from kivy.lang import Builder
from kivymd.app import MDApp
from kivymd.uix.screen import MDScreen

from platform_utils import resource_path

NAME = "AeonLab"
COLOR = "#3B4A9E"
FACE = resource_path("assets", "avatars", "aeon", "kairo.png")

PLANT = resource_path("assets", "lab", "frambuesa3d.html")

KV = """
#:import c ui.theme.c
#:import theme ui.theme
<AeonLabScreen>:
    md_bg_color: 0, 0, 0, 0
    MDBoxLayout:
        orientation: "vertical"
        TopBar:
            title: "AeonLab"
            left_action_items: [["arrow-left", lambda x: app.back()]]
        FloatLayout:
            Image:
                source: root.face
                fit_mode: "contain"
                mipmap: True
                size_hint: None, None
                size: dp(150), dp(150)
                pos_hint: {"center_x": .5, "center_y": .6}
            MDLabel:
                text: "[b]Frambuesa 3D[/b]\\n[size=13sp]Poda, arranca, desarma y corta el mulch.[/size]"
                markup: True
                halign: "center"
                theme_text_color: "Custom"
                text_color: c(theme.LEAF_DARK)
                size_hint: .8, None
                height: dp(60)
                pos_hint: {"center_x": .5, "center_y": .42}
            PrimaryButton:
                text: "Abrir la planta"
                size_hint: .7, None
                pos_hint: {"center_x": .5, "center_y": .32}
                on_release: root.open_plant()
"""


class AeonLabScreen(MDScreen):
    face = FACE

    def open_plant(self) -> None:
        MDApp.get_running_app().media.preview(PLANT, "AeonLab · Frambuesa 3D")


def open_home() -> None:
    a = MDApp.get_running_app()
    if not a.sm.has_screen("aeonlab"):
        if not getattr(AeonLabScreen, "_kv", False):
            Builder.load_string(KV)
            AeonLabScreen._kv = True
        a.sm.add_widget(AeonLabScreen(name="aeonlab"))
    a.go("aeonlab")
