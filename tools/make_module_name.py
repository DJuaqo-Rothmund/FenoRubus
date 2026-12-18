"""Nombre del módulo «Fenología y mediciones» (reemplaza a PhenoRubus/PhenoBlue/PhenoCran en
pantalla), con la misma letra y relieve: assets/crops/<cultivo>/module_name.png."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_crop_splash import NAME_COLORS, ROOT, name_image  # noqa: E402

TEXT = "Fenología y mediciones"

if __name__ == "__main__":
    for crop, (top, _old) in NAME_COLORS.items():
        im = name_image(TEXT, top, w=2700)
        im.save(os.path.join(ROOT, "assets", "crops", crop, "module_name.png"), optimize=True)
        print(crop, im.size)
