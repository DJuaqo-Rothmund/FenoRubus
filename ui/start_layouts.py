"""
ui/start_layouts.py
===================
Diseños del inicio de cada Pheno además de «Ilustrado» (ui/home.py) y «Tarjetas»
(ui/start_tech.py). Se eligen en Ajustes › Diseño y se combinan con cualquier color:

* `StartLista`   — filas grandes con ícono, nombre y su dato; botón «Muestrear ahora».
* `StartMosaico` — cuatro bloques grandes de color, cada uno con su ícono y su dato.
* `StartTerreno` — alto contraste y botones enormes (pleno sol, con guantes).

Todos comparten la cabecera (volver a AeonCrop, ajustes, sincronizar, notificaciones), el
saludo y el avance de la semana (ui.home.StartMini).
"""
from __future__ import annotations

from kivy.lang import Builder
from kivy.properties import ColorProperty, DictProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout

from ui.home import StartMini

# (clave, nombre, ícono (atributo de theme), acción KV, color del módulo)
MODULES = [
    ("feno", "Fenología y mediciones", "START_ID", "root.open_pheno()", "#AB1D59"),
    ("nb", "Cuaderno de campo", "START_NOTEBOOK", "app.open_notebook()", "#6B4423"),
    ("yield", "Rendimiento", "START_YIELD", "app.open_yield()", "#2F7F92"),
    ("pl", "Plantas", "START_PLANTAS", "app.open_plantas()", "#2F6B4F"),
    ("cos", "Calendario de cosecha", "START_COSECHA", "app.open_cosecha()", "#AB1D59"),
]
TILE_BG = {"feno": "#F8D3E0", "nb": "#F1DDBF", "yield": "#CDE6EE", "pl": "#D9EDCF", "cos": "#F4DCE6"}


def _header(logo_h: int = 56, wordmark_h: int = 30, center: bool = True) -> str:
    """Logo, nombre, saludo y avance de la semana (los ids que usa StartBase)."""
    return f'''
        Image:
            id: logo
            source: theme.FRUIT_SIMPLE
            fit_mode: "contain"
            mipmap: True
            size_hint_y: None
            height: dp({logo_h})
        Image:
            source: theme.WORDMARK
            fit_mode: "contain"
            mipmap: True
            size_hint_y: None
            height: dp({wordmark_h})
        MDLabel:
            id: greeting
            opacity: 0
            size_hint_y: None
            height: 0
            halign: "center"
            font_style: "Subtitle2"
            bold: True
            theme_text_color: "Custom"
            text_color: c(theme.LEAF_DARK)
            on_touch_down: root.ask_name() if self.collide_point(*args[1].pos) else None
        AnchorLayout:
            size_hint_y: None
            height: 0
            opacity: 0
            Widget:
                id: week_chip
                size_hint: None, None
                height: dp(22)
                width: week_lbl.texture_size[0] + dp(22)
                opacity: 1 if week_lbl.text else 0
                canvas.before:
                    Color:
                        rgba: c(theme.SURFACE, .8)
                    RoundedRectangle:
                        pos: self.pos
                        size: self.size
                        radius: [dp(11)]
                Label:
                    id: week_lbl
                    font_size: "11sp"
                    color: c(theme.LEAF_DARK)
                    size_hint: None, None
                    size: self.texture_size
                    pos: week_chip.x + dp(11), week_chip.center_y - self.height / 2
        Widget:
            id: week_bar
            size_hint_y: None
            height: 0
            progress: 0
'''


_TOP = '''
    HomeMark:
        id: home_btn
        pos_hint: {"x": .025, "top": .985}
        on_release: app.open_crops()
    MDIconButton:
        id: gear
        icon: "cog-outline"
        icon_size: "24sp"
        theme_icon_color: "Custom"
        icon_color: c(theme.LEAF_DARK, .8)
        pos: home_btn.right + dp(2), home_btn.center_y - self.height / 2
        on_release: app.open_settings(general_only=True)
    MDIconButton:
        id: syncbtn
        icon: "sync"
        icon_size: "24sp"
        theme_icon_color: "Custom"
        icon_color: c(theme.LEAF_DARK, .8)
        pos: gear.right - dp(8), gear.y
        on_release: root.sync_now()
        canvas.before:
            PushMatrix
            Rotate:
                angle: root.sync_angle
                origin: self.center
        canvas.after:
            PopMatrix
    BellButton:
        id: bell
        pending: 0
        pos_hint: {"right": .975, "top": .985}
        on_release: root.open_tasks()
'''

