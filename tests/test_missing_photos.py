"""Fotos que faltan de otro equipo: se puede ver cuáles son y dejar de avisar, y la clave
de AeonLab es aparte de la de la IA."""
import os

import pytest

from ai_classifier import PinGuard
from database import Database
from platform_utils import GlobalSettings
from sync_drive import GIVE_UP_TRIES, DriveSync, missing_photos, set_missing


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("AEONCROP_DATA", str(tmp_path / "datos"))
    d = Database(str(tmp_path / "t.sqlite3"))
    yield d
    d.close()


def test_missing_photos_are_described_and_can_be_dismissed(db, tmp_path):
    db.workspace = {"name": "Nuevas variedades"}
    var = db.list_varieties()[0]
    week = db.current_week()
    obs = db.get_or_create_observation(var["id"], week["id"])["id"]
    there, gone = tmp_path / "20261109-NV-MeeG.jpg", tmp_path / "20261109-NV-MeeD.jpg"
    there.write_bytes(b"x")
    db.execute("INSERT INTO photos(observation_id, kind, path, captured_at) VALUES (?,?,?,?)",
               (obs, "detail", str(gone), "2026-11-13T09:14:52"))
    for p in (there, gone):
        db.execute("INSERT INTO sync_missing(path) VALUES (?)", (str(p),))
    rows = missing_photos([db])
    assert [r["file"] for r in rows] == [os.path.basename(gone)]
    assert rows[0]["what"] == f"Nuevas variedades · {var['name']} · detalle · 13-11-2026"
    set_missing([db])
    assert missing_photos([db]) == [] and DriveSync.pending_count(db) == 0
    set_missing([db], 0)
    assert len(missing_photos([db])) == 1 and GIVE_UP_TRIES > 0


def test_aeonlab_pin_is_independent(db):
    lab, ai = PinGuard(GlobalSettings(), "aeonlab_pin"), PinGuard(db)
    assert lab.verify("1234") and not lab.verify("4321")
    assert ai.change("1234", "9876") and lab.verify("1234") and not ai.verify("1234")
