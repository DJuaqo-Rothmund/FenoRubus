"""
background.py
=============
Trabajos largos (sincronizar, respaldar) que siguen con la app minimizada.

* Android congela una app minimizada a los pocos segundos. Mientras haya un `task` abierto,
  el servicio SyncService.java la mantiene viva y muestra una notificación con el avance.
* `paused` dice si la app está minimizada: el bucle de Kivy está detenido (nada de
  `Clock.schedule_once` corre hasta volver), así que lo que necesite un hilo principal usa
  `run_on_ui` (el de Android, que sí sigue).

    with background.task("Sincronizando con Google Drive") as t:
        t.update(.4, "Bajando fotos")
        t.done("Sincronizado", "12 recibidos")     # aviso si termina minimizada

En el PC y en las pruebas no hay servicio: `task` solo lleva la cuenta.
"""
from __future__ import annotations

import itertools
import threading
import time
from collections import deque

from platform_utils import IS_ANDROID, android_context

paused = False
EVERY_S = 1.0             # Android descarta avisos muy seguidos: uno por segundo

_lock = threading.RLock()
_tasks: dict = {}         # id -> task
_ids = itertools.count()
_last = 0.0               # hora del último avance mostrado
_service = None           # clase Java SyncService (se carga en el hilo principal)
_runner = None
_queue: deque = deque()


def prepare() -> None:
    """Al abrir la app, en el hilo principal: los hilos de Python no encuentran las clases de
    la app si no se cargaron antes aquí."""
    global _service, _runner
    if not IS_ANDROID or _service is not None:
        return
    try:
        from jnius import PythonJavaClass, autoclass, java_method  # type: ignore

        class Runner(PythonJavaClass):
            __javainterfaces__ = ["java/lang/Runnable"]
            __javacontext__ = "app"

            @java_method("()V")
            def run(self):
                _drain()

        _runner = Runner()
        _service = autoclass("org.aeoncrop.SyncService")
    except Exception as exc:  # noqa: BLE001 (sin servicio, sincroniza como antes: app abierta)
        print("background:", exc)


def _drain() -> None:
    while _queue:
        fn = _queue.popleft()
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 (nunca debe llegar a Java)
            print("background ui:", exc)


def run_on_ui(fn) -> bool:
    """Ejecuta fn en el hilo principal de Android. False si no hay (PC)."""
    if _service is None:
        return False
    _queue.append(fn)
    _service.post(_runner)
    return True


def _call(name: str, *args) -> None:
    if _service is None:
        return
    try:
        getattr(_service, name)(android_context(), *args)
    except Exception as exc:  # noqa: BLE001 (el aviso nunca detiene la sincronización)
        print("background:", exc)


def set_paused(value: bool) -> None:
    global paused
    paused = value


def clear_done() -> None:
    """Al volver a la app: el aviso de «listo» ya no hace falta."""
    _call("clearDone")


def _show(force: bool = False) -> None:
    global _last
    with _lock:
        now = time.monotonic()
        if not _tasks or (not force and now - _last < EVERY_S):
            return
        _last = now
        # Sincronizar manda sobre los respaldos que corren al mismo tiempo.
        t = min(_tasks.values(), key=lambda x: (x.minor, x.id))
        _call("show", t.title, t.text or "Preparando…", -1 if t.frac is None else int(t.frac * 100))


class task:
    """Un trabajo largo. minor: secundario (su avance se muestra solo si no hay otro)."""

    def __init__(self, title: str, minor: bool = False):
        self.id = next(_ids)
        self.title, self.minor = title, minor
        self.frac: float | None = None
        self.text = ""
        self._done = ("", "")

    def __enter__(self):
        with _lock:
            _tasks[self.id] = self
            _show(force=True)
        return self

    def update(self, frac: float, text: str = "") -> None:
        self.frac = max(self.frac or 0.0, min(.99, float(frac)))     # no retrocede
        if text:
            self.text = text
        _show()

    def done(self, title: str, text: str) -> None:
        self._done = (title, text)

    def __exit__(self, *_exc):
        with _lock:
            _tasks.pop(self.id, None)
            if _tasks:
                _show(force=True)
            else:
                _call("hide", *(self._done if paused else ("", "")))
        return False
