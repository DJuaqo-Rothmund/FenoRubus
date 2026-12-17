"""Avatares: cambian los íconos que tienen y los colores; «Clásico» deja todo como antes."""
import os

import pytest

pytest.importorskip("kivy")   # ui.theme usa Kivy (las pruebas de CI no lo instalan)


def test_avatar_icons_and_restore():
    from ui import theme
    base_id, base_berry = theme.START_ID, theme.BERRY
    theme.configure("frambuesa", "pastel", None, "aeon")
    try:
        assert theme.START_ID.endswith(os.path.join("avatars", "aeon", "01.png"))
        assert theme.nav_icon("preview", True).endswith(os.path.join("aeon", "17.png"))
        assert theme.BERRY == "#C02058"
        # ícono que el avatar no tiene: el de siempre
        assert theme.nav_icon("data", True).endswith("nav_data_active.png")
        assert {"ninguno", "frambuesa", "aeon"} <= set(theme.avatars())
    finally:
        theme.configure(None, None, None, "ninguno")
    assert theme.START_ID == base_id and theme.BERRY == base_berry
