"""Ícono de Registros rápidos (assets/ui/start_quick.png), en el estilo plano del Calendario de
cosecha. Tres propuestas:

  a: el plano del ensayo (hileras con parcelas de colores), una parcela tocada (ondas) y un rayo.
  b: el plano con una burbuja de dato («12,5») sobre una parcela y un visto.
  c: un portapapeles con el plano y un rayo.

    python tools/make_quick_icon.py a [salida.png]"""
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N = 1024
INK = (31, 59, 45, 255)
PAPER = (255, 253, 247, 255)
BERRY = (171, 29, 89, 255)
GREEN = (46, 125, 91, 255)
COLS = [(192, 57, 43), (46, 134, 193), (39, 174, 96), (214, 137, 16)]


def plan(d, x0, y0, x1, y1, hit=None, outline=True):
    """Hoja con 3 hileras de parcelas de colores (la «hit» resaltada llena)."""
    d.rounded_rectangle((x0 + 18, y0 + 26, x1 + 18, y1 + 26), 80, fill=(31, 59, 45, 70))
    d.rounded_rectangle((x0, y0, x1, y1), 80, fill=PAPER, outline=INK if outline else None, width=22)
    cols = [[0, 1, 3, 2], [2, 0, 1, 3], [1, 3, 2, 0]]
    w = (x1 - x0 - 140) / 3
    h = (y1 - y0 - 150) / 4
    for i, colset in enumerate(cols):
        cx0 = x0 + 70 + i * w
        d.rounded_rectangle((cx0 + w * .38, y0 + 60, cx0 + w * .62, y1 - 60), 12, fill=(31, 59, 45, 30))  # la hilera
        for j, k in enumerate(colset):
            a, b = y0 + 75 + j * h, y0 + 75 + (j + 1) * h - 18
            col = COLS[k]
            full = (i, j) == hit
            d.rounded_rectangle((cx0 + 14, a, cx0 + w - 14, b), 22, fill=(*col, 255 if full else 70),
                                outline=(*col, 255), width=10)
    return w, h


def bolt(d, cx, cy, r, ring=BERRY):
    d.ellipse((cx - r - 16, cy - r - 16, cx + r + 16, cy + r + 16), fill=PAPER)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=ring)
    s = r / 150
    pts = [(-20, -105), (60, -105), (20, -20), (75, -20), (-35, 115), (0, 15), (-55, 15)]
    d.polygon([(cx + x * s, cy + y * s) for x, y in pts], fill=(255, 255, 255, 255))


def taps(d, cx, cy):
    for r, a in ((150, 70), (105, 120)):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(*INK[:3], a), width=14)
    d.ellipse((cx - 46, cy - 46, cx + 46, cy + 46), fill=INK)
    d.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), fill=PAPER)


def option_a():
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = 110, 120, 830, 900
    w, h = plan(d, x0, y0, x1, y1, hit=(1, 1))
    cx, cy = x0 + 70 + 1.5 * w, y0 + 75 + 1.5 * h - 9
    taps(d, cx, cy)
    bolt(d, 790, 790, 150)
    return im


def option_b():
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = 110, 230, 830, 920
    w, h = plan(d, x0, y0, x1, y1, hit=(0, 0))
    # burbuja con el dato sobre la parcela tocada
    bx0, by0, bx1, by1 = 90, 50, 560, 290
    d.rounded_rectangle((bx0 + 14, by0 + 18, bx1 + 14, by1 + 18), 70, fill=(31, 59, 45, 70))
    d.rounded_rectangle((bx0, by0, bx1, by1), 70, fill=BERRY)
    tx = x0 + 70 + .5 * w
    d.polygon([(tx - 50, by1 - 4), (tx + 50, by1 - 4), (tx, by1 + 80)], fill=BERRY)
    font = None
    for path in (os.path.join(ROOT, "assets", "fonts", "Roboto-Bold.ttf"), "Roboto-Bold.ttf", "DejaVuSans-Bold.ttf"):
        try:
            font = ImageFont.truetype(path, 150)
            break
        except OSError:
            try:                                   # la de Kivy
                import kivy
                font = ImageFont.truetype(os.path.join(os.path.dirname(kivy.__file__), "data", "fonts", "Roboto-Bold.ttf"), 150)
                break
            except (OSError, ImportError):
                continue
    font = font or ImageFont.load_default()
    d.text(((bx0 + bx1) / 2, (by0 + by1) / 2 + 6), "12,5", font=font, fill=(255, 255, 255, 255), anchor="mm")
    cx, cy, r = 800, 800, 150
    d.ellipse((cx - r - 16, cy - r - 16, cx + r + 16, cy + r + 16), fill=PAPER)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GREEN)
    d.line([(cx - 72, cy + 4), (cx - 20, cy + 58), (cx + 80, cy - 56)], fill=(255, 255, 255, 255), width=40, joint="curve")
    return im


def option_c():
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = 140, 150, 820, 920
    d.rounded_rectangle((x0 + 18, y0 + 26, x1 + 18, y1 + 26), 80, fill=(31, 59, 45, 70))
    d.rounded_rectangle((x0, y0, x1, y1), 80, fill=(166, 124, 82, 255), outline=INK, width=22)      # tabla
    plan(d, x0 + 60, y0 + 120, x1 - 60, y1 - 60, hit=(2, 2), outline=False)
    d.rounded_rectangle(((x0 + x1) / 2 - 150, y0 - 60, (x0 + x1) / 2 + 150, y0 + 90), 40, fill=INK)   # pinza
    d.ellipse(((x0 + x1) / 2 - 36, y0 - 30, (x0 + x1) / 2 + 36, y0 + 42), fill=PAPER)
    bolt(d, 800, 800, 150)
    return im


def main():
    opt = sys.argv[1] if len(sys.argv) > 1 else "a"
    im = {"a": option_a, "b": option_b, "c": option_c}[opt]()
    im = im.resize((512, 512), Image.LANCZOS)
    # el ícono en uso (assets/ui/start_quick.png) es la versión ilustrada de la opción c: no se pisa
    out = sys.argv[2] if len(sys.argv) > 2 else f"propuesta_{opt}.png"
    im.save(out, optimize=True)


if __name__ == "__main__":
    main()
