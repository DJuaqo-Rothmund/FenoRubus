"""Fotos de una medición en un ZIP, con o sin los cuadros marcados."""
import zipfile

from PIL import Image

import photo_zip

CLASSES = [("flor", "Flor", "#F9A825"), ("fruto_verde", "Fruto verde", "#2E7D32")]


def _photo(path, size=(800, 600)):
    Image.new("RGB", size, (90, 140, 90)).save(path, "JPEG")
    return str(path)


def test_zip_with_and_without_boxes(tmp_path):
    a = _photo(tmp_path / "T1 flores.jpg")
    b = _photo(tmp_path / "T2 nada.jpg")
    marks = {"T1 flores.jpg": {"boxes": [{"c": "flor", "x": .1, "y": .1, "w": .2, "h": .2},
                                         {"c": "fruto_verde", "x": .5, "y": .5, "w": .1, "h": .1}]}}
    plain = photo_zip.build([a, b, str(tmp_path / "falta.jpg")], str(tmp_path / "s.zip"), marks.get, CLASSES)
    assert plain == {"fotos": 2, "con_cuadros": 0, "faltan": 1}
    with zipfile.ZipFile(tmp_path / "s.zip") as z:
        assert sorted(z.namelist()) == ["T1 flores.jpg", "T2 nada.jpg"]
        assert z.read("T1 flores.jpg") == open(a, "rb").read()          # la original, intacta
    res = photo_zip.build([a, b], str(tmp_path / "c.zip"), marks.get, CLASSES, marked=True)
    assert res == {"fotos": 2, "con_cuadros": 1, "faltan": 0}
    with zipfile.ZipFile(tmp_path / "c.zip") as z:
        z.extract("T1 flores.jpg", tmp_path / "x")
        assert z.read("T2 nada.jpg") == open(b, "rb").read()            # sin marcas: tal cual
    im = Image.open(tmp_path / "x" / "T1 flores.jpg")
    assert im.size == (800, 600 + max(14, round(600 / 48)) + 16)        # franja con el conteo
    r, g, bl = im.getpixel((80, 120))                                   # borde del cuadro de la flor
    assert r > 200 and g > 140 and bl < 100


def test_safe_name():
    assert photo_zip.safe_name("NV Conteo: flores/frutos  Semana 49, año 2026") == \
        "NV Conteo- flores-frutos Semana 49, año 2026"
