"""Cambio de nombre a AeonCrop: lo guardado con los nombres anteriores (base de datos, copias,
carpetas de Drive, paquetes de IA) se sigue encontrando y pasa al nombre nuevo sin perder nada."""
import json
import os
import shutil
import sqlite3
import urllib.parse
import zipfile

import pytest

import ai_share
import crops
import data_transfer
import drive_backup
import platform_utils
from database import Database
from workspaces import LEGACY_DB, MAIN_DB, Workspaces


def _old_install(data):
    """Instalación anterior: base con el nombre antiguo y registro de ensayos apuntando a ella."""
    wss = Workspaces(str(data))
    db = wss.open(wss.by_code("NV"))
    db.add_variety("Antigua")
    db.close()
    wss.shared.execute("UPDATE workspaces SET file=? WHERE file=?", (LEGACY_DB, MAIN_DB))
    wss.close()
    os.rename(data / MAIN_DB, data / LEGACY_DB)


def _names(db):
    return [v["name"] for v in db.list_varieties()]


def test_main_db_is_renamed_with_everything_inside(tmp_path):
    _old_install(tmp_path)
    # Algo escrito que solo está en el registro WAL (la app se cerró de golpe).
    con = sqlite3.connect(tmp_path / LEGACY_DB)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("INSERT INTO meta(key, value) VALUES ('en_wal', 'si')")
    con.commit()
    copy = tmp_path / "copia"
    copy.mkdir()
    for f in os.listdir(tmp_path):
        if f.endswith((".sqlite3", "-wal", "-shm")):
            shutil.copy(tmp_path / f, copy / f)
    con.close()
    assert os.path.getsize(copy / (LEGACY_DB + "-wal")) > 0
    wss = Workspaces(str(copy))
    db = wss.open(wss.by_code("NV"))
    try:
        assert "Antigua" in _names(db)
        assert db.query_one("SELECT value FROM meta WHERE key='en_wal'")["value"] == "si"
        assert wss.by_code("NV")["file"] == MAIN_DB
        assert (copy / MAIN_DB).exists() and not (copy / LEGACY_DB).exists()
    finally:
        db.close()
        wss.close()


def test_db_in_use_is_not_renamed_but_still_opens(tmp_path):
    _old_install(tmp_path)
    con = sqlite3.connect(tmp_path / LEGACY_DB)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("BEGIN IMMEDIATE")
    try:
        wss = Workspaces(str(tmp_path))
        assert (tmp_path / LEGACY_DB).exists() and not (tmp_path / MAIN_DB).exists()
        assert wss.path(wss.by_code("NV")).endswith(LEGACY_DB)
        wss.close()
    finally:
        con.rollback()
        con.close()
    wss = Workspaces(str(tmp_path))          # al abrir de nuevo, ya sin uso, se renombra
    assert (tmp_path / MAIN_DB).exists() and wss.by_code("NV")["file"] == MAIN_DB
    wss.close()


def test_full_backup_of_old_version_restores(tmp_path, monkeypatch):
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    monkeypatch.setenv("AEONCROP_DATA", str(src))
    wss = Workspaces(str(src))
    db = wss.open(wss.by_code("NV"))
    db.add_variety("Antigua")
    db.close()
    db = wss.open(wss.by_code("NV"))
    new = data_transfer.full_backup(db, str(tmp_path), workspaces=wss)
    db.close()
    wss.close()
    # La misma copia, como la hacía la versión anterior.
    old = tmp_path / "PhenoRubus_respaldo_x.zip"
    with zipfile.ZipFile(new) as zi, zipfile.ZipFile(old, "w") as zo:
        assert any(n.endswith(MAIN_DB) for n in zi.namelist())
        for n in zi.namelist():
            raw = zi.read(n)
            if n.endswith("comun.sqlite3"):
                p = tmp_path / "comun_tmp.sqlite3"
                p.write_bytes(raw)
                con = sqlite3.connect(p)
                con.execute("UPDATE workspaces SET file=? WHERE file=?", (LEGACY_DB, MAIN_DB))
                con.commit()
                con.close()
                raw = p.read_bytes()
            zo.writestr(n.replace(MAIN_DB, LEGACY_DB), raw)
    monkeypatch.setenv("AEONCROP_DATA", str(dst))
    wss = Workspaces(str(dst))
    cur = wss.open(wss.by_code("NV"))
    data_transfer.restore(cur, str(old), workspaces=wss)
    # Y «Unir» una copia antigua también la reconoce.
    with zipfile.ZipFile(old) as zf:
        assert {c[1]["code"] for c in data_transfer._merge_sources(zf)} >= {"NV"}
    cur.close()
    wss.close()
    wss = Workspaces(str(dst))
    db = wss.open(wss.by_code("NV"))
    try:
        assert "Antigua" in _names(db) and wss.by_code("NV")["file"] == MAIN_DB
    finally:
        db.close()
        wss.close()


