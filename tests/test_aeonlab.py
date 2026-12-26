"""AeonLab: cada cultivo de «Modelos 3D» trae su modelo, su imagen y funciona sin internet."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _crops():
    src = (ROOT / "ui" / "aeonlab.py").read_text(encoding="utf-8")
    block = src[src.index("MODELS = ("):src.index("def model_path")]
    return re.findall(r'^    \("(\w+)", "', block, re.M)


def test_every_crop_has_its_model_and_picture():
    crops = _crops()
    assert crops == ["frambuesa", "frutilla"]
    for crop in crops:
        html = (ROOT / "assets" / "lab" / f"{crop}3d.html").read_text(encoding="utf-8")
        assert f'self.CULTIVO="{crop}"' in html
        assert not re.search(r'<(?:script|link)[^>]+(?:src|href)="(?:https?:|\./)', html)   # nada por cargar
        assert (ROOT / "assets" / "crops_fruit" / f"{crop}.png").exists()
