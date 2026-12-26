"""La galería de diseños: cada modelo y color existe y tiene sus capturas."""
import ast
import os
import re

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")


def _dict(path, name):
    tree = ast.parse(open(os.path.join(ROOT, path), encoding="utf-8").read())
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == name)
    return ast.literal_eval(node.value)


def test_models_have_previews():
    src = open(os.path.join(ROOT, "ui", "gallery.py"), encoding="utf-8").read()
    models = _dict("ui/gallery.py", "MODELS")
    layouts, styles = _dict("ui/theme.py", "LAYOUTS"), _dict("ui/theme.py", "STYLES")
    assert set(models) == set(layouts) and re.search("Usar ", src)
    for key, (_d, caps, cols) in models.items():
        assert key in layouts and len(caps) == 3 and len(cols) == 3
        for st, _n, cc in cols:
            assert st in styles and len(cc) == 3
            for n in (1, 2, 3):
                assert os.path.getsize(os.path.join(ROOT, "assets", "previews", f"{key}_{st}_{n}.jpg")) > 5000


def test_dark_styles_are_readable():
    pytest.importorskip("kivy")          # ui.theme usa Kivy (las pruebas de CI no lo instalan)
    from ui import theme
    was = theme.style
    try:
        for st in theme.DARK_STYLES:
            theme.configure(None, st)
            for col in ("#1F3B2D", "#1E4A3A", "#A8184A", "#C62828", "#6E7E75", theme.INK, theme.MUTED):
                assert theme.contrast(theme.readable(col)[:7], theme.panel()) >= 4.5, (st, col)
            for col in ("#1F3B2D", "#A8184A"):
                assert theme.contrast(theme.on(theme.fill(col)), theme.fill(col)) >= 3, (st, col)
        theme.configure(None, "pastel")
        assert theme.readable("#1F3B2D") == "#1F3B2D" and theme.panel() == "#FFFFFF"
        assert theme.fit_markup("[color=#A8184A]x[/color]") == "[color=#A8184A]x[/color]"
    finally:
        theme.configure(None, was)
