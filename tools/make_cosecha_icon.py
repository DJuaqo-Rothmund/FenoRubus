"""Ícono del Calendario de cosecha (assets/ui/start_cosecha.png): una hoja de calendario con
los días de las pasadas marcados en colores y un ticket de «pasó».

    python tools/make_cosecha_icon.py"""
import os
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N = 1024


def main():
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = 120, 170, 904, 900
    d.rounded_rectangle((x0 + 18, y0 + 26, x1 + 18, y1 + 26), 90, fill=(31, 59, 45, 70))      # sombra
    d.rounded_rectangle((x0, y0, x1, y1), 90, fill=(255, 253, 247, 255), outline=(31, 59, 45, 255), width=22)
    d.rounded_rectangle((x0, y0, x1, y0 + 190), 90, fill=(171, 29, 89, 255))
    d.rectangle((x0, y0 + 110, x1, y0 + 190), fill=(171, 29, 89, 255))
    d.line((x0, y0 + 190, x1, y0 + 190), fill=(31, 59, 45, 255), width=22)
    for cx in (330, 694):                                     # argollas
        d.rounded_rectangle((cx - 34, y0 - 80, cx + 34, y0 + 70), 34, fill=(31, 59, 45, 255))
    cols = [(192, 57, 43), (46, 134, 193), (39, 174, 96), (214, 137, 16)]
    gx, gy, cw, ch = x0 + 70, y0 + 250, 128, 118
    marks = {(0, 1): 0, (2, 1): 0, (1, 2): 1, (3, 2): 1, (4, 0): 2, (1, 3): 3, (4, 3): 2}
    soft = {(3, 1): 0, (4, 1): 0, (0, 3): 1}
    for r in range(4):
        for k in range(5):
            cx, cy = gx + k * cw + cw / 2, gy + r * ch + ch / 2
            if (k, r) in soft:
                col = cols[soft[(k, r)]]
                d.rounded_rectangle((cx - 54, cy - 46, cx + 54, cy + 46), 22, fill=(*col, 80))
            if (k, r) in marks:
                col = cols[marks[(k, r)]]
                d.ellipse((cx - 38, cy - 38, cx + 38, cy + 38), fill=(*col, 255))
            else:
                d.ellipse((cx - 12, cy - 12, cx + 12, cy + 12), fill=(31, 59, 45, 90))
    # «pasó»: un círculo verde con un visto, abajo a la derecha
    cx, cy, r = 800, 800, 150
    d.ellipse((cx - r - 16, cy - r - 16, cx + r + 16, cy + r + 16), fill=(255, 253, 247, 255))
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(46, 125, 91, 255))
    d.line([(cx - 72, cy + 4), (cx - 20, cy + 58), (cx + 80, cy - 56)], fill=(255, 255, 255, 255), width=40, joint="curve")
    im = im.resize((512, 512), Image.LANCZOS)
    im.save(os.path.join(ROOT, "assets", "ui", "start_cosecha.png"), optimize=True)
    im.save(os.path.join(ROOT, "web", "cosecha.png"), optimize=True)


if __name__ == "__main__":
    main()
