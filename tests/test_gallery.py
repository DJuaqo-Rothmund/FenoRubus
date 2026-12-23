"""La galería de diseños: cada modelo y color existe y tiene sus capturas."""
import ast
import os
import re

ROOT = os.path.join(os.path.dirname(__file__), "..")


def _dict(path, name):
    tree = ast.parse(open(os.path.join(ROOT, path), encoding="utf-8").read())
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == name)
    return ast.literal_eval(node.value)


def test_models_have_previews():
    src = open(os.path.join(ROOT, "ui", "gallery.py"), encoding="utf-8").read()
    models = _dict("ui/gallery.py", "MODELS")
    layouts, styles = _dict("ui/theme.py", "LAYOUTS"), _dict("ui/theme.py", "STYLES")
    assert len(models) == 5 and re.search("Usar ", src)
    for key, (_d, caps, cols) in models.items():
        assert key in layouts and len(caps) == 3 and len(cols) == 3
        for st, _n, cc in cols:
            assert st in styles and len(cc) == 3
            for n in (1, 2, 3):
                assert os.path.getsize(os.path.join(ROOT, "assets", "previews", f"{key}_{st}_{n}.jpg")) > 5000
