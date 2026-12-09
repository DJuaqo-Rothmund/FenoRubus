"""Genera el icono de notificación a partir del logo ORIGINAL de AeonCrop
(sin redibujar): la barra de estado de Android solo usa la forma (canal alfa),
así que se toma la silueta exacta de la marca, en blanco sobre transparente.
Salida: android/res/drawable-*/ic_stat_logo.png
El logo a color se muestra aparte, como icono grande de la notificación."""
import os
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "ui", "aeoncrop.png")
SIZES = {"mdpi": 24, "hdpi": 36, "xhdpi": 48, "xxhdpi": 72, "xxxhdpi": 96}


def mark_alpha():
    im = Image.open(SRC).convert("RGBA")
    a = im.split()[3]
    # solo la marca (sin las letras «AeonCrop» de abajo)
    rows = [any(a.crop((0, y, im.width, y + 1)).getdata()) for y in range(im.height)]
    top = rows.index(True)
    y = top
    while y < im.height and rows[y]:
        y += 1
    a = a.crop((0, 0, im.width, y))
    a = a.crop(a.getbbox())
    s = max(a.size)
    sq = Image.new("L", (s, s))
    sq.paste(a, ((s - a.width) // 2, (s - a.height) // 2))
    return sq


def main():
    m = mark_alpha()
    for dens, px in SIZES.items():
        d = os.path.join(ROOT, "android", "res", "drawable-" + dens)
        os.makedirs(d, exist_ok=True)
        out = Image.new("RGBA", (px, px), (255, 255, 255, 0))
        out.putalpha(m.resize((px, px), Image.LANCZOS))
        out.save(os.path.join(d, "ic_stat_logo.png"), optimize=True)


if __name__ == "__main__":
    main()
