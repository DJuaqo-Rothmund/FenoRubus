import json
import math
import random

import gps_fit as G
import trial_design as T


def _design():
    d = json.load(open("assets/disenos/CANAS.json"))
    return T.normalize(d)


def _truth(d):
    return {"lat": -36.5, "lon": -72.1, "bearing": 7.5, "side": 1, "k": 1.03}


def _mark(d, geo, key, gap, noise=0.0, rnd=None):
    t = {x["key"]: x for x in G.targets(d)}[key]
    dd = dict(d, row_gap=gap)
    lat, lon = T.to_latlon(geo, t["u"], t["row"] * gap)
    if noise:
        lat += rnd.gauss(0, noise) / G.M_LAT
        lon += rnd.gauss(0, noise) / (G.M_LAT * math.cos(math.radians(lat)))
    return {"key": key, "lat": lat, "lon": lon, "acc": max(noise, .05), "n": 30}


def test_average_rejects_jumps_and_is_honest():
    rnd = random.Random(1)
    lat, lon = -36.5, -72.1
    fx = []
    for i in range(60):
        e, n = rnd.gauss(0, 1.5), rnd.gauss(0, 1.5)
        fx.append((lat + n / G.M_LAT, lon + e / (G.M_LAT * math.cos(math.radians(lat))), 3.5, i * .5))
    fx.append((lat + 40 / G.M_LAT, lon, 3.5, 30))           # un salto del GPS
    a = G.average(fx)
    assert a["dropped"] >= 1
    assert G.distance_m(a["lat"], a["lon"], lat, lon) < 1.0
    assert .3 < a["acc"] < 2.0                                  # 30 s: no promete centímetros


def test_fit_recovers_position_bearing_length_and_gap():
    d = _design()
    geo = _truth(d)
    ms = {k: _mark(d, geo, k, 2.9) for k in ("0:head", "0:tail", "3:head", "3:tail")}
    r = G.fit(d, ms)
    assert r["rms"] < .01
    assert abs(r["geo"]["bearing"] - 7.5) < .01
    assert abs(r["geo"]["k"] - 1.03) < 1e-3
    assert abs(r["row_gap"] - 2.9) < 1e-3
    assert r["geo"]["side"] == 1
    assert G.distance_m(r["geo"]["lat"], r["geo"]["lon"], geo["lat"], geo["lon"]) < .01


def test_fit_with_noise_and_apply_roundtrip():
    rnd = random.Random(3)
    d = _design()
    geo = dict(_truth(d), side=-1, bearing=183.0)
    ms = {t["key"]: _mark(d, geo, t["key"], 3.0, .5, rnd) for t in G.targets(d)}
    r = G.fit(d, ms)
    assert r["geo"]["side"] == -1 and abs(r["geo"]["bearing"] - 183) < 1
    assert r["rms"] < 1.0
    G.apply(d, r)
    d2 = T.normalize(json.loads(json.dumps(d)))
    assert d2["geo"]["k"] == r["geo"]["k"] and "field" not in d2
    p = G.predicted(d2, "2:tail")
    t = {x["key"]: x for x in G.targets(d)}["2:tail"]
    real = T.to_latlon(geo, t["u"], 2 * 3.0)
    assert G.distance_m(*p, *real) < 1.0


def test_one_mark_only_moves_and_marks_edit():
    d = _design()
    d["geo"] = {"lat": -36.5, "lon": -72.1, "bearing": 0, "side": 1}
    G.set_mark(d, "0:head", {"lat": -36.5001, "lon": -72.1, "acc": 1.2, "n": 20})
    r = G.fit(d)
    assert r["solved"] == ["posición"] and r["geo"]["bearing"] == 0
    G.nudge(d, "0:head", 0, 1.0)
    m = G.marks(d)["0:head"]
    assert m["edited"] and abs((m["lat"] + 36.5001) * G.M_LAT - 1.0) < 1e-6
    G.set_mark(d, "0:head", None)
    assert G.marks(d) == {}
