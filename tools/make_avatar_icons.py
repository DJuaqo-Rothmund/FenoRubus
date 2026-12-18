"""Limpia los íconos hechos en Google Flow (fondo gris de papel) y los deja
transparentes, recortados y cuadrados, para los juegos de íconos por avatar.

Uso:  python tools/make_avatar_icons.py <carpeta_raw> <avatar> [tamaño]
  <carpeta_raw>/NN.png  (01..34) y avatar.png  →  assets/avatars/<avatar>/NN.png

El fondo de Flow es gris de poco color; las figuras tienen color (o contorno
oscuro, o rellenos claros). Se quita todo lo «gris medio» (también dentro de la
figura: en Aeon la cara es hueca) con un borde suave, y luego las motas sueltas.
"""
import os
import sys

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def clean(src, size=256, margin=0.06, lines=False):
    im = Image.open(src).convert("RGB")
    a = np.asarray(im).astype(np.float32)
    mx, mn = a.max(2), a.min(2)
    chroma = mx - mn
    v = mx
    # gris del fondo: se estima en el borde de la imagen
    border = np.concatenate([a[:40].reshape(-1, 3), a[-40:].reshape(-1, 3),
                             a[:, :40].reshape(-1, 3), a[:, -40:].reshape(-1, 3)])
    bg = np.median(border, 0)
    dist = np.sqrt(((a - bg) ** 2).sum(2))
    # cuánto se parece a fondo: poco color y luminosidad cerca de la del fondo
    vb = bg.max()
    score = np.maximum(np.clip((chroma - 22) / 30, 0, 1),
                       np.clip((np.abs(v - vb) - 38) / 35, 0, 1))
    score = np.maximum(score, np.clip((dist - 55) / 40, 0, 1))
    if lines:
        # estilo de líneas (Aeon): entre las líneas queda gris verdoso; solo
        # cuenta lo de color vivo, lo muy oscuro (ojos) y lo blanco (papel)
        score = np.maximum.reduce([np.clip((chroma - 48) / 32, 0, 1),
                                   np.clip((95 - v) / 30, 0, 1),
                                   np.clip((v - 212) / 20, 0, 1) * (chroma < 40)])
    alpha = ndimage.gaussian_filter(score, 0.8)
    solid = alpha > 0.5
    lab, n = ndimage.label(solid)
    if n:
        sizes = ndimage.sum(solid, lab, range(1, n + 1))
        big = sizes.max()
        keep = np.isin(lab, 1 + np.nonzero(sizes >= max(60, big * 0.002))[0])
        keep = ndimage.binary_dilation(keep, iterations=3)
        alpha = alpha * keep
    alpha = np.clip(alpha, 0, 1)
    if lines:
        # Aeon (Crono y Kairo): lo hueco dentro de las líneas va en crema, no transparente
        solid = alpha > 0.45
        inside = ndimage.binary_fill_holes(solid) & ~solid
        inside = ndimage.binary_dilation(inside, iterations=2) & (alpha < 0.95)
        cream = np.array([255, 248, 236], np.float32)
        w = ndimage.gaussian_filter(inside.astype(np.float32), 1.0)[..., None] * (1 - alpha[..., None])
        a = a * (1 - w) + cream * w
        alpha = np.maximum(alpha, w[..., 0] / np.maximum(1 - alpha, 1e-3) * (1 - alpha) + alpha * 0)
        alpha = np.clip(np.maximum(alpha, inside * 1.0), 0, 1)
    # quita el halo gris: el color del borde se acerca al de la figura
    rgba = np.dstack([a, alpha * 255]).astype(np.uint8)
    out = Image.fromarray(rgba, "RGBA")
    ys, xs = np.nonzero(alpha > 0.3)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    w, h = x1 - x0, y1 - y0
    side = int(max(w, h) * (1 + 2 * margin))
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(out.crop((x0, y0, x1 + 1, y1 + 1)), ((side - w) // 2, (side - h) // 2))
    return canvas.resize((size, size), Image.LANCZOS)


def main():
    raw, avatar = sys.argv[1], sys.argv[2]
    size = int(sys.argv[3]) if len(sys.argv) > 3 else 256
    dst = os.path.join(ROOT, "assets", "avatars", avatar)
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(raw)):
        name = f[:-4]
        if not f.endswith(".png") or not (name.isdigit() or name == "avatar"):
            continue
        clean(os.path.join(raw, f), 512 if name == "avatar" else size,
              lines=avatar == "aeon").save(
            os.path.join(dst, f), optimize=True)
        print(avatar, f)


if __name__ == "__main__":
    main()
