"""Sincronizar con la app minimizada: el avance llega al servicio de Android, el permiso de
Google se renueva sin el bucle de Kivy y el manifiesto declara el servicio."""
import sys
import threading
import types
import xml.dom.minidom

import pytest

import background
import drive_backup
sys.path.insert(0, "tools")
import p4a_hook  # noqa: E402


class FakeService:
    def __init__(self):
        self.calls = []

    def show(self, _ctx, *a):
        self.calls.append(("show", *a))

    def hide(self, _ctx, *a):
        self.calls.append(("hide", *a))

    def post(self, _runner):
        threading.Thread(target=background._drain).start()     # el hilo principal de Android


@pytest.fixture
def service(monkeypatch):
    s = FakeService()
    monkeypatch.setattr(background, "_service", s)
    monkeypatch.setattr(background, "android_context", lambda: None)
    monkeypatch.setattr(background, "_last", 0.0)
    yield s
    background.set_paused(False)
    assert not background._tasks


def test_progress_bar_throttled_and_result_only_if_minimized(service, monkeypatch):
    now = [100.0]
    monkeypatch.setattr(background.time, "monotonic", lambda: now[0])
    with background.task("Sincronizando") as t:
        for i in range(50):                       # muchos avances en el mismo segundo
            t.update(i / 100, f"foto {i}")
        assert len(service.calls) == 1
        now[0] += 1.1
        t.update(.6, "foto 60")
        t.update(.2, "atrás")
        t.done("Listo", "12 recibidos")
    assert service.calls == [("show", "Sincronizando", "Preparando…", -1),
                             ("show", "Sincronizando", "foto 60", 60), ("hide", "", "")]
    background.set_paused(True)
    with background.task("Sincronizando") as t:
        t.done("Listo", "12 recibidos")
    assert service.calls[-1] == ("hide", "Listo", "12 recibidos")


def test_sync_wins_over_backup_and_service_ends_with_the_last_one(service):
    a = background.task("Respaldo", minor=True).__enter__()
    b = background.task("Sincronizando").__enter__()
    assert service.calls[-1][1] == "Sincronizando"
    b.__exit__(None, None, None)
    assert service.calls[-1][:2] == ("show", "Respaldo")
    with pytest.raises(ValueError):
        with background.task("Falla"):
            raise ValueError
    a.__exit__(None, None, None)
    assert [c[0] for c in service.calls].count("hide") == 1 and service.calls[-1][0] == "hide"


def _frozen_clock(monkeypatch):
    """Reloj de Kivy detenido, como con la app minimizada: guarda lo pedido sin correrlo."""
    pending = []
    mod = types.ModuleType("kivy.clock")
    mod.Clock = types.SimpleNamespace(schedule_once=lambda fn, _t=0: pending.append(fn))
    monkeypatch.setitem(sys.modules, "kivy", types.ModuleType("kivy"))
    monkeypatch.setitem(sys.modules, "kivy.clock", mod)
    return pending


def _in_thread(fn):
    box = {}

    def run():
        try:
            box["v"] = fn()
        except Exception as exc:  # noqa: BLE001
            box["e"] = exc
    th = threading.Thread(target=run)
    th.start()
    th.join(10)
    assert not th.is_alive()
    return box


def test_google_token_calls_run_while_minimized(service, monkeypatch):
    pending = _frozen_clock(monkeypatch)
    ran = []
    background.set_paused(True)
    box = _in_thread(lambda: drive_backup.AndroidAuthorizer._on_main(lambda: ran.append(1) or "permiso", 5))
    assert box == {"v": "permiso"}
    pending[0]()                                  # al volver, Kivy no lo repite
    assert ran == [1]


def test_on_main_gives_up_and_never_runs_late(service, monkeypatch):
    pending = _frozen_clock(monkeypatch)
    ran = []
    box = _in_thread(lambda: drive_backup.AndroidAuthorizer._on_main(lambda: ran.append(1), .3))
    assert "no respondió" in str(box["e"])
    pending[0]()
    assert not ran


def test_manifest_declares_the_service_once():
    xml = ('<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
           '    <application android:label="x">\n    </application>\n</manifest>\n')
    out = p4a_hook.add_service(xml)
    s = xml_services = xml_parse(out)
    assert len(xml_services) == 1 and s[0].getAttribute("android:foregroundServiceType") == "dataSync"
    assert p4a_hook.add_service(out) == out
    with pytest.raises(RuntimeError):
        p4a_hook.add_service("<manifest/>")


def xml_parse(text):
    return xml.dom.minidom.parseString(text).getElementsByTagName("service")
