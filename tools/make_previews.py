"""Convierte capturas de la app en las imágenes de la galería de diseños (ui/gallery.py).

Uso: python tools/make_previews.py <carpeta>
La carpeta trae las capturas como pv_<diseño>_<color>_<n>_*.png (n: 1 a 3, ver MODELS)."""
import glob
import os
import re
import sys

from PIL import Image

OUT = os.path.join(os.path.dirname(__file__), "..", "assets", "previews")
os.makedirs(OUT, exist_ok=True)
for f in sorted(glob.glob(os.path.join(sys.argv[1], "pv_*.png"))):
    m = re.match(r"pv_([a-z]+)_([a-z]+)_(\d)_", os.path.basename(f))
    if m:
        im = Image.open(f).convert("RGB")
        im.resize((420, round(im.height * 420 / im.width)), Image.LANCZOS).save(
            os.path.join(OUT, "%s_%s_%s.jpg" % m.groups()), quality=82, optimize=True, progressive=False)
