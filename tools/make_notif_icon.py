"""Genera el icono de notificación (blanco sobre transparente) a partir del
logo a líneas de la app: solo el fruto con el reloj, trazo engrosado para que
se lea a 24 dp. Salida: android/res/drawable-*/ic_stat_logo.png"""
import os
import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "ui", "logo_line.png")
SIZES = {"mdpi": 24, "hdpi": 36, "xhdpi": 48, "xxhdpi": 72, "xxxhdpi": 96}


def components(binary):
    """Etiqueta componentes 8-conexos (sin scipy)."""
    h, w = binary.shape
    lab = np.zeros((h, w), np.int32)
    n = 0
    sizes = {}
    for y0, x0 in zip(*np.nonzero(binary)):
        if lab[y0, x0]:
            continue
        n += 1
        stack = [(y0, x0)]
        lab[y0, x0] = n
        cnt = 0
        while stack:
            y, x = stack.pop()
            cnt += 1
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < h and 0 <= xx < w and binary[yy, xx] and not lab[yy, xx]:
                        lab[yy, xx] = n
                        stack.append((yy, xx))
        sizes[n] = cnt
    return lab, sizes


def mask():
    a = np.array(Image.open(SRC).convert("RGBA"))[..., 3]
    w = a.shape[0]
    yy, xx = np.mgrid[0:w, 0:w]
    a = a * (np.hypot(xx - w / 2, yy - w / 2) < w * 0.40)
    lab, sizes = components(a > 40)
    big = max(sizes.values())
    keep = np.isin(lab, [k for k, v in sizes.items() if v > big * 0.02])
    m = Image.fromarray((a * keep).astype("uint8"))
    m = m.crop(m.getbbox())
    s = int(max(m.size) * 1.06)
    sq = Image.new("L", (s, s))
    sq.paste(m, ((s - m.size[0]) // 2, (s - m.size[1]) // 2))
    return sq


def render(m, px):
    big = m.resize((px * 8, px * 8), Image.LANCZOS)
    # engrosa el trazo: ~0,7 dp de línea en el tamaño final
    k = max(3, (px * 8 // 48) | 1)
    big = big.filter(ImageFilter.MaxFilter(k))
    small = big.resize((px, px), Image.LANCZOS)
    out = Image.new("RGBA", (px, px), (255, 255, 255, 0))
    out.putalpha(small)
    return out


def main():
    m = mask()
    for dens, px in SIZES.items():
        d = os.path.join(ROOT, "android", "res", "drawable-" + dens)
        os.makedirs(d, exist_ok=True)
        render(m, px).save(os.path.join(d, "ic_stat_logo.png"), optimize=True)


if __name__ == "__main__":
    main()
