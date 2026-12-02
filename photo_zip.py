"""
photo_zip.py
============
Fotos de una medición (registro de imágenes) en un ZIP, tal cual o con los cuadros marcados
(yema, botón, flor, fruto verde…) dibujados encima, con su nombre y el conteo de la foto.

Las marcas son las de IA+ / «Contar estructuras» (training_labels: x, y, w, h normalizados,
y desde arriba, sobre la foto ya girada según su EXIF). Sin Kivy: sirve en la app y en tests.
"""
from __future__ import annotations

import io
import os
import zipfile

MAX_SIDE = 2400          # las fotos marcadas se achican a esto (las originales van intactas)


def _font(size: int):
    from PIL import ImageFont
    here = os.path.dirname(os.path.abspath(__file__))
    cands = [os.path.join(here, "assets", "fonts", "Roboto-Bold.ttf")]
    try:
        import kivy
        cands.append(os.path.join(os.path.dirname(kivy.__file__), "data", "fonts", "Roboto-Bold.ttf"))
    except Exception:  # noqa: BLE001
        pass
    for p in cands:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                         # Pillow antiguo
        return ImageFont.load_default()


def _rgb(hex_: str) -> tuple[int, int, int]:
    h = hex_.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def draw_boxes(path: str, rec: dict | None, classes: list[tuple[str, str, str]]) -> bytes:
    """JPEG de la foto con sus cuadros (y una franja abajo con el conteo por estado)."""
    from PIL import Image, ImageDraw, ImageOps
    names = {k: n for k, n, _ in classes}
    colors = {k: col for k, _, col in classes}
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
    k = min(1.0, MAX_SIDE / max(im.size))
    if k < 1:
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    W, H = im.size
    boxes = [b for b in (rec or {}).get("boxes") or [] if b.get("c")]
    lw = max(2, round(min(W, H) / 320))
    fs = max(14, round(min(W, H) / 48))
    font = _font(fs)
    over = Image.new("RGBA", im.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(over)
    for b in boxes:
        col = _rgb(colors.get(b["c"], "#FFFFFF"))
        x0, y0 = b["x"] * W, b["y"] * H
        x1, y1 = x0 + b["w"] * W, y0 + b["h"] * H
        od.rectangle([x0, y0, x1, y1], fill=col + (40,))
    im = Image.alpha_composite(im.convert("RGBA"), over).convert("RGB")
    d = ImageDraw.Draw(im)
    for b in boxes:
        col = _rgb(colors.get(b["c"], "#FFFFFF"))
        x0, y0 = b["x"] * W, b["y"] * H
        x1, y1 = x0 + b["w"] * W, y0 + b["h"] * H
        d.rectangle([x0, y0, x1, y1], outline=col, width=lw)
        text = names.get(b["c"], b["c"])
        tw = d.textlength(text, font=font)
        th = fs + 6
        ty = y0 - th if y0 - th >= 0 else y0          # la etiqueta arriba del cuadro (o adentro)
        tx = min(x0, W - tw - 10)
        d.rectangle([tx, ty, tx + tw + 10, ty + th], fill=col)
        d.text((tx + 5, ty + 2), text, fill=(255, 255, 255), font=font)
    if boxes:                                         # franja de abajo: el conteo de la foto
        counts: dict[str, int] = {}
        for b in boxes:
            counts[b["c"]] = counts.get(b["c"], 0) + 1
        order = [k for k, _, _ in classes if k in counts] + [k for k in counts if k not in names]
        line = " · ".join(f"{names.get(k, k)}: {counts[k]}" for k in order)
        bh = fs + 16
        canvas = Image.new("RGB", (W, H + bh), (24, 24, 24))
        canvas.paste(im, (0, 0))
        ImageDraw.Draw(canvas).text((10, H + 7), line, fill=(255, 255, 255), font=font)
        im = canvas
    out = io.BytesIO()
    im.save(out, "JPEG", quality=90)
    return out.getvalue()


def safe_name(text: str) -> str:
    keep = "".join(ch if ch.isalnum() or ch in " ._-," else "-" for ch in text).strip(" .-")
    return " ".join(keep.split()) or "fotos"


def build(photos: list[str], out_path: str, labels_get=None,
          classes: list[tuple[str, str, str]] | None = None, marked: bool = False) -> dict:
    """ZIP con las fotos (rutas en el teléfono). marked: dibuja los cuadros (labels_get(nombre)
    da la marca de la foto). Devuelve {fotos, con_cuadros, faltan}."""
    stats = {"fotos": 0, "con_cuadros": 0, "faltan": 0}
    used: set[str] = set()
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    tmp = out_path + ".part"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:     # los JPEG ya van comprimidos
        for path in photos:
            if not path or not os.path.exists(path):
                stats["faltan"] += 1
                continue
            name = os.path.basename(path)
            stem, ext = os.path.splitext(name)
            arc, i = name, 2
            while arc.lower() in used:
                arc, i = f"{stem} ({i}){ext}", i + 1
            used.add(arc.lower())
            rec = labels_get(name) if (marked and labels_get) else None
            if marked and rec and rec.get("boxes"):
                z.writestr(os.path.splitext(arc)[0] + ".jpg", draw_boxes(path, rec, classes or []))
                stats["con_cuadros"] += 1
            else:
                z.write(path, arc)
            stats["fotos"] += 1
    os.replace(tmp, out_path)
    return stats
