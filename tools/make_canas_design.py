"""
tools/make_canas_design.py
==========================
«Cañas por metro lineal» como diseño incluido en la app, desde la planilla de distribución
(tratamiento y repetición en cada espacio entre polines, T1R8 = tratamiento 1, repetición 8) y la
de plantas contadas en cada espacio. Hileras 669 a 672, 19 polines cada una, el polín 1 junto a
la cabecera. Cada espacio mide 1 polín (13 hoyos) y la parcela lleva sus plantas contadas; los
espacios sin tratamiento quedan como «Borde» (plantas fuera del estudio). Los polines 7 y 14
son drenajes de 9 m (1 polín); por eso los hoyos van a ~0,7 m (13 plantas en 9 m).

    T1 (verde)   más de 10 cañas por metro lineal
    T2 (azul)    entre 8 y 10 cañas por metro lineal
    T3 (naranja) menos de 8 cañas por metro lineal

    python tools/make_canas_design.py  ->  assets/disenos/CANAS.json
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import trial_design as T  # noqa: E402

# Por hilera: plantas de cada espacio entre polines (1..19) y los que tienen tratamiento.
ROWS = {
    "Hilera 669": ([3, 13, 13, 13, 13, 14, 10, 13, 13, 13, 13, 13, 13, 12, 13, 13, 13, 14, 12],
                   {2: "T2R4", 3: "T1R8", 5: "T1R2", 6: "T2R9", 8: "T1R11", 9: "T1R5", 11: "T3R3", 12: "T2R1"}),
    "Hilera 670": ([3, 14, 13, 12, 13, 14, 10, 13, 13, 13, 13, 13, 14, 9, 14, 13, 13, 13, 13],
                   {2: "T2R11", 10: "T2R6", 12: "T3R10", 13: "T3R5", 15: "T3R7", 16: "T3R2", 19: "T3R11"}),
    "Hilera 671": ([3, 14, 12, 13, 13, 13, 11, 13, 13, 14, 13, 13, 13, 10, 14, 13, 13, 13, 13],
                   {3: "T2R3", 5: "T1R9", 6: "T1R1", 10: "T3R4", 12: "T3R8", 15: "T1R7", 16: "T2R8",
                    18: "T3R1", 19: "T3R9"}),
    "Hilera 672": ([3, 13, 14, 13, 13, 14, 11, 14, 14, 13, 13, 13, 14, 10, 14, 13, 13, 13, 13],
                   {5: "T2R2", 6: "T1R4", 8: "T2R10", 9: "T1R10", 10: "T1R6", 11: "T2R7", 15: "T2R5",
                    17: "T1R3", 19: "T3R6"}),
}
TREATMENTS = [("T1", "Más de 10 cañas/m lineal", "#3F9B3A"),
              ("T2", "Entre 8 y 10 cañas/m lineal", "#2E86C1"),
              ("T3", "Menos de 8 cañas/m lineal", "#E07B2A")]
REPS = 11
PER = 13                     # plantas por polín (largo de cada espacio)
DRAINS, DRAIN_M = (7, 14), 9.0   # los polines 7 y 14 son drenajes de 9 m
SP = 0.7                     # 1 polín = 9 m con 13 plantas: hoyos a ~0,7 m


def build() -> dict:
    rows = []
    for name, (plants, plots) in ROWS.items():
        assert len(plants) == 19, name
        items = []
        for i, n in enumerate(plants, start=1):
            code = plots.get(i)
            if i in DRAINS:                                  # drenaje: 9 m (1 polín), sin plantas
                assert not code, (name, i)
                items.append({"t": "drain", "m": DRAIN_M, "small": False})
            elif code:
                t, r = re.fullmatch(r"(T\d)R(\d+)", code).groups()
                # cada espacio mide 1 polín (las marcas de polín calzan); las plantas, las contadas
                items.append({"t": "plot", "code": t, "rep": int(r) - 1, "holes": PER, "plants": n})
            elif items and items[-1]["t"] == "gap" and items[-1]["kind"] == "borde":
                items[-1]["holes"] += PER                    # bordes seguidos: un solo tramo
            else:
                items.append({"t": "gap", "kind": "borde", "holes": PER})
        rows.append({"name": name, "items": items})
    d = T.normalize({
        "uid": "c4a9e1b7f203", "name": "Cañas por metro lineal", "place": "", "spacing": SP,
        "term": "trat", "unit": "polines", "per_polin": 13, "color_by": "trat",
        "treatments": [{"code": c, "name": n, "color": col} for c, n, col in TREATMENTS],
        "reps": [{"name": f"Rep. {i + 1}"} for i in range(REPS)],
        "notes": "Tratamientos según cañas por metro lineal (T1 > 10 · T2 8 a 10 · T3 < 8). "
                 "Cada tramo es un espacio entre polines con sus plantas contadas; el polín 1 está en la cabecera. "
                 "Los polines 7 y 14 son drenajes de 9 m.",
        "rows": rows,
    })
    d["updated"] = "2026-12-09T09:30:00.000"
    return d


if __name__ == "__main__":
    d = build()
    out = ROOT / "assets" / "disenos" / "CANAS.json"
    out.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tot = T.totals(d)
    print(out, {k: v["plants"] for k, v in tot.items()},
          sum(1 for r in d["rows"] for it in r["items"] if it["t"] == "plot"), "parcelas")
