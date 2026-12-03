"""Ícono del módulo «Diseño de ensayos»: tres camellones con parcelas de color y un drenaje.
    python tools/make_design_icon.py  ->  assets/ui/start_diseno.png"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
N = 2048


def main():
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    sh = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([150, 210, N - 150, N - 90], fill=(30, 50, 40, 70))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(40)))
    g = ImageDraw.Draw(im)
    g.ellipse([140, 140, N - 140, N - 140], fill="#EAF3E4", outline="#1F3B2D", width=34)
    # regla
    for i in range(7):
        y = 560 + i * 150
        g.line([(320, y), (320 + (70 if i % 2 == 0 else 40), y)], fill="#7D8272", width=22)
    lanes = [(480, [("#2E9E7A", 330), ("#C0563B", 360), ("#5B5FC7", 250)]),
             (820, [("#D08A2E", 270), ("#2E9E7A", 420), ("#C0457A", 250)]),
             (1160, [("#5B5FC7", 380), ("#D08A2E", 300), ("#2E9E7A", 230)])]
    top = 470
    for x, parts in lanes:
        g.rounded_rectangle([x - 20, top - 30, x + 260, top + 1000], radius=70, fill="#E3D3B4", outline="#1F3B2D",
                            width=22)
        y = top + 10
        for col, h in parts:
            g.rounded_rectangle([x + 18, y, x + 222, y + h - 26], radius=46, fill=col, outline="#1F3B2D", width=18)
            g.rounded_rectangle([x + 50, y + 34, x + 92, y + h - 64], radius=20, fill=(255, 255, 255, 110))
            y += h
    # drenaje que cruza
    yd = top + 600
    g.rounded_rectangle([420, yd - 30, 1480, yd + 30], radius=30, fill="#8EC5F0", outline="#1F3B2D", width=16)
    for i in range(14):
        x0 = 460 + i * 72
        g.arc([x0, yd - 18, x0 + 72, yd + 18], 200 if i % 2 else 20, 340 if i % 2 else 160, fill="white", width=10)
    # lápiz
    g.polygon([(1450, 1560), (1700, 1310), (1790, 1400), (1540, 1650)], fill="#F2C14E", outline="#1F3B2D")
    g.line([(1450, 1560), (1700, 1310), (1790, 1400), (1540, 1650), (1450, 1560)], fill="#1F3B2D", width=22, joint="curve")
    g.polygon([(1450, 1560), (1540, 1650), (1410, 1690)], fill="#F6E3C0", outline="#1F3B2D")
    g.line([(1450, 1560), (1410, 1690), (1540, 1650)], fill="#1F3B2D", width=20, joint="curve")
    g.polygon([(1700, 1310), (1790, 1400), (1830, 1360), (1740, 1270)], fill="#C0457A", outline="#1F3B2D")
    out = ROOT / "assets" / "ui" / "start_diseno.png"
    im.resize((512, 512), Image.LANCZOS).save(out, optimize=True)
    print(out)


if __name__ == "__main__":
    main()
