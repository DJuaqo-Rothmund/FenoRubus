"""
tools/make_nv2_design.py
========================
«Nuevas variedades 2» (La Esperanza 2, LE2) como diseño incluido en la app, desde el plano
«Mapeo en metros» (hoyos a 0,35 m · número = plantas contadas · drenaje 2 m · vacíos y chicotes
de 2 hoyos). Los metros del plano (inicio de chicotes y drenajes, largo de cada hilera) fijan los
hoyos; lo que sobra frente a las plantas contadas son hoyos sin planta de la parcela anterior.

    python tools/make_nv2_design.py  ->  assets/disenos/NV2.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import trial_design as T  # noqa: E402

SP = .35
# Por hilera: tramos hasta el chicote, del chicote al drenaje y después del drenaje
# (código, repetición, plantas); ("v",) = vacío de 2 hoyos; ("L", n) = libres.
ROWS = [
    ("Hilera 1", 0, [("ED", 36), ("v",), ("CL", 144), ("v",), ("B11", 46)], [("B11", 98), ("v",), ("B12", 34)],
     [("B12", 110), ("L", 53)], 82.95, 130.90, 189.95),
    ("Hilera 2", 0, [("VR", 185), ("v",), ("CT", 45)], [("CT", 98), ("v",), ("MG", 34)],
     [("MG", 83), ("L", 70)], 83.30, 131.25, 186.80),
    ("Hilera 3", 1, [("B11", 144), ("v",), ("B12", 85)], [("B12", 58), ("v",), ("ED", 34), ("v",), ("CL", 36)],
     [("CL", 106), ("L", 37)], 82.95, 130.55, 182.60),
    ("Hilera 4", 1, [("MG", 132), ("v",), ("VR", 107)], [("VR", 90), ("v",), ("CT", 40)],
     [("CT", 104), ("L", 23)], 86.45, 133.70, 180.15),
]
NAMES = [("ED", "Santa Eduvina"), ("CL", "Santa Clara"), ("B12", "SDNB12"), ("MG", "Majestic"),
         ("CT", "Santa Catalina"), ("B11", "SDNB11"), ("VR", "VR68")]


def segment(items, rep, holes_needed):
    out = [{"t": "plot", "code": x[0], "rep": rep, "holes": x[1], "plants": x[1]} if x[0] not in ("v", "L") else
           ({"t": "gap", "kind": "vacio", "holes": 2} if x[0] == "v" else {"t": "gap", "kind": "libre", "holes": x[1]})
           for x in items]
    have = sum(it["holes"] for it in out)
    extra = round(holes_needed - have)
    assert extra >= 0, (items, holes_needed, have)
    if extra:                                  # hoyos sin planta: en la parcela más larga del tramo
        big = max((it for it in out if it["t"] == "plot"), key=lambda it: it["holes"])
        big["holes"] += extra
    return out


def main():
    d = T.new_design("Nuevas variedades 2", "La Esperanza 2", SP, 0)
    d["uid"] = "e2a7b5c0d102"
    d["term"], d["head"] = "var", ""
    d["reps"] = [{"name": "Rep. I"}, {"name": "Rep. II"}]
    for code, name in NAMES:
        T.add_treatment(d, code, name)
    for name, rep, a, b, c, ch, dr, total in ROWS:
        items = [{"t": "gap", "kind": "vacio", "holes": 2}]
        items += segment(a, rep, ch / SP - 2)
        items.append({"t": "gap", "kind": "chicote", "holes": 2})
        items += segment(b, rep, (dr - ch) / SP - 2)
        items.append({"t": "drain", "m": 2.0, "small": False})
        items += segment(c, rep, (total - dr - 2) / SP)
        d["rows"].append({"name": name, "items": items})
    d = T.normalize(d)
    for (name, *_r, ch, dr, total), row in zip(ROWS, d["rows"]):
        assert abs(T.row_length(row, SP) - total) < .01, (name, T.row_length(row, SP), total)
    d["from"] = "asset:NV2"
    d["updated"] = "2026-12-07T00:00:00.000"
    out = ROOT / "assets" / "disenos" / "NV2.json"
    out.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(out, [T.row_stats(r, SP) for r in d["rows"]], T.mark_positions(d))


if __name__ == "__main__":
    main()
