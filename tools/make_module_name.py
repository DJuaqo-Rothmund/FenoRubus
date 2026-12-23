"""Nombre del módulo «Fenología y mediciones» (el mismo para todos los cultivos), con su letra y relieve:
 assets/crops/<cultivo>/module_name.png."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_crop_splash import NAME_COLORS, ROOT, name_image  # noqa: E402

TEXT = "Fenología y mediciones"

if __name__ == "__main__":
    for crop, top in NAME_COLORS.items():
        im = name_image(TEXT, top, w=2700)
        im.save(os.path.join(ROOT, "assets", "crops", crop, "module_name.png"), optimize=True)
        print(crop, im.size)