def _drive(tmp_path, tree):
    """Drive de mentira: {id: {"name", "parents"}}; no deja borrar ni mandar a la papelera."""
    def transport(method, url, headers, body):
        if method == "GET":
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["q"][0]
            name = q.split("name='")[1].split("' and")[0]
            par = q.split("' in parents")[0].rsplit("'", 1)[1] if "in parents" in q else None
            hits = [k for k, v in tree.items() if v["name"] == name and (par is None or par in v["parents"])]
            return 200, json.dumps({"files": [{"id": k} for k in hits]}).encode()
        assert method == "PATCH" and set(json.loads(body)) == {"name"}
        fid = url.split("/files/")[1].split("?")[0]
        tree[fid]["name"] = json.loads(body)["name"]
        return 200, json.dumps({"id": fid}).encode()

    class Auth:
        def get_token(self, interactive, timeout=None):
            return "t"

    db = Database(str(tmp_path / "d.sqlite3"))
    return db, drive_backup.DriveBackup(db, authorizer=Auth(), transport=transport, metered=lambda: False)


@pytest.mark.parametrize("crop_id", list(crops.CROPS))
def test_drive_module_folder_is_renamed_and_keeps_its_id(tmp_path, crop_id):
    crop = crops.get(crop_id)
    assert crop.old_app and crops.by_app(crop.old_app) is crop and crops.by_app(crop.app) is crop
    tree = {"top": {"name": "AeonCrop", "parents": ["root"]},
            "mod": {"name": crop.old_app, "parents": ["top"]}}
    crops.activate(crop_id)
    try:
        db, drive = _drive(tmp_path, tree)
        assert drive.root_id() == "mod" and tree["mod"]["name"] == crop.app
        db.close()
    finally:
        crops.activate("frambuesa")


def test_drive_old_folder_next_to_new_one_is_left_alone(tmp_path):
    """Un equipo sin actualizar volvió a crear la carpeta antigua: no se toca, solo se avisa."""
    tree = {"top": {"name": "AeonCrop", "parents": ["root"]},
            "new": {"name": "Frambuesa", "parents": ["top"]},
            "old": {"name": "PhenoRubus", "parents": ["top"]}}
    db, drive = _drive(tmp_path, tree)
    assert drive.root_id() == "new" and tree["old"] == {"name": "PhenoRubus", "parents": ["top"]}
    assert "PhenoRubus" in str(db.get_setting("drive_log"))
    db.close()


def test_ai_package_and_env_of_old_version(tmp_path, monkeypatch):
    assert "phenorubus-ia" in ai_share.PACKAGE_KINDS and ai_share.PACKAGE_KIND == "aeoncrop-ia"
    monkeypatch.delenv("AEONCROP_DATA", raising=False)
    monkeypatch.setenv("FENORUBUS_DATA", str(tmp_path / "x"))
    assert platform_utils.get_data_dir().startswith(str(tmp_path / "x"))


def test_desktop_folder_keeps_old_one_if_it_exists(tmp_path):
    f = platform_utils._desktop_dir
    assert f(str(tmp_path), "AeonCrop", "FenoRubus").endswith("AeonCrop")
    (tmp_path / "FenoRubus").mkdir()
    assert f(str(tmp_path), "AeonCrop", "FenoRubus").endswith("FenoRubus")
    (tmp_path / "AeonCrop").mkdir()
    assert f(str(tmp_path), "AeonCrop", "FenoRubus").endswith("AeonCrop")


def test_scout_places_finds_main_db_before_rename(tmp_path):
    from workspaces import db_path
    (tmp_path / LEGACY_DB).write_bytes(b"")
    assert db_path(str(tmp_path), MAIN_DB).endswith(LEGACY_DB)
