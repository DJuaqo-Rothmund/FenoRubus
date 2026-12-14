"""
design_trial.py
===============
Convertir un Diseño de ensayo en un ensayo de la app (I+D) para el muestreo semanal.

Del diseño se toman SOLO las parcelas de tratamiento (o variedad): los bordes, vacíos, libres,
hoyos sin planta, chicotes y drenajes no son del ensayo y se omiten. Se reconocen:

* los tratamientos (T1, T2… si el código ya es así; si no, en el orden del diseño, con su
  código y nombre como significado: «ED · Santa Eduvina»),
* las repeticiones usadas,
* el detalle de cada parcela: en qué hileras está, entre qué metros desde la cabecera y
  cuántas plantas tiene.

Diseño de tratamientos → ensayo «Tratamientos × repeticiones» (parcelas T1R1…); diseño de
variedades → ensayo de variedades (una unidad por variedad, o por variedad y repetición).
Puro Python (sin Kivy).
"""
from __future__ import annotations

import re

import trial_design as T

CODE_RE = re.compile(r"^T(\d+)$", re.I)


def suggest_code(name: str, taken) -> str:
    """Código corto libre (2 a 4 letras o números): iniciales del nombre."""
    words = [w for w in re.split(r"[^0-9A-Za-zÁÉÍÓÚÑáéíóúñ]+", name or "") if w]
    base = "".join(w[0] for w in words[:3]).upper() or "EN"
    base = re.sub(r"[^0-9A-Z]", "", base.translate(str.maketrans("ÁÉÍÓÚÑ", "AEIOUN"))) or "EN"
    if len(base) < 2:
        base = (re.sub(r"[^0-9A-Z]", "", (name or "EN").upper().translate(str.maketrans("ÁÉÍÓÚÑ", "AEIOUN"))) + "XX")[:2]
    taken = {str(t).upper() for t in taken}
    if base[:4] not in taken:
        return base[:4]
    for i in range(2, 100):
        c = f"{base[:3]}{i}"[:4] if len(f"{base[:3]}{i}") <= 4 else f"{base[:2]}{i}"[:4]
        if c not in taken:
            return c
    return base[:2] + "9"


def plan(d: dict) -> dict:
    """Lo que tendrá el ensayo: tipo, tratamientos, repeticiones y parcelas con su detalle."""
    d = T.normalize(d)
    sp = d["spacing"]
    parcels: dict = {}
    for row in d["rows"]:
        pos = T.positions(row, sp)
        for g in T.groups(row):
            a, b = pos[g["parts"][0]][0], pos[g["parts"][-1]][1]
            plants = sum(row["items"][i]["plants"] for i in g["parts"])
            eq_r, se_r = T.row_where(d, row)
            p = parcels.setdefault((g["code"], g["rep"]), {"code": g["code"], "rep_i": g["rep"], "plants": 0, "where": [],
                                                          "sector": se_r, "irrigation": eq_r})
            p["plants"] += plants
            p["where"].append({"row": row["name"], "a": round(a, 2), "b": round(b, 2), "plants": plants})
    for b in d.get("blocks") or []:                     # diseño por sectores: el sector completo
        eq, se = T.sector_where(b["sid"])
        p = parcels.setdefault((b["code"], b["rep"]), {"code": b["code"], "rep_i": b["rep"], "plants": 0, "where": [],
                                                      "sector": str(se or ""), "irrigation": str(eq or "")})
        p["plants"] += b["plants"]
        p["where"].append({"sector_name": b["name"], "ha": b["ha"], "plants": b["plants"]})
    order = [t["code"] for t in d["treatments"] if any(k[0] == t["code"] for k in parcels)]
    order += sorted({k[0] for k in parcels} - set(order))
    names = {t["code"]: t.get("name", "") for t in d["treatments"]}
    reps_used = sorted({k[1] for k in parcels})
    rep_no = {ri: n for n, ri in enumerate(reps_used, start=1)}           # repeticiones 1…n seguidas
    rep_names = [d["reps"][ri]["name"] if ri < len(d["reps"]) else f"Rep. {ri + 1}" for ri in reps_used]
    m = [CODE_RE.match(c) for c in order]
    nums_ok = all(m) and len({int(x.group(1)) for x in m}) == len(order)
    if nums_ok:
        nums = sorted(int(x.group(1)) for x in m)
        first = nums[0]
        nums_ok = first in (0, 1) and nums == list(range(first, first + len(nums)))
    if nums_ok:
        num = {c: int(CODE_RE.match(c).group(1)) for c in order}
        t0 = min(num.values()) == 0
    else:
        num = {c: i for i, c in enumerate(order, start=1)}
        t0 = False
    trats = [{"num": num[c], "code": c, "name": names.get(c, ""),
              "label": (names.get(c, "") if nums_ok else " · ".join(x for x in (c, names.get(c, "")) if x))}
             for c in order]
    out_parcels = []
    for (code, ri), p in sorted(parcels.items(), key=lambda kv: (num[kv[0][0]], rep_no[kv[0][1]])):
        out_parcels.append({"code": code, "t": num[code], "r": rep_no[ri], "rep_name": rep_names[rep_no[ri] - 1],
                            "plants": p["plants"], "where": p["where"], "detail": detail(p["where"], p["plants"]),
                            "sector": p["sector"], "irrigation": p["irrigation"]})
    eq, se = T.where(d)
    return {"kind": "variedades" if d["term"] == "var" else "tratamientos", "name": d["name"],
            "treatments": trats, "n_t": len(order), "n_r": len(reps_used), "t0": t0,
            "rep_names": rep_names, "parcels": out_parcels, "sector": se, "irrigation": eq,
            "total_plants": sum(p["plants"] for p in out_parcels)}