_PILLS = '''
        AnchorLayout:
            size_hint_y: None
            height: dp(28)
            BoxLayout:
                id: pills
                size_hint: None, None
                height: dp(24)
                spacing: dp(6)
'''


def _rows() -> str:
    out = ""
    for key, name, icon, action, col in MODULES:
        out += f'''
        ModuleRow:
            title: "{name}"
            key: "{key}"
            source: theme.{icon}
            accent: theme.on_bg("{col}")
            on_release: {action}'''
    return out


def _tiles() -> str:
    out = ""
    for key, name, icon, action, col in MODULES:
        out += f'''
            ModuleTile:
                title: "{name}"
                key: "{key}"
                source: theme.{icon}
                tile: c("{TILE_BG[key]}")
                on_release: {action}'''
    return out


def _big() -> str:
    out = ""
    for key, name, icon, action, col in MODULES:
        out += f'''
        BigButton:
            title: "{name}"
            key: "{key}"
            source: theme.{icon}
            tone: c("{col}")
            on_release: {action}'''
    return out


KV = '''
#:import c ui.theme.c
#:import theme ui.theme
<ModuleRow>:
    size_hint_y: None
    height: dp(74)
    padding: dp(10), dp(8), dp(14), dp(8)
    spacing: dp(12)
    canvas.before:
        Color:
            rgba: c(theme.SURFACE, .82 if self.state == "normal" else .6)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(18)]
        Color:
            rgba: c(theme.LINE)
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(18))
            width: dp(1)
    Widget:
        size_hint: None, None
        size: dp(56), dp(56)
        pos_hint: {"center_y": .5}
        canvas:
            Color:
                rgba: c("#FFFFFF", .92)
            RoundedRectangle:
                pos: self.pos
                size: self.size
                radius: [dp(14)]
            Color:
                rgba: 1, 1, 1, 1
            Rectangle:
                source: root.source
                pos: self.x + dp(3), self.y + dp(3)
                size: self.width - dp(6), self.height - dp(6)
    BoxLayout:
        orientation: "vertical"
        pos_hint: {"center_y": .5}
        size_hint_y: None
        height: dp(44)
        Label:
            text: root.title
            bold: True
            font_size: "16sp"
            color: c(theme.INK)
            halign: "left"
            valign: "bottom"
            text_size: self.size
            shorten: True
        Label:
            text: root.sub
            font_size: "12.5sp"
            color: c(theme.MUTED)
            halign: "left"
            valign: "top"
            text_size: self.size
            shorten: True
    MDIcon:
        icon: "chevron-right"
        theme_text_color: "Custom"
        text_color: root.accent
        size_hint_x: None
        width: dp(24)
        pos_hint: {"center_y": .5}

<ModuleTile>:
    orientation: "vertical"
    padding: dp(8), dp(10), dp(8), dp(10)
    spacing: dp(2)
    canvas.before:
        Color:
            rgba: (root.tile[0], root.tile[1], root.tile[2], 1 if self.state == "normal" else .8)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(24)]
    Image:
        source: root.source
        fit_mode: "contain"
        mipmap: True
    Label:
        text: root.title
        bold: True
        font_size: "14sp"
        color: c("#1B2A23")
        halign: "center"
        valign: "middle"
        text_size: self.width, None
        size_hint_y: None
        height: self.texture_size[1]
    Label:
        text: root.sub
        font_size: "11.5sp"
        color: c("#41534A")
        halign: "center"
        text_size: self.width, None
        size_hint_y: None
        height: self.texture_size[1]

<BigButton>:
    size_hint_y: None
    height: dp(92)
    padding: dp(12), dp(10), dp(16), dp(10)
    spacing: dp(14)
    canvas.before:
        Color:
            rgba: (root.tone[0], root.tone[1], root.tone[2], 1 if self.state == "normal" else .8)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(20)]
    Widget:
        size_hint: None, None
        size: dp(68), dp(68)
        pos_hint: {"center_y": .5}
        canvas:
            Color:
                rgba: 1, 1, 1, 1
            Ellipse:
                pos: self.pos
                size: self.size
            Rectangle:
                source: root.source
                pos: self.x + dp(6), self.y + dp(6)
                size: self.width - dp(12), self.height - dp(12)
    BoxLayout:
        orientation: "vertical"
        pos_hint: {"center_y": .5}
        size_hint_y: None
        height: dp(58)
        Label:
            text: root.title
            bold: True
            font_size: "21sp"
            color: 1, 1, 1, 1
            halign: "left"
            valign: "bottom"
            text_size: self.size
            shorten: True
        Label:
            text: root.sub
            font_size: "14sp"
            bold: True
            color: 1, 1, 1, .92
            halign: "left"
            valign: "top"
            text_size: self.size
            shorten: True

<StartLista>:
    md_bg_color: 0, 0, 0, 0
    canvas.before:
        Rectangle:
            source: theme.START_BG
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(18), dp(60), dp(18), dp(16)
        spacing: dp(8)
''' + _header(96, 44) + '''
        Widget:
            size_hint_y: .35''' + _rows() + '''
        Widget:
            size_hint_y: .2
        PillButton:
            text: "Muestrear ahora"
            font_size: "16sp"
            bold: True
            selected: True
            size_hint_y: None
            height: dp(52)
            on_release: root.open_pheno()
''' + _PILLS + _TOP + '''
<StartMosaico>:
    md_bg_color: 0, 0, 0, 0
    canvas.before:
        Rectangle:
            source: theme.START_BG
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(16), dp(60), dp(16), dp(16)
        spacing: dp(8)
''' + _header(96, 44) + '''
        GridLayout:
            cols: 2
            spacing: dp(12)
            padding: 0, dp(8), 0, 0''' + _tiles() + '''
''' + _PILLS + _TOP + '''
<StartTerreno>:
    md_bg_color: 0, 0, 0, 0
    canvas.before:
        Color:
            rgba: (0, 0, 0, 1) if theme.is_dark() else (1, 1, 1, 1)
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(16), dp(62), dp(16), dp(14)
        spacing: dp(10)
''' + _header(70, 36) + '''
        Widget:
            size_hint_y: .2''' + _big() + '''
        Widget:
            size_hint_y: .2
''' + _PILLS + _TOP