def detail(where: list[dict], plants: int) -> str:
    """«Hilera 669: 63,6–72,7 m · 13 plantas» (una línea por tramo) y el total."""
    parts = [(f"{w['sector_name']} completo ({str(round(w['ha'], 2)).replace('.', ',')} ha, ~{w['plants']} plantas)"
              if "sector_name" in w else
              f"{w['row']}: {T.fmt_m(w['a'])}–{T.fmt_m(w['b'])} m desde la cabecera ({w['plants']} plantas)") for w in where]
    return " · ".join(parts) + (f" · total {plants} plantas" if len(where) > 1 else "")


def summary(p: dict) -> str:
    unit = "variedades" if p["kind"] == "variedades" else "tratamientos"
    return (f"{p['n_t']} {unit} × {p['n_r']} repetici{'ón' if p['n_r'] == 1 else 'ones'} = {len(p['parcels'])} parcelas · "
            f"{p['total_plants']} plantas del ensayo (sin bordes, vacíos ni drenajes)")


def apply(db, p: dict) -> dict:
    """Crea (o pone al día) las parcelas del ensayo en su base. Devuelve lo hecho."""
    made = 0
    if p["kind"] == "tratamientos":
        res = db.setup_trial(p["n_t"], max(1, p["n_r"]), t0=p["t0"])
        for t in p["treatments"]:
            db.update_treatment(t["num"], name=t["label"])
        want = {(x["t"], x["r"]): x for x in p["parcels"]}
        for v in db.query("SELECT * FROM varieties WHERE treatment >= 0 AND pheno_unit=0"):
            x = want.get((v["treatment"], v["rep"]))
            if x is None:                       # combinación que el diseño no tiene: se archiva
                if v["active"]:
                    db.update_variety(v["id"], active=0)
                continue
            se, eq = x.get("sector", p["sector"]), x.get("irrigation", p["irrigation"])
            db.update_variety(v["id"], notes=x["detail"], active=1,
                              **({"sector": se} if se is not None else {}),
                              **({"irrigation": eq} if eq is not None else {}))
            made += 1
        return {"parcels": made, **res}
    # variedades: una unidad por variedad (y repetición, si hay más de una)
    for x in p["parcels"]:
        t = next(t for t in p["treatments"] if t["code"] == x["code"])
        base = t["name"] or t["code"]
        name = f"{base} · {x['rep_name']}" if p["n_r"] > 1 else base
        code = f"{t['code']}R{x['r']}" if p["n_r"] > 1 else t["code"]
        cur = db.query_one("SELECT * FROM varieties WHERE name=?", (name,))
        if cur is None:
            vid = db.add_variety(name, code=code, notes=x["detail"], sort_order=x["t"] * 100 + x["r"],
                                 sector=x.get("sector", p["sector"]), irrigation=x.get("irrigation", p["irrigation"]))
        else:
            vid = cur["id"]
            db.update_variety(vid, notes=x["detail"], active=1)
        made += 1
    return {"parcels": made}