class ModuleRow(ButtonBehavior, BoxLayout):
    key = StringProperty()
    title = StringProperty()
    sub = StringProperty()
    source = StringProperty()
    accent = ColorProperty([0, 0, 0, 1])


class ModuleTile(ButtonBehavior, BoxLayout):
    key = StringProperty()
    title = StringProperty()
    sub = StringProperty()
    source = StringProperty()
    tile = ColorProperty([1, 1, 1, 1])


class BigButton(ButtonBehavior, BoxLayout):
    key = StringProperty()
    title = StringProperty()
    sub = StringProperty()
    source = StringProperty()
    tone = ColorProperty([0, 0, 0, 1])


class _DataStart(StartMini):
    """Inicio con el dato de cada módulo (no flota: botones quietos y grandes)."""
    subs = DictProperty()
    FLOAT = ()
    TILES = ()

    def refresh(self):
        super().refresh()
        try:
            self.subs = self.module_info()
            for w in self.walk(restrict=True):
                if isinstance(w, (ModuleRow, ModuleTile, BigButton)):
                    w.sub = self.subs.get(w.key, "")
        except Exception as exc:  # noqa: BLE001 - nunca bloquear el inicio
            import crashguard
            crashguard.quiet(exc, "inicio: datos de los módulos")


class StartLista(_DataStart):
    pass


class StartMosaico(_DataStart):
    pass


class StartTerreno(_DataStart):
    pass


CLASSES = {"lista": StartLista, "mosaico": StartMosaico, "terreno": StartTerreno}

Builder.load_string(KV)