# ------------------------------------------------------------------ vista «Plano» del muestreo
def _norm(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return " ".join("".join(ch if ch.isalnum() else " " for ch in s).split())


def find_design(designs: list[dict], ws_code: str, ws_name: str) -> dict | None:
    """El diseño de un ensayo: el que se convirtió en él (d["ws"]) o, si no, el de igual nombre."""
    code = (ws_code or "").upper()
    for d in designs:
        if code and (d.get("ws") or "").upper() == code:
            return d
    n = _norm(ws_name)
    for d in designs:
        if n and _norm(d.get("name", "")) == n:
            return d
    for d in designs:                    # hecho desde el ensayo de Plantas de igual código
        src = str(d.get("from") or "")
        if code and (src.upper() == f"ASSET:{code}" or src.upper().endswith(f"/{code}.JSON")):
            return d
    return None


def name_key(s: str) -> str:
    """Clave para enlazar por nombre en toda la app: sin acentos, mayúsculas ni signos."""
    return re.sub(r"[^a-z0-9]+", " ", _norm(s)).strip()


_SKIP = {"sel", "seleccion", "var", "variedad", "cv", "n", "no", "num"}


def _vkey(s: str) -> str:
    """Clave para comparar variedades escritas distinto: sin acentos, «#», «Sel.»…"""
    return "".join(w for w in _norm(s).split() if w not in _SKIP)


def _fuzzy_variety(t: dict, x: dict, varieties: list[dict], with_rep: bool):
    """La variedad del ensayo para un tratamiento del diseño: por código o nombre parecidos
    (también la de su repetición/bloque si el ensayo las tiene separadas)."""
    keys = {k for k in (_vkey(t.get("code", "")), _vkey(t.get("name", ""))) if k}
    rep_txt = _norm(x.get("rep_name", ""))
    best = []
    for v in varieties:
        vk = {k for k in (_vkey(v.get("name", "")), _vkey(v.get("code") or "")) if k}
        base = {_vkey(v.get("name", "").split(" · ")[0])}
        hit = bool(keys & (vk | base)) or any(
            len(a) >= 3 and len(b) >= 1 and (a.startswith(b) and len(b) >= 1 and b.isalpha() and len(b) <= 2 or b.startswith(a))
            for a in (vk | base) for b in keys)
        if not hit:                    # números: «11» = «#11» = «Código 11» = «C11»
            nums = {re.sub(r"\D", "", k) for k in keys if re.sub(r"\D", "", k)}
            vnums = {re.sub(r"\D", "", k) for k in (vk | base) if re.sub(r"\D", "", k)}
            hit = bool(nums) and any(k.isdigit() for k in keys) and bool(nums & vnums)
        if hit:
            best.append(v)
    if not best:
        return None
    if with_rep and len(best) > 1:
        same = [v for v in best if rep_txt and rep_txt in _norm(v.get("name", ""))]
        if same:
            return same[0]["id"]
    return best[0]["id"]


def parcel_map(d: dict, ws_code: str, varieties: list[dict], trt_names: dict | None = None) -> dict:
    """{(código del diseño, repetición del diseño): id de la parcela del ensayo}.
    Si el ensayo salió del diseño, por número; si se armó a mano, por el significado del
    tratamiento («Testigo»), su código («T2») o, al final, por el orden."""
    p = plan(d)
    nd = T.normalize(d)
    rep_i = {}                                   # repetición del ensayo (1…n) → índice en el diseño
    used = sorted({g["rep"] for row in nd["rows"] for g in T.groups(row)} | {b["rep"] for b in nd.get("blocks") or []})
    for n, ri in enumerate(used, start=1):
        rep_i[n] = ri
    out = {}
    numbered = any(v.get("treatment") is not None and v["treatment"] >= 0 for v in varieties)
    if p["kind"] == "variedades" or not numbered:     # ensayo de variedades (aunque el diseño diga «tratamientos»)
        by_name = {_norm(v["name"]): v["id"] for v in varieties}
        for x in p["parcels"]:
            t = next(t for t in p["treatments"] if t["code"] == x["code"])
            base = t["name"] or t["code"]
            vid = None
            for nm in ((f"{base} · {x['rep_name']}" if p["n_r"] > 1 else base), base, t["code"]):
                vid = by_name.get(_norm(nm))
                if vid is not None:
                    break
            if vid is None:                     # escrito distinto: «31» = «#31», «W» = «Wakefield»
                vid = _fuzzy_variety(t, x, varieties, p["n_r"] > 1)
            if vid is not None:
                out[(x["code"], rep_i[x["r"]])] = vid
        return out
    trial = [v for v in varieties if (v.get("treatment") is not None and v["treatment"] >= 0)]
    tnum = treatment_map(d, ws_code, sorted({v["treatment"] for v in trial}), trt_names)
    by_tr = {(v["treatment"], v["rep"]): v["id"] for v in trial}
    for x in p["parcels"]:
        t = tnum.get(x["code"])
        vid = by_tr.get((t, x["r"])) if t is not None else None
        if vid is not None:
            out[(x["code"], rep_i[x["r"]])] = vid
    return out


TESTIGO = {"t", "tr", "te", "tes", "test", "c", "ct", "ctrl", "control", "testigo", "t0"}


def treatment_map(d: dict, ws_code: str, nums: list[int], trt_names: dict | None = None) -> dict:
    """{código del diseño: número del tratamiento en el ensayo}. Primero el enlace guardado
    (d["ws_map"]); si el ensayo salió del diseño, sus números; si no, por significado
    («Testigo» = «Testigo»), por código (T2 = T2), el testigo con T0 y, si quedan tantos
    tratamientos sin pareja en uno y otro, en orden."""
    p = plan(d)
    saved = {str(k): int(v) for k, v in (d.get("ws_map") or {}).items()} \
        if (d.get("ws") or "").upper() == (ws_code or "").upper() else {}
    if saved:
        return {t["code"]: saved[t["code"]] for t in p["treatments"] if t["code"] in saved}
    linked = (d.get("ws") or "").upper() == (ws_code or "").upper() and bool(ws_code)
    names = {k: _norm(v) for k, v in (trt_names or {}).items()}
    if linked and not names:                  # creado desde el diseño y sin significados: sus números
        return {t["code"]: t["num"] for t in p["treatments"]}
    out, used = {}, set()
    for t in p["treatments"]:                         # mismo significado
        keys = {_norm(t["name"]), _norm(t["code"]), _norm(t["label"])} - {""}
        hit = [k for k, nm in names.items() if nm and k not in used and
               (nm in keys or any(nm and (nm in x or x in nm) for x in keys if len(x) > 3))]
        if hit:
            out[t["code"]] = hit[0]
            used.add(hit[0])
    for t in p["treatments"]:                         # mismo código (T2 = T2)
        m = CODE_RE.match(t["code"])
        if t["code"] not in out and m and int(m.group(1)) in nums and int(m.group(1)) not in used:
            out[t["code"]] = int(m.group(1))
            used.add(out[t["code"]])
    for t in p["treatments"]:                         # el testigo con T0 (o el de nombre «Testigo»)
        if t["code"] in out:
            continue
        if _norm(t["code"]) in TESTIGO or "testigo" in _norm(t["name"]) or "control" in _norm(t["name"]):
            cand = [k for k, nm in names.items() if "testigo" in nm and k not in used] or \
                   ([0] if 0 in nums and 0 not in used else [])
            if cand:
                out[t["code"]] = cand[0]
                used.add(cand[0])
    rest_t = [t for t in p["treatments"] if t["code"] not in out]
    rest_n = [n for n in nums if n not in used]
    if linked:                                # enlazado: lo que falte, por el número del diseño
        for t in rest_t:
            if t["num"] in nums and t["num"] not in used:
                out[t["code"]] = t["num"]
                used.add(t["num"])
        rest_t = [t for t in p["treatments"] if t["code"] not in out]
        rest_n = [n for n in nums if n not in used]
    if rest_t and len(rest_t) == len(rest_n):
        for t, n in zip(rest_t, rest_n):
            out[t["code"]] = n
    return out


def link_to_workspace(d: dict, ws_code: str, nums: list[int], trt_names: dict) -> dict:
    """Enlaza el diseño con un ensayo de muestreo que YA existe, sin tocar el ensayo: solo se
    anota en el diseño cuál es su ensayo y qué tratamiento del diseño es cuál del ensayo."""
    d["ws"] = ws_code
    d.pop("ws_map", None)
    d["ws_map"] = {k: int(v) for k, v in treatment_map(d, ws_code, nums, trt_names).items()}
    return d
